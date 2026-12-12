function result = mcsa_sideband_spectrum(csvPath, varargin)
%MCSA_SIDEBAND_SPECTRUM Stator-current spectrum with broken-rotor-bar sideband markers.
%   result = mcsa_sideband_spectrum(csvPath, 'f_supply', 50, 'poles', 4, ...
%       'window', 'hann', 'k_max', 2, 'search_tol_hz', 0.6, 'threshold_db', -50)
%   CSV columns: t_s,i_healthy_a,i_broken_a[,speed_rpm].
%   Slip precedence: slip > speed_rpm > median of the speed column.
%   Sidebands are searched at (1 +/- 2*k*s)*f for k = 1..k_max and reported in dB
%   relative to each record's fundamental. Base MATLAB / Octave, no toolbox.
    p = inputParser;
    addParameter(p, 'f_supply', 50);
    addParameter(p, 'poles', 4);
    addParameter(p, 'speed_rpm', []);
    addParameter(p, 'slip', []);
    addParameter(p, 'healthy_col', 'i_healthy_a');
    addParameter(p, 'broken_col', 'i_broken_a');
    addParameter(p, 'time_col', 't_s');
    addParameter(p, 'speed_col', 'speed_rpm');
    addParameter(p, 'window', 'hann');
    addParameter(p, 'k_max', 2);
    addParameter(p, 'search_tol_hz', 0.6);
    addParameter(p, 'threshold_db', -50);
    addParameter(p, 'span_hz', 12);
    addParameter(p, 'output_csv', '');
    addParameter(p, 'output_png', '');
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    o = p.Results;
    window = lower(strtrim(char(o.window)));
    if ~any(strcmp(window, {'hann', 'hamming', 'rect'}))
        error('mcsa_sideband_spectrum:window', 'window must be hann, hamming or rect');
    end
    kMax = round(o.k_max);
    if kMax < 1
        error('mcsa_sideband_spectrum:k_max', 'k_max must be >= 1');
    end
    if ~(o.search_tol_hz > 0)
        error('mcsa_sideband_spectrum:tol', 'search_tol_hz must be positive');
    end
    data = local_load(csvPath, o.time_col, o.healthy_col, o.broken_col, o.speed_col);
    nSync = local_sync_speed(o.f_supply, o.poles);
    if ~isempty(o.slip)
        s = double(o.slip);
        speed = nSync * (1 - s);
        source = 'slip';
    elseif ~isempty(o.speed_rpm)
        speed = double(o.speed_rpm);
        s = local_slip(speed, o.f_supply, o.poles);
        source = 'speed_rpm';
    elseif ~isempty(data.speed)
        speed = median(data.speed);
        s = local_slip(speed, o.f_supply, o.poles);
        source = ['median ' o.speed_col];
    else
        error('mcsa_sideband_spectrum:slip', 'no slip given and no %s column; pass slip or speed_rpm', o.speed_col);
    end
    if ~(s > 0 && s < 0.5 / kMax)
        error('mcsa_sideband_spectrum:slip', 'slip must satisfy 0 < s < 0.5/k_max so the lower sidebands stay positive');
    end
    if 2 * s * o.f_supply <= o.search_tol_hz
        error('mcsa_sideband_spectrum:tol', 'search_tol_hz must be smaller than the sideband spacing 2*s*f');
    end
    fs = data.fs;
    if (1 + 2 * kMax * s) * o.f_supply + o.search_tol_hz >= fs / 2
        error('mcsa_sideband_spectrum:fs', 'sampling rate too low for the requested sidebands');
    end

    names = {'healthy', 'broken'};
    signals = {data.healthy, data.broken};
    spectra = struct();
    for i = 1:2
        [freqs, amp] = local_amplitude_spectrum(signals{i}, fs, window);
        spectra.(names{i}).freqs = freqs;
        spectra.(names{i}).amp = amp;
    end
    [rows, fundamental] = local_sideband_table(spectra, names, s, o.f_supply, kMax, ...
        o.search_tol_hz, o.threshold_db);

    result = struct();
    result.fs = fs;
    result.n = numel(data.t);
    result.t = data.t;
    result.window = window;
    result.f_supply = double(o.f_supply);
    result.poles = round(o.poles);
    result.sync_rpm = nSync;
    result.speed_rpm = speed;
    result.speed_source = source;
    result.slip = s;
    result.k_max = kMax;
    result.search_tol_hz = o.search_tol_hz;
    result.spectra = spectra;
    result.fundamental = fundamental;
    result.table = rows;
    result.features = local_features(rows, names);
    result.signals = struct('healthy', data.healthy, 'broken', data.broken);
    result.summary = local_summary(result, names);
    if ~isempty(o.output_csv)
        local_write_table(o.output_csv, rows);
    end
    if ~isempty(o.output_png) || o.show
        local_plot(result, names, o.output_png, o.show, o.span_hz);
    end
