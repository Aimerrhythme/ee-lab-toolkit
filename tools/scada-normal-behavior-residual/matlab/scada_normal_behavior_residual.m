function res = scada_normal_behavior_residual(csv_path, event_csv, target, features, ridge, smooth_window, ...
    k_sigma, min_consecutive, normal_status, event_id, minutes_per_step, output_csv, output_png)
%SCADA_NORMAL_BEHAVIOR_RESIDUAL Normal-behavior model residual and anomaly scoring on a CARE-style SCADA CSV.
%   res = scada_normal_behavior_residual(csv_path, event_csv, target, features, ridge, smooth_window, ...
%       k_sigma, min_consecutive, normal_status, event_id, minutes_per_step, output_csv, output_png)
%   Optional args may be [] or omitted. Base MATLAB (Octave also works), no toolboxes.
%   Model: target ~ 1 + features (standardised on the fit rows), ridge penalty on slopes only, normal equations.
%   Fit rows: train_test == 'train', status_type_id in normal_status, finite values.
%   residual = measured - predicted; score = trailing mean over smooth_window samples;
%   threshold = mean + k_sigma*std(score on fit rows); alarm = score > threshold for >= min_consecutive samples.
if nargin < 2, event_csv = []; end
if nargin < 3 || isempty(target), target = 'sensor_12_avg'; end
if nargin < 4 || isempty(features)
    features = {'wind_speed_3_avg', 'power_30_avg', 'sensor_5_avg', 'sensor_0_avg', 'sensor_11_avg'};
end
if nargin < 5 || isempty(ridge), ridge = 1e-6; end
if nargin < 6 || isempty(smooth_window), smooth_window = 6; end
if nargin < 7 || isempty(k_sigma), k_sigma = 4.0; end
if nargin < 8 || isempty(min_consecutive), min_consecutive = 6; end
if nargin < 9 || isempty(normal_status), normal_status = [0 2]; end
if nargin < 10, event_id = []; end
if nargin < 11 || isempty(minutes_per_step), minutes_per_step = 10; end
if nargin < 12, output_csv = []; end
if nargin < 13, output_png = []; end
smooth_window = round(smooth_window);
min_consecutive = max(1, round(min_consecutive));

[head, rows] = read_table(csv_path);
for c = {'id', 'train_test', 'status_type_id'}
    if ~any(strcmp(head, c{1})), error('missing column %s', c{1}); end
end
n = numel(rows);
ids = get_num(head, rows, 'id');
status = get_num(head, rows, 'status_type_id');
tt = get_str(head, rows, 'train_test');
if any(strcmp(head, 'time_stamp')), ts = get_str(head, rows, 'time_stamp'); else, ts = repmat({''}, n, 1); end
y = get_num(head, rows, target);
p = numel(features);
X = zeros(n, p);
for j = 1:p, X(:, j) = get_num(head, rows, features{j}); end

is_train = strcmp(tt, 'train');
is_pred = ~is_train;
if ~any(is_train) || ~any(is_pred), error('need both train and prediction rows'); end
finite = isfinite(y) & all(isfinite(X), 2);
fit = is_train & ismember(status, normal_status) & finite;
if sum(fit) <= p + 1, error('too few normal training rows to fit'); end

