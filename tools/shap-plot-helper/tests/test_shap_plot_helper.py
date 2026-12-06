"""Smoke tests for shap-plot-helper."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pytest

matplotlib.use("Agg")

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from shap_plot_helper import explain, load_table, shap_plot_helper, train_model  # noqa: E402

DATA = TOOL / "examples" / "data" / "synthetic_pv_features.csv"


def test_efficiency_and_irrelevant_feature(tmp_path):
    r = shap_plot_helper(DATA, output_dir=tmp_path, n_explain=60, n_background=20, method="exact")
    assert r["method"] == "exact"
    assert r["max_efficiency_err"] < 1e-8
    assert r["top_feature"] == "irradiance"
    imp = dict(zip(r["names"], r["importance"]))
    assert imp["humidity"] < 0.1 * imp["irradiance"]
    for p in r["figures"].values():
        assert Path(p).stat().st_size > 1000


def test_perm_close_to_exact():
    names, X, y = load_table(DATA)
    model, _ = train_model(X, y, use_xgboost=False)
    Xe, bg = X[:10], X[100:115]
    pe, b1, _ = explain(model, Xe, bg, "exact")
    pp, b2, _ = explain(model, Xe, bg, "perm", n_perm=300)
    assert b1 == b2
    assert np.allclose(pp.sum(1), pe.sum(1), atol=1e-8)  # efficiency holds exactly
    assert np.max(np.abs(pp - pe)) < 0.5 * np.abs(pe).max()


def test_matches_shap_tree_explainer():
    shap = pytest.importorskip("shap")  # noqa: F841
    names, X, y = load_table(DATA)
    model, _ = train_model(X, y, use_xgboost=False)
    Xe, bg = X[:8], X[100:115]
    pe, _, _ = explain(model, Xe, bg, "exact")
    pt, _, used = explain(model, Xe, bg, "tree")
    assert used == "tree"
    assert np.allclose(pe, pt, atol=1e-6)


def test_bad_csv(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("a,y\n1,x\n")
    with pytest.raises(ValueError):
        load_table(p)


def test_demo_runs():
    proc = subprocess.run([sys.executable, str(TOOL / "examples" / "run_demo.py")],
                          capture_output=True, text=True, check=True)
    assert "top_feature=irradiance" in proc.stdout
    assert (TOOL / "examples" / "output" / "shap_waterfall.png").is_file()
