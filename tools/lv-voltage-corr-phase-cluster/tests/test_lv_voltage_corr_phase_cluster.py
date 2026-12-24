import csv
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from lv_voltage_corr_phase_cluster import (  # noqa: E402
    average_linkage_cluster,
    diff_correlation,
    fill_missing,
    lv_voltage_corr_phase_cluster,
)

DATA = TOOL / "examples" / "data" / "synthetic_lv_voltage.csv"
LABELS = TOOL / "examples" / "data" / "synthetic_lv_phase_labels.csv"


def _load_make_data():
    spec = importlib.util.spec_from_file_location("lv_phase_make_data", TOOL / "examples" / "make_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_runs_and_outputs(tmp_path):
    res = lv_voltage_corr_phase_cluster(DATA, labels_csv=LABELS, output_dir=tmp_path / "o")
    s = res["summary"]
    assert s["n_users"] == 30 and s["n_samples_used"] == 288 and s["n_rows_dropped"] == 0
    assert [s[f"size_cluster_{c}"] for c in (1, 2, 3)] == [11, 10, 9]
    assert [s[f"phase_cluster_{c}"] for c in (1, 2, 3)] == ["A", "B", "C"]
    assert s["n_correct"] == 28 and s["accuracy"] == pytest.approx(28 / 30)
    assert res["misclassified"] == ["U06", "U21"]
    assert s["mean_corr_within"] > 0.75 > 0.3 > s["mean_corr_between"]
    for f in ("lv_voltage_corr.csv", "lv_phase_assignment.csv", "lv_phase_summary.csv", "lv_phase_misclassified.csv"):
        assert (tmp_path / "o" / f).stat().st_size > 0
    mis = list(csv.DictReader((tmp_path / "o" / "lv_phase_misclassified.csv").open(encoding="utf-8")))
    assert [(m["user_id"], m["archive_phase"], m["predicted_phase"]) for m in mis] == [("U06", "A", "B"), ("U21", "B", "C")]
    corr = list(csv.reader((tmp_path / "o" / "lv_voltage_corr.csv").open(encoding="utf-8")))
    assert len(corr) == 31 and len(corr[0]) == 31


def test_without_labels_uses_cluster_names(tmp_path):
    res = lv_voltage_corr_phase_cluster(DATA, output_dir=tmp_path / "o", make_plot=False)
    assert "accuracy" not in res["summary"]
    assert {r["predicted_phase"] for r in res["rows"]} == {"C1", "C2", "C3"}
    header = (tmp_path / "o" / "lv_phase_assignment.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header == "user_id,cluster,predicted_phase,mean_corr_in_cluster,mean_corr_out_cluster"


def test_correlation_is_symmetric_with_unit_diagonal():
    rng = np.random.default_rng(1)
    V = np.cumsum(rng.normal(size=(50, 5)), axis=0)
    C = diff_correlation(V)
    assert np.allclose(C, C.T)
    assert np.allclose(np.diag(C), 1.0)
    with pytest.raises(ValueError):
        diff_correlation(np.ones((10, 3)))


def test_clustering_separates_two_obvious_groups():
    C = np.array([
        [1.0, 0.9, 0.1, 0.1],
        [0.9, 1.0, 0.1, 0.1],
        [0.1, 0.1, 1.0, 0.8],
        [0.1, 0.1, 0.8, 1.0],
    ])
    labels, merges = average_linkage_cluster(C, 2)
    assert labels.tolist() == [1, 1, 2, 2]
    assert len(merges) == 2
    labels1, _ = average_linkage_cluster(C, 1)
    assert labels1.tolist() == [1, 1, 1, 1]


def test_short_gaps_interpolated_long_gaps_dropped():
    V = np.arange(20, dtype=float).reshape(10, 2)
    V[3, 0] = np.nan          # short interior gap -> interpolated
    V[6:8, 1] = np.nan        # gap of 2 -> interpolated
    F, dropped = fill_missing(V, max_gap=4)
    assert dropped == 0 and not np.isnan(F).any()
    assert F[3, 0] == pytest.approx(6.0)
    V2 = V.copy()
    V2[0, 0] = np.nan         # leading gap cannot be interpolated -> row dropped
    F2, dropped2 = fill_missing(V2, max_gap=4)
    assert dropped2 == 1 and F2.shape[0] == 9


def test_generator_is_deterministic(tmp_path):
    md = _load_make_data()
    v1, l1 = md.generate(tmp_path / "v.csv", tmp_path / "l.csv")
    assert v1.read_text(encoding="utf-8") == DATA.read_text(encoding="utf-8")
    assert l1.read_text(encoding="utf-8") == LABELS.read_text(encoding="utf-8")


def test_demo_script_runs():
    spec = importlib.util.spec_from_file_location("lv_phase_run_demo", TOOL / "examples" / "run_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main()
    assert (TOOL / "examples" / "output" / "lv_voltage_corr_phase_cluster" / "lv_phase_summary.csv").is_file()
