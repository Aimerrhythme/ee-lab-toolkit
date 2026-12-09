function render_kernel_figure(t, y, yTrue, split, rows, varargin)
%RENDER_KERNEL_FIGURE 3x2 panels of posterior mean and 95% band.
    p = inputParser;
    addParameter(p, 'output_png', '');
    addParameter(p, 'gap', [10 14]);
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    o = p.Results;
    t = t(:);
    y = y(:);
    yTrue = yTrue(:);
    if isstring(split)
        split = cellstr(split);
    elseif ischar(split)
        split = cellstr(split);
    end
    split = strtrim(split(:));
    if numel(t) ~= numel(y) || numel(t) ~= numel(yTrue) || numel(t) ~= numel(split)
        error('render_kernel_figure:size', 't, y, y_true and split must have the same length');
    end
    if numel(rows) > 6
        error('render_kernel_figure:panels', 'the figure has 6 panels');
    end
    train = strcmp(split, 'train');
    test = strcmp(split, 'test');
    titles = containers.Map( ...
        {'rbf_l1', 'rbf_l3', 'rbf_l10', 'periodic', 'local_per', 'white'}, ...
        {'RBF, length scale 1 h', 'RBF, length scale 3 h', 'RBF, length scale 10 h', ...
         'Periodic, period 24 h, ls 1.2', 'RBF x periodic, envelope 18 h', 'White noise only'});
    lo = min([min(y), min(yTrue)]);
    hi = max([max(y), max(yTrue)]);
    for i = 1:numel(rows)
        lo = min(lo, min(rows(i).lower));
        hi = max(hi, max(rows(i).upper));
    end
    span = hi - lo;
    if span <= 0
        span = 1;
    end
    pad = 0.08 * span;
    yLimits = [lo - pad, hi + pad];
    if o.show
        visible = 'on';
    else
        visible = 'off';
    end
    fig = figure('Visible', visible, 'Position', [80 80 1160 840]);
    for i = 1:numel(rows)
        ax = subplot(3, 2, i);
        hold(ax, 'on');
        gap = o.gap(:)';
        patch(ax, [gap(1) gap(2) gap(2) gap(1)], ...
            [yLimits(1) yLimits(1) yLimits(2) yLimits(2)], [0.957 0.635 0.380], ...
            'FaceAlpha', 0.18, 'EdgeColor', 'none');
        plot(ax, [24 24], yLimits, '--', 'Color', [0.53 0.53 0.53], 'LineWidth', 0.8);
        plot(ax, t, yTrue, 'Color', [0.60 0.60 0.60], 'LineWidth', 1.0);
        tp = rows(i).t_pred(:);
        fill(ax, [tp; flipud(tp)], [rows(i).lower(:); flipud(rows(i).upper(:))], ...
            [0.122 0.467 0.706], 'FaceAlpha', 0.22, 'EdgeColor', 'none');
        plot(ax, tp, rows(i).mean, 'Color', [0.122 0.467 0.706], 'LineWidth', 1.6);
        plot(ax, t(train), y(train), 'o', 'MarkerSize', 2.4, ...
            'MarkerFaceColor', [0.13 0.13 0.13], 'MarkerEdgeColor', [0.13 0.13 0.13]);
        plot(ax, t(test), y(test), 'o', 'MarkerSize', 3.2, ...
            'MarkerFaceColor', [0.839 0.153 0.157], 'MarkerEdgeColor', 'none');
        if isKey(titles, rows(i).label)
            heading = titles(rows(i).label);
        else
            heading = rows(i).label;
        end
        title(ax, sprintf('%s\nLML %.1f   test RMSE %.3f   cover %.0f%%', ...
            heading, rows(i).lml, rows(i).test_rmse, 100 * rows(i).coverage_95), ...
            'FontSize', 9);
        grid(ax, 'on');
        xlim(ax, [t(1) - 0.4, t(end) + 0.4]);
        ylim(ax, yLimits);
        if i > 4
            xlabel(ax, 'hour from day-1 00:00');
        end
        if mod(i, 2) == 1
            ylabel(ax, 'power (kW)');
        end
        hold(ax, 'off');
    end
    annotation(fig, 'textbox', [0.18 0.955 0.64 0.04], 'String', ...
        'Kernel = prior: synthetic two-day PV power', 'EdgeColor', 'none', ...
        'HorizontalAlignment', 'center', 'FontSize', 12, 'FontWeight', 'bold');
    if ~isempty(o.output_png)
        folder = fileparts(o.output_png);
        if ~isempty(folder) && ~exist(folder, 'dir')
            mkdir(folder);
        end
        print(fig, o.output_png, '-dpng', '-r120');
    end
    if ~o.show
        close(fig);
    end
end
