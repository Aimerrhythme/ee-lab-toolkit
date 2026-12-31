"""Smoke tests for the pinball / coverage evaluator."""

from __future__ import annotations

import runpy
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))


_generator = runpy.run_path(str(TOOL / "examples" / "make_data.py"))
synthetic_rows = _generator["synthetic_rows"]
from pinball_coverage_eval import evaluate_quantiles, pinball_loss, read_forecasts


def test_pinball_known_values():
    # y=10, q=8, tau=0.9 -> 0.9*2 ; q=12 -> 0.1*2
    assert pinball_loss([10.0], [8.0], 0.9) == pytest.approx(1.8)
    assert pinball_loss([10.0], [12.0], 0.9) == pytest.approx(0.2)
    assert pinball_loss([5.0], [5.0], 0.5) == 0.0


def test_median_pinball_is_half_mae():
    y = np.array([1.0, 2.0, 4.0])
    q = np.array([2.0, 2.0, 1.0])
    assert pinball_loss(y, q, 0.5) == pytest.approx(0.5 * np.mean(np.abs(y - q)))


def test_coverage_and_width():
    y = np.array([0.0, 5.0, 10.0, 20.0])
    Q = np.column_stack([np.full(4, 0.0), np.full(4, 5.0), np.full(4, 10.0)])
    res = evaluate_quantiles(y, Q, [0.1, 0.5, 0.9])
    assert res["coverage"] == pytest.approx(0.75)
    assert res["mean_width"] == pytest.approx(10.0)
    assert res["crossing_rate"] == 0.0


def test_bad_input_raises():
    with pytest.raises(ValueError):
        pinball_loss([1.0], [1.0], 1.0)
    with pytest.raises(ValueError):
        evaluate_quantiles([1.0, 2.0], np.zeros((2, 2)), [0.5, 0.1])


def test_synthetic_data_is_overconfident(tmp_path):
    p = TOOL / "examples" / "data" / "synthetic_quantile_forecasts.csv"
    t, y, Q, taus = read_forecasts(p)
    assert len(synthetic_rows()) == len(y)
    res = evaluate_quantiles(y, Q, taus)
    assert res["coverage"] < res["interval_nominal"]


def test_demo_runs():
    pytest.importorskip("matplotlib")
    out = subprocess.run([sys.executable, str(TOOL / "examples" / "run_demo.py")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "mean pinball" in out.stdout
