function res = gem_motor_step_logger(schedule_csv, controllers_csv, varargin)
%GEM_MOTOR_STEP_LOGGER PI speed-step baselines on a linear DC motor.
%   res = gem_motor_step_logger(schedule_csv, controllers_csv)
%   res = gem_motor_step_logger(..., 'output_dir', out, 't_end', 3.0, 'dt', 0.001, 'make_plot', true)
%
%   Teaching stand-in for a Gym Electric Motor style speed-control episode.
%   Does not call gym-electric-motor. Fixed-step RK4, same update order as
%   the Python module.

    opt.output_dir = '';
    opt.t_end = 3.0;
    opt.dt = 0.001;
    opt.make_plot = true;
    opt.R = 1.0;
    opt.L = 0.005;
    opt.Ke = 0.1;
    opt.Kt = 0.1;
    opt.J = 0.002;
    opt.B = 1.0e-4;
    opt.u_max = 24.0;
    if mod(numel(varargin), 2) ~= 0
        error('gem_motor_step_logger:args', 'optional arguments must be name/value pairs');
    end
    for k = 1:2:numel(varargin)
        name = varargin{k};
        if ~isfield(opt, name)
            error('gem_motor_step_logger:args', 'unknown option %s', name);
        end
        opt.(name) = varargin{k + 1};
    end

    schedule = read_schedule(schedule_csv);
    controllers = read_controllers(controllers_csv);

    traj_rows = {};
    metric_rows = {};
    trajectories = struct();
    for c = 1:numel(controllers)
        sim = simulate_pi(schedule, controllers(c).kp, controllers(c).ki, opt);
        trajectories.(matlab.lang.makeValidName(controllers(c).name)) = sim;
        n = numel(sim.t);
        for k = 1:n
            traj_rows(end + 1, :) = {controllers(c).name, sim.t(k), sim.w_ref(k), sim.load(k), ...
                sim.speed(k), sim.current(k), sim.voltage(k), sim.error(k)}; %#ok<AGROW>
        end
        segs = segment_metrics(sim, schedule);
        for s = 1:numel(segs)
            row = segs(s);
            metric_rows(end + 1, :) = {controllers(c).name, row.segment, row.kind, row.t_start_s, ...
                row.t_end_s, row.ref_rad_s, row.load_torque_nm, row.overshoot_pct, row.rise_time_s, ...
                row.settling_time_s, row.ss_error_rad_s, row.iae_rad, row.peak_abs_current_a, row.peak_dev_rad_s}; %#ok<AGROW>
        end
    end

    outputs = struct();
    if ~isempty(opt.output_dir)
        if ~exist(opt.output_dir, 'dir')
            mkdir(opt.output_dir);
        end
        traj_path = fullfile(opt.output_dir, 'step_trajectory.csv');
        met_path = fullfile(opt.output_dir, 'step_metrics.csv');
        write_traj(traj_path, traj_rows);
        write_metrics(met_path, metric_rows);
        outputs.trajectory_csv = traj_path;
        outputs.metrics_csv = met_path;
        if opt.make_plot
            png = fullfile(opt.output_dir, 'step_response.png');
            plot_response(png, controllers, schedule, opt);
            outputs.figure = png;
        end
    end

    res.schedule = schedule;
    res.controllers = controllers;
    res.trajectories = trajectories;
    res.metric_rows = metric_rows;
    res.outputs = outputs;
end

function schedule = read_schedule(path)
    fid = fopen(path, 'r');
    if fid < 0
        error('gem_motor_step_logger:io', 'cannot open %s', path);
    end
    cleaner = onCleanup(@() fclose(fid));
    header = fgetl(fid);
    cols = strsplit(strtrim(header), ',');
    i_t = find(strcmp(cols, 'time_s'), 1);
    i_r = find(strcmp(cols, 'speed_ref_rad_s'), 1);
    i_l = find(strcmp(cols, 'load_torque_nm'), 1);
    if isempty(i_t) || isempty(i_r) || isempty(i_l)
        error('gem_motor_step_logger:schedule', 'schedule CSV needs columns time_s, speed_ref_rad_s, load_torque_nm');
    end
    schedule = zeros(0, 3);
    while true
        line = fgetl(fid);
        if ~ischar(line)
            break
        end
        if isempty(strtrim(line))
            continue
        end
        parts = strsplit(strtrim(line), ',');
        schedule(end + 1, :) = [str2double(parts{i_t}), str2double(parts{i_r}), str2double(parts{i_l})]; %#ok<AGROW>
    end
    if size(schedule, 1) < 2
        error('gem_motor_step_logger:schedule', 'schedule needs at least two events');
    end
    if any(diff(schedule(:, 1)) < 0)
        error('gem_motor_step_logger:schedule', 'schedule times must be non-decreasing');
    end
    if schedule(1, 1) > 0
        error('gem_motor_step_logger:schedule', 'schedule must start at or before t = 0');
    end
