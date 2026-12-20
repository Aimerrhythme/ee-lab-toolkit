"""Smoke tests for pmsm-temp-feature-lag.

make_data.py is loaded with importlib under a unique module name so a root-level
pytest run does not collide with other tools' examples/make_data.py.
"""

from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from pmsm_temp_feature_lag import build_features, load_bench, pmsm_temp_feature_lag  # noqa: E402

DATA = TOOL / "examples" / "data" / "pmsm_bench_synth.csv"


def _load_make_data():
    spec = importlib.util.spec_from_file_location(
        "pmsm_temp_feature_lag_make_data", TOOL / "examples" / "make_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_counts_split_and_correlations():
    res = pmsm_temp_feature_lag(DATA)
    assert res["n_raw"] == 1440
    assert res["history"] == 19
    assert res["n_dropped"] == 76
    assert res["n_kept"] == 1364
    assert res["train_profile_ids"] == [1.0, 2.0, 3.0]
    assert res["test_profile_ids"] == [4.0]
    assert res["n_train"] == 1023 and res["n_test"] == 341
    assert all(s["n_kept"] == 341 and s["n_dropped"] == 19 for s in res["segments"])
    corr = dict(res["correlations"])
    assert corr["i_s2"] == pytest.approx(0.617726, abs=5e-5)
    assert corr["i_s2_roll_20"] == pytest.approx(0.684349, abs=5e-5)
    assert corr["i_s2_roll_20"] > corr["i_s2"]
    # target is present, and no feature is a future sample
    assert "pm" not in res["feature_names"]
    assert res["rows"][0]["index_in_profile"] == 19


def test_windows_stay_inside_profile():
    rows, _ = load_bench(DATA)
    res = build_features(rows)
    by_profile = {}
    for r in rows:
        by_profile.setdefault(r["profile_id"], []).append(r)
    for feat in res["rows"]:
        block = by_profile[feat["profile_id"]]
        i = int(feat["index_in_profile"])
        i_s2 = np.array([b["i_d"] ** 2 + b["i_q"] ** 2 for b in block])
        assert feat["i_s2"] == pytest.approx(i_s2[i])
        assert feat["i_s2_lag_10"] == pytest.approx(i_s2[i - 10])
        assert feat["i_s2_roll_20"] == pytest.approx(float(np.mean(i_s2[i - 19:i + 1])))
        assert feat["pm"] == pytest.approx(block[i]["pm"])
        assert feat["split"] == ("test" if feat["profile_id"] == 4 else "train")


def test_outputs_written(tmp_path):
    res = pmsm_temp_feature_lag(DATA, output_dir=tmp_path / "o")
    out = tmp_path / "o"
    for f in ("features.csv", "profile_summary.csv", "correlations.csv", "pmsm_overview.png", "pmsm_correlation.png"):
        assert (out / f).stat().st_size > 0
    feats = list(csv.DictReader((out / "features.csv").open(encoding="utf-8")))
    assert len(feats) == res["n_kept"]
    assert feats[0]["profile_id"] == "1" and feats[0]["split"] == "train"
    assert {r["split"] for r in feats} == {"train", "test"}
    summary = list(csv.DictReader((out / "profile_summary.csv").open(encoding="utf-8")))
    assert [r["split"] for r in summary] == ["train", "train", "train", "test"]


def test_make_data_and_errors(tmp_path):
    md = _load_make_data()
    fresh = tmp_path / "fresh.csv"
    md.generate(fresh)
    a = pmsm_temp_feature_lag(DATA)
    b = pmsm_temp_feature_lag(fresh)
    assert a["n_kept"] == b["n_kept"]
    assert a["correlations"] == b["correlations"]
    with pytest.raises(ValueError):
        pmsm_temp_feature_lag(tmp_path / "missing.csv")
    bad = tmp_path / "bad.csv"
    bad.write_text("i_d,i_q\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        pmsm_temp_feature_lag(bad)
    with pytest.raises(ValueError):
        pmsm_temp_feature_lag(DATA, lags=(0, 2))
    with pytest.raises(ValueError):
        pmsm_temp_feature_lag(DATA, n_test_profiles=4)
