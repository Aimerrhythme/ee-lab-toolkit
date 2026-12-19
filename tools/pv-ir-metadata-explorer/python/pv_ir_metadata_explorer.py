"""PV infrared image metadata statistics and class comparison board.

Mirrors ``matlab/pv_ir_metadata_explorer.m``.

Input: an InfraredSolarModules-style folder containing ``module_metadata.json``
(``{"<id>": {"image_filepath": "images/<id>.jpg", "anomaly_class": "<class>"}}``) and the images.

Steps (deterministic, so Python and MATLAB give the same tables and the same board):
  1. load metadata; entries are ordered by numeric id (non-numeric ids after, by text)
  2. count samples per class; classes sorted by count descending, ties by class name
  3. imbalance ratio = max class count / min class count
  4. bar chart of the sorted class distribution
  5. seeded sample: within each class, images are numbered j = 0..n-1 in id order and get a
     key  u = frac((j + 1 + seed) * PHI),  PHI = (sqrt(5) - 1) / 2; the ``per_class`` smallest
     keys (ties: smaller j) are shown, in ascending key order. No RNG, so both languages agree.
  6. class comparison board: one row per class (same order as the bar chart), row label =
     class name and count; thumbnails nearest-neighbour enlarged by ``scale``
  7. export class_counts.csv, board_samples.csv, class_distribution PNG and class board PNG
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np

PHI = (math.sqrt(5.0) - 1.0) / 2.0


# ----------------------------------------------------------------- reading
def _id_key(k: str):
    try:
        return (0, int(k), "")
    except ValueError:
        return (1, 0, k)


def load_metadata(data_dir) -> list[dict]:
    """Return records [{id, image_filepath, anomaly_class}] ordered by id."""
    root = Path(data_dir)
    meta_path = root / "module_metadata.json" if root.is_dir() else root
    if not meta_path.is_file():
        raise ValueError(f"module_metadata.json not found: {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if not isinstance(meta, dict) or not meta:
        raise ValueError("module_metadata.json must be a non-empty object mapping ids to entries")
    records = []
    for k in sorted(meta, key=_id_key):
        e = meta[k]
        if not isinstance(e, dict) or "image_filepath" not in e or "anomaly_class" not in e:
            raise ValueError(f"entry {k!r} needs image_filepath and anomaly_class")
        records.append({"id": k, "image_filepath": str(e["image_filepath"]),
                        "anomaly_class": str(e["anomaly_class"])})
    return records


def read_gray(path) -> np.ndarray:
    """Read an image as float grayscale in [0, 1] (RGB averaged, alpha dropped)."""
    from matplotlib import image as mpimg

    a = np.asarray(mpimg.imread(str(path)))
    if a.dtype == np.uint16:
        a = a.astype(float) / 65535.0
    elif a.dtype == np.uint8:
        a = a.astype(float) / 255.0
    else:
        a = a.astype(float)
        if a.size and a.max() > 1.0:
            a = a / 255.0
    if a.ndim == 3:
        a = a[:, :, :3].mean(axis=2)
    return a


# ----------------------------------------------------------------- stats / sampling
def class_counts(records) -> tuple[list[str], np.ndarray]:
    names = sorted({r["anomaly_class"] for r in records})
    cnt = {c: sum(r["anomaly_class"] == c for r in records) for c in names}
    order = sorted(names, key=lambda c: (-cnt[c], c))
    return order, np.array([cnt[c] for c in order], dtype=int)


def seeded_sample(n: int, k: int, seed: int) -> list[int]:
    """Indices j in 0..n-1 of the k smallest keys u = frac((j + 1 + seed) * PHI)."""
    keys = [(((j + 1 + seed) * PHI) % 1.0, j) for j in range(n)]
    keys.sort()
    return [j for _, j in keys[: min(k, n)]]


def resize_nn(img: np.ndarray, h: int, w: int) -> np.ndarray:
    ri = np.minimum((np.arange(h) * img.shape[0]) // h, img.shape[0] - 1)
    ci = np.minimum((np.arange(w) * img.shape[1]) // w, img.shape[1] - 1)
    return img[ri][:, ci]


# ----------------------------------------------------------------- figures
def _plot_distribution(classes, counts, total, ratio, path):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5))
    y = np.arange(len(classes))
    colors = ["#d62728" if c == counts.max() else "#1f77b4" for c in counts]
    ax.barh(y, counts, color=colors)
    ax.set_yticks(y, classes)
    ax.invert_yaxis()
    for i, c in enumerate(counts):
        ax.text(c + 0.01 * counts.max(), i, f"{c} ({100 * c / total:.1f}%)", va="center", fontsize=8)
    ax.set_xlim(0, counts.max() * 1.2)
    ax.set_xlabel("samples")
    ax.set_title(f"Class distribution: {total} images, {len(classes)} classes, "
                 f"imbalance max/min = {ratio:.2f}")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_board(board, classes, counts, samples, path):
    import matplotlib.pyplot as plt

    cols = len(samples[0]) if samples else 1
    fig, ax = plt.subplots(figsize=(2.6 + 1.25 * cols, max(3.0, 0.95 * len(classes) + 0.8)))
    ax.imshow(board, cmap="inferno", vmin=0, vmax=1, interpolation="nearest")
    rh = board.shape[0] / len(classes)
    cw = board.shape[1] / cols
    ax.set_yticks([r * rh + rh / 2 - 0.5 for r in range(len(classes))],
                  [f"{c}\n(n={n})" for c, n in zip(classes, counts)], fontsize=8)
    ax.set_xticks([])
    for r, ids in enumerate(samples):
        for c, i in enumerate(ids):
            ax.text(c * cw + 2, r * rh + 2, f"#{i}", color="white", fontsize=6, va="top", ha="left")
    ax.set_title("Class comparison board (rows = classes, seeded random samples)")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ----------------------------------------------------------------- main
def pv_ir_metadata_explorer(data_dir, output_dir=None, per_class=4, seed=42, scale=4):
    """Explore InfraredSolarModules-style metadata; optionally write CSV tables and figures."""
    per_class, seed, scale = int(per_class), int(seed), int(scale)
    if per_class < 1 or scale < 1 or seed < 0:
        raise ValueError("per_class and scale must be >= 1, seed must be >= 0")
    root = Path(data_dir)
    img_root = root if root.is_dir() else root.parent
    records = load_metadata(root)
    classes, counts = class_counts(records)
    total = len(records)
    ratio = float(counts.max() / counts.min())

    cache: dict[str, np.ndarray] = {}

    def thumb(rec):
        p = img_root / rec["image_filepath"]
        if not p.is_file():
            raise ValueError(f"image not found: {p}")
        if rec["id"] not in cache:
            cache[rec["id"]] = read_gray(p)
        return cache[rec["id"]]

    samples, sample_ids = [], []
    for cls in classes:
        members = [r for r in records if r["anomaly_class"] == cls]
        idx = seeded_sample(len(members), per_class, seed)
        picked = [members[j] for j in idx]
        samples.append(picked + [None] * (per_class - len(picked)))
        sample_ids.append([r["id"] for r in picked])

    h0, w0 = next(thumb(r).shape for row in samples for r in row if r is not None)
    th, tw, gap = h0 * scale, w0 * scale, max(1, scale // 2)
    board = np.full((len(classes) * th + (len(classes) + 1) * gap,
                     per_class * tw + (per_class + 1) * gap), 0.15)
    for r, row in enumerate(samples):
        for c, rec in enumerate(row):
            if rec is None:
                continue
            y0, x0 = gap + r * (th + gap), gap + c * (tw + gap)
            board[y0:y0 + th, x0:x0 + tw] = resize_nn(thumb(rec), th, tw)

    res = {
        "records": records, "classes": classes, "counts": counts,
        "shares": counts / total, "total": total, "imbalance_ratio": ratio,
        "majority_class": classes[0], "minority_class": classes[-1],
        "sample_ids": sample_ids, "board": board, "per_class": per_class,
        "seed": seed, "scale": scale, "files": {},
    }
    if output_dir is not None:
        import matplotlib

        matplotlib.use("Agg")
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "class_counts.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["rank", "class", "count", "share"])
            for i, (c, n) in enumerate(zip(classes, counts), 1):
                w.writerow([i, c, int(n), f"{n / total:.4f}"])
        with open(out / "board_samples.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["class", "slot", "id", "image_filepath"])
            by_id = {r["id"]: r for r in records}
            for cls, ids in zip(classes, sample_ids):
                for s, i in enumerate(ids, 1):
                    w.writerow([cls, s, i, by_id[i]["image_filepath"]])
        _plot_distribution(classes, counts, total, ratio, out / "class_distribution.png")
        _plot_board(board, classes, counts, sample_ids, out / "class_board.png")
        res["files"] = {n: str(out / n) for n in (
            "class_counts.csv", "board_samples.csv", "class_distribution.png", "class_board.png")}
    return res


def format_summary(res) -> str:
    lines = [f"images={res['total']}  classes={len(res['classes'])}  "
             f"seed={res['seed']}  per_class={res['per_class']}",
             f"{'rank':>4}  {'class':<15} {'count':>5} {'share':>7}  board ids"]
    for i, (c, n, ids) in enumerate(zip(res["classes"], res["counts"], res["sample_ids"]), 1):
        lines.append(f"{i:>4}  {c:<15} {int(n):>5} {100 * n / res['total']:>6.1f}%  {','.join(ids)}")
    lines.append(f"imbalance ratio (max/min class count) = {res['imbalance_ratio']:.3f}  "
                 f"(max {res['majority_class']}={int(res['counts'].max())}, "
                 f"min {res['minority_class']}={int(res['counts'].min())})")
    return "\n".join(lines)
