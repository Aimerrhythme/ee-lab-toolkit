function soc = soc_coulomb_baseline(time_s, current_a, capacity_ah, soc0_pct, eta)
%SOC_COULOMB_BASELINE Trapezoid ampere-hour integration; SOC in percent.
%   Discharge current is positive. SOC is not clipped. Matches Python.
    if nargin < 4 || isempty(soc0_pct), soc0_pct = 100; end
    if nargin < 5 || isempty(eta), eta = 1; end
    t = time_s(:);
    i = current_a(:);
    if numel(t) ~= numel(i) || numel(t) < 2
        error('time_s and current_a must have the same length >= 2');
    end
    if any(diff(t) <= 0)
        error('time_s must be strictly increasing');
    end
    if capacity_ah <= 0
        error('capacity_ah must be positive');
    end
    dq_as = [0; cumsum(0.5 * (i(2:end) + i(1:end-1)) .* diff(t))];
    soc = soc0_pct - eta * 100 * dq_as / (3600 * capacity_ah);
end
