import csv
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from battery_dqv_feature_extract import (  # noqa: E402
    battery_dqv_feature_extract,
    dqv_features_from_curves,
    load_dqv_csv,
)

DATA = TOOL / "examples" / "data" / "synthetic_dqv_cells.csv"
HEADER = "cell_id,cycle,voltage_v,discharge_capacity_ah,cycle_life\n"


def _load_make_data():
    spec = importlib.util.spec_from_file_location("battery_dqv_make_data", TOOL / "examples" / "make_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_runs_and_outputs(tmp_path):
    res = battery_dqv_feature_extract(DATA, output_dir=tmp_path / "o")
    assert len(res["rows"]) == 24
    assert res["cycle_early"] == 10 and res["cycle_late"] == 100
    for f in ("dqv_features.csv", "dqv_curves.csv", "dqv_life_fit.csv", "dqv_features.png"):
        assert (tmp_path / "o" / f).stat().st_size > 0
    feats = list(csv.DictReader((tmp_path / "o" / "dqv_features.csv").open(encoding="utf-8")))
    assert len(feats) == 24
    curves = list(csv.DictReader((tmp_path / "o" / "dqv_curves.csv").open(encoding="utf-8")))
    assert len(curves) == 24 * 1000
    for r in res["rows"]:
        assert r["min_dq"] < 0  # later cycle delivers less capacity
        assert r["var_dq"] > 0
    fit = res["fit"]["var"]
    assert fit["n"] == 24
    assert fit["pearson_r"] < -0.9  # larger early-cycle dQ variance -> shorter life


def test_linear_curves_known_answer():
    # Q10(V) = 3.5 - V, Q100(V) = 0.9 * (3.5 - V)  =>  dQ = -0.1 * (3.5 - V)
    v = np.linspace(2.0, 3.5, 50)
    q10 = 3.5 - v
    q100 = 0.9 * (3.5 - v)
    grid, qe, ql, dq, f = dqv_features_from_curves(v[::-1], q10[::-1], v, q100, n_grid=101)
    assert np.allclose(dq, -0.1 * (3.5 - grid))
    expected = -0.1 * (3.5 - grid)
    assert f["var_dq"] == pytest.approx(np.mean((expected - expected.mean()) ** 2))
    assert f["min_dq"] == pytest.approx(expected.min())
    assert f["mean_dq"] == pytest.approx(expected.mean())
    assert f["v_low"] == pytest.approx(2.0) and f["v_high"] == pytest.approx(3.5)


def test_identical_cycles_give_zero_dq():
    v = np.linspace(2.0, 3.4, 40)
    q = 3.4 - v
    _, _, _, dq, f = dqv_features_from_curves(v, q, v, q)
    assert np.allclose(dq, 0)
    assert f["var_dq"] == 0
    assert np.isnan(f["log10_var_dq"])


def test_window_and_duplicates():
    v1 = np.array([3.4, 3.2, 3.2, 3.0, 2.5])
    q1 = np.array([0.0, 0.4, 0.6, 0.8, 1.0])  # duplicate 3.2 V averaged to 0.5
    v2 = np.array([3.3, 3.0, 2.7, 2.2])
    q2 = np.array([0.0, 0.7, 0.9, 1.0])
    grid, qe, _, _, f = dqv_features_from_curves(v1, q1, v2, q2, n_grid=11)
    assert f["v_low"] == pytest.approx(2.5) and f["v_high"] == pytest.approx(3.3)
    # the curve on the grid equals linear interpolation of the duplicate-averaged samples
    assert np.allclose(qe, np.interp(grid, [2.5, 3.0, 3.2, 3.4], [1.0, 0.8, 0.5, 0.0]))
    _, _, _, _, f2 = dqv_features_from_curves(v1, q1, v2, q2, n_grid=11, v_min=2.8, v_max=3.1)
    assert f2["v_low"] == pytest.approx(2.8) and f2["v_high"] == pytest.approx(3.1)


def test_no_life_column(tmp_path):
    rows = list(csv.reader(DATA.open(encoding="utf-8")))
    p = tmp_path / "nolife.csv"
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        for r in rows:
            w.writerow(r[:4])
    res = battery_dqv_feature_extract(p, output_dir=tmp_path / "o")
    assert res["fit"] is None
    assert "dqv_life_fit.csv" not in res["files"]
    assert (tmp_path / "o" / "dqv_features.png").is_file()


def test_make_data_deterministic(tmp_path):
    md = _load_make_data()
    fresh = md.generate(tmp_path / "fresh.csv")
    assert fresh.read_text(encoding="utf-8") == DATA.read_text(encoding="utf-8")
    d = load_dqv_csv(DATA)
    assert len(set(d["cell_id"])) == 24
    assert set(np.unique(d["cycle"])) == {10, 100}


def test_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        battery_dqv_feature_extract(tmp_path / "missing.csv")
    bad = tmp_path / "bad.csv"
    bad.write_text("cell_id,cycle,voltage_v\nA,10,3.2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_dqv_csv(bad)
    neg = tmp_path / "neg.csv"
    neg.write_text(HEADER + "A,10,3.2,-0.1,500\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_dqv_csv(neg)
    miss = tmp_path / "miss.csv"
    miss.write_text(HEADER + "A,10,3.2,0.1,500\nA,10,3.0,0.5,500\n", encoding="utf-8")
    with pytest.raises(ValueError):
        battery_dqv_feature_extract(miss)
    with pytest.raises(ValueError):
        battery_dqv_feature_extract(DATA, cycle_early=10, cycle_late=10)
    with pytest.raises(ValueError):
        dqv_features_from_curves([3.0, 2.9], [0.1, 0.2], [2.5, 2.4], [0.1, 0.2])
