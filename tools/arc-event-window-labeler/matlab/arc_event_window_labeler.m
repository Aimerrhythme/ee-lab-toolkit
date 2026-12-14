function result = arc_event_window_labeler(waveformPath, eventsPath, varargin)
%ARC_EVENT_WINDOW_LABELER Label fixed windows from IAED-style event stamps.
%   result = arc_event_window_labeler(waveformCsv, eventsPath, ...
%       'window_size', 1000, 'stride', 1000, 'f_line', 50, ...
%       'label_rule', 'center', 'min_purity', 0, 'record_index', 0)
%   Format 1 columns: start load arc extinction end.
%   Format 2 columns: start load arc1 extinction1 arc2 extinction2 load_off end.
%   record_index is 0-based. A window is arcing only when its chosen state is
%   arcing; center uses sample start+floor(window/2), majority uses the most
%   common state and breaks ties toward the center sample.
%   Base MATLAB / Octave, no toolbox. Does not read Intever recordings.
    waveformPath = char(waveformPath);
    eventsPath = char(eventsPath);
    p = inputParser;
    p.FunctionName = 'arc_event_window_labeler';
    addParameter(p, 'fs', []);
    addParameter(p, 'window_size', 1000);
    addParameter(p, 'stride', []);
    addParameter(p, 'f_line', 50);
    addParameter(p, 'label_rule', 'center');
    addParameter(p, 'min_purity', 0);
    addParameter(p, 'record_index', 0);
    addParameter(p, 'output_csv', '');
    addParameter(p, 'output_png', '');
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    o = p.Results;

    rule = lower(strtrim(char(o.label_rule)));
    if ~any(strcmp(rule, {'center', 'majority'}))
        error('arc_event_window_labeler:label_rule', 'label_rule must be center or majority');
    end
    windowSize = local_as_int('window_size', o.window_size, 4);
    if isempty(o.stride)
        stride = windowSize;
    else
        stride = local_as_int('stride', o.stride, 1);
    end
    minPurity = double(o.min_purity);
    if ~(isfinite(minPurity) && minPurity >= 0 && minPurity <= 1)
        error('arc_event_window_labeler:min_purity', 'min_purity must be between 0 and 1');
    end
    fLine = double(o.f_line);
    if ~(isfinite(fLine) && fLine > 0)
        error('arc_event_window_labeler:f_line', 'f_line must be positive');
    end
    recordIndex = local_as_int('record_index', o.record_index, 0);

    wave = local_load_waveform(waveformPath, o.fs);
    events = local_load_events(eventsPath, recordIndex);
    n = numel(wave.t);
    fs = wave.fs;
    if fLine >= fs / 2
        error('arc_event_window_labeler:f_line', 'f_line must be below the Nyquist frequency');
    end
    if windowSize > n
        error('arc_event_window_labeler:window_size', 'window_size must be <= the number of samples');
    end

    t0 = wave.t(1);
    k = zeros(1, numel(events.times));
    for i = 1:numel(events.times)
        k(i) = local_rint((events.times(i) - t0) * fs);
    end
    [codes, arcRanges] = local_paint(n, events.event_format, k);
    if events.event_format == 1
        arcIntervals = [events.times(3), events.times(4)];
    else
        arcIntervals = [events.times(3), events.times(4); events.times(5), events.times(6)];
    end

    stateNames = local_state_names();
    nCand = 0;
    kept = {};
    for start0 = 0:stride:(n - windowSize)
        nCand = nCand + 1;
        [stateCode, arcFrac, mixed] = local_window_state(codes, start0, windowSize, rule);
        purity = max(arcFrac, 1 - arcFrac);
        if purity + 1e-12 < minPurity
            continue;
        end
        slT = wave.t(start0 + 1:start0 + windowSize);
        slV = wave.voltage(start0 + 1:start0 + windowSize);
        slI = wave.current(start0 + 1:start0 + windowSize);
        center0 = start0 + floor(windowSize / 2);
        row = local_blank_window();
        row.window_index = nCand - 1;
        row.start_sample = start0;
        row.center_sample = center0;
        row.t_start_s = wave.t(start0 + 1);
        row.t_center_s = wave.t(center0 + 1);
        row.t_end_s = t0 + (start0 + windowSize) / fs;
        if stateCode == 3
            row.label = 1;
            row.label_name = 'arcing';
        else
            row.label = 0;
            row.label_name = 'normal';
        end
        row.state = stateNames{stateCode + 1};
        row.arc_frac = arcFrac;
        row.mixed = mixed;
        row.rms_v = local_rms(slV);
        row.rms_i = local_rms(slI);
        row.i_crest = local_crest(slI);
        row.residual_ratio = local_residual(slT, slI, fLine);
        kept{end + 1} = row; %#ok<AGROW>
    end
    if isempty(kept)
        windows = repmat(local_blank_window(), 0, 1);
    else
        windows = [kept{:}];
    end

    stateCounts = struct();
    for s = 1:numel(stateNames)
        stateCounts.(stateNames{s}) = 0;
    end
    nNormal = 0;
    nArcing = 0;
    nMixed = 0;
    for i = 1:numel(windows)
        stateCounts.(windows(i).state) = stateCounts.(windows(i).state) + 1;
        nMixed = nMixed + windows(i).mixed;
        if windows(i).label == 1
            nArcing = nArcing + 1;
        else
            nNormal = nNormal + 1;
        end
    end
    [pureLoadN, pureLoadRms, pureLoadRes] = local_pure_mean(windows, 'load');
    [pureArcN, pureArcRms, pureArcRes] = local_pure_mean(windows, 'arcing');
    compareNormal = local_first(windows, 1);
    if compareNormal < 0
        compareNormal = local_first(windows, 2);
    end
    compareArcing = local_first(windows, 3);
    if compareArcing < 0
        compareArcing = local_first(windows, 4);
    end

    result = struct();
    result.fs = fs;
    result.n = n;
    result.event_format = events.event_format;
    result.label_rule = rule;
    result.window_size = windowSize;
    result.stride = stride;
    result.min_purity = minPurity;
    result.f_line = fLine;
    result.record_index = events.record_index;
    result.columns = events.columns;
    result.times = events.times;
    result.t = wave.t;
    result.voltage = wave.voltage;
    result.current = wave.current;
    result.state_codes = codes;
    result.arc_intervals = arcIntervals;
    result.arc_sample_ranges = arcRanges;
    result.windows = windows;
    result.n_candidates = nCand;
    result.n_windows = numel(windows);
    result.n_normal = nNormal;
    result.n_arcing = nArcing;
    result.n_mixed = nMixed;
    result.n_dropped = nCand - numel(windows);
    result.state_counts = stateCounts;
    result.pure_load_n = pureLoadN;
    result.pure_arcing_n = pureArcN;
    result.pure_load_rms_i = pureLoadRms;
    result.pure_arcing_rms_i = pureArcRms;
    result.pure_load_residual = pureLoadRes;
    result.pure_arcing_residual = pureArcRes;
    result.compare_normal = compareNormal;
    result.compare_arcing = compareArcing;
    result.compare_normal_residual = local_residual_at(windows, compareNormal);
    result.compare_arcing_residual = local_residual_at(windows, compareArcing);
    result.summary = local_summary(result);
    outCsv = local_char(o.output_csv);
    outPng = local_char(o.output_png);
    if ~isempty(outCsv)
        local_write_csv(outCsv, windows);
    end
    showFig = logical(o.show);
    if numel(showFig) ~= 1
        showFig = showFig(1);
    end
    if ~isempty(outPng) || showFig
        local_plot(result, outPng, showFig);
    end
