function [wave, pv, fit] = run_labs(dataRoot)
%RUN_LABS Three classroom experiments. Run from the repository root:
%   addpath('labs'); [wave, pv, fit] = run_labs();
%   run_labs('../ee-open-data-samples/datasets')  % optional sibling checkout
    here = fileparts(mfilename('fullpath'));
    if nargin == 0
        dataRoot = fullfile(here, 'data');
    end
    priorPath = path;
    restore = onCleanup(@() path(priorPath)); %#ok<NASGU>
    for name = {'fft-thd','pv-daily-features','load-curve-dnn-fit'}
        addpath(fullfile(here, '..', 'tools', name{1}, 'matlab'));
    end
    wave = fft_thd(sample(dataRoot,'harmonic-waveform'), 'f0',50,'n_harmonics',7);
    fprintf('01  Current THD (H2-H7) = %.4f %% at %.0f Hz sampling\n', wave.thd_percent, wave.fs);
    assert(abs(wave.fs - 6400) < 1e-5 && abs(wave.thd_percent-24.71727343) < 1e-5);
    names = {'sunny', 'cloudy', 'overcast'};
    reference = [3794.519, 2155.8545, 872.89175];
    pv = struct();
    for i = 1:numel(names)
        name = names{i};
        day = pv_daily_features(sample(dataRoot,'pv-daily'), ...
            'power_col',[name '_p_kw'],'p_rated_kw',500,'ramp_minutes',15);
        pv.(name) = day.days(1);
        fprintf('02  PV %-8s energy = %.3f kWh\n',name,pv.(name).energy_kwh);
        assert(abs(pv.(name).energy_kwh-reference(i)) < 1e-5);
    end
    fit = load_curve_dnn_fit(sample(dataRoot,'load-daily'), ...
        'power_col','residential_p_kw','degree',5,'hidden',8,'epochs',2000,'seed',0);
    fprintf('03  In-sample RMSE, polynomial %.2f kW, MLP %.2f kW\n',fit.poly_rmse,fit.dnn_rmse);
    assert(abs(fit.poly_rmse - 45.10493122) < 1e-5 && isfinite(fit.dnn_rmse));
    if nargout == 0
        figure('Name','EE teaching labs','Color','w');
        tiledlayout(3,1);
        nexttile; plot(wave.time * 1000, wave.signal); xlim([0 40]);
        title('Current waveform'); xlabel('Time (ms)'); ylabel('Current (A)');
        nexttile; hold on;
        for i = 1:numel(names)
            d = pv.(names{i});
            plot(d.hour, d.power_kw);
        end
        legend(names); xlabel('Hour'); ylabel('PV power (kW)');
        nexttile; plot(fit.hour, fit.power_kw, '.', fit.hour, fit.poly_kw, '--',fit.hour,fit.dnn_kw);
        legend('Sample','Degree 5','MLP'); xlabel('Hour'); ylabel('Load (kW)');
    end
end

function file = sample(root, slug)
    file = fullfile(root, [slug '.csv']);
    if ~isfile(file)
        file = fullfile(root,slug,'data.csv');
    end
    assert(isfile(file), 'Missing data file: %s', file);
end
