function configs = comparison_configs()
%COMPARISON_CONFIGS Six classroom priors. Same numbers as the Python function.
%   ls column in the demo table is length_scale (NaN for white noise).
%   Signal variance is 1 in normalized-y units. Noise variance 0.01 is the
%   white term on every signal kernel. The white-only prior uses variance 1.
    signal = 1.0;
    noise = 0.01;
    configs = repmat(config_row('', '', nan, nan, nan, nan, nan), 1, 6);
    configs(1) = config_row('rbf_l1', 'rbf', 1, nan, nan, signal, noise);
    configs(2) = config_row('rbf_l3', 'rbf', 3, nan, nan, signal, noise);
    configs(3) = config_row('rbf_l10', 'rbf', 10, nan, nan, signal, noise);
    configs(4) = config_row('periodic', 'periodic', 1.2, nan, 24, signal, noise);
    configs(5) = config_row('local_per', 'rbf*periodic', 18, 1.2, 24, signal, noise);
    configs(6) = config_row('white', 'white', nan, nan, nan, 1, 0);
end

function row = config_row(label, kind, lengthScale, periodicLengthScale, period, variance, noiseVariance)
    row = struct( ...
        'label', label, 'kind', kind, 'length_scale', lengthScale, ...
        'periodic_length_scale', periodicLengthScale, 'period', period, ...
        'variance', variance, 'noise_variance', noiseVariance);
end
