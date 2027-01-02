function demo_opsd_duck_curve_ramp()
%DEMO_OPSD_DUCK_CURVE_RAMP Duck curve and evening ramps on the synthetic OPSD-style sample.
    here = fileparts(mfilename('fullpath'));
    tool = fileparts(here);
    data = fullfile(tool, 'examples', 'data', 'opsd_like_hourly.csv');
    out = fullfile(tool, 'examples', 'output', 'opsd_duck_curve_ramp_matlab');
    res = opsd_duck_curve_ramp(data, 'output_dir', out, 'evening_start', 15, 'evening_end', 21, ...
        'midday_start', 10, 'midday_end', 16);
    fprintf('columns: time=%s load=%s solar=%s wind=%s\n', res.columns.time, res.columns.load, ...
        res.columns.solar, res.columns.wind);
    fprintf('days=%d skipped=%d\n', size(res.daily_rows, 1), numel(res.skipped_days));
    rows = res.summary_rows;
    for k = 1:size(rows, 1)
        fprintf(['%s n=%d RE=%.1f%% midday_min=%.0fMW evening_peak=%.0fMW depth=%.0fMW ' ...
            'ramp1h_mean=%.0fMW ramp3h_mean=%.0fMW ramp3h_max=%.0fMW@%s\n'], ...
            rows{k, 1}, rows{k, 2}, rows{k, 3}, rows{k, 4}, rows{k, 5}, rows{k, 6}, rows{k, 7}, ...
            rows{k, 9}, rows{k, 10}, rows{k, 11});
    end
    fprintf('saved: %s\n', out);
end
