function res = magnet_steinmetz_baseline(csv_path, varargin)
% MAGNET_STEINMETZ_BASELINE  Fit the Steinmetz core-loss equation by log-domain least squares.
%   res = magnet_steinmetz_baseline(csv_path, 'output_dir', folder)
%   Mirrors python/magnet_steinmetz_baseline.py.
%
%   Reads a CSV with columns f_hz (Hz), b_pk_t (peak flux density, T) and
%   p_v_w_m3 (core loss density, W/m^3), all positive. Fits
%       ln(P_v) = ln(k) + alpha*ln(f) + beta*ln(B)
%   by ordinary least squares, then reports the relative error
%   (P_fit - P_meas) / P_meas, MAPE and R^2 in the log domain.
%
%   Name/value options:
%     'output_dir'   ''   folder for CSVs and PNGs ('' = do not write)

p = struct('output_dir', '');
for k = 1:2:numel(varargin)
    name = lower(char(varargin{k}));
    if ~isfield(p, name), error('unknown option: %s', name); end
    p.(name) = varargin{k + 1};
end

if ~exist(csv_path, 'file'), error('CSV not found: %s', csv_path); end
[f, b, pv] = read_core_loss_csv(csv_path);
if any(~isfinite([f; b; pv])) || any([f; b; pv] <= 0)
    error('f_hz, b_pk_t and p_v_w_m3 must be positive and finite');
end
n = numel(f);
if n < 4, error('need at least 4 rows to fit 3 Steinmetz parameters'); end

X = [ones(n, 1), log(f), log(b)];
if rank(X) < 3
    error('frequency and flux density must each take at least two distinct values');
end
coef = X \ log(pv);
params = struct('k', exp(coef(1)), 'alpha', coef(2), 'beta', coef(3));
p_fit = params.k .* f .^ params.alpha .* b .^ params.beta;
rel = (p_fit - pv) ./ pv;
lm = log(pv);
ss_res = sum((log(p_fit) - lm) .^ 2);
ss_tot = sum((lm - mean(lm)) .^ 2);
metrics = struct();
metrics.mape_pct = mean(abs(rel)) * 100;
metrics.median_ape_pct = median(abs(rel)) * 100;
metrics.max_ape_pct = max(abs(rel)) * 100;
metrics.rmse_log = sqrt(mean((log(p_fit) - lm) .^ 2));
if ss_tot > 0, metrics.r2_log = 1 - ss_res / ss_tot; else, metrics.r2_log = NaN; end
metrics.mean_rel_pct = mean(rel) * 100;

freqs = unique(f, 'stable');
nf = numel(freqs);
per_freq = zeros(nf, 4);
for i = 1:nf
    sel = f == freqs(i);
    per_freq(i, :) = [freqs(i), sum(sel), mean(abs(rel(sel))) * 100, mean(rel(sel)) * 100];
end

res = struct('n', n, 'params', params, 'metrics', metrics, 'frequencies_hz', freqs(:)', ...
    'per_frequency', per_freq, 'p_fit', p_fit, 'rel_error', rel, 'files', {{}});

