"""Smoke tests for the PI speed-step baseline logger."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np

TOOL = Path(__file__).resolve().parents[1]
DATA = TOOL / "examples" / "data"
sys.path.insert(0, str(TOOL / "python"))

from gem_motor_step_logger import (  # noqa: E402
    gem_motor_step_logger,
    load_controllers,
    load_schedule,
    segment_metrics,
    simulate_pi,
)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_schedule_and_controllers_load():
    schedule = load_schedule(DATA / "reference_schedule.csv")
    controllers = load_controllers(DATA / "pi_controllers.csv")
    assert len(schedule) == 4
    assert schedule[1][1] == 100.0
    assert [c["name"] for c in controllers] == ["slow_pi", "baseline_pi", "aggressive_pi"]


def test_closed_loop_tracks_speed_reference():
    schedule = load_schedule(DATA / "reference_schedule.csv")
    sim = simulate_pi(schedule, kp=0.12, ki=1.0, t_end=3.0, dt=0.001)
    assert len(sim["t"]) == 3001
    # Just before the load step, baseline PI is close to 100 rad/s.
    k = int(round(1.199 / 0.001))
    assert abs(sim["speed"][k] - 100.0) < 1.0
    # Voltage stays inside the saturation limit.
    assert np.max(np.abs(sim["voltage"])) <= 24.0 + 1e-9


def test_aggressive_pi_is_faster_and_overshoots_more():
    res = gem_motor_step_logger(
        DATA / "reference_schedule.csv",
        DATA / "pi_controllers.csv",
        make_plot=False,
    )
    by = {(r["controller"], r["segment"]): r for r in res["metrics"]}
    slow = by[("slow_pi", 2)]
    base = by[("baseline_pi", 2)]
    fast = by[("aggressive_pi", 2)]
    assert slow["kind"] == "speed_step"
    assert np.isnan(slow["settling_time_s"])
    assert fast["rise_time_s"] < base["rise_time_s"] < slow["rise_time_s"]
    assert fast["overshoot_pct"] > base["overshoot_pct"] > slow["overshoot_pct"]
    assert fast["peak_abs_current_a"] > base["peak_abs_current_a"]
    assert by[("baseline_pi", 3)]["kind"] == "load_step"
    assert by[("aggressive_pi", 3)]["settling_time_s"] < by[("baseline_pi", 3)]["settling_time_s"]


def test_zero_reference_stays_at_rest():
    schedule = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)]
    sim = simulate_pi(schedule, kp=0.2, ki=1.0, t_end=0.2, dt=0.001)
    assert np.max(np.abs(sim["speed"])) < 1e-12
    assert np.max(np.abs(sim["current"])) < 1e-12
    rows = segment_metrics(sim, schedule)
    assert rows[0]["kind"] == "start"


def test_outputs_written(tmp_path):
    res = gem_motor_step_logger(
        DATA / "reference_schedule.csv",
        DATA / "pi_controllers.csv",
        output_dir=tmp_path,
        make_plot=True,
    )
    traj = tmp_path / "step_trajectory.csv"
    met = tmp_path / "step_metrics.csv"
    assert traj.is_file() and met.is_file()
    assert (tmp_path / "step_response.png").is_file()
    assert traj.read_text(encoding="utf-8").splitlines()[0].startswith("controller,t_s")
    assert len(res["metrics"]) == 12
    assert b"\r\n" not in traj.read_bytes()


def test_demo_script_runs():
    mod = _load("gem_motor_run_demo", TOOL / "examples" / "run_demo.py")
    mod.main()
    out = TOOL / "examples" / "output" / "gem_motor_step_logger"
    assert (out / "step_metrics.csv").is_file()
    assert (out / "step_trajectory.csv").is_file()
