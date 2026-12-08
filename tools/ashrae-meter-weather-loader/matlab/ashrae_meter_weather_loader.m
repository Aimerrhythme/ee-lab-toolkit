function res = ashrae_meter_weather_loader(train_csv, building_csv, weather_csv, varargin)
%ASHRAE_METER_WEATHER_LOADER Merge ASHRAE-format meter, building and weather CSVs into one modeling table.
%   res = ashrae_meter_weather_loader(train_csv, building_csv, weather_csv)
%   res = ashrae_meter_weather_loader(..., 'offset_csv', '', 'max_gap_hours', 3, ...
%         'precip_minus_one_is_missing', true, 'output_csv', '', 'output_png', '')
%
%   train.csv             building_id,meter,timestamp,meter_reading          (site LOCAL time)
%   building_metadata.csv site_id,building_id,primary_use,square_feet,year_built,floor_count
%   weather_train.csv     site_id,timestamp,air_temperature,...,wind_speed   (UTC)
%
%   Steps: join building metadata by building_id; shift weather UTC timestamps to local time
%   (local = UTC + utc_offset_hours, constant rank-1 offsets); join weather on (site_id, local time);
%   fill weather gaps on each site's hourly grid (linear interpolation for interior gaps of at most
%   max_gap_hours, otherwise site median, then global median, then 0; precip -1 = missing) and add
%   was_missing_<col> flags; fill year_built / floor_count with the median over buildings;
%   meter_reading_log1p = log(1 + meter_reading); compression estimate (smallest signed int,
%   float32, categorical primary_use). Same semantics as python/ashrae_meter_weather_loader.py.

    p = inputParser;
    addParameter(p, 'offset_csv', '');
    addParameter(p, 'max_gap_hours', 3);
    addParameter(p, 'precip_minus_one_is_missing', true);
    addParameter(p, 'output_csv', '');
    addParameter(p, 'output_png', '');
    parse(p, varargin{:});
    offset_csv = p.Results.offset_csv;
    max_gap = p.Results.max_gap_hours;
    precip_m1 = logical(p.Results.precip_minus_one_is_missing);
    if max_gap < 0 || max_gap ~= floor(max_gap)
        error('ashrae_meter_weather_loader:args', 'max_gap_hours must be a non-negative integer');
    end

    W = {'air_temperature', 'cloud_coverage', 'dew_temperature', 'precip_depth_1_hr', ...
         'sea_level_pressure', 'wind_direction', 'wind_speed'};
    nw = numel(W);
    outNames = [{'timestamp_local', 'building_id', 'meter', 'site_id', 'primary_use', 'square_feet', ...
                 'year_built', 'floor_count', 'meter_reading', 'meter_reading_log1p'}, W, ...
                {'was_missing_year_built', 'was_missing_floor_count'}];
    for c = 1:nw
        outNames{end+1} = ['was_missing_' W{c}]; %#ok<AGROW>
    end

    % ---- offsets: rank-1 public solution, sites 0..15, overridden by optional csv
    rank1 = [-5, 0, -7, -5, -8, 0, -5, -5, -5, -6, -7, -5, 0, -6, -5, -5];
    offSites = 0:15;
    offVals = rank1;
    if ~isempty(offset_csv)
        [oh, orows] = read_csv_cells(offset_csv);
        iS = header_index(oh, {'site_id', 'utc_offset_hours'}, 'offset csv');
        for k = 1:numel(orows)
            r = orows{k};
            s = to_int(r{iS(1)}, 'site_id');
            o = to_int(r{iS(2)}, 'utc_offset_hours');
            if o < -12 || o > 14
                error('ashrae_meter_weather_loader:offset', 'utc_offset_hours for site %d out of range [-12, 14]', s);
            end
            j = find(offSites == s, 1);
            if isempty(j)
                offSites(end+1) = s; offVals(end+1) = o; %#ok<AGROW>
            else
                offVals(j) = o;
            end
        end
    end

    % ---- building metadata
    [bh, brows] = read_csv_cells(building_csv);
    iB = header_index(bh, {'site_id', 'building_id', 'primary_use', 'square_feet', 'year_built', 'floor_count'}, 'building_metadata');
    bIds = [];
    bSite = [];
    bUse = {};
    bSqft = [];
    bYear = [];
    bFloor = [];
    for k = 1:numel(brows)
        r = brows{k};
        b = to_int(r{iB(2)}, 'building_id');
        if any(bIds == b)
            error('ashrae_meter_weather_loader:dup', 'duplicate building_id %d in building_metadata', b);
        end
        if isempty(r{iB(3)})
            error('ashrae_meter_weather_loader:use', 'primary_use of building %d is empty', b);
        end
        bIds(end+1) = b; %#ok<AGROW>
        bSite(end+1) = to_int(r{iB(1)}, 'site_id'); %#ok<AGROW>
        bUse{end+1} = r{iB(3)}; %#ok<AGROW>
        bSqft(end+1) = num_or_nan(r{iB(4)}); %#ok<AGROW>
        bYear(end+1) = num_or_nan(r{iB(5)}); %#ok<AGROW>
        bFloor(end+1) = num_or_nan(r{iB(6)}); %#ok<AGROW>
        if isnan(bSqft(end))
            error('ashrae_meter_weather_loader:sqft', 'square_feet of building %d is empty', b);
        end
    end

    % ---- meter rows (file order)
    [th, trows] = read_csv_cells(train_csv);
    iT = header_index(th, {'building_id', 'meter', 'timestamp', 'meter_reading'}, 'train');
    n = numel(trows);
    if n == 0
        error('ashrae_meter_weather_loader:empty', 'train has no rows');
    end
    tB = zeros(n, 1); tM = zeros(n, 1); tH = zeros(n, 1); tY = zeros(n, 1);
    tMeta = zeros(n, 1);
    seenKeys = containers.Map('KeyType', 'char', 'ValueType', 'logical');
    for k = 1:n
        r = trows{k};
        b = to_int(r{iT(1)}, 'building_id');
        m = to_int(r{iT(2)}, 'meter');
        h = parse_timestamp_hours(r{iT(3)});
        y = num_or_nan(r{iT(4)});
        if isnan(y)
            error('ashrae_meter_weather_loader:reading', 'meter_reading is empty for building %d at %s', b, r{iT(3)});
        end
        if y < 0
            error('ashrae_meter_weather_loader:reading', 'meter_reading is negative for building %d at %s; log1p undefined', b, r{iT(3)});
        end
        jb = find(bIds == b, 1);
        if isempty(jb)
            error('ashrae_meter_weather_loader:building', 'building_id %d in train is not in building_metadata', b);
        end
        key = sprintf('%d|%d|%d', b, m, h);
        if isKey(seenKeys, key)
            error('ashrae_meter_weather_loader:dup', 'duplicate meter row building %d meter %d at %s', b, m, r{iT(3)});
        end
        seenKeys(key) = true;
        tB(k) = b; tM(k) = m; tH(k) = h; tY(k) = y; tMeta(k) = jb;
    end

    % ---- weather, shifted from UTC to local time
    [wh, wrows] = read_csv_cells(weather_csv);
    iW = header_index(wh, [{'site_id', 'timestamp'}, W], 'weather');
    wSite = []; wLoc = [];
    wVals = zeros(0, nw);
    wKeys = containers.Map('KeyType', 'char', 'ValueType', 'logical');
    pIdx = find(strcmp(W, 'precip_depth_1_hr'));
    for k = 1:numel(wrows)
        r = wrows{k};
        s = to_int(r{iW(1)}, 'site_id');
        jo = find(offSites == s, 1);
        if isempty(jo)
            error('ashrae_meter_weather_loader:offset', 'no UTC offset for site %d; add it to the offset csv', s);
        end
        hLoc = parse_timestamp_hours(r{iW(2)}) + offVals(jo);
        vals = zeros(1, nw);
        for c = 1:nw
            vals(c) = num_or_nan(r{iW(2 + c)});
        end
        if precip_m1 && vals(pIdx) == -1
            vals(pIdx) = NaN;
        end
        key = sprintf('%d|%d', s, hLoc);
        if isKey(wKeys, key)
            error('ashrae_meter_weather_loader:dup', 'duplicate weather row for site %d at local %s', s, format_hours(hLoc));
        end
        wKeys(key) = true;
        wSite(end+1, 1) = s; %#ok<AGROW>
        wLoc(end+1, 1) = hLoc; %#ok<AGROW>
        wVals(end+1, :) = vals; %#ok<AGROW>
    end

    % ---- per-site hourly grids and gap filling
    tSite = bSite(tMeta)';
    sites = unique(tSite)';
    gSite = []; gHour = [];
    gFilled = zeros(0, nw);
    gMissing = false(0, nw);
    gMethod = zeros(0, nw);
    nInterp = 0; nFallback = 0; nMissBefore = 0; nAbsent = 0;
    globMed = nan(1, nw);
    for c = 1:nw
        globMed(c) = median_omitnan(wVals(:, c));
    end
    for s = sites
        mh = tH(tSite == s);
        whours = wLoc(wSite == s);
        allh = [mh; whours];
        grid = (min(allh):max(allh))';
        ng = numel(grid);
        raw = nan(ng, nw);
        for k = 1:ng
            j = find(wSite == s & wLoc == grid(k), 1);
            if ~isempty(j)
                raw(k, :) = wVals(j, :);
            elseif any(mh == grid(k))
                nAbsent = nAbsent + 1;
            end
        end
        F = zeros(ng, nw); Meth = zeros(ng, nw);
        for c = 1:nw
            sm = median_omitnan(raw(:, c));
            if isnan(sm), sm = globMed(c); end
            if isnan(sm), sm = 0; end
            [F(:, c), Meth(:, c)] = fill_series(raw(:, c), max_gap, sm);
        end
        gSite = [gSite; repmat(s, ng, 1)]; %#ok<AGROW>
        gHour = [gHour; grid]; %#ok<AGROW>
        gFilled = [gFilled; F]; %#ok<AGROW>
        gMethod = [gMethod; Meth]; %#ok<AGROW>
        gMissing = [gMissing; Meth ~= 0]; %#ok<AGROW>
        nInterp = nInterp + sum(Meth(:) == 1);
        nFallback = nFallback + sum(Meth(:) == 2);
        nMissBefore = nMissBefore + sum(Meth(:) ~= 0);
    end

    % ---- building static gaps: median over buildings
    yearFill = median_omitnan(bYear(:)); if isnan(yearFill), yearFill = 0; end
    floorFill = median_omitnan(bFloor(:)); if isnan(floorFill), floorFill = 0; end

    % ---- assemble output (train order)
    cols = struct();
    cols.timestamp_local = cell(n, 1);
    cols.primary_use = cell(n, 1);
    numNames = setdiff(outNames, {'timestamp_local', 'primary_use'}, 'stable');
    for c = 1:numel(numNames)
        cols.(numNames{c}) = zeros(n, 1);
    end
    for k = 1:n
        jb = tMeta(k);
        s = bSite(jb);
        cols.timestamp_local{k} = format_hours(tH(k));
        cols.building_id(k) = tB(k);
        cols.meter(k) = tM(k);
        cols.site_id(k) = s;
        cols.primary_use{k} = bUse{jb};
        cols.square_feet(k) = bSqft(jb);
        yv = bYear(jb); cols.was_missing_year_built(k) = isnan(yv);
        if isnan(yv), yv = yearFill; end
        cols.year_built(k) = yv;
        fv = bFloor(jb); cols.was_missing_floor_count(k) = isnan(fv);
        if isnan(fv), fv = floorFill; end
        cols.floor_count(k) = fv;
        cols.meter_reading(k) = tY(k);
        cols.meter_reading_log1p(k) = log1p(tY(k));
        jg = find(gSite == s & gHour == tH(k), 1);
        for c = 1:nw
            cols.(W{c})(k) = gFilled(jg, c);
            cols.(['was_missing_' W{c}])(k) = gMissing(jg, c);
        end
    end

    comp = compression_table(cols, outNames, n);
    memBefore = sum([comp.before_bytes]);
    memAfter = sum([comp.after_bytes]);

    res.names = outNames;
    res.columns = cols;
    res.n_rows = n;
    res.n_buildings = numel(unique(tB));
    res.n_sites = numel(sites);
    res.n_series = size(unique([tB tM], 'rows'), 1);
    res.sites = sites;
    res.offsets = arrayfun(@(s) offVals(offSites == s), sites);
    res.max_gap_hours = max_gap;
    res.weather_missing_before = nMissBefore;
    res.weather_interpolated = nInterp;
    res.weather_fallback_filled = nFallback;
    res.weather_absent_rows = nAbsent;
    res.building_missing_year_built = sum(isnan(bYear));
    res.building_missing_floor_count = sum(isnan(bFloor));
    res.building_fill_year_built = yearFill;
    res.building_fill_floor_count = floorFill;
    res.meter_reading_mean = mean(cols.meter_reading);
    res.log1p_mean = mean(cols.meter_reading_log1p);
    res.compression = comp;
    res.mem_before_bytes = memBefore;
    res.mem_after_bytes = memAfter;
    res.mem_ratio = memAfter / memBefore;
    res.weather_site = wSite;
    res.weather_local_hour = wLoc;
    res.weather_values = wVals;
    res.grid_site = gSite;
    res.grid_hour = gHour;
    res.grid_filled = gFilled;
    res.grid_method = gMethod;
    res.summary = format_summary(res);

    if ~isempty(p.Results.output_csv)
        write_output_csv(res, p.Results.output_csv);
    end
    if ~isempty(p.Results.output_png)
        render_figure(res, p.Results.output_png);
    end
