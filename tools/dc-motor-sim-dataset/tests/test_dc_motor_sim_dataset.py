"""Smoke tests for dc-motor-sim-dataset."""

from __future__ import annotations

import runpy
import subprocess
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pytest

matplotlib.use("Agg")

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from dc_motor_sim_dataset import dc_motor_sim_dataset, format_summary

_generator = runpy.run_path(str(TOOL / "examples" / "make_data.py"))
make_sample = _generator["main"]


def test_steady_state_matches_theory():
    r = dc_motor_sim_dataset(t_end=3.0)  # ~15 mechanical time constants
    assert r["w_final_clean"] == pytest.approx(r["w_ss_noload_theory"], rel=1e-3)
    assert r["i_clean"][-1] == pytest.approx(
        1e-4 * r["w_ss_noload_theory"] / 0.1, rel=1e-2)  # Kt*i = B*w


def test_zero_before_step_and_noise_statistics():
    r = dc_motor_sim_dataset(noise_i=0.1, noise_w=1.0, seed=3, t_end=3.0)
    assert np.all(r["i_clean"][r["t"] < 0.1] == 0)
    e = r["w_meas"] - r["w_clean"]
    assert abs(e.mean()) < 0.2 and e.std() == pytest.approx(1.0, rel=0.1)
    again = dc_motor_sim_dataset(noise_i=0.1, noise_w=1.0, seed=3, t_end=3.0)
    assert np.array_equal(r["w_meas"], again["w_meas"])


def test_load_torque_lowers_speed():
    a = dc_motor_sim_dataset(t_end=3.0)
    b = dc_motor_sim_dataset(t_end=3.0, load_torque=0.1, t_load=1.0)
    assert b["w_final_clean"] < a["w_final_clean"]


def test_csv_and_bad_inputs(tmp_path):
    out = tmp_path / "o.csv"
    r = dc_motor_sim_dataset(output_csv=out, output_png=tmp_path / "o.png")
    lines = out.read_text().splitlines()
    assert lines[0] == "t,v,tload,i_clean,w_clean,i_meas,w_meas"
    assert r["n_samples"] == 1501 and len(lines) == 1502
    assert (tmp_path / "o.png").exists()
    assert "w_ss_noload_theory" in format_summary(r)
    with pytest.raises(ValueError):
        dc_motor_sim_dataset(R=0)
    with pytest.raises(ValueError):
        dc_motor_sim_dataset(bogus=1)


def test_sample_and_demo(tmp_path):
    p = make_sample(tmp_path / "s.csv")
    assert len(Path(p).read_text().splitlines()) == 301 + 1
    r = subprocess.run([sys.executable, str(TOOL / "examples" / "run_demo.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "n_samples=1501" in r.stdout
