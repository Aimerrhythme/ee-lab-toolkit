"""Synthetic PV feature table (fixed seed 2026), 600 rows.

Columns: irradiance, temp_air, cloud_cover, hour, humidity, wind_speed, y (pv_kw).
Humidity is a nuisance feature with no true effect, so its SHAP value should be ~0.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

NAMES = ["irradiance", "temp_air", "cloud_cover", "hour", "humidity", "wind_speed"]


def synthetic_table(n=600, seed=2026):
    rng = np.random.default_rng(seed)
    hour = rng.integers(6, 19, n).astype(float)
    cloud = rng.beta(2.0, 3.0, n)
    clear = np.sin(np.pi * (hour - 5.5) / 13.0).clip(0) * 950.0
    irr = clear * (1 - 0.75 * cloud) + rng.normal(0, 15, n)
    irr = irr.clip(0)
    temp = 18 + 10 * np.sin(np.pi * (hour - 8) / 12) + rng.normal(0, 2.5, n)
    hum = rng.uniform(25, 95, n)
    wind = rng.gamma(2.0, 1.2, n)
    cell = temp + 0.03 * irr - 1.5 * wind
    y = 0.2 * irr * (1 - 0.004 * (cell - 25)) + rng.normal(0, 1.0, n)
    X = np.column_stack([irr, temp, cloud, hour, hum, wind])
    return X, y.clip(0)


def main():
    data = Path(__file__).resolve().parent / "data"
    data.mkdir(exist_ok=True)
    X, y = synthetic_table()
    with open(data / "synthetic_pv_features.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(NAMES + ["y"])
        for r, t in zip(X, y):
            w.writerow([f"{v:.4f}" for v in r] + [f"{t:.4f}"])
    with open(data / "feature_labels_zh.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "label_zh"])
        for n, z in zip(NAMES + ["y"], ["辐照度(W/m²)", "气温(°C)", "云量(0-1)", "时刻(时)", "相对湿度(%)", "风速(m/s)", "光伏出力(kW)"]):
            w.writerow([n, z])
    print("wrote", data)


if __name__ == "__main__":
    main()
