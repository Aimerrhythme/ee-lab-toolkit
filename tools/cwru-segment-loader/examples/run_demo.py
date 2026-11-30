"""Demo: load the synthetic CWRU-style files, segment, split by file, export labels, plot."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from cwru_segment_loader import cwru_segment_loader, export_label_table

DATA = TOOL / "examples" / "data"
OUT = TOOL / "examples" / "output"


def main():
    ds = cwru_segment_loader(DATA, DATA / "manifest.csv", seg_len=1024, overlap=0.5)
    print(ds.summary())
    print("classes:", ", ".join(ds.classes))
    for name in ("train", "val", "test"):
        s = getattr(ds, name)
        counts = np.bincount(s.y, minlength=len(ds.classes))
        loads = sorted(set(s.load_hp.tolist()))
        print(f"{name}: X{s.X.shape} per-class={counts.tolist()} loads={loads} files={len(set(s.file_id))}")
    OUT.mkdir(parents=True, exist_ok=True)
    n = export_label_table(ds, OUT / "label_table.csv")
    print(f"label table saved: {OUT / 'label_table.csv'} ({n} rows)")

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not available; figure skipped")
        return
    fig, axes = plt.subplots(len(ds.classes), 1, figsize=(9, 8), sharex=True)
    for c, ax in enumerate(axes):
        i = int(np.flatnonzero(ds.train.y == c)[0])
        ax.plot(np.arange(ds.seg_len) / ds.fs * 1000, ds.train.X[i], lw=0.7)
        ax.set_ylabel(ds.classes[c], rotation=0, ha="right")
    axes[-1].set_xlabel("time (ms), first training segment of each class (per-segment z-score)")
    fig.suptitle("Synthetic CWRU-style DE vibration segments")
    png = OUT / "cwru_segment_loader_demo.png"
    fig.tight_layout()
    fig.savefig(png, dpi=110)
    print(f"figure saved: {png}")


if __name__ == "__main__":
    main()
