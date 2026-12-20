function res = pmsm_temp_feature_lag(csv_path, varargin)
% PMSM_TEMP_FEATURE_LAG  Sliding-window and lag features for PMSM bench temperatures.
%   res = pmsm_temp_feature_lag(csv_path, ...)
%   Mirrors python/pmsm_temp_feature_lag.py.
%
%   Reads a bench CSV with at least profile_id, i_d, i_q and pm. Features are built
%   inside each contiguous profile_id segment, so a rolling window or lag never
%   crosses an operating-profile boundary. The first history samples of each
%   segment are dropped. Whole profiles are assigned to train/test: the last
%   n_test_profiles profile ids (by first appearance) are the test split.
%
%   Name/value options (defaults):
%     'output_dir'       ''            folder for CSVs and PNGs ('' = do not write)
%     'lags'             [1 5 10]      positive sample lags of i_s2 and i_s
%     'rolls'            [5 20]        trailing-mean lengths of i_s2, including t
%     'n_test_profiles'  1
%     'target'           'pm'

p = struct('output_dir', '', 'lags', [1 5 10], 'rolls', [5 20], 'n_test_profiles', 1, 'target', 'pm');
for k = 1:2:numel(varargin)
    name = lower(char(varargin{k}));
    if ~isfield(p, name), error('unknown option: %s', name); end
    p.(name) = varargin{k + 1};
end
lags = check_positive_ints(p.lags, 'lags');
rolls = check_positive_ints(p.rolls, 'rolls');
n_test_profiles = double(p.n_test_profiles);
if n_test_profiles < 1 || n_test_profiles ~= floor(n_test_profiles)
    error('n_test_profiles must be >= 1');
end
target = char(p.target);

if exist(csv_path, 'file') ~= 2
    error('CSV not found: %s', csv_path);
end
T = readtable(csv_path, 'VariableNamingRule', 'preserve');
names = T.Properties.VariableNames;
required = {'profile_id', 'i_d', 'i_q', 'pm'};
missing = required(~ismember(required, names));
if ~isempty(missing)
    error('missing columns: %s', strjoin(missing, ', '));
end
if height(T) < 1
    error('CSV has no data rows');
end
if ~ismember(target, names)
    error('target column not found: %s', target);
end

n = height(T);
col = struct();
for i = 1:numel(names)
    v = T.(names{i});
    if iscell(v) || isstring(v)
        v = str2double(string(v));
    end
    v = double(v(:));
    if any(~isfinite(v))
        error('non-numeric or empty value in column %s', names{i});
    end
    col.(names{i}) = v;
end

profile_ids = col.profile_id;
segs = contiguous_segments(profile_ids);
order = [];
for s = 1:numel(segs)
    if ~any(order == segs(s).pid)
        order(end + 1) = segs(s).pid; %#ok<AGROW>
    end
end
if numel(order) <= n_test_profiles
    error('need more than %d distinct profile_id values to split by profile, got %d', n_test_profiles, numel(order));
end
test_ids = order(end - n_test_profiles + 1:end);

history = max([max(lags), max(rolls) - 1]);
optional = {'u_d', 'u_q', 'motor_speed', 'torque', 'coolant', 'ambient', 'stator_winding'};
present_opt = optional(ismember(optional, names));
has_udq = ismember('u_d', names) && ismember('u_q', names);
has_time = ismember('t_s', names);

feature_names = {'i_d', 'i_q', 'i_s', 'i_s2'};
if has_udq
    feature_names = [feature_names, {'u_d', 'u_q', 'u_s'}];
end
for i = 1:numel(present_opt)
    c = present_opt{i};
    if ~strcmp(c, 'u_d') && ~strcmp(c, 'u_q')
        feature_names{end + 1} = c; %#ok<AGROW>
    end
end
for w = rolls
    feature_names{end + 1} = sprintf('i_s2_roll_%d', w); %#ok<AGROW>
end
for klag = lags
    feature_names{end + 1} = sprintf('i_s2_lag_%d', klag); %#ok<AGROW>
    feature_names{end + 1} = sprintf('i_s_lag_%d', klag); %#ok<AGROW>
end