end

% ============================================================================= helpers
function [header, rows] = read_csv_cells(path)
%READ_CSV_CELLS Read a CSV as trimmed text cells; blank lines skipped. rows is a cell of row cells.
    fid = fopen(path, 'r');
    if fid < 0
        error('ashrae_meter_weather_loader:file', 'cannot open %s', path);
    end
    cleaner = onCleanup(@() fclose(fid));
    header = {};
    rows = {};
    while true
        line = fgetl(fid);
        if ~ischar(line)
            break;
        end
        if isempty(header) && numel(line) >= 3 && all(double(line(1:3)) == [239 187 191])
            line = line(4:end);   % strip UTF-8 BOM
        end
        if isempty(strtrim(line))
            continue;
        end
        parts = strsplit(line, ',', 'CollapseDelimiters', false);
        parts = cellfun(@strtrim, parts, 'UniformOutput', false);
        if isempty(header)
            header = parts;
        else
            if numel(parts) < numel(header)
                parts(end+1:numel(header)) = {''};
            end
            rows{end+1} = parts; %#ok<AGROW>
        end
    end
    if isempty(header)
        error('ashrae_meter_weather_loader:empty', '%s is empty', path);
    end
end

function idx = header_index(header, required, name)
    idx = zeros(1, numel(required));
    miss = {};
    for k = 1:numel(required)
        j = find(strcmp(header, required{k}), 1);
        if isempty(j)
            miss{end+1} = required{k}; %#ok<AGROW>
        else
            idx(k) = j;
        end
    end
    if ~isempty(miss)
        error('ashrae_meter_weather_loader:header', '%s is missing columns: %s', name, strjoin(miss, ', '));
    end
