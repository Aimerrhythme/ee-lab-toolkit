function demo_soc_coulomb_baseline()
%DEMO_SOC_COULOMB_BASELINE Inject SOC0 error and current bias on synthetic data.
%   Outputs go to examples/output/ (gitignored). Needs readmatrix (R2019a+).

    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    data = readmatrix(fullfile(toolDir, 'examples', 'data', 'synthetic_battery_current.csv'), ...
        'NumHeaderLines', 1);
    outDir = fullfile(toolDir, 'examples', 'output');
    if exist(outDir, 'dir') ~= 7
        mkdir(outDir);
    end
    res = inject_errors(data(:, 1), data(:, 2), 2.5, 90, 5, 0.05, 1);
    fprintf('max |error| = %.3f %%, final error = %.3f %%, theory final error = %.3f %%\n', ...
        res.max_abs_error, res.final_error, res.theory_final_error);

    fig = figure('Visible', 'off');
    h = res.time_s / 3600;
    subplot(2, 1, 1);
    plot(h, res.soc_true, '-', h, res.soc_est, '--');
    ylabel('SOC (%)'); legend('true', 'coulomb estimate'); grid on;
    subplot(2, 1, 2);
    plot(h, res.error, 'r-');
    ylabel('error (% points)'); xlabel('time (h)'); grid on;
    print(fig, fullfile(outDir, 'soc_coulomb_baseline_demo_matlab.png'), '-dpng');
    close(fig);
end
