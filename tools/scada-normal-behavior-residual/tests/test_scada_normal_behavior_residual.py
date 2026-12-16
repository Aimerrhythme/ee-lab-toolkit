"""Smoke tests for scada-normal-behavior-residual (reads the committed synthetic CSVs directly)."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from scada_normal_behavior_residual import scada_normal_behavior_residual, trailing_mean  # noqa: E402

CSV = TOOL / "examples" / "data" / "scada_dataset_synth.csv"
EV = TOOL / "examples" / "data" / "event_info_synth.csv"


def test_fit_uses_only_normal_training_rows():
    res = scada_normal_behavior_residual(CSV, EV)
    assert res["n_rows"] == 7200 and res["n_train"] == 6048 and res["n_pred"] == 1152
    fit = res["fit_mask"]
    assert np.all(res["train_test"][fit] == "train")
    assert set(np.unique(res["status_type_id"][fit])) <= {0, 2}
    assert res["n_fit"] == int(fit.sum()) < res["n_train"]
    assert res["train_rmse"] < 3.0


def test_event_detected_with_few_false_alarms():
    res = scada_normal_behavior_residual(CSV, EV)
    m = res["metrics"]
    assert res["event"]["event_label"] == "anomaly"
    assert m["event_detected"]
    assert m["first_alarm_id_in_event"] >= res["event"]["event_start_id"]
    assert m["false_alarm_count"] <= 5
    assert m["alarm_count_in_event"] > m["false_alarm_count"]
    # alarms only after min_consecutive exceedances
    assert not np.any(res["alarm"] & ~(res["score"] > res["threshold"]))


def test_threshold_monotone_and_outputs(tmp_path):
    lo = scada_normal_behavior_residual(CSV, EV, k_sigma=3.0)
    hi = scada_normal_behavior_residual(CSV, EV, k_sigma=6.0)
    assert lo["threshold"] < hi["threshold"]
    assert hi["metrics"]["alarm_count_pred"] <= lo["metrics"]["alarm_count_pred"]
    scada_normal_behavior_residual(CSV, EV, output_csv=tmp_path / "r.csv", output_png=tmp_path / "f.png")
    lines = (tmp_path / "r.csv").read_text().splitlines()
    assert lines[0].startswith("id,time_stamp,train_test") and len(lines) == 7201
    assert (tmp_path / "f.png").stat().st_size > 1000


def test_no_event_info_and_trailing_mean():
    res = scada_normal_behavior_residual(CSV)
    assert res["event"] is None and "event_detected" not in res["metrics"]
    assert np.allclose(trailing_mean(np.array([1.0, 3.0, 5.0, 7.0]), 2), [1.0, 2.0, 4.0, 6.0])


def test_missing_column(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        scada_normal_behavior_residual(bad)
