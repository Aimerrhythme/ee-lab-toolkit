"""Smoke tests for mcsa-sideband-spectrum.

``examples/make_data.py`` is loaded by file path under a unique module name
so a root-level pytest does not cache it as ``make_data``.
"""

from __future__ import annotations

import importlib.util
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

from mcsa_sideband_spectrum import (  # noqa: E402
    amplitude_spectrum,
    load_mcsa_csv,
    mcsa_sideband_spectrum,
    peak_near,
    slip_from_speed,
    synchronous_speed_rpm,
    window_values,
)

DATA = TOOL / "examples" / "data" / "mcsa_stator_current.csv"


def _load_make_data():
    script = TOOL / "examples" / "make_data.py"
    spec = importlib.util.spec_from_file_location("mcsa_sideband_spectrum_make_data", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(result, record, k, side):
    for r in result["table"]:
        if (r["record"], r["k"], r["side"]) == (record, k, side):
            return r
    raise AssertionError((record, k, side))


def test_slip_from_speed_and_sync_speed():
    assert synchronous_speed_rpm(50.0, 4) == pytest.approx(1500.0)
    assert synchronous_speed_rpm(50.0, 2) == pytest.approx(3000.0)
    assert slip_from_speed(1455.0, 50.0, 4) == pytest.approx(0.03)
    assert slip_from_speed(1500.0, 50.0, 4) == pytest.approx(0.0)
    with pytest.raises(ValueError, match="speed_rpm"):
        slip_from_speed(1600.0, 50.0, 4)
    with pytest.raises(ValueError, match="poles"):
        synchronous_speed_rpm(50.0, 3)


def test_window_and_spectrum_recover_tone_amplitude():
    n = 4000
    fs = 2000.0
    t = np.arange(n) / fs
    x = 3.0 * np.sin(2 * np.pi * 50.0 * t) + 1.0  # DC offset must be removed
    w = window_values(n, "hann")
    assert w[0] == pytest.approx(0.0) and w[n // 2] == pytest.approx(1.0)
    freqs, amp = amplitude_spectrum(x, fs, "hann")
    f_pk, a_pk, _ = peak_near(freqs, amp, 50.0, 0.6)
    assert f_pk == pytest.approx(50.0)
    assert a_pk == pytest.approx(3.0, rel=1e-3)
    _, amp_rect = amplitude_spectrum(x, fs, "rect")
    assert peak_near(freqs, amp_rect, 50.0, 0.6)[1] == pytest.approx(3.0, rel=1e-3)
    with pytest.raises(ValueError, match="window"):
        window_values(n, "blackman")


def test_demo_slip_and_sidebands():
    result = mcsa_sideband_spectrum(DATA)
    assert result["fs"] == pytest.approx(2000.0)
    assert result["n"] == 10000
    assert result["speed_source"] == "median speed_rpm"
    assert result["slip"] == pytest.approx((1500.0 - result["speed_rpm"]) / 1500.0)
    assert 0.029 < result["slip"] < 0.031
    lower = _row(result, "broken", 1, "lower")
    upper = _row(result, "broken", 1, "upper")
    assert lower["f_expected_hz"] == pytest.approx((1 - 2 * result["slip"]) * 50.0)
    assert upper["f_expected_hz"] == pytest.approx((1 + 2 * result["slip"]) * 50.0)
    assert abs(lower["f_peak_hz"] - 47.0) < 0.21
    assert abs(upper["f_peak_hz"] - 53.0) < 0.21
    # synthetic broken bar: k=1 sidebands about -32 dB and -35 dB
    assert lower["db_rel_fundamental"] == pytest.approx(20 * math.log10(0.25 / 10.0), abs=1.0)
    assert upper["db_rel_fundamental"] == pytest.approx(20 * math.log10(0.18 / 10.0), abs=1.0)
    for k in (1, 2):
        for side in ("lower", "upper"):
            h = _row(result, "healthy", k, side)
            b = _row(result, "broken", k, side)
            assert b["db_rel_fundamental"] > h["db_rel_fundamental"] + 10.0
            assert b["rise_db"] == pytest.approx(b["db_rel_fundamental"] - h["db_rel_fundamental"])
    assert lower["above_threshold"] is True
    assert _row(result, "healthy", 1, "lower")["above_threshold"] is False
    feats = result["features"]
    assert feats["broken"]["k1_mean_db"] > feats["healthy"]["k1_mean_db"] + 20.0
    assert "slip=" in result["summary"] and "broken features" in result["summary"]


def test_slip_precedence_and_outputs(tmp_path):
    by_speed = mcsa_sideband_spectrum(DATA, speed_rpm=1440.0)
    assert by_speed["slip"] == pytest.approx(0.04)
    assert by_speed["speed_source"] == "speed_rpm"
    by_slip = mcsa_sideband_spectrum(DATA, speed_rpm=1440.0, slip=0.03)
    assert by_slip["slip"] == pytest.approx(0.03)
    assert by_slip["speed_source"] == "slip"
    out_csv = tmp_path / "table.csv"
    out_png = tmp_path / "fig.png"
    mcsa_sideband_spectrum(DATA, output_csv=out_csv, output_png=out_png)
    lines = out_csv.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("record,k,side,f_expected_hz,f_peak_hz,amp_a")
    assert len(lines) == 1 + 8
    assert out_png.stat().st_size > 1000


def test_invalid_inputs(tmp_path):
    with pytest.raises(ValueError, match="slip"):
        mcsa_sideband_spectrum(DATA, slip=0.0)
    with pytest.raises(ValueError, match="search_tol_hz"):
        mcsa_sideband_spectrum(DATA, search_tol_hz=5.0)
    with pytest.raises(ValueError, match="window"):
        mcsa_sideband_spectrum(DATA, window="kaiser")
    bad = tmp_path / "bad.csv"
    bad.write_text("t_s,i_a\n0,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing column"):
        load_mcsa_csv(bad)
    no_speed = tmp_path / "nospeed.csv"
    data = load_mcsa_csv(DATA)
    with no_speed.open("w", encoding="utf-8") as handle:
        handle.write("t_s,i_healthy_a,i_broken_a\n")
        for ti, h, b in zip(data["t"], data["healthy"], data["broken"]):
            handle.write(f"{ti},{h},{b}\n")
    with pytest.raises(ValueError, match="no slip"):
        mcsa_sideband_spectrum(no_speed)
    assert mcsa_sideband_spectrum(no_speed, slip=0.03)["slip"] == pytest.approx(0.03)


def test_make_data_is_loaded_by_unique_module_name(tmp_path):
    assert "make_data" not in sys.modules
    module = _load_make_data()
    assert module.__name__ == "mcsa_sideband_spectrum_make_data"
    assert "make_data" not in sys.modules
    written = module.write_csv(tmp_path / "mcsa.csv")
    assert written.read_text(encoding="utf-8") == DATA.read_text(encoding="utf-8")
    assert module.slip_from_speed() == pytest.approx(0.03)


def test_run_demo_script():
    completed = subprocess.run(
        [sys.executable, str(TOOL / "examples" / "run_demo.py")],
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "slip=" in completed.stdout
    assert "broken,1,lower" in completed.stdout
    out = TOOL / "examples" / "output"
    assert (out / "mcsa_sideband_spectrum_demo.png").is_file()
    assert (out / "mcsa_sideband_spectrum_demo.csv").is_file()