end

function controllers = read_controllers(path)
    fid = fopen(path, 'r');
    if fid < 0
        error('gem_motor_step_logger:io', 'cannot open %s', path);
    end
    cleaner = onCleanup(@() fclose(fid));
    header = fgetl(fid);
    cols = strsplit(strtrim(header), ',');
    i_n = find(strcmp(cols, 'name'), 1);
    i_p = find(strcmp(cols, 'kp'), 1);
    i_i = find(strcmp(cols, 'ki'), 1);
    if isempty(i_n) || isempty(i_p) || isempty(i_i)
        error('gem_motor_step_logger:controllers', 'controller CSV needs columns name, kp, ki');
    end
    controllers = struct('name', {}, 'kp', {}, 'ki', {});
    while true
        line = fgetl(fid);
        if ~ischar(line)
            break
        end
        if isempty(strtrim(line))
            continue
        end
        parts = strsplit(strtrim(line), ',');
        item.name = strtrim(parts{i_n});
        item.kp = str2double(parts{i_p});
        item.ki = str2double(parts{i_i});
        controllers(end + 1) = item; %#ok<AGROW>
    end
    if isempty(controllers)
        error('gem_motor_step_logger:controllers', 'controller CSV is empty');
    end
end

function [ref, load] = event_at(schedule, t)
    ref = schedule(1, 2);
    load = schedule(1, 3);
    for k = 1:size(schedule, 1)
        if schedule(k, 1) <= t + 1e-12
            ref = schedule(k, 2);
            load = schedule(k, 3);
        else
            break
        end
    end
end

function [i_next, w_next] = rk4_step(i, w, u, load, dt, opt)
    R = opt.R; L = opt.L; Ke = opt.Ke; Kt = opt.Kt; J = opt.J; B = opt.B;
    [k1i, k1w] = deriv(i, w, u, load, R, L, Ke, Kt, J, B);
    [k2i, k2w] = deriv(i + 0.5 * dt * k1i, w + 0.5 * dt * k1w, u, load, R, L, Ke, Kt, J, B);
    [k3i, k3w] = deriv(i + 0.5 * dt * k2i, w + 0.5 * dt * k2w, u, load, R, L, Ke, Kt, J, B);
    [k4i, k4w] = deriv(i + dt * k3i, w + dt * k3w, u, load, R, L, Ke, Kt, J, B);
    i_next = i + (dt / 6.0) * (k1i + 2.0 * k2i + 2.0 * k3i + k4i);
    w_next = w + (dt / 6.0) * (k1w + 2.0 * k2w + 2.0 * k3w + k4w);
end

function [di, dw] = deriv(ii, ww, u, load, R, L, Ke, Kt, J, B)
    di = (u - R * ii - Ke * ww) / L;
    dw = (Kt * ii - B * ww - load) / J;
end

function sim = simulate_pi(schedule, kp, ki, opt)
    dt = opt.dt;
    t_end = opt.t_end;
    if dt <= 0 || t_end <= 0
        error('gem_motor_step_logger:time', 'dt and t_end must be positive');
    end
    n = round(t_end / dt) + 1;
    t = (0:n-1)' * dt;
    ref = zeros(n, 1);
    load = zeros(n, 1);
    speed = zeros(n, 1);
    current = zeros(n, 1);
    voltage = zeros(n, 1);
    error = zeros(n, 1);
    i = 0.0;
    w = 0.0;
    integ = 0.0;
    u_max = opt.u_max;
    for k = 1:n
        [r, ld] = event_at(schedule, t(k));
        e = r - w;
        u_unsat = kp * e + ki * integ;
        u = min(u_max, max(-u_max, u_unsat));
        ref(k) = r;
        load(k) = ld;
        speed(k) = w;
        current(k) = i;
        voltage(k) = u;
        error(k) = e;
        if k == n
            break
        end
        [i, w] = rk4_step(i, w, u, ld, dt, opt);
        pushing_high = u_unsat > u_max && e > 0;
        pushing_low = u_unsat < -u_max && e < 0;
        if ~(pushing_high || pushing_low)
            integ = integ + e * dt;
        end
    end
    sim.t = t;
    sim.w_ref = ref;
    sim.load = load;
    sim.speed = speed;
    sim.current = current;
    sim.voltage = voltage;
    sim.error = error;
