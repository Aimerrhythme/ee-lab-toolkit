import csv
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from magnet_steinmetz_baseline import (  # noqa: E402
    fit_steinmetz,
    load_core_loss,
    magnet_steinmetz_baseline,
    steinmetz_predict,
)

DATA = TOOL / "examples" / "data" / "core_loss_synth.csv"


def _load_make_data():
    spec = importlib.util.spec_from_file_location("steinmetz_make_data", TOOL / "examples" / "make_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_exact_recovery_on_pure_steinmetz(tmp_path):
    k, a, b = 12.0, 1.55, 2.45
    rows = ["f_hz,b_pk_t,p_v_w_m3"]
    for fr in (5e4, 1e5, 3e5):
        for bb in (0.05, 0.1, 0.2):
            rows.append(f"{fr},{bb},{k * fr ** a * bb ** b!r}")
    p = tmp_path / "pure.csv"
    p.write_text("\n".join(rows) + "\n", encoding="utf-8")
    res = magnet_steinmetz_baseline(p)
    assert res["params"]["k"] == pytest.approx(k, rel=1e-9)
    assert res["params"]["alpha"] == pytest.approx(a, abs=1e-9)
    assert res["params"]["beta"] == pytest.approx(b, abs=1e-9)
    assert res["metrics"]["mape_pct"] == pytest.approx(0.0, abs=1e-7)
    assert res["metrics"]["r2_log"] == pytest.approx(1.0, abs=1e-12)


def test_synth_fit_is_plausible():
    res = magnet_steinmetz_baseline(DATA)
    assert res["n"] == 40
    assert res["frequencies_hz"] == [50000.0, 100000.0, 200000.0, 300000.0, 500000.0]
    p = res["params"]
    assert 1.3 < p["alpha"] < 1.8
    assert 2.1 < p["beta"] < 2.8
    assert p["k"] > 0
    assert 0.95 < res["metrics"]["r2_log"] <= 1.0
    assert 0 < res["metrics"]["mape_pct"] < 30
    pred = steinmetz_predict(p, [1e5], [0.1])[0]
    assert pred == pytest.approx(p["k"] * 1e5 ** p["alpha"] * 0.1 ** p["beta"])
    assert sum(r["n"] for r in res["per_frequency"]) == 40


def test_outputs_written(tmp_path):
    res = magnet_steinmetz_baseline(DATA, output_dir=tmp_path / "o")
    out = tmp_path / "o"
    for f in res["files"]:
        assert (out / f).stat().st_size > 0
    params = list(csv.DictReader((out / "steinmetz_params.csv").open(encoding="utf-8")))
    assert len(params) == 1 and params[0]["n"] == "40"
    preds = list(csv.DictReader((out / "steinmetz_predictions.csv").open(encoding="utf-8")))
    assert len(preds) == 40
    rel = np.array([float(r["rel_error"]) for r in preds])
    assert np.mean(np.abs(rel)) * 100 == pytest.approx(res["metrics"]["mape_pct"], abs=1e-3)


def test_make_data_deterministic(tmp_path):
    md = _load_make_data()
    fresh = md.generate(tmp_path / "fresh.csv")
    assert fresh.read_text(encoding="utf-8") == DATA.read_text(encoding="utf-8")


def test_errors(tmp_path):
    with pytest.raises(ValueError):
        magnet_steinmetz_baseline(tmp_path / "missing.csv")
    bad = tmp_path / "bad.csv"
    bad.write_text("f_hz,b_pk_t\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        magnet_steinmetz_baseline(bad)
    neg = tmp_path / "neg.csv"
    neg.write_text("f_hz,b_pk_t,p_v_w_m3\n1e5,0.1,100\n1e5,0.2,-5\n2e5,0.1,300\n2e5,0.2,900\n", encoding="utf-8")
    with pytest.raises(ValueError):
        magnet_steinmetz_baseline(neg)
    few = tmp_path / "few.csv"
    few.write_text("f_hz,b_pk_t,p_v_w_m3\n1e5,0.1,100\n2e5,0.2,900\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_core_loss(few)
    with pytest.raises(ValueError):
        fit_steinmetz([1e5] * 4, [0.1] * 4, [100, 110, 90, 105])
