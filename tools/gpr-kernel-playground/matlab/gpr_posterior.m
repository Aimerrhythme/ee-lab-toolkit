function result = gpr_posterior(t, y, tPred, kernel, varargin)
%GPR_POSTERIOR GP posterior mean, std and 95% band (GPML Alg. 2.1).
%   result = gpr_posterior(t, y, tPred, kernel, 'jitter', 1e-10, ...
%       'normalize_y', true, 'z', 1.959963984540054)
%   kernel is a struct array from preset_kernel. Variances are in normalized
%   y when normalize_y is true. std includes additive white noise; std_latent
%   does not. log_marginal_likelihood includes the Jacobian -n log(s_y).
    p = inputParser;
    addParameter(p, 'jitter', 1e-10);
    addParameter(p, 'normalize_y', true);
    addParameter(p, 'z', 1.959963984540054);
    parse(p, varargin{:});
    o = p.Results;
    t = t(:);
    y = y(:);
    tPred = tPred(:);
    if numel(t) ~= numel(y)
        error('gpr_posterior:size', 't and y must have the same length');
    end
    if isempty(t) || isempty(tPred) || any(~isfinite(t)) || any(~isfinite(y)) || any(~isfinite(tPred))
        error('gpr_posterior:input', 't, y and t_pred must be non-empty and finite');
    end
    if ~(isfinite(o.jitter) && o.jitter >= 0)
        error('gpr_posterior:jitter', 'jitter must be finite and >= 0');
    end
    if ~(isfinite(o.z) && o.z > 0)
        error('gpr_posterior:z', 'z must be finite and > 0');
    end
    kernel = validate_kernel(kernel);
    n = numel(t);
    if o.normalize_y
        yMean = mean(y);
        yStd = std(y, 1);
        if yStd == 0
            yStd = 1;
        end
        yN = (y - yMean) / yStd;
    else
        yMean = 0;
        yStd = 1;
        yN = y;
    end
    gram = kernel_matrix(t, [], kernel);
    gram = 0.5 * (gram + gram');
    gram(1:n + 1:end) = gram(1:n + 1:end) + o.jitter;
    [R, pFlag] = chol(gram);
    if pFlag ~= 0
        error('gpr_posterior:chol', ...
            'kernel matrix is not positive definite; increase white noise or jitter');
    end
    alpha = R \ (R' \ yN);
    lmlN = -0.5 * (yN' * alpha) - sum(log(diag(R))) - 0.5 * n * log(2 * pi);
    if o.normalize_y
        lml = lmlN - n * log(yStd);
    else
        lml = lmlN;
    end
    cross = kernel_matrix(tPred, t, kernel);
    meanN = cross * alpha;
    solved = R' \ cross';
    explained = sum(solved .* solved, 1)';
    var = kernel_diag(tPred, kernel, true) - explained;
    varLat = kernel_diag(tPred, kernel, false) - explained;
    nClip = sum(var < 0) + sum(varLat < 0);
    var = max(var, 0);
    varLat = max(varLat, 0);
    mu = yStd * meanN + yMean;
    sigma = yStd * sqrt(var);
    sigmaLat = yStd * sqrt(varLat);
    result = struct( ...
        't_train', t, 'y_train', y, 't_pred', tPred, ...
        'mean', mu, 'std', sigma, 'std_latent', sigmaLat, ...
        'lower', mu - o.z * sigma, 'upper', mu + o.z * sigma, 'z', o.z, ...
        'log_marginal_likelihood', lml, ...
        'log_marginal_likelihood_normalized', lmlN, ...
        'y_mean', yMean, 'y_std', yStd, 'jitter', o.jitter, ...
        'n_train', n, 'normalize_y', logical(o.normalize_y), ...
        'kernel', kernel, 'n_var_clipped', nClip);
end