rows = {};
dropped = 0;
seg_stats = struct('segment', {}, 'profile_id', {}, 'n_raw', {}, 'n_kept', {}, 'n_dropped', {}, 'split', {});
for s = 1:numel(segs)
    a = segs(s).start;
    b = segs(s).stop;
    idx = a:b;
    m = numel(idx);
    id_ = col.i_d(idx);
    iq = col.i_q(idx);
    i_s = sqrt(id_.^2 + iq.^2);
    i_s2 = id_.^2 + iq.^2;
    kept_here = 0;
    is_test = any(test_ids == segs(s).pid);
    if is_test, split = 'test'; else, split = 'train'; end
    for i = 1:m
        if i <= history
            dropped = dropped + 1;
            continue;
        end
        src = idx(i);
        feat = struct();
        feat.profile_id = segs(s).pid;
        feat.segment = s - 1;
        feat.index_in_profile = i - 1;
        feat.split = split;
        if has_time, feat.t_s = col.t_s(src); end
        feat.i_d = id_(i);
        feat.i_q = iq(i);
        feat.i_s = i_s(i);
        feat.i_s2 = i_s2(i);
        if has_udq
            feat.u_d = col.u_d(src);
            feat.u_q = col.u_q(src);
            feat.u_s = hypot(col.u_d(src), col.u_q(src));
        end
        for j = 1:numel(present_opt)
            c = present_opt{j};
            if ~strcmp(c, 'u_d') && ~strcmp(c, 'u_q')
                feat.(c) = col.(c)(src);
            end
        end
        for w = rolls
            feat.(sprintf('i_s2_roll_%d', w)) = mean(i_s2(i - w + 1:i));
        end
        for klag = lags
            feat.(sprintf('i_s2_lag_%d', klag)) = i_s2(i - klag);
            feat.(sprintf('i_s_lag_%d', klag)) = i_s(i - klag);
        end
        feat.(target) = col.(target)(src);
        rows{end + 1} = feat; %#ok<AGROW>
        kept_here = kept_here + 1;
    end
    seg_stats(end + 1) = struct('segment', s - 1, 'profile_id', segs(s).pid, ... %#ok<AGROW>
        'n_raw', m, 'n_kept', kept_here, 'n_dropped', m - kept_here, 'split', split);
end
if isempty(rows)
    error('no rows left after dropping the warm-up at the start of each profile');
end

pm = zeros(numel(rows), 1);
for i = 1:numel(rows)
    pm(i) = rows{i}.(target);
end
corr_names = {'i_s2'};
for w = rolls
    corr_names{end + 1} = sprintf('i_s2_roll_%d', w); %#ok<AGROW>
end
for klag = lags
    corr_names{end + 1} = sprintf('i_s2_lag_%d', klag); %#ok<AGROW>
end
correlations = zeros(numel(corr_names), 1);
for j = 1:numel(corr_names)
    x = zeros(numel(rows), 1);
    for i = 1:numel(rows)
        x(i) = rows{i}.(corr_names{j});
    end
    correlations(j) = pearson(x, pm);
end

is_test_row = false(numel(rows), 1);
for i = 1:numel(rows)
    is_test_row(i) = strcmp(rows{i}.split, 'test');
end

res = struct();
res.rows = rows;
res.feature_names = feature_names;
res.target = target;
res.lags = lags;
res.rolls = rolls;
res.history = history;
res.n_raw = n;
res.n_kept = numel(rows);
res.n_dropped = dropped;
res.profile_order = order;
res.test_profile_ids = order(ismember(order, test_ids));
res.train_profile_ids = order(~ismember(order, test_ids));
res.segments = seg_stats;
res.correlation_names = corr_names;
res.correlations = correlations;
res.n_train = sum(~is_test_row);
res.n_test = sum(is_test_row);
res.files = {};

if ~isempty(p.output_dir)
    res.files = write_outputs(res, p.output_dir, col, names, profile_ids);
end
print_summary(res);
end

