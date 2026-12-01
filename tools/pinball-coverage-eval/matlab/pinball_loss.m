function L = pinball_loss(y, q, tau)
%PINBALL_LOSS Mean pinball loss of quantile forecast q at level tau (0<tau<1).
    if ~(tau > 0 && tau < 1)
        error('pinball_loss:tau', 'tau must be in (0, 1)');
    end
    y = y(:); q = q(:);
    if isempty(y) || numel(y) ~= numel(q)
        error('pinball_loss:size', 'y and q must be non-empty and the same size');
    end
    d = y - q;
    L = mean(max(tau * d, (tau - 1) * d));
end
