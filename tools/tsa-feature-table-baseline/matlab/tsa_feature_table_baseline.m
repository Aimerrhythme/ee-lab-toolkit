function result = tsa_feature_table_baseline(csvPath, varargin)
%TSA_FEATURE_TABLE_BASELINE Transient-stability feature table baselines.
%   result = tsa_feature_table_baseline(csvPath, 'label_col', 'unstable', ...
%       'test_frac', 0.3, 'class_weight', 'balanced', 'l2', 1, ...
%       'max_depth', 3, 'min_leaf', 5, 'threshold', 0.5)
%   Positive class = unstable (1). A miss is unstable predicted as stable.
%   Deterministic stratified split, z-score with train statistics, majority
%   baseline, weighted L2 logistic regression (Newton) and a CART tree (Gini).
%   Same algorithms and tie rules as python/tsa_feature_table_baseline.py.
%   Base MATLAB / Octave, no Statistics Toolbox.
    p = inputParser;
    addParameter(p, 'label_col', 'unstable');
    addParameter(p, 'id_col', 'sample_id');
    addParameter(p, 'features', {});
    addParameter(p, 'test_frac', 0.3);
    addParameter(p, 'class_weight', 'balanced');
    addParameter(p, 'l2', 1);
    addParameter(p, 'max_depth', 3);
    addParameter(p, 'min_leaf', 5);
    addParameter(p, 'threshold', 0.5);
    addParameter(p, 'output_csv', '');
    addParameter(p, 'output_png', '');
    addParameter(p, 'show', false);
    parse(p, varargin{:});
    o = p.Results;
    if ~(o.threshold > 0 && o.threshold < 1)
        error('tsa_feature_table_baseline:threshold', 'threshold must be in (0, 1)');
    end
    cw = lower(char(o.class_weight));
    if ~any(strcmp(cw, {'balanced', 'none'}))
        error('tsa_feature_table_baseline:class_weight', 'class_weight must be balanced or none');
    end
    if o.l2 < 0
        error('tsa_feature_table_baseline:l2', 'l2 must be >= 0');
    end
    if o.max_depth < 0 || o.min_leaf < 1
        error('tsa_feature_table_baseline:tree', 'max_depth must be >= 0 and min_leaf >= 1');
    end
    data = local_load(csvPath, o.label_col, o.id_col, o.features);
    X = data.X; y = data.y; names = data.names;
    [tr, te] = local_split(y, o.test_frac);
    mu = mean(X(tr, :), 1);
    sd = std(X(tr, :), 1, 1);
    sd(sd <= 0) = 1;
    Ztr = (X(tr, :) - mu) ./ sd;
    Zte = (X(te, :) - mu) ./ sd;
    w = local_weights(y(tr), cw);

    [b0, beta, nIter] = local_fit_logistic(Ztr, y(tr), w, o.l2);
    pLr = local_sigmoid(b0 + Zte * beta);
    tree = local_fit_tree(X(tr, :), y(tr), w, round(o.max_depth), round(o.min_leaf));
    pTree = local_predict_tree(X(te, :), tree);
    majority = double(mean(y(tr)) > 0.5);
    yt = y(te);
    table = [local_metrics(yt, majority * ones(size(yt)), 'majority', NaN), ...
             local_metrics(yt, double(pLr >= o.threshold), 'logistic', o.threshold), ...
             local_metrics(yt, double(pTree >= o.threshold), 'tree', o.threshold)];
    ts = 0.1:0.1:0.9;
    scan = local_metrics(yt, double(pLr >= ts(1)), 'logistic', ts(1));
    for k = 2:numel(ts)
        scan(k) = local_metrics(yt, double(pLr >= ts(k)), 'logistic', ts(k));
    end

    result = struct();
    result.n = numel(y);
    result.feature_names = names;
    result.label_col = o.label_col;
    result.balance = struct('all', local_balance(y), 'train', local_balance(y(tr)), 'test', local_balance(yt));
    result.train_idx = tr;
    result.test_idx = te;
    result.test_ids = data.ids(te);
    result.mu = mu;
    result.sd = sd;
    result.class_weight = cw;
    result.threshold = o.threshold;
    result.logistic = struct('b0', b0, 'beta', beta, 'n_iter', nIter, 'l2', o.l2, 'p_test', pLr);
    result.tree = tree;
    result.tree_rules = local_rules(tree, names);
    result.p_tree = pTree;
    result.majority_class = majority;
    result.table = table;
    result.threshold_scan = scan;
    result.summary = local_summary(result);
    if ~isempty(o.output_csv)
        local_write_csv(o.output_csv, table);
    end
    if ~isempty(o.output_png) || o.show
        local_plot(result, o.output_png, o.show);
    end
end

