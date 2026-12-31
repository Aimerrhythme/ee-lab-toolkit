"""Offline acceptance tests for the three public notebook datasets."""

from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "labs"))
import run_labs as lab


def test_harmonic_export_and_csv_layout(tmp_path):
    wave = lab.harmonics()
    assert wave.n_samples == 1280
    assert wave.fs == pytest.approx(6400)
    assert wave.thd_percent == pytest.approx(24.71727343)
    assert max(wave.harmonics[1:], key=lambda h: h.percent).order == 5
    src = lab.DATA / "harmonic-waveform.csv"
    dest = tmp_path / "harmonic-waveform" / "data.csv"
    dest.parent.mkdir()
    dest.write_bytes(src.read_bytes())
    assert lab.harmonics(tmp_path).thd_percent == wave.thd_percent


def test_pv_energy_and_sampling():
    pv = lab.solar()
    assert [d.energy_kwh for d in pv.values()] == pytest.approx([3794.519, 2155.8545, 872.89175])
    for day in pv.values():
        assert day.n_samples == 96 and day.step_minutes == 15
        assert day.energy_kwh == pytest.approx(float(np.sum(day.power_kw)) / 4)


def test_load_fit_metrics():
    fit = lab.load_fit()
    assert fit.n_samples == 96
    assert fit.poly_rmse == pytest.approx(45.10493122)
    assert 0 < fit.dnn_rmse < fit.poly_rmse
    assert fit.dnn_rmse == pytest.approx(np.sqrt(np.mean((fit.dnn_kw - fit.power_kw)**2)))
