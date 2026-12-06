function r = shap_plot_helper(csvPath, varargin)
%SHAP_PLOT_HELPER Train a boosted tree, compute Shapley values, draw 3 figures.
%   r = shap_plot_helper(csvPath, 'labels_csv', '', 'output_dir', '', 'method', 'auto', ...
%       'n_background', 30, 'n_explain', 200, 'sample_index', 1, 'feature', '', ...
%       'seed', 2026, 'use_zh', true, 'show', false)
%   CSV: header row, feature columns, last column y.  Needs Statistics and
%   Machine Learning Toolbox (fitrensemble).  Shapley values are interventional
%   against a background sample, computed by exact subset enumeration
%   (d <= 10) or permutation sampling ('perm'); 'auto' picks by d.  They sum to
%   f(x) - base exactly.  sample_index is 1-based here (Python: 0-based).
    p = inputParser;
    addParameter(p, 'labels_csv', '');
    addParameter(p, 'output_dir', '');
    addParameter(p, 'method', 'auto');
    addParameter(p, 'n_background', 30);
    addParameter(p, 'n_explain', 200);
    addParameter(p, 'sample_index', 1);
    addParameter(p, 'feature', '');
    addParameter(p, 'seed', 2026);
    addParameter(p, 'use_zh', true);
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    o = p.Results;

    T = readtable(csvPath, 'VariableNamingRule', 'preserve');
    names = T.Properties.VariableNames(1:end-1);
    A = table2array(T);
    if ~all(isfinite(A(:))), error('shap_plot_helper:badData', 'table contains NaN/Inf'); end
    X = A(:, 1:end-1);  y = A(:, end);
    d = numel(names);
    rng(o.seed);
    mdl = fitrensemble(X, y, 'Method', 'LSBoost', 'NumLearningCycles', 150, ...
        'LearnRate', 0.1, 'Learners', templateTree('MaxNumSplits', 7));
    f = @(Z) predict(mdl, Z);

    bg = X(randperm(size(X, 1), min(o.n_background, size(X, 1))), :);
    Xe = X(randperm(size(X, 1), min(o.n_explain, size(X, 1))), :);
    if o.sample_index < 1 || o.sample_index > size(Xe, 1)
        error('shap_plot_helper:badIndex', 'sample_index out of range');
    end
    method = o.method;
    if strcmp(method, 'auto')
        if d <= 10, method = 'exact'; else, method = 'perm'; end
    end
    base = mean(f(bg));
    if strcmp(method, 'exact')
        phi = local_exact(f, Xe, bg);
    elseif strcmp(method, 'perm')
        phi = local_perm(f, Xe, bg, 200);
    else
        error('shap_plot_helper:badMethod', 'unknown method %s', method);
    end
    pred = f(Xe);
    importance = mean(abs(phi), 1);
    [~, top] = max(importance);

    labels = names;
    useZh = o.use_zh && ~isempty(o.labels_csv) && local_has_cjk();
    if useZh
        L = readtable(o.labels_csv, 'VariableNamingRule', 'preserve', 'Encoding', 'UTF-8');
        for i = 1:d
            k = find(strcmp(L.name, names{i}), 1);
            if ~isempty(k), labels{i} = L.label_zh{k}; end
        end
    end
    if isempty(o.feature), j = top; else, j = find(strcmp(names, o.feature), 1); end
    cc = -inf(1, d);
    for c = 1:d
        if c ~= j && std(Xe(:, c)) > 0 && std(phi(:, j)) > 0
            q = corrcoef(Xe(:, c), phi(:, j));  cc(c) = abs(q(1, 2));
        end
    end
    [~, k] = max(cc);  if all(isinf(cc)), k = j; end

    figs = struct('beeswarm', '', 'dependence', '', 'waterfall', '');
    if ~isempty(o.output_dir)
        if ~exist(o.output_dir, 'dir'), mkdir(o.output_dir); end
        vis = 'off';  if o.show, vis = 'on'; end
        if useZh
            tt = {'特征影响分布（蜂群图）', '依赖图', '单样本瀑布图', 'SHAP 值（对出力的贡献）', '模型输出'};
            set(groot, 'defaultAxesFontName', 'Microsoft YaHei');
        else
            tt = {'SHAP beeswarm', 'Dependence', 'Waterfall', 'SHAP value', 'model output'};
        end
        % beeswarm
        fg = figure('Visible', vis);  ax = axes(fg);  hold(ax, 'on');
        [~, order] = sort(importance, 'ascend');
        for rr = 1:d
            jj = order(rr);
            v = Xe(:, jj);  rngv = max(v) - min(v);
            if rngv == 0, c = zeros(size(v)); else, c = (v - min(v)) / rngv; end
            scatter(ax, phi(:, jj), rr + 0.6 * (rand(size(v)) - 0.5), 8, c, 'filled');
        end
        colormap(ax, 'jet');  colorbar(ax);
        set(ax, 'YTick', 1:d, 'YTickLabel', labels(order));
        xline(ax, 0, '-', 'Color', [0.5 0.5 0.5]);
        xlabel(ax, tt{4});  title(ax, tt{1});
        figs.beeswarm = fullfile(o.output_dir, 'shap_beeswarm_matlab.png');
        saveas(fg, figs.beeswarm);  if ~o.show, close(fg); end
        % dependence
        fg = figure('Visible', vis);  ax = axes(fg);
        scatter(ax, Xe(:, j), phi(:, j), 10, Xe(:, k), 'filled');
        colorbar(ax);  yline(ax, 0, '-', 'Color', [0.5 0.5 0.5]);
        xlabel(ax, labels{j});  ylabel(ax, ['SHAP: ' labels{j}]);
        title(ax, [tt{2} ': ' labels{j}]);
        figs.dependence = fullfile(o.output_dir, 'shap_dependence_matlab.png');
        saveas(fg, figs.dependence);  if ~o.show, close(fg); end
        % waterfall
        fg = figure('Visible', vis);  ax = axes(fg);  hold(ax, 'on');
        pr = phi(o.sample_index, :);  xr = Xe(o.sample_index, :);
        [~, wo] = sort(abs(pr), 'ascend');
        left = base;  ylab = cell(1, d);
        for rr = 1:d
            jj = wo(rr);
            col = [0.84 0.15 0.16];  if pr(jj) < 0, col = [0.12 0.47 0.71]; end
            barh(ax, rr, pr(jj), 'BaseValue', left, 'FaceColor', col);
            left = left + pr(jj);
            ylab{rr} = sprintf('%s = %.3g', labels{jj}, xr(jj));
        end
        set(ax, 'YTick', 1:d, 'YTickLabel', ylab);
        xline(ax, base, '--', 'Color', [0.5 0.5 0.5]);  xline(ax, left, '-k');
        xlabel(ax, tt{5});
        title(ax, sprintf('%s (#%d): %.2f -> %.2f', tt{3}, o.sample_index, base, left));
        figs.waterfall = fullfile(o.output_dir, 'shap_waterfall_matlab.png');
        saveas(fg, figs.waterfall);  if ~o.show, close(fg); end
    end

    r = struct('names', {names}, 'phi', phi, 'base', base, 'pred', pred, ...
        'importance', importance, 'top_feature', names{top}, ...
        'model_name', 'fitrensemble-LSBoost', 'method', method, ...
        'max_efficiency_err', max(abs(base + sum(phi, 2) - pred)), ...
        'zh_font', useZh, 'figures', figs);
