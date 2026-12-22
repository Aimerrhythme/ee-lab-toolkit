function res = citylearn_rbc_kpi_eval(csv_path, varargin)
% CITYLEARN_RBC_KPI_EVAL  CityLearn-style TOU rule-based battery control and demand-response KPIs.
%   res = citylearn_rbc_kpi_eval(csv_path, 'output_dir', folder, ...)
%   Mirrors python/citylearn_rbc_kpi_eval.py. No toolboxes, no CityLearn package.
%
%   Input: long-format CSV with columns hour, building_id, non_shiftable_load (kWh),
%   solar_generation (kWh), electricity_pricing, and optional carbon_intensity.
%
%   Name/value options (defaults in brackets):
%     'output_dir'    ''     folder for CSVs and PNG ('' = do not write)
%     'capacity_kwh'  8.0    battery capacity per building
%     'power_kw'      3.0    battery power limit per building
%     'efficiency'    0.95   round-trip efficiency (sqrt split per direction)
%     'soc_min'       0.10
%     'soc_max'       0.90
%     'soc_init'      0.10
%     'valley_price'  0.30   price <= valley_price: valley hours (charge)
%     'peak_price'    1.10   price >= peak_price: peak hours (discharge)

p = struct('output_dir', '', 'capacity_kwh', 8.0, 'power_kw', 3.0, 'efficiency', 0.95, ...
    'soc_min', 0.10, 'soc_max', 0.90, 'soc_init', 0.10, 'valley_price', 0.30, 'peak_price', 1.10);
for k = 1:2:numel(varargin)
    name = lower(char(varargin{k}));
    if ~isfield(p, name), error('unknown parameter: %s', name); end
    p.(name) = varargin{k + 1};
end
if ~(p.efficiency > 0 && p.efficiency <= 1), error('efficiency must be in (0, 1]'); end
if ~(p.capacity_kwh > 0 && p.power_kw >= 0), error('capacity_kwh must be > 0 and power_kw >= 0'); end
if ~(0 <= p.soc_min && p.soc_min < p.soc_max && p.soc_max <= 1), error('need 0 <= soc_min < soc_max <= 1'); end
if ~(p.soc_min <= p.soc_init && p.soc_init <= p.soc_max), error('soc_init must be within [soc_min, soc_max]'); end
if ~(p.valley_price < p.peak_price), error('valley_price must be < peak_price'); end

if ~exist(csv_path, 'file'), error('CSV not found: %s', csv_path); end
d = read_citylearn_csv(csv_path);
hours = d.hours; price = d.price; carbon = d.carbon;
nh = size(d.load, 1); nb = size(d.load, 2);
base_b = d.load - d.solar;
pb = zeros(nh, nb); soc = zeros(nh, nb);
for j = 1:nb
    [pb(:, j), soc(:, j)] = rbc_battery(base_b(:, j), price, p);
end
rbc_b = base_b + pb;
base_net = sum(base_b, 2);
rbc_net = sum(rbc_b, 2);
p_total = sum(pb, 2);
soc_mean = mean(soc, 2);
throughput = sum(abs(pb(:)));
cap_total = nb * p.capacity_kwh;
kb = compute_kpis(base_net, price, carbon, 0.0, cap_total);
kr = compute_kpis(rbc_net, price, carbon, throughput, cap_total);

names = {'peak_net_load_kwh', 'daily_peak_avg_kwh', 'ramping_kwh', 'load_factor', 'electricity_cost', ...
    'carbon_emissions_kg', 'import_energy_kwh', 'export_energy_kwh', 'battery_throughput_kwh', ...
    'equivalent_full_cycles'};
kpi_tbl = zeros(numel(names), 4);
for i = 1:numel(names)
    b = kb.(names{i}); r = kr.(names{i});
    if b ~= 0 && isfinite(b), pct = (r - b) / abs(b) * 100; else, pct = NaN; end
    if strcmp(names{i}, 'battery_throughput_kwh') || strcmp(names{i}, 'equivalent_full_cycles'), pct = NaN; end
    kpi_tbl(i, :) = [b, r, r - b, pct];
end

per_b = zeros(nb, 6);
for j = 1:nb
    per_b(j, :) = [max(base_b(:, j)), max(rbc_b(:, j)), sum(price .* max(base_b(:, j), 0)), ...
        sum(price .* max(rbc_b(:, j), 0)), sum(abs(pb(:, j))), soc(end, j)];
