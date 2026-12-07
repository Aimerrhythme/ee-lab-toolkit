function metrics = step_response_metrics(time, y, varargin)
%STEP_RESPONSE_METRICS Overshoot, rise/settling time, error, IAE/ISE/ITAE.
%   METRICS = STEP_RESPONSE_METRICS(TIME, Y) uses a unit setpoint and a
%   2 percent band. METRICS = STEP_RESPONSE_METRICS(TIME, Y, 'setpoint', 1, ...
%       'settle_pct', 2, 'name', 'PID', 'kp', 1, 'ki', 0.5, 'kd', 0.2)
%
%   TIME is strictly increasing and the same length as Y. Integrals use
%   trapz on E = setpoint - Y:
%       IAE  = trapz(|E|),  ISE = trapz(E.^2),  ITAE = trapz(T.*|E|)
%   tr, mp_pct, ts, and ess match pid_step_compare (10-90 rise, percent
%   overshoot vs the tail mean, last entry into the settle band,
%   setpoint - y_final). settled is true when ts is finite.
%   Base MATLAB only.

    parser = inputParser;
    parser.FunctionName = 'step_response_metrics';
    parser.CaseSensitive = false;
    parser.PartialMatching = false;
    parser.addParameter('setpoint', 1, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('settle_pct', 2, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('name', '', @is_text_scalar);
    parser.addParameter('kp', NaN, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('ki', NaN, @(x) isnumeric(x) && isscalar(x));
    parser.addParameter('kd', NaN, @(x) isnumeric(x) && isscalar(x));
    parser.parse(varargin{:});
    opt = parser.Results;

    time = double(time(:));
    y = double(y(:));
    setpoint = double(opt.setpoint);
    settlePct = double(opt.settle_pct);
    if numel(time) < 2 || numel(time) ~= numel(y)
        error('step_response_metrics:BadOption', ...
            'time and y must have the same length, with at least 2 samples');
    end
    if any(~isfinite(time)) || any(diff(time) <= 0)
        error('step_response_metrics:BadOption', 'time must be finite and strictly increasing');
    end
    if ~isfinite(setpoint)
        error('step_response_metrics:BadOption', 'setpoint must be a finite number');
    end
    if ~(isfinite(settlePct) && settlePct > 0 && settlePct <= 100)
        error('step_response_metrics:BadOption', 'settle_pct must be in the interval (0, 100]');
    end
    metrics = metrics_from_samples(time, y, setpoint, settlePct, ...
        char(strtrim(string(opt.name))), double(opt.kp), double(opt.ki), double(opt.kd));
end

function row = metrics_from_samples(time, y, setpoint, settlePct, name, kp, ki, kd)
    if any(~isfinite(y))
        row = blank_metrics(name, kp, ki, kd);
        return
    end
    err = setpoint - y;
    iae = trapz(time, abs(err));
    ise = trapz(time, err.^2);
    itae = trapz(time, time .* abs(err));

    nTail = max(5, round(0.05 * numel(y)));
    nTail = min(nTail, numel(y));
    yFinal = mean(y(end - nTail + 1:end));
    stableFlag = response_is_stable(y, setpoint);
    if abs(yFinal) < 1e-9
        if setpoint >= 0
            direction = 1;
        else
            direction = -1;
        end
        tr = NaN;
        mpPct = NaN;
        if direction > 0
            [~, peakIdx] = max(y);
        else
            [~, peakIdx] = min(y);
        end
    else
        if yFinal >= 0
            direction = 1;
        else
            direction = -1;
        end
        tLow = first_reach(time, y, 0.10 * yFinal, direction);
        tHigh = first_reach(time, y, 0.90 * yFinal, direction);
        if isfinite(tLow) && isfinite(tHigh) && tHigh >= tLow
            tr = tHigh - tLow;
        else
            tr = NaN;
        end
        if direction > 0
            [~, peakIdx] = max(y);
        else
            [~, peakIdx] = min(y);
        end
        yExt = y(peakIdx);
        overshoot = (yExt - yFinal) * direction;
        mpPct = max(overshoot, 0) / abs(yFinal) * 100;
    end

    band = (settlePct / 100) * max(abs(yFinal), 1e-12);
    inside = abs(y - yFinal) <= band;
    if inside(end)
        outside = find(~inside);
        if isempty(outside)
            ts = time(1);
        else
            ts = enter_band(time, y, yFinal, band, outside(end));
        end
    else
        ts = NaN;
    end

    row = struct( ...
        'name', char(name), ...
        'kp', kp, ...
        'ki', ki, ...
        'kd', kd, ...
        'tr', tr, ...
        'mp_pct', mpPct, ...
        'ts', ts, ...
        'ess', setpoint - yFinal, ...
        'iae', iae, ...
        'ise', ise, ...
        'itae', itae, ...
        'y_final', yFinal, ...
        'y_peak', y(peakIdx), ...
        'peak_time', time(peakIdx), ...
        'stable', logical(stableFlag), ...
        'settled', logical(isfinite(ts)));
end

function row = blank_metrics(name, kp, ki, kd)
    row = struct( ...
        'name', char(name), ...
        'kp', kp, ...
        'ki', ki, ...
        'kd', kd, ...
        'tr', NaN, ...
        'mp_pct', NaN, ...
        'ts', NaN, ...
        'ess', NaN, ...
        'iae', NaN, ...
        'ise', NaN, ...
        'itae', NaN, ...
        'y_final', NaN, ...
        'y_peak', NaN, ...
        'peak_time', NaN, ...
        'stable', false, ...
        'settled', false);
end

function ok = response_is_stable(y, setpoint)
    if any(~isfinite(y))
        ok = false;
        return
    end
    mid = y(floor(numel(y) / 2) + 1);
    tail = y(end);
    scale = max(abs(setpoint), 1);
    if abs(tail) > 8 * scale && abs(tail) > 3 * abs(mid) + scale
        ok = false;
        return
    end
    ok = true;
end

function t = first_reach(time, y, level, direction)
    if direction > 0
        hit = find(y >= level, 1, 'first');
    else
        hit = find(y <= level, 1, 'first');
    end
    if isempty(hit)
        t = NaN;
        return
    end
    if hit == 1
        t = time(1);
        return
    end
    y0 = y(hit - 1);
    y1 = y(hit);
    if y1 == y0
        t = time(hit);
        return
    end
    frac = (level - y0) / (y1 - y0);
    frac = min(max(frac, 0), 1);
    t = time(hit - 1) + frac * (time(hit) - time(hit - 1));
end

function t = enter_band(time, y, yFinal, band, outsideIndex)
    nxt = outsideIndex + 1;
    if nxt > numel(y)
        t = time(end);
        return
    end
    y0 = y(outsideIndex);
    y1 = y(nxt);
    t0 = time(outsideIndex);
    t1 = time(nxt);
    if y1 == y0
        t = t1;
        return
    end
    candidates = [];
    levels = [yFinal - band, yFinal + band];
    for level = levels
        if (y0 - level) * (y1 - level) <= 0
            frac = (level - y0) / (y1 - y0);
            if frac > 0 && frac <= 1
                candidates(end + 1) = t0 + frac * (t1 - t0); %#ok<AGROW>
            end
        end
    end
    if isempty(candidates)
        t = t1;
    else
        t = min(candidates);
    end
end

function ok = is_text_scalar(value)
    if ischar(value)
        ok = isempty(value) || isrow(value);
        return
    end
    ok = isstring(value) && isscalar(value);
end