end

function nSync = local_sync_speed(fSupply, poles)
    if ~(fSupply > 0)
        error('mcsa_sideband_spectrum:f_supply', 'f_supply must be positive');
    end
    if poles < 2 || round(poles) ~= poles || mod(round(poles), 2) ~= 0
        error('mcsa_sideband_spectrum:poles', 'poles must be an even integer >= 2');
    end
    nSync = 120 * double(fSupply) / round(poles);
end

function s = local_slip(speed, fSupply, poles)
    nSync = local_sync_speed(fSupply, poles);
    if ~isfinite(speed) || speed <= 0 || speed > nSync
        error('mcsa_sideband_spectrum:speed', 'speed_rpm must be in (0, n_s=%g] for a motoring induction machine', nSync);
    end
    s = (nSync - speed) / nSync;
end

function data = local_load(csvPath, timeCol, healthyCol, brokenCol, speedCol)
    fid = fopen(csvPath, 'r');
    if fid < 0
        error('mcsa_sideband_spectrum:io', 'cannot open %s', csvPath);
    end
    header = fgetl(fid);
    if ischar(header) && ~isempty(header) && double(header(1)) == 65279
        header = header(2:end);
    end
    if ~ischar(header)
        fclose(fid);
        error('mcsa_sideband_spectrum:columns', 'empty CSV');
    end
    hdr = strtrim(strsplit(strtrim(header), ','));
    iT = find(strcmp(hdr, timeCol), 1);
    iH = find(strcmp(hdr, healthyCol), 1);
    iB = find(strcmp(hdr, brokenCol), 1);
    iS = [];
    if ~isempty(speedCol)
        iS = find(strcmp(hdr, speedCol), 1);
    end
    if isempty(iT) || isempty(iH) || isempty(iB)
        fclose(fid);
        error('mcsa_sideband_spectrum:columns', 'missing column %s, %s or %s', timeCol, healthyCol, brokenCol);
    end
    cols = [iT, iH, iB];
    if ~isempty(iS)
        cols = [cols, iS];
    end
    fmt = repmat('%f', 1, numel(hdr));
    raw = textscan(fid, fmt, 'Delimiter', ',', 'CollectOutput', true, 'EmptyValue', NaN);
    fclose(fid);
    m = raw{1};
    if size(m, 2) < max(cols)
        error('mcsa_sideband_spectrum:row', 'CSV rows have fewer columns than the header');
    end
    m = m(:, cols);
    m = m(~all(isnan(m), 2), :);
    if size(m, 1) < 64
        error('mcsa_sideband_spectrum:length', 'need at least 64 samples');
    end
    if any(~isfinite(m(:)))
        error('mcsa_sideband_spectrum:values', 'CSV contains non-finite values');
    end
    t = m(:, 1);
    dt = diff(t);
    if any(dt <= 0)
        error('mcsa_sideband_spectrum:time', '%s must be strictly increasing', timeCol);
    end
    data.t = t;
    data.fs = 1 / median(dt);
    data.healthy = m(:, 2);
    data.broken = m(:, 3);
    data.speed = [];
    if ~isempty(iS)
        data.speed = m(:, 4);
    end
end

function w = local_window(n, window)
    k = (0:n - 1)';
    switch window
        case 'rect'
            w = ones(n, 1);
        case 'hann'
            w = 0.5 - 0.5 * cos(2 * pi * k / (n - 1));
        otherwise
            w = 0.54 - 0.46 * cos(2 * pi * k / (n - 1));
    end
end

function [freqs, amp] = local_amplitude_spectrum(x, fs, window)
    x = x(:) - mean(x);
    n = numel(x);
    w = local_window(n, window);
    X = fft(x .* w);
    half = floor(n / 2) + 1;
    amp = abs(X(1:half)) * 2 / sum(w);
    amp(1) = amp(1) / 2;
    if mod(n, 2) == 0
        amp(end) = amp(end) / 2;
    end
    freqs = (0:half - 1)' * fs / n;
