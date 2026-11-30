"""Smoke tests for cwru-segment-loader, including a file-level no-leakage check."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from cwru_segment_loader import (assign_splits, cwru_segment_loader, export_label_table,
                                 load_cwru_mat, read_manifest, segment_signal)

DATA = TOOL / "examples" / "data"
MAN = DATA / "manifest.csv"


def test_segment_signal_counts_and_starts():
    segs, st = segment_signal(np.arange(10.0), 4, 0.5)
    assert st.tolist() == [0, 2, 4, 6]
    assert segs.shape == (4, 4) and segs[1].tolist() == [2, 3, 4, 5]
    assert segment_signal(np.arange(3.0), 4)[0].shape == (0, 4)
    with pytest.raises(ValueError):
        segment_signal(np.arange(10.0), 4, 1.0)


def test_load_mat_channels():
    x, rpm = load_cwru_mat(DATA / "105.mat", "DE")
    assert x.shape == (4096,) and rpm == 1797
    assert load_cwru_mat(DATA / "105.mat", "FE")[0].shape == (4096,)
    with pytest.raises(KeyError):
        load_cwru_mat(DATA / "105.mat", "BA")


def test_counts_and_classes():
    ds = cwru_segment_loader(DATA, MAN, 1024, 0.5)
    assert ds.classes == ["B007", "IR007", "IR014", "Normal", "OR007"]
    # 4096 points, step 512 -> 7 segments per file; 5 classes x (2/1/1 files)
    assert ds.train.X.shape == (70, 1024) and ds.val.X.shape == (35, 1024) and ds.test.X.shape == (35, 1024)
    assert np.allclose(ds.train.X.mean(axis=1), 0, atol=1e-9)
    assert np.bincount(ds.test.y).tolist() == [7] * 5


def test_file_split_has_no_leakage_and_splits_loads():
    ds = cwru_segment_loader(DATA, MAN, 1024, 0.5)
    f = [set(s.file_id) for s in (ds.train, ds.val, ds.test)]
    assert not (f[0] & f[1]) and not (f[0] & f[2]) and not (f[1] & f[2])
    assert set(ds.train.load_hp) == {0, 1} and set(ds.val.load_hp) == {2} and set(ds.test.load_hp) == {3}


def test_segment_split_shares_files():
    ds = cwru_segment_loader(DATA, MAN, 1024, 0.5, split_by="segment")
    assert set(ds.train.file_id) == set(ds.test.file_id)
    assert len(ds.train.y) + len(ds.val.y) + len(ds.test.y) == 140


def test_assign_splits_too_few_files():
    m = [r for r in read_manifest(MAN) if r["file_id"] not in ("105", "106")]
    with pytest.raises(ValueError):
        assign_splits(m)


def test_export_label_table(tmp_path):
    ds = cwru_segment_loader(DATA, MAN, 1024, 0.5)
    p = tmp_path / "t.csv"
    assert export_label_table(ds, p) == 140
    lines = p.read_text().splitlines()
    assert lines[0] == "file_id,start,split,fault,diameter_mil,load_hp,class,label" and len(lines) == 141
