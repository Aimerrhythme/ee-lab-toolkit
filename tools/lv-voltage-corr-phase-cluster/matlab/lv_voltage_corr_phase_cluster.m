function res = lv_voltage_corr_phase_cluster(voltage_csv, varargin)
% LV_VOLTAGE_CORR_PHASE_CLUSTER  Smart-meter voltage correlation and phase clustering.
%
%   res = lv_voltage_corr_phase_cluster(voltage_csv)
%   res = lv_voltage_corr_phase_cluster(voltage_csv, 'labels_csv', f, 'n_clusters', 3, ...
%                                      'output_dir', d, 'make_plot', true, 'max_gap', 4)
%
%   voltage_csv : wide CSV, first column time, one column per user (volts).
%   labels_csv  : optional CSV with columns user_id, archive_phase.
%
%   Steps: first-order difference -> Pearson correlation -> agglomerative
%   clustering (average linkage, distance 1 - r) cut at n_clusters -> map
%   clusters to archive phases by the one-to-one assignment with most
%   agreements -> accuracy and misclassified users.
%
%   Base MATLAB only (no toolboxes). Teaching use only.

opt.labels_csv = '';
opt.n_clusters = 3;
opt.output_dir = '';
opt.make_plot = true;
opt.max_gap = 4;
for k = 1:2:numel(varargin)
    key = lower(char(varargin{k}));
    if ~isfield(opt, key)
        error('lv_voltage_corr_phase_cluster:badopt', 'unknown option: %s', key);
    end
    opt.(key) = varargin{k + 1};
end
if ~exist(voltage_csv, 'file')
    error('lv_voltage_corr_phase_cluster:nofile', 'file not found: %s', voltage_csv);
end

[users, V] = read_voltage_csv(voltage_csv);
[V, n_dropped] = fill_missing(V, opt.max_gap);
if size(V, 1) < 3
    error('lv_voltage_corr_phase_cluster:short', 'not enough valid samples after removing missing rows');
end
C = diff_correlation(V);
n_clusters = opt.n_clusters;
[labels, merges] = average_linkage_cluster(C, n_clusters);
n_users = numel(users);

has_labels = ~isempty(opt.labels_csv);
archive = cell(1, n_users);
mapping = cell(1, n_clusters);
for c = 1:n_clusters
    mapping{c} = sprintf('C%d', c);
end
if has_labels
    lab = read_labels_csv(opt.labels_csv);
    for i = 1:n_users
        if isKey(lab, users{i})
            archive{i} = lab(users{i});
        else
            archive{i} = '';
        end
    end
    mapping = map_clusters_to_phases(labels, archive, n_clusters);
end
predicted = cell(1, n_users);
for i = 1:n_users
    predicted{i} = mapping{labels(i)};
end

rows = struct('user_id', {}, 'cluster', {}, 'predicted_phase', {}, 'archive_phase', {}, ...
              'correct', {}, 'mean_corr_in_cluster', {}, 'mean_corr_out_cluster', {});
for i = 1:n_users
    members = find(labels == labels(i));
    others = members(members ~= i);
    if isempty(others), mean_in = NaN; else, mean_in = mean(C(i, others)); end
    out = find(labels ~= labels(i));
    if isempty(out), mean_out = NaN; else, mean_out = mean(C(i, out)); end
    rows(i).user_id = users{i};
    rows(i).cluster = labels(i);
    rows(i).predicted_phase = predicted{i};
    rows(i).archive_phase = archive{i};
    if has_labels && ~isempty(archive{i})
        rows(i).correct = double(strcmp(archive{i}, predicted{i}));
    else
        rows(i).correct = NaN;
    end
    rows(i).mean_corr_in_cluster = mean_in;
    rows(i).mean_corr_out_cluster = mean_out;
end

summary = struct();
summary.n_users = n_users;
summary.n_samples_used = size(V, 1);
summary.n_rows_dropped = n_dropped;
summary.n_clusters = n_clusters;
for c = 1:n_clusters
    summary.(sprintf('size_cluster_%d', c)) = sum(labels == c);
    summary.(sprintf('phase_cluster_%d', c)) = mapping{c};
