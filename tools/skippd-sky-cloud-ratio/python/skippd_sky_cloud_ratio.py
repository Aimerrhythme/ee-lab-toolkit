"""Sky-image red-blue ratio cloud fraction and PV ramp features (skippd-sky-cloud-ratio).

Pipeline
1. Read a manifest (timestamp, image) and a PV power CSV (timestamp, pv_power_kw).
2. For each sky image compute the pixel red-blue ratio RBR = R / max(B, 1).
   A pixel is cloud when RBR >= rbr_threshold (default 0.6). Saturated sun-disk
   pixels (R >= 245, G >= 235, B >= 180) are excluded from the valid mask.
   cloud_fraction = cloud pixels / valid pixels.
   Also store mean RBR and mean NRBR = (R - B) / (R + B) on valid pixels.
3. Align PV power by timestamp. Forward ramp over horizon h minutes:
   ramp = (P(t + h) - P(t)) / h    [kW/min]
   Horizons: 5 and 15 minutes. Missing future samples stay NaN.
4. Pearson correlation of cloud_fraction with power, with the 5 min ramp and
   with the 15 min ramp, plus the 5 min change of cloud fraction versus the
   15 min ramp.

Teaching use only. Example images are synthetic, not the Stanford SKIPP'D archive.
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

TIME_FMT = "%Y-%m-%d %H:%M"


def _parse_time(text):
    return datetime.strptime(text.strip(), TIME_FMT)


def read_manifest(path):
    path = Path(path)
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "timestamp" not in reader.fieldnames or "image" not in reader.fieldnames:
            raise ValueError("manifest needs columns timestamp, image")
        for row in reader:
            ts = (row.get("timestamp") or "").strip()
            image = (row.get("image") or "").strip()
            if not ts or not image:
                continue
            rows.append((ts, image))
    if not rows:
        raise ValueError("manifest has no image rows")
    return path.parent, rows


def read_power(path):
    power = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "timestamp" not in reader.fieldnames or "pv_power_kw" not in reader.fieldnames:
            raise ValueError("power CSV needs columns timestamp, pv_power_kw")
        for row in reader:
            ts = (row.get("timestamp") or "").strip()
            val = (row.get("pv_power_kw") or "").strip()
            if not ts or val == "":
                continue
            power[ts] = float(val)
    if not power:
        raise ValueError("power CSV has no rows")
    return power


def load_rgb(path):
    """Read an RGB image as float64 in 0-255. Uses matplotlib, not Pillow."""
    import matplotlib.image as mpimg

    arr = np.asarray(mpimg.imread(path))
    if arr.ndim == 2:
        arr = np.stack([arr, arr, arr], axis=-1)
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError(f"not an RGB image: {path}")
    arr = arr[..., :3]
    if np.issubdtype(arr.dtype, np.floating):
        arr = np.rint(arr.astype(np.float64) * 255.0)
    return arr.astype(np.float64)


def cloud_features(rgb, rbr_threshold=0.6):
    """Return dict of cloud features for one RGB image (H, W, 3), values 0-255."""
    r = rgb[..., 0]
    g = rgb[..., 1]
    b = rgb[..., 2]
    sun = (r >= 245) & (g >= 235) & (b >= 180)
    valid = ~sun
    n_valid = int(valid.sum())
    if n_valid == 0:
        raise ValueError("no valid pixels after sun-disk exclusion")
    rbr = r / np.maximum(b, 1.0)
    nrbr = (r - b) / (r + b + 1e-6)
    cloud = valid & (rbr >= rbr_threshold)
    return {
        "mean_rbr": float(rbr[valid].mean()),
        "mean_nrbr": float(nrbr[valid].mean()),
        "cloud_fraction": float(cloud.sum() / n_valid),
        "valid_fraction": float(n_valid / valid.size),
        "cloud_mask": cloud,
        "valid_mask": valid,
    }


def pearson(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x = x[ok]
    y = y[ok]
    if x.size < 3:
        return float("nan"), int(x.size)
    x = x - x.mean()
    y = y - y.mean()
    den = np.sqrt(np.sum(x * x) * np.sum(y * y))
    if den == 0:
        return float("nan"), int(x.size)
    return float(np.sum(x * y) / den), int(x.size)


def _shift_stamp(ts, minutes):
    return (_parse_time(ts) + timedelta(minutes=minutes)).strftime(TIME_FMT)


def _fmt(v):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "nan"
    return f"{float(v):.6f}"


def skippd_sky_cloud_ratio(
    manifest_csv,
    power_csv,
    rbr_threshold=0.6,
    horizons=(5, 15),
    output_dir=None,
    make_plot=True,
):
    """Extract cloud features and forward PV ramps. Returns a result dict."""
    base, rows = read_manifest(manifest_csv)
    power = read_power(power_csv)
    horizons = tuple(int(h) for h in horizons)
    if any(h <= 0 for h in horizons):
        raise ValueError("horizons must be positive minutes")

    records = []
    images = []
    for ts, rel in rows:
        img_path = (base / rel).resolve()
        if not img_path.is_file():
            raise FileNotFoundError(f"image not found: {img_path}")
        rgb = load_rgb(img_path)
        feat = cloud_features(rgb, rbr_threshold=rbr_threshold)
        if ts not in power:
            raise ValueError(f"no PV power for timestamp {ts}")
        rec = {
            "timestamp": ts,
            "image": rel,
            "mean_rbr": feat["mean_rbr"],
            "mean_nrbr": feat["mean_nrbr"],
            "cloud_fraction": feat["cloud_fraction"],
            "valid_fraction": feat["valid_fraction"],
            "pv_power_kw": power[ts],
        }
        records.append(rec)
        images.append(rgb)

    by_time = {rec["timestamp"]: rec for rec in records}
    for rec in records:
        prev = by_time.get(_shift_stamp(rec["timestamp"], -5))
        rec["d_cloud_5min"] = (
            rec["cloud_fraction"] - prev["cloud_fraction"] if prev is not None else float("nan")
        )
        for h in horizons:
            fut_ts = _shift_stamp(rec["timestamp"], h)
            fut = by_time.get(fut_ts)
            if fut is None:
                rec[f"delta_p_{h}min_kw"] = float("nan")
                rec[f"ramp_{h}min_kw_per_min"] = float("nan")
            else:
                dp = fut["pv_power_kw"] - rec["pv_power_kw"]
                rec[f"delta_p_{h}min_kw"] = dp
                rec[f"ramp_{h}min_kw_per_min"] = dp / h

    cf = np.array([r["cloud_fraction"] for r in records])
    pw = np.array([r["pv_power_kw"] for r in records])
    dcf = np.array([r["d_cloud_5min"] for r in records])
    summary = {
        "n_images": len(records),
        "rbr_threshold": float(rbr_threshold),
        "mean_cloud_fraction": float(cf.mean()),
        "min_cloud_fraction": float(cf.min()),
        "max_cloud_fraction": float(cf.max()),
    }
    summary["corr_cloud_power"], summary["n_cloud_power"] = pearson(cf, pw)
    for h in horizons:
        ramp = np.array([r[f"ramp_{h}min_kw_per_min"] for r in records])
        summary[f"corr_cloud_ramp{h}"], summary[f"n_ramp{h}"] = pearson(cf, ramp)
    ramp15 = np.array([r["ramp_15min_kw_per_min"] for r in records]) if 15 in horizons else None
    if ramp15 is not None:
        summary["corr_dcloud5_ramp15"], summary["n_dcloud5_ramp15"] = pearson(dcf, ramp15)

    result = {
        "records": records,
        "summary": summary,
        "horizons": horizons,
        "images": images,
    }
    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        _write_features(out / "sky_cloud_features.csv", records, horizons)
        _write_summary(out / "sky_cloud_summary.csv", summary)
        if make_plot:
            _plot(out / "sky_cloud_ratio.png", result)
        result["output_dir"] = str(out)
    return result


def _write_features(path, records, horizons):
    cols = [
        "timestamp",
        "image",
        "mean_rbr",
        "mean_nrbr",
        "cloud_fraction",
        "valid_fraction",
        "d_cloud_5min",
        "pv_power_kw",
    ]
    for h in horizons:
        cols += [f"delta_p_{h}min_kw", f"ramp_{h}min_kw_per_min"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for rec in records:
            row = [rec["timestamp"], rec["image"]]
            for c in cols[2:]:
                row.append(_fmt(rec[c]))
            w.writerow(row)


def _write_summary(path, summary):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["metric", "value"])
        for k, v in summary.items():
            if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
                w.writerow([k, str(int(v))])
            else:
                w.writerow([k, _fmt(v)])


def _plot(path, result):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    records = result["records"]
    images = result["images"]
    cf = np.array([r["cloud_fraction"] for r in records])
    order = np.argsort(cf)
    picks = [int(order[0]), int(order[len(order) // 2]), int(order[-1])]
    titles = ["lowest cloud fraction", "median cloud fraction", "highest cloud fraction"]

    fig, axes = plt.subplots(2, 3, figsize=(11, 6.6))
    for ax, idx, title in zip(axes[0], picks, titles):
        ax.imshow(images[idx].astype(np.uint8))
        ax.set_title(f"{title}\n{records[idx]['timestamp']}  cf={cf[idx]:.3f}", fontsize=9)
        ax.axis("off")

    t = np.arange(len(records))
    ax = axes[1, 0]
    ax.plot(t, cf, color="#4c78a8", label="cloud fraction")
    ax.set_ylabel("cloud fraction")
    ax2 = ax.twinx()
    ax2.plot(t, [r["pv_power_kw"] for r in records], color="#f58518", label="PV power")
    ax2.set_ylabel("PV power (kW)")
    ax.set_xlabel("sample (5 min)")
    ax.set_title("cloud fraction and PV power")

    ax = axes[1, 1]
    ramp15 = np.array([r["ramp_15min_kw_per_min"] for r in records])
    ok = np.isfinite(ramp15)
    ax.scatter(cf[ok], ramp15[ok], s=16, c="#4c78a8")
    ax.axhline(0, color="0.6", lw=0.8)
    ax.set_xlabel("cloud fraction")
    ax.set_ylabel("15 min ramp (kW/min)")
    ax.set_title("cloud fraction vs 15 min ramp")

    ax = axes[1, 2]
    dcf = np.array([r["d_cloud_5min"] for r in records])
    ok = np.isfinite(dcf) & np.isfinite(ramp15)
    ax.scatter(dcf[ok], ramp15[ok], s=16, c="#54a24b")
    ax.axhline(0, color="0.6", lw=0.8)
    ax.set_xlabel("5 min change of cloud fraction")
    ax.set_ylabel("15 min ramp (kW/min)")
    ax.set_title("cloud change vs 15 min ramp")

    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def format_summary(result):
    s = result["summary"]
    lines = [
        f"images: {s['n_images']}",
        f"rbr_threshold: {s['rbr_threshold']:.3f}",
        f"cloud_fraction mean/min/max: {s['mean_cloud_fraction']:.4f} / {s['min_cloud_fraction']:.4f} / {s['max_cloud_fraction']:.4f}",
        f"corr(cloud_fraction, pv_power): {s['corr_cloud_power']:.4f}  n={s['n_cloud_power']}",
    ]
    for h in result["horizons"]:
        lines.append(
            f"corr(cloud_fraction, ramp_{h}min): {s[f'corr_cloud_ramp{h}']:.4f}  n={s[f'n_ramp{h}']}"
        )
    if "corr_dcloud5_ramp15" in s:
        lines.append(
            f"corr(d_cloud_5min, ramp_15min): {s['corr_dcloud5_ramp15']:.4f}  n={s['n_dcloud5_ramp15']}"
        )
    return "\n".join(lines)
