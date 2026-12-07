function fig = render_tuning_figure(curves, searches, varargin)
%RENDER_TUNING_FIGURE Step responses and the running-best objective trace.
%   FIG = RENDER_TUNING_FIGURE(CURVES, SEARCHES, 'criterion', 'itae', ...
%       'output_png', 'tune.png', 'show', false)
%   CURVES is a struct array with time, y, setpoint, stable, name, kp, ki, kd.
%   SEARCHES is a struct array with method, backend, best_so_far.
%   Labels are English. Base MATLAB; the PNG uses exportgraphics.

    parser = inputParser;
    parser.FunctionName = 'render_tuning_figure';
    parser.CaseSensitive = false;
    parser.PartialMatching = false;
    parser.addParameter('criterion', 'itae', @is_text_scalar);
    parser.addParameter('output_png', '', @is_text_scalar);
    parser.addParameter('show', false, @(x) islogical(x) || (isnumeric(x) && isscalar(x)));
    parser.parse(varargin{:});
    opt = parser.Results;

    if isempty(curves)
        error('render_tuning_figure:BadOption', 'curves must contain at least one response');
    end
    criterion = char(strtrim(string(opt.criterion)));
    outputPng = char(strtrim(string(opt.output_png)));
    showFig = logical(opt.show);
    if showFig
        visible = 'on';
    else
        visible = 'off';
    end
    fig = figure('Visible', visible, 'Color', 'w', 'Position', [100 100 980 680], ...
        'Name', 'pid-step-metrics-objective', 'NumberTitle', 'off');
    layout = tiledlayout(fig, 2, 1, 'TileSpacing', 'compact', 'Padding', 'compact');
    axY = nexttile(layout);
    axJ = nexttile(layout);
    hold(axY, 'on');
    hold(axJ, 'on');

    for index = 1:numel(curves)
        curve = curves(index);
        color = curve_color(curve.name, index);
        label = sprintf('%s  Kp=%.3g, Ki=%.3g, Kd=%.3g', ...
            char(curve.name), curve.kp, curve.ki, curve.kd);
        yPlot = curve.y(:);
        yPlot(~isfinite(yPlot)) = NaN;
        plot(axY, curve.time(:), yPlot, 'Color', color, 'LineWidth', 1.8, ...
            'DisplayName', label);
    end
    setpoint = curves(1).setpoint;
    plot(axY, [curves(1).time(1), curves(1).time(end)], [setpoint, setpoint], ':', ...
        'Color', [0.4 0.4 0.4], 'LineWidth', 1.1, 'DisplayName', 'Setpoint');
    focus_ylim(axY, curves, setpoint);
    title(axY, sprintf('PID step response (%s objective)', criterion), 'Interpreter', 'none');
    xlabel(axY, 'Time (s)');
    ylabel(axY, 'Output y');
    grid(axY, 'on');
    axY.GridColor = [0.82 0.82 0.82];
    axY.GridAlpha = 0.35;
    box(axY, 'on');
    legend(axY, 'Location', 'best', 'Interpreter', 'none');
    set(axY, 'FontSize', 11);

    for index = 1:numel(searches)
        search = searches(index);
        color = curve_color(search.method, index);
        evals = (1:numel(search.best_so_far)).';
        plot(axJ, evals, search.best_so_far(:), 'Color', color, 'LineWidth', 1.8, ...
            'Marker', 'o', 'MarkerSize', 3.5, 'DisplayName', search_label(search));
    end
    title(axJ, 'Best objective so far', 'Interpreter', 'none');
    xlabel(axJ, 'Evaluation');
    ylabel(axJ, 'Best cost so far');
    grid(axJ, 'on');
    axJ.GridColor = [0.82 0.82 0.82];
    axJ.GridAlpha = 0.35;
    box(axJ, 'on');
    if ~isempty(searches)
        legend(axJ, 'Location', 'best', 'Interpreter', 'none');
    end
    set(axJ, 'FontSize', 11);
    drawnow;

    if ~isempty(outputPng)
        folder = fileparts(outputPng);
        if ~isempty(folder) && ~exist(folder, 'dir')
            mkdir(folder);
        end
        exportgraphics(fig, outputPng, 'Resolution', 150);
    end
    if ~showFig
        close(fig);
        fig = [];
    end
end

function label = search_label(search)
    if strcmp(search.method, 'grid')
        label = 'grid search';
    elseif strcmp(search.method, 'bayes') && strcmp(search.backend, 'builtin')
        label = 'Bayesian EI';
    elseif strcmp(search.method, 'bayes')
        label = sprintf('Bayesian EI (%s)', char(search.backend));
    else
        label = char(search.method);
    end
end

function color = curve_color(name, index)
    key = lower(strtrim(char(string(name))));
    palette = [
        31, 78, 121
        192, 57, 43
        61, 122, 106
        230, 126, 34
        108, 52, 131
    ] / 255;
    switch key
        case 'baseline'
            color = palette(1, :);
        case 'grid'
            color = palette(2, :);
        case 'bayes'
            color = palette(3, :);
        case 'local'
            color = palette(4, :);
        otherwise
            color = palette(mod(index - 1, size(palette, 1)) + 1, :);
    end
end

function focus_ylim(ax, curves, reference)
    kept = [];
    for index = 1:numel(curves)
        column = curves(index).y(:);
        if curves(index).stable && all(isfinite(column))
            kept = [kept; column]; %#ok<AGROW>
        end
    end
    if isempty(kept)
        return
    end
    low = min(kept);
    high = max(kept);
    low = min([low, 0, reference]);
    high = max([high, 0, reference]);
    span = max(high - low, 0.5);
    ylim(ax, [low - 0.08 * span, high + 0.18 * span]);
end

function ok = is_text_scalar(value)
    if ischar(value)
        ok = isempty(value) || isrow(value);
        return
    end
    ok = isstring(value) && isscalar(value);
end