end
misclassified = {};
if has_labels
    scored = find(~cellfun(@isempty, archive));
    n_ok = 0;
    for i = scored
        if rows(i).correct == 1
            n_ok = n_ok + 1;
        else
            misclassified{end + 1} = users{i}; %#ok<AGROW>
        end
    end
    summary.n_labeled = numel(scored);
    summary.n_correct = n_ok;
    if isempty(scored), summary.accuracy = NaN; else, summary.accuracy = n_ok / numel(scored); end
    summary.n_misclassified = numel(misclassified);
end
within = [];
between = [];
for i = 1:n_users
    for j = i + 1:n_users
        if labels(i) == labels(j), within(end + 1) = C(i, j); else, between(end + 1) = C(i, j); end %#ok<AGROW>
    end
end
if isempty(within), summary.mean_corr_within = NaN; else, summary.mean_corr_within = mean(within); end
if isempty(between), summary.mean_corr_between = NaN; else, summary.mean_corr_between = mean(between); end

order = [];
for c = 1:n_clusters
    order = [order, find(labels == c)]; %#ok<AGROW>
end

res = struct('users', {users}, 'corr', C, 'cluster', labels, 'mapping', {mapping}, ...
             'rows', rows, 'summary', summary, 'misclassified', {misclassified}, ...
             'order', order, 'merges', merges, 'voltage', V, 'has_labels', has_labels);

if ~isempty(opt.output_dir)
    if ~exist(opt.output_dir, 'dir'), mkdir(opt.output_dir); end
    write_outputs(res, opt.output_dir);
    if opt.make_plot
        plot_result(res, fullfile(opt.output_dir, 'lv_phase_cluster.png'));
    end
end
print_summary(res);
end

% ---------------------------------------------------------------- readers
function lines = read_lines(path)
fid = fopen(path, 'r');
raw = fread(fid, '*char')';
fclose(fid);
raw = strrep(raw, sprintf('\r'), '');
if ~isempty(raw) && double(raw(1)) == 65279, raw(1) = []; end
lines = strsplit(raw, sprintf('\n'));
if ~isempty(lines) && isempty(lines{end}), lines(end) = []; end
end

function parts = split_csv(line)
parts = strsplit(line, ',', 'CollapseDelimiters', false);
parts = strtrim(parts);
end

function [users, V] = read_voltage_csv(path)
lines = read_lines(path);
if numel(lines) < 3
    error('lv_voltage_corr_phase_cluster:format', 'voltage CSV needs a header and at least 2 data rows');
end
hdr = split_csv(lines{1});
users = hdr(2:end);
if numel(users) < 3 || numel(unique(users)) ~= numel(users)
    error('lv_voltage_corr_phase_cluster:format', 'voltage CSV needs at least 3 uniquely named user columns');
end
n_u = numel(users);
V = NaN(numel(lines) - 1, n_u);
for r = 2:numel(lines)
    parts = split_csv(lines{r});
    for j = 1:n_u
        if j + 1 <= numel(parts) && ~isempty(parts{j + 1})
            V(r - 1, j) = str2double(parts{j + 1});
        end
    end
end
end

function lab = read_labels_csv(path)
lines = read_lines(path);
hdr = lower(split_csv(lines{1}));
iu = find(strcmp(hdr, 'user_id'), 1);
if isempty(iu), iu = 1; end
ip = find(strcmp(hdr, 'archive_phase'), 1);
if isempty(ip), ip = 2; end
lab = containers.Map('KeyType', 'char', 'ValueType', 'char');
for r = 2:numel(lines)
    parts = split_csv(lines{r});
    if numel(parts) < max(iu, ip) || isempty(parts{iu}), continue; end
    lab(parts{iu}) = upper(parts{ip});
end
end

