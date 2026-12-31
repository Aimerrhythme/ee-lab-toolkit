"""Smoke tests for the SOC coulomb-counting baseline."""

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
from soc_coulomb_baseline import inject_errors, read_profile, soc_coulomb_baseline


def test_constant_discharge_one_hour():
    t = np.arange(0, 3601, 1.0)
    soc = soc_coulomb_baseline(t, np.full_like(t, 1.0), 2.0, 100.0)
    assert soc[0] == 100.0
    assert soc[-1] == pytest.approx(50.0)


def test_charge_raises_soc_and_eta():
    t = np.array([0.0, 3600.0])
    assert soc_coulomb_baseline(t, [-1.0, -1.0], 4.0, 50.0)[-1] == pytest.approx(75.0)
    assert soc_coulomb_baseline(t, [1.0, 1.0], 4.0, 50.0, eta=0.9)[-1] == pytest.approx(27.5)


def test_bad_input_raises():
    with pytest.raises(ValueError):
        soc_coulomb_baseline([0, 0], [1, 1], 2.0)
    with pytest.raises(ValueError):
        soc_coulomb_baseline([0, 1], [1, 1], 0.0)


def test_error_injection_matches_theory():
    t = np.arange(0, 3600.0)
    i = np.ones_like(t)
    res = inject_errors(t, i, 2.5, 90.0, soc0_error_pct=5.0, bias_a=0.05)
    assert res["final_error"] == pytest.approx(res["theory_final_error"])
    assert res["error"][0] == pytest.approx(5.0)
    assert res["final_error"] < res["error"][0]


def test_zero_injection_gives_zero_error():
    t = np.arange(0, 600.0)
    res = inject_errors(t, np.sin(t / 30.0), 2.0)
    assert res["max_abs_error"] == 0.0


def test_csv_matches_generator():
    t, i = read_profile(TOOL / "examples" / "data" / "synthetic_battery_current.csv")
    rows = synthetic_rows()
    assert len(t) == len(rows) == 3600
    assert np.allclose(i, [r[1] for r in rows])


def test_run_demo_script():
    r = subprocess.run([sys.executable, str(TOOL / "examples" / "run_demo.py")],
                       capture_output=True, text=True, check=True)
    assert "final error" in r.stdout
    assert (TOOL / "examples" / "output" / "soc_coulomb_baseline_demo.png").exists()
