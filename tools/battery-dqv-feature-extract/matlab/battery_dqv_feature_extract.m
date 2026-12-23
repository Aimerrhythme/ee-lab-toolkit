function res = battery_dqv_feature_extract(csv_path, varargin)
%BATTERY_DQV_FEATURE_EXTRACT Early-cycle dQ(V) curves and variance features.
%   res = battery_dqv_feature_extract(csv_path) reads a long-format CSV with
%   columns cell_id, cycle, voltage_v, discharge_capacity_ah and optional
%   cycle_life. For every cell it interpolates the discharge capacity Q(V) of
%   cycle 10 and cycle 100 onto one voltage grid, computes
%   dQ(V) = Q_100(V) - Q_10(V) and summarises dQ(V) by its population variance,
%   minimum, mean, skewness and kurtosis. If cycle_life is present, it fits
%   log10(cycle_life) = a + b * log10(var(dQ)).
%
%   Name/value options:
%     'cycle_early' (10), 'cycle_late' (100), 'n_grid' (1000),
%     'v_min' ([]), 'v_max' ([]), 'output_dir' ('' = no files),
%     'make_plot' (true)
%
%   Base MATLAB only (no toolboxes). Same definitions as the Python version.

opt = struct('cycle_early', 10, 'cycle_late', 100, 'n_grid', 1000, ...
             'v_min', [], 'v_max', [], 'output_dir', '', 'make_plot', true);
if mod(numel(varargin), 2) ~= 0
    error('battery_dqv_feature_extract:args', 'options must be name/value pairs');
end
for k = 1:2:numel(varargin)
    name = lower(char(varargin{k}));
    if ~isfield(opt, name)
        error('battery_dqv_feature_extract:args', 'unknown option %s', name);
    end
    opt.(name) = varargin{k + 1};
end
if opt.cycle_early == opt.cycle_late
    error('battery_dqv_feature_extract:cycles', 'cycle_early and cycle_late must differ');
end
if opt.n_grid < 10
    error('battery_dqv_feature_extract:grid', 'n_grid must be >= 10');
end
if ~exist(csv_path, 'file')
    error('battery_dqv_feature_extract:nofile', 'file not found: %s', csv_path);
end

[ids, cyc, volt, cap, life, has_life] = read_dqv_csv(csv_path);
cells = unique_stable(ids);
n = numel(cells);
rows = repmat(empty_row(), n, 1);
curves = cell(n, 1);
for i = 1:n
    mc = strcmp(ids, cells{i});
    me = mc & cyc == opt.cycle_early;
    ml = mc & cyc == opt.cycle_late;
    if ~any(me) || ~any(ml)
        error('battery_dqv_feature_extract:missing', '%s: missing cycle %d or %d', ...
              cells{i}, opt.cycle_early, opt.cycle_late);
    end
    [grid, qe, ql, dq, f] = dqv_from_curves(volt(me), cap(me), volt(ml), cap(ml), ...
                                           opt.n_grid, opt.v_min, opt.v_max);
    lf = NaN;
    if has_life
        vals = unique(life(mc & isfinite(life)));
        if numel(vals) > 1
            error('battery_dqv_feature_extract:life', '%s: cycle_life is not constant', cells{i});
        end
        if numel(vals) == 1
            lf = vals(1);
        end
    end
    r = f;
    r.cell_id = cells{i};
    r.cycle_life = lf;
    rows(i) = r;
    curves{i} = struct('grid', grid, 'q_early', qe, 'q_late', ql, 'dq', dq);
end

