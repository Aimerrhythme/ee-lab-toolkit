function demo_load_lag_calendar_features()
%DEMO_LOAD_LAG_CALENDAR_FEATURES Feature matrix for the synthetic hourly load.
%   From this folder, call demo_load_lag_calendar_features.  Prints the same
%   summary lines as examples/run_demo.py.  Figures go to examples/output/.
    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    csvPath = fullfile(toolDir, 'examples', 'data', 'synthetic_load_hourly.csv');
    holPath = fullfile(toolDir, 'examples', 'data', 'holiday_extra.csv');
    outDir = fullfile(toolDir, 'examples', 'output');
    r = load_lag_calendar_features(csvPath, 'lags', [1 24 168], 'roll_windows', [24 168], ...
        'holiday_csv', holPath, ...
        'output_csv', fullfile(outDir, 'load_lag_calendar_demo_matlab.csv'), ...
        'output_png', fullfile(outDir, 'load_lag_calendar_demo_matlab.png'), 'show', false);
    fprintf('n_rows=%d n_features=%d n_dropped=%d\n', r.n_rows, r.n_features, r.n_dropped);
    fprintf('lags=%s roll_windows=%s\n', local_join(r.lags), local_join(r.roll_windows));
    fprintf('y_mean=%.4f n_holiday_rows=%d n_makeup_rows=%d\n', r.y_mean, r.n_holiday_rows, r.n_makeup_rows);
    head = arrayfun(@(v) sprintf('%.2f', v), r.X(1, 1:4), 'UniformOutput', false);
    fprintf('X_sum=%.4f first_row_head=%s\n', r.X_sum, strjoin(head, ','));
    fprintf('outputs in %s\n', outDir);
end

function s = local_join(v)
    parts = arrayfun(@(x) sprintf('%d', x), v, 'UniformOutput', false);
    s = strjoin(parts, ',');
end
