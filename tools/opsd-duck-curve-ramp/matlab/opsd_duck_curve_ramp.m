function res = opsd_duck_curve_ramp(csv_path, varargin)
%OPSD_DUCK_CURVE_RAMP Seasonal net-load duck curves and daily evening ramps.
%   res = opsd_duck_curve_ramp(csv_path) reads an hourly CSV with OPSD-style
%   columns (timestamp, load, solar, wind), computes
%       net_load = load - solar - wind
%   averages the 24 h net-load curve per meteorological season and scores
%   each complete day's midday valley, evening peak and largest 1 h / 3 h
%   rise of net load inside the evening window.
%
%   Name/value options (same meaning as the Python keyword arguments):
%     'output_dir'    ''   write daily_ramp.csv, season_profile.csv,
%                          season_summary.csv (and duck_curve_ramp.png)
%     'time_col', 'load_col', 'solar_col', 'wind_col'   '' = auto-detect
%     'evening_start' 15,  'evening_end' 21   (inclusive hour labels)
%     'midday_start'  10,  'midday_end'  16   (inclusive hour labels)
%     'make_plot'     true
%
%   Hours come from the wall-clock text of the timestamp (no timezone
%   conversion). Days without exactly one finite value for each of the 24
%   hours are skipped and listed in res.skipped_days. Base MATLAB only.

    opt.output_dir = '';
    opt.time_col = '';
    opt.load_col = '';
    opt.solar_col = '';
    opt.wind_col = '';
    opt.evening_start = 15;
    opt.evening_end = 21;
    opt.midday_start = 10;
    opt.midday_end = 16;
    opt.make_plot = true;
    if mod(numel(varargin), 2) ~= 0
        error('opsd_duck_curve_ramp:args', 'optional arguments must be name/value pairs');
    end
    for k = 1:2:numel(varargin)
        name = varargin{k};
        if ~isfield(opt, name)
            error('opsd_duck_curve_ramp:args', 'unknown option %s', name);
        end
        opt.(name) = varargin{k + 1};
    end
    es = opt.evening_start; ee = opt.evening_end;
    ms = opt.midday_start; me = opt.midday_end;
    if ~(es >= 0 && es + 3 <= ee && ee <= 23)
        error('opsd_duck_curve_ramp:args', 'evening window must satisfy 0 <= start, start + 3 <= end <= 23');
    end
    if ~(ms >= 0 && ms <= me && me <= 23)
        error('opsd_duck_curve_ramp:args', 'midday window must satisfy 0 <= start <= end <= 23');
    end

    [cols, dates, months, L, S, W] = load_series(csv_path, opt);

    seasons = {'winter', 'spring', 'summer', 'autumn'};
    month_season = [1 1 2 2 2 3 3 3 4 4 4 1];
    mid = ms:me;
    eve = es:ee;

    daily_rows = {};
    daily_season = [];
    daily_net = zeros(0, 24);
    daily_idx = [];
    skipped = {};
    for d = 1:numel(dates)
        l = L(d, :); s = S(d, :); w = W(d, :);
        if any(~isfinite(l)) || any(~isfinite(s)) || any(~isfinite(w))
            skipped{end + 1} = dates{d}; %#ok<AGROW>
            continue
        end
        si = month_season(months(d));
        net = l - s - w;
        [mn, kmin] = min(net(mid + 1));
        [pk, kpk] = max(net(eve + 1));
        r1 = net(eve(2:end) + 1) - net(eve(1:end - 1) + 1);
        r3 = net(eve(4:end) + 1) - net(eve(1:end - 3) + 1);
        [r1m, k1] = max(r1);
        [r3m, k3] = max(r3);
        share = 100 * (sum(s) + sum(w)) / sum(l);
        daily_rows(end + 1, :) = {dates{d}, seasons{si}, share, mn, mid(kmin), pk, eve(kpk), ...
            pk - mn, r1m, eve(k1), r3m, eve(k3)}; %#ok<AGROW>
        daily_season(end + 1, 1) = si; %#ok<AGROW>
        daily_net(end + 1, :) = net; %#ok<AGROW>
        daily_idx(end + 1, 1) = d; %#ok<AGROW>
    end

    profile_rows = {};
    summary_rows = {};
    for si = 1:4
        sel = find(daily_season == si);
        n = numel(sel);
        if n == 0
            continue
        end
        di = daily_idx(sel);
        ml = mean(L(di, :), 1); msol = mean(S(di, :), 1);
        mw = mean(W(di, :), 1); mnet = mean(daily_net(sel, :), 1);
        for h = 0:23
            profile_rows(end + 1, :) = {seasons{si}, h, n, ml(h + 1), msol(h + 1), mw(h + 1), mnet(h + 1)}; %#ok<AGROW>
        end
        Ls = L(di, :); Ss = S(di, :); Ws = W(di, :);
        ren = sum(Ss(:)) + sum(Ws(:));
        tot = sum(Ls(:));
        col = @(c) cell2mat(daily_rows(sel, c));
        r1 = col(9); r3 = col(11);
        [r3x, k3] = max(r3);
        summary_rows(end + 1, :) = {seasons{si}, n, 100 * ren / tot, mean(col(4)), mean(col(6)), ...
            mean(col(8)), mean(r1), max(r1), mean(r3), r3x, daily_rows{sel(k3), 1}}; %#ok<AGROW>
    end

    daily_cols = {'date', 'season', 'renewable_share_pct', 'midday_min_mw', 'midday_min_hour', ...
        'evening_peak_mw', 'evening_peak_hour', 'duck_depth_mw', 'ramp_1h_mw', 'ramp_1h_start_hour', ...
        'ramp_3h_mw', 'ramp_3h_start_hour'};
    profile_cols = {'season', 'hour', 'n_days', 'load_mw', 'solar_mw', 'wind_mw', 'net_load_mw'};
    summary_cols = {'season', 'n_days', 'renewable_share_pct', 'midday_min_mw', 'evening_peak_mw', ...
        'duck_depth_mw', 'ramp_1h_mean_mw', 'ramp_1h_max_mw', 'ramp_3h_mean_mw', 'ramp_3h_max_mw', ...
        'ramp_3h_max_date'};

    outputs = struct();
    if ~isempty(opt.output_dir)
        if ~exist(opt.output_dir, 'dir')
            mkdir(opt.output_dir);
        end
        outputs.daily = fullfile(opt.output_dir, 'daily_ramp.csv');
        outputs.profile = fullfile(opt.output_dir, 'season_profile.csv');
        outputs.summary = fullfile(opt.output_dir, 'season_summary.csv');
        write_csv(outputs.daily, daily_cols, 'ssffdfdffdfd', daily_rows);
        write_csv(outputs.profile, profile_cols, 'sddffff', profile_rows);
        write_csv(outputs.summary, summary_cols, 'sdffffffffs', summary_rows);
        if opt.make_plot
            try
                fig_path = fullfile(opt.output_dir, 'duck_curve_ramp.png');
                plot_result(fig_path, profile_rows, daily_rows, seasons);
                outputs.figure = fig_path;
            catch err
                warning('opsd_duck_curve_ramp:plot', 'figure skipped: %s', err.message);
            end
        end
    end

    res = struct();
    res.columns = cols;
    res.daily_columns = daily_cols;
    res.profile_columns = profile_cols;
    res.summary_columns = summary_cols;
    res.daily_rows = daily_rows;
    res.profile_rows = profile_rows;
    res.summary_rows = summary_rows;
    res.skipped_days = skipped;
    res.outputs = outputs;
