"""RBF, periodic and white-noise kernels, and the GP posterior on a PV toy series.

The regression is the standard zero-mean (after optional normalization) Gaussian
process in Rasmussen & Williams, *Gaussian Processes for Machine Learning*:

- prior covariance ``k`` is a sum of kernel components
- training Gram matrix ``K + jitter * I`` (GPML Alg. 2.1)
- posterior mean and variance at new inputs (GPML eqs. 2.25–2.26)
- log marginal likelihood (GPML eq. 2.30)

A constant mean is removed by ``normalize_y`` (sample mean, population standard
deviation, same convention as ``sklearn.gaussian_process.GaussianProcessRegressor``).
Kernel variances are in that normalized space. The reported log marginal
likelihood is converted back to the original ``y`` units with the Jacobian
``-n log(s_y)``. ``log_marginal_likelihood_normalized`` omits the Jacobian and
is the value scikit-learn stores when ``normalize_y=True``.

White-noise components match scikit-learn's ``WhiteKernel``: they sit on the
Gram diagonal and on ``diag(k(X*, X*))``, and they contribute nothing to the
cross-covariance ``k(X*, X)``, even if a test time equals a training time.

Signal variance is not optimized. Length scales are inputs, so a class can
change the prior and watch the mean, the 95% band and the marginal likelihood.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Phi^{-1}(0.975). Hard-coded so base MATLAB (no Statistics Toolbox) matches.
Z95 = 1.959963984540054

COMPONENT_NAMES = ("rbf", "periodic", "white", "rbf*periodic")
PRESET_KINDS = ("rbf", "periodic", "white", "rbf*periodic")
_PRESET_ALIASES = {
    "rbf+white": "rbf",
    "periodic+white": "periodic",
    "locally_periodic": "rbf*periodic",
    "local_periodic": "rbf*periodic",
    "rbf*periodic+white": "rbf*periodic",
}

# Shared by the Python demo, the tests and the MATLAB demo.
COMPARISON_SIGNAL_VARIANCE = 1.0
COMPARISON_NOISE_VARIANCE = 0.01

TOY_DEFAULTS = {
    "n_days": 2,
    "dt_hours": 0.25,
    "peak_kw": 5.0,
    "noise_kw": 0.12,
    "seed": 7,
    "gap_start": 10.0,
    "gap_end": 14.0,
    "cloud_center": 37.0,
    "cloud_width": 1.15,
    "cloud_depth": 0.70,
}

_PROBE_HOURS = (12.0, 37.0)


def _as_1d(name: str, values) -> np.ndarray:
    arr = np.asarray(values, dtype=float).reshape(-1)
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must be a non-empty array of finite numbers")
    return arr


def _positive(name: str, value: float) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be finite and > 0")
    return number


def _nonnegative(name: str, value: float) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise ValueError(f"{name} must be finite and >= 0")
    return number


def _finite_or(value, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float(default)
    return number if math.isfinite(number) else float(default)


def _component(
    name: str,
    *,
    variance: float,
    length_scale: float = math.nan,
    period: float = math.nan,
    periodic_length_scale: float = math.nan,
) -> dict:
    return {
        "name": name,
        "length_scale": float(length_scale),
        "variance": float(variance),
        "period": float(period),
        "periodic_length_scale": float(periodic_length_scale),
    }


def normalize_kernel(kernel) -> list[dict]:
    """Return a list of additive kernel components with checked fields."""
    if isinstance(kernel, dict):
        kernel = [kernel]
    if not isinstance(kernel, (list, tuple)) or len(kernel) == 0:
        raise ValueError("kernel must be a non-empty list of components, or one dict")
    checked: list[dict] = []
    for comp in kernel:
        if not isinstance(comp, dict) or "name" not in comp:
            raise ValueError("each kernel component must be a dict with a name")
        name = str(comp["name"]).strip().lower()
        if name not in COMPONENT_NAMES:
            raise ValueError(f"unknown kernel component: {name}")
        variance = _nonnegative("variance", comp["variance"])
        if name == "white":
            checked.append(_component("white", variance=variance))
            continue
        length_scale = _positive("length_scale", comp["length_scale"])
        if name == "rbf":
            checked.append(_component("rbf", variance=variance, length_scale=length_scale))
            continue
        period = _positive("period", comp["period"])
        if name == "periodic":
            checked.append(
                _component("periodic", variance=variance, length_scale=length_scale, period=period)
            )
            continue
        periodic_length_scale = _positive("periodic_length_scale", comp["periodic_length_scale"])
        checked.append(
            _component(
                "rbf*periodic",
                variance=variance,
                length_scale=length_scale,
                period=period,
                periodic_length_scale=periodic_length_scale,
            )
        )
    return checked


def preset_kernel(
    kind: str,
    *,
    length_scale: float = 3.0,
    variance: float = 1.0,
    noise_variance: float = COMPARISON_NOISE_VARIANCE,
    period: float = 24.0,
    periodic_length_scale: float = 1.0,
) -> list[dict]:
    """Build an additive kernel. Signal kinds get a white term when ``noise_variance > 0``.

    ``variance`` and ``noise_variance`` are variances in the regression space
    (normalized ``y`` when ``normalize_y`` is true). ``kind='white'`` uses
    ``variance`` as the sole white-noise variance and ignores ``noise_variance``.
    """
    key = str(kind).strip().lower().replace(" ", "")
    key = _PRESET_ALIASES.get(key, key)
    if key not in PRESET_KINDS:
        raise ValueError(f"unknown kernel kind: {kind}")
    signal = _nonnegative("variance", variance)
    noise = _nonnegative("noise_variance", noise_variance)
    if key == "rbf":
        parts = [_component("rbf", variance=signal, length_scale=_positive("length_scale", length_scale))]
    elif key == "periodic":
        parts = [
            _component(
                "periodic",
                variance=signal,
                length_scale=_positive("length_scale", length_scale),
                period=_positive("period", period),
            )
        ]
    elif key == "rbf*periodic":
        parts = [
            _component(
                "rbf*periodic",
                variance=signal,
                length_scale=_positive("length_scale", length_scale),
                period=_positive("period", period),
                periodic_length_scale=_positive("periodic_length_scale", periodic_length_scale),
            )
        ]
    else:
        parts = [_component("white", variance=signal)]
    if key != "white" and noise > 0.0:
        parts.append(_component("white", variance=noise))
    return parts


def _pairwise_abs(x1: np.ndarray, x2: np.ndarray) -> np.ndarray:
    return np.abs(x1.reshape(-1, 1) - x2.reshape(1, -1))


def _component_cov(x1: np.ndarray, x2: np.ndarray, comp: dict, *, on_gram: bool) -> np.ndarray:
    name = comp["name"]
    n1 = int(x1.size)
    n2 = int(x2.size)
    if name == "white":
        if on_gram:
            return comp["variance"] * np.eye(n1)
        return np.zeros((n1, n2))
    distance = _pairwise_abs(x1, x2)
    if name == "rbf":
        scale = distance / comp["length_scale"]
        return comp["variance"] * np.exp(-0.5 * scale * scale)
    sine = np.sin(np.pi * distance / comp["period"])
    if name == "periodic":
        return comp["variance"] * np.exp(-2.0 * (sine * sine) / (comp["length_scale"] ** 2))
    radial = np.exp(-0.5 * (distance / comp["length_scale"]) ** 2)
    periodic = np.exp(-2.0 * (sine * sine) / (comp["periodic_length_scale"] ** 2))
    return comp["variance"] * radial * periodic


def _component_diag(x: np.ndarray, comp: dict, *, include_white: bool) -> np.ndarray:
    if comp["name"] == "white":
        fill = comp["variance"] if include_white else 0.0
        return np.full(x.size, fill)
    return np.full(x.size, comp["variance"])


def kernel_matrix(x1, x2=None, kernel=None) -> np.ndarray:
    """Covariance ``k(x1, x2)``.

    If ``x2`` is omitted, return the Gram matrix. White noise is included on
    that diagonal only. Passing ``x2`` explicitly, even a copy of ``x1``,
    returns the cross-covariance and white noise stays zero.
    """
    if kernel is None:
        raise ValueError("kernel is required")
    parts = normalize_kernel(kernel)
    left = _as_1d("x1", x1)
    if x2 is None:
        total = np.zeros((left.size, left.size))
        for comp in parts:
            total = total + _component_cov(left, left, comp, on_gram=True)
        return total
    right = _as_1d("x2", x2)
    total = np.zeros((left.size, right.size))
    for comp in parts:
        total = total + _component_cov(left, right, comp, on_gram=False)
    return total


def kernel_diag(x, kernel, *, include_white: bool = True) -> np.ndarray:
    """Diagonal of ``k(x, x)``. ``include_white=False`` drops additive white components."""
    parts = normalize_kernel(kernel)
    values = _as_1d("x", x)
    total = np.zeros(values.size)
    for comp in parts:
        total = total + _component_diag(values, comp, include_white=include_white)
    return total


@dataclass
class GPPosterior:
    """Posterior of one kernel on one training set, in original ``y`` units."""

    t_train: np.ndarray
    y_train: np.ndarray
    t_pred: np.ndarray
    mean: np.ndarray
    std: np.ndarray
    std_latent: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    z: float
    log_marginal_likelihood: float
    log_marginal_likelihood_normalized: float
    y_mean: float
    y_std: float
    jitter: float
    n_train: int
    normalize_y: bool
    kernel: list
    n_var_clipped: int


def gpr_posterior(
    t,
    y,
    t_pred,
    kernel,
    *,
    jitter: float = 1e-10,
    normalize_y: bool = True,
    z: float = Z95,
) -> GPPosterior:
    """Fit a GP and return the posterior mean, std and 95% band on ``t_pred``.

    ``std`` is the standard deviation of a noisy observation (signal kernel plus
    additive white noise). ``std_latent`` drops additive white components, which
    is the uncertainty of the smooth function underneath the noise. ``jitter``
    is added only to the training diagonal (scikit-learn's ``alpha``).
    """
    t_train = _as_1d("t", t)
    y_train = _as_1d("y", y)
    if t_train.shape != y_train.shape:
        raise ValueError("t and y must have the same length")
    query = _as_1d("t_pred", t_pred)
    parts = normalize_kernel(kernel)
    nugget = _nonnegative("jitter", jitter)
    if not isinstance(normalize_y, (bool, np.bool_)):
        raise ValueError("normalize_y must be a bool")
    band_z = _positive("z", z)

    if normalize_y:
        y_mean = float(np.mean(y_train))
        y_std = float(np.std(y_train))
        if y_std == 0.0:
            y_std = 1.0
        y_n = (y_train - y_mean) / y_std
    else:
        y_mean = 0.0
        y_std = 1.0
        y_n = y_train.copy()

    gram = kernel_matrix(t_train, kernel=parts)
    gram = 0.5 * (gram + gram.T)
    gram.flat[:: t_train.size + 1] += nugget
    try:
        chol = np.linalg.cholesky(gram)
    except np.linalg.LinAlgError as exc:
        raise ValueError(
            "kernel matrix is not positive definite; increase white noise or jitter"
        ) from exc
    alpha = np.linalg.solve(chol.T, np.linalg.solve(chol, y_n))
    n_train = int(t_train.size)
    lml_n = float(
        -0.5 * (y_n @ alpha)
        - np.sum(np.log(np.diag(chol)))
        - 0.5 * n_train * math.log(2.0 * math.pi)
    )
    lml = lml_n if not normalize_y else lml_n - n_train * math.log(y_std)

    cross = kernel_matrix(query, t_train, parts)
    mean_n = cross @ alpha
    solved = np.linalg.solve(chol, cross.T)
    explained = np.sum(solved * solved, axis=0)
    var = kernel_diag(query, parts, include_white=True) - explained
    var_latent = kernel_diag(query, parts, include_white=False) - explained
    clipped = int(np.count_nonzero(var < 0.0) + np.count_nonzero(var_latent < 0.0))
    var = np.maximum(var, 0.0)
    var_latent = np.maximum(var_latent, 0.0)
    mean = y_std * mean_n + y_mean
    std = y_std * np.sqrt(var)
    std_latent = y_std * np.sqrt(var_latent)
    return GPPosterior(
        t_train=t_train,
        y_train=y_train,
        t_pred=query,
        mean=mean,
        std=std,
        std_latent=std_latent,
        lower=mean - band_z * std,
        upper=mean + band_z * std,
        z=band_z,
        log_marginal_likelihood=lml,
        log_marginal_likelihood_normalized=lml_n,
        y_mean=y_mean,
        y_std=y_std,
        jitter=nugget,
        n_train=n_train,
        normalize_y=bool(normalize_y),
        kernel=parts,
        n_var_clipped=clipped,
    )


def regression_scores(y_true, mean, lower, upper) -> dict:
    """RMSE, MAE, empirical coverage and mean band width. Coverage is inclusive."""
    truth = _as_1d("y_true", y_true)
    pred = _as_1d("mean", mean)
    lo = _as_1d("lower", lower)
    hi = _as_1d("upper", upper)
    if not (truth.shape == pred.shape == lo.shape == hi.shape):
        raise ValueError("y_true, mean, lower and upper must have the same length")
    error = pred - truth
    covered = (truth >= lo) & (truth <= hi)
    width = hi - lo
    return {
        "rmse": float(np.sqrt(np.mean(error * error))),
        "mae": float(np.mean(np.abs(error))),
        "coverage": float(np.mean(covered)),
        "mean_width": float(np.mean(width)),
        "n": int(truth.size),
    }


def comparison_configs() -> list[dict]:
    """Six classroom priors: three RBF length scales, periodic, local periodic, white."""
    signal = COMPARISON_SIGNAL_VARIANCE
    noise = COMPARISON_NOISE_VARIANCE
    return [
        {
            "label": "rbf_l1",
            "kind": "rbf",
            "length_scale": 1.0,
            "periodic_length_scale": math.nan,
            "period": math.nan,
            "variance": signal,
            "noise_variance": noise,
        },
        {
            "label": "rbf_l3",
            "kind": "rbf",
            "length_scale": 3.0,
            "periodic_length_scale": math.nan,
            "period": math.nan,
            "variance": signal,
            "noise_variance": noise,
        },
        {
            "label": "rbf_l10",
            "kind": "rbf",
            "length_scale": 10.0,
            "periodic_length_scale": math.nan,
            "period": math.nan,
            "variance": signal,
            "noise_variance": noise,
        },
        {
            "label": "periodic",
            "kind": "periodic",
            "length_scale": 1.2,
            "periodic_length_scale": math.nan,
            "period": 24.0,
            "variance": signal,
            "noise_variance": noise,
        },
        {
            "label": "local_per",
            "kind": "rbf*periodic",
            "length_scale": 18.0,
            "periodic_length_scale": 1.2,
            "period": 24.0,
            "variance": signal,
            "noise_variance": noise,
        },
        {
            "label": "white",
            "kind": "white",
            "length_scale": math.nan,
            "periodic_length_scale": math.nan,
            "period": math.nan,
            "variance": 1.0,
            "noise_variance": 0.0,
        },
    ]


def run_kernel_comparison(t, y, split, configs=None, *, jitter: float = 1e-10) -> list[dict]:
    """Fit each preset on ``split=='train'`` and score ``split=='test'``.

    Predictions are returned on every row of ``t``, in the same order.
    """
    times = _as_1d("t", t)
    values = _as_1d("y", y)
    if times.shape != values.shape:
        raise ValueError("t and y must have the same length")
    labels = [str(item).strip() for item in list(split)]
    if len(labels) != int(times.size):
        raise ValueError("split must have one label per row")
    unknown = sorted({item for item in labels if item not in ("train", "test")})
    if unknown:
        raise ValueError(f"split labels must be train or test, got {unknown}")
    train = np.array([item == "train" for item in labels])
    test = np.array([item == "test" for item in labels])
    if not np.any(train) or not np.any(test):
        raise ValueError("split must contain both train and test rows")
    chosen = comparison_configs() if configs is None else list(configs)
    if len(chosen) == 0:
        raise ValueError("configs must be non-empty")
    rows: list[dict] = []
    for cfg in chosen:
        # Unused fields are NaN in the config table. preset_kernel only reads the
        # ones its kind needs, but it still rejects a non-finite number, so
        # substitute the documented defaults first.
        kernel = preset_kernel(
            cfg["kind"],
            length_scale=_finite_or(cfg.get("length_scale"), 3.0),
            variance=_finite_or(cfg.get("variance"), COMPARISON_SIGNAL_VARIANCE),
            noise_variance=_finite_or(cfg.get("noise_variance"), COMPARISON_NOISE_VARIANCE),
            period=_finite_or(cfg.get("period"), 24.0),
            periodic_length_scale=_finite_or(cfg.get("periodic_length_scale"), 1.0),
        )
        post = gpr_posterior(times[train], values[train], times, kernel, jitter=jitter)
        test_scores = regression_scores(values[test], post.mean[test], post.lower[test], post.upper[test])
        train_scores = regression_scores(
            values[train], post.mean[train], post.lower[train], post.upper[train]
        )
        latent_width = float(np.mean(2.0 * post.z * post.std_latent[test]))
        rows.append(
            {
                "label": str(cfg["label"]),
                "kind": str(cfg["kind"]),
                "length_scale": float(cfg["length_scale"]),
                "periodic_length_scale": float(cfg["periodic_length_scale"]),
                "period": float(cfg["period"]),
                "variance": float(cfg["variance"]),
                "noise_variance": float(cfg["noise_variance"]),
                "lml": post.log_marginal_likelihood,
                "lml_normalized": post.log_marginal_likelihood_normalized,
                "train_rmse": train_scores["rmse"],
                "test_rmse": test_scores["rmse"],
                "test_mae": test_scores["mae"],
                "coverage_95": test_scores["coverage"],
                "mean_width": test_scores["mean_width"],
                "mean_width_latent": latent_width,
                "y_mean": post.y_mean,
                "y_std": post.y_std,
                "t_pred": post.t_pred,
                "mean": post.mean,
                "std": post.std,
                "std_latent": post.std_latent,
                "lower": post.lower,
                "upper": post.upper,
                "posterior": post,
            }
        )
    return rows


def _fmt_ls(value: float) -> str:
    if not math.isfinite(value):
        return f"{'--':>6}"
    return f"{value:6.2f}"


def format_metrics_table(rows: list[dict]) -> str:
    """Plain-text table of log marginal likelihood, test RMSE, coverage and width."""
    header = (
        f"{'label':<16} {'ls':>6} {'lml':>10} {'test_rmse':>10} "
        f"{'cover95':>8} {'width':>8} {'train_rmse':>10}"
    )
    lines = [header]
    for row in rows:
        lines.append(
            f"{row['label']:<16} {_fmt_ls(float(row['length_scale']))} {row['lml']:10.3f} "
            f"{row['test_rmse']:10.4f} {row['coverage_95']:8.3f} {row['mean_width']:8.3f} "
            f"{row['train_rmse']:10.4f}"
        )
    return "\n".join(lines)


def _value_at(times: np.ndarray, values: np.ndarray, hour: float) -> float:
    hits = np.flatnonzero(np.isclose(times, hour, rtol=0.0, atol=1e-8))
    if hits.size == 0:
        raise ValueError(f"time {hour} is not in the series")
    return float(values[hits[0]])


def format_summary(
    t,
    y_true,
    rows: list[dict],
    *,
    n_train: int,
    n_test: int,
    dt_hours: float,
    peak_kw: float,
    noise_kw: float,
    seed: int,
    gap_start: float,
    gap_end: float,
    cloud_center: float,
    probes: tuple[float, ...] = _PROBE_HOURS,
) -> str:
    """Demo text: toy-data header, metrics table, and two probe times."""
    if len(rows) == 0:
        raise ValueError("rows must be non-empty")
    times = _as_1d("t", t)
    truth = _as_1d("y_true", y_true)
    if times.shape != truth.shape:
        raise ValueError("t and y_true must have the same length")
    head = rows[0]
    lines = [
        (
            f"n_train={n_train} n_test={n_test} dt_h={dt_hours:.2f} "
            f"peak_kw={peak_kw:.1f} noise_kw={noise_kw:.2f} seed={seed}"
        ),
        (
            f"gap_h=[{gap_start:.0f},{gap_end:.0f}) cloud_center_h={cloud_center:.0f} "
            f"y_mean={head['y_mean']:.4f} y_std={head['y_std']:.4f}"
        ),
        format_metrics_table(rows),
    ]
    for hour in probes:
        truth_at = _value_at(times, truth, hour)
        bits = [f"{row['label']}={_value_at(row['t_pred'], row['mean'], hour):.4f}" for row in rows]
        lines.append(f"probe t={hour:.2f} truth={truth_at:.4f} " + " ".join(bits))
    return "\n".join(lines)


def write_metrics_csv(path, rows: list[dict]) -> None:
    """Write one row per kernel. Array fields are omitted."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fields = (
        "label",
        "kind",
        "length_scale",
        "periodic_length_scale",
        "period",
        "variance",
        "noise_variance",
        "lml",
        "lml_normalized",
        "train_rmse",
        "test_rmse",
        "test_mae",
        "coverage_95",
        "mean_width",
        "mean_width_latent",
        "y_mean",
        "y_std",
    )

    def cell(value: float | str) -> str:
        if isinstance(value, str):
            return value
        if not math.isfinite(float(value)):
            return ""
        return f"{float(value):.8g}"

    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: cell(row[key]) for key in fields})


