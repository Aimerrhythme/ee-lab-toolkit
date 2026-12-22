"""Generate a SYNTHETIC CityLearn-style multi-building hourly dataset for teaching.

This is not CityLearn data and is not downloaded from the CityLearn project
(citylearn-project/CityLearn). Rows are in long format, one row per
(hour, building), with CityLearn-like column names:
    hour                     global hour index, 0 .. n_hours-1
    building_id              Building_1 .. Building_4
    non_shiftable_load       non-shiftable electrical load in the hour, kWh
    solar_generation         PV generation in the hour, kWh (CityLearn stores
                             W/kW installed; here it is already converted to kWh)
    electricity_pricing      time-of-use price, currency/kWh (same for all buildings)
    carbon_intensity         grid carbon intensity, kgCO2/kWh (same for all buildings)
14 days x 24 h x 4 buildings = 1344 rows. Seed 20261222.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

SEED = 20261222
N_DAYS = 14
BUILDINGS = {
    # name: (base load kWh/h, daily amplitude, evening peak hour, PV size kWh at noon peak)
    "Building_1": (1.2, 0.9, 19.0, 3.0),
    "Building_2": (1.6, 1.1, 20.0, 4.5),
    "Building_3": (0.9, 0.7, 18.5, 2.0),
    "Building_4": (2.0, 1.3, 19.5, 0.0),
}


def tou_price(hour_of_day: int) -> float:
    """Three-level time-of-use tariff: valley 23:00-07:00, flat 07:00-17:00, peak 17:00-23:00."""
    if hour_of_day >= 23 or hour_of_day < 7:
        return 0.30
    if 17 <= hour_of_day < 23:
        return 1.10
    return 0.70


def carbon(hour_of_day: int) -> float:
    """Higher carbon intensity in the evening peak, lower around midday PV."""
    if 17 <= hour_of_day < 23:
        return 0.72
    if 9 <= hour_of_day < 16:
        return 0.38
    return 0.52


def generate(path, n_days: int = N_DAYS):
    rng = np.random.default_rng(SEED)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n_hours = n_days * 24
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["hour", "building_id", "non_shiftable_load", "solar_generation",
                    "electricity_pricing", "carbon_intensity"])
        day_scale = 1.0 + 0.08 * rng.normal(size=n_days)
        for t in range(n_hours):
            d, h = divmod(t, 24)
            price = tou_price(h)
            ci = carbon(h)
            for name, (base, amp, peak_h, pv) in BUILDINGS.items():
                morning = 0.35 * amp * np.exp(-0.5 * ((h - 7.5) / 1.5) ** 2)
                evening = amp * np.exp(-0.5 * ((h - peak_h) / 2.2) ** 2)
                load = (base + morning + evening) * day_scale[d] * (1.0 + 0.05 * rng.normal())
                load = max(load, 0.05)
                sun = max(0.0, np.sin(np.pi * (h - 6) / 12.0)) if 6 <= h <= 18 else 0.0
                cloud = float(np.clip(1.0 - 0.5 * rng.random() ** 3, 0.2, 1.0))
                solar = pv * sun * cloud
                w.writerow([t, name, f"{load:.4f}", f"{solar:.4f}", f"{price:.2f}", f"{ci:.2f}"])
    return path


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "data" / "citylearn_style_synth.csv"
    print(generate(out))
