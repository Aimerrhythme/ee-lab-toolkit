function res = steel_power_factor_eda(csv_path, pf_threshold, output_csv, output_png)
%STEEL_POWER_FACTOR_EDA Load-type / power-factor EDA for a steel-plant style 15-min CSV.
%   res = steel_power_factor_eda(csv_path, pf_threshold, output_csv, output_png)
%   pf_calc = P ./ hypot(P, Qlag - Qlead); P = Usage_kWh per 15 min, Q in kVarh.
%   Optional args may be [] or omitted. Base MATLAB (Octave also works).
%   res fields: n_rows, table (struct array), pf_calc, pf_given, max_abs_pf_diff,
%               low_pf_frac, pf_threshold, load, week, usage, q_net
if nargin < 2 || isempty(pf_threshold), pf_threshold = 0.90; end
if nargin < 3, output_csv = []; end
if nargin < 4, output_png = []; end
load_order = {'Light_Load', 'Medium_Load', 'Maximum_Load'};
week_order = {'Weekday', 'Weekend'};
names = {'Usage_kWh', 'Lagging_Current_Reactive_Power_kVarh', 'Leading_Current_Reactive_Power_kVarh', ...
         'Lagging_Current_Power_Factor', 'Leading_Current_Power_Factor', 'WeekStatus', 'Load_Type'};

fid = fopen(csv_path, 'r');
if fid < 0, error('cannot open %s', csv_path); end
head = {}; rows = {};
while true
    ln = fgetl(fid);
    if ~ischar(ln), break; end
    ln = strtrim(ln);
    if isempty(ln) || ln(1) == '#', continue; end
    parts = strsplit(ln, ',');
    if isempty(head), head = parts; else, rows{end+1} = parts; end %#ok<AGROW>
end
fclose(fid);
idx = zeros(1, numel(names));
for k = 1:numel(names)
    j = find(strcmp(head, names{k}), 1);
    if isempty(j), error('missing column %s', names{k}); end
    idx(k) = j;
end
n = numel(rows);
num = zeros(n, 5); week = cell(n, 1); load_t = cell(n, 1);
for i = 1:n
    r = rows{i};
    for k = 1:5, num(i, k) = str2double(r{idx(k)}); end
    week{i} = r{idx(6)}; load_t{i} = r{idx(7)};
end
p = num(:, 1); q = num(:, 2) - num(:, 3);
pf = p ./ sqrt(p.^2 + q.^2);
pf_given = num(:, 4); lead = num(:, 2) < num(:, 3); pf_given(lead) = num(lead, 5);
pf_given = pf_given / 100;

tbl = struct('load_type', {}, 'week_status', {}, 'n', {}, 'share', {}, 'mean_kwh', {}, 'mean_kvarh', {}, ...
             'pf_min', {}, 'pf_q1', {}, 'pf_median', {}, 'pf_q3', {}, 'low_pf_frac', {});
for a = 1:numel(load_order)
    for b = 1:numel(week_order)
        m = strcmp(load_t, load_order{a}) & strcmp(week, week_order{b});
        if ~any(m), continue; end
        v = pf(m);
        t.load_type = load_order{a}; t.week_status = week_order{b}; t.n = sum(m); t.share = sum(m) / n;
        t.mean_kwh = mean(p(m)); t.mean_kvarh = mean(q(m)); t.pf_min = min(v);
        t.pf_q1 = quant7(v, 0.25); t.pf_median = quant7(v, 0.50); t.pf_q3 = quant7(v, 0.75);
        t.low_pf_frac = mean(v < pf_threshold);
        tbl(end+1) = t; %#ok<AGROW>
    end
end
res = struct('n_rows', n, 'table', tbl, 'pf_calc', pf, 'pf_given', pf_given, ...
    'max_abs_pf_diff', max(abs(pf - pf_given)), 'low_pf_frac', mean(pf < pf_threshold), ...
    'pf_threshold', pf_threshold, 'load', {load_t}, 'week', {week}, 'usage', p, 'q_net', q);

if ~isempty(output_csv)
    fo = fopen(output_csv, 'w');
    fprintf(fo, 'load_type,week_status,n,share,mean_kwh,mean_kvarh,pf_min,pf_q1,pf_median,pf_q3,low_pf_frac\n');
    for i = 1:numel(tbl)
        r = tbl(i);
        fprintf(fo, '%s,%s,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f\n', r.load_type, r.week_status, r.n, ...
            r.share, r.mean_kwh, r.mean_kvarh, r.pf_min, r.pf_q1, r.pf_median, r.pf_q3, r.low_pf_frac);
    end
    fclose(fo);
end

fprintf('rows=%d  max|pf_calc-pf_given|=%.4f  pf<%.2f: %.1f%%\n', n, res.max_abs_pf_diff, pf_threshold, 100 * res.low_pf_frac);
for i = 1:numel(tbl)
    r = tbl(i);
    fprintf('%-13s %-8s n=%4d mean_kWh=%7.2f mean_kvarh=%7.2f pf_q1=%.3f pf_med=%.3f pf_q3=%.3f low_pf=%5.1f%%\n', ...
        r.load_type, r.week_status, r.n, r.mean_kwh, r.mean_kvarh, r.pf_q1, r.pf_median, r.pf_q3, 100 * r.low_pf_frac);
end

if ~isempty(output_png)
    fig = figure('Visible', 'off', 'Position', [100 100 1000 400]);
    cols = {[0 0.447 0.741], [0.85 0.325 0.098], [0.8 0 0]};
    subplot(1, 2, 1); hold on;
    for a = 1:numel(load_order)
        m = strcmp(load_t, load_order{a});
        plot(p(m), q(m), '.', 'Color', cols{a}, 'MarkerSize', 6);
    end
    xlabel('Active energy per 15 min (kWh)'); ylabel('Net reactive (lag - lead, kVarh)');
    legend(strrep(load_order, '_', ' '), 'Location', 'northwest'); title('P vs Q by load type');
    subplot(1, 2, 2); hold on;
    for a = 1:numel(load_order)   % manual box plot (no Statistics Toolbox)
        v = pf(strcmp(load_t, load_order{a}));
        q1 = quant7(v, 0.25); md = quant7(v, 0.5); q3 = quant7(v, 0.75);
        plot([a-0.3 a+0.3 a+0.3 a-0.3 a-0.3], [q1 q1 q3 q3 q1], 'k-');
        plot([a-0.3 a+0.3], [md md], 'r-', 'LineWidth', 1.5);
        iqr = q3 - q1; lo = min(v(v >= q1 - 1.5*iqr)); hi = max(v(v <= q3 + 1.5*iqr));
        plot([a a], [lo q1], 'k-'); plot([a a], [q3 hi], 'k-');
    end
    plot([0.5 3.5], [pf_threshold pf_threshold], '--', 'Color', [0.5 0.5 0.5]);
    set(gca, 'XTick', 1:3, 'XTickLabel', {'Light', 'Medium', 'Maximum'}); xlim([0.5 3.5]);
    ylabel('Power factor'); title('Power factor by load type');
    print(fig, output_png, '-dpng'); close(fig);
end
end

function y = quant7(v, pr)
% Linear-interpolation quantile (same as numpy percentile default), no toolbox.
s = sort(v(:)); n = numel(s); h = (n - 1) * pr + 1; lo = floor(h); hi = min(lo + 1, n);
y = s(lo) + (h - lo) * (s(hi) - s(lo));
end