end

function db = local_db(amp, ref)
    db = 20 * log10(max(amp, 1e-300) / max(ref, 1e-300));
end

function [fPeak, aPeak] = local_peak_near(freqs, amp, f0, tol)
    idx = find(abs(freqs - f0) <= tol + 1e-12);
    if isempty(idx)
        error('mcsa_sideband_spectrum:peak', 'no FFT bin within %g Hz of %.3f Hz', tol, f0);
    end
    [aPeak, j] = max(amp(idx));
    fPeak = freqs(idx(j));
end

function [rows, fundamental] = local_sideband_table(spectra, names, s, fSupply, kMax, tol, thresholdDb)
    fundamental = struct();
    for i = 1:numel(names)
        [f1, a1] = local_peak_near(spectra.(names{i}).freqs, spectra.(names{i}).amp, fSupply, max(tol, 0.5));
        fundamental.(names{i}).f_hz = f1;
        fundamental.(names{i}).amp_a = a1;
    end
    rows = struct('record', {}, 'k', {}, 'side', {}, 'f_expected_hz', {}, 'f_peak_hz', {}, ...
        'amp_a', {}, 'db_rel_fundamental', {}, 'rise_db', {}, 'above_threshold', {});
    sides = {'lower', 'upper'};
    signs = [-1, 1];
    for i = 1:numel(names)
        a1 = fundamental.(names{i}).amp_a;
        for k = 1:kMax
            for q = 1:2
                fExp = (1 + signs(q) * 2 * k * s) * fSupply;
                [fPk, aPk] = local_peak_near(spectra.(names{i}).freqs, spectra.(names{i}).amp, fExp, tol);
                r = numel(rows) + 1;
                rows(r).record = names{i};
                rows(r).k = k;
                rows(r).side = sides{q};
                rows(r).f_expected_hz = fExp;
                rows(r).f_peak_hz = fPk;
                rows(r).amp_a = aPk;
                rows(r).db_rel_fundamental = local_db(aPk, a1);
                rows(r).rise_db = NaN;
                rows(r).above_threshold = local_db(aPk, a1) >= thresholdDb;
            end
        end
    end
    if all(ismember({'healthy', 'broken'}, names))
        for r = 1:numel(rows)
            dh = local_lookup(rows, 'healthy', rows(r).k, rows(r).side);
            db = local_lookup(rows, 'broken', rows(r).k, rows(r).side);
            rows(r).rise_db = db - dh;
        end
    end
end

function v = local_lookup(rows, record, k, side)
    v = NaN;
    for r = 1:numel(rows)
        if strcmp(rows(r).record, record) && rows(r).k == k && strcmp(rows(r).side, side)
            v = rows(r).db_rel_fundamental;
            return;
        end
    end
end

function feats = local_features(rows, names)
    feats = struct();
    for i = 1:numel(names)
        lo = local_lookup(rows, names{i}, 1, 'lower');
        up = local_lookup(rows, names{i}, 1, 'upper');
        feats.(names{i}).k1_lower_db = lo;
        feats.(names{i}).k1_upper_db = up;
        feats.(names{i}).k1_mean_db = 0.5 * (lo + up);
        feats.(names{i}).k1_upper_minus_lower_db = up - lo;
    end
end

function text = local_summary(result, names)
    lines = {};
    lines{end + 1} = sprintf('fs=%.1f Hz n=%d window=%s f=%g Hz poles=%d n_s=%.1f rpm', ...
        result.fs, result.n, result.window, result.f_supply, result.poles, result.sync_rpm);
    lines{end + 1} = sprintf('speed=%.2f rpm (%s) slip=%.5f 2sf=%.3f Hz', ...
        result.speed_rpm, result.speed_source, result.slip, 2 * result.slip * result.f_supply);
    for i = 1:numel(names)
        fund = result.fundamental.(names{i});
        lines{end + 1} = sprintf('%s: fundamental %.2f Hz, %.4f A (0 dB)', names{i}, fund.f_hz, fund.amp_a);
    end
    lines{end + 1} = 'record,k,side,f_expected_hz,f_peak_hz,db_rel_fundamental,rise_db';
    for r = 1:numel(result.table)
        row = result.table(r);
        lines{end + 1} = sprintf('%s,%d,%s,%.3f,%.3f,%.2f,%.2f', row.record, row.k, row.side, ...
            row.f_expected_hz, row.f_peak_hz, row.db_rel_fundamental, row.rise_db);
    end
    for i = 1:numel(names)
        ft = result.features.(names{i});
        lines{end + 1} = sprintf('%s features: k1_lower=%.2f dB k1_upper=%.2f dB k1_mean=%.2f dB upper-lower=%.2f dB', ...
            names{i}, ft.k1_lower_db, ft.k1_upper_db, ft.k1_mean_db, ft.k1_upper_minus_lower_db);
    end
    text = strjoin(lines, newline);
    if ~ischar(text)
        text = char(text);
    end