function data = local_load(csvPath, labelCol, idCol, features)
    fid = fopen(csvPath, 'r');
    if fid < 0
        error('tsa_feature_table_baseline:io', 'cannot open %s', csvPath);
    end
    header = fgetl(fid);
    if ~ischar(header)
        fclose(fid);
        error('tsa_feature_table_baseline:columns', 'empty CSV');
    end
    if ~isempty(header) && double(header(1)) == 65279
        header = header(2:end);
    end
    hdr = strtrim(strsplit(strtrim(header), ','));
    raw = textscan(fid, repmat('%f', 1, numel(hdr)), 'Delimiter', ',', 'CollectOutput', true, 'EmptyValue', NaN);
    fclose(fid);
    m = raw{1};
    m = m(~all(isnan(m), 2), :);
    iY = find(strcmp(hdr, labelCol), 1);
    if isempty(iY)
        error('tsa_feature_table_baseline:columns', 'missing column %s', labelCol);
    end
    if isempty(features)
        features = hdr(~strcmp(hdr, labelCol) & ~strcmp(hdr, idCol));
    end
    if ischar(features)
        features = {features};
    end
    cols = zeros(1, numel(features));
    for k = 1:numel(features)
        c = find(strcmp(hdr, features{k}), 1);
        if isempty(c)
            error('tsa_feature_table_baseline:columns', 'missing column %s', features{k});
        end
        cols(k) = c;
    end
    if isempty(cols)
        error('tsa_feature_table_baseline:columns', 'no feature columns');
    end
    if size(m, 1) < 10
        error('tsa_feature_table_baseline:rows', 'need at least 10 rows');
    end
    X = m(:, cols);
    y = m(:, iY);
    if any(~isfinite(X(:))) || any(~isfinite(y))
        error('tsa_feature_table_baseline:values', 'CSV contains non-finite values');
    end
    if any(y ~= 0 & y ~= 1)
        error('tsa_feature_table_baseline:label', '%s must be 0 (stable) or 1 (unstable)', labelCol);
    end
    if all(y == y(1))
        error('tsa_feature_table_baseline:label', 'label column has only one class');
    end
    iId = find(strcmp(hdr, idCol), 1);
    if isempty(iId)
        ids = (1:size(m, 1))';
    else
        ids = m(:, iId);
    end
    data = struct('names', {features}, 'X', X, 'y', y, 'ids', ids);
end

function [tr, te] = local_split(y, testFrac)
    if ~(testFrac > 0 && testFrac < 1)
        error('tsa_feature_table_baseline:split', 'test_frac must be in (0, 1)');
    end
    isTest = false(size(y));
    for c = 0:1
        members = find(y == c);
        j = (0:numel(members) - 1)';
        isTest(members) = floor((j + 1) * testFrac + 1e-9) > floor(j * testFrac + 1e-9);
    end
    tr = find(~isTest);
    te = find(isTest);
    if numel(unique(y(tr))) < 2 || numel(unique(y(te))) < 2
        error('tsa_feature_table_baseline:split', 'a split lacks a class; adjust test_frac');
    end
end

function w = local_weights(y, cw)
    if strcmp(cw, 'none')
        w = ones(size(y));
        return;
    end
    n1 = sum(y == 1);
    n0 = numel(y) - n1;
    w = numel(y) / (2 * n0) * ones(size(y));
    w(y == 1) = numel(y) / (2 * n1);
end

function p = local_sigmoid(z)
    p = 1 ./ (1 + exp(-min(max(z, -35), 35)));
end

function [b0, beta, it] = local_fit_logistic(Z, y, w, l2)
    [n, d] = size(Z);
    A = [ones(n, 1), Z];
    theta = zeros(d + 1, 1);
    pen = l2 * ones(d + 1, 1);
    pen(1) = 0;
    it = 0;
    for it = 1:100
        pr = local_sigmoid(A * theta);
        g = A' * (w .* (pr - y)) + pen .* theta;
        H = A' * (A .* (w .* pr .* (1 - pr))) + diag(pen) + 1e-9 * eye(d + 1);
        step = H \ g;
        theta = theta - step;
        if max(abs(step)) < 1e-10
            break;
        end
    end
    b0 = theta(1);
    beta = theta(2:end);
end

function g = local_gini(w0, w1)
    t = w0 + w1;
    if t <= 0
        g = 0;
    else
        q = w1 / t;
        g = 2 * q * (1 - q);
    end
end

