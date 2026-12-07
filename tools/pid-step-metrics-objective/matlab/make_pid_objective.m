function objective = make_pid_objective(plant, varargin)
%MAKE_PID_OBJECTIVE Scalar J(kp, ki, kd) for a grid search or other optimizer.
%   OBJECTIVE = MAKE_PID_OBJECTIVE(PLANT, 'criterion', 'itae', ...
%       't_final', 20, 'dt', 0.02, 'setpoint', 1, 'kd_n', 10, ...
%       'settle_pct', 2, 'penalty', 1e6)
%   Pass [] as PLANT for G(s) = 1/(s+1)^3.
%
%   criterion selects a preset when weights is omitted: iae, ise, itae,
%   or weighted. weights replaces the preset. Fields are iae, ise, itae,
%   mp_pct, tr, ts, ess (aliases mp / overshoot, rise_time, settling_time).
%   The ess term uses the absolute steady-state error. NaN tr or ts uses
%   t_final. Unstable responses return penalty.
%
%   OBJECTIVE.evaluate([kp ki kd]) returns the scalar.
%   [cost, sim] = OBJECTIVE.detail([kp ki kd]) also returns the
%   pid_step_metrics struct. Pass the struct to grid_search_pid or
%   bayes_optimize_pid.

    if nargin < 1
        plant = [];
    end
    parser = inputParser;
    parser.FunctionName = 'make_pid_objective';
    parser.CaseSensitive = false;
    parser.PartialMatching = false;
    parser.addParameter('criterion', 'itae', @is_text_scalar);
    parser.addParameter('weights', [], @(x) isempty(x) || isstruct(x));
    parser.addParameter('t_final', 20, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('dt', 0.02, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('setpoint', 1, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('kd_n', 10, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('settle_pct', 2, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('penalty', 1e6, @(x) isnumeric(x) && isscalar(x));
    parser.parse(varargin{:});
    opt = parser.Results;

    criterion = lower(char(strtrim(string(opt.criterion))));
    weights = resolve_weights(criterion, opt.weights);
    tFinal = double(opt.t_final);
    dt = double(opt.dt);
    setpoint = double(opt.setpoint);
    kdN = double(opt.kd_n);
    settlePct = double(opt.settle_pct);
    penalty = double(opt.penalty);
    if ~(isfinite(tFinal) && tFinal > 0 && isfinite(dt) && dt > 0)
        error('make_pid_objective:BadOption', 't_final and dt must be positive finite numbers');
    end
    if ~(isfinite(penalty) && penalty > 0)
        error('make_pid_objective:BadOption', 'penalty must be a positive finite number');
    end

    objective = struct();
    objective.criterion = criterion;
    objective.weights = weights;
    objective.penalty = penalty;
    objective.t_final = tFinal;
    objective.dt = dt;
    objective.setpoint = setpoint;
    objective.kd_n = kdN;
    objective.settle_pct = settlePct;
    objective.evaluate = @evaluate;
    objective.detail = @detail;

    function cost = evaluate(x)
        [cost, ~] = detail(x);
    end

    function [cost, sim] = detail(x)
        gains = gain_struct(x);
        sim = pid_step_metrics(plant, gains, ...
            't_final', tFinal, ...
            'dt', dt, ...
            'setpoint', setpoint, ...
            'kd_n', kdN, ...
            'settle_pct', settlePct);
        cost = scalar_objective(sim.metrics, weights, penalty, tFinal);
    end
end

function gains = gain_struct(x)
    row = double(x(:)).';
    if numel(row) ~= 3 || any(~isfinite(row))
        error('make_pid_objective:BadOption', 'pass a finite [kp, ki, kd] vector');
    end
    gains = struct('kp', row(1), 'ki', row(2), 'kd', row(3));
end

function weights = resolve_weights(criterion, userWeights)
    known = {'iae', 'ise', 'itae', 'weighted'};
    if ~any(strcmp(criterion, known))
        error('make_pid_objective:BadOption', 'criterion must be one of: iae, ise, itae, weighted');
    end
    if isempty(userWeights)
        weights = preset_weights(criterion);
        return
    end
    if ~isstruct(userWeights) || numel(userWeights) ~= 1
        error('make_pid_objective:BadOption', 'weights must be a scalar struct or []');
    end
    weights = zero_weights();
    names = fieldnames(userWeights);
    for index = 1:numel(names)
        key = canonical_weight(names{index});
        value = userWeights.(names{index});
        if ~(isnumeric(value) && isscalar(value) && isfinite(value) && value >= 0)
            error('make_pid_objective:BadOption', 'weight %s must be finite and >= 0', names{index});
        end
        weights.(key) = double(value);
    end
    if weight_sum(weights) <= 0
        error('make_pid_objective:BadOption', 'at least one weight must be positive');
    end
end

function weights = preset_weights(criterion)
    weights = zero_weights();
    switch criterion
        case 'iae'
            weights.iae = 1;
        case 'ise'
            weights.ise = 1;
        case 'itae'
            weights.itae = 1;
        case 'weighted'
            weights.itae = 1;
            weights.mp_pct = 0.02;
            weights.ts = 0.15;
            weights.ess = 5;
    end
end

function weights = zero_weights()
    weights = struct('iae', 0, 'ise', 0, 'itae', 0, 'mp_pct', 0, 'tr', 0, 'ts', 0, 'ess', 0);
end

function total = weight_sum(weights)
    keys = fieldnames(weights);
    total = 0;
    for index = 1:numel(keys)
        total = total + double(weights.(keys{index}));
    end
end

function key = canonical_weight(name)
    folded = lower(regexprep(strtrim(string(name)), '[\s_\-]', ''));
    switch char(folded)
        case 'iae'
            key = 'iae';
        case 'ise'
            key = 'ise';
        case 'itae'
            key = 'itae';
        case {'mppct', 'mp', 'overshoot'}
            key = 'mp_pct';
        case {'tr', 'risetime'}
            key = 'tr';
        case {'ts', 'settlingtime'}
            key = 'ts';
        case {'ess', 'steadystateerror'}
            key = 'ess';
        otherwise
            error('make_pid_objective:BadOption', 'unknown weight: %s', char(name));
    end
end

function ok = is_text_scalar(value)
    if ischar(value)
        ok = isempty(value) || isrow(value);
        return
    end
    ok = isstring(value) && isscalar(value);
end
