"""Step-response metrics and a scalar PID tuning objective.

The closed-loop simulation matches ``tools/pid-step-compare`` and
``matlab/pid_step_metrics.m``:

1. Build a strictly proper plant (second-order, FOPDT, or numerator/denominator).
2. Place one parallel PID, with a filtered derivative, in unity negative feedback.
3. Integrate the loop with fixed-step RK4 from zero initial conditions.
4. Measure overshoot, 10%–90% rise time, settling time, steady-state error,
   and the integral indices IAE, ISE, and ITAE.
5. Wrap those numbers as one finite scalar that ``scipy.optimize``, a grid
   search, or a small Bayesian optimizer can minimize.

Controller (MATLAB parallel ``pid`` form)::

    C(s) = Kp + Ki/s + Kd * (kd_n * s) / (s + kd_n)

Dead time is an integer number of input-delay steps (half away from zero).
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

PLANT_FORMS = ("second_order", "fopdt", "tf")
CRITERIA = ("iae", "ise", "itae", "weighted")
WEIGHT_KEYS = ("iae", "ise", "itae", "mp_pct", "tr", "ts", "ess")
_WEIGHT_ALIASES = {
    "iae": "iae",
    "ise": "ise",
    "itae": "itae",
    "mppct": "mp_pct",
    "mp": "mp_pct",
    "overshoot": "mp_pct",
    "tr": "tr",
    "risetime": "tr",
    "ts": "ts",
    "settlingtime": "ts",
    "ess": "ess",
    "steadystateerror": "ess",
}
MAX_ORDER = 8
_DT_RATE_LIMIT = 2.0
_TAIL_FRACTION = 0.05
_RISE_LOW = 0.10
_RISE_HIGH = 0.90
_GP_LENGTH = 0.35
_GP_NOISE = 1e-6
_DEFAULT_PENALTY = 1.0e6

# Classroom plant: three equal lags. Open-loop stable, closed-loop PID tuning
# is not trivial, and the coefficients are fully synthetic.
DEFAULT_PLANT = {
    "form": "tf",
    "k": 1.0,
    "wn": 1.0,
    "zeta": 1.0,
    "tau": 1.0,
    "theta": 0.0,
    "num": [1.0],
    "den": [1.0, 3.0, 3.0, 1.0],
}
DEFAULT_PID = {"name": "PID", "kp": 1.0, "ki": 0.5, "kd": 0.2}

_PRESETS = {
    "iae": {"iae": 1.0},
    "ise": {"ise": 1.0},
    "itae": {"itae": 1.0},
    "weighted": {"itae": 1.0, "mp_pct": 0.02, "ts": 0.15, "ess": 5.0},
}

_CURVE_COLORS = {
    "baseline": "#1f4e79",
    "grid": "#c0392b",
    "bayes": "#3d7a6a",
    "local": "#e67e22",
}
_FALLBACK_COLORS = ("#1f4e79", "#c0392b", "#3d7a6a", "#e67e22", "#6c3483")


@dataclass
class StepMetrics:
    """One step response, reduced to the classroom performance numbers.

    ``tr`` is the 10%–90% rise time of ``y_final``. ``mp_pct`` is percent
    overshoot relative to ``y_final``. ``ts`` is the ±``settle_pct`` settling
    time. ``ess`` is ``setpoint - y_final``. ``iae``, ``ise``, and ``itae``
    integrate ``setpoint - y(t)`` with the trapezoidal rule on the recorded
    samples. ``settled`` is true when ``ts`` is finite.
    """

    name: str
    kp: float
    ki: float
    kd: float
    tr: float
    mp_pct: float
    ts: float
    ess: float
    iae: float
    ise: float
    itae: float
    y_final: float
    y_peak: float
    peak_time: float
    stable: bool
    settled: bool


@dataclass
class StepMetricsResult:
    """Simulated step and its metrics.

    ``y``, ``u``, and ``error`` share the shape of ``time``. ``error`` is
    ``setpoint - y``. ``plant['num']`` and ``plant['den']`` are the coefficients
    that were simulated (highest power first).
    """

    time: np.ndarray
    y: np.ndarray
    u: np.ndarray
    error: np.ndarray
    setpoint: float
    metrics: StepMetrics
    plant: dict
    t_final: float
    dt: float
    kd_n: float
    settle_pct: float


@dataclass
class SearchResult:
    """Minimization trace for grid search or Bayesian expected improvement.

    ``best_x`` is ``[kp, ki, kd]``. ``history_*`` is in evaluation order.
    ``best_so_far`` is the running minimum of ``history_cost``.
    """

    method: str
    best_x: np.ndarray
    best_cost: float
    history_x: np.ndarray
    history_cost: np.ndarray
    best_so_far: np.ndarray
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]]
    n_eval: int
    seed: int | None
    backend: str


class PidObjective:
    """Scalar ``J(kp, ki, kd)`` with the same simulation options on every call.

    Call ``objective([kp, ki, kd])`` or ``objective(kp, ki, kd)``. Both return
    a finite float. Unstable or non-finite responses return ``penalty`` instead
    of an integral, so a derivative-free optimizer can keep running.
    ``detail`` returns that float plus the full :class:`StepMetricsResult`.
    """

    def __init__(
        self,
        plant: dict,
        *,
        criterion: str,
        weights: dict[str, float],
        t_final: float,
        dt: float,
        setpoint: float,
        kd_n: float,
        settle_pct: float,
        penalty: float,
    ) -> None:
        self.plant = plant
        self.criterion = criterion
        self.weights = weights
        self.t_final = t_final
        self.dt = dt
        self.setpoint = setpoint
        self.kd_n = kd_n
        self.settle_pct = settle_pct
        self.penalty = penalty
        self.last_cost: float | None = None
        self.last_result: StepMetricsResult | None = None

    def detail(self, x: object, ki: float | None = None, kd: float | None = None) -> tuple[float, StepMetricsResult]:
        """Simulate one gain vector and return ``(cost, result)``."""

        kp, ki_value, kd_value = _as_gains(x, ki, kd)
        result = pid_step_metrics(
            self.plant,
            {"kp": kp, "ki": ki_value, "kd": kd_value},
            t_final=self.t_final,
            dt=self.dt,
            setpoint=self.setpoint,
            kd_n=self.kd_n,
            settle_pct=self.settle_pct,
        )
        cost = scalar_objective(
            result.metrics,
            self.weights,
            penalty=self.penalty,
            t_final=self.t_final,
        )
        self.last_cost = cost
        self.last_result = result
        return cost, result

    def __call__(self, x: object, ki: float | None = None, kd: float | None = None) -> float:
        cost, _ = self.detail(x, ki, kd)
        return cost


def step_response_metrics(
    time: Sequence[float] | np.ndarray,
    y: Sequence[float] | np.ndarray,
    *,
    setpoint: float = 1.0,
    settle_pct: float = 2.0,
    name: str = "",
    kp: float = float("nan"),
    ki: float = float("nan"),
    kd: float = float("nan"),
) -> StepMetrics:
    """Metrics of a recorded step response.

    ``time`` must be strictly increasing and the same length as ``y``. The
    integral indices use the trapezoidal rule. Definitions match
    ``pid_step_compare`` for rise time, overshoot, settling time, and
    steady-state error; IAE, ISE, and ITAE are added here.
    """

    time_arr = np.asarray(time, dtype=float).ravel()
    y_arr = np.asarray(y, dtype=float).ravel()
    setpoint = float(setpoint)
    settle_pct = float(settle_pct)
    kp = float(kp)
    ki = float(ki)
    kd = float(kd)
    if time_arr.size < 2 or time_arr.size != y_arr.size:
        raise ValueError("time and y must have the same length, with at least 2 samples")
    if np.any(np.diff(time_arr) <= 0) or not np.all(np.isfinite(time_arr)):
        raise ValueError("time must be finite and strictly increasing")
    if not np.isfinite(setpoint):
        raise ValueError("setpoint must be a finite number")
    if not np.isfinite(settle_pct) or not 0 < settle_pct <= 100:
        raise ValueError("settle_pct must be in the interval (0, 100]")
    return _metrics_from_samples(time_arr, y_arr, setpoint, settle_pct, name, kp, ki, kd)


def pid_step_metrics(
    plant: Mapping | str | Path | None = None,
    pid: Mapping | Sequence | np.ndarray | str | Path | None = None,
    *,
    t_final: float = 20.0,
    dt: float = 0.01,
    setpoint: float = 1.0,
    kd_n: float = 10.0,
    settle_pct: float = 2.0,
) -> StepMetricsResult:
    """Simulate one PID step and return the response plus performance metrics.

    ``plant`` and ``pid`` may be mappings or CSV paths. ``None`` uses the
    classroom defaults (``1/(s+1)^3`` and ``Kp=1``, ``Ki=0.5``, ``Kd=0.2``).
    Name-value options match the MATLAB arguments.
    """

    spec = _normalize_plant(plant)
    gains = _normalize_pid(pid)
    t_final = float(t_final)
    dt = float(dt)
    setpoint = float(setpoint)
    kd_n = float(kd_n)
    settle_pct = float(settle_pct)
    _validate_simulation(t_final, dt, setpoint, kd_n, settle_pct)
    time, y, u = _simulate(spec, gains["kp"], gains["ki"], gains["kd"], t_final, dt, setpoint, kd_n)
    metrics = _metrics_from_samples(
        time,
        y,
        setpoint,
        settle_pct,
        gains["name"],
        gains["kp"],
        gains["ki"],
        gains["kd"],
    )
    error = setpoint - y
    return StepMetricsResult(
        time=time,
        y=y,
        u=u,
        error=error,
        setpoint=setpoint,
        metrics=metrics,
        plant=spec,
        t_final=t_final,
        dt=dt,
        kd_n=kd_n,
        settle_pct=settle_pct,
    )


def make_pid_objective(
    plant: Mapping | str | Path | None = None,
    *,
    criterion: str = "itae",
    weights: Mapping[str, float] | None = None,
    t_final: float = 20.0,
    dt: float = 0.02,
    setpoint: float = 1.0,
    kd_n: float = 10.0,
    settle_pct: float = 2.0,
    penalty: float = _DEFAULT_PENALTY,
) -> PidObjective:
    """Build a callable scalar objective for an external optimizer.

    ``criterion`` selects a preset when ``weights`` is omitted: ``iae``,
    ``ise``, ``itae``, or ``weighted``. Passing ``weights`` replaces the
    preset entirely. Keys are ``iae``, ``ise``, ``itae``, ``mp_pct``, ``tr``,
    ``ts``, and ``ess``. The ``ess`` term uses the absolute steady-state error.
    If rise time or settling time is NaN, that term uses ``t_final``.
    """

    spec = _normalize_plant(plant)
    criterion_name, full_weights = _resolve_weights(criterion, weights)
    t_final = float(t_final)
    dt = float(dt)
    setpoint = float(setpoint)
    kd_n = float(kd_n)
    settle_pct = float(settle_pct)
    penalty = float(penalty)
    _validate_simulation(t_final, dt, setpoint, kd_n, settle_pct)
    if not np.isfinite(penalty) or penalty <= 0:
        raise ValueError("penalty must be a positive finite number")
    return PidObjective(
        spec,
        criterion=criterion_name,
        weights=full_weights,
        t_final=t_final,
        dt=dt,
        setpoint=setpoint,
        kd_n=kd_n,
        settle_pct=settle_pct,
        penalty=penalty,
    )


def scalar_objective(
    metrics: StepMetrics,
    weights: Mapping[str, float],
    *,
    penalty: float = _DEFAULT_PENALTY,
    t_final: float,
) -> float:
    """Map one metrics record to a finite scalar. Unstable records return ``penalty``."""

    if not metrics.stable:
        return float(penalty)
    total = 0.0
    for key, weight in weights.items():
        if weight == 0:
            continue
        value = _term_value(metrics, key, t_final)
        if not np.isfinite(value):
            return float(penalty)
        total += float(weight) * float(value)
    if not np.isfinite(total):
        return float(penalty)
    return float(total)


def grid_search_pid(
    objective: PidObjective,
    *,
    bounds: Sequence[Sequence[float]] | np.ndarray | None = None,
    n_per_axis: int | Sequence[int] = (5, 4, 4),
) -> SearchResult:
    """Evaluate a regular grid and keep the lowest objective value.

    ``bounds`` is three ``(low, high)`` pairs for ``kp``, ``ki``, and ``kd``.
    ``n_per_axis`` is one integer or three counts. An axis with ``low == high``
    or a count of 1 contributes that single endpoint. The loop order is kp,
    then ki, then kd (kd changes fastest).
    """

    box = _normalize_bounds(bounds)
    counts = _normalize_counts(n_per_axis)
    axes = [_axis_values(box[i][0], box[i][1], counts[i]) for i in range(3)]
    history_x: list[list[float]] = []
    history_cost: list[float] = []
    for kp in axes[0]:
        for ki in axes[1]:
            for kd in axes[2]:
                cost = float(objective([kp, ki, kd]))
                history_x.append([float(kp), float(ki), float(kd)])
                history_cost.append(cost)
    return _pack_search("grid", history_x, history_cost, box, seed=None, backend="grid")


def bayes_optimize_pid(
    objective: PidObjective,
    *,
    bounds: Sequence[Sequence[float]] | np.ndarray | None = None,
    n_init: int = 6,
    n_iter: int = 8,
    seed: int = 0,
    xi: float = 0.01,
    n_candidates: int = 6,
    backend: str = "builtin",
) -> SearchResult:
    """Minimize the objective with Bayesian expected improvement.

    ``backend='builtin'`` is a classroom Gaussian process: Halton initial
    design, squared-exponential kernel, and expected improvement on a
    ``n_candidates`` grid in the unit cube. It uses only NumPy, and the same
    formulas are implemented in ``bayes_optimize_pid.m``.

    ``backend='bayes_opt'`` calls the optional third-party package
    ``bayesian-optimization`` (imported as ``bayes_opt``). ``backend='auto'``
    uses that package when it is installed, and the builtin GP otherwise.
    """

    box = _normalize_bounds(bounds)
    n_init = int(n_init)
    n_iter = int(n_iter)
    seed = int(seed)
    xi = float(xi)
    n_candidates = int(n_candidates)
    if n_init < 1:
        raise ValueError("n_init must be >= 1")
    if n_iter < 0:
        raise ValueError("n_iter must be >= 0")
    if seed < 0:
        raise ValueError("seed must be >= 0")
    if not np.isfinite(xi) or xi < 0:
        raise ValueError("xi must be finite and >= 0")
    if n_candidates < 2:
        raise ValueError("n_candidates must be >= 2")
    chosen = _resolve_backend(backend)
    if chosen == "bayes_opt":
        return _bayes_opt_backend(objective, box, n_init, n_iter, seed)
    return _builtin_bayes(objective, box, n_init, n_iter, seed, xi, n_candidates)


def format_metrics_table(
    metrics: Sequence[StepMetrics],
    costs: Sequence[float] | None = None,
) -> str:
    """Text table of the step metrics. ``costs`` adds the scalar objective column."""

    header = (
        f"{'name':<12} {'kp':>8} {'ki':>8} {'kd':>8} "
        f"{'tr':>8} {'Mp%':>8} {'ts':>8} {'ess':>8} "
        f"{'IAE':>8} {'ISE':>8} {'ITAE':>8}"
    )
    if costs is not None:
        header += f" {'cost':>8}"
        if len(costs) != len(metrics):
            raise ValueError("costs must have one value per metrics row")
    lines = [header]
    for index, row in enumerate(metrics):
        line = (
            f"{row.name:<12} {row.kp:8.3f} {row.ki:8.3f} {row.kd:8.3f} "
            f"{_fmt_num(row.tr)} {_fmt_num(row.mp_pct)} {_fmt_num(row.ts)} {_fmt_num(row.ess)} "
            f"{_fmt_num(row.iae)} {_fmt_num(row.ise)} {_fmt_num(row.itae)}"
        )
        if costs is not None:
            line += f" {_fmt_num(float(costs[index]))}"
        lines.append(line)
    return "\n".join(lines)


def render_tuning_figure(
    curves: Sequence[StepMetricsResult],
    searches: Sequence[SearchResult],
    *,
    criterion: str,
    output_png: str | Path | None = None,
    show: bool = False,
) -> object | None:
    """Draw step responses and the running-best objective trace.

    ``curves`` are the responses to compare (baseline and search winners).
    ``searches`` supply ``best_so_far``. The figure uses English labels.
    """

    import matplotlib.pyplot as plt

    if len(curves) == 0:
        raise ValueError("curves must contain at least one response")
    png_text = None if output_png is None or str(output_png).strip() == "" else str(output_png)
    style = {
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.labelsize": 11,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": "#444444",
    }
    with plt.rc_context(style):
        fig, axes = plt.subplots(2, 1, figsize=(10.2, 6.8))
        ax_y, ax_j = axes
        for index, curve in enumerate(curves):
            color = _curve_color(curve.metrics.name, index)
            label = (
                f"{curve.metrics.name}  "
                f"Kp={curve.metrics.kp:.3g}, Ki={curve.metrics.ki:.3g}, Kd={curve.metrics.kd:.3g}"
            )
            y_plot = np.array(curve.y, dtype=float, copy=True)
            y_plot[~np.isfinite(y_plot)] = np.nan
            ax_y.plot(curve.time, y_plot, color=color, linewidth=1.8, label=label)
        setpoint = float(curves[0].setpoint)
        ax_y.axhline(setpoint, color="#666666", linestyle=":", linewidth=1.1, label="Setpoint")
        _focus_ylim(ax_y, [curve.y for curve in curves], [curve.metrics.stable for curve in curves], setpoint)
        ax_y.set_title(f"PID step response ({criterion} objective)")
        ax_y.set_xlabel("Time (s)")
        ax_y.set_ylabel("Output y")
        ax_y.grid(True, color="#d0d0d0", linewidth=0.6)
        ax_y.set_axisbelow(True)
        ax_y.legend(loc="best", frameon=True, edgecolor="#cccccc", fontsize=9)

        for index, search in enumerate(searches):
            color = _curve_color(search.method, index)
            evals = np.arange(1, search.best_so_far.size + 1)
            ax_j.plot(
                evals,
                search.best_so_far,
                color=color,
                linewidth=1.8,
                marker="o",
                markersize=3.5,
                label=_search_label(search),
            )
        ax_j.set_title("Best objective so far")
        ax_j.set_xlabel("Evaluation")
        ax_j.set_ylabel("Best cost so far")
        ax_j.grid(True, color="#d0d0d0", linewidth=0.6)
        ax_j.set_axisbelow(True)
        if len(searches) > 0:
            ax_j.legend(loc="best", frameon=True, edgecolor="#cccccc")
        fig.tight_layout()
        if png_text is not None:
            destination = Path(png_text)
            destination.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(destination, dpi=150, bbox_inches="tight")
        if show:
            plt.show()
            return fig
        plt.close(fig)
        return None


def _search_label(search: SearchResult) -> str:
    if search.method == "grid":
        return "grid search"
    if search.method == "bayes" and search.backend == "builtin":
        return "Bayesian EI"
    if search.method == "bayes":
        return f"Bayesian EI ({search.backend})"
    return search.method


def _curve_color(name: str, index: int) -> str:
    key = str(name).strip().lower()
    if key in _CURVE_COLORS:
        return _CURVE_COLORS[key]
    return _FALLBACK_COLORS[index % len(_FALLBACK_COLORS)]


def _focus_ylim(ax: object, series: Sequence[np.ndarray], stable: Sequence[bool], reference: float) -> None:
    kept = []
    for column, is_stable in zip(series, stable, strict=True):
        if is_stable and np.all(np.isfinite(column)):
            kept.append(np.asarray(column, dtype=float).ravel())
    if not kept:
        return
    stacked = np.concatenate(kept)
    low = min(float(np.min(stacked)), 0.0, reference)
    high = max(float(np.max(stacked)), 0.0, reference)
    span = max(high - low, 0.5)
    ax.set_ylim(low - 0.08 * span, high + 0.18 * span)


def _pack_search(
    method: str,
    history_x: Sequence[Sequence[float]],
    history_cost: Sequence[float],
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    *,
    seed: int | None,
    backend: str,
) -> SearchResult:
    costs = np.asarray(history_cost, dtype=float)
    points = np.asarray(history_x, dtype=float)
    if costs.size == 0:
        raise ValueError("search evaluated no points")
    best_index = int(np.argmin(costs))
    return SearchResult(
        method=method,
        best_x=points[best_index].copy(),
        best_cost=float(costs[best_index]),
        history_x=points,
        history_cost=costs,
        best_so_far=np.minimum.accumulate(costs),
        bounds=bounds,
        n_eval=int(costs.size),
        seed=seed,
        backend=backend,
    )


def _resolve_backend(backend: str) -> str:
    name = str(backend).strip().lower().replace("-", "_")
    if name == "auto":
        return "bayes_opt" if _bayes_opt_available() else "builtin"
    if name not in {"builtin", "bayes_opt"}:
        raise ValueError("backend must be 'builtin', 'bayes_opt', or 'auto'")
    return name


def _bayes_opt_available() -> bool:
    try:
        import bayes_opt  # noqa: F401
    except ImportError:
        return False
    return True


def _builtin_bayes(
    objective: PidObjective,
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    n_init: int,
    n_iter: int,
    seed: int,
    xi: float,
    n_candidates: int,
) -> SearchResult:
    unit = _halton_points(n_init, seed)
    history_x = [_from_unit(unit[i], bounds) for i in range(n_init)]
    history_cost = [float(objective(point)) for point in history_x]
    candidates = _candidate_grid(n_candidates)
    for _ in range(n_iter):
        pick = _ei_argmax(np.asarray(history_x, dtype=float), np.asarray(history_cost, dtype=float), candidates, bounds, xi)
        point = _from_unit(candidates[pick], bounds)
        history_x.append(point)
        history_cost.append(float(objective(point)))
    return _pack_search("bayes", history_x, history_cost, bounds, seed=seed, backend="builtin")


def _bayes_opt_backend(
    objective: PidObjective,
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    n_init: int,
    n_iter: int,
    seed: int,
) -> SearchResult:
    try:
        from bayes_opt import BayesianOptimization
    except ImportError as exc:
        raise ImportError(
            "backend 'bayes_opt' needs the bayesian-optimization package "
            "(pip install bayesian-optimization). Use backend='builtin' for the "
            "classroom GP-EI optimizer."
        ) from exc

    history_x: list[list[float]] = []
    history_cost: list[float] = []

    def wrapped(kp: float, ki: float, kd: float) -> float:
        point = [float(kp), float(ki), float(kd)]
        cost = float(objective(point))
        history_x.append(point)
        history_cost.append(cost)
        return -cost

    pbounds = {
        "kp": bounds[0],
        "ki": bounds[1],
        "kd": bounds[2],
    }
    try:
        optimizer = BayesianOptimization(
            f=wrapped,
            pbounds=pbounds,
            random_state=seed,
            verbose=0,
            allow_duplicate_points=True,
        )
    except TypeError:
        optimizer = BayesianOptimization(
            f=wrapped,
            pbounds=pbounds,
            random_state=seed,
            verbose=0,
        )
    optimizer.maximize(init_points=n_init, n_iter=n_iter)
    if len(history_cost) == 0:
        raise RuntimeError("bayes_opt finished without evaluating the objective")
    return _pack_search("bayes", history_x, history_cost, bounds, seed=seed, backend="bayes_opt")


def _halton(index: int, base: int) -> float:
    value = 0.0
    fraction = 1.0 / base
    while index > 0:
        value += fraction * (index % base)
        index //= base
        fraction /= base
    return value


def _halton_points(n: int, seed: int) -> np.ndarray:
    """``n`` points in the unit cube. ``seed`` shifts the Halton start index."""

    start = 1 + int(seed) * int(n)
    bases = (2, 3, 5)
    points = np.empty((n, 3), dtype=float)
    for i in range(n):
        idx = start + i
        for dim, base in enumerate(bases):
            points[i, dim] = _halton(idx, base)
    return points


def _candidate_grid(n_candidates: int) -> np.ndarray:
    axis = np.linspace(0.0, 1.0, n_candidates)
    mesh = np.meshgrid(axis, axis, axis, indexing="ij")
    return np.stack([item.ravel() for item in mesh], axis=1)


def _from_unit(
    unit: np.ndarray,
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
) -> list[float]:
    point = []
    for dim in range(3):
        low, high = bounds[dim]
        coordinate = float(unit[dim])
        coordinate = min(max(coordinate, 0.0), 1.0)
        point.append(low + coordinate * (high - low))
    return point


def _to_unit(
    points: np.ndarray,
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
) -> np.ndarray:
    unit = np.empty_like(points, dtype=float)
    for dim in range(3):
        low, high = bounds[dim]
        span = high - low
        if span == 0:
            unit[:, dim] = 0.0
        else:
            unit[:, dim] = (points[:, dim] - low) / span
    return unit


def _ei_argmax(
    points: np.ndarray,
    costs: np.ndarray,
    candidates: np.ndarray,
    bounds: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    xi: float,
) -> int:
    unit_x = _to_unit(points, bounds)
    mu, sigma = _gp_predict(unit_x, costs, candidates)
    best = float(np.min((costs - np.mean(costs)) / _cost_scale(costs)))
    # ``mu`` and ``sigma`` are in the normalized-cost units used by ``_gp_predict``.
    delta = best - mu - xi
    ei = np.zeros(candidates.shape[0], dtype=float)
    mask = sigma > 1e-10
    if np.any(mask):
        z = delta[mask] / sigma[mask]
        ei[mask] = delta[mask] * _norm_cdf(z) + sigma[mask] * _norm_pdf(z)
        ei[mask] = np.maximum(ei[mask], 0.0)
    if not np.any(ei > 0):
        return int(np.argmin(mu))
    return int(np.argmax(ei))


def _cost_scale(costs: np.ndarray) -> float:
    if costs.size < 2:
        return 1.0
    scale = float(np.std(costs, ddof=1))
    if not np.isfinite(scale) or scale < 1e-12:
        return 1.0
    return scale


def _gp_predict(unit_x: np.ndarray, costs: np.ndarray, unit_cand: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Posterior mean and standard deviation in normalized cost units."""

    scale = _cost_scale(costs)
    yn = (costs - float(np.mean(costs))) / scale
    n = yn.size
    gram = _rbf(unit_x, unit_x) + _GP_NOISE * np.eye(n)
    chol = _chol_with_jitter(gram)
    alpha = np.linalg.solve(chol.T, np.linalg.solve(chol, yn))
    kstar = _rbf(unit_x, unit_cand)
    mu = kstar.T @ alpha
    solved = np.linalg.solve(chol, kstar)
    variance = 1.0 - np.sum(solved * solved, axis=0)
    sigma = np.sqrt(np.maximum(variance, 0.0))
    return mu, sigma