function tree = local_fit_tree(X, y, w, maxDepth, minLeaf)
    tree = struct('feature', [], 'threshold', [], 'left', [], 'right', [], 'p_unstable', [], 'n', []);
    tree = local_grow(tree, X, y, w, (1:numel(y))', 0, maxDepth, minLeaf);
end

function [tree, node] = local_grow(tree, X, y, w, rows, depth, maxDepth, minLeaf)
    w1 = sum(w(rows(y(rows) == 1)));
    w0 = sum(w(rows(y(rows) == 0)));
    node = numel(tree.feature) + 1;
    tree.feature(node) = 0;            % 0 = leaf, otherwise 1-based feature index
    tree.threshold(node) = 0;
    tree.left(node) = 0;
    tree.right(node) = 0;
    tree.p_unstable(node) = w1 / (w0 + w1);
    tree.n(node) = numel(rows);
    parent = local_gini(w0, w1);
    if depth >= maxDepth || numel(rows) < 2 * minLeaf || parent == 0
        return;
    end
    bestGain = 1e-12; bestF = 0; bestT = 0; wt = w0 + w1;
    for f = 1:size(X, 2)
        [xs, ord] = sort(X(rows, f));
        r = rows(ord);
        c1 = cumsum(w(r) .* (y(r) == 1));
        c0 = cumsum(w(r) .* (y(r) == 0));
        for i = minLeaf:(numel(r) - minLeaf)
            if xs(i + 1) <= xs(i)
                continue;
            end
            l0 = c0(i); l1 = c1(i); r0 = w0 - l0; r1 = w1 - l1;
            child = ((l0 + l1) * local_gini(l0, l1) + (r0 + r1) * local_gini(r0, r1)) / wt;
            gain = parent - child;
            if gain > bestGain + 1e-12
                bestGain = gain; bestF = f; bestT = 0.5 * (xs(i) + xs(i + 1));
            end
        end
    end
    if bestF == 0
        return;
    end
    goLeft = X(rows, bestF) <= bestT;
    tree.feature(node) = bestF;
    tree.threshold(node) = bestT;
    [tree, l] = local_grow(tree, X, y, w, rows(goLeft), depth + 1, maxDepth, minLeaf);
    tree.left(node) = l;
    [tree, rr] = local_grow(tree, X, y, w, rows(~goLeft), depth + 1, maxDepth, minLeaf);
    tree.right(node) = rr;
end

function p = local_predict_tree(X, tree)
    p = zeros(size(X, 1), 1);
    for i = 1:size(X, 1)
        node = 1;
        while tree.feature(node) > 0
            if X(i, tree.feature(node)) <= tree.threshold(node)
                node = tree.left(node);
            else
                node = tree.right(node);
            end
        end
        p(i) = tree.p_unstable(node);
    end
end

function lines = local_rules(tree, names)
    lines = local_walk(tree, names, 1, 0, {});
end

function lines = local_walk(tree, names, node, depth, lines)
    pad = repmat(' ', 1, 2 * depth);
    f = tree.feature(node);
    if f == 0
        lines{end + 1} = sprintf('%sleaf n=%d p_unstable=%.3f', pad, tree.n(node), tree.p_unstable(node));
        return;
    end
    lines{end + 1} = sprintf('%s%s <= %s', pad, names{f}, local_g4(tree.threshold(node)));
    lines = local_walk(tree, names, tree.left(node), depth + 1, lines);
    lines{end + 1} = sprintf('%s%s > %s', pad, names{f}, local_g4(tree.threshold(node)));
    lines = local_walk(tree, names, tree.right(node), depth + 1, lines);
end

function s = local_g4(v)
    s = sprintf('%.4g', v);
    s = regexprep(s, 'e\+?(-?)0*(\d)', 'e$1$2');
end

function b = local_balance(y)
    nu = sum(y == 1);
    b = struct('n', numel(y), 'stable', numel(y) - nu, 'unstable', nu, 'unstable_ratio', nu / numel(y));
end

function v = local_div(a, b)
    if b == 0
        v = NaN;
    else
        v = a / b;
    end
end

function m = local_metrics(yt, yp, model, thr)
    tp = sum(yt == 1 & yp == 1); tn = sum(yt == 0 & yp == 0);
    fp = sum(yt == 0 & yp == 1); fn = sum(yt == 1 & yp == 0);
    rec = local_div(tp, tp + fn);
    spec = local_div(tn, tn + fp);
    m = struct('model', model, 'threshold', thr, 'tn', tn, 'fp', fp, 'fn', fn, 'tp', tp, ...
        'accuracy', local_div(tp + tn, tp + tn + fp + fn), ...
        'precision_unstable', local_div(tp, tp + fp), 'recall_unstable', rec, ...
        'miss_rate', local_div(fn, tp + fn), 'false_alarm_rate', local_div(fp, fp + tn), ...
        'balanced_accuracy', 0.5 * (rec + spec));
end

function s = local_f(v)
    if isnan(v)
        s = 'nan';
    else
        s = sprintf('%.4f', v);
    end
end

function line = local_row(m)
    line = sprintf('%s,%s,%d,%d,%d,%d,%s,%s,%s,%s,%s,%s', m.model, local_f(m.threshold), ...
        m.tn, m.fp, m.fn, m.tp, local_f(m.accuracy), local_f(m.precision_unstable), ...
        local_f(m.recall_unstable), local_f(m.miss_rate), local_f(m.false_alarm_rate), ...
        local_f(m.balanced_accuracy));
end

function h = local_header()
    h = 'model,threshold,tn,fp,fn,tp,accuracy,precision_unstable,recall_unstable,miss_rate,false_alarm_rate,balanced_accuracy';
end

function local_write_csv(path, table)
    d = fileparts(path);
    if ~isempty(d) && ~exist(d, 'dir')
        mkdir(d);
    end
    fid = fopen(path, 'w');
    fprintf(fid, '%s\n', local_header());
    for k = 1:numel(table)
        fprintf(fid, '%s\n', local_row(table(k)));
    end
    fclose(fid);
end

function s = local_summary(r)
    b = r.balance;
    [~, top] = max(abs(r.logistic.beta));
    lines = {sprintf('rows=%d features=%d unstable=%d (%.1f%%)', r.n, numel(r.feature_names), ...
                b.all.unstable, 100 * b.all.unstable_ratio), ...
             sprintf('train=%d (unstable %d) test=%d (unstable %d) class_weight=%s', b.train.n, ...
                b.train.unstable, b.test.n, b.test.unstable, r.class_weight), ...
             sprintf('logistic: newton_iter=%d top |coef| feature=%s', r.logistic.n_iter, r.feature_names{top}), ...
             sprintf('tree: nodes=%d root split=%s', numel(r.tree.feature), strtrim(r.tree_rules{1})), ...
             local_header()};
    for k = 1:numel(r.table)
        lines{end + 1} = local_row(r.table(k)); %#ok<AGROW>
    end
    parts = cell(1, numel(r.threshold_scan));
    for k = 1:numel(r.threshold_scan)
        q = r.threshold_scan(k);
        parts{k} = sprintf('%.1f:%.3f/%.3f', q.threshold, q.miss_rate, q.false_alarm_rate);
    end
    lines{end + 1} = ['logistic threshold scan (t: miss_rate / false_alarm_rate): ' strjoin(parts, '  ')];
    s = strjoin(lines, sprintf('\n'));
end

function local_plot(r, outPng, show)
    if show
        fig = figure('Position', [100 100 1000 800]);
    else
        fig = figure('Visible', 'off', 'Position', [100 100 1000 800]);
    end
    b = r.balance;
    subplot(2, 2, 1);
    bar([b.train.stable, b.train.unstable; b.test.stable, b.test.unstable]);
    set(gca, 'XTickLabel', {'train', 'test'});
    ylabel('samples');
    legend({'stable (0)', 'unstable (1)'});
    title(sprintf('Class balance (unstable %.1f%%)', 100 * b.all.unstable_ratio));
    for k = 2:3
        m = r.table(k);
        subplot(2, 2, k);
        cm = [m.tn, m.fp; m.fn, m.tp];
        imagesc(cm); colormap(gca, flipud(gray) * 0.6 + 0.4);
        for i = 1:2
            for j = 1:2
                txt = sprintf('%d', cm(i, j)); col = 'k';
                if i == 2 && j == 1
                    txt = sprintf('%d (miss)', cm(i, j)); col = 'r';
                end
                text(j, i, txt, 'HorizontalAlignment', 'center', 'Color', col, 'FontSize', 12);
            end
        end
        set(gca, 'XTick', [1 2], 'XTickLabel', {'pred stable', 'pred unstable'}, ...
            'YTick', [1 2], 'YTickLabel', {'true stable', 'true unstable'});
        title(sprintf('%s @ %.2f: miss %.3f, bal.acc %.3f', m.model, m.threshold, m.miss_rate, m.balanced_accuracy));
    end
    subplot(2, 2, 4);
    t = [r.threshold_scan.threshold];
    plot(t, [r.threshold_scan.miss_rate], 'ro-', t, [r.threshold_scan.false_alarm_rate], 'bs-');
    hold on;
    plot([r.threshold r.threshold], [0 1], 'k--');
    hold off;
    xlabel('logistic threshold on P(unstable)'); ylabel('rate'); grid on;
    legend({'miss rate', 'false alarm rate'});
    title('Logistic threshold scan (test split)');
    if ~isempty(outPng)
        d = fileparts(outPng);
        if ~isempty(d) && ~exist(d, 'dir')
            mkdir(d);
        end
        print(fig, outPng, '-dpng', '-r110');
    end
    if ~show
        close(fig);
    end
end
