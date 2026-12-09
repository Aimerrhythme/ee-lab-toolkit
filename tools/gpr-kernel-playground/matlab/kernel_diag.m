function d = kernel_diag(x, kernel, includeWhite)
%KERNEL_DIAG Diagonal of k(x, x). includeWhite=false drops additive white noise.
    if nargin < 3
        includeWhite = true;
    end
    x = x(:);
    if isempty(x) || any(~isfinite(x))
        error('kernel_diag:input', 'x must be non-empty and finite');
    end
    kernel = validate_kernel(kernel);
    d = zeros(numel(x), 1);
    for c = 1:numel(kernel)
        if strcmp(kernel(c).name, 'white')
            if includeWhite
                d = d + kernel(c).variance;
            end
        else
            d = d + kernel(c).variance;
        end
    end
end