end

function [cols, dates, months, L, S, W] = load_series(path, opt)
    txt = fileread(path);
    if numel(txt) >= 3 && all(double(txt(1:3)) == [239 187 191])
        txt = txt(4:end);
    elseif ~isempty(txt) && double(txt(1)) == 65279
        txt = txt(2:end);
    end
    lines = regexp(txt, '\r?\n', 'split');
    header = strtrim(strsplit(lines{1}, ',', 'CollapseDelimiters', false));
    cols = resolve_columns(header, opt);
    it = find(strcmp(header, cols.time), 1);
    il = find(strcmp(header, cols.load), 1);
    is = find(strcmp(header, cols.solar), 1);
    iw = find(strcmp(header, cols.wind), 1);

    nl = numel(lines) - 1;
    row_date = cell(nl, 1);
    row_hour = zeros(nl, 1);
    vals = nan(nl, 3);
    keep = false(nl, 1);
    for k = 1:nl
        line = lines{k + 1};
        if isempty(strtrim(line))
            continue
        end
        parts = strsplit(line, ',', 'CollapseDelimiters', false);
        if numel(parts) < max([it il is iw])
            continue
        end
        tok = regexp(strtrim(parts{it}), '^(\d{4})-(\d{2})-(\d{2})[T ](\d{2})', 'tokens', 'once');
        if isempty(tok)
            continue
        end
        h = str2double(tok{4});
        if h > 23
            continue
        end
        row_date{k} = [tok{1} '-' tok{2} '-' tok{3}];
        row_hour(k) = h;
        vals(k, :) = [num(parts{il}), num(parts{is}), num(parts{iw})];
        keep(k) = true;
    end
    row_date = row_date(keep);
    row_hour = row_hour(keep);
    vals = vals(keep, :);
    [dates, ~, g] = unique(row_date);
    dates = dates(:)';
    nd = numel(dates);
    L = nan(nd, 24); S = nan(nd, 24); W = nan(nd, 24);
    cnt = zeros(nd, 24);
    for k = 1:numel(g)
        c = row_hour(k) + 1;
        cnt(g(k), c) = cnt(g(k), c) + 1;
        L(g(k), c) = vals(k, 1);
        S(g(k), c) = vals(k, 2);
        W(g(k), c) = vals(k, 3);
    end
    dup = cnt ~= 1;
    L(dup) = NaN; S(dup) = NaN; W(dup) = NaN;
    months = zeros(1, nd);
    for d = 1:nd
        months(d) = str2double(dates{d}(6:7));
    end