def render_kernel_figure(
    t,
    y,
    y_true,
    split,
    rows: list[dict],
    output_png=None,
    *,
    gap: tuple[float, float] = (TOY_DEFAULTS["gap_start"], TOY_DEFAULTS["gap_end"]),
    show: bool = False,
):
    """3×2 panels: latent truth, train/test points, posterior mean and 95% band."""
    import matplotlib.pyplot as plt

    times = _as_1d("t", t)
    observed = _as_1d("y", y)
    truth = _as_1d("y_true", y_true)
    labels = [str(item).strip() for item in list(split)]
    if not (times.shape == observed.shape == truth.shape) or len(labels) != int(times.size):
        raise ValueError("t, y, y_true and split must have the same length")
    train = np.array([item == "train" for item in labels])
    test = np.array([item == "test" for item in labels])
    titles = {
        "rbf_l1": "RBF, length scale 1 h",
        "rbf_l3": "RBF, length scale 3 h",
        "rbf_l10": "RBF, length scale 10 h",
        "periodic": "Periodic, period 24 h, ls 1.2",
        "local_per": "RBF x periodic, envelope 18 h",
        "white": "White noise only",
    }
    fig, axes = plt.subplots(3, 2, figsize=(11.6, 8.4), sharex=True, sharey=True, constrained_layout=True)
    flat = list(axes.ravel())
    if len(rows) > len(flat):
        raise ValueError("the figure has 6 panels")
    lo = min(float(np.min(observed)), float(np.min(truth)))
    hi = max(float(np.max(observed)), float(np.max(truth)))
    for row in rows:
        lo = min(lo, float(np.min(row["lower"])))
        hi = max(hi, float(np.max(row["upper"])))
    pad = 0.08 * (hi - lo if hi > lo else 1.0)
    for index, row in enumerate(rows):
        ax = flat[index]
        ax.axvspan(gap[0], gap[1], color="#f4a261", alpha=0.18, lw=0, label="held-out gap" if index == 0 else None)
        ax.axvline(24.0, color="#888888", ls="--", lw=0.8, label="day boundary" if index == 0 else None)
        ax.plot(times, truth, color="#9a9a9a", lw=1.0, label="latent truth" if index == 0 else None)
        ax.fill_between(
            row["t_pred"],
            row["lower"],
            row["upper"],
            color="#1f77b4",
            alpha=0.22,
            lw=0,
            label="95% band" if index == 0 else None,
        )
        ax.plot(row["t_pred"], row["mean"], color="#1f77b4", lw=1.6, label="posterior mean" if index == 0 else None)
        ax.plot(
            times[train],
            observed[train],
            "o",
            ms=2.4,
            color="#222222",
            label="train" if index == 0 else None,
        )
        ax.plot(
            times[test],
            observed[test],
            "o",
            ms=3.2,
            color="#d62728",
            label="test" if index == 0 else None,
        )
        ax.set_title(
            f"{titles.get(row['label'], row['label'])}\n"
            f"LML {row['lml']:.1f}   test RMSE {row['test_rmse']:.3f}   cover {row['coverage_95']:.0%}",
            fontsize=9,
        )
        ax.grid(True, alpha=0.3)
        ax.set_xlim(float(times[0]) - 0.4, float(times[-1]) + 0.4)
        ax.set_ylim(lo - pad, hi + pad)
    for ax in flat[len(rows) :]:
        ax.axis("off")
    for ax in axes[:, 0]:
        ax.set_ylabel("power (kW)")
    for ax in axes[-1, :]:
        ax.set_xlabel("hour from day-1 00:00")
    flat[0].legend(fontsize=7, loc="upper left", framealpha=0.92)
    fig.suptitle("Kernel = prior: synthetic two-day PV power", fontsize=12)
    if output_png:
        destination = Path(output_png)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(destination, dpi=120)
    if show:
        plt.show()
    plt.close(fig)
    return fig


