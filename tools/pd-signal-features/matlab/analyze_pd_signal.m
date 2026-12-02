function res = analyze_pd_signal(t, v, varargin)
%ANALYZE_PD_SIGNAL High-pass + Haar-wavelet denoise and pulse features of a PD-like signal.
%   res = analyze_pd_signal(t, v) with name/value options (same names as Python):
%     'fc_hz' (10e3) high-pass cut-off, 'level' (4) Haar levels, 'k_sigma' (5),
%     'merge_gap' (10) samples, 'f_line' (50) Hz, 'n_phase_bins' (12).
%   Fields: t, raw, highpassed, denoised, features (struct of column vectors:
%   id, t_s, phase_deg, polarity, amplitude, width_us, start_idx, end_idx; indices 0-based),
%   summary (struct), phase_edges, phase_counts. Base MATLAB only.
    p = inputParser;
    addParameter(p, 'fc_hz', 10e3);
    addParameter(p, 'level', 4);
    addParameter(p, 'k_sigma', 5.0);
    addParameter(p, 'merge_gap', 10);
    addParameter(p, 'f_line', 50.0);
    addParameter(p, 'n_phase_bins', 12);
    parse(p, varargin{:});
    o = p.Results;
    t = t(:); v = v(:);
    fs = 1 / mean(diff(t));

    hp = highpass_fft(v, fs, o.fc_hz);
    [y, sigma_w, thr_w] = haar_denoise(hp, o.level);
    sigma_hp = mad_sigma(hp);
    threshold = o.k_sigma * sigma_hp;
    feat = detect_pulses(y, t, fs, threshold, o.f_line, o.merge_gap);

    edges = linspace(0, 360, o.n_phase_bins + 1);
    if isempty(feat.phase_deg)
        counts = zeros(1, o.n_phase_bins);
    else
        counts = histcounts(feat.phase_deg, edges);
    end
    n = numel(feat.id);
    s.fs_hz = fs;
    s.n_samples = numel(v);
    s.n_peaks = n;
    s.n_positive = sum(feat.polarity > 0);
    s.n_negative = sum(feat.polarity < 0);
    if n > 0
        s.amp_mean = mean(feat.amplitude);
        s.amp_max = max(feat.amplitude);
        s.width_mean_us = mean(feat.width_us);
    else
        s.amp_mean = 0; s.amp_max = 0; s.width_mean_us = 0;
    end
    s.sigma_hp = sigma_hp;
    s.threshold = threshold;
    s.wavelet_sigma = sigma_w;
    s.wavelet_threshold = thr_w;
    s.rms_raw = sqrt(mean(v .^ 2));
    s.rms_highpassed = sqrt(mean(hp .^ 2));
    s.rms_denoised = sqrt(mean(y .^ 2));

    res.t = t; res.raw = v; res.highpassed = hp; res.denoised = y;
    res.features = feat; res.summary = s;
    res.phase_edges = edges; res.phase_counts = counts;
end

function y = highpass_fft(x, fs, fc)
    n = numel(x);
    X = fft(x);
    f = (0:n-1)' * fs / n;
    fa = min(f, fs - f);
    X(fa < fc) = 0;
    y = real(ifft(X));
end

function s = mad_sigma(x)
    s = median(abs(x - median(x))) / 0.6745;
end

function [y, sigma, thr] = haar_denoise(x, level)
    n = numel(x);
    pad = mod(-n, 2 ^ level);
    approx = [x; repmat(x(end), pad, 1)];
    m = numel(approx);
    details = cell(1, level);
    for l = 1:level
        a = approx(1:2:end); b = approx(2:2:end);
        details{l} = (a - b) / sqrt(2);
        approx = (a + b) / sqrt(2);
    end
    sigma = median(abs(details{1})) / 0.6745;
    thr = sigma * sqrt(2 * log(m));
    for l = 1:level
        d = details{l};
        details{l} = sign(d) .* max(abs(d) - thr, 0);
    end
    for l = level:-1:1
        d = details{l};
        out = zeros(2 * numel(approx), 1);
        out(1:2:end) = (approx + d) / sqrt(2);
        out(2:2:end) = (approx - d) / sqrt(2);
        approx = out;
    end
    y = approx(1:n);
end

function feat = detect_pulses(y, t, fs, threshold, f_line, merge_gap)
    a = abs(y);
    idx = find(a > threshold);
    feat = struct('id', [], 'phase_deg', [], 't_s', [], 'polarity', [], ...
        'amplitude', [], 'width_us', [], 'start_idx', [], 'end_idx', []);
    if isempty(idx)
        return;
    end
    brk = find(diff(idx) > merge_gap);
    starts = idx([1; brk + 1]);
    ends = idx([brk; numel(idx)]);
    np = numel(starts);
    feat.id = (1:np)';
    for i = 1:np
        s = starts(i); e = ends(i);
        [~, k] = max(a(s:e));
        pk = s + k - 1;
        feat.t_s(i, 1) = t(pk);
        feat.phase_deg(i, 1) = 360 * mod(f_line * t(pk), 1);
        feat.polarity(i, 1) = 1 - 2 * (y(pk) < 0);
        feat.amplitude(i, 1) = a(pk);
        feat.width_us(i, 1) = (e - s + 1) / fs * 1e6;
        feat.start_idx(i, 1) = s - 1;
        feat.end_idx(i, 1) = e - 1;
    end
end