end

function v = num(text)
    text = strtrim(text);
    if isempty(text)
        v = NaN;
    else
        v = str2double(text);
    end
end

function cols = resolve_columns(header, opt)
    roles = {'time', 'load', 'solar', 'wind'};
    exact = {{'cet_cest_timestamp', 'utc_timestamp', 'timestamp', 'datetime', 'time'}, ...
        {'load', 'load_mw'}, {'solar', 'solar_mw'}, {'wind', 'wind_mw'}};
    suffix = {{}, {'_load_actual_entsoe_transparency'}, {'_solar_generation_actual'}, ...
        {'_wind_generation_actual'}};
    cols = struct();
    for r = 1:numel(roles)
        name = opt.([roles{r} '_col']);
        if isempty(name)
            for c = 1:numel(exact{r})
                if any(strcmp(header, exact{r}{c}))
                    name = exact{r}{c};
                    break
                end
            end
        end
        if isempty(name)
            for sx = 1:numel(suffix{r})
                sfx = suffix{r}{sx};
                for c = 1:numel(header)
                    hc = header{c};
                    if numel(hc) >= numel(sfx) && strcmp(hc(end - numel(sfx) + 1:end), sfx)
                        name = hc;
                        break
                    end
                end
                if ~isempty(name)
                    break
                end
            end
        end
        if isempty(name) || ~any(strcmp(header, name))
            error('opsd_duck_curve_ramp:columns', 'cannot find a %s column; pass ''%s_col''', roles{r}, roles{r});
        end
        cols.(roles{r}) = name;
    end
end

function write_csv(path, columns, types, rows)
    fid = fopen(path, 'w');
    if fid < 0
        error('opsd_duck_curve_ramp:io', 'cannot write %s', path);
    end
    fprintf(fid, '%s\n', strjoin(columns, ','));
    for k = 1:size(rows, 1)
        parts = cell(1, numel(columns));
        for c = 1:numel(columns)
            v = rows{k, c};
            switch types(c)
                case 's'
                    parts{c} = v;
                case 'd'
                    parts{c} = sprintf('%d', round(v));
                otherwise
                    if isnan(v)
                        parts{c} = 'nan';
                    else
                        parts{c} = sprintf('%.6f', v);
                    end
            end
        end
        fprintf(fid, '%s\n', strjoin(parts, ','));
    end
    fclose(fid);
end

function plot_result(path, profile_rows, daily_rows, seasons)
    colors = [0.12 0.47 0.71; 0.17 0.63 0.17; 0.84 0.15 0.16; 1.00 0.50 0.05];
    fig = figure('Visible', 'off', 'Position', [100 100 1100 420]);
    subplot(1, 2, 1); hold on;
    labels = {};
    for si = 1:4
        sel = strcmp(profile_rows(:, 1), seasons{si});
        if any(sel)
            h = cell2mat(profile_rows(sel, 2));
            net = cell2mat(profile_rows(sel, 7));
            n = profile_rows{find(sel, 1), 3};
            plot(h, net / 1000, '-o', 'Color', colors(si, :), 'MarkerSize', 3);
            labels{end + 1} = sprintf('%s (n=%d)', seasons{si}, n); %#ok<AGROW>
        end
    end
    xlabel('hour of day'); ylabel('mean net load (GW)');
    title('Seasonal net-load curve (duck curve)');
    set(gca, 'XTick', 0:3:21); grid on; legend(labels, 'Location', 'southwest');
    subplot(1, 2, 2); hold on;
    for si = 1:4
        sel = strcmp(daily_rows(:, 2), seasons{si});
        if any(sel)
            v = cell2mat(daily_rows(sel, 11)) / 1000;
            x = si + linspace(-0.2, 0.2, numel(v));
            plot(x, v, 'o', 'Color', colors(si, :), 'MarkerSize', 4);
            plot([si - 0.3, si + 0.3], [mean(v), mean(v)], 'k-', 'LineWidth', 1.5);
        end
    end
    set(gca, 'XTick', 1:4, 'XTickLabel', seasons);
    ylabel('daily max 3 h evening ramp (GW)'); title('Evening ramp per day (line = mean)');
    grid on;
    print(fig, path, '-dpng', '-r110');
    close(fig);
end
