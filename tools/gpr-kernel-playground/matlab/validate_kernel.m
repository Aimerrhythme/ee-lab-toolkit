function kernel = validate_kernel(kernel)
%VALIDATE_KERNEL Check an additive kernel struct array and lowercase names.
    if isempty(kernel) || ~isstruct(kernel)
        error('validate_kernel:empty', 'kernel must be a non-empty struct array');
    end
    required = {'name', 'length_scale', 'variance', 'period', 'periodic_length_scale'};
    for c = 1:numel(kernel)
        for f = 1:numel(required)
            if ~isfield(kernel, required{f})
                error('validate_kernel:fields', 'kernel.%s is required', required{f});
            end
        end
        name = lower(strtrim(kernel(c).name));
        kernel(c).name = name;
        variance = kernel(c).variance;
        if ~(isfinite(variance) && variance >= 0)
            error('validate_kernel:variance', 'variance must be finite and >= 0');
        end
        if strcmp(name, 'white')
            continue;
        end
        lengthScale = kernel(c).length_scale;
        if ~(isfinite(lengthScale) && lengthScale > 0)
            error('validate_kernel:length_scale', 'length_scale must be finite and > 0');
        end
        if strcmp(name, 'rbf')
            continue;
        end
        period = kernel(c).period;
        if ~(isfinite(period) && period > 0)
            error('validate_kernel:period', 'period must be finite and > 0');
        end
        if strcmp(name, 'periodic')
            continue;
        end
        if ~strcmp(name, 'rbf*periodic')
            error('validate_kernel:name', 'unknown kernel component: %s', name);
        end
        periodicLengthScale = kernel(c).periodic_length_scale;
        if ~(isfinite(periodicLengthScale) && periodicLengthScale > 0)
            error('validate_kernel:periodic_length_scale', ...
                'periodic_length_scale must be finite and > 0');
        end
    end
end
