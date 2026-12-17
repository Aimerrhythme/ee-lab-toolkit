"""PV dust image sample grid and stratified dataset split.

Mirrors ``matlab/pv_dust_image_grid_split.m``.

Input: a folder with one sub-folder per class (e.g. ``clean/``, ``dusty/``, ``bird_drop/``).

Steps (deterministic, so Python and MATLAB give the same tables):
  1. classes = sub-folder names sorted by Unicode code point; images = files with a known
     extension, sorted by file name -> global order: class, then file name
  2. per-image quality stats: width, height, mean brightness (mean of R,G,B in [0, 1]),
     contrast (population std of the per-pixel RGB mean)
  3. stratified split: within each class, rank images by file name j = 0..n-1 and give each a
     seeded key  u = frac((j + 1 + seed) * PHI),  PHI = (sqrt(5) - 1) / 2;
     sort by (u, j); the first n_train go to train, the next n_val to val, the rest to test,
     where counts use the largest-remainder rule on n * fractions
  4. sample grid: ``per_class`` images per class, evenly spaced in file-name order,
     nearest-neighbour resized to ``tile`` x ``tile``
  5. export split_manifest.csv, class_counts.csv, split_counts.csv, image_quality.csv
     and the labelled sample grid PNG
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

PHI = (math.sqrt(5.0) - 1.0) / 2.0
SPLITS = ("train", "val", "test")
EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")


# ----------------------------------------------------------------- reading
def read_rgb(path) -> np.ndarray:
    """Read an image as float RGB in [0, 1]; gray -> 3 channels, alpha dropped."""
    from matplotlib import image as mpimg

    a = np.asarray(mpimg.imread(str(path)))
    if a.dtype == np.uint16:
        a = a.astype(float) / 65535.0
    elif a.dtype == np.uint8:
        a = a.astype(float) / 255.0
    else:
        # matplotlib decodes PNG to float32 (k / 255); restore the integer levels so the
        # division happens in float64 exactly as MATLAB's double(x) / 255 does
        f = a.astype(float)
        lv = np.round(f * 255.0)
        if a.dtype == np.float32 and np.all(np.abs(f * 255.0 - lv) < 1e-3):
            a = lv / 255.0
        else:
            a = f / 255.0 if f.size and f.max() > 1.0 else f
    if a.ndim == 2:
        a = np.repeat(a[:, :, None], 3, axis=2)
    return a[:, :, :3]


def scan_dataset(data_dir, extensions=EXTENSIONS):
    """Return (classes, records); records are dicts with class, file, path (relative)."""
    root = Path(data_dir)
    if not root.is_dir():
        raise ValueError(f"data folder not found: {root}")
    exts = {e.lower() for e in extensions}
    classes = sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
    records = []
    for cls in classes:
        files = sorted(p.name for p in (root / cls).iterdir()
                       if p.is_file() and p.suffix.lower() in exts)
        for f in files:
            records.append({"class": cls, "file": f, "path": f"{cls}/{f}"})
    classes = [c for c in classes if any(r["class"] == c for r in records)]
    if not records:
        raise ValueError(f"no images found in class sub-folders of {root}")
    return classes, records


# ----------------------------------------------------------------- split
def largest_remainder(n: int, fractions) -> list[int]:
    """Split n items by fractions; leftover units go to the largest remainders (ties: earlier split)."""
    raw = [n * f for f in fractions]
    base = [math.floor(r + 1e-9) for r in raw]
    left = n - sum(base)
    order = sorted(range(len(raw)), key=lambda k: (-(raw[k] - base[k]), k))
    for k in order[:left]:
        base[k] += 1
    return base


def split_key(j: int, seed: int) -> float:
    return ((j + 1 + seed) * PHI) % 1.0


def stratified_split(classes, records, fractions=(0.7, 0.15, 0.15), seed=42) -> list[str]:
    fr = [float(f) for f in fractions]
    if len(fr) != 3 or min(fr) < 0 or abs(sum(fr) - 1.0) > 1e-9:
        raise ValueError("fractions must be three non-negative numbers summing to 1")
    split = [""] * len(records)
    for cls in classes:
        idx = [i for i, r in enumerate(records) if r["class"] == cls]   # already file-name order
        n = len(idx)
        n_tr, n_va, _ = largest_remainder(n, fr)
        order = sorted(range(n), key=lambda j: (split_key(j, seed), j))
        for rank, j in enumerate(order):
            split[idx[j]] = "train" if rank < n_tr else ("val" if rank < n_tr + n_va else "test")
    return split


# ----------------------------------------------------------------- grid
def resize_nn(img: np.ndarray, size: int) -> np.ndarray:
    h, w = img.shape[:2]
    ri = np.minimum(((np.arange(size) + 0.5) * h / size).astype(int), h - 1)
    ci = np.minimum(((np.arange(size) + 0.5) * w / size).astype(int), w - 1)
    return img[ri][:, ci]


def pick_evenly(n: int, k: int) -> list[int]:
    """k indices spread over 0..n-1 (all of them if n <= k)."""
    if n <= k:
        return list(range(n))
    return [int(math.floor((t + 0.5) * n / k)) for t in range(k)]


def build_grid(root: Path, classes, records, per_class: int, tile: int, gap: int = 2) -> np.ndarray:
    rows = []
    for cls in classes:
        recs = [r for r in records if r["class"] == cls]
        tiles = []
        for j in pick_evenly(len(recs), per_class):
            tiles.append(resize_nn(read_rgb(root / recs[j]["path"]), tile))
        while len(tiles) < per_class:
            tiles.append(np.full((tile, tile, 3), 0.9))
        row = tiles[0]
        for t in tiles[1:]:
            row = np.concatenate([row, np.full((tile, gap, 3), 1.0), t], axis=1)
        rows.append(row)
    grid = rows[0]
    for r in rows[1:]:
        grid = np.concatenate([grid, np.full((gap, grid.shape[1], 3), 1.0), r], axis=0)
    return grid


def save_grid_png(grid, classes, counts, path, tile: int, gap: int = 2) -> None:
    import matplotlib.pyplot as plt

    h, w = grid.shape[:2]
    fig, ax = plt.subplots(figsize=(max(4.0, w / 40 + 2.0), max(3.0, h / 40 + 0.8)))
    ax.imshow(np.clip(grid, 0, 1), interpolation="nearest")
    ax.set_yticks([(tile + gap) * k + tile / 2 - 0.5 for k in range(len(classes))])
    ax.set_yticklabels([f"{c}\n(n={n})" for c, n in zip(classes, counts)])
    ax.set_xticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("PV dust image samples by class (synthetic demo)")
    fig.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(str(path), dpi=120)
    plt.close(fig)


# ----------------------------------------------------------------- main
def pv_dust_image_grid_split(data_dir, output_dir=None, output_png=None,
                             fractions=(0.7, 0.15, 0.15), seed=42,
                             per_class=6, tile=64) -> dict:
    root = Path(data_dir)
    classes, records = scan_dataset(root)

    for r in records:
        img = read_rgb(root / r["path"])
        gray = img.mean(axis=2)
        r["height"], r["width"] = int(img.shape[0]), int(img.shape[1])
        r["brightness"] = float(img.mean())
        r["contrast"] = float(gray.std())

    split = stratified_split(classes, records, fractions, seed)
    for r, s in zip(records, split):
        r["split"] = s

    K = len(classes)
    counts = np.array([sum(r["class"] == c for r in records) for c in classes])
    split_counts = np.array([[sum(r["class"] == c and r["split"] == s for r in records)
                              for s in SPLITS] for c in classes])
    stats = []
    for c in classes:
        b = np.array([r["brightness"] for r in records if r["class"] == c])
        k = np.array([r["contrast"] for r in records if r["class"] == c])
        stats.append({"brightness_mean": float(b.mean()), "brightness_std": float(b.std()),
                      "contrast_mean": float(k.mean())})
    sizes = sorted({(r["width"], r["height"]) for r in records})

    grid = build_grid(root, classes, records, int(per_class), int(tile))
    res = {
        "data_dir": str(root), "classes": classes, "records": records,
        "counts": counts, "split_counts": split_counts, "class_stats": stats,
        "sizes": sizes, "fractions": tuple(float(f) for f in fractions), "seed": int(seed),
        "n_total": len(records), "imbalance_ratio": float(counts.max() / counts.min()),
        "grid": grid, "n_classes": K,
    }
    if output_dir is not None:
        write_tables(res, Path(output_dir))
    if output_png is not None:
        save_grid_png(grid, classes, counts, output_png, int(tile))
    return res


def write_tables(res: dict, d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "split_manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["path", "class", "split", "width", "height", "brightness", "contrast"])
        for r in res["records"]:
            w.writerow([r["path"], r["class"], r["split"], r["width"], r["height"],
                        f"{r['brightness']:.6f}", f"{r['contrast']:.6f}"])
    with open(d / "class_counts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["class", "count", "share", "brightness_mean", "brightness_std", "contrast_mean"])
        for c, n, s in zip(res["classes"], res["counts"], res["class_stats"]):
            w.writerow([c, int(n), f"{n / res['n_total']:.4f}", f"{s['brightness_mean']:.6f}",
                        f"{s['brightness_std']:.6f}", f"{s['contrast_mean']:.6f}"])
    with open(d / "split_counts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["class", "train", "val", "test", "total"])
        for c, row in zip(res["classes"], res["split_counts"]):
            w.writerow([c, *[int(v) for v in row], int(row.sum())])
        tot = res["split_counts"].sum(axis=0)
        w.writerow(["all", *[int(v) for v in tot], int(tot.sum())])
    with open(d / "image_quality.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["width", "height", "count"])
        for (wd, ht) in res["sizes"]:
            w.writerow([wd, ht, sum(1 for r in res["records"] if (r["width"], r["height"]) == (wd, ht))])


def format_summary(res: dict) -> str:
    fr = res["fractions"]
    lines = [f"PV dust image grid & split: {res['n_total']} images, {res['n_classes']} classes, "
             f"fractions {fr[0]:.2f}/{fr[1]:.2f}/{fr[2]:.2f}, seed {res['seed']}",
             "class        count   share  bright  contr  train   val  test"]
    for c, n, s, row in zip(res["classes"], res["counts"], res["class_stats"], res["split_counts"]):
        lines.append(f"{c:<12} {int(n):5d}  {n / res['n_total']:6.3f}  {s['brightness_mean']:6.3f}  "
                     f"{s['contrast_mean']:5.3f}  {int(row[0]):5d} {int(row[1]):5d} {int(row[2]):5d}")
    tot = res["split_counts"].sum(axis=0)
    lines.append(f"{'all':<12} {res['n_total']:5d}  {1.0:6.3f}  {'':6}  {'':5}  "
                 f"{int(tot[0]):5d} {int(tot[1]):5d} {int(tot[2]):5d}")
    lines.append(f"imbalance ratio (max/min class count) = {res['imbalance_ratio']:.3f}")
    lines.append("image sizes (WxH: count): " + ", ".join(
        f"{w}x{h}: {sum(1 for r in res['records'] if (r['width'], r['height']) == (w, h))}"
        for (w, h) in res["sizes"]))
    return "\n".join(lines)