end

function bounds = segment_bounds(schedule, t_end)
    starts = 0.0;
    for k = 1:size(schedule, 1)
        te = schedule(k, 1);
        if te > 1e-12 && te < t_end - 1e-12 && abs(te - starts(end)) > 1e-12
            starts(end + 1) = te; %#ok<AGROW>
        end
    end
    bounds = zeros(numel(starts), 2);
    for k = 1:numel(starts)
        if k < numel(starts)
            e = starts(k + 1);
        else
            e = t_end;
        end
        bounds(k, :) = [starts(k), e];
    end
end

function tc = first_cross(t, y, level, rising)
    tc = NaN;
    for k = 1:numel(y)
        if rising && y(k) >= level
            tc = t(k);
            return
        end
        if ~rising && y(k) <= level
            tc = t(k);
            return
        end
    end
end

function rows = segment_metrics(sim, schedule)
    t = sim.t;
    speed = sim.speed;
    ref = sim.w_ref;
    load = sim.load;
    current = sim.current;
    t_end = t(end);
    bounds = segment_bounds(schedule, t_end);
    rows = struct('segment', {}, 'kind', {}, 't_start_s', {}, 't_end_s', {}, 'ref_rad_s', {}, ...
        'load_torque_nm', {}, 'overshoot_pct', {}, 'rise_time_s', {}, 'settling_time_s', {}, ...
        'ss_error_rad_s', {}, 'iae_rad', {}, 'peak_abs_current_a', {}, 'peak_dev_rad_s', {});
    for seg = 1:size(bounds, 1)
        ts = bounds(seg, 1);
        te = bounds(seg, 2);
        if te < t_end - 1e-12
            idx = find(t >= ts - 1e-12 & t < te - 1e-12);
        else
            idx = find(t >= ts - 1e-12 & t <= te + 1e-12);
        end
        if isempty(idx)
            continue
        end
        i0 = idx(1);
        i1 = idx(end);
        w = speed(i0:i1);
        rr = ref(i0:i1);
        ii = current(i0:i1);
        tt = t(i0:i1);
        ref_now = rr(1);
        load_now = load(i0);
        w_start = w(1);
        delta = ref_now - w_start;
        if i0 > 1
            prev_ref = ref(i0 - 1);
            prev_load = load(i0 - 1);
        else
            prev_ref = ref_now;
            prev_load = load_now;
        end
        if i0 == 1
            kind = 'start';
        elseif abs(ref_now - prev_ref) > 1e-9
            kind = 'speed_step';
        elseif abs(load_now - prev_load) > 1e-12
            kind = 'load_step';
        else
            kind = 'hold';
        end

        if (strcmp(kind, 'speed_step') || strcmp(kind, 'start')) && abs(delta) > 1e-9
            if delta > 0
                overshoot = max(0.0, max(w) - ref_now) / abs(delta) * 100.0;
                t10 = first_cross(tt, w, w_start + 0.1 * delta, true);
                t90 = first_cross(tt, w, w_start + 0.9 * delta, true);
            else
                overshoot = max(0.0, ref_now - min(w)) / abs(delta) * 100.0;
                t10 = first_cross(tt, w, w_start + 0.1 * delta, false);
                t90 = first_cross(tt, w, w_start + 0.9 * delta, false);
            end
            if isfinite(t10) && isfinite(t90)
                rise = t90 - t10;
            else
                rise = NaN;
            end
            band = 0.02 * abs(delta);
        else
            rise = NaN;
            band = 0.02 * max(abs(ref_now), 1.0);
            overshoot = NaN;
        end

        peak_dev = max(abs(w - ref_now));
        outside = find(abs(w - ref_now) > band);
        if isempty(outside)
            settling = 0.0;
        elseif outside(end) == numel(w)
            settling = NaN;
        else
            settling = tt(outside(end) + 1) - tt(1);
        end

        tail = max(1, round(0.1 * numel(w)));
        ss_error = ref_now - mean(w(end - tail + 1:end));
        iae = trapz(tt, abs(rr - w));

        row.segment = seg;
        row.kind = kind;
        row.t_start_s = ts;
        row.t_end_s = te;
        row.ref_rad_s = ref_now;
        row.load_torque_nm = load_now;
        row.overshoot_pct = overshoot;
        row.rise_time_s = rise;
        row.settling_time_s = settling;
        row.ss_error_rad_s = ss_error;
        row.iae_rad = iae;
        row.peak_abs_current_a = max(abs(ii));
        row.peak_dev_rad_s = peak_dev;
        rows(end + 1) = row; %#ok<AGROW>
    end
