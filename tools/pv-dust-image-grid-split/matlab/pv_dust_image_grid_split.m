function res = pv_dust_image_grid_split(data_dir, varargin)
% PV_DUST_IMAGE_GRID_SPLIT  PV dust image sample grid and stratified dataset split.
%   res = pv_dust_image_grid_split(data_dir, ...)
%   Mirrors python/pv_dust_image_grid_split.py (same steps, same tables).
%
%   Input: a folder with one sub-folder per class (e.g. clean/, dusty/, bird_drop/).
%
%   Name/value options (defaults):
%     'output_dir'  ''                 folder for the CSV tables ('' = do not write)
%     'output_png'  ''                 labelled sample grid PNG ('' = do not write)
%     'fractions'   [0.7 0.15 0.15]    train / val / test fractions
%     'seed'        42                 split seed (non-negative integer)
%     'per_class'   6                  samples per class in the grid
%     'tile'        64                 tile size in pixels
%
%   Steps:
%     1. classes = sub-folder names sorted; images sorted by file name
%     2. quality stats: width, height, brightness (mean of R,G,B), contrast (std of RGB mean)
%     3. stratified split: key u = mod((j + 1 + seed) * phi, 1) for rank j = 0..n-1 in a class;
%        sort by key; first n_train -> train, next n_val -> val, rest -> test
%        (counts by largest remainder of n * fractions)
%     4. sample grid with per_class evenly spaced samples per class
%     5. export split_manifest.csv, class_counts.csv, split_counts.csv, image_quality.csv

p = struct('output_dir', '', 'output_png', '', 'fractions', [0.7 0.15 0.15], ...
           'seed', 42, 'per_class', 6, 'tile', 64);
for k = 1:2:numel(varargin)
    name = varargin{k};
    if ~isfield(p, name), error('pv_dust_image_grid_split:option', 'unknown option %s', name); end
    p.(name) = varargin{k + 1};
end
fr = p.fractions(:)';
if numel(fr) ~= 3 || any(fr < 0) || abs(sum(fr) - 1) > 1e-9
    error('pv_dust_image_grid_split:fractions', 'fractions must be three non-negative numbers summing to 1');
