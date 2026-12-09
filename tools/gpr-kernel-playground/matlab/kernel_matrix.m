function K = kernel_matrix(x1, x2, kernel)
%KERNEL_MATRIX Covariance k(x1, x2) for an additive kernel.
%   K = kernel_matrix(x1, [], kernel) is the Gram matrix. White noise is
%   included on that diagonal only. Passing x2, even a copy of x1, returns
%   the cross-covariance, and white noise stays zero (scikit-learn WhiteKernel).
    x1 = x1(:);
    if nargin < 2 || isempty(x2)
        onGram = true;
        x2 = x1;
    else
        onGram = false;
        x2 = x2(:);
    end
    if isempty(x1) || any(~isfinite(x1)) || any(~isfinite(x2))
        error('kernel_matrix:input', 'x1 and x2 must be non-empty and finite');
    end
    kernel = validate_kernel(kernel);
    K = zeros(numel(x1), numel(x2));
    for c = 1:numel(kernel)
        K = K + component_cov(x1, x2, kernel(c), onGram);
    end
end

function K = component_cov(x1, x2, comp, onGram)
    n1 = numel(x1);
    n2 = numel(x2);
    if strcmp(comp.name, 'white')
        if onGram
            K = comp.variance * eye(n1);
        else
            K = zeros(n1, n2);
        end
        return;
    end
    distance = abs(x1 - x2');
    if strcmp(comp.name, 'rbf')
        scale = distance / comp.length_scale;
        K = comp.variance * exp(-0.5 * scale .* scale);
        return;
    end
    sine = sin(pi * distance / comp.period);
    if strcmp(comp.name, 'periodic')
        K = comp.variance * exp(-2 * (sine .* sine) / (comp.length_scale ^ 2));
        return;
    end
    radial = exp(-0.5 * (distance / comp.length_scale) .^ 2);
    periodic = exp(-2 * (sine .* sine) / (comp.periodic_length_scale ^ 2));
    K = comp.variance * radial .* periodic;
end
