"""Generate synthetic sky images and PV power for skippd-sky-cloud-ratio.

SYNTHETIC teaching data inspired by the SKIPP'D layout (sky image + PV power),
not downloaded from Stanford SKIPP'D and not real camera or plant records.
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
from PIL import Image

SEED = 20261231
SIZE = 64
STEP_MIN = 5
START_MIN = 8 * 60
END_MIN = 16 * 60


def cloud_cover_series(n, rng):
    """Smooth cloud-cover in [0.02, 0.95] with two passing-cloud episodes."""
    t = np.linspace(0, 1, n)
    base = 0.18 + 0.08 * np.sin(2 * np.pi * t)
    # episode 1: cloud arrives mid-morning and leaves
    ep1 = 0.62 * np.exp(-0.5 * ((t - 0.38) / 0.07) ** 2)
    # episode 2: thicker afternoon cloud
    ep2 = 0.72 * np.exp(-0.5 * ((t - 0.72) / 0.09) ** 2)
    noise = np.cumsum(rng.normal(0, 0.015, n))
    noise -= noise.mean()
    c = np.clip(base + ep1 + ep2 + noise, 0.02, 0.95)
    return c


def render_sky(cover, rng, size=SIZE):
    yy, xx = np.mgrid[0:size, 0:size]
    # blue sky with a mild vertical gradient
    sky = np.zeros((size, size, 3), dtype=np.float64)
    sky[..., 0] = 55 + 25 * (yy / (size - 1))
    sky[..., 1] = 110 + 30 * (yy / (size - 1))
    sky[..., 2] = 190 + 20 * (yy / (size - 1))

    # sun disk, upper area, slowly drifting; saturated yellowish white
    sun_x = 18 + 28 * cover * 0 + 10
    sun_y = 14
    sun = (xx - sun_x) ** 2 + (yy - sun_y) ** 2 <= 4.2 ** 2
    sky[sun] = (255, 250, 210)

    # cloud blobs: more / larger when cover is high
    n_blobs = int(round(2 + 10 * cover))
    mask = np.zeros((size, size), dtype=bool)
    for _ in range(n_blobs):
        cx = rng.uniform(-4, size + 4)
        cy = rng.uniform(-4, size + 4)
        rad = rng.uniform(4, 7 + 10 * cover)
        blob = (xx - cx) ** 2 + (yy - cy) ** 2 <= rad ** 2
        mask |= blob
    # thin the mask if it overshoots the target too much, by shrinking via erosion-like random drop
    cloud_col = np.array([228.0, 230.0, 232.0])
    # soft edge
    img = sky.copy()
    img[mask] = 0.15 * img[mask] + 0.85 * cloud_col
    img += rng.normal(0, 2.0, img.shape)
    img = np.clip(np.rint(img), 0, 255).astype(np.uint8)
    return img


def clear_sky_power(minute):
    # bell between 06:00 and 18:00, peak about 4.8 kW
    x = (minute - 6 * 60) / (12 * 60)
    return 4.8 * np.sin(np.pi * np.clip(x, 0, 1))


def generate(out_dir: Path):
    out_dir = Path(out_dir)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    minutes = list(range(START_MIN, END_MIN + 1, STEP_MIN))
    n = len(minutes)
    cover = cloud_cover_series(n, rng)

    rows_m = []
    rows_p = []
    for i, minute in enumerate(minutes):
        hh, mm = divmod(minute, 60)
        ts = f"2026-06-15 {hh:02d}:{mm:02d}"
        name = f"sky_{hh:02d}{mm:02d}.png"
        img = render_sky(float(cover[i]), rng)
        Image.fromarray(img, mode="RGB").save(img_dir / name, format="PNG")
        # power follows cover with a small lag of one step and measurement noise
        c_lag = cover[i - 1] if i else cover[i]
        p = clear_sky_power(minute) * (1.0 - 0.78 * c_lag) + rng.normal(0, 0.03)
        p = max(p, 0.0)
        rows_m.append((ts, f"images/{name}"))
        rows_p.append((ts, f"{p:.4f}"))

    with open(out_dir / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "image"])
        w.writerows(rows_m)
    with open(out_dir / "pv_power.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "pv_power_kw"])
        w.writerows(rows_p)
    return n


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    n = generate(here / "data")
    print(f"wrote {n} synthetic frames")