% ---------------------------------------------------------------- core
function [V, n_dropped] = fill_missing(V, max_gap)
[n, m] = size(V);
for j = 1:m
    col = V(:, j);
    bad = find(isnan(col))';
    if isempty(bad), continue; end
    s = 1;
    while s <= numel(bad)
        e = s;
        while e + 1 <= numel(bad) && bad(e + 1) == bad(e) + 1
            e = e + 1;
        end
        a = bad(s); b = bad(e);
        if b - a + 1 <= max_gap && a > 1 && b < n
            col(a:b) = interp1([a - 1, b + 1], [col(a - 1), col(b + 1)], a:b);
        end
        s = e + 1;
    end
    V(:, j) = col;
end
keep = ~any(isnan(V), 2);
n_dropped = sum(~keep);
V = V(keep, :);
end

function C = diff_correlation(V)
D = diff(V, 1, 1);
if any(std(D, 0, 1) == 0)
    error('lv_voltage_corr_phase_cluster:constant', 'a user series is constant after differencing');
end
C = corrcoef(D);
C = min(max(C, -1), 1);
C(1:size(C, 1) + 1:end) = 1;
end

function [labels, merges] = average_linkage_cluster(C, n_clusters)
n = size(C, 1);
if n_clusters < 1 || n_clusters > n
    error('lv_voltage_corr_phase_cluster:k', 'n_clusters must be between 1 and the number of users');
end
dist = 1 - C;
clusters = cell(1, n);
for i = 1:n, clusters{i} = i; end
ids = 1:n;
next_id = n + 1;
merges = zeros(0, 2);
while numel(ids) > n_clusters
    [~, ord] = sort(cellfun(@(g) g(1), clusters(ids)));
    ids_sorted = ids(ord);
    best = Inf; ba = 0; bb = 0;
    for ai = 1:numel(ids_sorted)
        for bi = ai + 1:numel(ids_sorted)
            a = ids_sorted(ai); b = ids_sorted(bi);
            d = mean(mean(dist(clusters{a}, clusters{b})));
            if d < best - 1e-12
                best = d; ba = a; bb = b;
            end
        end
    end
    merged = sort([clusters{ba}, clusters{bb}]);
    merges(end + 1, :) = [best, numel(merged)]; %#ok<AGROW>
    ids = [ids(ids ~= ba & ids ~= bb), next_id];
    clusters{next_id} = merged;
    next_id = next_id + 1;
end
firsts = cellfun(@(k) clusters{k}(1), num2cell(ids));
[~, ord] = sort(firsts);
labels = zeros(1, n);
for ci = 1:numel(ord)
    labels(clusters{ids(ord(ci))}) = ci;
end
end

function mapping = map_clusters_to_phases(labels, archive, n_clusters)
names = {'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'};
phases = unique(archive(~cellfun(@isempty, archive)));
cand = phases(:)';
for k = 1:numel(names)
    if numel(cand) >= n_clusters, break; end
    if ~any(strcmp(cand, names{k})), cand{end + 1} = names{k}; end %#ok<AGROW>
end
cand = sort(cand);
P = permutations_lex(numel(cand), n_clusters);
best_agree = -1;
best_perm = P(1, :);
for r = 1:size(P, 1)
    agree = 0;
    for i = 1:numel(labels)
        if ~isempty(archive{i}) && strcmp(cand{P(r, labels(i))}, archive{i})
            agree = agree + 1;
        end
    end
    if agree > best_agree
        best_agree = agree;
        best_perm = P(r, :);
    end
end
mapping = cand(best_perm);
end

function P = permutations_lex(n, k)
% All ordered k-subsets of 1:n in lexicographic order (like itertools.permutations).
if k == 0
    P = zeros(1, 0);
    return;
end
P = zeros(0, k);
idx = 1:n;
combos = nchoosek(idx, k);  % lexicographic rows
for c = 1:size(combos, 1)
    perms_c = perms_lex_full(combos(c, :));
    P = [P; perms_c]; %#ok<AGROW>
end
% order rows lexicographically
P = sortrows(P);
end

function Q = perms_lex_full(v)
v = sort(v);
if numel(v) <= 1
    Q = v;
    return;
