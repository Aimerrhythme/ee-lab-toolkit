function text = format_metrics_table(metrics, costs)
%FORMAT_METRICS_TABLE Text table of step metrics, same columns as Python.
%   TEXT = FORMAT_METRICS_TABLE(METRICS)
%   TEXT = FORMAT_METRICS_TABLE(METRICS, COSTS) adds the scalar cost column.
%   METRICS is a struct array from step_response_metrics / pid_step_metrics.

    if nargin < 2
        costs = [];
    end
    nRows = numel(metrics);
    if ~isempty(costs) && numel(costs) ~= nRows
        error('format_metrics_table:BadOption', 'costs must have one value per metrics row');
    end
    header = sprintf('%-12s %8s %8s %8s %8s %8s %8s %8s %8s %8s %8s', ...
        'name', 'kp', 'ki', 'kd', 'tr', 'Mp%', 'ts', 'ess', 'IAE', 'ISE', 'ITAE');
    if ~isempty(costs)
        header = sprintf('%s %8s', header, 'cost');
    end
    lines = strings(nRows + 1, 1);
    lines(1) = string(header);
    for index = 1:nRows
        row = metrics(index);
        line = sprintf('%-12s %8.3f %8.3f %8.3f %8s %8s %8s %8s %8s %8s %8s', ...
            char(row.name), row.kp, row.ki, row.kd, ...
            fmt_num(row.tr), fmt_num(row.mp_pct), fmt_num(row.ts), fmt_num(row.ess), ...
            fmt_num(row.iae), fmt_num(row.ise), fmt_num(row.itae));
        if ~isempty(costs)
            line = sprintf('%s %8s', line, fmt_num(costs(index)));
        end
        lines(index + 1) = string(line);
    end
    text = char(strjoin(lines, newline));
end

function text = fmt_num(value)
    if ~isfinite(value)
        text = sprintf('%8s', 'nan');
    elseif abs(value) < 5e-4
        text = sprintf('%8.3f', 0);
    else
        text = sprintf('%8.3f', value);
    end
end
