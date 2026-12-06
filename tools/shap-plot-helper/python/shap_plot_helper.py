"""Explain a tree regressor with Shapley values and draw three teaching figures.

Values are interventional Shapley values against a background sample:
  v(S, x) = mean_b f(x_S, b_notS),  base = mean_b f(b),  phi sums to f(x) - base.
method:
  "exact"  enumerate all 2^d feature subsets (d <= max_exact, default 10)
  "perm"   Monte-Carlo permutation sampling (any d; efficiency still holds exactly)
  "tree"   shap.TreeExplainer (interventional) if the optional `shap` package exists
  "auto"   tree if shap is importable and the model is supported, else exact/perm
shap and xgboost are optional; without xgboost the demo trains sklearn
GradientBoostingRegressor.  Figures use Chinese labels only if a CJK font is found.
"""

from __future__ import annotations

import csv
import math
from itertools import combinations
from pathlib import Path

import numpy as np

CJK_FONTS = [
    "Noto Sans CJK SC", "Noto Sans SC", "Noto Serif CJK SC", "Source Han Sans SC",
    "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "SimHei", "Microsoft YaHei",
    "PingFang SC", "Heiti SC", "Arial Unicode MS", "Droid Sans Fallback",
]


def setup_chinese_font():
    """Select a CJK font for matplotlib; return its name, or None if none found."""
    import matplotlib
    from matplotlib import font_manager

    have = {f.name for f in font_manager.fontManager.ttflist}
    matplotlib.rcParams["axes.unicode_minus"] = False
    for name in CJK_FONTS:
        if name in have:
            matplotlib.rcParams["font.sans-serif"] = [name] + list(matplotlib.rcParams["font.sans-serif"])
            matplotlib.rcParams["font.family"] = "sans-serif"
            return name
    return None


def load_table(csv_path):
    """Read a CSV whose last column is the target `y`. Returns names, X, y."""
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], rows[1:]
    if len(header) < 2 or not body:
        raise ValueError("need a header, >=1 feature column and >=1 row")
    try:
        arr = np.array(body, dtype=float)
    except ValueError as e:
        raise ValueError(f"non-numeric cell in {csv_path}") from e
    if not np.all(np.isfinite(arr)):
        raise ValueError("table contains NaN/Inf")
    return header[:-1], arr[:, :-1], arr[:, -1]


def load_labels(labels_csv, names):
    """name,label_zh CSV -> list of Chinese labels aligned with names (fallback: name)."""
    if not labels_csv:
        return list(names)
    with open(labels_csv, newline="", encoding="utf-8") as f:
        m = {r["name"]: r["label_zh"] for r in csv.DictReader(f)}
    return [m.get(n, n) for n in names]


def train_model(X, y, seed=2026, use_xgboost=True):
    """Train XGBRegressor if available, else sklearn GradientBoostingRegressor."""
    if use_xgboost:
        try:
            from xgboost import XGBRegressor

            m = XGBRegressor(n_estimators=150, max_depth=3, learning_rate=0.1,
                             random_state=seed, n_jobs=1)
            return m.fit(X, y), "XGBRegressor"
        except Exception:
            pass
    from sklearn.ensemble import GradientBoostingRegressor

    m = GradientBoostingRegressor(n_estimators=150, max_depth=3, learning_rate=0.1,
                                  random_state=seed)
    return m.fit(X, y), "GradientBoostingRegressor"


def _predict(model, A):
    return np.asarray(model.predict(A), dtype=float).ravel()


def _mixed(X, B, mask):
    """All (sample, background) pairs: features in mask from x, others from b."""
    n, nb = X.shape[0], B.shape[0]
    out = np.repeat(B[None, :, :], n, axis=0).copy()
    out[:, :, mask] = X[:, None, :][:, :, mask]
    return out.reshape(n * nb, -1)


