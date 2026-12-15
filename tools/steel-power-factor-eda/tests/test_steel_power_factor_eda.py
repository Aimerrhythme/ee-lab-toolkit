"""Smoke tests for steel-power-factor-eda."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from steel_power_factor_eda import steel_power_factor_eda  # noqa: E402

CSV = TOOL / "examples" / "data" / "steel_sample.csv"


def test_counts_and_ordering():
    res = steel_power_factor_eda(CSV)
    assert res["n_rows"] == 1344
    assert sum(r["n"] for r in res["table"]) == 1344
    med = {}
    for r in res["table"]:
        med.setdefault(r["load_type"], []).append(r["pf_median"])
    assert max(med["Light_Load"]) < min(med["Medium_Load"]) < min(med["Maximum_Load"])


def test_pf_matches_given_column():
    res = steel_power_factor_eda(CSV)
    assert res["max_abs_pf_diff"] < 0.01
    assert np.all((res["pf_calc"] > 0) & (res["pf_calc"] <= 1))


def test_threshold_and_outputs(tmp_path):
    lo = steel_power_factor_eda(CSV, 0.80)["low_pf_frac"]
    hi = steel_power_factor_eda(CSV, 0.95)["low_pf_frac"]
    assert lo < hi
    steel_power_factor_eda(CSV, 0.9, tmp_path / "t.csv", tmp_path / "f.png")
    assert (tmp_path / "t.csv").stat().st_size > 100
    assert (tmp_path / "f.png").stat().st_size > 1000


def test_missing_column(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        steel_power_factor_eda(bad)