function vals = check_positive_ints(values, name)
vals = double(values(:)');
if isempty(vals) || any(vals < 1) || any(vals ~= floor(vals))
    error('%s must be positive integers', name);
end
if numel(unique(vals)) ~= numel(vals)
    error('%s must not contain duplicates', name);
end
end

function segs = contiguous_segments(profile_ids)
segs = struct('pid', {}, 'start', {}, 'stop', {});
start = 1;
n = numel(profile_ids);
for i = 2:n + 1
    if i == n + 1 || profile_ids(i) ~= profile_ids(start)
        segs(end + 1) = struct('pid', profile_ids(start), 'start', start, 'stop', i - 1); %#ok<AGROW>
        start = i;
    end
end
end

function r = pearson(x, y)
x = x(:); y = y(:);
if numel(x) < 2
    r = NaN; return;
end
xd = x - mean(x);
yd = y - mean(y);
den = sqrt(sum(xd.^2) * sum(yd.^2));
if den == 0
    r = NaN;
else
    r = sum(xd .* yd) / den;
end
end

function files = write_outputs(res, output_dir, col, names, profile_ids)
if ~exist(output_dir, 'dir'), mkdir(output_dir); end
target = res.target;
lead = {'profile_id', 'segment', 'index_in_profile', 'split'};
has_time = isfield(res.rows{1}, 't_s');
if has_time, lead{end + 1} = 't_s'; end
cols = [lead, res.feature_names, {target}];

feat_path = fullfile(output_dir, 'features.csv');
fid = fopen(feat_path, 'w');
fprintf(fid, '%s\n', strjoin(cols, ','));
int_cols = {'profile_id', 'segment', 'index_in_profile'};
for i = 1:numel(res.rows)
    r = res.rows{i};
    parts = cell(1, numel(cols));
    for c = 1:numel(cols)
        key = cols{c};
        if strcmp(key, 'split')
            parts{c} = r.split;
        elseif any(strcmp(key, int_cols))
            parts{c} = sprintf('%d', r.(key));
        else
            parts{c} = sprintf('%.6f', r.(key));
        end
    end
    fprintf(fid, '%s\n', strjoin(parts, ','));
end
fclose(fid);

seg_path = fullfile(output_dir, 'profile_summary.csv');
fid = fopen(seg_path, 'w');
fprintf(fid, 'segment,profile_id,n_raw,n_kept,n_dropped,split\n');
for s = 1:numel(res.segments)
    st = res.segments(s);
    fprintf(fid, '%d,%d,%d,%d,%d,%s\n', st.segment, st.profile_id, st.n_raw, st.n_kept, st.n_dropped, st.split);
end
fclose(fid);

corr_path = fullfile(output_dir, 'correlations.csv');
fid = fopen(corr_path, 'w');
fprintf(fid, 'feature,pearson_with_%s\n', target);
for j = 1:numel(res.correlation_names)
    fprintf(fid, '%s,%.6f\n', res.correlation_names{j}, res.correlations(j));
end
fclose(fid);

plot_overview(res, col, names, profile_ids, output_dir);
plot_correlation(res, output_dir);
files = {feat_path, seg_path, corr_path, fullfile(output_dir, 'pmsm_overview.png'), fullfile(output_dir, 'pmsm_correlation.png')};
end

function plot_overview(res, col, names, profile_ids, output_dir)
n = numel(profile_ids);
if ismember('t_s', names)
    t = col.t_s;
    xlab = 't_s';
else
    t = (0:n - 1)';
    xlab = 'row';
end
pm = col.(res.target);
i_s2 = col.i_d.^2 + col.i_q.^2;
fig = figure('visible', 'off', 'Position', [100 100 920 620]);
ax1 = subplot(2, 1, 1);
plot(t, pm, 'Color', [0.753 0.224 0.169], 'LineWidth', 1.2); hold on;
ylabel('temperature');
legend(res.target, 'Location', 'northwest');
title('PMSM bench: magnet temperature and current-square (shaded = test profile)');
ax2 = subplot(2, 1, 2);
plot(t, i_s2, 'Color', [0.122 0.306 0.475], 'LineWidth', 1.0); hold on;
ylabel('current square');
xlabel(xlab);
legend('i_d^2 + i_q^2', 'Location', 'northwest');
bounds = 1;
for i = 2:n
    if profile_ids(i) ~= profile_ids(i - 1)
        bounds(end + 1) = i; %#ok<AGROW>
    end
end
bounds(end + 1) = n + 1;
for ax = [ax1, ax2]
    for b = 1:numel(bounds) - 1
        b0 = bounds(b);
        b1 = bounds(b + 1) - 1;
        if any(res.test_profile_ids == profile_ids(b0))
            yl = ylim(ax);
            patch(ax, [t(b0) t(b1) t(b1) t(b0)], [yl(1) yl(1) yl(2) yl(2)], ...
                [0.957 0.816 0.247], 'FaceAlpha', 0.25, 'EdgeColor', 'none');
        end
        plot(ax, [t(b0) t(b0)], ylim(ax), '--', 'Color', [0.6 0.6 0.6], 'LineWidth', 0.6);
    end
    grid(ax, 'on');
end
% keep lines above patches
axes(ax1); uistack_safe(ax1);
print(fig, fullfile(output_dir, 'pmsm_overview.png'), '-dpng', '-r120');
close(fig);
end

function uistack_safe(ax)
% Bring plotted lines in front of the shaded patches when uistack exists.
ch = get(ax, 'Children');
lines = ch(arrayfun(@(h) strcmp(get(h, 'Type'), 'line'), ch));
if ~isempty(lines)
    try
        uistack(lines, 'top');
    catch
    end
end
end

function plot_correlation(res, output_dir)
roll_name = sprintf('i_s2_roll_%d', res.rolls(end));
fig = figure('visible', 'off', 'Position', [100 100 940 430]);
palette = [0.122 0.306 0.475; 0.753 0.224 0.169; 0.118 0.518 0.286; ...
           0.557 0.267 0.678; 0.839 0.537 0.063; 0.067 0.478 0.396];
pids = zeros(numel(res.rows), 1);
for i = 1:numel(res.rows)
    pids(i) = res.rows{i}.profile_id;
end
uniq = [];
for i = 1:numel(pids)
    if ~any(uniq == pids(i))
        uniq(end + 1) = pids(i); %#ok<AGROW>
    end
end
keys = {'i_s2', roll_name};
titles = {'instantaneous i_s^2', ['trailing mean ' roll_name]};
for p = 1:2
    ax = subplot(1, 2, p); hold(ax, 'on');
    key = keys{p};
    for u = 1:numel(uniq)
        xs = []; ys = [];
        for i = 1:numel(res.rows)
            if res.rows{i}.profile_id == uniq(u)
                xs(end + 1) = res.rows{i}.(key); %#ok<AGROW>
                ys(end + 1) = res.rows{i}.(res.target); %#ok<AGROW>
            end
        end
        colr = palette(mod(u - 1, size(palette, 1)) + 1, :);
        scatter(ax, xs, ys, 10, colr, 'filled', 'MarkerFaceAlpha', 0.55, ...
            'DisplayName', sprintf('profile %g', uniq(u)));
    end
    ci = find(strcmp(res.correlation_names, key), 1);
    title(ax, sprintf('%s\nPearson r = %.3f', titles{p}, res.correlations(ci)));
    xlabel(ax, key);
    ylabel(ax, res.target);
    grid(ax, 'on');
    if p == 2
        legend(ax, 'Location', 'best');
    end
end
sgtitle_safe(fig, 'Magnet temperature vs current-square features');
print(fig, fullfile(output_dir, 'pmsm_correlation.png'), '-dpng', '-r120');
close(fig);
end

function sgtitle_safe(fig, txt)
try
    sgtitle(fig, txt);
catch
    annotation(fig, 'textbox', [0 0.94 1 0.06], 'String', txt, ...
        'EdgeColor', 'none', 'HorizontalAlignment', 'center');
end
end

function print_summary(res)
fprintf('rows_raw=%d  kept=%d  dropped_warmup=%d  history=%d\n', ...
    res.n_raw, res.n_kept, res.n_dropped, res.history);
fprintf('profiles=%s  train=%s  test=%s\n', join_ids(res.profile_order), ...
    join_ids(res.train_profile_ids), join_ids(res.test_profile_ids));
fprintf('train_rows=%d  test_rows=%d  features=%d\n', res.n_train, res.n_test, numel(res.feature_names));
fprintf('feature columns: %s\n', strjoin(res.feature_names, ', '));
fprintf('segment  profile  n_raw  n_kept  dropped  split\n');
for s = 1:numel(res.segments)
    st = res.segments(s);
    fprintf('%7d  %7g  %5d  %6d  %7d  %s\n', st.segment, st.profile_id, st.n_raw, st.n_kept, st.n_dropped, st.split);
end
fprintf('Pearson correlation with %s:\n', res.target);
for j = 1:numel(res.correlation_names)
    fprintf('  %-16s  %.4f\n', res.correlation_names{j}, res.correlations(j));
end
end

function s = join_ids(ids)
parts = arrayfun(@(v) sprintf('%g', v), ids, 'UniformOutput', false);
s = strjoin(parts, ',');
end