end
Q = zeros(0, numel(v));
for i = 1:numel(v)
    rest = v([1:i - 1, i + 1:end]);
    sub = perms_lex_full(rest);
    Q = [Q; [repmat(v(i), size(sub, 1), 1), sub]]; %#ok<AGROW>
end
end

% ---------------------------------------------------------------- outputs
function s = fmt(x)
if ischar(x)
    s = x;
elseif isnan(x)
    s = '';
elseif x == fix(x) && abs(x) < 1e15
    s = sprintf('%d', x);
else
    s = sprintf('%.6f', x);
end
end

function write_outputs(res, out)
users = res.users;
C = res.corr;
fid = fopen(fullfile(out, 'lv_voltage_corr.csv'), 'w');
fprintf(fid, 'user_id,%s\n', strjoin(users, ','));
for i = 1:numel(users)
    fprintf(fid, '%s', users{i});
    fprintf(fid, ',%.6f', C(i, :));
    fprintf(fid, '\n');
end
fclose(fid);

fid = fopen(fullfile(out, 'lv_phase_assignment.csv'), 'w');
if res.has_labels
    fprintf(fid, 'user_id,cluster,predicted_phase,archive_phase,correct,mean_corr_in_cluster,mean_corr_out_cluster\n');
else
    fprintf(fid, 'user_id,cluster,predicted_phase,mean_corr_in_cluster,mean_corr_out_cluster\n');
end
for i = 1:numel(res.rows)
    r = res.rows(i);
    if res.has_labels
        fprintf(fid, '%s,%d,%s,%s,%s,%s,%s\n', r.user_id, r.cluster, r.predicted_phase, r.archive_phase, ...
                fmt(r.correct), fmt(r.mean_corr_in_cluster), fmt(r.mean_corr_out_cluster));
    else
        fprintf(fid, '%s,%d,%s,%s,%s\n', r.user_id, r.cluster, r.predicted_phase, ...
                fmt(r.mean_corr_in_cluster), fmt(r.mean_corr_out_cluster));
    end
end
fclose(fid);

fid = fopen(fullfile(out, 'lv_phase_summary.csv'), 'w');
fprintf(fid, 'metric,value\n');
f = fieldnames(res.summary);
for k = 1:numel(f)
    fprintf(fid, '%s,%s\n', f{k}, fmt(res.summary.(f{k})));
end
fclose(fid);

fid = fopen(fullfile(out, 'lv_phase_misclassified.csv'), 'w');
fprintf(fid, 'user_id,archive_phase,predicted_phase,cluster\n');
for i = 1:numel(res.rows)
    r = res.rows(i);
    if res.has_labels && ~isempty(r.archive_phase) && r.correct == 0
        fprintf(fid, '%s,%s,%s,%d\n', r.user_id, r.archive_phase, r.predicted_phase, r.cluster);
    end
end
fclose(fid);
end

function plot_result(res, path)
users = res.users;
C = res.corr;
labels = res.cluster;
V = res.voltage;
n_users = numel(users);
palette = [0.839 0.153 0.157; 0.173 0.627 0.173; 0.122 0.467 0.706; 1.000 0.498 0.055];
fig = figure('visible', 'off', 'position', [50 50 1600 520]);

subplot(1, 3, 1);
hold on;
nt = min(96, size(V, 1));
shown = false(1, res.summary.n_clusters);
handles = [];
names = {};
for i = 1:n_users
    c = labels(i);
    col = [0.5 0.5 0.5];
    if c <= size(palette, 1), col = palette(c, :); end
    h = plot(0:nt - 1, V(1:nt, i), 'color', col, 'linewidth', 0.7);
    if ~shown(c)
        shown(c) = true;
        handles(end + 1) = h; %#ok<AGROW>
        names{end + 1} = sprintf('cluster %d -> %s', c, res.mapping{c}); %#ok<AGROW>
    end
