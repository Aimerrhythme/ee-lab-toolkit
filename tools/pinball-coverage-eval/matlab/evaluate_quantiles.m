function res = evaluate_quantiles(y, Q, taus)
%EVALUATE_QUANTILES Pinball loss, calibration, outer-interval coverage and width.
%   Q is n-by-numel(taus). Fields mirror the Python dict: taus, pinball, mean_pinball,
%   observed_freq, calib_error, interval_nominal, coverage, mean_width, crossing_rate.
    y = y(:); taus = taus(:)';
    if size(Q, 1) ~= numel(y) || size(Q, 2) ~= numel(taus)
        error('evaluate_quantiles:size', 'Q must be numel(y)-by-numel(taus)');
    end
    if numel(taus) < 2 || any(diff(taus) <= 0)
        error('evaluate_quantiles:taus', 'need at least two strictly increasing taus');
    end
    pin = zeros(1, numel(taus));
    for j = 1:numel(taus)
        pin(j) = pinball_loss(y, Q(:, j), taus(j));
    end
    freq = mean(y <= Q, 1);
    lo = Q(:, 1); hi = Q(:, end);
    res.taus = taus;
    res.pinball = pin;
    res.mean_pinball = mean(pin);
    res.observed_freq = freq;
    res.calib_error = freq - taus;
    res.interval_nominal = taus(end) - taus(1);
    res.coverage = mean(y >= lo & y <= hi);
    res.mean_width = mean(hi - lo);
    res.crossing_rate = mean(any(diff(Q, 1, 2) < 0, 2));
end
