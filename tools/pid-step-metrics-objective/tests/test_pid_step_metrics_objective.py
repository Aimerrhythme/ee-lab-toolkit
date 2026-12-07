"""Smoke tests for the pid-step-metrics-objective Python tool."""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))
sys.path.insert(0, str(TOOL.parent / "pid-step-compare" / "python"))

from pid_step_compare import pid_step_compare
from pid_step_metrics_objective import (
    bayes_optimize_pid,
    format_metrics_table,
    grid_search_pid,
    make_pid_objective,
    pid_step_metrics,
    render_tuning_figure,
    scalar_objective,
    step_response_metrics,
)

PLANT_CSV = TOOL / "examples" / "data" / "plant.csv"
PID_CSV = TOOL / "examples" / "data" / "pid_baseline.csv"
FOPDT = {"form": "fopdt", "k": 1.0, "tau": 1.0, "theta": 0.0}


def _analytic_p(kp: float, t_final: float) -> dict[str, float]:
    """Closed form for P control of 1/(s+1), unit step, zero delay."""

    a = 1.0 + kp
    y_final = kp / a
    ess = 1.0 / a
    tr = math.log(9.0) / a
    ts = -math.log(0.02) / a
    iae = ess * t_final + y_final / a * (1.0 - math.exp(-a * t_final))
    ise = (
        ess**2 * t_final
        + 2.0 * ess * y_final / a * (1.0 - math.exp(-a * t_final))
        + y_final**2 / (2.0 * a) * (1.0 - math.exp(-2.0 * a * t_final))
    )
    itae = ess * t_final**2 / 2.0 + y_final / a**2 * (1.0 - math.exp(-a * t_final) * (1.0 + a * t_final))
    return {"ess": ess, "tr": tr, "ts": ts, "iae": iae, "ise": ise, "itae": itae, "y_final": y_final}


def test_first_order_p_control_matches_closed_form() -> None:
    t_final = 15.0
    kp = 1.0
    result = pid_step_metrics(
        FOPDT,
        {"name": "P", "kp": kp, "ki": 0.0, "kd": 0.0},
        t_final=t_final,
        dt=0.001,
    )
    expected = _analytic_p(kp, t_final)
    row = result.metrics
    assert row.stable
    assert row.settled
    assert row.y_final == pytest.approx(expected["y_final"], abs=1e-4)
    assert row.ess == pytest.approx(expected["ess"], abs=1e-4)
    assert row.tr == pytest.approx(expected["tr"], abs=1e-3)
    assert row.ts == pytest.approx(expected["ts"], abs=1e-3)
    assert row.mp_pct == pytest.approx(0.0, abs=1e-3)
    assert row.iae == pytest.approx(expected["iae"], abs=2e-3)
    assert row.ise == pytest.approx(expected["ise"], abs=2e-3)
    assert row.itae == pytest.approx(expected["itae"], abs=5e-3)
    assert row.iae > 0 and row.ise > 0 and row.itae > 0

    recorded = step_response_metrics(result.time, result.y, setpoint=1.0, settle_pct=2.0, name="rec", kp=kp)
    assert recorded.itae == pytest.approx(row.itae)
    assert recorded.mp_pct == pytest.approx(row.mp_pct)


def test_metrics_match_pid_step_compare() -> None:
    plant = {"form": "second_order", "k": 1.0, "wn": 1.0, "zeta": 1.0}
    gains = [
        {"name": "P", "kp": 2.0, "ki": 0.0, "kd": 0.0},
        {"name": "PID", "kp": 2.0, "ki": 1.5, "kd": 0.8},
    ]
    reference = pid_step_compare(plant, gains, t_final=20, dt=0.01, show=False)
    for index, item in enumerate(gains):
        got = pid_step_metrics(plant, item, t_final=20, dt=0.01)
        ref = reference.metrics[index]
        assert np.allclose(got.y, reference.y[:, index])
        assert np.allclose(got.u, reference.u[:, index])
        assert got.metrics.tr == pytest.approx(ref.tr, abs=1e-9)
        assert got.metrics.mp_pct == pytest.approx(ref.mp_pct, abs=1e-9)
        assert got.metrics.ts == pytest.approx(ref.ts, abs=1e-9)
        assert got.metrics.ess == pytest.approx(ref.ess, abs=1e-9)
        assert got.metrics.stable is ref.stable


def test_objective_is_itae_and_penalizes_instability() -> None:
    objective = make_pid_objective(FOPDT, criterion="itae", t_final=8, dt=0.02, penalty=1.0e6)
    stable = pid_step_metrics(FOPDT, [1.0, 0.0, 0.0], t_final=8, dt=0.02)
    assert objective([1.0, 0.0, 0.0]) == pytest.approx(stable.metrics.itae)
    assert objective(1.0, 0.0, 0.0) == pytest.approx(stable.metrics.itae)
    assert objective([-2.0, 0.0, 0.0]) == pytest.approx(objective.penalty)
    assert objective.last_result is not None
    assert objective.last_result.metrics.stable is False

    slow = objective([0.3, 0.0, 0.0])
    fast = objective([3.0, 0.0, 0.0])
    assert fast < slow

    weights = {"itae": 1.0, "mp_pct": 0.02, "ts": 0.15, "ess": 5.0}
    weighted = make_pid_objective(FOPDT, criterion="weighted", weights=weights, t_final=8, dt=0.02)
    row = stable.metrics
    expected = row.itae + 0.02 * row.mp_pct + 0.15 * row.ts + 5.0 * abs(row.ess)
    assert weighted([1.0, 0.0, 0.0]) == pytest.approx(expected)
    assert scalar_objective(row, weighted.weights, penalty=weighted.penalty, t_final=8) == pytest.approx(expected)


