"""Smoke tests for tsa-feature-table-baseline.

``examples/make_data.py`` is loaded by file path under a unique module name
so a root-level pytest does not cache it as ``make_data``.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from tsa_feature_table_baseline import (  # noqa: E402
    classification_metrics,
    confusion_counts,
    fit_logistic,
    fit_tree,
    load_tsa_csv,
    predict_logistic,
    predict_tree,
    sample_weights,
    stratified_split,
    tsa_feature_table_baseline,
)

DATA = TOOL / "examples" / "data" / "tsa_feature_table.csv"


def _load_make_data():
    script = TOOL / "examples" / "make_data.py"
    spec = importlib.util.spec_from_file_location("tsa_feature_table_baseline_make_data", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(result, model):
    return next(r for r in result["table"] if r["model"] == model)


def test_confusion_and_miss_rate_definition():
    y = np.array([1, 1, 1, 1, 0, 0, 0, 0, 0, 0])
    p = np.array([1, 1, 1, 0, 0, 0, 0, 0, 1, 1])
    assert confusion_counts(y, p) == (4, 2, 1, 3)  # tn, fp, fn, tp
    m = classification_metrics(y, p, "x", 0.5)
    assert m["miss_rate"] == pytest.approx(0.25)  # unstable predicted stable
    assert m["false_alarm_rate"] == pytest.approx(2 / 6)
    assert m["balanced_accuracy"] == pytest.approx(0.5 * (0.75 + 4 / 6))


def test_stratified_split_is_deterministic_and_stratified():
    y = np.array([0] * 70 + [1] * 30)
    train, test = stratified_split(y, 0.3)
    assert len(test) == 30 and y[test].sum() == 9
    assert np.intersect1d(train, test).size == 0 and len(train) + len(test) == 100
    again = stratified_split(y, 0.3)
    assert np.array_equal(again[1], test)
    with pytest.raises(ValueError, match="test_frac"):
        stratified_split(y, 1.0)


def test_balanced_weights_and_models_on_separable_toy():
    rng = np.random.default_rng(0)
    x = np.r_[rng.normal(-2, 0.5, 40), rng.normal(2, 0.5, 10)][:, None]
    y = np.r_[np.zeros(40, int), np.ones(10, int)]
    w = sample_weights(y, "balanced")
    assert w[y == 1].sum() == pytest.approx(w[y == 0].sum())
    b0, beta, _ = fit_logistic(x, y, w, l2=1.0)
    assert beta[0] > 0
    assert np.all((predict_logistic(x, b0, beta) >= 0.5) == (y == 1))
    tree = fit_tree(x, y, w, max_depth=2, min_leaf=3)
    assert tree["feature"][0] == 0
    assert np.all((predict_tree(x, tree) >= 0.5) == (y == 1))
    with pytest.raises(ValueError, match="class_weight"):
        sample_weights(y, "auto")


def test_demo_baselines():
    r = tsa_feature_table_baseline(DATA)
    assert r["n"] == 600 and len(r["feature_names"]) == 8
    assert r["balance"]["all"]["unstable"] == 134
    assert r["balance"]["test"]["n"] == 179 and r["balance"]["test"]["unstable"] == 40
    maj, lr, tree = _row(r, "majority"), _row(r, "logistic"), _row(r, "tree")
    # accuracy trap: always-stable looks fine on accuracy but misses every unstable case
    assert maj["accuracy"] > 0.75 and maj["miss_rate"] == 1.0
    assert lr["fn"] + lr["tp"] == 40
    assert lr["miss_rate"] < 0.15 and lr["balanced_accuracy"] > 0.9
    assert tree["miss_rate"] < 0.3 and tree["balanced_accuracy"] > 0.8
    scan = r["threshold_scan"]
    miss = [s["miss_rate"] for s in scan]
    fa = [s["false_alarm_rate"] for s in scan]
    assert all(a <= b + 1e-12 for a, b in zip(miss, miss[1:]))  # lower threshold -> fewer misses
    assert all(a >= b - 1e-12 for a, b in zip(fa, fa[1:]))
    assert "miss_rate" in r["summary"] and r["tree_rules"][0].count("<=") == 1


def test_options_outputs_and_invalid_inputs(tmp_path):
    r = tsa_feature_table_baseline(DATA, features=["clear_time_s", "load_level_pu"], class_weight="none",
                                   max_depth=1, output_csv=tmp_path / "m.csv", output_png=tmp_path / "f.png")
    assert r["feature_names"] == ["clear_time_s", "load_level_pu"] and r["tree"]["feature"].size == 3
    lines = (tmp_path / "m.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("model,threshold,tn,fp,fn,tp") and len(lines) == 4
    assert (tmp_path / "f.png").stat().st_size > 1000
    with pytest.raises(ValueError, match="threshold"):
        tsa_feature_table_baseline(DATA, threshold=1.0)
    with pytest.raises(ValueError, match="missing column"):
        load_tsa_csv(DATA, label_col="stable")
    bad = tmp_path / "bad.csv"
    bad.write_text("a,unstable\n" + "".join(f"{i},2\n" for i in range(12)), encoding="utf-8")
    with pytest.raises(ValueError, match="0 \\(stable\\)"):
        load_tsa_csv(bad)


def test_make_data_is_loaded_by_unique_module_name(tmp_path):
    assert "make_data" not in sys.modules
    module = _load_make_data()
    assert module.__name__ == "tsa_feature_table_baseline_make_data"
    assert "make_data" not in sys.modules
    written = module.write_csv(tmp_path / "tsa.csv")
    assert written.read_text(encoding="utf-8") == DATA.read_text(encoding="utf-8")


def test_run_demo_script():
    completed = subprocess.run(
        [sys.executable, str(TOOL / "examples" / "run_demo.py")],
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "logistic,0.5000" in completed.stdout and "tree rules:" in completed.stdout
    out = TOOL / "examples" / "output"
    assert (out / "tsa_feature_table_baseline_demo.png").is_file()
    assert (out / "tsa_feature_table_baseline_demo.csv").is_file()