fprintf('rows=%d  frequencies=%s\n', n, strjoin(arrayfun(@(x) sprintf('%g', x), freqs(:)', 'UniformOutput', false), ','));
fprintf('k=%.6g  alpha=%.4f  beta=%.4f\n', params.k, params.alpha, params.beta);
fprintf('r2_log=%.4f  rmse_log=%.4f\n', metrics.r2_log, metrics.rmse_log);
fprintf('MAPE=%.2f%%  median_APE=%.2f%%  max_APE=%.2f%%  mean_rel=%.2f%%\n', ...
    metrics.mape_pct, metrics.median_ape_pct, metrics.max_ape_pct, metrics.mean_rel_pct);
fprintf('  f_hz      n   MAPE%%   mean_rel%%\n');
for i = 1:nf
    fprintf('  %-9g %2d  %6.2f  %9.2f\n', per_freq(i, 1), per_freq(i, 2), per_freq(i, 3), per_freq(i, 4));
end

if isempty(p.output_dir), return; end
out = char(p.output_dir);
if ~exist(out, 'dir'), mkdir(out); end

fid = fopen(fullfile(out, 'steinmetz_params.csv'), 'w');
fprintf(fid, 'n,k,alpha,beta,r2_log,rmse_log,mape_pct,median_ape_pct,max_ape_pct,mean_rel_pct\n');
fprintf(fid, '%d,%.8g,%.6f,%.6f,%.6f,%.6f,%.4f,%.4f,%.4f,%.4f\n', n, params.k, params.alpha, params.beta, ...
    metrics.r2_log, metrics.rmse_log, metrics.mape_pct, metrics.median_ape_pct, metrics.max_ape_pct, metrics.mean_rel_pct);
fclose(fid);

fid = fopen(fullfile(out, 'steinmetz_predictions.csv'), 'w');
fprintf(fid, 'index,f_hz,b_pk_t,p_v_w_m3,p_fit_w_m3,rel_error\n');
for i = 1:n
    fprintf(fid, '%d,%.10g,%.10g,%.10g,%.8g,%.6f\n', i, f(i), b(i), pv(i), p_fit(i), rel(i));
end
fclose(fid);

fid = fopen(fullfile(out, 'steinmetz_per_frequency.csv'), 'w');
fprintf(fid, 'f_hz,n,mape_pct,mean_rel_pct\n');
for i = 1:nf
    fprintf(fid, '%.10g,%d,%.4f,%.4f\n', per_freq(i, 1), per_freq(i, 2), per_freq(i, 3), per_freq(i, 4));
end
fclose(fid);

cols = viridis_like(nf);
b_line = logspace(log10(min(b)), log10(max(b)), 60);
fig = figure('Visible', 'off', 'Position', [100 100 720 500]);
hold on;
h = zeros(nf, 1);
labels = cell(nf, 1);
for i = 1:nf
    sel = f == freqs(i);
    h(i) = loglog(b(sel), pv(sel), 'o', 'Color', cols(i, :), 'MarkerSize', 5, 'LineWidth', 1.2);
    loglog(b_line, params.k .* freqs(i) .^ params.alpha .* b_line .^ params.beta, '-', 'Color', cols(i, :), 'LineWidth', 1.2);
    labels{i} = sprintf('%g kHz measured', freqs(i) / 1e3);
end
set(gca, 'XScale', 'log', 'YScale', 'log');
grid on;
xlabel('Peak flux density B (T)');
ylabel('Core loss density P_v (W/m^3)');
title(sprintf('Steinmetz fit: k=%.4g, alpha=%.3f, beta=%.3f', params.k, params.alpha, params.beta));
legend(h, labels, 'Location', 'northwest', 'FontSize', 7, 'NumColumns', 2);
print(fig, fullfile(out, 'steinmetz_fit.png'), '-dpng', '-r120');
close(fig);

fig = figure('Visible', 'off', 'Position', [100 100 1000 420]);
rel_pct = rel * 100;
subplot(1, 2, 1);
nb = min(15, max(5, floor(n / 3)));
edges = linspace(min(rel_pct), max(rel_pct), nb + 1);
cnt = zeros(1, nb);
for j = 1:n
    bin = find(rel_pct(j) >= edges(1:end-1) & rel_pct(j) < edges(2:end), 1);
    if isempty(bin), bin = nb; end  % right edge belongs to the last bin
    cnt(bin) = cnt(bin) + 1;
end
bar(edges(1:end-1) + diff(edges) / 2, cnt, 1, 'FaceColor', [0.298 0.447 0.690], 'EdgeColor', 'w');
hold on;
yl = ylim;
plot([0 0], yl, 'k-', 'LineWidth', 1);
xlabel('Relative error (P_fit - P_meas) / P_meas (%)');
ylabel('Count');
title('Relative error distribution');
subplot(1, 2, 2);
hold on;
h = zeros(nf, 1);
for i = 1:nf
    sel = f == freqs(i);
    h(i) = plot(b(sel), rel_pct(sel), 'o', 'MarkerSize', 5, 'MarkerFaceColor', cols(i, :), 'MarkerEdgeColor', cols(i, :), 'LineStyle', 'none');
    labels{i} = sprintf('%g kHz', freqs(i) / 1e3);
end
set(gca, 'XScale', 'log');
xl = xlim;
plot(xl, [0 0], 'k-', 'LineWidth', 1);
xlim(xl);
grid on;
xlabel('Peak flux density B (T)');
ylabel('Relative error (%)');
title('Relative error vs flux density');
legend(h, labels, 'Location', 'best', 'FontSize', 7);
print(fig, fullfile(out, 'steinmetz_error.png'), '-dpng', '-r120');
close(fig);

res.files = {'steinmetz_params.csv', 'steinmetz_predictions.csv', 'steinmetz_per_frequency.csv', ...
    'steinmetz_fit.png', 'steinmetz_error.png'};
end

function c = viridis_like(n)
% Sample a few anchor colours close to matplotlib's viridis.
anchor = [0.267 0.005 0.329; 0.230 0.322 0.546; 0.128 0.567 0.551; 0.369 0.789 0.383; 0.993 0.906 0.144];
if n == 1, c = anchor(3, :); return; end
t = linspace(0, 1, n);
ta = linspace(0, 1, size(anchor, 1));
c = interp1(ta, anchor, t);
end

function [f, b, pv] = read_core_loss_csv(csv_path)
% Read f_hz, b_pk_t, p_v_w_m3 by header name. Plain text parsing so it also runs in Octave.
fid = fopen(csv_path, 'r');
if fid < 0, error('cannot open CSV: %s', csv_path); end
lines = {};
while true
    ln = fgetl(fid);
    if ~ischar(ln), break; end
    if ~isempty(strtrim(ln)), lines{end + 1} = ln; end %#ok<AGROW>
end
fclose(fid);
if isempty(lines), error('CSV has no header'); end
header = strsplit(strtrim(lines{1}), ',');
header = cellfun(@(h) strtrim(strrep(h, '"', '')), header, 'UniformOutput', false);
need = {'f_hz', 'b_pk_t', 'p_v_w_m3'};
idx = zeros(1, 3);
for i = 1:3
    j = find(strcmp(header, need{i}), 1);
    if isempty(j), error('missing column: %s', need{i}); end
    idx(i) = j;
end
nrow = numel(lines) - 1;
vals = nan(nrow, 3);
for r = 1:nrow
    parts = strsplit(lines{r + 1}, ',', 'CollapseDelimiters', false);
    for i = 1:3
        if idx(i) > numel(parts) || isempty(strtrim(parts{idx(i)}))
            error('empty value in column %s at data row %d', need{i}, r);
        end
        x = str2double(strtrim(parts{idx(i)}));
        if isnan(x) && ~strcmpi(strtrim(parts{idx(i)}), 'nan')
            error('non-numeric value in column %s at data row %d', need{i}, r);
        end
        vals(r, i) = x;
    end
end
f = vals(:, 1);
b = vals(:, 2);
pv = vals(:, 3);
end
