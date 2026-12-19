function res = pv_ir_metadata_explorer(data_dir, varargin)
% PV_IR_METADATA_EXPLORER  PV infrared image metadata statistics and class comparison board.
%   res = pv_ir_metadata_explorer(data_dir, ...)
%   Mirrors python/pv_ir_metadata_explorer.py (same steps, same tables, same board samples).
%
%   Input: an InfraredSolarModules-style folder containing module_metadata.json
%   ({"<id>": {"image_filepath": "images/<id>.jpg", "anomaly_class": "<class>"}}) and the images.
%
%   Name/value options (defaults):
%     'output_dir'  ''   folder for CSVs and PNGs ('' = do not write)
%     'per_class'   4    thumbnails per class on the board
%     'seed'        42   sampling seed (non-negative integer)
%     'scale'       4    nearest-neighbour enlargement of each 24x40 thumbnail
%
%   The metadata is read with a small regular-expression parser (numeric ids stay intact;
%   jsondecode would rename fields that start with a digit).

p = struct('output_dir', '', 'per_class', 4, 'seed', 42, 'scale', 4);
for k = 1:2:numel(varargin)
    name = lower(char(varargin{k}));
    if ~isfield(p, name), error('unknown option: %s', name); end
    p.(name) = varargin{k + 1};
end
per_class = double(p.per_class); seed = double(p.seed); scale = double(p.scale);
if per_class < 1 || scale < 1 || seed < 0
    error('per_class and scale must be >= 1, seed must be >= 0');
end
PHI = (sqrt(5) - 1) / 2;

% ---- 1. metadata
if exist(data_dir, 'dir')
    img_root = data_dir; meta_path = fullfile(data_dir, 'module_metadata.json');
else
    [img_root, ~, ~] = fileparts(data_dir); meta_path = data_dir;
end
if exist(meta_path, 'file') ~= 2, error('module_metadata.json not found: %s', meta_path); end
txt = fileread(meta_path);
tok = regexp(txt, '"([^"]+)"\s*:\s*\{([^{}]*)\}', 'tokens');
if isempty(tok), error('module_metadata.json must be a non-empty object mapping ids to entries'); end
ids = cell(numel(tok), 1); paths = ids; labels = ids;
for k = 1:numel(tok)
    ids{k} = tok{k}{1};
    body = tok{k}{2};
    fp = regexp(body, '"image_filepath"\s*:\s*"([^"]*)"', 'tokens', 'once');
    ac = regexp(body, '"anomaly_class"\s*:\s*"([^"]*)"', 'tokens', 'once');
    if isempty(fp) || isempty(ac)
        error('entry %s needs image_filepath and anomaly_class', ids{k});
    end
    paths{k} = fp{1}; labels{k} = ac{1};
end
num = str2double(ids);
isnum = ~isnan(num);
[~, ord] = sortrows([~isnum, isnum .* num]);       % numeric ids first, ascending
rest = find(~isnum);
if ~isempty(rest)
    % non-numeric ids: keep them after numeric ones, sorted by text (rare)
    [~, tord] = sort(ids(rest));
    ord = [ord(isnum(ord)); rest(tord)];
end
ids = ids(ord); paths = paths(ord); labels = labels(ord);
n_total = numel(ids);

