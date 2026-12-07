function result = pid_step_metrics(plant, pid, varargin)
%PID_STEP_METRICS Simulate one PID step and measure the classroom indices.
%   RESULT = PID_STEP_METRICS() uses G(s) = 1/(s+1)^3 and Kp=1, Ki=0.5, Kd=0.2.
%   RESULT = PID_STEP_METRICS(PLANT, PID, 't_final', 20, 'dt', 0.01, ...
%       'setpoint', 1, 'kd_n', 10, 'settle_pct', 2)
%
%   PLANT is a struct or a CSV path. Fields: form, k, wn, zeta, tau, theta,
%   and for form 'tf' also num and den (highest power first).
%   form is 'second_order', 'fopdt', or 'tf'. Pass [] for the default plant.
%
%   PID is a struct with name, kp, ki, kd, a 3-vector [kp ki kd], or a CSV
%   path (first data row). Pass [] for the default gains.
%
%   Parallel PID with filtered derivative (base MATLAB, no toolbox):
%       C(s) = Kp + Ki/s + Kd * (kd_n * s) / (s + kd_n)
%   Unity negative feedback, fixed-step RK4, zero initial conditions.
%   Dead time is round(theta/dt) input-delay steps.
%   The integrator matches tools/pid-step-compare. Metrics add IAE, ISE, ITAE.

    if nargin < 1
        plant = [];
    end
    if nargin < 2
        pid = [];
    end

    parser = inputParser;
    parser.FunctionName = 'pid_step_metrics';
    parser.CaseSensitive = false;
    parser.PartialMatching = false;
    parser.addParameter('t_final', 20, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('dt', 0.01, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('setpoint', 1, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('kd_n', 10, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('settle_pct', 2, @(x) isnumeric(x) && isscalar(x));
    parser.parse(varargin{:});
    opt = parser.Results;

    spec = normalize_plant(plant);
    gains = normalize_pid(pid);
    tFinal = double(opt.t_final);
    dt = double(opt.dt);
    setpoint = double(opt.setpoint);
    kdN = double(opt.kd_n);
    settlePct = double(opt.settle_pct);
    validate_simulation(tFinal, dt, setpoint, kdN, settlePct);

    [time, y, u] = simulate_pid(spec, gains.kp, gains.ki, gains.kd, tFinal, dt, setpoint, kdN);
    metrics = step_response_metrics(time, y, ...
        'setpoint', setpoint, ...
        'settle_pct', settlePct, ...
        'name', gains.name, ...
        'kp', gains.kp, ...
        'ki', gains.ki, ...
        'kd', gains.kd);

    result = struct();
    result.time = time;
    result.y = y;
    result.u = u;
    result.error = setpoint - y;
    result.setpoint = setpoint;
    result.metrics = metrics;
    result.plant = spec;
    result.t_final = tFinal;
    result.dt = dt;
    result.kd_n = kdN;
    result.settle_pct = settlePct;
end

function validate_simulation(tFinal, dt, setpoint, kdN, settlePct)
    if ~(isfinite(tFinal) && tFinal > 0)
        error('pid_step_metrics:BadOption', 't_final must be a positive finite number');
    end
    if ~(isfinite(dt) && dt > 0)
        error('pid_step_metrics:BadOption', 'dt must be a positive finite number');
    end
    if ~isfinite(setpoint)
        error('pid_step_metrics:BadOption', 'setpoint must be a finite number');
    end
    if ~(isfinite(kdN) && kdN > 0)
        error('pid_step_metrics:BadOption', 'kd_n must be a positive finite number');
    end
    if ~(isfinite(settlePct) && settlePct > 0 && settlePct <= 100)
        error('pid_step_metrics:BadOption', 'settle_pct must be in the interval (0, 100]');
    end
    nSteps = round(tFinal / dt);
    if nSteps < 2
        error('pid_step_metrics:BadOption', 't_final must cover at least 2 steps');
    end
    if nSteps > 2000000
        error('pid_step_metrics:BadOption', 't_final/dt is too large; increase dt or shorten t_final');
    end
end

function spec = default_plant()
    spec = struct('form', 'tf', 'k', 1, 'wn', 1, 'zeta', 1, 'tau', 1, 'theta', 0, ...
        'num', 1, 'den', [1, 3, 3, 1]);
end

function gains = default_pid()
    gains = struct('name', 'PID', 'kp', 1, 'ki', 0.5, 'kd', 0.2);
end

function spec = normalize_plant(plant)
    if isempty(plant)
        plant = default_plant();
    elseif ischar(plant) || (isstring(plant) && isscalar(plant))
        plant = read_plant_csv(char(string(plant)));
    end
    if ~isstruct(plant) || numel(plant) ~= 1
        error('pid_step_metrics:BadOption', 'plant must be a scalar struct or a CSV path');
    end

    formValue = struct_lookup(plant, {'form'});
    if is_missing(formValue)
        form = 'second_order';
    else
        form = lower(char(strtrim(as_text(formValue))));
    end
    if ~any(strcmp(form, {'second_order', 'fopdt', 'tf'}))
        error('pid_step_metrics:BadOption', 'form must be one of: second_order, fopdt, tf');
    end

    kGain = optional_number('k', struct_lookup(plant, {'k', 'gain'}), 1);
    wn = optional_number('wn', struct_lookup(plant, {'wn', 'omegan'}), 1);
    zeta = optional_number('zeta', struct_lookup(plant, {'zeta'}), 1);
    tau = optional_number('tau', struct_lookup(plant, {'tau'}), 1);
    theta = optional_number('theta', struct_lookup(plant, {'theta', 'delay', 'l'}), 0);
    if theta < 0
        error('pid_step_metrics:BadOption', 'theta must be >= 0');
    end

    if strcmp(form, 'second_order')
        if ~(wn > 0)
            error('pid_step_metrics:BadOption', 'wn must be positive');
        end
        num = kGain * wn * wn;
        den = [1, 2 * zeta * wn, wn * wn];
    elseif strcmp(form, 'fopdt')
        if ~(tau > 0)
            error('pid_step_metrics:BadOption', 'tau must be positive');
        end
        num = kGain;
        den = [tau, 1];
    else
        num = struct_lookup(plant, {'num', 'numerator'});
        den = struct_lookup(plant, {'den', 'denominator'});
        if is_missing(num) || is_missing(den)
            error('pid_step_metrics:BadOption', 'form ''tf'' requires num and den coefficients');
        end
        num = coeff_vector(num, 'num');
        den = coeff_vector(den, 'den');
    end
    [num, den] = prepare_coefficients(num, den);
    spec = struct('form', form, 'k', kGain, 'wn', wn, 'zeta', zeta, ...
        'tau', tau, 'theta', theta, 'num', num, 'den', den);
end

function gains = normalize_pid(pid)
    if isempty(pid)
        gains = default_pid();
        return
    end
    if ischar(pid) || (isstring(pid) && isscalar(pid))
        pid = read_pid_csv(char(string(pid)));
    end
    if isnumeric(pid)
        row = double(pid(:)).';
        if numel(row) ~= 3 || any(~isfinite(row))
            error('pid_step_metrics:BadOption', 'a numeric PID must be a finite [kp, ki, kd]');
        end
        pid = struct('kp', row(1), 'ki', row(2), 'kd', row(3));
    end
    if ~isstruct(pid) || numel(pid) ~= 1
        error('pid_step_metrics:BadOption', 'pid must be a scalar struct, a 3-vector, or a CSV path');
    end
    kp = required_number('kp', struct_lookup(pid, {'kp'}));
    ki = optional_number('ki', struct_lookup(pid, {'ki'}), 0);
    kd = optional_number('kd', struct_lookup(pid, {'kd'}), 0);
    nameValue = struct_lookup(pid, {'name'});
    if is_missing(nameValue)
        name = "";
    else
        name = strtrim(as_text(nameValue));
    end
    if strlength(name) == 0
        name = auto_name(kp, ki, kd);
    end
    gains = struct('name', char(name), 'kp', kp, 'ki', ki, 'kd', kd);
end

function name = auto_name(kp, ki, kd)
    if ki == 0 && kd == 0
        name = "P";
    elseif kd == 0
        name = "PI";
    elseif ki == 0
        name = "PD";
    else
        name = "PID";
    end
end

function [time, y, u] = simulate_pid(spec, kp, ki, kd, tFinal, dt, setpoint, kdN)
    [A, B, C] = transfer_to_ss(spec.num, spec.den);
    assert_step_size(A, dt, kd, kdN);
    nSteps = round(tFinal / dt);
    time = (0:nSteps).' * dt;
    order = size(A, 1);
    state = zeros(order + 2, 1);
    nDelay = round(spec.theta / dt);
    buf = zeros(nDelay, 1);
    y = zeros(numel(time), 1);
    u = zeros(numel(time), 1);
    for index = 1:numel(time)
        [y(index), u(index)] = output_of(state, C, kp, ki, kd, kdN, setpoint);
        if index == numel(time)
            break
        end
        if ~isfinite(y(index)) || ~isfinite(u(index)) || any(~isfinite(state))
            y(index:end) = NaN;
            u(index:end) = NaN;
            break
        end
        if nDelay > 0
            uHold = buf(1);
            holdInput = true;
            buf(1:end-1) = buf(2:end);
            buf(end) = u(index);
        else
            uHold = 0;
            holdInput = false;
        end
        state = rk4_step(state, dt, A, B, C, kp, ki, kd, kdN, setpoint, holdInput, uHold);
    end
end

function [A, B, C] = transfer_to_ss(num, den)
    num = double(num(:)).';
    den = double(den(:)).';
    num = num / den(1);
    den = den / den(1);
    order = numel(den) - 1;
    bCoeff = zeros(1, order);
    bCoeff(order - numel(num) + 1:end) = num;
    A = zeros(order, order);
    A(1, :) = -den(2:end);
    if order > 1
        A(2:end, 1:end-1) = eye(order - 1);
    end
    B = zeros(order, 1);
    B(1) = 1;
    C = bCoeff;
end

function assert_step_size(A, dt, kd, kdN)
    poles = eig(A);
    rate = max(abs(poles));
    if isempty(rate)
        rate = 0;
    end
    if kd ~= 0
        rate = max(rate, kdN);
    end
    if rate > 0 && dt * rate > 2
        error('pid_step_metrics:BadOption', ...
            ['dt is large for this plant or derivative filter. ', ...
            'Fastest rate is about %.4g rad/s; use dt < %.4g s.'], ...
            rate, 2 / rate);
    end
end

function [yNow, uNow] = output_of(state, C, kp, ki, kd, kdN, setpoint)
    order = numel(C);
    yNow = C * state(1:order);
    err = setpoint - yNow;
    uNow = kp * err;
    if ki ~= 0
        uNow = uNow + ki * state(order + 1);
    end
    if kd ~= 0
        uNow = uNow + kd * kdN * (err - state(order + 2));
    end
end

function dz = rhs(state, A, B, C, kp, ki, kd, kdN, setpoint, holdInput, uHold)
    order = numel(C);
    yNow = C * state(1:order);
    err = setpoint - yNow;
    uNow = kp * err;
    if ki ~= 0
        uNow = uNow + ki * state(order + 1);
    end
    if kd ~= 0
        uNow = uNow + kd * kdN * (err - state(order + 2));
    end
    if holdInput
        uPlant = uHold;
    else
        uPlant = uNow;
    end
    dz = zeros(order + 2, 1);
    dz(1:order) = A * state(1:order) + B * uPlant;
    if ki ~= 0
        dz(order + 1) = err;
    end
    if kd ~= 0
        dz(order + 2) = kdN * (err - state(order + 2));
    end
end

function state = rk4_step(state, dt, A, B, C, kp, ki, kd, kdN, setpoint, holdInput, uHold)
    k1 = rhs(state, A, B, C, kp, ki, kd, kdN, setpoint, holdInput, uHold);
    k2 = rhs(state + 0.5 * dt * k1, A, B, C, kp, ki, kd, kdN, setpoint, holdInput, uHold);
    k3 = rhs(state + 0.5 * dt * k2, A, B, C, kp, ki, kd, kdN, setpoint, holdInput, uHold);
    k4 = rhs(state + dt * k3, A, B, C, kp, ki, kd, kdN, setpoint, holdInput, uHold);
    state = state + (dt / 6) * (k1 + 2 * k2 + 2 * k3 + k4);
end

function tbl = read_csv_table(csvPath)
    csvPath = char(strtrim(string(csvPath)));
    if ~isfile(csvPath)
        error('pid_step_metrics:FileNotFound', 'CSV not found: %s', csvPath);
    end
    try
        opts = detectImportOptions(csvPath, 'VariableNamingRule', 'preserve', 'Encoding', 'UTF-8');
    catch
        opts = detectImportOptions(csvPath, 'VariableNamingRule', 'preserve');
    end
    tbl = readtable(csvPath, opts);
    if height(tbl) == 0
        error('pid_step_metrics:EmptyCsv', 'CSV has no data rows: %s', csvPath);
    end
end

function plant = read_plant_csv(csvPath)
    tbl = read_csv_table(csvPath);
    names = string(tbl.Properties.VariableNames);
    plant = struct();
    for index = 1:numel(names)
        plant.(char(names(index))) = unwrap_cell(tbl{1, index});
    end
end

function item = read_pid_csv(csvPath)
    tbl = read_csv_table(csvPath);
    names = string(tbl.Properties.VariableNames);
    item = struct();
    for index = 1:numel(names)
        item.(char(names(index))) = unwrap_cell(tbl{1, index});
    end
end

function value = unwrap_cell(value)
    if iscell(value) && numel(value) == 1
        value = value{1};
    end
end

function value = struct_lookup(data, keys)
    names = string(fieldnames(data));
    norms = strings(size(names));
    for index = 1:numel(names)
        norms(index) = normalize_key(names(index));
    end
    keys = string(keys);
    for index = 1:numel(keys)
        found = find(norms == normalize_key(keys(index)), 1, 'first');
        if ~isempty(found)
            value = data.(char(names(found)));
            return
        end
    end
    value = [];
end

function key = normalize_key(name)
    key = lower(strtrim(string(name)));
    key = regexprep(key, '[\s_\-]', '');
end

function tf = is_missing(value)
    if isempty(value)
        tf = true;
        return
    end
    if iscell(value)
        if isempty(value)
            tf = true;
            return
        end
        value = value{1};
        if isempty(value)
            tf = true;
            return
        end
    end
    if isstring(value) || ischar(value)
        tf = all(strlength(strtrim(string(value))) == 0);
        return
    end
    if isnumeric(value) && all(~isfinite(value))
        tf = true;
        return
    end
    tf = false;
end

function text = as_text(value)
    if iscell(value)
        if isempty(value)
            text = "";
            return
        end
        value = value{1};
    end
    text = strtrim(string(value));
end

function number = required_number(name, value)
    if is_missing(value)
        error('pid_step_metrics:BadOption', '%s is required', name);
    end
    if iscell(value)
        value = value{1};
    end
    if isstring(value) || ischar(value)
        number = str2double(strtrim(string(value)));
    else
        number = double(value);
    end
    if ~isscalar(number) || ~isfinite(number)
        error('pid_step_metrics:BadOption', '%s must be a finite number', name);
    end
end

function number = optional_number(name, value, defaultValue)
    if is_missing(value)
        number = defaultValue;
        return
    end
    number = required_number(name, value);
end

function coeff = coeff_vector(value, name)
    if iscell(value)
        value = value{1};
    end
    if isstring(value) || ischar(value)
        text = strtrim(string(value));
        text = replace(text, ",", " ");
        text = replace(text, ";", " ");
        parts = split(text);
        parts = parts(strlength(parts) > 0);
        if isempty(parts)
            error('pid_step_metrics:BadOption', '%s must be a coefficient vector', name);
        end
        coeff = zeros(1, numel(parts));
        for index = 1:numel(parts)
            coeff(index) = required_number(name, parts(index));
        end
        return
    end
    coeff = double(value(:)).';
    if isempty(coeff) || any(~isfinite(coeff))
        error('pid_step_metrics:BadOption', '%s must be a finite coefficient vector', name);
    end
end

function [num, den] = prepare_coefficients(num, den)
    num = double(num(:)).';
    den = double(den(:)).';
    if isempty(num) || isempty(den)
        error('pid_step_metrics:BadOption', 'num and den must be non-empty');
    end
    if any(~isfinite(num)) || any(~isfinite(den))
        error('pid_step_metrics:BadOption', 'num and den must be finite');
    end
    while numel(den) > 1 && den(1) == 0
        den = den(2:end);
    end
    while numel(num) > 1 && num(1) == 0
        num = num(2:end);
    end
    if den(1) == 0
        error('pid_step_metrics:BadOption', 'denominator leading coefficient must be nonzero');
    end
    if numel(num) >= numel(den)
        error('pid_step_metrics:BadOption', ...
            'plant must be strictly proper (numerator degree < denominator degree)');
    end
    if numel(den) - 1 > 8
        error('pid_step_metrics:BadOption', 'plant order must be <= 8');
    end
    if numel(den) < 2
        error('pid_step_metrics:BadOption', 'plant order must be at least 1');
    end
end