end

function v = to_int(text, what)
    v = str2double(text);
    if isnan(v) || v ~= floor(v)
        error('ashrae_meter_weather_loader:int', '%s must be an integer, got ''%s''', what, text);
    end
end

function v = num_or_nan(text)
    t = strtrim(text);
    if isempty(t) || any(strcmpi(t, {'nan', 'na', 'null', 'none'}))
        v = NaN;
        return;
    end
    v = str2double(t);
    if isnan(v)
        error('ashrae_meter_weather_loader:num', 'not a number: ''%s''', text);
    end
end

function m = median_omitnan(x)
    x = x(~isnan(x));
    if isempty(x)
        m = NaN;
    else
        m = median(x);
    end
end

function [v, method] = fill_series(col, max_gap, fallback)
%FILL_SERIES Interior gaps of length <= max_gap: linear in time; other gaps: fallback.
%   method: 0 observed, 1 interpolated, 2 fallback.
    v = col(:);
    method = zeros(size(v));
    method(isnan(v)) = -1;
    n = numel(v);
    i = 1;
    while i <= n
        if ~isnan(v(i))
            i = i + 1;
            continue;
        end
        j = i;
        while j <= n && isnan(v(j))
            j = j + 1;
        end
        gapLen = j - i;
        if i > 1 && j <= n && gapLen <= max_gap
            left = v(i - 1);
            right = v(j);
            for k = i:(j - 1)
                v(k) = left + (right - left) * (k - (i - 1)) / (j - (i - 1));
                method(k) = 1;
            end
        end
        i = j;
    end
    rest = isnan(v);
    v(rest) = fallback;
    method(rest) = 2;