def shapley_exact(model, X, B):
    n, d = X.shape
    nb = B.shape[0]
    v = {}
    for k in range(d + 1):
        for S in combinations(range(d), k):
            mask = np.zeros(d, bool)
            mask[list(S)] = True
            v[S] = _predict(model, _mixed(X, B, mask)).reshape(n, nb).mean(axis=1)
    phi = np.zeros((n, d))
    for i in range(d):
        others = [j for j in range(d) if j != i]
        for k in range(d):
            w = math.factorial(k) * math.factorial(d - k - 1) / math.factorial(d)
            for S in combinations(others, k):
                T = tuple(sorted(S + (i,)))
                phi[:, i] += w * (v[T] - v[S])
    return phi


def shapley_perm(model, X, B, n_perm=200, seed=2026):
    n, d = X.shape
    nb = B.shape[0]
    rng = np.random.default_rng(seed)
    phi = np.zeros((n, d))
    for _ in range(n_perm):
        order = rng.permutation(d)
        mask = np.zeros(d, bool)
        prev = _predict(model, _mixed(X, B, mask)).reshape(n, nb).mean(axis=1)
        for i in order:
            mask[i] = True
            cur = _predict(model, _mixed(X, B, mask)).reshape(n, nb).mean(axis=1)
            phi[:, i] += cur - prev
            prev = cur
    return phi / n_perm


def explain(model, X, background, method="auto", max_exact=10, n_perm=200, seed=2026):
    """Return (phi, base, method_used). phi has shape (n, d)."""
    X = np.asarray(X, float)
    B = np.asarray(background, float)
    base = float(_predict(model, B).mean())
    if method in ("auto", "tree"):
        try:
            import shap

            ex = shap.TreeExplainer(model, data=B, feature_perturbation="interventional")
            return np.asarray(ex.shap_values(X, check_additivity=False)), base, "tree"
        except Exception:
            if method == "tree":
                raise
            method = "auto"
    if method == "auto":
        method = "exact" if X.shape[1] <= max_exact else "perm"
    if method == "exact":
        return shapley_exact(model, X, B), base, "exact"
    if method == "perm":
        return shapley_perm(model, X, B, n_perm, seed), base, "perm"
    raise ValueError(f"unknown method {method!r}")


# ---------------------------------------------------------------- plots
def _norm01(v):
    lo, hi = v.min(), v.max()
    return np.zeros_like(v) if hi == lo else (v - lo) / (hi - lo)


def plot_beeswarm(phi, X, labels, ax, seed=0):
    rng = np.random.default_rng(seed)
    order = np.argsort(np.abs(phi).mean(axis=0))  # least important at bottom
    sc = None
    for r, j in enumerate(order):
        sc = ax.scatter(phi[:, j], r + rng.uniform(-0.3, 0.3, phi.shape[0]), c=_norm01(X[:, j]),
                        cmap="coolwarm", s=8, alpha=0.8, vmin=0, vmax=1)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([labels[j] for j in order])
    ax.axvline(0, color="gray", lw=0.8)
    return sc


def plot_dependence(phi, X, j, k, labels, ax):
    sc = ax.scatter(X[:, j], phi[:, j], c=X[:, k], cmap="viridis", s=10)
    ax.axhline(0, color="gray", lw=0.8)
    return sc


def plot_waterfall(phi_row, x_row, base, labels, ax):
    order = np.argsort(np.abs(phi_row))  # largest on top
    left = base
    for r, j in enumerate(order):
        ax.barh(r, phi_row[j], left=left, color="#d62728" if phi_row[j] >= 0 else "#1f77b4")
        left += phi_row[j]
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([f"{labels[j]} = {x_row[j]:.3g}" for j in order])
    ax.axvline(base, color="gray", ls="--", lw=0.8)
    ax.axvline(left, color="black", lw=0.8)
    return left