mu = mean(X(fit, :), 1);
sd = std(X(fit, :), 1, 1);          % population std, like numpy
sd(sd <= 0) = 1;
Xs = bsxfun(@rdivide, bsxfun(@minus, X, mu), sd);
A = [ones(sum(fit), 1), Xs(fit, :)];
G = A' * A;
pen = eye(p + 1) * ridge; pen(1, 1) = 0;
beta = (G + pen) \ (A' * y(fit));
pred = nan(n, 1);
ok = all(isfinite(Xs), 2);
pred(ok) = beta(1) + Xs(ok, :) * beta(2:end);
resid = y - pred;
rf = resid; rf(~isfinite(rf)) = 0;
score = trailing_mean(rf, smooth_window);
thr = mean(score(fit)) + k_sigma * std(score(fit), 1);
above = score > thr;
alarm = consecutive_alarm(above, min_consecutive) & isfinite(resid);

ev = [];
in_event = false(n, 1);
if ~isempty(event_csv)
    ev = read_event(event_csv, event_id);
    in_event = ids >= ev.event_start_id & ids <= ev.event_end_id;
end

p_alarm = alarm & is_pred;
m.n_pred = sum(is_pred);
m.alarm_count_pred = sum(p_alarm);
m.alarm_count_in_event = sum(p_alarm & in_event);
m.false_alarm_count = sum(p_alarm & ~in_event);
m.alarm_count_train = sum(alarm & is_train);
if ~isempty(ev)
    ev_rows = find(in_event & is_pred);
    hit = find(alarm & in_event & is_pred);
    m.event_detected = ~isempty(hit);
    if ~isempty(hit) && ~isempty(ev_rows)
        m.first_alarm_id_in_event = ids(hit(1));
        m.detection_delay_steps = ids(hit(1)) - ev.event_start_id;
        m.detection_delay_hours = m.detection_delay_steps * minutes_per_step / 60;
    else
        m.first_alarm_id_in_event = []; m.detection_delay_steps = []; m.detection_delay_hours = [];
    end
    m.event_coverage = sum(alarm & in_event & is_pred) / max(1, numel(ev_rows));
    outside = is_pred & ~in_event;
    m.false_alarm_rate_outside = sum(alarm & outside) / max(1, sum(outside));
end

res = struct('n_rows', n, 'n_fit', sum(fit), 'n_train', sum(is_train), 'n_pred', sum(is_pred), ...
    'target', target, 'features', {features}, 'coef', beta, 'threshold', thr, 'ridge', ridge, ...
    'smooth_window', smooth_window, 'k_sigma', k_sigma, 'min_consecutive', min_consecutive, ...
    'id', ids, 'train_test', {tt}, 'status_type_id', status, 'measured', y, 'predicted', pred, ...
    'residual', resid, 'score', score, 'alarm', alarm, 'fit_mask', fit, 'in_event', in_event, ...
    'event', ev, 'metrics', m, 'train_rmse', sqrt(mean(resid(fit).^2)), ...
    'first_pred_id', ids(find(is_pred, 1)));

if ~isempty(output_csv)
    fo = fopen(output_csv, 'w');
    fprintf(fo, 'id,time_stamp,train_test,status_type_id,measured,predicted,residual,score,threshold,alarm,in_event\n');
    for i = 1:n
        fprintf(fo, '%d,%s,%s,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%d,%d\n', ids(i), ts{i}, tt{i}, status(i), ...
            y(i), pred(i), resid(i), score(i), thr, alarm(i), in_event(i));
    end
    fclose(fo);
end

fprintf('rows=%d train=%d prediction=%d fit_rows(normal train)=%d  train_fit_RMSE=%.3f\n', ...
    n, res.n_train, res.n_pred, res.n_fit, res.train_rmse);
fprintf('model: %s ~ 1 + %s  (ridge=%g)\n', target, strjoin(features, ' + '), ridge);
s = sprintf('coef: intercept=%.4f', beta(1));
for j = 1:p, s = [s sprintf(' %s=%.4f', features{j}, beta(j + 1))]; end %#ok<AGROW>
fprintf('%s\n', s);
fprintf('smooth_window=%d  k_sigma=%g  min_consecutive=%d  threshold=%.4f\n', smooth_window, k_sigma, min_consecutive, thr);
if ~isempty(ev)
    fprintf('event %s: label=%s ids %d..%d\n', ev.event_id, ev.event_label, ev.event_start_id, ev.event_end_id);
end
fprintf('prediction alarms=%d  in_event=%d  outside_event(false alarms)=%d  train alarms=%d\n', ...
    m.alarm_count_pred, m.alarm_count_in_event, m.false_alarm_count, m.alarm_count_train);
if ~isempty(ev)
    if m.event_detected
        fprintf('event_detected=yes  first_alarm_id=%d  delay=%d steps (%.2f h)  coverage=%.3f\n', ...
            m.first_alarm_id_in_event, m.detection_delay_steps, m.detection_delay_hours, m.event_coverage);
    else
        fprintf('event_detected=no  coverage=%.3f\n', m.event_coverage);
    end
    fprintf('false_alarm_rate_outside=%.4f\n', m.false_alarm_rate_outside);
end

if ~isempty(output_png)
    fig = figure('Visible', 'off', 'Position', [100 100 1100 650]);
    b = res.first_pred_id;
    subplot(2, 1, 1); hold on;
    h1 = plot(ids, y, 'LineWidth', 0.7); h2 = plot(ids, pred, 'LineWidth', 0.7);
    ylabel('target sensor');
    yl = ylim; shade_marks(ev, b, yl);
    legend([h1 h2], {['measured ' strrep(target, '_', '\_')], 'predicted (normal-behavior model)'}, 'Location', 'northwest');
    title('SCADA normal-behavior residual (dotted: train | prediction, shaded: annotated event)');
    subplot(2, 1, 2); hold on;
    g1 = plot(ids, resid, 'Color', [0.7 0.7 0.7]);
    g2 = plot(ids, score, 'Color', [0 0.447 0.741], 'LineWidth', 0.9);
    g3 = plot([ids(1) ids(end)], [thr thr], '--', 'Color', [0.85 0.1 0.1]);
    yl = ylim; shade_marks(ev, b, yl);
    ia = find(alarm);
    g4 = plot(ids(ia), score(ia), 'v', 'Color', [0.85 0.1 0.1], 'MarkerSize', 3);
    ylabel('residual'); xlabel('row id (10-min samples)');
    if isempty(ia)
        legend([g1 g2 g3], {'residual', 'smoothed residual (score)', 'threshold'}, 'Location', 'northwest');
    else
        legend([g1 g2 g3 g4], {'residual', 'smoothed residual (score)', 'threshold', 'alarm'}, 'Location', 'northwest');
    end
    print(fig, output_png, '-dpng'); close(fig);
end
end

function shade_marks(ev, b, yl)
if ~isempty(ev)
    patch([ev.event_start_id ev.event_end_id ev.event_end_id ev.event_start_id], [yl(1) yl(1) yl(2) yl(2)], ...
        [1 0.65 0], 'FaceAlpha', 0.2, 'EdgeColor', 'none', 'HandleVisibility', 'off');
end
plot([b b], yl, 'k:', 'HandleVisibility', 'off');
ylim(yl);
end

function out = trailing_mean(x, w)
n = numel(x); out = zeros(n, 1);
if w <= 1, out = x; return; end
c = [0; cumsum(x)];
for i = 1:n
    lo = max(1, i - w + 1);
    out(i) = (c(i + 1) - c(lo)) / (i - lo + 1);
end
end

function out = consecutive_alarm(flag, mcon)
n = numel(flag); out = false(n, 1); run = 0;
for i = 1:n
    if flag(i), run = run + 1; else, run = 0; end
    out(i) = run >= mcon;
end
end

function [head, rows] = read_table(path)
fid = fopen(path, 'r');
if fid < 0, error('cannot open %s', path); end
lines = {};
while true
    ln = fgetl(fid);
    if ~ischar(ln), break; end
    ln = strtrim(ln);
    if isempty(ln) || ln(1) == '#', continue; end
    lines{end+1} = ln; %#ok<AGROW>
end
fclose(fid);
if isempty(lines), error('empty file: %s', path); end
if numel(strfind(lines{1}, ';')) >= numel(strfind(lines{1}, ',')), sep = ';'; else, sep = ','; end
parts = strsplit(lines{1}, sep, 'CollapseDelimiters', false);
head = strtrim(parts);
rows = cell(numel(lines) - 1, 1);
for i = 2:numel(lines)
    rows{i-1} = strsplit(lines{i}, sep, 'CollapseDelimiters', false);
end
end

function v = get_num(head, rows, name)
j = find(strcmp(head, name), 1);
if isempty(j), error('missing sensor column %s', name); end
v = zeros(numel(rows), 1);
for i = 1:numel(rows), v(i) = str2double(strtrim(rows{i}{j})); end
end

function v = get_str(head, rows, name)
j = find(strcmp(head, name), 1);
v = cell(numel(rows), 1);
for i = 1:numel(rows), v{i} = lower(strtrim(rows{i}{j})); end
if strcmp(name, 'time_stamp')
    for i = 1:numel(rows), v{i} = strtrim(rows{i}{j}); end
end
end

function ev = read_event(path, event_id)
[head, rows] = read_table(path);
for c = {'event_label', 'event_start_id', 'event_end_id'}
    if ~any(strcmp(head, c{1})), error('missing column %s in event info', c{1}); end
end
has_id = any(strcmp(head, 'event_id'));
for i = 1:numel(rows)
    r = rows{i};
    if has_id, eid = strtrim(r{strcmp(head, 'event_id')}); else, eid = ''; end
    if isempty(event_id) || strcmp(eid, num2str(event_id)) || (ischar(event_id) && strcmp(eid, event_id))
        ev = struct('event_id', eid, 'event_label', lower(strtrim(r{strcmp(head, 'event_label')})), ...
            'event_start_id', str2double(r{strcmp(head, 'event_start_id')}), ...
            'event_end_id', str2double(r{strcmp(head, 'event_end_id')}));
        return;
    end
end
error('event_id not found');
end