end

function tf = local_has_cjk()
    tf = ispc || ismac || any(ismember({'Noto Sans CJK SC', 'WenQuanYi Micro Hei', 'SimHei'}, listfonts));
end

function M = local_mixed(X, B, mask)
% rows ordered sample-major: for sample i, all background rows
    n = size(X, 1);  nb = size(B, 1);
    M = repmat(B, n, 1);
    xi = repelem(X, nb, 1);
    M(:, mask) = xi(:, mask);
end

function v = local_value(f, X, B, mask)
    n = size(X, 1);  nb = size(B, 1);
    v = mean(reshape(f(local_mixed(X, B, mask)), nb, n), 1)';
end

function phi = local_exact(f, X, B)
    [n, d] = size(X);
    V = zeros(n, 2^d);                 % column index = bitmask + 1
    for s = 0:2^d-1
        mask = logical(bitget(s, 1:d));
        V(:, s + 1) = local_value(f, X, B, mask);
    end
    phi = zeros(n, d);
    for i = 1:d
        for s = 0:2^d-1
            if bitget(s, i), continue; end
            k = sum(bitget(s, 1:d));
            w = factorial(k) * factorial(d - k - 1) / factorial(d);
            t = s + 2^(i-1);
            phi(:, i) = phi(:, i) + w * (V(:, t + 1) - V(:, s + 1));
        end
    end
end

function phi = local_perm(f, X, B, nPerm)
    [n, d] = size(X);
    phi = zeros(n, d);
    for t = 1:nPerm
        order = randperm(d);
        mask = false(1, d);
        prev = local_value(f, X, B, mask);
        for i = order
            mask(i) = true;
            cur = local_value(f, X, B, mask);
            phi(:, i) = phi(:, i) + (cur - prev);
            prev = cur;
        end
    end
    phi = phi / nPerm;
end