end

% ---- proleptic Gregorian calendar <-> days since 1970-01-01 (integer arithmetic)
function z = days_from_civil(y, m, d)
    if m <= 2
        y = y - 1;
    end
    era = floor(y / 400);
    yoe = y - era * 400;
    if m > 2
        mp = m - 3;
    else
        mp = m + 9;
    end
    doy = floor((153 * mp + 2) / 5) + d - 1;
    doe = yoe * 365 + floor(yoe / 4) - floor(yoe / 100) + doy;
    z = era * 146097 + doe - 719468;
end

function [y, m, d] = civil_from_days(z)
    z = z + 719468;
    era = floor(z / 146097);
    doe = z - era * 146097;
    yoe = floor((doe - floor(doe / 1460) + floor(doe / 36524) - floor(doe / 146096)) / 365);
    y = yoe + era * 400;
    doy = doe - (365 * yoe + floor(yoe / 4) - floor(yoe / 100));
    mp = floor((5 * doy + 2) / 153);
    d = doy - floor((153 * mp + 2) / 5) + 1;
    if mp < 10
        m = mp + 3;
    else
        m = mp - 9;
    end
    if m <= 2
        y = y + 1;
    end
end

function nd = days_in_month(y, m)
    if m == 2
        if (mod(y, 4) == 0 && mod(y, 100) ~= 0) || mod(y, 400) == 0
            nd = 29;
        else
            nd = 28;
        end
    elseif any(m == [4 6 9 11])
        nd = 30;
    else
        nd = 31;
    end
