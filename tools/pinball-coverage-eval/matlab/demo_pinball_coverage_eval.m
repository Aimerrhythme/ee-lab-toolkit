function demo_pinball_coverage_eval()
%DEMO_PINBALL_COVERAGE_EVAL Evaluate synthetic quantile forecasts.
%   Outputs go to examples/output/ (gitignored). Needs readmatrix (R2019a+).

    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    csvPath = fullfile(toolDir, 'examples', 'data', 'synthetic_quantile_forecasts.csv');
    fid = fopen(csvPath, 'r'); head = fgetl(fid); fclose(fid);
    names = strsplit(strtrim(head), ',');
    isq = strncmp(names, 'q', 1);
    taus = cellfun(@(s) str2double(s(2:end)), names(isq));
    data = readmatrix(csvPath, 'NumHeaderLines', 1);
    t = data(:, 1); y = data(:, 2); Q = data(:, isq);
    res = evaluate_quantiles(y, Q, taus);

    outDir = fullfile(toolDir, 'examples', 'output');
    if exist(outDir, 'dir') ~= 7
        mkdir(outDir);
    end
    disp('tau   pinball  observed  calib_err');
    for j = 1:numel(taus)
        fprintf('%.2f  %7.4f  %8.3f  %+9.3f\n', taus(j), res.pinball(j), res.observed_freq(j), res.calib_error(j));
    end
    fprintf('mean pinball = %.4f, nominal %.0f%% interval: coverage = %.1f %%, mean width = %.3f, crossing rate = %.1f %%\n', ...
        res.mean_pinball, 100 * res.interval_nominal, 100 * res.coverage, res.mean_width, 100 * res.crossing_rate);

    n = min(numel(t), 96);
    f = figure('Visible', 'off', 'Position', [100 100 1000 400]);
    subplot(1, 2, 1);
    fill([t(1:n); flipud(t(1:n))], [Q(1:n, 1); flipud(Q(1:n, end))], [0.7 0.8 1], 'EdgeColor', 'none'); hold on;
    plot(t(1:n), y(1:n), 'k.');
    xlabel('t (h)'); title('First 96 samples');
    subplot(1, 2, 2);
    plot([0 1], [0 1], 'k--'); hold on;
    plot(taus, res.observed_freq, 'o-');
    xlabel('nominal tau'); ylabel('observed frequency'); title('Reliability diagram');
    saveas(f, fullfile(outDir, 'pinball_coverage_eval_demo_matlab.png'));
    close(f);
end
