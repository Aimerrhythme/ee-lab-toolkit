"""Smoke tests for pv-ir-metadata-explorer.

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

from pv_ir_metadata_explorer import (  # noqa: E402
    class_counts,
    format_summary,
    load_metadata,
    pv_ir_metadata_explorer,
    seeded_sample,
)

DATA = TOOL / "examples" / "data" / "ir_synth"
EXPECTED = {
    "No-Anomaly": 60, "Cell": 12, "Vegetation": 10, "Diode": 9, "Hot-Spot": 8,
    "Shadowing": 7, "Cell-Multi": 6, "Diode-Multi": 5, "Soiling": 5,
    "Cracking": 4, "Offline-Module": 4, "Hot-Spot-Multi": 3,
}


def _load_make_data():
    spec = importlib.util.spec_from_file_location(
        "pv_ir_metadata_explorer_make_data", TOOL / "examples" / "make_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_metadata_and_counts():
    recs = load_metadata(DATA)
    assert len(recs) == 133
    assert [int(r["id"]) for r in recs] == list(range(133))
    res = pv_ir_metadata_explorer(DATA)
    assert len(res["classes"]) == 12
    assert dict(zip(res["classes"], res["counts"].tolist())) == EXPECTED
    assert res["counts"].tolist() == sorted(res["counts"].tolist(), reverse=True)
    assert res["imbalance_ratio"] == pytest.approx(20.0)
    assert res["majority_class"] == "No-Anomaly" and res["minority_class"] == "Hot-Spot-Multi"
    assert "imbalance ratio" in format_summary(res)


def test_seeded_sample_deterministic_and_padding():
    assert seeded_sample(10, 4, 42) == seeded_sample(10, 4, 42)
    assert len(set(seeded_sample(10, 4, 42))) == 4
    a = pv_ir_metadata_explorer(DATA, seed=42)
    b = pv_ir_metadata_explorer(DATA, seed=42)
    assert a["sample_ids"] == b["sample_ids"]
    by_id = {r["id"]: r["anomaly_class"] for r in a["records"]}
    for cls, ids in zip(a["classes"], a["sample_ids"]):
        assert len(ids) == min(4, EXPECTED[cls])
        assert all(by_id[i] == cls for i in ids)
    # Hot-Spot-Multi has only 3 images -> 3 samples, 4th board slot padded
    assert len(a["sample_ids"][-1]) == 3
    # board: 12 rows of 24*4 px plus gaps of 2
    assert a["board"].shape == (12 * 96 + 13 * 2, 4 * 160 + 5 * 2)


def test_outputs_written(tmp_path):
    res = pv_ir_metadata_explorer(DATA, output_dir=tmp_path / "o")
    for f in ("class_counts.csv", "board_samples.csv", "class_distribution.png", "class_board.png"):
        assert (tmp_path / "o" / f).stat().st_size > 0
    rows = list(csv.DictReader(open(tmp_path / "o" / "class_counts.csv", encoding="utf-8")))
    assert list(rows[0]) == ["rank", "class", "count", "share"]
    assert len(rows) == 12 and sum(int(r["count"]) for r in rows) == 133
    brows = list(csv.DictReader(open(tmp_path / "o" / "board_samples.csv", encoding="utf-8")))
    assert len(brows) == 12 * 4 - 1
    assert res["files"]


def test_make_data_regenerates_same_layout(tmp_path):
    md = _load_make_data()
    fresh = tmp_path / "fresh"
    counts = md.generate(fresh)
    assert counts == EXPECTED
    a = pv_ir_metadata_explorer(DATA)
    b = pv_ir_metadata_explorer(fresh)
    assert [r["anomaly_class"] for r in a["records"]] == [r["anomaly_class"] for r in b["records"]]
    assert a["sample_ids"] == b["sample_ids"]
    small = tmp_path / "small"
    md.generate(small, counts={"No-Anomaly": 5, "Hot-Spot": 2})
    r = pv_ir_metadata_explorer(small, per_class=3)
    assert r["classes"] == ["No-Anomaly", "Hot-Spot"] and r["counts"].tolist() == [5, 2]


def test_errors(tmp_path):
    with pytest.raises(ValueError):
        pv_ir_metadata_explorer(tmp_path / "nope")
    (tmp_path / "module_metadata.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        load_metadata(tmp_path)
    with pytest.raises(ValueError):
        pv_ir_metadata_explorer(DATA, per_class=0)
    assert class_counts([{"anomaly_class": "b"}, {"anomaly_class": "a"}])[0] == ["a", "b"]