def latent_pv_power(
    t,
    *,
    peak_kw: float = TOY_DEFAULTS["peak_kw"],
    cloud_center: float = TOY_DEFAULTS["cloud_center"],
    cloud_width: float = TOY_DEFAULTS["cloud_width"],
    cloud_depth: float = TOY_DEFAULTS["cloud_depth"],
) -> np.ndarray:
    """Clear-sky sine bell on [06:00, 18:00], with one Gaussian cloud on day 2.

    ``t`` is hours from day-1 00:00. The bell is ``peak * sin(pi * (hour-6)/12) ** 1.5``
    inside daylight and 0 at night. The cloud multiplies that bell by
    ``1 - depth * exp(-0.5 * ((t - center) / width) ** 2)``.
    """
    times = _as_1d("t", t)
    peak = _positive("peak_kw", peak_kw)
    center = float(cloud_center)
    if not math.isfinite(center):
        raise ValueError("cloud_center must be finite")
    width = _positive("cloud_width", cloud_width)
    depth = float(cloud_depth)
    if not math.isfinite(depth) or depth < 0.0 or depth > 1.0:
        raise ValueError("cloud_depth must be in [0, 1]")
    hour = np.mod(times, 24.0)
    daylight = (hour >= 6.0) & (hour <= 18.0)
    clear = np.zeros(times.size)
    fraction = (hour[daylight] - 6.0) / 12.0
    clear[daylight] = peak * np.sin(np.pi * fraction) ** 1.5
    dip = np.exp(-0.5 * ((times - center) / width) ** 2)
    return clear * (1.0 - depth * dip)


