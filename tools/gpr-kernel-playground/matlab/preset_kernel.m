function kernel = preset_kernel(kind, varargin)
%PRESET_KERNEL Build an additive kernel (RBF, periodic, product, white).
%   Signal kinds gain a white component when noise_variance > 0.
%   kind 'white' uses variance as its only white-noise variance.
%   Variances are in the regression space (normalized y when normalize_y is true).
    p = inputParser;
    addParameter(p, 'length_scale', 3);
    addParameter(p, 'variance', 1);
    addParameter(p, 'noise_variance', 0.01);
    addParameter(p, 'period', 24);
    addParameter(p, 'periodic_length_scale', 1);
    parse(p, varargin{:});
    o = p.Results;
    kind = lower(strrep(strtrim(kind), ' ', ''));
    aliases = {'rbf+white', 'rbf'; 'periodic+white', 'periodic'; ...
        'locally_periodic', 'rbf*periodic'; 'local_periodic', 'rbf*periodic'; ...
        'rbf*periodic+white', 'rbf*periodic'};
    for i = 1:size(aliases, 1)
        if strcmp(kind, aliases{i, 1})
            kind = aliases{i, 2};
        end
    end
    if ~(isfinite(o.variance) && o.variance >= 0 && isfinite(o.noise_variance) && o.noise_variance >= 0)
        error('preset_kernel:variance', 'variance and noise_variance must be finite and >= 0');
    end
    kernel = struct('name', {}, 'length_scale', {}, 'variance', {}, ...
        'period', {}, 'periodic_length_scale', {});
    if strcmp(kind, 'rbf')
        kernel(1) = component('rbf', o.length_scale, o.variance, nan, nan);
    elseif strcmp(kind, 'periodic')
        kernel(1) = component('periodic', o.length_scale, o.variance, o.period, nan);
    elseif strcmp(kind, 'rbf*periodic')
        kernel(1) = component('rbf*periodic', o.length_scale, o.variance, o.period, o.periodic_length_scale);
    elseif strcmp(kind, 'white')
        kernel(1) = component('white', nan, o.variance, nan, nan);
    else
        error('preset_kernel:kind', 'unknown kernel kind: %s', kind);
    end
    if ~strcmp(kind, 'white') && o.noise_variance > 0
        kernel(end + 1) = component('white', nan, o.noise_variance, nan, nan); %#ok<AGROW>
    end
    kernel = validate_kernel(kernel);
end

function s = component(name, lengthScale, variance, period, periodicLengthScale)
    s = struct('name', name, 'length_scale', lengthScale, 'variance', variance, ...
        'period', period, 'periodic_length_scale', periodicLengthScale);
end
