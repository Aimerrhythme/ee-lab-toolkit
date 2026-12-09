function power = latent_pv_power(t, varargin)
%LATENT_PV_POWER Clear-sky sine bell with one Gaussian cloud on day 2.
%   power = peak * sin(pi * (hour-6)/12) .^ 1.5 on [06:00, 18:00], else 0,
%   times (1 - depth * exp(-0.5 * ((t - center) / width) .^ 2)).
%   t is hours from day-1 00:00. Same formula as latent_pv_power in Python.
    p = inputParser;
    addParameter(p, 'peak_kw', 5);
    addParameter(p, 'cloud_center', 37);
    addParameter(p, 'cloud_width', 1.15);
    addParameter(p, 'cloud_depth', 0.70);
    parse(p, varargin{:});
    o = p.Results;
    t = t(:);
    if isempty(t) || any(~isfinite(t))
        error('latent_pv_power:t', 't must be non-empty and finite');
    end
    if ~(isfinite(o.peak_kw) && o.peak_kw > 0)
        error('latent_pv_power:peak', 'peak_kw must be finite and > 0');
    end
    if ~(isfinite(o.cloud_center) && isfinite(o.cloud_width) && o.cloud_width > 0)
        error('latent_pv_power:cloud', 'cloud_center must be finite and cloud_width > 0');
    end
    if ~(isfinite(o.cloud_depth) && o.cloud_depth >= 0 && o.cloud_depth <= 1)
        error('latent_pv_power:depth', 'cloud_depth must be in [0, 1]');
    end
    hour = mod(t, 24);
    daylight = hour >= 6 & hour <= 18;
    clearSky = zeros(size(t));
    fraction = (hour(daylight) - 6) / 12;
    clearSky(daylight) = o.peak_kw * sin(pi * fraction) .^ 1.5;
    dip = exp(-0.5 * ((t - o.cloud_center) / o.cloud_width) .^ 2);
    power = clearSky .* (1 - o.cloud_depth * dip);
end
