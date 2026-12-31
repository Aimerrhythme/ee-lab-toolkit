function res = skippd_sky_cloud_ratio(manifest_csv, power_csv, varargin)
% SKIPPD_SKY_CLOUD_RATIO  Sky-image red-blue ratio cloud fraction and PV ramps.
%
%   res = skippd_sky_cloud_ratio(manifest_csv, power_csv)
%   res = skippd_sky_cloud_ratio(manifest_csv, power_csv, 'rbr_threshold', 0.6, ...
%                               'output_dir', d, 'make_plot', true)
%
%   manifest_csv : columns timestamp, image (path relative to the manifest).
%   power_csv    : columns timestamp, pv_power_kw.
%   timestamp format: yyyy-mm-dd HH:MM
%
%   RBR = R / max(B, 1). A pixel is cloud when RBR >= rbr_threshold.
%   Saturated sun-disk pixels (R >= 245, G >= 235, B >= 180) are excluded.
%   Forward ramp over h minutes: (P(t+h) - P(t)) / h, in kW/min.
%
%   Base MATLAB only (no toolboxes). Teaching use only.

opt.rbr_threshold = 0.6;
opt.output_dir = '';
opt.make_plot = true;
for k = 1:2:numel(varargin)
    key = lower(char(varargin{k}));
    if ~isfield(opt, key)
        error('skippd_sky_cloud_ratio:badopt', 'unknown option: %s', key);
    end
    opt.(key) = varargin{k + 1};
end
if ~exist(manifest_csv, 'file')
    error('skippd_sky_cloud_ratio:nofile', 'file not found: %s', manifest_csv);
end
if ~exist(power_csv, 'file')
    error('skippd_sky_cloud_ratio:nofile', 'file not found: %s', power_csv);
end

[base, stamps, images] = read_manifest(manifest_csv);
power = read_power(power_csv);
n = numel(stamps);
horizons = [5, 15];

mean_rbr = zeros(n, 1);
mean_nrbr = zeros(n, 1);
cloud_fraction = zeros(n, 1);
valid_fraction = zeros(n, 1);
pv = zeros(n, 1);
rgb_store = cell(n, 1);

for i = 1:n
    img_path = fullfile(base, images{i});
    if ~exist(img_path, 'file')
        error('skippd_sky_cloud_ratio:noimage', 'image not found: %s', img_path);
    end
    rgb = load_rgb(img_path);
    feat = cloud_features(rgb, opt.rbr_threshold);
    if ~isKey(power, stamps{i})
        error('skippd_sky_cloud_ratio:nopower', 'no PV power for timestamp %s', stamps{i});
    end
    mean_rbr(i) = feat.mean_rbr;
    mean_nrbr(i) = feat.mean_nrbr;
    cloud_fraction(i) = feat.cloud_fraction;
    valid_fraction(i) = feat.valid_fraction;
    pv(i) = power(stamps{i});
    rgb_store{i} = rgb;
end

index = containers.Map(stamps, num2cell(1:n));
d_cloud = nan(n, 1);
delta = nan(n, numel(horizons));
ramp = nan(n, numel(horizons));
for i = 1:n
    prev = shift_stamp(stamps{i}, -5);
    if isKey(index, prev)
        j = index(prev);
        d_cloud(i) = cloud_fraction(i) - cloud_fraction(j);
    end
    for h = 1:numel(horizons)
        fut = shift_stamp(stamps{i}, horizons(h));
        if isKey(index, fut)
            j = index(fut);
            delta(i, h) = pv(j) - pv(i);
            ramp(i, h) = delta(i, h) / horizons(h);
        end
    end
end

summary = struct();
summary.n_images = n;
summary.rbr_threshold = opt.rbr_threshold;
summary.mean_cloud_fraction = mean(cloud_fraction);
summary.min_cloud_fraction = min(cloud_fraction);
summary.max_cloud_fraction = max(cloud_fraction);
[summary.corr_cloud_power, summary.n_cloud_power] = pearson(cloud_fraction, pv);
for h = 1:numel(horizons)
    [c, m] = pearson(cloud_fraction, ramp(:, h));
    summary.(sprintf('corr_cloud_ramp%d', horizons(h))) = c;
    summary.(sprintf('n_ramp%d', horizons(h))) = m;
end
[summary.corr_dcloud5_ramp15, summary.n_dcloud5_ramp15] = pearson(d_cloud, ramp(:, 2));

res = struct();
res.timestamps = stamps;
res.images = images;
res.mean_rbr = mean_rbr;
res.mean_nrbr = mean_nrbr;
res.cloud_fraction = cloud_fraction;
res.valid_fraction = valid_fraction;
res.d_cloud_5min = d_cloud;
res.pv_power_kw = pv;
res.delta_p_kw = delta;
res.ramp_kw_per_min = ramp;
res.horizons = horizons;
res.summary = summary;