end
hold off;
title('User voltages, first day (coloured by cluster)');
xlabel('15-min sample');
ylabel('Voltage (V)');
if ~isempty(handles), legend(handles, names, 'location', 'best', 'fontsize', 8); end
grid on;

subplot(1, 3, 2);
order = res.order;
imagesc(C(order, order), [-1 1]);
colormap(gca, rdbu());
colorbar;
set(gca, 'xtick', 1:n_users, 'xticklabel', users(order), 'ytick', 1:n_users, 'yticklabel', users(order), 'fontsize', 6);
try, xtickangle(90); catch, end
hold on;
cs = zeros(1, res.summary.n_clusters);
for c = 1:res.summary.n_clusters, cs(c) = sum(labels == c); end
b = cumsum(cs);
for k = 1:numel(b) - 1
    plot([0.5, n_users + 0.5], [b(k) + 0.5, b(k) + 0.5], 'k-', 'linewidth', 0.8);
    plot([b(k) + 0.5, b(k) + 0.5], [0.5, n_users + 0.5], 'k-', 'linewidth', 0.8);
end
hold off;
axis square;
title({'Correlation of first differences', '(users ordered by cluster)'});

subplot(1, 3, 3);
hold on;
for i = 1:n_users
    r = res.rows(i);
    col = [0.5 0.5 0.5];
    if r.cluster <= size(palette, 1), col = palette(r.cluster, :); end
    if res.has_labels && ~isnan(r.correct) && r.correct == 0, col = [0 0 0]; end
    bar(i, r.mean_corr_in_cluster, 'facecolor', col, 'edgecolor', col);
end
h2 = plot(1:n_users, [res.rows.mean_corr_out_cluster], 'k.', 'markersize', 8);
hold off;
set(gca, 'xtick', 1:n_users, 'xticklabel', users, 'fontsize', 6);
try, xtickangle(90); catch, end
xlim([0.3, n_users + 0.7]);
ylabel('Mean correlation');
s = res.summary;
if isfield(s, 'accuracy')
    if isempty(res.misclassified), mis = 'none'; else, mis = strjoin(res.misclassified, ', '); end
    title({'In-cluster mean correlation per user', ...
           sprintf('accuracy %.3f, misclassified (black): %s', s.accuracy, mis)}, 'fontsize', 10);
else
    title('In-cluster mean correlation per user');
end
legend(h2, {'mean corr to other clusters'}, 'location', 'best', 'fontsize', 8);

print(fig, path, '-dpng', '-r120');
close(fig);
end

function cmap = rdbu()
anchors = [0.019608 0.188235 0.380392; 0.129412 0.400000 0.674510; 0.262745 0.576471 0.764706; ...
           0.572549 0.772549 0.870588; 0.819608 0.898039 0.941176; 0.968627 0.968627 0.968627; ...
           0.992157 0.858824 0.780392; 0.956863 0.647059 0.509804; 0.839216 0.376471 0.301961; ...
           0.698039 0.094118 0.168627; 0.403922 0.000000 0.050980];
x = linspace(0, 1, size(anchors, 1));
xi = linspace(0, 1, 256);
cmap = interp1(x, anchors, xi);
end

function print_summary(res)
s = res.summary;
fprintf('users=%d samples_used=%d rows_dropped=%d clusters=%d\n', s.n_users, s.n_samples_used, s.n_rows_dropped, s.n_clusters);
parts = cell(1, s.n_clusters);
for c = 1:s.n_clusters
    parts{c} = sprintf('%d->%s n=%d', c, s.(sprintf('phase_cluster_%d', c)), s.(sprintf('size_cluster_%d', c)));
end
fprintf('cluster sizes: %s\n', strjoin(parts, ', '));
fprintf('mean corr within=%.4f between=%.4f\n', s.mean_corr_within, s.mean_corr_between);
if isfield(s, 'accuracy')
    if isempty(res.misclassified), mis = 'none'; else, mis = strjoin(res.misclassified, ', '); end
    fprintf('accuracy=%.4f (%d/%d) misclassified: %s\n', s.accuracy, s.n_correct, s.n_labeled, mis);
end
end