end

hod = mod(hours - hours(1), 24);
res = struct('n_hours', nh, 'n_buildings', nb, 'buildings', {d.buildings}, 'params', p, 'hours', hours, ...
    'hour_of_day', hod, 'price', price, 'carbon', carbon, 'load_total', sum(d.load, 2), ...
    'solar_total', sum(d.solar, 2), 'baseline_net', base_net, 'rbc_net', rbc_net, ...
    'battery_power', p_total, 'soc_mean', soc_mean, 'soc', soc, 'kpi_baseline', kb, 'kpi_rbc', kr, ...
    'kpi_names', {names}, 'kpi_table', kpi_tbl, 'per_building', per_b, 'files', {{}});

fprintf('hours=%d  buildings=%d (%s)\n', nh, nb, strjoin(d.buildings, ', '));
fprintf('battery per building: capacity=%g kWh  power=%g kW  eff=%g  SOC [%g, %g]  init=%g\n', ...
    p.capacity_kwh, p.power_kw, p.efficiency, p.soc_min, p.soc_max, p.soc_init);
fprintf('%-24s%12s%12s%12s%10s\n', 'kpi', 'baseline', 'rbc', 'change', 'change%');
for i = 1:numel(names)
    if isnan(kpi_tbl(i, 4)), pct = '     -'; else, pct = sprintf('%6.2f', kpi_tbl(i, 4)); end
    fprintf('%-24s%12.4f%12.4f%12.4f%10s\n', names{i}, kpi_tbl(i, 1), kpi_tbl(i, 2), kpi_tbl(i, 3), pct);
end

if isempty(p.output_dir), return; end
out = char(p.output_dir);
if ~exist(out, 'dir'), mkdir(out); end

fid = fopen(fullfile(out, 'citylearn_rbc_timeseries.csv'), 'w');
fprintf(fid, 'hour,hour_of_day,electricity_pricing,carbon_intensity,load_total_kwh,solar_total_kwh,baseline_net_kwh,battery_power_kwh,rbc_net_kwh,soc_mean\n');
for t = 1:nh
    if isempty(carbon), ci = NaN; else, ci = carbon(t); end
    fprintf(fid, '%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n', hours(t), hod(t), price(t), ci, ...
        res.load_total(t), res.solar_total(t), base_net(t), p_total(t), rbc_net(t), soc_mean(t));
end
fclose(fid);

fid = fopen(fullfile(out, 'citylearn_rbc_kpi.csv'), 'w');
fprintf(fid, 'kpi,baseline,rbc,change,change_pct\n');
for i = 1:numel(names)
    fprintf(fid, '%s,%.6f,%.6f,%.6f,%s\n', names{i}, kpi_tbl(i, 1), kpi_tbl(i, 2), kpi_tbl(i, 3), fmt_pct(kpi_tbl(i, 4)));
end
fclose(fid);

fid = fopen(fullfile(out, 'citylearn_rbc_buildings.csv'), 'w');
fprintf(fid, 'building_id,baseline_peak_kwh,rbc_peak_kwh,baseline_cost,rbc_cost,throughput_kwh,soc_end\n');
for j = 1:nb
    fprintf(fid, '%s,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n', d.buildings{j}, per_b(j, :));
end
fclose(fid);

plot_results(res, fullfile(out, 'citylearn_rbc_kpi.png'));
res.files = {'citylearn_rbc_timeseries.csv', 'citylearn_rbc_kpi.csv', 'citylearn_rbc_buildings.csv', 'citylearn_rbc_kpi.png'};
end

function s = fmt_pct(x)
if isnan(x), s = 'nan'; else, s = sprintf('%.4f', x); end
end