end

function k = local_rint(x)
% numpy.rint: round half to even so event indices match the Python tool.
    ax = abs(x);
    base = floor(ax);
    frac = ax - base;
    if abs(frac - 0.5) <= 1e-10
        if mod(base, 2) == 0
            mag = base;
        else
            mag = base + 1;
        end
    else
        mag = round(ax);
    end
    if x < 0
        k = -mag;
    else
        k = mag;
    end
end

function n = local_as_int(name, value, minimum)
    if ~(isscalar(value) && isnumeric(value) && isfinite(value) && abs(value - round(value)) < 1e-8)
        error('arc_event_window_labeler:integer', '%s must be an integer', name);
    end
    n = round(value);
    if n < minimum
        error('arc_event_window_labeler:integer', '%s must be >= %d', name, minimum);
    end
end

function text = local_char(value)
    text = '';
    if isempty(value)
        return;
    end
    text = char(value);
end

function names = local_state_names()
    names = {'before', 'idle', 'load', 'arcing', 'recovered', 'off', 'after'};
end

function cols = local_format_columns(fmt)
    if fmt == 1
        cols = {'start', 'load', 'arc', 'extinction', 'end'};
    else
        cols = {'start', 'load', 'arc1', 'extinction1', 'arc2', 'extinction2', 'load_off', 'end'};
    end