end

function local_ensure_dir(path)
    folder = fileparts(path);
    if ~isempty(folder) && ~exist(folder, 'dir')
        mkdir(folder);
    end
end

function local_write_table(path, rows)
    local_ensure_dir(path);
    fid = fopen(path, 'w');
    if fid < 0
        error('mcsa_sideband_spectrum:io', 'cannot write %s', path);
    end
    fprintf(fid, 'record,k,side,f_expected_hz,f_peak_hz,amp_a,db_rel_fundamental,rise_db,above_threshold\n');
    for r = 1:numel(rows)
        row = rows(r);
        fprintf(fid, '%s,%d,%s,%.4f,%.4f,%.6f,%.3f,%.3f,%d\n', row.record, row.k, row.side, ...
            row.f_expected_hz, row.f_peak_hz, row.amp_a, row.db_rel_fundamental, row.rise_db, ...
            double(row.above_threshold));
    end
    fclose(fid);
end

function local_plot(result, names, outputPng, showFig, spanHz)
    vis = 'off';
    if showFig
        vis = 'on';
    end
    fig = figure('Visible', vis, 'Position', [100 100 1000 750]);
    colors = struct('healthy', [0.122 0.467 0.706], 'broken', [0.839 0.153 0.157]);
    f = result.f_supply;
    s = result.slip;
    t = result.t;
    nShow = min(numel(t), round(0.2 * result.fs));
    subplot(2, 1, 1);
    hold on;
    for i = 1:numel(names)
        plot(t(1:nShow), result.signals.(names{i})(1:nShow), '-', 'LineWidth', 0.8, ...
            'Color', colors.(names{i}), 'DisplayName', names{i});
    end
    xlabel('t (s)');
    ylabel('stator current (A)');
    title(sprintf('Stator current, first %.2f s', t(nShow) - t(1)));
    legend('Location', 'northeast');
    subplot(2, 1, 2);
    hold on;
    for i = 1:numel(names)
        db = local_db(result.spectra.(names{i}).amp, result.fundamental.(names{i}).amp_a);
        plot(result.spectra.(names{i}).freqs, db, '-', 'LineWidth', 0.9, ...
            'Color', colors.(names{i}), 'DisplayName', names{i});
    end
    for k = 1:result.k_max
        for sgn = [-1, 1]
            fx = (1 + sgn * 2 * k * s) * f;
            plot([fx, fx], [-90, 5], '--', 'Color', [0.5 0.5 0.5], 'LineWidth', 0.7, ...
                'HandleVisibility', 'off');
            if sgn > 0
                label = sprintf('(1+%ds)f', 2 * k);
            else
                label = sprintf('(1-%ds)f', 2 * k);
            end
            text(fx, -3 - 6 * (k - 1), label, 'HorizontalAlignment', 'center', ...
                'VerticalAlignment', 'top', 'FontSize', 8, 'Color', [0.41 0.41 0.41]);
        end
    end
    for r = 1:numel(result.table)
        row = result.table(r);
        plot(row.f_peak_hz, row.db_rel_fundamental, 'o', 'MarkerSize', 5, ...
            'Color', colors.(row.record), 'HandleVisibility', 'off');
    end
    plot([f, f], [-90, 5], ':', 'Color', 'k', 'LineWidth', 0.7, 'HandleVisibility', 'off');
    xlim([f - spanHz, f + spanHz]);
    ylim([-90, 5]);
    xlabel('frequency (Hz)');
    ylabel('dB relative to fundamental');
    title(sprintf('MCSA spectrum, slip s=%.4f, window=%s', s, result.window));
    legend('Location', 'southeast');
    grid on;
    if ~isempty(outputPng)
        local_ensure_dir(outputPng);
        print(fig, outputPng, '-dpng', '-r120');
    end
    if ~showFig
        close(fig);
    end
end
