"""Smoke tests for arc-event-window-labeler.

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

from arc_event_window_labeler import (  # noqa: E402
    arc_event_window_labeler,
    load_waveform,
)

WAVE = TOOL / "examples" / "data" / "ui_waveform.csv"
EVENTS = TOOL / "examples" / "data" / "time_format1.txt"
FORMAT2 = TOOL / "examples" / "data" / "time_format2.txt"


def _load_make_data():
    script = TOOL / "examples" / "make_data.py"
    spec = importlib.util.spec_from_file_location("arc_event_window_labeler_make_data", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_series(path, n, fs, kind="header"):
    t = np.arange(n) / float(fs)
    voltage = np.sin(2.0 * np.pi * 50.0 * t)
    current = 0.4 * np.sin(2.0 * np.pi * 50.0 * t)
    lines = []
    if kind == "header":
        lines.append("t_s,voltage_v,current_a")
        for ti, vi, ii in zip(t, voltage, current):
            lines.append(f"{ti:.6f},{vi:.6f},{ii:.6f}")
    elif kind == "pair":
        for vi, ii in zip(voltage, current):
            lines.append(f"{vi:.6f} {ii:.6f}")
    else:
        raise ValueError(kind)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_demo_counts_and_boundary_windows():
    result = arc_event_window_labeler(WAVE, EVENTS)
    assert result["event_format"] == 1
    assert result["n"] == 20000
    assert result["fs"] == pytest.approx(10000.0, rel=1e-9)
    assert result["arc_sample_ranges"] == [(9500, 14500)]
    assert result["n_candidates"] == 20
    assert result["n_windows"] == 20
    assert result["n_normal"] == 15
    assert result["n_arcing"] == 5
    assert result["n_mixed"] == 2
    assert result["n_dropped"] == 0
    assert result["state_counts"] == {
        "before": 0, "idle": 4, "load": 5, "arcing": 5, "recovered": 6, "off": 0, "after": 0,
    }
    assert result["compare_normal"] == 4
    assert result["compare_arcing"] == 10
    assert result["pure_load_n"] == 5
    assert result["pure_arcing_n"] == 4
    assert result["windows"][4]["state"] == "load"
    assert result["windows"][10]["state"] == "arcing" and result["windows"][10]["mixed"] == 0
    onset = result["windows"][9]
    extinction = result["windows"][14]
    assert onset["center_sample"] == 9500
    assert onset["label_name"] == "arcing" and onset["mixed"] == 1
    assert onset["arc_frac"] == pytest.approx(0.5)
    assert extinction["center_sample"] == 14500
    assert extinction["state"] == "recovered" and extinction["label"] == 0 and extinction["mixed"] == 1
    assert extinction["arc_frac"] == pytest.approx(0.5)
    # Loaded sine is 8 A peak. Arc windows keep a shoulder and harmonics, so the
    # fundamental residual rises by more than an order of magnitude.
    assert result["pure_load_rms_i"] == pytest.approx(8.0 / math.sqrt(2.0), abs=0.02)
    assert result["pure_load_residual"] == pytest.approx(0.0026, abs=0.0005)
    assert result["pure_arcing_residual"] == pytest.approx(0.1491, abs=0.002)
    assert result["compare_normal_residual"] == pytest.approx(0.0026, abs=0.0005)
    assert result["compare_arcing_residual"] == pytest.approx(0.1484, abs=0.002)
    assert result["pure_arcing_residual"] > 20.0 * result["pure_load_residual"]
    text = result["summary"]
    assert text.splitlines()[0] == (
        "format=1 rule=center fs=10000.0 Hz n=20000 window=1000 stride=1000 f_line=50.0"
    )
    assert "events start=0.0000 load=0.4000 arc=0.9500 extinction=1.4500 end=2.0000" in text
    assert "windows=20 normal=15 arcing=5 mixed=2" in text
    assert "states before=0 idle=4 load=5 arcing=5 recovered=6 off=0 after=0" in text
    assert "normal_window=4 arcing_window=10" in text
    assert "pure_arcing_residual=0.1491" in text
    assert WAVE.read_text(encoding="utf-8").startswith("# SYNTHETIC")
    assert "Not an Intever IAED recording" in EVENTS.read_text(encoding="utf-8")


def test_majority_agrees_on_half_windows_and_purity_drops_them():
    majority = arc_event_window_labeler(WAVE, EVENTS, label_rule="majority")
    center = arc_event_window_labeler(WAVE, EVENTS, label_rule="center")
    assert [w["label"] for w in majority["windows"]] == [w["label"] for w in center["windows"]]
    assert "rule=majority" in majority["summary"]
    pure = arc_event_window_labeler(WAVE, EVENTS, min_purity=1)
    assert pure["n_windows"] == 18
    assert pure["n_dropped"] == 2
    assert pure["n_arcing"] == 4
    assert pure["n_normal"] == 14
    assert pure["n_mixed"] == 0
    assert pure["compare_normal"] == 4 and pure["compare_arcing"] == 10
    assert {w["window_index"] for w in pure["windows"]}.isdisjoint({9, 14})


def test_center_and_majority_disagree_on_a_short_arc(tmp_path):
    wave = tmp_path / "ui.csv"
    events = tmp_path / "events.txt"
    _write_series(wave, 1000, 1000.0)
    events.write_text(
        "start load arc extinction end\n0.000 0.100 0.540 0.560 1.000\n",
        encoding="utf-8",
    )
    center = arc_event_window_labeler(wave, events, window_size=100, stride=100, f_line=50)
    majority = arc_event_window_labeler(
        wave, events, window_size=100, stride=100, f_line=50, label_rule="majority",
    )
    assert center["windows"][5]["label_name"] == "arcing"
    assert center["windows"][5]["center_sample"] == 550
    assert majority["windows"][5]["state"] == "load"
    assert majority["windows"][5]["label"] == 0
    assert center["n_arcing"] == 1
    assert majority["n_arcing"] == 0


def test_format2_two_arc_intervals_and_column_order(tmp_path):
    wave = tmp_path / "ui.csv"
    events = tmp_path / "events.txt"
    _write_series(wave, 2000, 1000.0)
    events.write_text(
        "start load arc1 extinction1 arc2 extinction2 load_off end\n"
        "0 0.2 0.4 0.7 1.0 1.3 1.6 2.0\n",
        encoding="utf-8",
    )
    result = arc_event_window_labeler(wave, events, window_size=100, stride=100, f_line=50)
    assert result["event_format"] == 2
    assert result["arc_sample_ranges"] == [(400, 700), (1000, 1300)]
    assert result["n_arcing"] == 6
    assert result["state_counts"]["off"] == 4
    assert result["state_counts"]["recovered"] == 3
    shuffled = tmp_path / "shuffled.txt"
    shuffled.write_text(
        "end start load arc extinction\n2.000 0.000 0.400 0.950 1.450\n",
        encoding="utf-8",
    )
    renamed = arc_event_window_labeler(WAVE, shuffled)
    assert renamed["times"] == (0.0, 0.4, 0.95, 1.45, 2.0)
    assert renamed["n_arcing"] == 5


def test_record_index_and_headerless_current(tmp_path):
    wave = tmp_path / "ui.csv"
    events = tmp_path / "events.txt"
    _write_series(wave, 1000, 1000.0)
    events.write_text(
        "start load arc extinction end\n"
        "0 0.2 0.4 0.6 1\n"
        "0 0.1 0.2 0.3 1\n",
        encoding="utf-8",
    )
    first = arc_event_window_labeler(wave, events, window_size=100, stride=100, record_index=0)
    second = arc_event_window_labeler(wave, events, window_size=100, stride=100, record_index=1)
    assert first["n_arcing"] == 2
    assert second["n_arcing"] == 1
    assert second["arc_sample_ranges"] == [(200, 300)]
    pair = tmp_path / "pair.txt"
    _write_series(pair, 200, 1000.0, kind="pair")
    stamps = tmp_path / "stamps.txt"
    stamps.write_text("0 0.02 0.05 0.10 0.20\n", encoding="utf-8")
    labeled = arc_event_window_labeler(pair, stamps, fs=1000, window_size=50, stride=50)
    assert labeled["n"] == 200
    assert labeled["fs"] == pytest.approx(1000.0)
    assert labeled["arc_sample_ranges"] == [(50, 100)]


def test_invalid_inputs(tmp_path):
    with pytest.raises(ValueError, match="label_rule"):
        arc_event_window_labeler(WAVE, EVENTS, label_rule="mean")
    with pytest.raises(ValueError, match="window_size"):
        arc_event_window_labeler(WAVE, EVENTS, window_size=3)
    with pytest.raises(ValueError, match="stride"):
        arc_event_window_labeler(WAVE, EVENTS, stride=0)
    with pytest.raises(ValueError, match="min_purity"):
        arc_event_window_labeler(WAVE, EVENTS, min_purity=1.2)
    with pytest.raises(ValueError, match="f_line"):
        arc_event_window_labeler(WAVE, EVENTS, f_line=0)
    with pytest.raises(ValueError, match="Nyquist"):
        arc_event_window_labeler(WAVE, EVENTS, f_line=9000)
    with pytest.raises(ValueError, match="outside"):
        arc_event_window_labeler(WAVE, FORMAT2)
    with pytest.raises(ValueError, match="record_index"):
        arc_event_window_labeler(WAVE, EVENTS, record_index=2)
    with pytest.raises(ValueError, match="fs does not match"):
        arc_event_window_labeler(WAVE, EVENTS, fs=8000)
    bad_events = tmp_path / "bad_events.txt"
    bad_events.write_text("start load arc extinction end\n0 0.5 0.4 0.8 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="strictly increasing"):
        arc_event_window_labeler(WAVE, bad_events)
    collapsed = tmp_path / "collapsed.txt"
    collapsed.write_text("0 0.1 0.1004 0.2 1.0\n", encoding="utf-8")
    tiny = tmp_path / "tiny.csv"
    _write_series(tiny, 1000, 1000.0)
    with pytest.raises(ValueError, match="collapse"):
        arc_event_window_labeler(tiny, collapsed, window_size=50, stride=50)
    empty = tmp_path / "empty.txt"
    empty.write_text("# only a comment\n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        arc_event_window_labeler(WAVE, empty)
    missing = tmp_path / "missing.csv"
    missing.write_text("t_s,foo\n0,1\n0.1,1\n0.2,1\n0.3,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing column"):
        load_waveform(missing)
    backwards = tmp_path / "backwards.csv"
    backwards.write_text(
        "t_s,voltage_v,current_a\n0,1,0\n0.1,1,0\n0.2,1,0\n0.15,1,0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="strictly increasing"):
        load_waveform(backwards)
    ragged_time = tmp_path / "ragged_time.csv"
    ragged_time.write_text(
        "t_s,voltage_v,current_a\n0,1,0\n0.1,1,0\n0.2,1,0\n0.35,1,0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="uniform grid"):
        load_waveform(ragged_time)
    pair = tmp_path / "pair.txt"
    _write_series(pair, 200, 1000.0, kind="pair")
    with pytest.raises(ValueError, match="fs is required"):
        load_waveform(pair)


def test_outputs(tmp_path):
    out_csv = tmp_path / "windows.csv"
    out_png = tmp_path / "fig.png"
    arc_event_window_labeler(WAVE, EVENTS, output_csv=out_csv, output_png=out_png)
    lines = out_csv.read_text(encoding="utf-8").splitlines()
    assert lines[0] == (
        "window_index,start_sample,center_sample,t_start_s,t_center_s,t_end_s,"
        "label,label_name,state,arc_frac,mixed,rms_v,rms_i,i_crest,residual_ratio"
    )
    assert len(lines) == 21
    assert lines[10].startswith("9,9000,9500,")
    assert ",arcing,arcing,0.5000,1," in lines[10]
    assert out_png.stat().st_size > 1000


def test_make_data_is_loaded_by_unique_module_name(tmp_path):
    assert "make_data" not in sys.modules
    module = _load_make_data()
    assert module.__name__ == "arc_event_window_labeler_make_data"
    assert "make_data" not in sys.modules
    written = module.write_all(tmp_path)
    assert written["waveform"].read_text(encoding="utf-8") == WAVE.read_text(encoding="utf-8")
    assert written["events"].read_text(encoding="utf-8") == EVENTS.read_text(encoding="utf-8")
    assert written["events_format2"].read_text(encoding="utf-8") == FORMAT2.read_text(encoding="utf-8")
    assert module.event_indices(module.EVENTS_F1) == [0, 4000, 9500, 14500, 20000]


def test_run_demo_script():
    completed = subprocess.run(
        [sys.executable, str(TOOL / "examples" / "run_demo.py")],
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "windows=20" in completed.stdout
    assert "normal=15" in completed.stdout
    assert "arcing=5" in completed.stdout
    assert "pure_arcing_residual=0.1491" in completed.stdout
    out = TOOL / "examples" / "output"
    assert (out / "arc_event_window_labeler_demo.png").is_file()
    assert (out / "arc_event_window_labeler_demo.csv").is_file()