def test_grid_and_bayes_search_stay_in_bounds_and_improve() -> None:
    objective = make_pid_objective(FOPDT, criterion="itae", t_final=6, dt=0.05)
    bounds = ((0.5, 3.0), (0.0, 0.0), (0.0, 0.0))
    grid = grid_search_pid(objective, bounds=bounds, n_per_axis=(4, 1, 1))
    assert grid.n_eval == 4
    assert grid.best_x[0] == pytest.approx(3.0)
    assert grid.best_x[1] == pytest.approx(0.0)
    assert grid.best_x[2] == pytest.approx(0.0)
    assert grid.best_cost == pytest.approx(float(np.min(grid.history_cost)))
    assert np.all(np.diff(grid.best_so_far) <= 1e-12)

    bayes = bayes_optimize_pid(
        objective,
        bounds=((0.4, 3.0), (0.0, 0.4), (0.0, 0.3)),
        n_init=4,
        n_iter=3,
        seed=2,
        n_candidates=4,
        backend="builtin",
    )
    repeat = bayes_optimize_pid(
        objective,
        bounds=((0.4, 3.0), (0.0, 0.4), (0.0, 0.3)),
        n_init=4,
        n_iter=3,
        seed=2,
        n_candidates=4,
        backend="builtin",
    )
    assert bayes.n_eval == 7
    assert bayes.backend == "builtin"
    assert np.allclose(bayes.history_x, repeat.history_x)
    assert np.allclose(bayes.history_cost, repeat.history_cost)
    assert bayes.best_cost == pytest.approx(float(np.min(bayes.history_cost)))
    assert np.all(np.diff(bayes.best_so_far) <= 1e-9)
    lows = np.array([0.4, 0.0, 0.0])
    highs = np.array([3.0, 0.4, 0.3])
    assert np.all(bayes.history_x >= lows - 1e-12)
    assert np.all(bayes.history_x <= highs + 1e-12)
    assert bayes.best_cost < objective([0.4, 0.0, 0.0])


def test_sample_csv_figure_and_bad_options(tmp_path: Path) -> None:
    result = pid_step_metrics(PLANT_CSV, PID_CSV, t_final=12, dt=0.02)
    assert result.plant["form"] == "tf"
    assert result.plant["den"] == pytest.approx([1.0, 3.0, 3.0, 1.0])
    assert result.metrics.name == "baseline"
    assert result.metrics.stable
    assert result.metrics.iae > 0
    assert "ITAE" in format_metrics_table([result.metrics], [result.metrics.itae])

    png = tmp_path / "tune.png"
    objective = make_pid_objective(PLANT_CSV, criterion="itae", t_final=8, dt=0.05)
    grid = grid_search_pid(objective, bounds=((0.4, 1.2), (0.2, 0.6), (0.1, 0.4)), n_per_axis=(2, 2, 2))
    winner = pid_step_metrics(
        PLANT_CSV,
        {"name": "grid", "kp": grid.best_x[0], "ki": grid.best_x[1], "kd": grid.best_x[2]},
        t_final=8,
        dt=0.05,
    )
    fig = render_tuning_figure([result, winner], [grid], criterion="itae", output_png=png, show=False)
    assert fig is None
    assert png.is_file()
    assert png.stat().st_size > 1000

    with pytest.raises(ValueError, match="form"):
        pid_step_metrics({"form": "state-space"}, [1, 0, 0])
    with pytest.raises(ValueError, match="strictly proper"):
        pid_step_metrics({"form": "tf", "num": [1, 1], "den": [1, 1]}, [1, 0, 0])
    with pytest.raises(ValueError, match="dt"):
        pid_step_metrics({"form": "second_order", "wn": 80, "zeta": 0.5}, {"kp": 1, "kd": 1}, dt=0.1)
    with pytest.raises(ValueError, match="theta"):
        pid_step_metrics({"form": "fopdt", "theta": -0.2}, [1, 0, 0])
    with pytest.raises(ValueError, match="criterion"):
        make_pid_objective(FOPDT, criterion="mse")
    with pytest.raises(FileNotFoundError):
        pid_step_metrics(tmp_path / "missing.csv", PID_CSV)


def test_scipy_accepts_the_scalar_objective() -> None:
    pytest.importorskip("scipy")
    from scipy.optimize import minimize

    objective = make_pid_objective(FOPDT, criterion="ise", t_final=5, dt=0.05)
    result = minimize(
        lambda x: float(objective(x)),
        np.array([0.6, 0.1, 0.0]),
        method="L-BFGS-B",
        bounds=[(0.2, 3.0), (0.0, 1.0), (0.0, 0.5)],
        options={"maxfun": 8, "eps": 1e-2, "ftol": 1e-3},
    )
    assert np.isfinite(result.fun)
    assert result.fun < objective.penalty


def test_run_demo_script() -> None:
    script = TOOL / "examples" / "run_demo.py"
    completed = subprocess.run(
        [sys.executable, str(script)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "criterion=itae" in completed.stdout
    assert "ITAE" in completed.stdout
    assert "grid search:" in completed.stdout
    assert "bayes EI (builtin):" in completed.stdout
    assert "weighted J" in completed.stdout
    assert "baseline" in completed.stdout
    png = TOOL / "examples" / "output" / "pid_step_metrics_objective_demo.png"
    assert png.is_file()
    assert png.stat().st_size > 1000
