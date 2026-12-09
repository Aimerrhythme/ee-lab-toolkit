function scores = regression_scores(yTrue, meanValue, lower, upper)
%REGRESSION_SCORES RMSE, MAE, inclusive 95% coverage and mean band width.
    yTrue = yTrue(:);
    meanValue = meanValue(:);
    lower = lower(:);
    upper = upper(:);
    n = numel(yTrue);
    if n == 0 || numel(meanValue) ~= n || numel(lower) ~= n || numel(upper) ~= n
        error('regression_scores:size', ...
            'y_true, mean, lower and upper must be non-empty and the same length');
    end
    if any(~isfinite(yTrue)) || any(~isfinite(meanValue)) || any(~isfinite(lower)) || any(~isfinite(upper))
        error('regression_scores:finite', 'scores require finite values');
    end
    err = meanValue - yTrue;
    covered = (yTrue >= lower) & (yTrue <= upper);
    width = upper - lower;
    scores = struct('rmse', sqrt(mean(err .^ 2)), 'mae', mean(abs(err)), ...
        'coverage', mean(covered), 'mean_width', mean(width), 'n', n);
end
