function cost = scalar_objective(metrics, weights, penalty, tFinal)
%SCALAR_OBJECTIVE Finite scalar from one step-metrics struct.
%   COST = SCALAR_OBJECTIVE(METRICS, WEIGHTS, PENALTY, T_FINAL)
%   WEIGHTS fields: iae, ise, itae, mp_pct, tr, ts, ess. Missing fields
%   weigh 0. The ess term uses abs(ess). NaN rise or settling time uses
%   T_FINAL. Unstable metrics, or a non-finite weighted term, return PENALTY.
%   Same rule as python scalar_objective.

    if nargin < 3 || isempty(penalty)
        penalty = 1e6;
    end
    if ~(isfinite(penalty) && penalty > 0)
        error('scalar_objective:BadOption', 'penalty must be a positive finite number');
    end
    if ~metrics.stable
        cost = double(penalty);
        return
    end
    keys = {'iae', 'ise', 'itae', 'mp_pct', 'tr', 'ts', 'ess'};
    cost = 0;
    for index = 1:numel(keys)
        key = keys{index};
        if ~isfield(weights, key)
            continue
        end
        weight = double(weights.(key));
        if weight == 0
            continue
        end
        value = term_value(metrics, key, double(tFinal));
        if ~isfinite(value)
            cost = double(penalty);
            return
        end
        cost = cost + weight * value;
    end
    if ~isfinite(cost)
        cost = double(penalty);
    end
end

function value = term_value(metrics, key, tFinal)
    switch key
        case 'iae'
            value = metrics.iae;
        case 'ise'
            value = metrics.ise;
        case 'itae'
            value = metrics.itae;
        case 'mp_pct'
            value = metrics.mp_pct;
        case 'tr'
            if isfinite(metrics.tr)
                value = metrics.tr;
            else
                value = tFinal;
            end
        case 'ts'
            if isfinite(metrics.ts)
                value = metrics.ts;
            else
                value = tFinal;
            end
        case 'ess'
            value = abs(metrics.ess);
        otherwise
            error('scalar_objective:BadOption', 'unknown weight: %s', key);
    end
end