function [pb, soc] = rbc_battery(base_net, price, p)
% TOU rule-based controller for one building battery. Positive pb = charging.
n = numel(base_net);
eta = sqrt(p.efficiency);
pb = zeros(n, 1); soc = zeros(n, 1);
e = p.soc_init * p.capacity_kwh;
valley = price <= p.valley_price;
peak = price >= p.peak_price;
for t = 1:n
    pw = 0.0;
    if valley(t)
        left = hours_left_in_block(valley, t);
        pw = min(p.power_kw, max(0.0, p.soc_max * p.capacity_kwh - e) / eta / left);
    elseif peak(t)
        if base_net(t) > 0
            left = hours_left_in_block(peak, t);
            pw = -min([p.power_kw, base_net(t), max(0.0, e - p.soc_min * p.capacity_kwh) * eta / left]);
        end
    else
        surplus = max(0.0, -base_net(t));
        pw = min([p.power_kw, surplus, max(0.0, p.soc_max * p.capacity_kwh - e) / eta]);
    end
    if pw > 0
        e = e + pw * eta;
    elseif pw < 0
        e = e + pw / eta;
    end
    e = min(max(e, p.soc_min * p.capacity_kwh), p.soc_max * p.capacity_kwh);
    pb(t) = pw;
    soc(t) = e / p.capacity_kwh;
end
end

function left = hours_left_in_block(mask, t)
% Hours left in the current block including t. If the block is cut by the end of
% the series, estimate its length from the longest complete block of the same type.
n = numel(mask);
k = 0;
while t + k <= n && mask(t + k)
    k = k + 1;
end
if t + k <= n
    left = max(k, 1);
    return;
end
typical = 0;
i = 1;
while i <= n
    if mask(i)
        j = i;
        while j <= n && mask(j)
            j = j + 1;
        end
        if i > 1 && j <= n
            typical = max(typical, j - i);
        end
        i = j;
    else
        i = i + 1;
    end
end
b = 0;
while t - b - 1 >= 1 && mask(t - b - 1)
    b = b + 1;
end
left = max([k, typical - b, 1]);
end

function k = compute_kpis(net, price, carbon, throughput, cap_total)
net = net(:);
imp = max(net, 0);
peak = max(net);
nd = floor(numel(net) / 24);
if nd >= 1
    daily = zeros(nd, 1);
    for dd = 1:nd
        daily(dd) = max(net((dd - 1) * 24 + 1:dd * 24));
    end
    dpa = mean(daily);
else
    dpa = peak;
end
k = struct();
k.peak_net_load_kwh = peak;
k.daily_peak_avg_kwh = dpa;
k.ramping_kwh = sum(abs(diff(net)));
if peak > 0, k.load_factor = mean(net) / peak; else, k.load_factor = NaN; end
k.electricity_cost = sum(price(:) .* imp);
if isempty(carbon), k.carbon_emissions_kg = NaN; else, k.carbon_emissions_kg = sum(carbon(:) .* imp); end
k.import_energy_kwh = sum(imp);
k.export_energy_kwh = sum(max(-net, 0));
k.battery_throughput_kwh = throughput;
if cap_total > 0, k.equivalent_full_cycles = throughput / (2 * cap_total); else, k.equivalent_full_cycles = 0; end
end

function plot_results(res, path)
t = (0:res.n_hours - 1)';
fig = figure('Visible', 'off', 'Position', [100 100 1100 800]);
subplot(3, 1, 1);
plot(t, res.baseline_net, '-', 'Color', [0.53 0.53 0.53], 'LineWidth', 1.2); hold on;
plot(t, res.rbc_net, '-', 'Color', [0.122 0.467 0.706], 'LineWidth', 1.2);
xl = xlim; plot(xl, [0 0], 'k-', 'LineWidth', 0.6);
ylabel('District net load (kWh/h)');
title(sprintf('CityLearn-style RBC vs baseline: %d buildings, %d h', res.n_buildings, res.n_hours));
legend({'Baseline (no battery)', 'TOU rule-based control'}, 'Location', 'northeast');
grid on;
subplot(3, 1, 2);
[ax, h1, h2] = plotyy(t, res.soc_mean, t, res.battery_power, @plot, @bar);
set(h1, 'Color', [0.173 0.627 0.173], 'LineWidth', 1.4);
set(h2, 'FaceColor', [1.0 0.498 0.055], 'EdgeColor', 'none', 'BarWidth', 0.9);
set(ax(1), 'YLim', [0 1], 'YColor', [0.173 0.627 0.173]);
set(ax(2), 'YColor', [0.8 0.4 0.0]);
hold(ax(1), 'on');
plot(ax(1), xlim(ax(1)), [res.params.soc_min res.params.soc_min], ':', 'Color', [0.173 0.627 0.173]);
plot(ax(1), xlim(ax(1)), [res.params.soc_max res.params.soc_max], ':', 'Color', [0.173 0.627 0.173]);
ylabel(ax(1), 'SOC (-)');
ylabel(ax(2), 'Battery power (kWh/h)');
legend(ax(1), [h1, h2], {'Mean battery SOC', 'Battery power (+ charge)'}, 'Location', 'northeast');
grid(ax(1), 'on');
subplot(3, 1, 3);
stairs(t, res.price, '-', 'Color', [0.839 0.153 0.157], 'LineWidth', 1.3);
ylabel('Price (currency/kWh)');
xlabel('Hour');
legend({'TOU price'}, 'Location', 'northeast');
grid on;
print(fig, path, '-dpng', '-r120');
close(fig);
end

