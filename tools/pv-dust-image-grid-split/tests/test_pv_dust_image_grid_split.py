"""Smoke tests for pv-dust-image-grid-split.

make_data.py is loaded with importlib under a unique module name so a root-level
pytest run does not collide with other tools' examples/make_data.py.
"""

from __future__ import annotations

import csv
import importlib.util
import shutil
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from pv_dust_image_grid_split import (  # noqa: E402
    largest_remainder,
    pv_dust_image_grid_split,
    scan_dataset,
    stratified_split,
)

DATA = TOOL / "examples" / "data" / "pv_dust_synth"


def _load_make_data():
    script = TOOL / "examples" / "make_data.py"
    spec = importlib.util.spec_from_file_location("pv_dust_image_grid_split_make_data", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_scan_and_class_counts():
    classes, recs = scan_dataset(DATA)
    assert classes == ["bird_drop", "clean", "dusty"]
    res = pv_dust_image_grid_split(DATA)
    assert res["n_total"] == 72
    assert dict(zip(res["classes"], res["counts"].tolist())) == {"bird_drop": 12, "clean": 36, "dusty": 24}
    assert res["imbalance_ratio"] == pytest.approx(3.0)
    assert res["sizes"] == [(64, 64)]
    assert len(recs) == 72


def test_split_is_stratified_disjoint_and_complete():
    res = pv_dust_image_grid_split(DATA)
    splits = [r["split"] for r in res["records"]]
    assert set(splits) == {"train", "val", "test"}
    assert res["split_counts"].sum() == 72
    assert (res["split_counts"].sum(axis=1) == res["counts"]).all()
    assert res["split_counts"].sum(axis=0).tolist() == [50, 12, 10]
    for row, n in zip(res["split_counts"], res["counts"]):
        assert abs(row[0] / n - 0.7) <= 0.1          # each class keeps roughly the train share
        assert row[1] > 0 and row[2] > 0             # every class appears in val and test
    assert len({r["path"] for r in res["records"]}) == 72


def test_seed_reproducible_and_changes_assignment():
    a = pv_dust_image_grid_split(DATA, seed=42)
    b = pv_dust_image_grid_split(DATA, seed=42)
    c = pv_dust_image_grid_split(DATA, seed=7)
    sa = [r["split"] for r in a["records"]]
    assert sa == [r["split"] for r in b["records"]]
    assert sa != [r["split"] for r in c["records"]]
    assert (a["split_counts"] == c["split_counts"]).all()   # counts depend on n and fractions only


def test_largest_remainder_and_small_classes():
    assert largest_remainder(36, (0.7, 0.15, 0.15)) == [25, 6, 5]
    assert largest_remainder(12, (0.7, 0.15, 0.15)) == [8, 2, 2]
    assert sum(largest_remainder(7, (0.7, 0.15, 0.15))) == 7
    classes = ["a", "b"]
    recs = [{"class": "a", "file": f"{i}"} for i in range(3)] + [{"class": "b", "file": f"{i}"} for i in range(1)]
    sp = stratified_split(classes, recs, (0.7, 0.15, 0.15), 0)
    assert len(sp) == 4 and all(s in ("train", "val", "test") for s in sp)
    with pytest.raises(ValueError):
        stratified_split(classes, recs, (0.7, 0.2, 0.2), 0)


def test_outputs_written(tmp_path):
    res = pv_dust_image_grid_split(DATA, output_dir=tmp_path / "t", output_png=tmp_path / "g.png")
    for f in ("split_manifest.csv", "class_counts.csv", "split_counts.csv", "image_quality.csv"):
        assert (tmp_path / "t" / f).stat().st_size > 0
    rows = list(csv.DictReader(open(tmp_path / "t" / "split_manifest.csv", encoding="utf-8")))
    assert len(rows) == 72 and list(rows[0]) == ["path", "class", "split", "width", "height", "brightness", "contrast"]
    assert (tmp_path / "g.png").stat().st_size > 1000
    assert res["grid"].shape == (3 * 64 + 2 * 2, 6 * 64 + 5 * 2, 3)


def test_make_data_regenerates_same_layout(tmp_path):
    md = _load_make_data()
    root = tmp_path / "regen"
    counts = md.generate(root, seed=md.SEED, counts={"clean": 5, "dusty": 3})
    assert counts == {"clean": 5, "dusty": 3}
    res = pv_dust_image_grid_split(root)
    assert res["classes"] == ["clean", "dusty"] and res["counts"].tolist() == [5, 3]
    # committed sample equals a fresh generation with the default seed
    fresh = tmp_path / "fresh"
    md.generate(fresh)
    a = pv_dust_image_grid_split(DATA)
    b = pv_dust_image_grid_split(fresh)
    assert [r["split"] for r in a["records"]] == [r["split"] for r in b["records"]]
    assert np.allclose([r["brightness"] for r in a["records"]], [r["brightness"] for r in b["records"]])
    shutil.rmtree(fresh)


def test_missing_folder(tmp_path):
    with pytest.raises(ValueError):
        pv_dust_image_grid_split(tmp_path / "nope")
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError):
        pv_dust_image_grid_split(tmp_path / "empty")