end
phi = (sqrt(5) - 1) / 2;
splits = {'train', 'val', 'test'};
exts = {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'};

if ~exist(data_dir, 'dir')
    error('pv_dust_image_grid_split:nodir', 'data folder not found: %s', data_dir);
end
d = dir(data_dir);
names = {};
for i = 1:numel(d)
    if d(i).isdir && d(i).name(1) ~= '.'
        names{end + 1} = d(i).name; %#ok<AGROW>
    end
end
names = sort(names);

classes = {};
recs = struct('class', {}, 'file', {}, 'path', {});
for c = 1:numel(names)
    f = dir(fullfile(data_dir, names{c}));
    files = {};
    for i = 1:numel(f)
        if f(i).isdir, continue; end
        [~, ~, e] = fileparts(f(i).name);
        if any(strcmp(lower(e), exts)), files{end + 1} = f(i).name; end %#ok<AGROW>
    end
    if isempty(files), continue; end
    files = sort(files);
    classes{end + 1} = names{c}; %#ok<AGROW>
    for i = 1:numel(files)
        recs(end + 1) = struct('class', names{c}, 'file', files{i}, ...
            'path', [names{c} '/' files{i}]); %#ok<AGROW>
    end
end
if isempty(recs)
    error('pv_dust_image_grid_split:noimages', 'no images found in class sub-folders of %s', data_dir);
end
N = numel(recs);
K = numel(classes);

for i = 1:N
    img = read_rgb(fullfile(data_dir, recs(i).class, recs(i).file));
    gray = mean(img, 3);
    recs(i).height = size(img, 1);
    recs(i).width = size(img, 2);
    recs(i).brightness = mean(img(:));
    recs(i).contrast = std(gray(:), 1);
    recs(i).split = '';
end

% stratified split
cls_of = {recs.class};
for c = 1:K
    idx = find(strcmp(cls_of, classes{c}));
    n = numel(idx);
    cnt = largest_remainder(n, fr);
    keys = mod(((0:n - 1) + 1 + p.seed) * phi, 1);
    [~, order] = sort(keys);           % sort is stable: ties keep rank order
    for r = 1:n
        j = order(r);
        if r <= cnt(1), s = 'train';
        elseif r <= cnt(1) + cnt(2), s = 'val';
        else, s = 'test';
        end
        recs(idx(j)).split = s;
    end
end

counts = zeros(K, 1);
split_counts = zeros(K, 3);
bright_mean = zeros(K, 1); bright_std = zeros(K, 1); contr_mean = zeros(K, 1);
sp_of = {recs.split};
for c = 1:K
    m = strcmp(cls_of, classes{c});
    counts(c) = sum(m);
    for s = 1:3
        split_counts(c, s) = sum(m & strcmp(sp_of, splits{s}));
    end
    b = [recs(m).brightness];
    bright_mean(c) = mean(b);
    bright_std(c) = std(b, 1);
    contr_mean(c) = mean([recs(m).contrast]);
end
sizes = unique([[recs.width]' [recs.height]'], 'rows');

grid = build_grid(data_dir, classes, recs, p.per_class, p.tile, 2);

res = struct('data_dir', data_dir, 'classes', {classes}, 'records', recs, ...
    'counts', counts, 'split_counts', split_counts, 'brightness_mean', bright_mean, ...
    'brightness_std', bright_std, 'contrast_mean', contr_mean, 'sizes', sizes, ...
    'fractions', fr, 'seed', p.seed, 'n_total', N, 'n_classes', K, ...
    'imbalance_ratio', max(counts) / min(counts), 'grid', grid);
res.summary = format_summary(res);

if ~isempty(p.output_dir), write_tables(res, p.output_dir); end
if ~isempty(p.output_png), save_grid_png(res, p.output_png, p.tile, 2); end
disp(res.summary);
end

% ------------------------------------------------------------------ helpers
function img = read_rgb(path)
x = imread(path);
if isa(x, 'uint16'), sc = 65535; elseif isa(x, 'uint8'), sc = 255; else, sc = 1; end
a = double(x) / sc;
if sc == 1 && max(a(:)) > 1, a = a / 255; end
if ndims(a) == 2, a = repmat(a, [1 1 3]); end
img = a(:, :, 1:3);
end

function base = largest_remainder(n, fr)
raw = n * fr;
base = floor(raw + 1e-9);
left = n - sum(base);
rem = raw - base;
[~, order] = sort(rem, 'descend');    % stable: ties keep earlier split first
for k = 1:left
    base(order(k)) = base(order(k)) + 1;
end
end

function out = resize_nn(img, t)
h = size(img, 1); w = size(img, 2);
ri = min(floor(((0:t - 1) + 0.5) * h / t) + 1, h);
ci = min(floor(((0:t - 1) + 0.5) * w / t) + 1, w);
out = img(ri, ci, :);
end

function idx = pick_evenly(n, k)
if n <= k, idx = 1:n; return; end
idx = floor(((0:k - 1) + 0.5) * n / k) + 1;
end

function grid = build_grid(root, classes, recs, per_class, tile, gap)
cls_of = {recs.class};
rows = cell(1, numel(classes));
for c = 1:numel(classes)
    sel = find(strcmp(cls_of, classes{c}));
    pick = pick_evenly(numel(sel), per_class);
    row = [];
    for t = 1:per_class
        if t <= numel(pick)
            r = recs(sel(pick(t)));
            tl = resize_nn(read_rgb(fullfile(root, r.class, r.file)), tile);
        else
            tl = 0.9 * ones(tile, tile, 3);
        end
        if t > 1, row = cat(2, row, ones(tile, gap, 3)); end %#ok<AGROW>
        row = cat(2, row, tl); %#ok<AGROW>
    end
    rows{c} = row;
end
grid = rows{1};
for c = 2:numel(classes)
    grid = cat(1, grid, ones(gap, size(grid, 2), 3), rows{c});
end
end

function save_grid_png(res, path, tile, gap)
d = fileparts(path);
if ~isempty(d) && ~exist(d, 'dir'), mkdir(d); end
K = res.n_classes;
fig = figure('visible', 'off', 'color', 'w');
image(min(max(res.grid, 0), 1));
axis image;
set(gca, 'xtick', []);
set(gca, 'ytick', (tile + gap) * (0:K - 1) + tile / 2 + 0.5);
labels = cell(1, K);
for c = 1:K
    labels{c} = sprintf('%s (n=%d)', res.classes{c}, res.counts(c));
end
set(gca, 'yticklabel', labels);
title('PV dust image samples by class (synthetic demo)');
print(fig, path, '-dpng', '-r120');
close(fig);
end

function write_tables(res, d)
if ~exist(d, 'dir'), mkdir(d); end
fid = fopen(fullfile(d, 'split_manifest.csv'), 'w');
fprintf(fid, 'path,class,split,width,height,brightness,contrast\n');
for i = 1:numel(res.records)
    r = res.records(i);
    fprintf(fid, '%s,%s,%s,%d,%d,%.6f,%.6f\n', r.path, r.class, r.split, r.width, r.height, ...
        r.brightness, r.contrast);
end
fclose(fid);
fid = fopen(fullfile(d, 'class_counts.csv'), 'w');
fprintf(fid, 'class,count,share,brightness_mean,brightness_std,contrast_mean\n');
for c = 1:res.n_classes
    fprintf(fid, '%s,%d,%.4f,%.6f,%.6f,%.6f\n', res.classes{c}, res.counts(c), ...
        res.counts(c) / res.n_total, res.brightness_mean(c), res.brightness_std(c), res.contrast_mean(c));
end
fclose(fid);
fid = fopen(fullfile(d, 'split_counts.csv'), 'w');
fprintf(fid, 'class,train,val,test,total\n');
for c = 1:res.n_classes
    fprintf(fid, '%s,%d,%d,%d,%d\n', res.classes{c}, res.split_counts(c, :), sum(res.split_counts(c, :)));
end
tot = sum(res.split_counts, 1);
fprintf(fid, 'all,%d,%d,%d,%d\n', tot, sum(tot));
fclose(fid);
fid = fopen(fullfile(d, 'image_quality.csv'), 'w');
fprintf(fid, 'width,height,count\n');
for i = 1:size(res.sizes, 1)
    m = [res.records.width] == res.sizes(i, 1) & [res.records.height] == res.sizes(i, 2);
    fprintf(fid, '%d,%d,%d\n', res.sizes(i, 1), res.sizes(i, 2), sum(m));
end
fclose(fid);
end

function s = format_summary(res)
fr = res.fractions;
lines = {sprintf('PV dust image grid & split: %d images, %d classes, fractions %.2f/%.2f/%.2f, seed %d', ...
    res.n_total, res.n_classes, fr(1), fr(2), fr(3), res.seed), ...
    'class        count   share  bright  contr  train   val  test'};
for c = 1:res.n_classes
    lines{end + 1} = sprintf('%-12s %5d  %6.3f  %6.3f  %5.3f  %5d %5d %5d', res.classes{c}, ...
        res.counts(c), res.counts(c) / res.n_total, res.brightness_mean(c), res.contrast_mean(c), ...
        res.split_counts(c, :)); %#ok<AGROW>
end
tot = sum(res.split_counts, 1);
lines{end + 1} = sprintf('%-12s %5d  %6.3f  %6s  %5s  %5d %5d %5d', 'all', res.n_total, 1.0, '', '', tot);
lines{end + 1} = sprintf('imbalance ratio (max/min class count) = %.3f', res.imbalance_ratio);
sz = 'image sizes (WxH: count): ';
for i = 1:size(res.sizes, 1)
    m = [res.records.width] == res.sizes(i, 1) & [res.records.height] == res.sizes(i, 2);
    if i > 1, sz = [sz ', ']; end %#ok<AGROW>
    sz = [sz sprintf('%dx%d: %d', res.sizes(i, 1), res.sizes(i, 2), sum(m))]; %#ok<AGROW>
end
lines{end + 1} = sz;
s = strjoin(lines, sprintf('\n'));
end