function d = read_citylearn_csv(csv_path)
% Plain text parsing of the long-format table (works in MATLAB and Octave).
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
header = strsplit(strtrim(lines{1}), ',', 'CollapseDelimiters', false);
header = cellfun(@(h) strtrim(strrep(h, '"', '')), header, 'UniformOutput', false);
need = {'hour', 'building_id', 'non_shiftable_load', 'solar_generation', 'electricity_pricing'};
idx = zeros(1, 5);
for i = 1:5
    j = find(strcmp(header, need{i}), 1);
    if isempty(j), error('missing column: %s', need{i}); end
    idx(i) = j;
end
ic = find(strcmp(header, 'carbon_intensity'), 1);
has_carbon = ~isempty(ic);
nrow = numel(lines) - 1;
if nrow < 1, error('CSV has no data rows'); end
hr = zeros(nrow, 1); bid = cell(nrow, 1); vals = zeros(nrow, 4);
for r = 1:nrow
    parts = strsplit(lines{r + 1}, ',', 'CollapseDelimiters', false);
    parts = cellfun(@(s) strtrim(strrep(s, '"', '')), parts, 'UniformOutput', false);
    hr(r) = get_num(parts, idx(1), 'hour', r);
    if idx(2) > numel(parts), error('missing building_id at data row %d', r); end
    bid{r} = parts{idx(2)};
    for c = 1:3
        vals(r, c) = get_num(parts, idx(c + 2), need{c + 2}, r);
    end
    if has_carbon, vals(r, 4) = get_num(parts, ic, 'carbon_intensity', r); end
end
buildings = unique(bid, 'stable');
hours = unique(hr);
if any(diff(hours) ~= 1), error('hour column must be a contiguous integer sequence'); end
nh = numel(hours); nb = numel(buildings);
load_ = nan(nh, nb); solar = nan(nh, nb); price = nan(nh, 1); carbon = nan(nh, 1);
for r = 1:nrow
    i = find(hours == hr(r), 1);
    j = find(strcmp(buildings, bid{r}), 1);
    if ~isnan(load_(i, j)), error('duplicate row for hour %d building %s', hr(r), bid{r}); end
    load_(i, j) = vals(r, 1);
    solar(i, j) = vals(r, 2);
    if isnan(price(i)), price(i) = vals(r, 3);
    elseif price(i) ~= vals(r, 3), error('electricity_pricing differs between buildings at hour %d', hr(r)); end
    if has_carbon
        if isnan(carbon(i)), carbon(i) = vals(r, 4);
        elseif carbon(i) ~= vals(r, 4), error('carbon_intensity differs between buildings at hour %d', hr(r)); end
    end
end
if any(isnan(load_(:))) || any(isnan(solar(:))), error('every building must have a row for every hour'); end
if any(load_(:) < 0) || any(solar(:) < 0), error('non_shiftable_load and solar_generation must be >= 0'); end
if any(price < 0), error('electricity_pricing must be >= 0'); end
if has_carbon && any(carbon < 0), error('carbon_intensity must be >= 0'); end
if ~has_carbon, carbon = []; end
d = struct('hours', hours, 'buildings', {buildings(:)'}, 'load', load_, 'solar', solar, 'price', price, 'carbon', carbon);
end

function x = get_num(parts, col, name, r)
if col > numel(parts) || isempty(parts{col}), error('empty value in column %s at data row %d', name, r); end
x = str2double(parts{col});
if isnan(x) && ~strcmpi(parts{col}, 'nan'), error('non-numeric value in column %s at data row %d', name, r); end
if ~isfinite(x), error('non-finite value in column %s at data row %d', name, r); end
end