if ~isempty(opt.output_dir)
    if ~exist(opt.output_dir, 'dir')
        mkdir(opt.output_dir);
    end
    write_features(fullfile(opt.output_dir, 'sky_cloud_features.csv'), res);
    write_summary(fullfile(opt.output_dir, 'sky_cloud_summary.csv'), summary);
    if opt.make_plot
        plot_result(fullfile(opt.output_dir, 'sky_cloud_ratio.png'), res, rgb_store);
    end
    res.output_dir = opt.output_dir;
end
print_summary(res);
end

function [base, stamps, images] = read_manifest(path)
base = fileparts(path);
if isempty(base)
    base = '.';
end
fid = fopen(path, 'r');
header = fgetl(fid);
cols = strsplit(strtrim(header), ',');
it = find(strcmp(cols, 'timestamp'), 1);
ii = find(strcmp(cols, 'image'), 1);
if isempty(it) || isempty(ii)
    fclose(fid);
    error('skippd_sky_cloud_ratio:manifest', 'manifest needs columns timestamp, image');
end
stamps = {};
images = {};
while true
    line = fgetl(fid);
    if ~ischar(line)
        break;
    end
    if isempty(strtrim(line))
        continue;
    end
    parts = strsplit(line, ',');
    ts = strtrim(parts{it});
    im = strtrim(parts{ii});
    if isempty(ts) || isempty(im)
        continue;
    end
    stamps{end+1} = ts; %#ok<AGROW>
    images{end+1} = im; %#ok<AGROW>
end
fclose(fid);
if isempty(stamps)
    error('skippd_sky_cloud_ratio:manifest', 'manifest has no image rows');
end
stamps = stamps(:);
images = images(:);
end

function power = read_power(path)
fid = fopen(path, 'r');
header = fgetl(fid);
cols = strsplit(strtrim(header), ',');
it = find(strcmp(cols, 'timestamp'), 1);
ip = find(strcmp(cols, 'pv_power_kw'), 1);
if isempty(it) || isempty(ip)
    fclose(fid);
    error('skippd_sky_cloud_ratio:power', 'power CSV needs columns timestamp, pv_power_kw');
end
power = containers.Map('KeyType', 'char', 'ValueType', 'double');
while true
    line = fgetl(fid);
    if ~ischar(line)
        break;
    end
    if isempty(strtrim(line))
        continue;
    end
    parts = strsplit(line, ',');
    ts = strtrim(parts{it});
    val = strtrim(parts{ip});
    if isempty(ts) || isempty(val)
        continue;
    end
    power(ts) = str2double(val);
end
fclose(fid);
if power.Count == 0
    error('skippd_sky_cloud_ratio:power', 'power CSV has no rows');
end
end

function rgb = load_rgb(path)
[img, map] = imread(path);
if ~isempty(map)
    img = ind2rgb(img, map);
end
if ndims(img) == 2
    img = repmat(img, [1, 1, 3]);
end
img = img(:, :, 1:3);
if isfloat(img)
    if max(img(:)) <= 1
        img = round(double(img) * 255);
    else
        img = double(img);
    end
else
    img = double(img);
end
rgb = img;
end

function feat = cloud_features(rgb, thr)
r = rgb(:, :, 1);
g = rgb(:, :, 2);
b = rgb(:, :, 3);
sun = (r >= 245) & (g >= 235) & (b >= 180);
valid = ~sun;
n_valid = sum(valid(:));
if n_valid == 0
    error('skippd_sky_cloud_ratio:pixels', 'no valid pixels after sun-disk exclusion');
end
rbr = r ./ max(b, 1);
nrbr = (r - b) ./ (r + b + 1e-6);
cloud = valid & (rbr >= thr);
feat.mean_rbr = mean(rbr(valid));
feat.mean_nrbr = mean(nrbr(valid));
feat.cloud_fraction = sum(cloud(:)) / n_valid;
feat.valid_fraction = n_valid / numel(valid);
end

function [c, n] = pearson(x, y)
ok = isfinite(x) & isfinite(y);
x = x(ok);
y = y(ok);
n = numel(x);
if n < 3
    c = NaN;
    return;
end
x = x - mean(x);
y = y - mean(y);
den = sqrt(sum(x .* x) * sum(y .* y));
if den == 0
    c = NaN;
    return;
end
c = sum(x .* y) / den;
end

function out = shift_stamp(ts, minutes)
dn = datenum(ts, 'yyyy-mm-dd HH:MM');
out = datestr(dn + minutes / (24 * 60), 'yyyy-mm-dd HH:MM');
end

function s = fmt(v)
if ~isfinite(v)
    s = 'nan';
else
    s = sprintf('%.6f', v);
end
end