% ---- 2/3. counts, sorted by count desc then name
names = unique(labels);                             % sorted by name
cnt = zeros(numel(names), 1);
for k = 1:numel(names), cnt(k) = sum(strcmp(labels, names{k})); end
[~, ord] = sortrows([-cnt, (1:numel(names))']);
classes = names(ord); counts = cnt(ord);
ratio = max(counts) / min(counts);

% ---- 5. seeded sample per class
samples = cell(numel(classes), 1);
for c = 1:numel(classes)
    members = find(strcmp(labels, classes{c}));      % id order
    n = numel(members);
    j = (0:n - 1)';
    u = mod((j + 1 + seed) * PHI, 1);
    [~, so] = sortrows([u, j]);
    pick = so(1:min(per_class, n));
    samples{c} = members(pick);
end

% ---- 6. board
first = samples{1}(1);
t0 = read_gray(fullfile(img_root, paths{first}));
[h0, w0] = size(t0);
th = h0 * scale; tw = w0 * scale; gap = max(1, floor(scale / 2));
board = 0.15 * ones(numel(classes) * th + (numel(classes) + 1) * gap, ...
                    per_class * tw + (per_class + 1) * gap);
for r = 1:numel(classes)
    for c = 1:numel(samples{r})
        t = read_gray(fullfile(img_root, paths{samples{r}(c)}));
        ri = min(floor((0:th - 1)' * size(t, 1) / th) + 1, size(t, 1));
        ci = min(floor((0:tw - 1) * size(t, 2) / tw) + 1, size(t, 2));
        y0 = gap + (r - 1) * (th + gap); x0 = gap + (c - 1) * (tw + gap);
        board(y0 + 1:y0 + th, x0 + 1:x0 + tw) = t(ri, ci);
    end
end

res = struct('ids', {ids}, 'image_filepath', {paths}, 'anomaly_class', {labels}, ...
    'classes', {classes}, 'counts', counts, 'shares', counts / n_total, 'total', n_total, ...
    'imbalance_ratio', ratio, 'majority_class', classes{1}, 'minority_class', classes{end}, ...
    'sample_ids', {cellfun(@(m) ids(m), samples, 'UniformOutput', false)}, ...
    'board', board, 'per_class', per_class, 'seed', seed, 'scale', scale);

% ---- summary (same layout as Python format_summary)
fprintf('images=%d  classes=%d  seed=%d  per_class=%d\n', n_total, numel(classes), seed, per_class);
fprintf('%4s  %-15s %5s %7s  board ids\n', 'rank', 'class', 'count', 'share');
for c = 1:numel(classes)
    fprintf('%4d  %-15s %5d %6.1f%%  %s\n', c, classes{c}, counts(c), 100 * counts(c) / n_total, ...
        strjoin(res.sample_ids{c}', ','));
end
fprintf('imbalance ratio (max/min class count) = %.3f  (max %s=%d, min %s=%d)\n', ratio, ...
    classes{1}, max(counts), classes{end}, min(counts));

% ---- 7. outputs
if ~isempty(p.output_dir)
    out = p.output_dir;
    if ~exist(out, 'dir'), mkdir(out); end
    fo = fopen(fullfile(out, 'class_counts.csv'), 'w');
    fprintf(fo, 'rank,class,count,share\n');
    for c = 1:numel(classes)
        fprintf(fo, '%d,%s,%d,%.4f\n', c, classes{c}, counts(c), counts(c) / n_total);
    end
    fclose(fo);
    fo = fopen(fullfile(out, 'board_samples.csv'), 'w');
    fprintf(fo, 'class,slot,id,image_filepath\n');
    for c = 1:numel(classes)
        for s = 1:numel(samples{c})
            m = samples{c}(s);
            fprintf(fo, '%s,%d,%s,%s\n', classes{c}, s, ids{m}, paths{m});
        end
    end
    fclose(fo);

    fig = figure('visible', 'off', 'position', [100 100 800 500]);
    y = 1:numel(classes);
    hb = barh(y, counts);
    set(hb, 'FaceColor', 'flat');
    cmap = repmat([0.12 0.47 0.71], numel(classes), 1);
    cmap(counts == max(counts), :) = repmat([0.84 0.15 0.16], sum(counts == max(counts)), 1);
    set(hb, 'CData', cmap);
    set(gca, 'YTick', y, 'YTickLabel', classes, 'YDir', 'reverse');
    xlim([0, max(counts) * 1.2]);
    for c = 1:numel(classes)
        text(counts(c) + 0.01 * max(counts), c, sprintf('%d (%.1f%%)', counts(c), 100 * counts(c) / n_total), ...
            'VerticalAlignment', 'middle', 'FontSize', 8);
    end
    xlabel('samples');
    title(sprintf('Class distribution: %d images, %d classes, imbalance max/min = %.2f', ...
        n_total, numel(classes), ratio));
    grid on;
    print(fig, fullfile(out, 'class_distribution.png'), '-dpng', '-r120'); close(fig);

    fig = figure('visible', 'off', 'position', [100 100 100 * (2.6 + 1.25 * per_class), ...
        100 * max(3, 0.95 * numel(classes) + 0.8)]);
    imagesc(board, [0 1]); colormap(hot); axis image;
    rh = size(board, 1) / numel(classes); cw = size(board, 2) / per_class;
    labs = cell(numel(classes), 1);
    for c = 1:numel(classes), labs{c} = sprintf('%s (n=%d)', classes{c}, counts(c)); end
    set(gca, 'YTick', (0:numel(classes) - 1) * rh + rh / 2, 'YTickLabel', labs, 'XTick', [], 'FontSize', 8);
    for r = 1:numel(classes)
        for c = 1:numel(samples{r})
            text((c - 1) * cw + 2, (r - 1) * rh + 4, ['#' ids{samples{r}(c)}], 'Color', 'w', 'FontSize', 6);
        end
    end
    title('Class comparison board (rows = classes, seeded random samples)');
    print(fig, fullfile(out, 'class_board.png'), '-dpng', '-r120'); close(fig);
end
end

function g = read_gray(path)
if exist(path, 'file') ~= 2, error('image not found: %s', path); end
a = imread(path);
if isa(a, 'uint16')
    a = double(a) / 65535;
elseif isa(a, 'uint8')
    a = double(a) / 255;
else
    a = double(a);
    if ~isempty(a) && max(a(:)) > 1, a = a / 255; end
end
if ndims(a) == 3
    g = mean(a(:, :, 1:3), 3);
else
    g = a;
end
end
