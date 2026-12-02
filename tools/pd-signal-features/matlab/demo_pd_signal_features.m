function demo_pd_signal_features()
%DEMO_PD_SIGNAL_FEATURES Denoise the synthetic PD-like signal and export features.
%   Outputs go to examples/output/ (gitignored). Needs readmatrix (R2019a+).

    here = fileparts(mfilename('fullpath'));
    addpath(here);
    toolDir = fileparts(here);
    data = readmatrix(fullfile(toolDir, 'examples', 'data', 'synthetic_pd_signal.csv'), 'NumHeaderLines', 1);
    res = analyze_pd_signal(data(:, 1), data(:, 2));
    f = res.features; s = res.summary;

    outDir = fullfile(toolDir, 'examples', 'output');
    if exist(outDir, 'dir') ~= 7
        mkdir(outDir);
    end
    T = table(f.id, f.t_s, f.phase_deg, f.polarity, f.amplitude, f.width_us, f.start_idx, f.end_idx, ...
        'VariableNames', {'id', 't_s', 'phase_deg', 'polarity', 'amplitude', 'width_us', 'start_idx', 'end_idx'});
    writetable(T, fullfile(outDir, 'pd_signal_features_demo_matlab.csv'));

    fprintf('fs = %.0f kHz, samples = %d\n', s.fs_hz / 1e3, s.n_samples);
    fprintf('noise sigma (high-passed, MAD) = %.4f, detect threshold = %.4f\n', s.sigma_hp, s.threshold);
    fprintf('rms raw / high-passed / denoised = %.4f / %.4f / %.4f\n', s.rms_raw, s.rms_highpassed, s.rms_denoised);
    fprintf('pulses = %d (+%d / -%d), mean amp = %.3f, max amp = %.3f, mean width = %.1f us\n', ...
        s.n_peaks, s.n_positive, s.n_negative, s.amp_mean, s.amp_max, s.width_mean_us);
    disp(['phase counts (30 deg bins): ' num2str(res.phase_counts)]);

    tm = res.t * 1e3;
    fig = figure('Visible', 'off', 'Position', [100 100 1000 900]);
    subplot(3, 1, 1);
    plot(tm, res.raw, 'Color', [0.3 0.3 0.3]);
    title('Before: raw line voltage'); ylabel('voltage (p.u.)');
    subplot(3, 1, 2); hold on;
    plot(tm, res.highpassed, 'Color', [0.7 0.7 0.7]);
    plot(tm, res.denoised, 'b');
    yline(s.threshold, 'r:'); yline(-s.threshold, 'r:');
    plot(f.t_s * 1e3, f.polarity .* f.amplitude, 'rv');
    title(sprintf('After: %d pulses detected', s.n_peaks));
    xlabel('time (ms)'); ylabel('voltage (p.u.)');
    legend({'high-passed', 'high-pass + Haar denoise'}, 'Location', 'northeast');
    subplot(3, 1, 3);
    centers = 0.5 * (res.phase_edges(1:end-1) + res.phase_edges(2:end));
    bar(centers, res.phase_counts);
    title('Pulse count vs power-frequency phase'); xlabel('phase (deg)'); ylabel('count');
    saveas(fig, fullfile(outDir, 'pd_signal_features_demo_matlab.png'));
    close(fig);
    fprintf('outputs: %s\n', outDir);
end