function write_features(path, res)
fid = fopen(path, 'w');
fprintf(fid, 'timestamp,image,mean_rbr,mean_nrbr,cloud_fraction,valid_fraction,d_cloud_5min,pv_power_kw,delta_p_5min_kw,ramp_5min_kw_per_min,delta_p_15min_kw,ramp_15min_kw_per_min\n');
for i = 1:numel(res.timestamps)
    fprintf(fid, '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n', ...
        res.timestamps{i}, res.images{i}, ...
        fmt(res.mean_rbr(i)), fmt(res.mean_nrbr(i)), fmt(res.cloud_fraction(i)), ...
        fmt(res.valid_fraction(i)), fmt(res.d_cloud_5min(i)), fmt(res.pv_power_kw(i)), ...
        fmt(res.delta_p_kw(i, 1)), fmt(res.ramp_kw_per_min(i, 1)), ...
        fmt(res.delta_p_kw(i, 2)), fmt(res.ramp_kw_per_min(i, 2)));
end
fclose(fid);
end

function write_summary(path, summary)
fid = fopen(path, 'w');
fprintf(fid, 'metric,value\n');
keys = {'n_images', 'rbr_threshold', 'mean_cloud_fraction', 'min_cloud_fraction', 'max_cloud_fraction', ...
    'corr_cloud_power', 'n_cloud_power', 'corr_cloud_ramp5', 'n_ramp5', 'corr_cloud_ramp15', 'n_ramp15', ...
    'corr_dcloud5_ramp15', 'n_dcloud5_ramp15'};
ints = {'n_images', 'n_cloud_power', 'n_ramp5', 'n_ramp15', 'n_dcloud5_ramp15'};
for i = 1:numel(keys)
    k = keys{i};
    v = summary.(k);
    if any(strcmp(ints, k))
        fprintf(fid, '%s,%d\n', k, v);
    else
        fprintf(fid, '%s,%s\n', k, fmt(v));
    end
end
fclose(fid);
end

function print_summary(res)
s = res.summary;
fprintf('images: %d\n', s.n_images);
fprintf('rbr_threshold: %.3f\n', s.rbr_threshold);
fprintf('cloud_fraction mean/min/max: %.4f / %.4f / %.4f\n', ...
    s.mean_cloud_fraction, s.min_cloud_fraction, s.max_cloud_fraction);
fprintf('corr(cloud_fraction, pv_power): %.4f  n=%d\n', s.corr_cloud_power, s.n_cloud_power);
fprintf('corr(cloud_fraction, ramp_5min): %.4f  n=%d\n', s.corr_cloud_ramp5, s.n_ramp5);
fprintf('corr(cloud_fraction, ramp_15min): %.4f  n=%d\n', s.corr_cloud_ramp15, s.n_ramp15);
fprintf('corr(d_cloud_5min, ramp_15min): %.4f  n=%d\n', s.corr_dcloud5_ramp15, s.n_dcloud5_ramp15);
end

function plot_result(path, res, rgb_store)
cf = res.cloud_fraction;
[~, order] = sort(cf);
picks = [order(1), order(floor(numel(order) / 2) + 1), order(end)];
% Python argsort is 0-based median index len//2. Match that.
picks(2) = order(floor(numel(order) / 2) + 1);
titles = {'lowest cloud fraction', 'median cloud fraction', 'highest cloud fraction'};
fig = figure('visible', 'off', 'position', [100, 100, 1100, 660]);
for k = 1:3
    subplot(2, 3, k);
    idx = picks(k);
    image(uint8(rgb_store{idx}));
    axis image off;
    title(sprintf('%s\n%s  cf=%.3f', titles{k}, res.timestamps{idx}, cf(idx)));
end
subplot(2, 3, 4);
t = 0:numel(cf)-1;
% plotyy keeps the dual axis compatible with Octave, which has no yyaxis.
[axd, h1, h2] = plotyy(t, cf, t, res.pv_power_kw);
set(h1, 'color', [0.30, 0.47, 0.66]);
set(h2, 'color', [0.96, 0.52, 0.09]);
ylabel(axd(1), 'cloud fraction');
ylabel(axd(2), 'PV power (kW)');
xlabel(axd(1), 'sample (5 min)');
title('cloud fraction and PV power');

subplot(2, 3, 5);
ramp15 = res.ramp_kw_per_min(:, 2);
ok = isfinite(ramp15);
scatter(cf(ok), ramp15(ok), 16, [0.30, 0.47, 0.66], 'filled');
hold on;
xl = xlim;
plot(xl, [0, 0], 'color', [0.6, 0.6, 0.6]);
xlabel('cloud fraction');
ylabel('15 min ramp (kW/min)');
title('cloud fraction vs 15 min ramp');

subplot(2, 3, 6);
dcf = res.d_cloud_5min;
ok = isfinite(dcf) & isfinite(ramp15);
scatter(dcf(ok), ramp15(ok), 16, [0.33, 0.64, 0.29], 'filled');
hold on;
xl = xlim;
plot(xl, [0, 0], 'color', [0.6, 0.6, 0.6]);
xlabel('5 min change of cloud fraction');
ylabel('15 min ramp (kW/min)');
title('cloud change vs 15 min ramp');
print(fig, path, '-dpng', '-r120');
close(fig);
end
