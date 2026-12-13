"""Transient-stability (TSA) feature table loader and baseline classifier evaluation.

Positive class = unstable (label 1). A *miss* is an unstable case predicted as
stable (false negative), which is the costly error in stability assessment.

Pipeline: load CSV -> class balance -> deterministic stratified split ->
z-score with train statistics -> majority baseline, L2 logistic regression
(Newton / IRLS) and a CART decision tree (Gini) -> confusion matrices,
miss rate and a logistic threshold scan. numpy only (matplotlib for the figure);
the same algorithms are written out in ``matlab/tsa_feature_table_baseline.m``.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

MODELS = ("majority", "logistic", "tree")
CLASS_WEIGHTS = ("balanced", "none")
SCAN_THRESHOLDS = tuple(round(0.1 * k, 1) for k in range(1, 10))
METRIC_FIELDS = (
    "model", "threshold", "tn", "fp", "fn", "tp", "accuracy", "precision_unstable",
    "recall_unstable", "miss_rate", "false_alarm_rate", "balanced_accuracy",
)


# ----------------------------------------------------------------------------- data
def load_tsa_csv(csv_path, label_col="unstable", id_col="sample_id", features=None):
    """Read a numeric feature table. Returns dict(names, X, y, ids)."""
    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = [h.strip() for h in next(reader, [])]
        rows = [r for r in reader if r and any(c.strip() for c in r)]
    if label_col not in header:
        raise ValueError(f"missing column {label_col!r}; found {header}")
    if features is None:
        features = [h for h in header if h not in (label_col, id_col)]
    else:
        features = list(features)
        for f in features:
            if f not in header:
                raise ValueError(f"missing column {f!r}; found {header}")
    if not features:
        raise ValueError("no feature columns")
    idx = {h: i for i, h in enumerate(header)}
    try:
        X = np.array([[float(r[idx[f]]) for f in features] for r in rows], float)
        y_raw = np.array([float(r[idx[label_col]]) for r in rows], float)
    except (ValueError, IndexError) as exc:
        raise ValueError(f"non-numeric or short row: {exc}") from exc
    if X.ndim != 2 or X.shape[0] < 10:
        raise ValueError("need at least 10 rows")
    if not np.all(np.isfinite(X)) or not np.all(np.isfinite(y_raw)):
        raise ValueError("CSV contains non-finite values")
    if not np.all(np.isin(y_raw, (0.0, 1.0))):
        raise ValueError(f"{label_col} must be 0 (stable) or 1 (unstable)")
    y = y_raw.astype(int)
    if y.min() == y.max():
        raise ValueError("label column has only one class")
    ids = (np.array([float(r[idx[id_col]]) for r in rows]) if id_col in idx
           else np.arange(1, len(rows) + 1, dtype=float))
    return {"names": features, "X": X, "y": y, "ids": ids}


def class_balance(y):
    y = np.asarray(y, int)
    n_unstable = int(y.sum())
    return {"n": int(y.size), "stable": int(y.size - n_unstable), "unstable": n_unstable,
            "unstable_ratio": n_unstable / y.size}


def stratified_split(y, test_frac=0.3):
    """Deterministic stratified split (no RNG, identical in MATLAB).

    Within each class, rows are taken in file order and the j-th row (0-based)
    goes to test when floor((j+1)*test_frac) > floor(j*test_frac), so each class
    contributes floor(n_c*test_frac) evenly spaced rows to the test set.
    """
    if not 0.0 < test_frac < 1.0:
        raise ValueError("test_frac must be in (0, 1)")
    y = np.asarray(y, int)
    is_test = np.zeros(y.size, bool)
    for c in (0, 1):
        members = np.flatnonzero(y == c)
        j = np.arange(members.size)
        is_test[members] = np.floor((j + 1) * test_frac + 1e-9) > np.floor(j * test_frac + 1e-9)
    train, test = np.flatnonzero(~is_test), np.flatnonzero(is_test)
    for part, name in ((train, "train"), (test, "test")):
        if np.unique(y[part]).size < 2:
            raise ValueError(f"{name} split lacks a class; adjust test_frac")
    return train, test


def standardize_fit(X):
    mu = X.mean(axis=0)
    sd = X.std(axis=0)  # population std (ddof=0), MATLAB std(X, 1)
    sd = np.where(sd > 0, sd, 1.0)
    return mu, sd


def sample_weights(y, class_weight="balanced"):
    if class_weight not in CLASS_WEIGHTS:
        raise ValueError(f"class_weight must be one of {CLASS_WEIGHTS}")
    y = np.asarray(y, int)
    if class_weight == "none":
        return np.ones(y.size)
    n1 = y.sum()
    n0 = y.size - n1
    return np.where(y == 1, y.size / (2.0 * n1), y.size / (2.0 * n0))


# ----------------------------------------------------------------------------- models
def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))


def fit_logistic(Z, y, w=None, l2=1.0, max_iter=100, tol=1e-10):
    """Weighted L2 logistic regression by Newton/IRLS.

    Minimises sum_i w_i * logloss_i + 0.5*l2*||beta||^2 (intercept not penalised).
    Returns (b0, beta, n_iter).
    """
    if l2 < 0:
        raise ValueError("l2 must be >= 0")
    n, d = Z.shape
    w = np.ones(n) if w is None else np.asarray(w, float)
    A = np.hstack([np.ones((n, 1)), Z])
    theta = np.zeros(d + 1)
    pen = np.full(d + 1, float(l2))
    pen[0] = 0.0
    it = 0
    for it in range(1, max_iter + 1):
        p = _sigmoid(A @ theta)
        grad = A.T @ (w * (p - y)) + pen * theta
        H = (A * (w * p * (1.0 - p))[:, None]).T @ A + np.diag(pen) + 1e-9 * np.eye(d + 1)
        step = np.linalg.solve(H, grad)
        theta = theta - step
        if np.max(np.abs(step)) < tol:
            break
    return float(theta[0]), theta[1:].copy(), it


def predict_logistic(Z, b0, beta):
    return _sigmoid(b0 + Z @ beta)


def _gini(w0, w1):
    tot = w0 + w1
    if tot <= 0:
        return 0.0
    p = w1 / tot
    return 2.0 * p * (1.0 - p)


def fit_tree(X, y, w=None, max_depth=3, min_leaf=5):
    """CART classification tree, weighted Gini, axis-aligned splits at midpoints.

    Tie rule: first feature, then smallest threshold, wins (gain must beat the
    current best by > 1e-12). Returns dict of arrays: feature (-1 = leaf,
    0-based), threshold, left, right (node indices), p_unstable, n.
    """
    if max_depth < 0 or min_leaf < 1:
        raise ValueError("max_depth must be >= 0 and min_leaf >= 1")
    y = np.asarray(y, int)
    w = np.ones(y.size) if w is None else np.asarray(w, float)
    tree = {"feature": [], "threshold": [], "left": [], "right": [], "p_unstable": [], "n": []}

    def new_node(rows):
        w1 = w[rows][y[rows] == 1].sum()
        w0 = w[rows][y[rows] == 0].sum()
        for key, val in (("feature", -1), ("threshold", 0.0), ("left", -1), ("right", -1),
                         ("p_unstable", w1 / (w0 + w1)), ("n", rows.size)):
            tree[key].append(val)
        return len(tree["feature"]) - 1, w0, w1

    def grow(rows, depth):
        node, w0, w1 = new_node(rows)
        parent = _gini(w0, w1)
        if depth >= max_depth or rows.size < 2 * min_leaf or parent == 0.0:
            return node
        best_gain, best_f, best_t = 1e-12, -1, 0.0
        wt = w0 + w1
        for f in range(X.shape[1]):
            order = rows[np.argsort(X[rows, f], kind="stable")]
            xs = X[order, f]
            c1 = np.cumsum(w[order] * (y[order] == 1))
            c0 = np.cumsum(w[order] * (y[order] == 0))
            for i in range(min_leaf - 1, order.size - min_leaf):
                if xs[i + 1] <= xs[i]:
                    continue
                l0, l1 = c0[i], c1[i]
                r0, r1 = w0 - l0, w1 - l1
                child = ((l0 + l1) * _gini(l0, l1) + (r0 + r1) * _gini(r0, r1)) / wt
                gain = parent - child
                if gain > best_gain + 1e-12:
                    best_gain, best_f, best_t = gain, f, 0.5 * (xs[i] + xs[i + 1])
        if best_f < 0:
            return node
        go_left = X[rows, best_f] <= best_t
        tree["feature"][node] = best_f
        tree["threshold"][node] = float(best_t)
        tree["left"][node] = grow(rows[go_left], depth + 1)
        tree["right"][node] = grow(rows[~go_left], depth + 1)
        return node

    grow(np.arange(y.size), 0)
    return {k: np.asarray(v) for k, v in tree.items()}


def predict_tree(X, tree):
    out = np.empty(X.shape[0])
    for i, x in enumerate(X):
        node = 0
        while tree["feature"][node] >= 0:
            node = tree["left"][node] if x[tree["feature"][node]] <= tree["threshold"][node] else tree["right"][node]
        out[i] = tree["p_unstable"][node]
    return out


def tree_rules(tree, names):
    lines = []

    def walk(node, depth):
        pad = "  " * depth
        f = tree["feature"][node]
        if f < 0:
            lines.append(f"{pad}leaf n={tree['n'][node]} p_unstable={tree['p_unstable'][node]:.3f}")
            return
        lines.append(f"{pad}{names[f]} <= {tree['threshold'][node]:.4g}")
        walk(tree["left"][node], depth + 1)
        lines.append(f"{pad}{names[f]} > {tree['threshold'][node]:.4g}")
        walk(tree["right"][node], depth + 1)

    walk(0, 0)
    return lines


# ----------------------------------------------------------------------------- metrics
def confusion_counts(y_true, y_pred):
    """(tn, fp, fn, tp) with positive class = unstable (1)."""
    y_true = np.asarray(y_true, int)
    y_pred = np.asarray(y_pred, int)
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    return tn, fp, fn, tp


def _div(a, b):
    return float(a) / b if b else float("nan")


def classification_metrics(y_true, y_pred, model="", threshold=float("nan")):
    tn, fp, fn, tp = confusion_counts(y_true, y_pred)
    recall = _div(tp, tp + fn)
    spec = _div(tn, tn + fp)
    return {
        "model": model, "threshold": threshold, "tn": tn, "fp": fp, "fn": fn, "tp": tp,
        "accuracy": _div(tp + tn, tn + fp + fn + tp),
        "precision_unstable": _div(tp, tp + fp),
        "recall_unstable": recall,
        "miss_rate": _div(fn, tp + fn),
        "false_alarm_rate": _div(fp, fp + tn),
        "balanced_accuracy": 0.5 * (recall + spec),
    }


# ----------------------------------------------------------------------------- main API
def tsa_feature_table_baseline(
    csv_path, label_col="unstable", id_col="sample_id", features=None, test_frac=0.3,
    class_weight="balanced", l2=1.0, max_depth=3, min_leaf=5, threshold=0.5,
    output_csv=None, output_png=None, show=False,
):
    """Load a TSA feature table, split, fit baselines and score them on the test split."""
    if not 0.0 < threshold < 1.0:
        raise ValueError("threshold must be in (0, 1)")
    data = load_tsa_csv(csv_path, label_col, id_col, features)
    X, y, names = data["X"], data["y"], data["names"]
    train, test = stratified_split(y, test_frac)
    mu, sd = standardize_fit(X[train])
    Ztr, Zte = (X[train] - mu) / sd, (X[test] - mu) / sd
    w = sample_weights(y[train], class_weight)

    b0, beta, n_iter = fit_logistic(Ztr, y[train], w, l2)
    p_lr = predict_logistic(Zte, b0, beta)
    tree = fit_tree(X[train], y[train], w, max_depth, min_leaf)
    p_tree = predict_tree(X[test], tree)
    majority = int(np.mean(y[train]) > 0.5)  # 0 = stable for any imbalanced TSA table

    yt = y[test]
    table = [
        classification_metrics(yt, np.full(yt.size, majority), "majority", float("nan")),
        classification_metrics(yt, (p_lr >= threshold).astype(int), "logistic", threshold),
        classification_metrics(yt, (p_tree >= threshold).astype(int), "tree", threshold),
    ]
    scan = [classification_metrics(yt, (p_lr >= t).astype(int), "logistic", t) for t in SCAN_THRESHOLDS]

    result = {
        "n": int(y.size), "feature_names": names, "label_col": label_col,
        "balance": {"all": class_balance(y), "train": class_balance(y[train]), "test": class_balance(yt)},
        "train_idx": train, "test_idx": test, "test_ids": data["ids"][test],
        "mu": mu, "sd": sd, "class_weight": class_weight, "threshold": threshold,
        "logistic": {"b0": b0, "beta": beta, "n_iter": n_iter, "l2": l2, "p_test": p_lr},
        "tree": tree, "tree_rules": tree_rules(tree, names), "p_tree": p_tree,
        "majority_class": majority, "table": table, "threshold_scan": scan,
    }
    result["summary"] = _summary(result)
    if output_csv:
        write_metrics_csv(output_csv, table)
    if output_png or show:
        plot_tsa_baseline(result, output_png, show)
    return result


def _fmt(v):
    if isinstance(v, str):
        return v
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return "nan" if not np.isfinite(v) else f"{v:.4f}"


def write_metrics_csv(path, table):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(",".join(METRIC_FIELDS) + "\n")
        for row in table:
            handle.write(",".join(_fmt(row[k]) for k in METRIC_FIELDS) + "\n")
    return path


def _summary(r):
    b = r["balance"]
    lines = [
        f"rows={r['n']} features={len(r['feature_names'])} unstable={b['all']['unstable']} "
        f"({100 * b['all']['unstable_ratio']:.1f}%)",
        f"train={b['train']['n']} (unstable {b['train']['unstable']}) "
        f"test={b['test']['n']} (unstable {b['test']['unstable']}) class_weight={r['class_weight']}",
        f"logistic: newton_iter={r['logistic']['n_iter']} top |coef| feature="
        f"{r['feature_names'][int(np.argmax(np.abs(r['logistic']['beta'])))]}",
        f"tree: nodes={r['tree']['feature'].size} root split={r['tree_rules'][0].strip()}",
        ",".join(METRIC_FIELDS),
    ]
    lines += [",".join(_fmt(row[k]) for k in METRIC_FIELDS) for row in r["table"]]
    lines.append("logistic threshold scan (t: miss_rate / false_alarm_rate): " + "  ".join(
        f"{s['threshold']:.1f}:{s['miss_rate']:.3f}/{s['false_alarm_rate']:.3f}" for s in r["threshold_scan"]))
    return "\n".join(lines)


def plot_tsa_baseline(result, output_png=None, show=False):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(10, 8))
    b = result["balance"]
    ax = axes[0, 0]
    xs = np.arange(2)
    ax.bar(xs - 0.2, [b["train"]["stable"], b["test"]["stable"]], 0.4, label="stable (0)", color="tab:blue")
    ax.bar(xs + 0.2, [b["train"]["unstable"], b["test"]["unstable"]], 0.4, label="unstable (1)", color="tab:red")
    ax.set_xticks(xs)
    ax.set_xticklabels(["train", "test"])
    ax.set_ylabel("samples")
    ax.set_title(f"Class balance (unstable {100 * b['all']['unstable_ratio']:.1f}%)")
    ax.legend()
    for ax, row in ((axes[0, 1], result["table"][1]), (axes[1, 0], result["table"][2])):
        cm = np.array([[row["tn"], row["fp"]], [row["fn"], row["tp"]]])
        ax.imshow(cm, cmap="Blues")
        for i in range(2):
            for j in range(2):
                tag = "\n(miss)" if (i, j) == (1, 0) else ""
                ax.text(j, i, f"{cm[i, j]}{tag}", ha="center", va="center",
                        color="red" if (i, j) == (1, 0) else ("white" if cm[i, j] > cm.max() / 2 else "black"),
                        fontsize=12)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["pred stable", "pred unstable"])
        ax.set_yticks([0, 1])
        ax.set_yticklabels(["true stable", "true unstable"])
        ax.set_title(f"{row['model']} @ {row['threshold']:.2f}: miss {row['miss_rate']:.3f}, "
                     f"bal.acc {row['balanced_accuracy']:.3f}")
    ax = axes[1, 1]
    scan = result["threshold_scan"]
    t = [s["threshold"] for s in scan]
    ax.plot(t, [s["miss_rate"] for s in scan], "o-", color="tab:red", label="miss rate (unstable→stable)")
    ax.plot(t, [s["false_alarm_rate"] for s in scan], "s-", color="tab:blue", label="false alarm rate")
    ax.axvline(result["threshold"], color="gray", ls="--")
    ax.set_xlabel("logistic threshold on P(unstable)")
    ax.set_ylabel("rate")
    ax.set_title("Logistic threshold scan (test split)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    if output_png:
        Path(output_png).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_png, dpi=120)
    if show:
        plt.show()
    plt.close(fig)
    return fig