end

function [header, data] = local_read_table(path)
    fid = fopen(path, 'r');
    if fid < 0
        error('arc_event_window_labeler:io', 'cannot open %s', path);
    end
    raw = fread(fid, '*char')';
    fclose(fid);
    if isempty(raw)
        error('arc_event_window_labeler:empty', 'empty: no numeric rows in %s', path);
    end
    if double(raw(1)) == 65279
        raw = raw(2:end);
    end
    raw = strrep(raw, sprintf('\r'), '');
    lines = strsplit(raw, sprintf('\n'));
    header = {};
    collected = cell(numel(lines), 1);
    nRows = 0;
    width = 0;
    for i = 1:numel(lines)
        line = strtrim(lines{i});
        if isempty(line)
            continue;
        end
        if line(1) == '#' || line(1) == '%'
            continue;
        end
        parts = local_tokens(line);
        if isempty(parts)
            continue;
        end
        if ~local_all_numeric(parts)
            if isempty(header) && nRows == 0
                header = parts;
                continue;
            end
            error('arc_event_window_labeler:parse', 'could not parse numeric row in %s', path);
        end
        vals = zeros(1, numel(parts));
        for c = 1:numel(parts)
            vals(c) = str2double(parts{c});
        end
        if width == 0
            width = numel(vals);
        elseif numel(vals) ~= width
            error('arc_event_window_labeler:columns', 'columns: ragged row in %s', path);
        end
        nRows = nRows + 1;
        collected{nRows} = vals;
    end
    if nRows == 0
        error('arc_event_window_labeler:empty', 'empty: no numeric rows in %s', path);
    end
    data = zeros(nRows, width);
    for i = 1:nRows
        data(i, :) = collected{i};
    end
    if any(~isfinite(data(:)))
        error('arc_event_window_labeler:values', 'non-finite values in %s', path);
    end
end

function parts = local_tokens(line)
    if ~isempty(strfind(line, ',')) %#ok<STREMP>
        parts = strsplit(line, ',');
    else
        parts = regexp(line, '\s+', 'split');
    end
    parts = strtrim(parts);
    parts = parts(~cellfun(@isempty, parts));
end

function tf = local_all_numeric(parts)
    tf = true;
    for i = 1:numel(parts)
        v = str2double(parts{i});
        if isnan(v)
            token = lower(strtrim(parts{i}));
            if ~(strcmp(token, 'nan') || strcmp(token, '+nan') || strcmp(token, '-nan'))
                tf = false;
                return;
            end
        end
    end
end

function [fmt, cols, times] = local_align(header, row)
    names = cell(1, numel(header));
    for i = 1:numel(header)
        names{i} = lower(strtrim(header{i}));
    end
    if numel(unique(names)) ~= numel(names)
        error('arc_event_window_labeler:format', 'format: duplicate event column names');
    end
    for fmtTry = [1, 2]
        colsTry = local_format_columns(fmtTry);
        if numel(colsTry) == numel(names) && isempty(setxor(colsTry, names))
            times = zeros(1, numel(colsTry));
            for i = 1:numel(colsTry)
                times(i) = row(find(strcmp(names, colsTry{i}), 1));
            end
            fmt = fmtTry;
            cols = colsTry;
            return;
        end
    end
    error('arc_event_window_labeler:format', ...
        'format: expected columns start, load, arc, extinction, end or start, load, arc1, extinction1, arc2, extinction2, load_off, end');
end

