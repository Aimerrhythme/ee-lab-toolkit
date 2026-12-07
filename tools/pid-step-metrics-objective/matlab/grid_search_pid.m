function result = grid_search_pid(objective, varargin)
%GRID_SEARCH_PID Minimize a PID objective on a regular kp/ki/kd grid.
%   RESULT = GRID_SEARCH_PID(OBJECTIVE, 'bounds', [0.2 4; 0 2; 0 1.5], ...
%       'n_per_axis', [5 4 4])
%   OBJECTIVE is the struct from make_pid_objective (field evaluate) or a
%   function handle of a 1x3 gain vector. Loop order is kp, ki, kd
%   (kd changes fastest). An axis with low == high, or a count of 1, is
%   that single endpoint. RESULT fields match the Python SearchResult.

    parser = inputParser;
    parser.FunctionName = 'grid_search_pid';
    parser.CaseSensitive = false;
    parser.PartialMatching = false;
    parser.addParameter('bounds', [0.2 4; 0 2; 0 1.5], @(x) isnumeric(x) && isequal(size(x), [3 2]));
    parser.addParameter('n_per_axis', [5 4 4], @(x) isnumeric(x) && (isscalar(x) || numel(x) == 3));
    parser.parse(varargin{:});
    opt = parser.Results;

    bounds = double(opt.bounds);
    if any(~isfinite(bounds(:))) || any(bounds(:, 2) < bounds(:, 1))
        error('grid_search_pid:BadOption', 'each bound must be finite and high >= low');
    end
    counts = double(opt.n_per_axis(:)');
    if isscalar(opt.n_per_axis)
        counts = repmat(counts, 1, 3);
    end
    if any(counts < 1) || any(counts ~= round(counts))
        error('grid_search_pid:BadOption', 'n_per_axis must be >= 1');
    end
    evaluate = objective_handle(objective);
    axes = cell(1, 3);
    for dim = 1:3
        axes{dim} = axis_values(bounds(dim, 1), bounds(dim, 2), counts(dim));
    end
    nEval = numel(axes{1}) * numel(axes{2}) * numel(axes{3});
    historyX = zeros(nEval, 3);
    historyCost = zeros(nEval, 1);
    cursor = 1;
    for kp = axes{1}
        for ki = axes{2}
            for kd = axes{3}
                historyX(cursor, :) = [kp, ki, kd];
                historyCost(cursor) = evaluate(historyX(cursor, :));
                cursor = cursor + 1;
            end
        end
    end
    result = pack_search('grid', historyX, historyCost, bounds, [], 'grid');
end

function values = axis_values(low, high, count)
    if count == 1 || high == low
        values = low;
    else
        values = linspace(low, high, count);
    end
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
    error('grid_search_pid:BadOption', ...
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