def _chol_with_jitter(gram: np.ndarray) -> np.ndarray:
    jitter = 0.0
    eye = np.eye(gram.shape[0])
    last_error: Exception | None = None
    for _ in range(6):
        try:
            return np.linalg.cholesky(gram + jitter * eye)
        except np.linalg.LinAlgError as exc:
            last_error = exc
            jitter = 1e-10 if jitter == 0.0 else jitter * 10.0
    raise np.linalg.LinAlgError("GP covariance is not positive definite") from last_error


def _rbf(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    distance = left[:, None, :] - right[None, :, :]
    return np.exp(-0.5 * np.sum(distance * distance, axis=2) / (_GP_LENGTH ** 2))


def _norm_cdf(z: np.ndarray) -> np.ndarray:
    arr = np.asarray(z, dtype=float)
    flat = np.array([0.5 * (1.0 + math.erf(float(item) / math.sqrt(2.0))) for item in arr.ravel()])
    return flat.reshape(arr.shape)


def _norm_pdf(z: np.ndarray) -> np.ndarray:
    arr = np.asarray(z, dtype=float)
    return np.exp(-0.5 * arr * arr) / math.sqrt(2.0 * math.pi)


def _term_value(metrics: StepMetrics, key: str, t_final: float) -> float:
    if key == "iae":
        return metrics.iae
    if key == "ise":
        return metrics.ise
    if key == "itae":
        return metrics.itae
    if key == "mp_pct":
        return metrics.mp_pct
    if key == "tr":
        return metrics.tr if np.isfinite(metrics.tr) else float(t_final)
    if key == "ts":
        return metrics.ts if np.isfinite(metrics.ts) else float(t_final)
    if key == "ess":
        return abs(metrics.ess)
    raise ValueError(f"unknown weight: {key}")


def _resolve_weights(criterion: str, weights: Mapping[str, float] | None) -> tuple[str, dict[str, float]]:
    name = str(criterion).strip().lower()
    if name not in _PRESETS:
        joined = ", ".join(CRITERIA)
        raise ValueError(f"criterion must be one of: {joined}")
    if weights is None:
        chosen = dict(_PRESETS[name])
    elif isinstance(weights, Mapping):
        chosen = {}
        for key, value in weights.items():
            norm = _weight_key(key)
            number = float(value)
            if not np.isfinite(number) or number < 0:
                raise ValueError(f"weight {key} must be finite and >= 0")
            chosen[norm] = number
    else:
        raise TypeError("weights must be a mapping or None")
    full = {key: 0.0 for key in WEIGHT_KEYS}
    full.update(chosen)
    if sum(full.values()) <= 0:
        raise ValueError("at least one weight must be positive")
    return name, full


def _normalize_bounds(
    bounds: Sequence[Sequence[float]] | np.ndarray | None,
) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    if bounds is None:
        bounds = ((0.2, 4.0), (0.0, 2.0), (0.0, 1.5))
    arr = np.asarray(bounds, dtype=float)
    if arr.shape != (3, 2):
        raise ValueError("bounds must be three (low, high) pairs for kp, ki, kd")
    if not np.all(np.isfinite(arr)) or np.any(arr[:, 1] < arr[:, 0]):
        raise ValueError("each bound must be finite and high >= low")
    return (
        (float(arr[0, 0]), float(arr[0, 1])),
        (float(arr[1, 0]), float(arr[1, 1])),
        (float(arr[2, 0]), float(arr[2, 1])),
    )


def _normalize_counts(n_per_axis: int | Sequence[int]) -> tuple[int, int, int]:
    if isinstance(n_per_axis, (int, np.integer)):
        counts = (int(n_per_axis), int(n_per_axis), int(n_per_axis))
    else:
        values = [int(item) for item in n_per_axis]
        if len(values) != 3:
            raise ValueError("n_per_axis must be an integer or three counts")
        counts = (values[0], values[1], values[2])
    if any(item < 1 for item in counts):
        raise ValueError("n_per_axis must be >= 1")
    return counts


def _axis_values(low: float, high: float, count: int) -> np.ndarray:
    if count == 1 or high == low:
        return np.array([low], dtype=float)
    return np.linspace(low, high, count)


def _as_gains(x: object, ki: float | None, kd: float | None) -> tuple[float, float, float]:
    if ki is None and kd is None:
        arr = np.asarray(x, dtype=float).ravel()
        if arr.size != 3 or not np.all(np.isfinite(arr)):
            raise ValueError("pass a finite [kp, ki, kd] vector or three finite numbers")
        return float(arr[0]), float(arr[1]), float(arr[2])
    if ki is None or kd is None:
        raise ValueError("pass a finite [kp, ki, kd] vector or three finite numbers")
    kp = float(x)  # type: ignore[arg-type]
    ki_value = float(ki)
    kd_value = float(kd)
    if not np.isfinite(kp) or not np.isfinite(ki_value) or not np.isfinite(kd_value):
        raise ValueError("pass a finite [kp, ki, kd] vector or three finite numbers")
    return kp, ki_value, kd_value


def _fmt_num(value: float) -> str:
    if not np.isfinite(value):
        return f"{'nan':>8}"
    if abs(value) < 5e-4:
        value = 0.0
    return f"{value:8.3f}"


def _validate_simulation(t_final: float, dt: float, setpoint: float, kd_n: float, settle_pct: float) -> None:
    if not np.isfinite(t_final) or t_final <= 0:
        raise ValueError("t_final must be a positive finite number")
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError("dt must be a positive finite number")
    if not np.isfinite(setpoint):
        raise ValueError("setpoint must be a finite number")
    if not np.isfinite(kd_n) or kd_n <= 0:
        raise ValueError("kd_n must be a positive finite number")
    if not np.isfinite(settle_pct) or not 0 < settle_pct <= 100:
        raise ValueError("settle_pct must be in the interval (0, 100]")
    n_steps = _round_half_away(t_final / dt)
    if n_steps < 2:
        raise ValueError("t_final must cover at least 2 steps")
    if n_steps > 2_000_000:
        raise ValueError("t_final/dt is too large; increase dt or shorten t_final")


def _round_half_away(value: float) -> int:
    """Round half away from zero so delay and grid counts match MATLAB ``round``."""

    if value >= 0:
        return int(np.floor(value + 0.5))
    return int(np.ceil(value - 0.5))


def _norm_key(key: object) -> str:
    return re.sub(r"[\s_\-]", "", str(key).strip().lower())


def _weight_key(key: object) -> str:
    folded = _norm_key(key)
    if folded not in _WEIGHT_ALIASES:
        raise ValueError(f"unknown weight: {key}")
    return _WEIGHT_ALIASES[folded]


def _finite(name: str, value: object, default: float | None = None) -> float:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if default is None:
            raise ValueError(f"{name} is required")
        value = default
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not np.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"CSV not found: {path}")
    with path.open(newline="", encoding="utf-8-sig") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        if sample.strip() == "":
            raise ValueError(f"CSV is empty: {path}")
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(handle, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError(f"CSV is empty: {path}")
        rows: list[dict[str, str]] = []
        for raw in reader:
            if raw is None:
                continue
            cleaned = {
                ("" if key is None else str(key).strip()): "" if value is None else str(value).strip()
                for key, value in raw.items()
            }
            if all(value == "" for value in cleaned.values()):
                continue
            rows.append(cleaned)
    if not rows:
        raise ValueError(f"CSV has no data rows: {path}")
    return rows


def _lookup(row: Mapping[str, object], *keys: str) -> object | None:
    folded = {_norm_key(key): value for key, value in row.items()}
    for key in keys:
        if key in folded:
            return folded[key]
    return None


def _normalize_plant(plant: Mapping | str | Path | None) -> dict:
    if plant is None:
        raw: Mapping[str, object] = DEFAULT_PLANT
    elif isinstance(plant, (str, Path)):
        raw = _read_csv_rows(Path(plant))[0]
    elif isinstance(plant, Mapping):
        raw = plant
    else:
        raise TypeError("plant must be a mapping or a CSV path")

    form = str(_lookup(raw, "form") or "second_order").strip().lower()
    if form not in PLANT_FORMS:
        joined = ", ".join(PLANT_FORMS)
        raise ValueError(f"form must be one of: {joined}")

    k_gain = _finite("k", _lookup(raw, "k", "gain"), 1.0)
    wn = _finite("wn", _lookup(raw, "wn", "omegan"), 1.0)
    zeta = _finite("zeta", _lookup(raw, "zeta"), 1.0)
    tau = _finite("tau", _lookup(raw, "tau"), 1.0)
    theta = _finite("theta", _lookup(raw, "theta", "delay", "l"), 0.0)
    if theta < 0:
        raise ValueError("theta must be >= 0")

    if form == "second_order":
        if wn <= 0:
            raise ValueError("wn must be positive")
        num = [k_gain * wn * wn]
        den = [1.0, 2.0 * zeta * wn, wn * wn]
    elif form == "fopdt":
        if tau <= 0:
            raise ValueError("tau must be positive")
        num = [k_gain]
        den = [tau, 1.0]
    else:
        num_value = _lookup(raw, "num", "numerator")
        den_value = _lookup(raw, "den", "denominator")
        if num_value is None or den_value is None or (isinstance(num_value, str) and num_value.strip() == ""):
            raise ValueError("form 'tf' requires num and den coefficients")
        num = _coeff_list(num_value, "num")
        den = _coeff_list(den_value, "den")

    num_arr, den_arr = _prepare_coefficients(num, den)
    return {
        "form": form,
        "k": float(k_gain),
        "wn": float(wn),
        "zeta": float(zeta),
        "tau": float(tau),
        "theta": float(theta),
        "num": [float(value) for value in num_arr],
        "den": [float(value) for value in den_arr],
    }


def _coeff_list(value: object, name: str) -> list[float]:
    if isinstance(value, str):
        text = value.replace(",", " ").replace(";", " ")
        parts = [part for part in text.split() if part]
        if not parts:
            raise ValueError(f"{name} must be a coefficient vector")
        return [_finite(name, part) for part in parts]
    array = np.asarray(value, dtype=float).ravel()
    if array.size == 0 or not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must be a finite coefficient vector")
    return [float(item) for item in array]


def _prepare_coefficients(num: Sequence[float], den: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    num_arr = np.asarray(num, dtype=float).ravel()
    den_arr = np.asarray(den, dtype=float).ravel()
    if num_arr.size == 0 or den_arr.size == 0:
        raise ValueError("num and den must be non-empty")
    if not np.all(np.isfinite(num_arr)) or not np.all(np.isfinite(den_arr)):
        raise ValueError("num and den must be finite")
    while den_arr.size > 1 and den_arr[0] == 0:
        den_arr = den_arr[1:]
    while num_arr.size > 1 and num_arr[0] == 0:
        num_arr = num_arr[1:]
    if den_arr[0] == 0:
        raise ValueError("denominator leading coefficient must be nonzero")
    if num_arr.size >= den_arr.size:
        raise ValueError("plant must be strictly proper (numerator degree < denominator degree)")
    if den_arr.size - 1 > MAX_ORDER:
        raise ValueError(f"plant order must be <= {MAX_ORDER}")
    if den_arr.size < 2:
        raise ValueError("plant order must be at least 1")
    return num_arr, den_arr


def _auto_name(kp: float, ki: float, kd: float) -> str:
    if ki == 0 and kd == 0:
        return "P"
    if kd == 0:
        return "PI"
    if ki == 0:
        return "PD"
    return "PID"


def _normalize_pid(pid: Mapping | Sequence | np.ndarray | str | Path | None) -> dict:
    if pid is None:
        raw: Mapping | Sequence = DEFAULT_PID
    elif isinstance(pid, (str, Path)):
        raw = _read_csv_rows(Path(pid))[0]
    else:
        raw = pid

    if isinstance(raw, Mapping):
        kp = _finite("kp", _lookup(raw, "kp"))
        ki = _finite("ki", _lookup(raw, "ki"), 0.0)
        kd = _finite("kd", _lookup(raw, "kd"), 0.0)
        name_value = _lookup(raw, "name")
        name = "" if name_value is None else str(name_value).strip()
    elif isinstance(raw, (Sequence, np.ndarray)) and not isinstance(raw, (str, bytes)):
        arr = np.asarray(raw, dtype=float).ravel()
        if arr.size != 3:
            raise ValueError("a numeric PID must be [kp, ki, kd]")
        kp, ki, kd = (float(arr[0]), float(arr[1]), float(arr[2]))
        if not np.isfinite(kp) or not np.isfinite(ki) or not np.isfinite(kd):
            raise ValueError("kp, ki, and kd must be finite")
        name = ""
    else:
        raise TypeError("pid must be a mapping, a [kp, ki, kd] vector, or a CSV path")
    if name == "":
        name = _auto_name(kp, ki, kd)
    return {"name": name, "kp": kp, "ki": ki, "kd": kd}


def _transfer_to_ss(num: Sequence[float], den: Sequence[float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Controllable canonical form for a strictly proper transfer function."""

    num_arr = np.asarray(num, dtype=float).ravel().copy()
    den_arr = np.asarray(den, dtype=float).ravel().copy()
    num_arr = num_arr / den_arr[0]
    den_arr = den_arr / den_arr[0]
    order = den_arr.size - 1
    b_coeff = np.zeros(order, dtype=float)
    b_coeff[order - num_arr.size :] = num_arr
    a_mat = np.zeros((order, order), dtype=float)
    a_mat[0, :] = -den_arr[1:]
    if order > 1:
        a_mat[1:, :-1] = np.eye(order - 1)
    b_vec = np.zeros(order, dtype=float)
    b_vec[0] = 1.0
    return a_mat, b_vec, b_coeff


def _assert_step_size(a_mat: np.ndarray, dt: float, kd: float, kd_n: float) -> None:
    poles = np.linalg.eigvals(a_mat)
    rate = float(np.max(np.abs(poles))) if poles.size else 0.0
    if kd != 0.0:
        rate = max(rate, float(kd_n))
    if rate > 0 and dt * rate > _DT_RATE_LIMIT:
        raise ValueError(
            "dt is large for this plant or derivative filter. "
            f"Fastest rate is about {rate:.4g} rad/s; use dt < {_DT_RATE_LIMIT / rate:.4g} s."
        )


def _simulate(
    spec: dict,
    kp: float,
    ki: float,
    kd: float,
    t_final: float,
    dt: float,
    setpoint: float,
    kd_n: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    a_mat, b_vec, c_vec = _transfer_to_ss(spec["num"], spec["den"])
    _assert_step_size(a_mat, dt, kd, kd_n)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        return _simulate_one(
            a_mat,
            b_vec,
            c_vec,
            spec["theta"],
            dt,
            t_final,
            kp,
            ki,
            kd,
            kd_n,
            setpoint,
        )


def _simulate_one(
    a_mat: np.ndarray,
    b_vec: np.ndarray,
    c_vec: np.ndarray,
    theta: float,
    dt: float,
    t_final: float,
    kp: float,
    ki: float,
    kd: float,
    kd_n: float,
    setpoint: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n_steps = _round_half_away(t_final / dt)
    time = np.arange(n_steps + 1, dtype=float) * dt
    order = a_mat.shape[0]
    state = np.zeros(order + 2, dtype=float)
    n_delay = _round_half_away(theta / dt)
    buffer = np.zeros(n_delay, dtype=float)
    y = np.empty(time.size, dtype=float)
    u = np.empty(time.size, dtype=float)

    for index in range(time.size):
        y[index], u[index] = _output(state, c_vec, kp, ki, kd, kd_n, setpoint)
        if index == n_steps:
            break
        if not np.isfinite(y[index]) or not np.isfinite(u[index]) or not np.all(np.isfinite(state)):
            y[index:] = np.nan
            u[index:] = np.nan
            break
        if n_delay > 0:
            u_hold: float | None = float(buffer[0])
            buffer[:-1] = buffer[1:]
            buffer[-1] = u[index]
        else:
            u_hold = None
        state = _rk4(state, dt, a_mat, b_vec, c_vec, kp, ki, kd, kd_n, setpoint, u_hold)
    return time, y, u


def _output(
    state: np.ndarray,
    c_vec: np.ndarray,
    kp: float,
    ki: float,
    kd: float,
    kd_n: float,
    setpoint: float,
) -> tuple[float, float]:
    order = c_vec.size
    y_now = float(c_vec @ state[:order])
    error = setpoint - y_now
    u_now = kp * error
    if ki != 0.0:
        u_now += ki * float(state[order])
    if kd != 0.0:
        u_now += kd * kd_n * (error - float(state[order + 1]))
    return y_now, u_now


def _rhs(
    state: np.ndarray,
    a_mat: np.ndarray,
    b_vec: np.ndarray,
    c_vec: np.ndarray,
    kp: float,
    ki: float,
    kd: float,
    kd_n: float,
    setpoint: float,
    u_hold: float | None,
) -> np.ndarray:
    order = c_vec.size
    y_now = float(c_vec @ state[:order])
    error = setpoint - y_now
    u_now = kp * error
    if ki != 0.0:
        u_now += ki * float(state[order])
    if kd != 0.0:
        u_now += kd * kd_n * (error - float(state[order + 1]))
    u_plant = u_now if u_hold is None else u_hold
    deriv = np.zeros_like(state)
    deriv[:order] = a_mat @ state[:order] + b_vec * u_plant
    if ki != 0.0:
        deriv[order] = error
    if kd != 0.0:
        deriv[order + 1] = kd_n * (error - float(state[order + 1]))
    return deriv


def _rk4(
    state: np.ndarray,
    dt: float,
    a_mat: np.ndarray,
    b_vec: np.ndarray,
    c_vec: np.ndarray,
    kp: float,
    ki: float,
    kd: float,
    kd_n: float,
    setpoint: float,
    u_hold: float | None,
) -> np.ndarray:
    k1 = _rhs(state, a_mat, b_vec, c_vec, kp, ki, kd, kd_n, setpoint, u_hold)
    k2 = _rhs(state + 0.5 * dt * k1, a_mat, b_vec, c_vec, kp, ki, kd, kd_n, setpoint, u_hold)
    k3 = _rhs(state + 0.5 * dt * k2, a_mat, b_vec, c_vec, kp, ki, kd, kd_n, setpoint, u_hold)
    k4 = _rhs(state + dt * k3, a_mat, b_vec, c_vec, kp, ki, kd, kd_n, setpoint, u_hold)
    return state + (dt / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


def _metrics_from_samples(
    time: np.ndarray,
    y: np.ndarray,
    setpoint: float,
    settle_pct: float,
    name: str,
    kp: float,
    ki: float,
    kd: float,
) -> StepMetrics:
    if not np.all(np.isfinite(y)):
        return _blank_metrics(name, kp, ki, kd)

    error = setpoint - y
    iae = _trapz(np.abs(error), time)
    ise = _trapz(error * error, time)
    itae = _trapz(time * np.abs(error), time)

    n_tail = max(5, _round_half_away(_TAIL_FRACTION * y.size))
    n_tail = min(n_tail, y.size)
    y_final = float(np.mean(y[-n_tail:]))
    stable = _response_is_stable(y, setpoint)
    if abs(y_final) < 1e-9:
        direction = 1.0 if setpoint >= 0 else -1.0
        tr = float("nan")
        mp_pct = float("nan")
        peak_idx = int(np.argmax(y) if direction > 0 else np.argmin(y))
    else:
        direction = 1.0 if y_final >= 0 else -1.0
        t_low = _first_reach(time, y, _RISE_LOW * y_final, direction)
        t_high = _first_reach(time, y, _RISE_HIGH * y_final, direction)
        if np.isfinite(t_low) and np.isfinite(t_high) and t_high >= t_low:
            tr = float(t_high - t_low)
        else:
            tr = float("nan")
        peak_idx = int(np.argmax(y) if direction > 0 else np.argmin(y))
        y_ext = float(y[peak_idx])
        overshoot = (y_ext - y_final) * direction
        mp_pct = float(max(overshoot, 0.0) / abs(y_final) * 100.0)

    band = (settle_pct / 100.0) * max(abs(y_final), 1e-12)
    inside = np.abs(y - y_final) <= band
    if bool(inside[-1]):
        outside = np.flatnonzero(~inside)
        if outside.size == 0:
            ts = float(time[0])
        else:
            ts = _enter_band(time, y, y_final, band, int(outside[-1]))
    else:
        ts = float("nan")

    return StepMetrics(
        name=name,
        kp=kp,
        ki=ki,
        kd=kd,
        tr=tr,
        mp_pct=mp_pct,
        ts=ts,
        ess=float(setpoint - y_final),
        iae=iae,
        ise=ise,
        itae=itae,
        y_final=y_final,
        y_peak=float(y[peak_idx]),
        peak_time=float(time[peak_idx]),
        stable=stable,
        settled=bool(np.isfinite(ts)),
    )


def _trapz(values: np.ndarray, time: np.ndarray) -> float:
    trap = getattr(np, "trapezoid", None)
    if trap is None:
        trap = np.trapz
    return float(trap(values, time))


def _blank_metrics(name: str, kp: float, ki: float, kd: float) -> StepMetrics:
    nan = float("nan")
    return StepMetrics(
        name=name,
        kp=kp,
        ki=ki,
        kd=kd,
        tr=nan,
        mp_pct=nan,
        ts=nan,
        ess=nan,
        iae=nan,
        ise=nan,
        itae=nan,
        y_final=nan,
        y_peak=nan,
        peak_time=nan,
        stable=False,
        settled=False,
    )


def _response_is_stable(y: np.ndarray, setpoint: float) -> bool:
    if not np.all(np.isfinite(y)):
        return False
    mid = float(y[y.size // 2])
    end = float(y[-1])
    scale = max(abs(setpoint), 1.0)
    if abs(end) > 8.0 * scale and abs(end) > 3.0 * abs(mid) + scale:
        return False
    return True


def _first_reach(time: np.ndarray, y: np.ndarray, level: float, direction: float) -> float:
    hit = np.flatnonzero(y >= level) if direction > 0 else np.flatnonzero(y <= level)
    if hit.size == 0:
        return float("nan")
    index = int(hit[0])
    if index == 0:
        return float(time[0])
    y0 = float(y[index - 1])
    y1 = float(y[index])
    if y1 == y0:
        return float(time[index])
    frac = (level - y0) / (y1 - y0)
    frac = min(max(frac, 0.0), 1.0)
    return float(time[index - 1] + frac * (time[index] - time[index - 1]))


def _enter_band(time: np.ndarray, y: np.ndarray, y_final: float, band: float, outside_index: int) -> float:
    """Interpolate the last time the response enters the settling band."""

    nxt = outside_index + 1
    if nxt >= y.size:
        return float(time[-1])
    y0 = float(y[outside_index])
    y1 = float(y[nxt])
    t0 = float(time[outside_index])
    t1 = float(time[nxt])
    if y1 == y0:
        return t1
    candidates = []
    for level in (y_final - band, y_final + band):
        if (y0 - level) * (y1 - level) <= 0:
            frac = (level - y0) / (y1 - y0)
            if 0.0 < frac <= 1.0:
                candidates.append(t0 + frac * (t1 - t0))
    if not candidates:
        return t1
    return float(min(candidates))