function events = local_load_events(path, recordIndex)
    [header, data] = local_read_table(path);
    if recordIndex >= size(data, 1)
        error('arc_event_window_labeler:record_index', ...
            'record_index %d is outside 0..%d', recordIndex, size(data, 1) - 1);
    end
    row = data(recordIndex + 1, :);
    if isempty(header)
        if numel(row) == 5
            fmt = 1;
        elseif numel(row) == 8
            fmt = 2;
        else
            error('arc_event_window_labeler:format', ...
                'format: expected 5 columns (start load arc extinction end) or 8 columns (format 2)');
        end
        cols = local_format_columns(fmt);
        times = row;
    else
        [fmt, cols, times] = local_align(header, row);
    end
    if any(diff(times) <= 0)
        error('arc_event_window_labeler:events', 'event times must be strictly increasing');
    end
    events = struct();
    events.event_format = fmt;
    events.columns = cols;
    events.times = times(:).';
    events.record_index = recordIndex;
    events.n_records = size(data, 1);
end

function idx = local_pick(header, aliases)
    idx = [];
    if isempty(header)
        return;
    end
    names = cell(1, numel(header));
    for i = 1:numel(header)
        names{i} = lower(strtrim(header{i}));
    end
    for i = 1:numel(aliases)
        j = find(strcmp(names, aliases{i}), 1);
        if ~isempty(j)
            idx = j;
            return;
        end
    end
end

