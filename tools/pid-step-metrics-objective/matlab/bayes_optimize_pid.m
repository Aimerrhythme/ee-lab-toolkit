function result = bayes_optimize_pid(objective, varargin)
%BAYES_OPTIMIZE_PID Minimize a PID objective with expected improvement.
%   RESULT = BAYES_OPTIMIZE_PID(OBJECTIVE, 'bounds', [0.2 4; 0 2; 0 1.5], ...
%       'n_init', 6, 'n_iter', 8, 'seed', 0, 'xi', 0.01, 'n_candidates', 6, ...
%       'backend', 'builtin')
%
%   backend 'builtin' is the classroom Gaussian process: a Halton initial
%   design (seed shifts the start index), a squared-exponential kernel with
%   length 0.35, and expected improvement on an n_candidates grid in the
%   unit cube. xi is in units of the sample standard deviation of the
%   costs seen so far. Base MATLAB only (erf and chol). The same formulas
%   are in python bayes_optimize_pid(..., backend='builtin').
%
%   The optional Python package bayesian-optimization is not available here.
%   RESULT fields match the Python SearchResult. best_x is 1x3 [kp ki kd].

    parser = inputParser;
    parser.FunctionName = 'bayes_optimize_pid';
    parser.CaseSensitive = false;
    parser.PartialMatching = false;
    parser.addParameter('bounds', [0.2 4; 0 2; 0 1.5], @(x) isnumeric(x) && isequal(size(x), [3 2]));
    parser.addParameter('n_init', 6, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('n_iter', 8, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('seed', 0, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('xi', 0.01, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('n_candidates', 6, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('backend', 'builtin', @is_text_scalar);
    parser.parse(varargin{:});
    opt = parser.Results;

    bounds = double(opt.bounds);
    nInit = round(double(opt.n_init));
    nIter = round(double(opt.n_iter));
    seed = round(double(opt.seed));
    xi = double(opt.xi);
    nCandidates = round(double(opt.n_candidates));
    backend = lower(char(strtrim(string(opt.backend))));
    if any(~isfinite(bounds(:))) || any(bounds(:, 2) < bounds(:, 1))
        error('bayes_optimize_pid:BadOption', 'each bound must be finite and high >= low');
    end
    if nInit < 1
        error('bayes_optimize_pid:BadOption', 'n_init must be >= 1');
    end
    if nIter < 0
        error('bayes_optimize_pid:BadOption', 'n_iter must be >= 0');
    end
    if seed < 0
        error('bayes_optimize_pid:BadOption', 'seed must be >= 0');
    end
    if ~(isfinite(xi) && xi >= 0)
        error('bayes_optimize_pid:BadOption', 'xi must be finite and >= 0');
    end
    if nCandidates < 2
        error('bayes_optimize_pid:BadOption', 'n_candidates must be >= 2');
    end
    if any(strcmp(backend, {'bayes_opt', 'auto'}))
        error('bayes_optimize_pid:BadOption', ...
            ['MATLAB implements backend ''builtin'' only. ', ...
            'backend ''bayes_opt'' is the optional Python package.']);
    end
    if ~strcmp(backend, 'builtin')
        error('bayes_optimize_pid:BadOption', 'backend must be ''builtin''');
    end

    evaluate = objective_handle(objective);
    unit = halton_points(nInit, seed);
    historyX = zeros(nInit + nIter, 3);
    historyCost = zeros(nInit + nIter, 1);
    for index = 1:nInit
        historyX(index, :) = from_unit(unit(index, :), bounds);
        historyCost(index) = evaluate(historyX(index, :));
    end
    candidates = candidate_grid(nCandidates);
    for step = 1:nIter
        seen = historyX(1:nInit + step - 1, :);
        seenCost = historyCost(1:nInit + step - 1);
        pick = ei_argmax(seen, seenCost, candidates, bounds, xi);
        row = nInit + step;
        historyX(row, :) = from_unit(candidates(pick, :), bounds);
        historyCost(row) = evaluate(historyX(row, :));
    end
    result = pack_search('bayes', historyX, historyCost, bounds, seed, 'builtin');
end

function evaluate = objective_handle(objective)
    if isa(objective, 'function_handle')
        evaluate = objective;
        return
    end
    if isstruct(objective) && isfield(objective, 'evaluate') && isa(objective.evaluate, 'function_handle')
        evaluate = objective.evaluate;
        return
    end
    error('bayes_optimize_pid:BadOption', ...
        'objective must be a make_pid_objective struct or a function handle');
end

function result = pack_search(method, historyX, historyCost, bounds, seed, backend)
    [bestCost, bestIndex] = min(historyCost);
    bestSoFar = historyCost;
    for index = 2:numel(historyCost)
        bestSoFar(index) = min(bestSoFar(index - 1), historyCost(index));
    end
    result = struct();
    result.method = method;
    result.best_x = historyX(bestIndex, :);
    result.best_cost = bestCost;
    result.history_x = historyX;
    result.history_cost = historyCost;
    result.best_so_far = bestSoFar;
    result.bounds = bounds;
    result.n_eval = numel(historyCost);
    result.seed = seed;
    result.backend = backend;
end

function value = halton_value(index, base)
    value = 0;
    fraction = 1 / base;
    while index > 0
        value = value + fraction * mod(index, base);
        index = floor(index / base);
        fraction = fraction / base;
    end
end

function points = halton_points(n, seed)
    start = 1 + seed * n;
    bases = [2, 3, 5];
    points = zeros(n, 3);
    for i = 1:n
        idx = start + (i - 1);
        for dim = 1:3
            points(i, dim) = halton_value(idx, bases(dim));
        end
    end
end

function candidates = candidate_grid(nCandidates)
    axis = linspace(0, 1, nCandidates);
    n = numel(axis);
    candidates = zeros(n * n * n, 3);
    cursor = 1;
    for i = 1:n
        for j = 1:n
            for k = 1:n
                candidates(cursor, :) = [axis(i), axis(j), axis(k)];
                cursor = cursor + 1;
            end
        end
    end
end

function point = from_unit(unit, bounds)
    point = zeros(1, 3);
    for dim = 1:3
        coordinate = min(max(unit(dim), 0), 1);
        span = bounds(dim, 2) - bounds(dim, 1);
        point(dim) = bounds(dim, 1) + coordinate * span;
    end
end

function unit = to_unit(points, bounds)
    unit = zeros(size(points));
    for dim = 1:3
        span = bounds(dim, 2) - bounds(dim, 1);
        if span == 0
            unit(:, dim) = 0;
        else
            unit(:, dim) = (points(:, dim) - bounds(dim, 1)) / span;
        end
    end
end

function pick = ei_argmax(points, costs, candidates, bounds, xi)
    unitX = to_unit(points, bounds);
    [mu, sigma] = gp_predict(unitX, costs, candidates);
    scale = cost_scale(costs);
    yn = (costs - mean(costs)) / scale;
    best = min(yn);
    delta = best - mu - xi;
    ei = zeros(size(mu));
    mask = sigma > 1e-10;
    if any(mask)
        z = delta(mask) ./ sigma(mask);
        ei(mask) = delta(mask) .* std_norm_cdf(z) + sigma(mask) .* std_norm_pdf(z);
        ei(mask) = max(ei(mask), 0);
    end
    if ~any(ei > 0)
        [~, pick] = min(mu);
    else
        [~, pick] = max(ei);
    end
end

function scale = cost_scale(costs)
    if numel(costs) < 2
        scale = 1;
        return
    end
    scale = std(costs);
    if ~isfinite(scale) || scale < 1e-12
        scale = 1;
    end
end

function [mu, sigma] = gp_predict(unitX, costs, unitCand)
    scale = cost_scale(costs);
    yn = (costs(:) - mean(costs)) / scale;
    n = numel(yn);
    gram = rbf(unitX, unitX) + 1e-6 * eye(n);
    cholL = chol_with_jitter(gram);
    alpha = cholL.' \ (cholL \ yn);
    kstar = rbf(unitX, unitCand);
    mu = kstar.' * alpha;
    solved = cholL \ kstar;
    variance = 1 - sum(solved.^2, 1).';
    sigma = sqrt(max(variance, 0));
end

function cholL = chol_with_jitter(gram)
    jitter = 0;
    n = size(gram, 1);
    cholL = [];
    for attempt = 1:6 %#ok<FXUP>
        [cholL, flag] = chol(gram + jitter * eye(n), 'lower');
        if flag == 0
            return
        end
        if jitter == 0
            jitter = 1e-10;
        else
            jitter = jitter * 10;
        end
    end
    error('bayes_optimize_pid:BadOption', 'GP covariance is not positive definite');
end

function kernel = rbf(left, right)
    delta = reshape(left, [], 1, 3) - reshape(right, 1, [], 3);
    distance2 = sum(delta.^2, 3);
    kernel = exp(-0.5 * distance2 / (0.35 ^ 2));
end

function p = std_norm_cdf(z)
    p = 0.5 * (1 + erf(z ./ sqrt(2)));
end

function density = std_norm_pdf(z)
    density = exp(-0.5 * z.^2) / sqrt(2 * pi);
end

function ok = is_text_scalar(value)
    if ischar(value)
        ok = isempty(value) || isrow(value);
        return
    end
    ok = isstring(value) && isscalar(value);
end
