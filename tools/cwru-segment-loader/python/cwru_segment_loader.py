"""Read CWRU-style bearing vibration .mat files, cut fixed-length segments, build a label table.

Teaching tool. A manifest CSV (file_id,fault,diameter_mil,load_hp) maps each <file_id>.mat to
its condition. Each .mat holds variables named like X105_DE_time / X105_FE_time / X105RPM
(the naming used by the public CWRU bearing data center files).
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

__all__ = ["SegmentSet", "CWRUDataset", "read_manifest", "load_cwru_mat", "segment_signal",
           "assign_splits", "cwru_segment_loader", "export_label_table"]


@dataclass
class SegmentSet:
    """X: (n, seg_len); y: class index (0-based); the other fields are per-segment metadata."""

    X: np.ndarray
    y: np.ndarray
    file_id: list
    start: np.ndarray   # 0-based first sample of the segment inside its file
    load_hp: np.ndarray


@dataclass
class CWRUDataset:
    train: SegmentSet
    val: SegmentSet
    test: SegmentSet
    classes: list          # sorted class names, e.g. "IR007" = inner race, 7 mil
    fs: float
    seg_len: int
    channel: str
    split_by: str
    table: list = field(default_factory=list)   # one dict per segment (all splits)

    def summary(self):
        n = [len(self.train.y), len(self.val.y), len(self.test.y)]
        return (f"cwru-segment-loader: classes={len(self.classes)} seg_len={self.seg_len} "
                f"split_by={self.split_by} train={n[0]} val={n[1]} test={n[2]} segments")


def read_manifest(path):
    """Return a list of dicts: file_id (str), fault, diameter_mil (int), load_hp (int), class."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            fault = r["fault"].strip()
            dia = int(r["diameter_mil"])
            name = "Normal" if fault == "Normal" else f"{fault}{dia:03d}"
            rows.append({"file_id": r["file_id"].strip(), "fault": fault, "diameter_mil": dia,
                         "load_hp": int(r["load_hp"]), "class": name})
    if not rows:
        raise ValueError("manifest is empty")
    return rows


def load_cwru_mat(path, channel="DE"):
    """Return (signal 1-D float array, rpm or nan) for channel 'DE', 'FE' or 'BA'."""
    from scipy.io import loadmat

    m = loadmat(str(path))
    suffix = f"_{channel}_time"
    keys = [k for k in m if not k.startswith("__") and k.endswith(suffix)]
    if len(keys) != 1:
        raise KeyError(f"{Path(path).name}: expected exactly one *{suffix} variable, found {keys}")
    x = np.asarray(m[keys[0]], dtype=float).ravel()
    rpm_keys = [k for k in m if not k.startswith("__") and k.endswith("RPM")]
    rpm = float(np.ravel(m[rpm_keys[0]])[0]) if rpm_keys else float("nan")
    return x, rpm


def segment_signal(x, seg_len, overlap=0.0):
    """Cut x into windows of seg_len points. Step = round(seg_len*(1-overlap)).

    Incomplete tail points are dropped. Returns (segments (n, seg_len), start indices)."""
    x = np.asarray(x, dtype=float).ravel()
    if seg_len < 2:
        raise ValueError("seg_len must be >= 2")
    if not 0 <= overlap < 1:
        raise ValueError("overlap must be in [0, 1)")
    step = max(1, int(math.floor(seg_len * (1 - overlap) + 0.5)))
    if len(x) < seg_len:
        return np.zeros((0, seg_len)), np.zeros(0, dtype=int)
    starts = np.arange(0, len(x) - seg_len + 1, step)
    return np.stack([x[s:s + seg_len] for s in starts]), starts


def _count(n, p):
    return int(math.floor(n * p + 0.5))


def assign_splits(manifest, split=(0.5, 0.25, 0.25)):
    """File-level, class-stratified split: {file_id: 0/1/2 = train/val/test}.

    Within each class the files are sorted by (load_hp, file_id) and cut by the ratios, so
    different loads land in different splits and no file is shared between splits."""
    if len(split) != 3 or min(split) <= 0 or abs(sum(split) - 1) > 1e-9:
        raise ValueError("split must be three positive numbers summing to 1")
    out = {}
    for cls in sorted({r["class"] for r in manifest}):
        files = sorted((r for r in manifest if r["class"] == cls),
                       key=lambda r: (r["load_hp"], r["file_id"]))
        n = len(files)
        n_tr, n_va = _count(n, split[0]), _count(n, split[1])
        if n_tr < 1 or n_va < 1 or n - n_tr - n_va < 1:
            raise ValueError(f"class {cls} has {n} files: too few for a 3-way file-level split")
        for i, r in enumerate(files):
            out[r["file_id"]] = 0 if i < n_tr else (1 if i < n_tr + n_va else 2)
    return out


def cwru_segment_loader(data_dir, manifest_csv, seg_len=1024, overlap=0.5, split=(0.5, 0.25, 0.25),
                        channel="DE", normalize="segment", split_by="file", fs=12000.0):
    """Load every manifest file, segment it and split it.

    split_by='file'    : whole files go to one split (default, no overlap leakage).
    split_by='segment' : each file is cut in time order by the ratios, so all splits share the
                         same files/loads (shown only to contrast with 'file').
    normalize: 'segment' (zero mean, unit std per segment) or 'none'."""
    if normalize not in ("segment", "none"):
        raise ValueError("normalize must be 'segment' or 'none'")
    if split_by not in ("file", "segment"):
        raise ValueError("split_by must be 'file' or 'segment'")
    manifest = read_manifest(manifest_csv)
    classes = sorted({r["class"] for r in manifest})
    file_split = assign_splits(manifest, split) if split_by == "file" else None
    bufs = [dict(X=[], y=[], f=[], s=[], l=[]) for _ in range(3)]
    table = []
    for r in sorted(manifest, key=lambda r: r["file_id"]):
        x, _ = load_cwru_mat(Path(data_dir) / f"{r['file_id']}.mat", channel)
        segs, starts = segment_signal(x, seg_len, overlap)
        n = len(starts)
        if normalize == "segment":
            sd = segs.std(axis=1, keepdims=True)
            segs = (segs - segs.mean(axis=1, keepdims=True)) / np.where(sd == 0, 1.0, sd)
        for k in range(n):
            if split_by == "file":
                sp = file_split[r["file_id"]]
            else:
                sp = 0 if k < _count(n, split[0]) else (1 if k < _count(n, split[0]) + _count(n, split[1]) else 2)
            b = bufs[sp]
            b["X"].append(segs[k]); b["y"].append(classes.index(r["class"]))
            b["f"].append(r["file_id"]); b["s"].append(int(starts[k])); b["l"].append(r["load_hp"])
            table.append({"file_id": r["file_id"], "start": int(starts[k]), "split": ("train", "val", "test")[sp],
                          "fault": r["fault"], "diameter_mil": r["diameter_mil"],
                          "load_hp": r["load_hp"], "class": r["class"], "label": classes.index(r["class"])})
    sets = [SegmentSet(np.array(b["X"]).reshape(-1, seg_len), np.array(b["y"], dtype=int), b["f"],
                       np.array(b["s"], dtype=int), np.array(b["l"], dtype=int)) for b in bufs]
    return CWRUDataset(sets[0], sets[1], sets[2], classes, fs, seg_len, channel, split_by, table)


def export_label_table(ds, path):
    """Write one row per segment: file_id,start,split,fault,diameter_mil,load_hp,class,label."""
    cols = ["file_id", "start", "split", "fault", "diameter_mil", "load_hp", "class", "label"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(ds.table)
    return len(ds.table)