def synthetic_pv_series(**overrides) -> dict:
    """Two-day 15-minute PV series. Day-1 [gap_start, gap_end) is the test gap.

    Measurement noise is i.i.d. Gaussian and is not clipped, so nights can be
    slightly negative. The seed fixes the noise draw. MATLAB reads the CSV this
    generator writes; it does not redraw the noise (the RNG streams differ).
    """
    cfg = dict(TOY_DEFAULTS)
    cfg.update(overrides)
    n_days = int(cfg["n_days"])
    dt_hours = _positive("dt_hours", cfg["dt_hours"])
    if n_days < 1:
        raise ValueError("n_days must be >= 1")
    n_steps = int(round(n_days * 24.0 / dt_hours))
    if n_steps < 2 or abs(n_steps * dt_hours - n_days * 24.0) > 1e-9:
        raise ValueError("n_days * 24 must be an integer multiple of dt_hours")
    times = np.arange(n_steps, dtype=float) * dt_hours
    truth = latent_pv_power(
        times,
        peak_kw=cfg["peak_kw"],
        cloud_center=cfg["cloud_center"],
        cloud_width=cfg["cloud_width"],
        cloud_depth=cfg["cloud_depth"],
    )
    noise_kw = _nonnegative("noise_kw", cfg["noise_kw"])
    generator = np.random.default_rng(int(cfg["seed"]))
    observed = truth + generator.normal(0.0, noise_kw, size=times.size) if noise_kw > 0.0 else truth.copy()
    gap_start = float(cfg["gap_start"])
    gap_end = float(cfg["gap_end"])
    if not (math.isfinite(gap_start) and math.isfinite(gap_end)) or gap_end <= gap_start:
        raise ValueError("need a finite gap with gap_end > gap_start")
    test = (times >= gap_start) & (times < gap_end)
    if not np.any(test) or np.all(test):
        raise ValueError("gap must hold out some, but not all, samples")
    split = np.where(test, "test", "train")
    return {
        "t_hour": times,
        "power_kw": observed,
        "power_true_kw": truth,
        "split": split,
        "n": int(times.size),
        "n_train": int(np.count_nonzero(~test)),
        "n_test": int(np.count_nonzero(test)),
        "dt_hours": dt_hours,
        "n_days": n_days,
        "peak_kw": float(cfg["peak_kw"]),
        "noise_kw": noise_kw,
        "seed": int(cfg["seed"]),
        "gap_start": gap_start,
        "gap_end": gap_end,
        "cloud_center": float(cfg["cloud_center"]),
        "cloud_width": float(cfg["cloud_width"]),
        "cloud_depth": float(cfg["cloud_depth"]),
    }


