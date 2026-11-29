function res = inject_errors(time_s, current_a, capacity_ah, soc0_pct, soc0_error_pct, bias_a, eta)
%INJECT_ERRORS Truth run vs. run with wrong initial SOC and biased current sensor.
%   Estimate uses current_a + bias_a and soc0_pct + soc0_error_pct.
%   Fields: time_s, soc_true, soc_est, error, max_abs_error, final_error,
%   theory_final_error. Matches Python inject_errors.
    if nargin < 4 || isempty(soc0_pct), soc0_pct = 100; end
    if nargin < 5 || isempty(soc0_error_pct), soc0_error_pct = 0; end
    if nargin < 6 || isempty(bias_a), bias_a = 0; end
    if nargin < 7 || isempty(eta), eta = 1; end
    t = time_s(:);
    i = current_a(:);
    soc_true = soc_coulomb_baseline(t, i, capacity_ah, soc0_pct, eta);
    soc_est = soc_coulomb_baseline(t, i + bias_a, capacity_ah, soc0_pct + soc0_error_pct, eta);
    err = soc_est - soc_true;
    res.time_s = t;
    res.soc_true = soc_true;
    res.soc_est = soc_est;
    res.error = err;
    res.max_abs_error = max(abs(err));
    res.final_error = err(end);
    res.theory_final_error = soc0_error_pct - eta * 100 * bias_a * (t(end) - t(1)) / (3600 * capacity_ah);
end
