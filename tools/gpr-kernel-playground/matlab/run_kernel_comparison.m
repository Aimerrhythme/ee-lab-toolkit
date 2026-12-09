function rows = run_kernel_comparison(t, y, split, configs)
%RUN_KERNEL_COMPARISON Fit each preset on train rows and score test rows.
%   Predictions are returned on every sample, in the same order as t.
    if nargin < 4 || isempty(configs)
        configs = comparison_configs();
    end
    t = t(:);
    y = y(:);
    if numel(t) ~= numel(y) || isempty(t) || any(~isfinite(t)) || any(~isfinite(y))
        error('run_kernel_comparison:input', 't and y must be non-empty, finite and the same length');
    end
    if isstring(split)
        split = cellstr(split);
    elseif ischar(split)
        split = cellstr(split);
    end
    split = strtrim(split(:));
    if numel(split) ~= numel(t)
        error('run_kernel_comparison:split', 'split must have one label per row');
    end
    train = false(numel(t), 1);
    test = false(numel(t), 1);
    for i = 1:numel(split)
        if strcmp(split{i}, 'train')
            train(i) = true;
        elseif strcmp(split{i}, 'test')
            test(i) = true;
        else
            error('run_kernel_comparison:label', 'split labels must be train or test');
        end
    end
    if ~any(train) || ~any(test)
        error('run_kernel_comparison:both', 'split must contain both train and test rows');
    end
    template = struct( ...
        'label', '', 'kind', '', 'length_scale', nan, 'periodic_length_scale', nan, ...
        'period', nan, 'variance', nan, 'noise_variance', nan, ...
        'lml', nan, 'lml_normalized', nan, 'train_rmse', nan, 'test_rmse', nan, ...
        'test_mae', nan, 'coverage_95', nan, 'mean_width', nan, 'mean_width_latent', nan, ...
        'y_mean', nan, 'y_std', nan, 't_pred', [], 'mean', [], 'std', [], ...
        'std_latent', [], 'lower', [], 'upper', []);
    rows = repmat(template, 1, numel(configs));
    for i = 1:numel(configs)
        cfg = configs(i);
        lengthScale = cfg.length_scale;
        period = cfg.period;
        periodicLengthScale = cfg.periodic_length_scale;
        if ~isfinite(lengthScale), lengthScale = 3; end
        if ~isfinite(period), period = 24; end
        if ~isfinite(periodicLengthScale), periodicLengthScale = 1; end
        kernel = preset_kernel(cfg.kind, ...
            'length_scale', lengthScale, 'variance', cfg.variance, ...
            'noise_variance', cfg.noise_variance, 'period', period, ...
            'periodic_length_scale', periodicLengthScale);
        post = gpr_posterior(t(train), y(train), t, kernel);
        testScores = regression_scores(y(test), post.mean(test), post.lower(test), post.upper(test));
        trainScores = regression_scores(y(train), post.mean(train), post.lower(train), post.upper(train));
        latentWidth = mean(2 * post.z * post.std_latent(test));
        rows(i).label = cfg.label;
        rows(i).kind = cfg.kind;
        rows(i).length_scale = cfg.length_scale;
        rows(i).periodic_length_scale = cfg.periodic_length_scale;
        rows(i).period = cfg.period;
        rows(i).variance = cfg.variance;
        rows(i).noise_variance = cfg.noise_variance;
        rows(i).lml = post.log_marginal_likelihood;
        rows(i).lml_normalized = post.log_marginal_likelihood_normalized;
        rows(i).train_rmse = trainScores.rmse;
        rows(i).test_rmse = testScores.rmse;
        rows(i).test_mae = testScores.mae;
        rows(i).coverage_95 = testScores.coverage;
        rows(i).mean_width = testScores.mean_width;
        rows(i).mean_width_latent = latentWidth;
        rows(i).y_mean = post.y_mean;
        rows(i).y_std = post.y_std;
        rows(i).t_pred = post.t_pred;
        rows(i).mean = post.mean;
        rows(i).std = post.std;
        rows(i).std_latent = post.std_latent;
        rows(i).lower = post.lower;
        rows(i).upper = post.upper;
    end
end