def shap_plot_helper(csv_path, labels_csv=None, output_dir=None, method="auto",
                     n_background=30, n_explain=200, sample_index=0, feature=None,
                     seed=2026, model=None, use_zh=True, show=False):
    """Train (or take) a tree model, explain it, and draw 3 figures.

    Returns a dict: names, phi, base, pred, importance, top_feature, model_name,
    method, max_efficiency_err, zh_font, figures.
    """
    import matplotlib

    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names, X, y = load_table(csv_path)
    d = len(names)
    rng = np.random.default_rng(seed)
    if model is None:
        model, model_name = train_model(X, y, seed)
    else:
        model_name = type(model).__name__
    bg = X[rng.choice(len(X), min(n_background, len(X)), replace=False)]
    idx = rng.choice(len(X), min(n_explain, len(X)), replace=False)
    Xe = X[idx]
    if not 0 <= sample_index < len(Xe):
        raise ValueError("sample_index out of range")
    phi, base, used = explain(model, Xe, bg, method, seed=seed)
    pred = _predict(model, Xe)
    err = float(np.max(np.abs(base + phi.sum(axis=1) - pred)))
    importance = np.abs(phi).mean(axis=0)
    top = int(np.argmax(importance))

    font = setup_chinese_font() if use_zh else None
    labels = load_labels(labels_csv, names) if font else list(names)
    j = names.index(feature) if feature else top
    k = j
    best = -1.0
    for c in range(d):  # colour by the feature most correlated with phi_j
        if c != j and Xe[:, c].std() > 0 and phi[:, j].std() > 0:
            cc = abs(np.corrcoef(Xe[:, c], phi[:, j])[0, 1])
            if cc > best:
                best, k = cc, c
    figs = {}
    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        t_imp, t_dep, t_wf = (("特征影响分布（蜂群图）", "依赖图", "单样本瀑布图") if font
                              else ("SHAP beeswarm", "Dependence", "Waterfall"))
        fig, ax = plt.subplots(figsize=(7, 4))
        sc = plot_beeswarm(phi, Xe, labels, ax)
        cb = fig.colorbar(sc, ax=ax)
        cb.set_label("特征值（低→高）" if font else "feature value (low to high)")
        ax.set_xlabel("SHAP 值（对出力的贡献）" if font else "SHAP value")
        ax.set_title(t_imp)
        figs["beeswarm"] = out / "shap_beeswarm.png"
        fig.tight_layout(); fig.savefig(figs["beeswarm"], dpi=130); plt.close(fig)

        fig, ax = plt.subplots(figsize=(6, 4))
        sc = plot_dependence(phi, Xe, j, k, labels, ax)
        fig.colorbar(sc, ax=ax).set_label(labels[k])
        ax.set_xlabel(labels[j]); ax.set_ylabel(f"SHAP: {labels[j]}")
        ax.set_title(f"{t_dep}: {labels[j]}")
        figs["dependence"] = out / "shap_dependence.png"
        fig.tight_layout(); fig.savefig(figs["dependence"], dpi=130); plt.close(fig)

        fig, ax = plt.subplots(figsize=(7, 4))
        final = plot_waterfall(phi[sample_index], Xe[sample_index], base, labels, ax)
        ax.set_xlabel("模型输出" if font else "model output")
        ax.set_title(f"{t_wf} (#{sample_index}): {base:.2f} → {final:.2f}")
        figs["waterfall"] = out / "shap_waterfall.png"
        fig.tight_layout(); fig.savefig(figs["waterfall"], dpi=130); plt.close(fig)
        if show:
            plt.show()
    return {"names": names, "phi": phi, "base": base, "pred": pred, "importance": importance,
            "top_feature": names[top], "model_name": model_name, "method": used,
            "max_efficiency_err": err, "zh_font": font, "figures": figs}


def format_summary(r):
    imp = ",".join(f"{n}={v:.3f}" for n, v in zip(r["names"], r["importance"]))
    return "\n".join([
        f"model={r['model_name']} method={r['method']} n_explained={r['phi'].shape[0]} n_features={len(r['names'])}",
        f"base_value={r['base']:.3f} max_efficiency_err={r['max_efficiency_err']:.2e}",
        f"top_feature={r['top_feature']}",
        f"mean_abs_shap: {imp}",
    ])