end

function s = fmt_num(v)
    if ischar(v)
        s = v;
        return
    end
    if ~isfinite(v)
        s = 'nan';
        return
    end
    s = sprintf('%.6f', v);
end

function write_traj(path, rows)
    fid = fopen(path, 'w');
    if fid < 0
        error('gem_motor_step_logger:io', 'cannot write %s', path);
    end
    cleaner = onCleanup(@() fclose(fid));
    fprintf(fid, 'controller,t_s,w_ref_rad_s,load_torque_nm,speed_rad_s,current_a,voltage_v,error_rad_s\n');
    for k = 1:size(rows, 1)
        fprintf(fid, '%s,%s,%s,%s,%s,%s,%s,%s\n', rows{k, 1}, fmt_num(rows{k, 2}), fmt_num(rows{k, 3}), ...
            fmt_num(rows{k, 4}), fmt_num(rows{k, 5}), fmt_num(rows{k, 6}), fmt_num(rows{k, 7}), fmt_num(rows{k, 8}));
    end
end

function write_metrics(path, rows)
    fid = fopen(path, 'w');
    if fid < 0
        error('gem_motor_step_logger:io', 'cannot write %s', path);
    end
    cleaner = onCleanup(@() fclose(fid));
    fprintf(fid, 'controller,segment,kind,t_start_s,t_end_s,ref_rad_s,load_torque_nm,overshoot_pct,rise_time_s,settling_time_s,ss_error_rad_s,iae_rad,peak_abs_current_a,peak_dev_rad_s\n');
    for k = 1:size(rows, 1)
        fprintf(fid, '%s,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n', ...
            rows{k, 1}, rows{k, 2}, rows{k, 3}, fmt_num(rows{k, 4}), fmt_num(rows{k, 5}), ...
            fmt_num(rows{k, 6}), fmt_num(rows{k, 7}), fmt_num(rows{k, 8}), fmt_num(rows{k, 9}), ...
            fmt_num(rows{k, 10}), fmt_num(rows{k, 11}), fmt_num(rows{k, 12}), fmt_num(rows{k, 13}), fmt_num(rows{k, 14}));
    end
end

function plot_response(png, controllers, schedule, opt)
    fig = figure('visible', 'off', 'position', [100, 100, 820, 740]);
    ax1 = subplot(3, 1, 1);
    hold(ax1, 'on');
    ax2 = subplot(3, 1, 2);
    hold(ax2, 'on');
    ax3 = subplot(3, 1, 3);
    hold(ax3, 'on');
    drew_ref = false;
    names1 = {};
    names = {};
    for c = 1:numel(controllers)
        sim = simulate_pi(schedule, controllers(c).kp, controllers(c).ki, opt);
        if ~drew_ref
            plot(ax1, sim.t, sim.w_ref, 'k--', 'linewidth', 1.2);
            drew_ref = true;
            names1{end+1} = 'reference'; %#ok<AGROW>
        end
        plot(ax1, sim.t, sim.speed);
        plot(ax2, sim.t, sim.current);
        plot(ax3, sim.t, sim.voltage);
        names1{end+1} = controllers(c).name; %#ok<AGROW>
        names{end+1} = controllers(c).name; %#ok<AGROW>
    end
    legend(ax1, names1, 'location', 'northeast', 'interpreter', 'none');
    legend(ax2, names, 'location', 'northeast', 'interpreter', 'none');
    legend(ax3, names, 'location', 'northeast', 'interpreter', 'none');
    ylabel(ax1, 'speed (rad/s)');
    ylabel(ax2, 'current (A)');
    ylabel(ax3, 'voltage (V)');
    xlabel(ax3, 'time (s)');
    title(ax1, 'PI speed-control baseline on a DC motor');
    grid(ax1, 'on'); grid(ax2, 'on'); grid(ax3, 'on');
    print(fig, png, '-dpng', '-r120');
    close(fig);
end