end

function h = parse_timestamp_hours(text)
    s = strrep(strtrim(text), 'T', ' ');
    parts = strsplit(s, ' ');
    ok = numel(parts) == 2;
    if ok
        dp = strsplit(parts{1}, '-');
        tp = strsplit(parts{2}, ':');
        ok = numel(dp) == 3 && numel(tp) >= 1;
    end
    if ok
        y = str2double(dp{1}); m = str2double(dp{2}); d = str2double(dp{3});
        hh = str2double(tp{1});
        mm = 0; ss = 0;
        if numel(tp) > 1, mm = str2double(tp{2}); end
        if numel(tp) > 2, ss = str2double(tp{3}); end
        ok = all(~isnan([y m d hh mm ss]));
    end
    if ~ok
        error('ashrae_meter_weather_loader:time', 'bad timestamp ''%s''; expected yyyy-mm-dd HH:MM:SS', text);
    end
    if m < 1 || m > 12 || d < 1 || d > days_in_month(y, m) || hh < 0 || hh > 23
        error('ashrae_meter_weather_loader:time', 'bad timestamp ''%s''; date or hour out of range', text);
    end
    if mm ~= 0 || ss ~= 0
        error('ashrae_meter_weather_loader:time', 'timestamp ''%s'' is not on the hour', text);
    end
    h = days_from_civil(y, m, d) * 24 + hh;
end

function s = format_hours(h)
    days = floor(h / 24);
    hh = h - days * 24;
    [y, m, d] = civil_from_days(days);
    s = sprintf('%04d-%02d-%02d %02d:00:00', y, m, d, hh);
end