function wave = local_load_waveform(path, fsIn)
    [header, data] = local_read_table(path);
    if isempty(header)
        if size(data, 2) == 3
            it = 1;
            iv = 2;
            ic = 3;
        elseif size(data, 2) == 2
            it = [];
            iv = 1;
            ic = 2;
        else
            error('arc_event_window_labeler:columns', 'columns: expected t,v,i or v,i');
        end
    else
        iv = local_pick(header, {'voltage_v', 'voltage', 'u_v', 'u', 'v'});
        ic = local_pick(header, {'current_a', 'current', 'i_a', 'i'});
        it = local_pick(header, {'t_s', 'time_s', 'time', 't'});
        if isempty(iv) || isempty(ic)
            error('arc_event_window_labeler:columns', ...
                'missing column voltage or current; found %s', strjoin(header, ','));
        end
    end
    voltage = data(:, iv);
    current = data(:, ic);
    n = numel(voltage);
    if n < 4
        error('arc_event_window_labeler:length', 'waveform needs at least 4 samples');
    end
    if isempty(it)
        if isempty(fsIn)
            error('arc_event_window_labeler:fs', 'fs is required when the waveform has no time column');
        end
        fs = double(fsIn);
        if ~(isfinite(fs) && fs > 0)
            error('arc_event_window_labeler:fs', 'fs must be positive');
        end
        t = (0:n - 1)' / fs;
    else
        t = data(:, it);
        dt = diff(t);
        if any(dt <= 0)
            error('arc_event_window_labeler:time', 'time column must be strictly increasing');
        end
        fs = 1 / median(dt);
        if ~isempty(fsIn)
            fsGiven = double(fsIn);
            if ~(isfinite(fsGiven) && fsGiven > 0)
                error('arc_event_window_labeler:fs', 'fs must be positive');
            end
            if abs(fsGiven - fs) / fs > 1e-3
                error('arc_event_window_labeler:fs', 'fs does not match the time column');
            end
        end
        idx = round((t - t(1)) * fs);
        if idx(1) ~= 0 || any(idx ~= (0:n - 1)')
            error('arc_event_window_labeler:time', ...
                'time column is not a uniform grid at the inferred sampling rate');
        end
    end
    wave = struct();
    wave.t = t(:);
    wave.voltage = voltage(:);
    wave.current = current(:);
    wave.fs = fs;
end

function [codes, arcRanges] = local_paint(n, fmt, k)
    if any(diff(k) <= 0)
        error('arc_event_window_labeler:events', 'event times collapse onto the same sample');
    end
    if k(1) < 0 || k(end) > n
        error('arc_event_window_labeler:events', 'event times are outside the waveform');
    end
    codes = 6 * ones(n, 1);
    if k(1) > 0
        codes(1:k(1)) = 0;
    end
    if fmt == 1
        spans = [k(1), k(2), 1; k(2), k(3), 2; k(3), k(4), 3; k(4), k(5), 4];
        arcRanges = [k(3), k(4)];
    else
        spans = [k(1), k(2), 1; k(2), k(3), 2; k(3), k(4), 3; k(4), k(5), 2; ...
            k(5), k(6), 3; k(6), k(7), 4; k(7), k(8), 5];
        arcRanges = [k(3), k(4); k(5), k(6)];
    end
    for i = 1:size(spans, 1)
        a = spans(i, 1);
        b = spans(i, 2);
        if b > a
            codes(a + 1:b) = spans(i, 3);
        end
    end
end

function [stateCode, arcFrac, mixed] = local_window_state(codes, start0, w, rule)
    sl = codes(start0 + 1:start0 + w);
    centerCode = codes(start0 + floor(w / 2) + 1);
    if strcmp(rule, 'center')
        stateCode = centerCode;
    else
        counts = zeros(7, 1);
        for c = 0:6
            counts(c + 1) = sum(sl == c);
        end
        winners = find(counts == max(counts)) - 1;
        if any(winners == centerCode)
            stateCode = centerCode;
        else
            stateCode = winners(1);
        end
    end
    arcFrac = sum(sl == 3) / w;
    mixed = double(arcFrac > 1e-12 && arcFrac < 1 - 1e-12);
end

function r = local_rms(x)
    x = x(:);
    r = sqrt(mean(x .* x));
end

function c = local_crest(x)
    level = local_rms(x);
    if level < 1e-15
        c = 0;
    else
        c = max(abs(x(:))) / level;
    end
end

function ratio = local_residual(tt, ii, fLine)
    level = local_rms(ii);
    if level < 1e-15
        ratio = 0;
        return;
    end
    w = 2 * pi * fLine;
    tt = tt(:);
    ii = ii(:);
    design = [sin(w * tt), cos(w * tt), ones(numel(tt), 1)];
    ata = design' * design;
    if rcond(ata) < 1e-12
        error('arc_event_window_labeler:fit', 'residual fit failed');
    end
    coef = ata \ (design' * ii);
    resid = ii - design * coef;
    ratio = local_rms(resid) / level;
end

function w = local_blank_window()
    w = struct( ...
        'window_index', 0, 'start_sample', 0, 'center_sample', 0, ...
        't_start_s', 0, 't_center_s', 0, 't_end_s', 0, ...
        'label', 0, 'label_name', '', 'state', '', ...
        'arc_frac', 0, 'mixed', 0, 'rms_v', 0, 'rms_i', 0, ...
        'i_crest', 0, 'residual_ratio', 0);
end

function [cnt, meanRms, meanRes] = local_pure_mean(windows, stateName)
    rmsVals = [];
    resVals = [];
    for i = 1:numel(windows)
        if strcmp(windows(i).state, stateName) && windows(i).mixed == 0
            rmsVals(end + 1) = windows(i).rms_i; %#ok<AGROW>
            resVals(end + 1) = windows(i).residual_ratio; %#ok<AGROW>
        end
    end
    cnt = numel(rmsVals);
    if cnt == 0
        meanRms = NaN;
        meanRes = NaN;
    else
        meanRms = mean(rmsVals);
        meanRes = mean(resVals);
    end
end

function idx = local_first(windows, mode)
    idx = -1;
    for i = 1:numel(windows)
        w = windows(i);
        if mode == 1
            hit = strcmp(w.state, 'load') && w.mixed == 0;
        elseif mode == 2
            hit = w.label == 0;
        elseif mode == 3
            hit = strcmp(w.state, 'arcing') && w.mixed == 0;
        else
            hit = w.label == 1;
        end
        if hit
            idx = w.window_index;
            return;
        end
    end
end

function v = local_residual_at(windows, index)
    v = NaN;
    if index < 0
        return;
    end
    for i = 1:numel(windows)
        if windows(i).window_index == index
            v = windows(i).residual_ratio;
            return;
        end
    end
end

function s = local_num(v)
    if ~isfinite(v)
        s = 'nan';
    else
        s = sprintf('%.4f', v);
    end
end

function s = local_idx(v)
    if v < 0
        s = 'none';
    else
        s = sprintf('%d', v);
    end
end

function text = local_summary(result)
    bits = '';
    for i = 1:numel(result.columns)
        if i > 1
            bits = [bits, ' ']; %#ok<AGROW>
        end
        bits = [bits, sprintf('%s=%.4f', result.columns{i}, result.times(i))]; %#ok<AGROW>
    end
    sc = result.state_counts;
    stateBits = sprintf('before=%d idle=%d load=%d arcing=%d recovered=%d off=%d after=%d', ...
        sc.before, sc.idle, sc.load, sc.arcing, sc.recovered, sc.off, sc.after);
    lines = {};
    lines{end + 1} = sprintf('format=%d rule=%s fs=%.1f Hz n=%d window=%d stride=%d f_line=%.1f', ...
        result.event_format, result.label_rule, result.fs, result.n, result.window_size, ...
        result.stride, result.f_line); %#ok<AGROW>
    lines{end + 1} = ['events ', bits]; %#ok<AGROW>
    lines{end + 1} = sprintf('candidates=%d windows=%d normal=%d arcing=%d mixed=%d dropped=%d', ...
        result.n_candidates, result.n_windows, result.n_normal, result.n_arcing, ...
        result.n_mixed, result.n_dropped); %#ok<AGROW>
    lines{end + 1} = ['states ', stateBits]; %#ok<AGROW>
    lines{end + 1} = sprintf(['compare normal_window=%s arcing_window=%s ', ...
        'normal_residual=%s arcing_residual=%s pure_load_n=%d pure_arcing_n=%d ', ...
        'pure_load_rms_i=%s pure_arcing_rms_i=%s pure_load_residual=%s pure_arcing_residual=%s'], ...
        local_idx(result.compare_normal), local_idx(result.compare_arcing), ...
        local_num(result.compare_normal_residual), local_num(result.compare_arcing_residual), ...
        result.pure_load_n, result.pure_arcing_n, ...
        local_num(result.pure_load_rms_i), local_num(result.pure_arcing_rms_i), ...
        local_num(result.pure_load_residual), local_num(result.pure_arcing_residual)); %#ok<AGROW>
    text = strjoin(lines, newline);
    if ~ischar(text)
        text = char(text);
    end
end

function local_ensure_dir(path)
    folder = fileparts(path);
    if ~isempty(folder) && ~exist(folder, 'dir')
        mkdir(folder);
    end
end

function local_write_csv(path, windows)
    local_ensure_dir(path);
    fid = fopen(path, 'w');
    if fid < 0
        error('arc_event_window_labeler:io', 'cannot write %s', path);
    end
    fprintf(fid, ['window_index,start_sample,center_sample,t_start_s,t_center_s,t_end_s,', ...
        'label,label_name,state,arc_frac,mixed,rms_v,rms_i,i_crest,residual_ratio\n']);
    for i = 1:numel(windows)
        w = windows(i);
        fprintf(fid, '%d,%d,%d,%.4f,%.4f,%.4f,%d,%s,%s,%.4f,%d,%.4f,%.4f,%.4f,%.6f\n', ...
            w.window_index, w.start_sample, w.center_sample, w.t_start_s, w.t_center_s, w.t_end_s, ...
            w.label, w.label_name, w.state, w.arc_frac, w.mixed, w.rms_v, w.rms_i, w.i_crest, ...
            w.residual_ratio);
    end
    fclose(fid);
end

function local_plot(result, outputPng, showFig)
    vis = 'off';
    if showFig
        vis = 'on';
    end
    fig = figure('Visible', vis, 'Position', [80 80 1000 860]);
    t = result.t;
    current = result.current;
    voltage = result.voltage;
    subplot(3, 1, 1);
    plot(t, current, '-', 'Color', [0.27 0.27 0.27], 'LineWidth', 0.6, 'DisplayName', 'current');
    hold on;
    yl = ylim;
    arcs = result.arc_intervals;
    for k = 1:size(arcs, 1)
        a = arcs(k, 1);
        b = arcs(k, 2);
        if k == 1
            visPatch = 'on';
            patchName = 'arcing interval';
        else
            visPatch = 'off';
            patchName = '';
        end
        patch([a, b, b, a], [yl(1), yl(1), yl(2), yl(2)], [0.839 0.153 0.157], ...
            'FaceAlpha', 0.18, 'EdgeColor', 'none', 'HandleVisibility', visPatch, ...
            'DisplayName', patchName);
    end
    names = result.columns;
    loadT = result.times(find(strcmp(names, 'load'), 1));
    plot([loadT, loadT], yl, '--', 'Color', [0.35 0.35 0.35], 'LineWidth', 0.8, 'DisplayName', 'load on');
    offIdx = find(strcmp(names, 'load_off'), 1);
    if ~isempty(offIdx)
        offT = result.times(offIdx);
        plot([offT, offT], yl, ':', 'Color', [0.35 0.35 0.35], 'LineWidth', 0.8, 'DisplayName', 'load off');
    end
    for label = [0, 1]
        xs = [];
        ys = [];
        for i = 1:numel(result.windows)
            if result.windows(i).label == label
                xs(end + 1) = result.windows(i).t_center_s; %#ok<AGROW>
                ys(end + 1) = current(result.windows(i).center_sample + 1); %#ok<AGROW>
            end
        end
        if label == 0
            name = 'normal';
            color = [0.122 0.467 0.706];
        else
            name = 'arcing';
            color = [0.839 0.153 0.157];
        end
        if ~isempty(xs)
            plot(xs, ys, 'o', 'Color', color, 'MarkerFaceColor', color, ...
                'MarkerSize', 4, 'LineStyle', 'none', 'DisplayName', name);
        end
    end
    mxs = [];
    mys = [];
    for i = 1:numel(result.windows)
        if result.windows(i).mixed
            mxs(end + 1) = result.windows(i).t_center_s; %#ok<AGROW>
            mys(end + 1) = current(result.windows(i).center_sample + 1); %#ok<AGROW>
        end
    end
    if ~isempty(mxs)
        plot(mxs, mys, 'o', 'Color', 'k', 'MarkerSize', 7, 'LineStyle', 'none', 'DisplayName', 'mixed');
    end
    ylim(yl);
    xlabel('t (s)');
    ylabel('current (A)');
    title(sprintf('Synthetic record, %d arcing / %d normal windows (%s)', ...
        result.n_arcing, result.n_normal, result.label_rule));
    legend('Location', 'northeast');
    grid on;

    tau = (0:result.window_size - 1)' / result.fs * 1000;
    normalW = local_find_window(result.windows, result.compare_normal);
    arcW = local_find_window(result.windows, result.compare_arcing);
    local_compare_panel(2, voltage, tau, normalW, arcW, result.window_size, ...
        'voltage (V)', 'Voltage before and during the arc');
    local_compare_panel(3, current, tau, normalW, arcW, result.window_size, ...
        'current (A)', 'Current before and during the arc');
    if ~isempty(outputPng)
        local_ensure_dir(outputPng);
        print(fig, outputPng, '-dpng', '-r120');
    end
    if ~showFig
        close(fig);
    end
end

function w = local_find_window(windows, index)
    w = [];
    if index < 0
        return;
    end
    for i = 1:numel(windows)
        if windows(i).window_index == index
            w = windows(i);
            return;
        end
    end
end

function local_compare_panel(slot, signal, tau, normalW, arcW, wlen, ylabelText, titleText)
    subplot(3, 1, slot);
    hold on;
    drew = false;
    if ~isempty(normalW)
        s = normalW.start_sample;
        plot(tau, signal(s + 1:s + wlen), '-', 'Color', [0.122 0.467 0.706], 'LineWidth', 1, ...
            'DisplayName', sprintf('window %d %s', normalW.window_index, normalW.state));
        drew = true;
    end
    if ~isempty(arcW)
        s = arcW.start_sample;
        plot(tau, signal(s + 1:s + wlen), '-', 'Color', [0.839 0.153 0.157], 'LineWidth', 1, ...
            'DisplayName', sprintf('window %d %s', arcW.window_index, arcW.state));
        drew = true;
    end
    xlabel('time in window (ms)');
    ylabel(ylabelText);
    title(titleText);
    grid on;
    if drew
        legend('Location', 'northeast');
    else
        text(0.5, 0.5, 'no compare window', 'Units', 'normalized', ...
            'HorizontalAlignment', 'center', 'VerticalAlignment', 'middle');
    end
end