fit = [];
if has_life
    lf = [rows.cycle_life]';
    ll = NaN(n, 1);
    ll(lf > 0) = log10(lf(lf > 0));
    fit.var = fit_loglog([rows.log10_var_dq]', ll);
    fit.min = fit_loglog([rows.log10_abs_min_dq]', ll);
end

res = struct('rows', rows, 'curves', {curves}, 'fit', fit, ...
             'cycle_early', opt.cycle_early, 'cycle_late', opt.cycle_late, 'has_life', has_life);
res.files = {};
if ~isempty(opt.output_dir)
    res.files = write_outputs(res, opt.output_dir, opt.make_plot);
end
print_summary(res);
end

function r = empty_row()
r = struct('cell_id', '', 'cycle_life', NaN, 'v_low', NaN, 'v_high', NaN, 'var_dq', NaN, ...
           'min_dq', NaN, 'mean_dq', NaN, 'skew_dq', NaN, 'kurt_dq', NaN, ...
           'log10_var_dq', NaN, 'log10_abs_min_dq', NaN, 'q_early_end_ah', NaN, 'q_late_end_ah', NaN);
end

function [ids, cyc, volt, cap, life, has_life] = read_dqv_csv(csv_path)
fid = fopen(csv_path, 'r');
header = strtrim(fgetl(fid));
fclose(fid);
names = strtrim(strsplit(header, ','));
req = {'cell_id', 'cycle', 'voltage_v', 'discharge_capacity_ah'};
for k = 1:numel(req)
    if ~any(strcmp(names, req{k}))
        error('battery_dqv_feature_extract:columns', 'CSV missing column %s', req{k});
    end
end
has_life = any(strcmp(names, 'cycle_life'));
ncol = numel(names);
fmt = repmat('%s', 1, ncol);
fid = fopen(csv_path, 'r');
C = textscan(fid, fmt, 'Delimiter', ',', 'HeaderLines', 1, 'Whitespace', '');
fclose(fid);
col = @(name) C{find(strcmp(names, name), 1)};
ids = strtrim(col('cell_id'));
cyc = str2double(col('cycle'));
volt = str2double(col('voltage_v'));
cap = str2double(col('discharge_capacity_ah'));
if isempty(ids)
    error('battery_dqv_feature_extract:empty', 'empty file');
end
if any(~isfinite(cyc)) || any(~isfinite(volt)) || any(~isfinite(cap))
    error('battery_dqv_feature_extract:nan', 'non-finite value in file');
end
if any(cap < 0)
    error('battery_dqv_feature_extract:neg', 'discharge_capacity_ah must be >= 0');
end
life = NaN(numel(ids), 1);
if has_life
    life = str2double(col('cycle_life'));
end
end

function out = unique_stable(ids)
[~, ia] = unique(ids, 'stable');
out = ids(sort(ia));
end

function [uv, uq] = qv_curve(v, q)
v = v(:); q = q(:);
[v, order] = sort(v);
q = q(order);
[uv, ~, ic] = unique(v);
uq = accumarray(ic, q) ./ accumarray(ic, 1);
end

function [grid, qe, ql, dq, f] = dqv_from_curves(v_early, q_early, v_late, q_late, n_grid, v_min, v_max)
[ve, qe0] = qv_curve(v_early, q_early);
[vl, ql0] = qv_curve(v_late, q_late);
if numel(ve) < 2 || numel(vl) < 2
    error('battery_dqv_feature_extract:short', 'each cycle needs at least 2 distinct voltage samples');
end
lo = max(ve(1), vl(1));
hi = min(ve(end), vl(end));
if ~isempty(v_min), lo = max(lo, v_min); end
if ~isempty(v_max), hi = min(hi, v_max); end
if ~(hi > lo)
    error('battery_dqv_feature_extract:window', 'no overlapping voltage window');
end
grid = linspace(lo, hi, n_grid)';
qe = interp1(ve, qe0, grid, 'linear');
ql = interp1(vl, ql0, grid, 'linear');
dq = ql - qe;
mu = mean(dq);
c = dq - mu;
m2 = mean(c .^ 2);
if m2 <= 0
    var_dq = 0; sk = NaN; ku = NaN;
else
    var_dq = m2;                 % population variance, var(x, 1)
    sk = mean(c .^ 3) / m2 ^ 1.5;
    ku = mean(c .^ 4) / m2 ^ 2;
end
mn = min(dq);
f = empty_row();
f.v_low = lo; f.v_high = hi;
f.var_dq = var_dq; f.min_dq = mn; f.mean_dq = mu; f.skew_dq = sk; f.kurt_dq = ku;
if var_dq > 0, f.log10_var_dq = log10(var_dq); end
if mn ~= 0, f.log10_abs_min_dq = log10(abs(mn)); end
f.q_early_end_ah = qe(1);   % grid(1) is the lowest voltage = end of discharge
f.q_late_end_ah = ql(1);
end

function ft = fit_loglog(x, y)
ok = isfinite(x) & isfinite(y);
ft = [];
if sum(ok) < 3
    return;
end
p = polyfit(x(ok), y(ok), 1);
pred = polyval(p, x(ok));
ss_res = sum((y(ok) - pred) .^ 2);
ss_tot = sum((y(ok) - mean(y(ok))) .^ 2);
cc = corrcoef(x(ok), y(ok));
ft = struct('slope', p(1), 'intercept', p(2), 'pearson_r', cc(1, 2), 'n', sum(ok), 'r2', NaN);
if ss_tot > 0
    ft.r2 = 1 - ss_res / ss_tot;
end
end

function s = fmt(x)
if isnan(x)
    s = 'NaN';
else
    s = sprintf('%.6g', x);
end
end

function files = write_outputs(res, out, make_plot)
if ~exist(out, 'dir'), mkdir(out); end
rows = res.rows;
files = {};
fid = fopen(fullfile(out, 'dqv_features.csv'), 'w');
fprintf(fid, 'cell_id,cycle_life,v_low,v_high,var_dq,min_dq,mean_dq,skew_dq,kurt_dq,log10_var_dq,log10_abs_min_dq,q_early_end_ah,q_late_end_ah\n');
cols = {'cycle_life', 'v_low', 'v_high', 'var_dq', 'min_dq', 'mean_dq', 'skew_dq', 'kurt_dq', ...
        'log10_var_dq', 'log10_abs_min_dq', 'q_early_end_ah', 'q_late_end_ah'};
for i = 1:numel(rows)
    fprintf(fid, '%s', rows(i).cell_id);
    for k = 1:numel(cols)
        fprintf(fid, ',%s', fmt(rows(i).(cols{k})));
    end
    fprintf(fid, '\n');
end
fclose(fid);
files{end + 1} = 'dqv_features.csv';

fid = fopen(fullfile(out, 'dqv_curves.csv'), 'w');
fprintf(fid, 'cell_id,voltage_v,q_early_ah,q_late_ah,delta_q_ah\n');
for i = 1:numel(rows)
    c = res.curves{i};
    for j = 1:numel(c.grid)
        fprintf(fid, '%s,%s,%s,%s,%s\n', rows(i).cell_id, fmt(c.grid(j)), fmt(c.q_early(j)), ...
                fmt(c.q_late(j)), fmt(c.dq(j)));
    end
end
fclose(fid);
files{end + 1} = 'dqv_curves.csv';

if ~isempty(res.fit)
    fid = fopen(fullfile(out, 'dqv_life_fit.csv'), 'w');
    fprintf(fid, 'feature,n,intercept,slope,pearson_r,r2\n');
    keys = {'var', 'min'}; names = {'log10_var_dq', 'log10_abs_min_dq'};
    for k = 1:2
        ft = res.fit.(keys{k});
        if isempty(ft)
            fprintf(fid, '%s,0,NaN,NaN,NaN,NaN\n', names{k});
        else
            fprintf(fid, '%s,%d,%s,%s,%s,%s\n', names{k}, ft.n, fmt(ft.intercept), fmt(ft.slope), ...
                    fmt(ft.pearson_r), fmt(ft.r2));
        end
    end
    fclose(fid);
    files{end + 1} = 'dqv_life_fit.csv';
end

if make_plot
    plot_results(res, fullfile(out, 'dqv_features.png'));
    files{end + 1} = 'dqv_features.png';
end
end

function plot_results(res, path)
rows = res.rows;
n = numel(rows);
life = [rows.cycle_life]';
has_life = res.has_life && all(isfinite(life));
fig = figure('visible', 'off', 'position', [50 50 1500 440]);
cmap = viridis_colormap(256);
if has_life
    t = (life - min(life)) / max(max(life) - min(life), eps);
else
    t = linspace(0, 1, n)';
end
idx = 1 + round(t * 255);
subplot(1, 3, 1); hold on;
for i = 1:n
    c = res.curves{i};
    plot(c.grid, c.dq * 1000, 'color', cmap(idx(i), :), 'linewidth', 1.2);
end
plot(xlim, [0 0], 'k-', 'linewidth', 0.6);
xlabel('voltage (V)');
ylabel(sprintf('dQ = Q%d - Q%d (mAh)', res.cycle_late, res.cycle_early));
if has_life
    title('dQ(V) curves (color = cycle life)');
    colormap(cmap); cb = colorbar; ylabel(cb, 'cycle life');
    caxis([min(life) max(life)]);
else
    title('dQ(V) curves');
end
cols = {'log10_var_dq', 'log10_abs_min_dq'};
labels = {'log10 var(dQ(V))', 'log10 |min dQ(V)|'};
keys = {'var', 'min'};
for k = 1:2
    subplot(1, 3, k + 1); hold on;
    x = [rows.(cols{k})]';
    if has_life
        y = log10(life);
        scatter(x, y, 36, cmap(idx, :), 'filled', 'markeredgecolor', 'k');
        if ~isempty(res.fit) && ~isempty(res.fit.(keys{k}))
            ft = res.fit.(keys{k});
            xs = linspace(min(x), max(x), 50);
            plot(xs, ft.intercept + ft.slope * xs, 'r--', 'linewidth', 1.2);
            legend('cells', sprintf('slope %.3f, r = %.3f', ft.slope, ft.pearson_r), 'location', 'best');
        end
        ylabel('log10 cycle life');
    else
        bar(1:n, x);
        ylabel(labels{k});
    end
    xlabel(labels{k});
    title([labels{k} ' vs cycle life']);
    grid on;
end
print(fig, path, '-dpng', '-r120');
close(fig);
end

function cmap = viridis_colormap(n)
% Small viridis approximation by interpolation of anchor colours (no toolbox).
anchors = [0.267004 0.004874 0.329415
           0.282623 0.140926 0.457517
           0.253935 0.265254 0.529983
           0.206756 0.371758 0.553117
           0.163625 0.471133 0.558148
           0.127568 0.566949 0.550556
           0.134692 0.658636 0.517649
           0.266941 0.748751 0.440573
           0.477504 0.821444 0.318195
           0.741388 0.873449 0.149561
           0.993248 0.906157 0.143936];
x = linspace(0, 1, size(anchors, 1));
xi = linspace(0, 1, n);
cmap = [interp1(x, anchors(:, 1), xi)', interp1(x, anchors(:, 2), xi)', interp1(x, anchors(:, 3), xi)'];
end

function print_summary(res)
rows = res.rows;
fprintf('cells=%d cycles=%d->%d\n', numel(rows), res.cycle_early, res.cycle_late);
for i = 1:numel(rows)
    fprintf('%s: life=%s var=%.4e min=%.4e log10var=%.4f\n', rows(i).cell_id, fmt(rows(i).cycle_life), ...
            rows(i).var_dq, rows(i).min_dq, rows(i).log10_var_dq);
end
if ~isempty(res.fit)
    keys = {'var', 'min'};
    for k = 1:2
        ft = res.fit.(keys{k});
        if ~isempty(ft)
            fprintf('fit log10(life) ~ log10(%s): slope=%.4f r=%.4f R2=%.4f n=%d\n', keys{k}, ...
                    ft.slope, ft.pearson_r, ft.r2, ft.n);
        end
    end
end
end