% ---- compression estimate
function comp = compression_table(cols, outNames, n)
%   before: numeric 8 bytes/row; strings = UTF-8 bytes.
%   after:  integer-valued numeric -> smallest signed int; other numeric -> float32;
%           timestamp_local unchanged; primary_use -> categorical codes + dictionary of labels.
    width = struct('int8', 1, 'int16', 2, 'int32', 4, 'int64', 8, 'float32', 4, 'float64', 8);
    comp = struct('column', {}, 'before_dtype', {}, 'after_dtype', {}, 'before_bytes', {}, 'after_bytes', {});
    for k = 1:numel(outNames)
        name = outNames{k};
        e.column = name;
        if strcmp(name, 'timestamp_local') || strcmp(name, 'primary_use')
            before = 0;
            for i = 1:n
                before = before + numel(unicode2native(cols.(name){i}, 'UTF-8'));
            end
            e.before_dtype = 'string';
            if strcmp(name, 'primary_use')
                labels = unique(cols.primary_use);
                if numel(labels) <= 127, cd_ = 'int8'; else, cd_ = 'int16'; end
                dict = 0;
                for i = 1:numel(labels)
                    dict = dict + numel(unicode2native(labels{i}, 'UTF-8'));
                end
                e.after_dtype = ['category(' cd_ ')'];
                e.after_bytes = n * width.(cd_) + dict;
            else
                e.after_dtype = 'string';
                e.after_bytes = before;
            end
            e.before_bytes = before;
        else
            x = cols.(name);
            if all(isfinite(x)) && all(x == round(x))
                lo = min(x); hi = max(x);
                if lo >= -128 && hi <= 127
                    dt = 'int8';
                elseif lo >= -32768 && hi <= 32767
                    dt = 'int16';
                elseif lo >= -2147483648 && hi <= 2147483647
                    dt = 'int32';
                else
                    dt = 'int64';
                end
            else
                dt = 'float32';
            end
            e.before_dtype = 'float64';
            e.after_dtype = dt;
            e.before_bytes = 8 * n;
            e.after_bytes = width.(dt) * n;
        end
        comp(end+1) = e; %#ok<AGROW>
    end
end

function s = format_summary(res)
    parts = cell(1, numel(res.sites));
    for k = 1:numel(res.sites)
        parts{k} = sprintf('site%d=%+d', res.sites(k), res.offsets(k));
    end
    lines = {
        sprintf('n_rows=%d n_buildings=%d n_sites=%d n_series=%d', res.n_rows, res.n_buildings, res.n_sites, res.n_series), ...
        ['utc_offset_hours: ' strjoin(parts, ' ')], ...
        sprintf(['weather_missing_cells_before=%d interpolated=%d median_filled=%d after=0 ' ...
                 'absent_weather_rows=%d'], res.weather_missing_before, res.weather_interpolated, ...
                 res.weather_fallback_filled, res.weather_absent_rows), ...
        sprintf('building_missing: year_built=%d (fill %s) floor_count=%d (fill %s)', ...
                 res.building_missing_year_built, g_fmt(res.building_fill_year_built), ...
                 res.building_missing_floor_count, g_fmt(res.building_fill_floor_count)), ...
        sprintf('meter_reading_mean=%.4f log1p_mean=%.4f', res.meter_reading_mean, res.log1p_mean), ...
        sprintf('mem_before_bytes=%d mem_after_bytes=%d mem_ratio=%.4f', res.mem_before_bytes, ...
                 res.mem_after_bytes, res.mem_ratio)};
    s = strjoin(lines, newline);
end

function s = g_fmt(x)
%G_FMT Like Python's format(x, 'g') for the small values used here.
    if x == round(x)
        s = sprintf('%d', x);
    else
        s = regexprep(sprintf('%.6g', x), '0+$', '');
    end
end

function write_output_csv(res, path)
    d = fileparts(path);
    if ~isempty(d) && exist(d, 'dir') ~= 7
        mkdir(d);
    end
    fid = fopen(path, 'w');
    if fid < 0
        error('ashrae_meter_weather_loader:file', 'cannot write %s', path);
    end
    cleaner = onCleanup(@() fclose(fid));
    fprintf(fid, '%s\n', strjoin(res.names, ','));
    cols = res.columns;
    for i = 1:res.n_rows
        cells = cell(1, numel(res.names));
        for k = 1:numel(res.names)
            name = res.names{k};
            if strcmp(name, 'timestamp_local') || strcmp(name, 'primary_use')
                cells{k} = cols.(name){i};
            elseif any(strcmp(name, {'building_id', 'meter', 'site_id'})) || strncmp(name, 'was_missing_', 12)
                cells{k} = sprintf('%d', cols.(name)(i));
            else
                v = cols.(name)(i);
                if any(strcmp(name, {'square_feet', 'year_built', 'floor_count'})) && v == round(v)
                    cells{k} = sprintf('%d', v);
                elseif any(strcmp(name, {'meter_reading', 'meter_reading_log1p'}))
                    cells{k} = sprintf('%.6f', v);
                else
                    cells{k} = sprintf('%.4f', v);
                end
            end
        end
        fprintf(fid, '%s\n', strjoin(cells, ','));
    end
