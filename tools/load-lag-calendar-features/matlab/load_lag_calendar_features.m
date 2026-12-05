function result = load_lag_calendar_features(csvPath, varargin)
%LOAD_LAG_CALENDAR_FEATURES Leakage-safe hourly load feature matrix.
%   result = load_lag_calendar_features(csvPath, 'lags', [1 24 168], ...
%       'roll_windows', [24 168], 'holiday_csv', '', 'output_csv', '', ...
%       'output_png', '', 'show', false)
%   CSV columns: timestamp,load  or  date,hour,load.  y = load(t).
%   load_lag_k = load(t-k).  load_rollmean_W = mean(load(t-W)..load(t-1))
%   and never includes load(t).  Incomplete leading rows are dropped.
%   dow is 0=Mon .. 6=Sun (MATLAB weekday is 1=Sun; converted here).
%   Built-in holidays are the 2026 PRC schedule only (Guo Ban Fa Ming Dian
%   [2025] No. 7).  holiday_csv extends or overrides that table.
    p = inputParser;
    addParameter(p, 'lags', [1 24 168]);
    addParameter(p, 'roll_windows', [24 168]);
    addParameter(p, 'holiday_csv', '');
    addParameter(p, 'output_csv', '');
    addParameter(p, 'output_png', '');
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    lags = local_positive_ints(p.Results.lags, 'lags');
    wins = local_positive_ints(p.Results.roll_windows, 'roll_windows');
    [year, month, day, hour, loadv] = local_read_series(csvPath);
    [hol, mk] = local_calendar(p.Results.holiday_csv);
    spans = [lags, wins];
    if isempty(spans)
        warmup = 0;
    else
        warmup = max(spans);
    end
    n = numel(loadv);
    if n <= warmup
        error('series shorter than warmup (max lag/window)');
    end
    idx = (warmup + 1:n)';
    nt = numel(idx);
    names = {};
    X = zeros(nt, numel(lags) + numel(wins) + 10);
    col = 1;
    for L = lags
        X(:, col) = loadv(idx - L);
        names{end + 1} = sprintf('load_lag_%d', L); %#ok<AGROW>
        col = col + 1;
    end
    for W = wins
        trail = zeros(nt, 1);
        for i = 1:nt
            t = idx(i);
            trail(i) = sum(loadv(t - W:t - 1)) / W; % excludes load(t)
        end
        X(:, col) = trail;
        names{end + 1} = sprintf('load_rollmean_%d', W); %#ok<AGROW>
        col = col + 1;
    end
    yKeep = year(idx);
    mKeep = month(idx);
    dKeep = day(idx);
    hKeep = hour(idx);
    % weekday() is 1=Sun .. 7=Sat.  mod(wd+5, 7) is 0=Mon .. 6=Sun.
    % round() keeps the civil date on an integer datenum (midnight).
    dow = mod(weekday(round(datenum(yKeep, mKeep, dKeep))) + 5, 7);
    dayStr = local_daystr(yKeep, mKeep, dKeep);
    isWkend = double(dow >= 5);
    isHol = double(ismember(dayStr, hol));
    isMk = double(ismember(dayStr, mk));
    angH = 2 * pi * hKeep / 24;
    angD = 2 * pi * dow / 7;
    X(:, col:end) = [hKeep, dow, mKeep, isWkend, isHol, isMk, ...
        sin(angH), cos(angH), sin(angD), cos(angD)];
    calNames = {'hour', 'dow', 'month', 'is_weekend', 'is_holiday', ...
        'is_makeup_workday', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos'};
    names = [names, calNames];
    timestamps = cell(nt, 1);
    for i = 1:nt
        timestamps{i} = sprintf('%04d-%02d-%02dT%02d:00:00', yKeep(i), mKeep(i), dKeep(i), hKeep(i));
    end
    y = loadv(idx);
    result = struct('timestamps', {timestamps}, 'X', X, 'y', y, 'names', {names}, ...
        'n_rows', size(X, 1), 'n_features', size(X, 2), 'lags', lags, ...
        'roll_windows', wins, 'n_dropped', warmup, 'y_mean', sum(y) / numel(y), ...
        'X_sum', sum(X(:)), 'n_holiday_rows', sum(isHol), 'n_makeup_rows', sum(isMk));
    if ~isempty(p.Results.output_csv)
        local_write_csv(result, p.Results.output_csv);
    end
    if ~isempty(p.Results.output_png) || p.Results.show
        local_plot(year, month, day, loadv, hol, mk, result, p.Results.output_png, p.Results.show);
    end
end

function v = local_positive_ints(v, label)
    v = v(:)';
    if any(~isfinite(v)) || any(v < 1) || any(v ~= floor(v))
        error('%s must be positive integers', label);
    end
    if numel(unique(v)) ~= numel(v)
        error('%s must be unique', label);
    end
end

function [year, month, day, hour, loadv] = local_read_series(csvPath)
    fid = fopen(csvPath, 'r');
    if fid < 0
        error('cannot open CSV');
    end
    hdr = fgetl(fid);
    if ~ischar(hdr)
        fclose(fid);
        error('CSV needs timestamp,load or date,hour,load');
    end
    cols = strsplit(strtrim(hdr), ',');
    for k = 1:numel(cols)
        cols{k} = strtrim(cols{k});
    end
    iTs = find(strcmp(cols, 'timestamp'), 1);
    iDate = find(strcmp(cols, 'date'), 1);
    iHour = find(strcmp(cols, 'hour'), 1);
    iLoad = find(strcmp(cols, 'load'), 1);
    useTs = ~isempty(iTs) && ~isempty(iLoad);
    useDh = ~isempty(iDate) && ~isempty(iHour) && ~isempty(iLoad);
    if ~useTs && ~useDh
        fclose(fid);
        error('CSV needs timestamp,load or date,hour,load');
    end
    if useTs
        useDh = false; % timestamp wins when both layouts are present
    end
    year = zeros(0, 1); month = zeros(0, 1); day = zeros(0, 1);
    hour = zeros(0, 1); loadv = zeros(0, 1);
    while true
        line = fgetl(fid);
        if ~ischar(line)
            break
        end
        line = strtrim(line);
        if isempty(line)
            continue
        end
        parts = strsplit(line, ',');
        need = iLoad;
        if useTs
            need = max(iTs, iLoad);
        else
            need = max([iDate, iHour, iLoad]);
        end
        if numel(parts) < need
            fclose(fid);
            error('CSV row has too few columns');
        end
        lv = str2double(strtrim(parts{iLoad}));
        if useTs
            [yy, mm, dd, hh] = local_parse_ts(strtrim(parts{iTs}));
        else
            [yy, mm, dd] = local_parse_day(strtrim(parts{iDate}));
            hh = str2double(strtrim(parts{iHour}));
            if ~isfinite(hh) || hh ~= floor(hh) || hh < 0 || hh > 23
                fclose(fid);
                error('hour must be an integer 0..23');
            end
        end
        year(end + 1, 1) = yy; %#ok<AGROW>
        month(end + 1, 1) = mm; %#ok<AGROW>
        day(end + 1, 1) = dd; %#ok<AGROW>
        hour(end + 1, 1) = hh; %#ok<AGROW>
        loadv(end + 1, 1) = lv; %#ok<AGROW>
    end
    fclose(fid);
    if isempty(loadv)
        error('CSV has no data rows');
    end
    if any(~isfinite(loadv))
        error('load must be finite');
    end
    if numel(loadv) >= 2
        ord = round(datenum(year, month, day)) * 24 + hour;
        if any(diff(ord) ~= 1)
            error('timestamps must be strictly increasing by 1 hour (no gaps or DST)');
        end
    end
end

function [yy, mm, dd, hh] = local_parse_ts(s)
    if length(s) ~= 19 || (s(11) ~= 'T' && s(11) ~= ' ') || any(s == 'Z') || any(s == '+')
        error('bad timestamp: %s', s);
    end
    if s(5) ~= '-' || s(8) ~= '-' || s(14) ~= ':' || s(17) ~= ':'
        error('bad timestamp: %s', s);
    end
    if ~strcmp(s(15:16), '00') || ~strcmp(s(18:19), '00')
        error('timestamps must fall on the hour');
    end
    [yy, mm, dd] = local_parse_day(s(1:10));
    hh = str2double(s(12:13));
    if ~isfinite(hh) || hh ~= floor(hh) || hh < 0 || hh > 23
        error('timestamps must fall on the hour');
    end
end

function [yy, mm, dd] = local_parse_day(s)
    if length(s) ~= 10 || s(5) ~= '-' || s(8) ~= '-'
        error('bad date: %s', s);
    end
    yy = str2double(s(1:4));
    mm = str2double(s(6:7));
    dd = str2double(s(9:10));
    if ~isfinite(yy) || ~isfinite(mm) || ~isfinite(dd)
        error('bad date: %s', s);
    end
    dv = datevec(round(datenum(yy, mm, dd)));
    if round(dv(1)) ~= yy || round(dv(2)) ~= mm || round(dv(3)) ~= dd
        error('bad date: %s', s);
    end
end

function [hol, mk] = local_calendar(holidayCsv)
    hol = local_expand({
        '2026-01-01', '2026-01-03';
        '2026-02-15', '2026-02-23';
        '2026-04-04', '2026-04-06';
        '2026-05-01', '2026-05-05';
        '2026-06-19', '2026-06-21';
        '2026-09-25', '2026-09-27';
        '2026-10-01', '2026-10-07'});
    mk = {'2026-01-04'; '2026-02-14'; '2026-02-28'; '2026-05-09'; '2026-09-20'; '2026-10-10'};
    if isempty(holidayCsv)
        return
    end
    fid = fopen(holidayCsv, 'r');
    if fid < 0
        error('cannot open holiday CSV');
    end
    hdr = fgetl(fid);
    if ~ischar(hdr)
        fclose(fid);
        error('holiday CSV needs columns date,kind');
    end
    cols = strsplit(strtrim(hdr), ',');
    for k = 1:numel(cols)
        cols{k} = strtrim(cols{k});
    end
    iDate = find(strcmp(cols, 'date'), 1);
    iKind = find(strcmp(cols, 'kind'), 1);
    if isempty(iDate) || isempty(iKind)
        fclose(fid);
        error('holiday CSV needs columns date,kind');
    end
    seen = {};
    while true
        line = fgetl(fid);
        if ~ischar(line)
            break
        end
        line = strtrim(line);
        if isempty(line)
            continue
        end
        parts = strsplit(line, ',');
        if numel(parts) < max(iDate, iKind)
            fclose(fid);
            error('holiday CSV row has too few columns');
        end
        raw = strtrim(parts{iDate});
        kind = lower(strtrim(parts{iKind}));
        [yy, mm, dd] = local_parse_day(raw);
        key = sprintf('%04d-%02d-%02d', yy, mm, dd);
        if any(strcmp(seen, key))
            fclose(fid);
            error('duplicate holiday date: %s', raw);
        end
        seen{end + 1} = key; %#ok<AGROW>
        if strcmp(kind, 'holiday')
            mk = mk(~strcmp(mk, key));
            if ~any(strcmp(hol, key))
                hol{end + 1, 1} = key; %#ok<AGROW>
            end
        elseif strcmp(kind, 'makeup')
            hol = hol(~strcmp(hol, key));
            if ~any(strcmp(mk, key))
                mk{end + 1, 1} = key; %#ok<AGROW>
            end
        else
            fclose(fid);
            error('kind must be holiday or makeup');
        end
    end
    fclose(fid);
end

function days = local_expand(ranges)
    days = {};
    for i = 1:size(ranges, 1)
        a = round(datenum(ranges{i, 1}, 'yyyy-mm-dd'));
        b = round(datenum(ranges{i, 2}, 'yyyy-mm-dd'));
        for t = a:b
            dv = datevec(t);
            days{end + 1, 1} = sprintf('%04d-%02d-%02d', round(dv(1)), round(dv(2)), round(dv(3))); %#ok<AGROW>
        end
    end
end

function s = local_daystr(y, m, d)
    s = cell(numel(y), 1);
    for i = 1:numel(y)
        s{i} = sprintf('%04d-%02d-%02d', y(i), m(i), d(i));
    end
end

function local_write_csv(result, path)
    od = fileparts(path);
    if ~isempty(od) && ~exist(od, 'dir')
        mkdir(od);
    end
    fid = fopen(path, 'w');
    if fid < 0
        error('cannot write CSV');
    end
    fprintf(fid, 'timestamp');
    for k = 1:numel(result.names)
        fprintf(fid, ',%s', result.names{k});
    end
    fprintf(fid, ',y\n');
    for i = 1:result.n_rows
        fprintf(fid, '%s', result.timestamps{i});
        fprintf(fid, ',%.6f', result.X(i, :));
        fprintf(fid, ',%.6f\n', result.y(i));
    end
    fclose(fid);
end

function local_plot(year, month, day, loadv, hol, mk, result, pngPath, showFig)
    n = numel(loadv);
    dayStr = local_daystr(year, month, day);
    vis = 'off';
    if showFig
        vis = 'on';
    end
    fig = figure('Visible', vis, 'Position', [80 80 1100 460]);
    subplot(1, 2, 1);
    ymin = min(loadv);
    ymax = max(loadv);
    pad = 0.05 * (ymax - ymin);
    if pad == 0
        pad = 1;
    end
    yl = [ymin - pad, ymax + pad];
    hold on;
    local_shade(dayStr, hol, [0.957 0.639 0.627], yl);
    local_shade(dayStr, mk, [0.965 0.773 0.420], yl);
    plot(0:n - 1, loadv, 'Color', [0.122 0.306 0.475], 'LineWidth', 0.8);
    if result.n_dropped > 0
        xw = result.n_dropped - 0.5;
        plot([xw xw], yl, 'k--', 'LineWidth', 0.8);
    end
    ylim(yl);
    xlabel('hour index');
    ylabel('load');
    title('Load with holiday / makeup spans');
    hold off;
    subplot(1, 2, 2);
    [b0, b1] = local_window(result);
    block = result.X(b0:b1, :);
    mu = mean(block, 1);
    sd = std(block, 1, 1); % population std, same as numpy default
    sd(sd < 1e-12) = 1;
    imagesc(((block - mu) ./ sd)');
    % 'none' keeps feature names literal (TeX would treat "_" as a subscript).
    set(gca, 'YTick', 1:result.n_features, 'YTickLabel', result.names, ...
        'FontSize', 7, 'TickLabelInterpreter', 'none');
    xlabel('hour in window');
    title('Feature heatmap (column z-score, display only)');
    colorbar;
    if ~isempty(pngPath)
        op = fileparts(pngPath);
        if ~isempty(op) && ~exist(op, 'dir')
            mkdir(op);
        end
        saveas(fig, pngPath);
    end
    if ~showFig
        close(fig);
    end
end

function local_shade(dayStr, dayset, color, yl)
    n = numel(dayStr);
    i = 1;
    while i <= n
        if ~any(strcmp(dayset, dayStr{i}))
            i = i + 1;
            continue
        end
        j = i;
        while j <= n && any(strcmp(dayset, dayStr{j}))
            j = j + 1;
        end
        x1 = (i - 1) - 0.5;
        x2 = (j - 1) - 0.5;
        patch([x1 x2 x2 x1], [yl(1) yl(1) yl(2) yl(2)], color, 'EdgeColor', 'none', 'FaceAlpha', 0.45);
        i = j;
    end
end

function [b0, b1] = local_window(result)
    n = result.n_rows;
    start = 0;
    found = false;
    for i = 1:n
        if strncmp(result.timestamps{i}, '2026-10-01', 10)
            start = max(1, i - 24);
            found = true;
            break
        end
    end
    if ~found
        iHol = find(strcmp(result.names, 'is_holiday'), 1);
        hits = find(result.X(:, iHol) == 1);
        if isempty(hits)
            start = max(1, n - min(n, 168) + 1);
        else
            start = max(1, hits(1) - 24);
        end
    end
    stop = min(n, start + 192 - 1);
    b0 = start;
    b1 = max(stop, start);
end