def write_pv_csv(path, series: dict) -> None:
    """Write ``t_hour,power_kw,power_true_kw,split``."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        handle.write("t_hour,power_kw,power_true_kw,split\n")
        for t_hour, power, truth, split in zip(
            series["t_hour"], series["power_kw"], series["power_true_kw"], series["split"]
        ):
            handle.write(f"{float(t_hour):.2f},{float(power):.8f},{float(truth):.8f},{split}\n")


def read_pv_csv(path) -> dict:
    """Read the toy CSV written by :func:`write_pv_csv`."""
    times: list[float] = []
    power: list[float] = []
    truth: list[float] = []
    split: list[str] = []
    with open(path, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("empty CSV")
        fields = [name.strip() for name in reader.fieldnames]
        required = ("t_hour", "power_kw", "power_true_kw", "split")
        if tuple(fields) != required:
            raise ValueError(f"expected columns {required}, got {fields}")
        for row in reader:
            try:
                t_hour = float(row["t_hour"])
                y_value = float(row["power_kw"])
                truth_value = float(row["power_true_kw"])
                label = row["split"].strip()
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"bad row {row}") from exc
            if label not in ("train", "test"):
                raise ValueError(f"split must be train or test, got {label}")
            if not (math.isfinite(t_hour) and math.isfinite(y_value) and math.isfinite(truth_value)):
                raise ValueError(f"non-finite row {row}")
            times.append(t_hour)
            power.append(y_value)
            truth.append(truth_value)
            split.append(label)
    if not times:
        raise ValueError("empty CSV")
    return {
        "t_hour": np.array(times),
        "power_kw": np.array(power),
        "power_true_kw": np.array(truth),
        "split": np.array(split),
        "n": len(times),
        "n_train": split.count("train"),
        "n_test": split.count("test"),
    }


def sklearn_posterior(t, y, t_pred, kernel, *, jitter: float = 1e-10, normalize_y: bool = True):
    """Same posterior from scikit-learn, for a numerical cross-check.

    Returns ``(mean, std, log_marginal_likelihood_normalized)``. ``std`` includes
    white noise, matching :func:`gpr_posterior`. Raises ``ImportError`` if
    scikit-learn is not installed.
    """
    try:
        from sklearn.gaussian_process import GaussianProcessRegressor
        from sklearn.gaussian_process.kernels import ConstantKernel, ExpSineSquared, RBF, WhiteKernel
    except ImportError as exc:
        raise ImportError("scikit-learn is not installed") from exc

    parts = normalize_kernel(kernel)
    sk_kernel = None
    for comp in parts:
        name = comp["name"]
        if name == "white":
            if comp["variance"] == 0.0:
                continue
            term = WhiteKernel(noise_level=comp["variance"], noise_level_bounds="fixed")
        elif name == "rbf":
            term = ConstantKernel(comp["variance"], constant_value_bounds="fixed") * RBF(
                length_scale=comp["length_scale"], length_scale_bounds="fixed"
            )
        elif name == "periodic":
            term = ConstantKernel(comp["variance"], constant_value_bounds="fixed") * ExpSineSquared(
                length_scale=comp["length_scale"],
                periodicity=comp["period"],
                length_scale_bounds="fixed",
                periodicity_bounds="fixed",
            )
        else:
            term = (
                ConstantKernel(comp["variance"], constant_value_bounds="fixed")
                * RBF(length_scale=comp["length_scale"], length_scale_bounds="fixed")
                * ExpSineSquared(
                    length_scale=comp["periodic_length_scale"],
                    periodicity=comp["period"],
                    length_scale_bounds="fixed",
                    periodicity_bounds="fixed",
                )
            )
        sk_kernel = term if sk_kernel is None else sk_kernel + term
    if sk_kernel is None:
        raise ValueError("sklearn_posterior needs a non-zero kernel")
    model = GaussianProcessRegressor(
        kernel=sk_kernel,
        optimizer=None,
        normalize_y=normalize_y,
        alpha=float(jitter),
    )
    t_train = _as_1d("t", t)
    y_train = _as_1d("y", y)
    query = _as_1d("t_pred", t_pred)
    model.fit(t_train.reshape(-1, 1), y_train)
    mean, std = model.predict(query.reshape(-1, 1), return_std=True)
    return (
        np.asarray(mean, dtype=float).reshape(-1),
        np.asarray(std, dtype=float).reshape(-1),
        float(model.log_marginal_likelihood_value_),
    )
