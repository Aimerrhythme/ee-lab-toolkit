function result = dc_motor_sim_dataset(varargin)
%DC_MOTOR_SIM_DATASET DC motor step-response dataset with measurement noise.
%   result = dc_motor_sim_dataset('R',1,'L',0.005,'Ke',0.1,'Kt',0.1,'J',0.002, ...
%       'B',1e-4,'v_step',24,'t_step',0.1,'t_end',1.5,'fs',1000, ...
%       'load_torque',0,'t_load',0.8,'noise_i',0,'noise_w',0,'seed',0, ...
%       'substeps',10,'output_csv','','output_png','','show',false)
%   L di/dt = v - R i - Ke w ;  J dw/dt = Kt i - B w - T_load  (SI units).
%   Fixed-step RK4, substeps per sample, v and T_load held over each sample.
%   CSV: t,v,tload,i_clean,w_clean,i_meas,w_meas. Noise streams differ from
%   Python (different RNG); clean columns match. Base MATLAB only.
    p = inputParser;
    names = {'R','L','Ke','Kt','J','B','v_step','t_step','t_end','fs', ...
             'load_torque','t_load','noise_i','noise_w','seed','substeps'};
    vals  = {1.0, 0.005, 0.1, 0.1, 0.002, 1e-4, 24.0, 0.1, 1.5, 1000.0, ...
             0.0, 0.8, 0.0, 0.0, 0, 10};
    for k = 1:numel(names), addParameter(p, names{k}, vals{k}); end
    addParameter(p, 'output_csv', '');
    addParameter(p, 'output_png', '');
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    o = p.Results;
    if any([o.R o.L o.Ke o.Kt o.J o.fs o.t_end] <= 0)
        error('dcm:param', 'R, L, Ke, Kt, J, fs, t_end must be > 0');
    end
    if o.B < 0 || o.noise_i < 0 || o.noise_w < 0
        error('dcm:param', 'B and noise levels must be >= 0');
    end
    if o.substeps < 1, error('dcm:param', 'substeps must be >= 1'); end

    n = round(o.t_end * o.fs) + 1;
    t = (0:n-1)' / o.fs;
    h = (1 / o.fs) / o.substeps;
    v = o.v_step * double(t >= o.t_step - 1e-12);
    tl = o.load_torque * double(t >= o.t_load - 1e-12);
    x = [0; 0];
    clean = zeros(n, 2);
    for k = 1:n-1
        clean(k, :) = x.';
        for s = 1:o.substeps
            k1 = deriv(x, v(k), tl(k), o);
            k2 = deriv(x + h/2*k1, v(k), tl(k), o);
            k3 = deriv(x + h/2*k2, v(k), tl(k), o);
            k4 = deriv(x + h*k3, v(k), tl(k), o);
            x = x + h/6*(k1 + 2*k2 + 2*k3 + k4);
        end
    end
    clean(n, :) = x.';
    rng(o.seed);
    i_meas = clean(:,1) + o.noise_i * randn(n, 1);
    w_meas = clean(:,2) + o.noise_w * randn(n, 1);

    result.t = t; result.v = v; result.tload = tl;
    result.i_clean = clean(:,1); result.w_clean = clean(:,2);
    result.i_meas = i_meas; result.w_meas = w_meas;
    result.n_samples = n;
    result.i_peak_clean = max(clean(:,1));
    result.w_final_clean = clean(end,2);
    result.w_ss_noload_theory = o.Kt * o.v_step / (o.R * o.B + o.Ke * o.Kt);
    result.params = o;

    if ~isempty(o.output_csv)
        d = fileparts(o.output_csv);
        if ~isempty(d) && ~exist(d, 'dir'), mkdir(d); end
        fid = fopen(o.output_csv, 'w');
        fprintf(fid, 't,v,tload,i_clean,w_clean,i_meas,w_meas\n');
        fprintf(fid, '%.6f,%.6g,%.6g,%.6f,%.6f,%.6f,%.6f\n', ...
            [t v tl clean(:,1) clean(:,2) i_meas w_meas].');
        fclose(fid);
    end
    if ~isempty(o.output_png) || o.show
        if o.show, fig = figure; else, fig = figure('Visible', 'off'); end
        ax1 = subplot(2,1,1); hold on;
        plot(t, w_meas, 'Color', [0.6 0.6 0.6]); plot(t, clean(:,2), 'LineWidth', 1.5);
        ylabel('speed (rad/s)'); legend('measured', 'clean');
        ax2 = subplot(2,1,2); hold on;
        plot(t, i_meas, 'Color', [0.6 0.6 0.6]); plot(t, clean(:,1), 'LineWidth', 1.5);
        ylabel('armature current (A)'); xlabel('time (s)'); legend('measured', 'clean');
        linkaxes([ax1 ax2], 'x');
        if ~isempty(o.output_png)
            d = fileparts(o.output_png);
            if ~isempty(d) && ~exist(d, 'dir'), mkdir(d); end
            saveas(fig, o.output_png);
        end
        if ~o.show, close(fig); end
    end
end

function dx = deriv(x, v, tl, o)
    dx = [(v - o.R*x(1) - o.Ke*x(2)) / o.L; ...
          (o.Kt*x(1) - o.B*x(2) - tl) / o.J];
end
