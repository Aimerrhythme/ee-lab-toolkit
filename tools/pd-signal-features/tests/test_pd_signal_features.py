"""Smoke tests for the PD signal denoise / feature tool."""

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
FS = _generator["FS"]
PULSES = _generator["PULSES"]
synthetic_signal = _generator["synthetic_signal"]
from pd_signal_features import (FEATURE_COLUMNS, analyze_pd_signal, haar_denoise, highpass_fft, read_signal,
                                write_features_csv)


def test_highpass_removes_line_frequency():
    t = np.arange(20000) / FS
    x = np.sin(2 * np.pi * 50 * t) + 0.1 * np.sin(2 * np.pi * 100e3 * t)
    y = highpass_fft(x, FS, 10e3)
    assert np.sqrt(np.mean((y - 0.1 * np.sin(2 * np.pi * 100e3 * t)) ** 2)) < 1e-6


def test_haar_denoise_reduces_noise_and_keeps_length():
    rng = np.random.default_rng(0)
    x = 0.05 * rng.standard_normal(1001)  # not a multiple of 2**level
    y, sigma, thr = haar_denoise(x, 4)
    assert y.size == x.size
    assert np.std(y) < 0.3 * np.std(x)
    assert sigma == pytest.approx(0.05, rel=0.2)


def test_detects_all_synthetic_pulses_with_right_phase_and_polarity():
    t, v, starts = synthetic_signal()
    res = analyze_pd_signal(t, v)
    f = res.features
    assert res.summary["n_peaks"] == len(PULSES)
    for (cyc, ph, pol), p, pol_hat in zip(PULSES, f["phase_deg"], f["polarity"]):
        assert abs(p - ph) < 2.0
        assert pol_hat == pol
    assert res.phase_counts.sum() == len(PULSES)
    assert res.summary["rms_denoised"] < res.summary["rms_highpassed"] < res.summary["rms_raw"]


def test_pure_noise_gives_no_pulses():
    t, _, _ = synthetic_signal()
    rng = np.random.default_rng(3)
    v = np.sin(2 * np.pi * 50 * t) + 0.02 * rng.standard_normal(t.size)
    assert analyze_pd_signal(t, v).summary["n_peaks"] == 0


def test_csv_roundtrip_and_demo(tmp_path):
    t, v = read_signal(TOOL / "examples" / "data" / "synthetic_pd_signal.csv")
    res = analyze_pd_signal(t, v)
    assert res.summary["n_peaks"] == len(PULSES)
    out = tmp_path / "f.csv"
    write_features_csv(res.features, out)
    lines = out.read_text().strip().splitlines()
    assert lines[0].split(",") == FEATURE_COLUMNS
    assert len(lines) == len(PULSES) + 1


def test_run_demo_script():
    r = subprocess.run([sys.executable, str(TOOL / "examples" / "run_demo.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert f"pulses = {len(PULSES)}" in r.stdout
