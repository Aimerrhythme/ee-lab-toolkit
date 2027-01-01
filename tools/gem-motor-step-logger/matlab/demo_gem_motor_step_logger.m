function demo_gem_motor_step_logger()
%DEMO_GEM_MOTOR_STEP_LOGGER Run the PI speed-step baseline on the shared schedule.
    here = fileparts(mfilename('fullpath'));
    tool = fileparts(here);
    schedule = fullfile(tool, 'examples', 'data', 'reference_schedule.csv');
    controllers = fullfile(tool, 'examples', 'data', 'pi_controllers.csv');
    out = fullfile(tool, 'examples', 'output', 'gem_motor_step_logger_matlab');
    res = gem_motor_step_logger(schedule, controllers, 'output_dir', out, 't_end', 3.0, 'dt', 0.001);
    fprintf('controllers=%d\n', numel(res.controllers));
    rows = res.metric_rows;
    for k = 1:size(rows, 1)
        fprintf('%s seg%d %s ref=%.1f overshoot=%s%% rise=%ss settle=%ss ss_err=%s iae=%s i_peak=%sA\n', ...
            rows{k, 1}, rows{k, 2}, rows{k, 3}, rows{k, 6}, ...
            show(rows{k, 8}), show(rows{k, 9}), show(rows{k, 10}), show(rows{k, 11}), show(rows{k, 12}), show(rows{k, 13}));
    end
    fprintf('saved: %s\n', out);
end

function s = show(v)
    if ~isfinite(v)
        s = 'nan';
    else
        s = sprintf('%.4f', v);
    end
end
