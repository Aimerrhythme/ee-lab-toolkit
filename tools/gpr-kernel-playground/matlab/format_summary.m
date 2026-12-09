function text = format_summary(t, yTrue, rows, varargin)
%FORMAT_SUMMARY Demo header, metrics table and posterior means at two hours.
    p = inputParser;
    addParameter(p, 'n_train', 0);
    addParameter(p, 'n_test', 0);
    addParameter(p, 'dt_hours', 0.25);
    addParameter(p, 'peak_kw', 5);
    addParameter(p, 'noise_kw', 0.12);
    addParameter(p, 'seed', 7);
    addParameter(p, 'gap_start', 10);
    addParameter(p, 'gap_end', 14);
    addParameter(p, 'cloud_center', 37);
    addParameter(p, 'probes', [12 37]);
    parse(p, varargin{:});
    o = p.Results;
    if isempty(rows)
        error('format_summary:rows', 'rows must be non-empty');
    end
    t = t(:);
    yTrue = yTrue(:);
    if numel(t) ~= numel(yTrue)
        error('format_summary:size', 't and y_true must have the same length');
    end
    head = sprintf(['n_train=%d n_test=%d dt_h=%.2f peak_kw=%.1f noise_kw=%.2f seed=%d\n' ...
        'gap_h=[%.0f,%.0f) cloud_center_h=%.0f y_mean=%.4f y_std=%.4f\n%s'], ...
        o.n_train, o.n_test, o.dt_hours, o.peak_kw, o.noise_kw, o.seed, ...
        o.gap_start, o.gap_end, o.cloud_center, rows(1).y_mean, rows(1).y_std, ...
        format_metrics_table(rows));
    text = head;
    probes = o.probes(:)';
    for hour = probes
        truthAt = value_at(t, yTrue, hour);
        bits = cell(1, numel(rows));
        for i = 1:numel(rows)
            bits{i} = sprintf('%s=%.4f', rows(i).label, value_at(rows(i).t_pred, rows(i).mean, hour));
        end
        text = sprintf('%s\nprobe t=%.2f truth=%.4f %s', text, hour, truthAt, strjoin(bits, ' '));
    end
end

function value = value_at(times, values, hour)
    idx = find(abs(times(:) - hour) <= 1e-8, 1, 'first');
    if isempty(idx)
        error('format_summary:probe', 'time %g is not in the series', hour);
    end
    value = values(idx);
end