end

function render_figure(res, path)
    W = {'air_temperature', 'cloud_coverage', 'dew_temperature', 'precip_depth_1_hr', ...
         'sea_level_pressure', 'wind_direction', 'wind_speed'};
    [~, kbest] = max(abs(res.offsets));   % sites ascending: first max = smallest site id on ties
    site = res.sites(kbest);
    off = res.offsets(kbest);
    fig = figure('Visible', 'off', 'Position', [100 100 1200 420]);
    subplot(1, 2, 1);
    hod = 0:23;
    plot(hod, diurnal_by_clock(res, site, off, 'utc'), 'o--', 'Color', [0.5 0.5 0.5]); hold on;
    plot(hod, diurnal_by_clock(res, site, off, 'local'), 's-', 'Color', [0.84 0.15 0.16]);
    xlabel('hour of day'); ylabel('mean air temperature (deg C)');
    set(gca, 'XTick', 0:3:23); xlim([-0.5 23.5]); grid on;
    title(sprintf('Site %d: weather timestamps are UTC, meter timestamps are local', site));
    legend({'binned by weather-file clock (UTC)', sprintf('binned by local time (UTC%+d h)', off)}, ...
           'Location', 'best', 'FontSize', 8);

    subplot(1, 2, 2);
    s0 = res.sites(1);
    cI = find(strcmp(W, 'cloud_coverage'));
    sel = find(res.grid_site == s0);
    [gh, ord] = sort(res.grid_hour(sel));
    sel = sel(ord);
    filled = res.grid_filled(sel, cI);
    meth = res.grid_method(sel, cI);
    x = (0:numel(sel) - 1)';
    plot(x, filled, '-', 'Color', [0.12 0.47 0.71]); hold on;
    plot(x(meth == 0), filled(meth == 0), 'o', 'Color', [0.12 0.47 0.71], 'MarkerSize', 4);
    plot(x(meth == 1), filled(meth == 1), '^', 'Color', [0.17 0.63 0.17], 'MarkerSize', 7);
    plot(x(meth == 2), filled(meth == 2), 'x', 'Color', [1 0.5 0.05], 'MarkerSize', 7);
    step = max(1, floor(numel(sel) / 6));
    ticks = x(1:step:end);
    labels = cell(1, numel(ticks));
    for k = 1:numel(ticks)
        t = format_hours(gh(ticks(k) + 1));
        labels{k} = t(6:13);
    end
    set(gca, 'XTick', ticks, 'XTickLabel', labels, 'FontSize', 8); grid on;
    xlabel('local time (mm-dd hh)'); ylabel('cloud coverage (okta)');
    title(sprintf('Site %d: cloud coverage gaps before / after filling', s0));
    legend({'after filling', 'observed', sprintf('linear interp (gap <= %d h)', res.max_gap_hours), ...
            'site median (long / edge gap)'}, 'Location', 'best', 'FontSize', 8);
    d = fileparts(path);
    if ~isempty(d) && exist(d, 'dir') ~= 7
        mkdir(d);
    end
    saveas(fig, path);
    close(fig);
end

function m = diurnal_by_clock(res, site, off, clock)
    sums = zeros(1, 24); cnt = zeros(1, 24);
    for k = 1:numel(res.weather_site)
        if res.weather_site(k) ~= site || isnan(res.weather_values(k, 1))
            continue;
        end
        h = res.weather_local_hour(k);
        if strcmp(clock, 'utc')
            h = h - off;
        end
        b = mod(h, 24) + 1;
        sums(b) = sums(b) + res.weather_values(k, 1);
        cnt(b) = cnt(b) + 1;
    end
    m = sums ./ cnt;
    m(cnt == 0) = NaN;
end
