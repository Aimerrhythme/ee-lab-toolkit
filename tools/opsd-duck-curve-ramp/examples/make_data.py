"""Regenerate the synthetic OPSD-style sample (examples/data/opsd_like_hourly.csv).

Synthetic only: no real OPSD data is downloaded or copied. Four 14-day blocks
(Jan, Apr, Jul, Oct 2019, local CET/CEST clock, no DST change inside) with an
imaginary region "XX" whose solar capacity is large enough to show a duck curve.
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "opsd_like_hourly.csv"

# month: (load base MW, sunrise h, sunset h, solar peak factor, wind mean range MW, evening peak hour)
BLOCKS = {
    1: (62000, 8.3, 16.6, 0.30, (14000, 34000), 18.0),
    4: (55000, 6.6, 20.1, 0.72, (9000, 26000), 20.0),
    7: (53000, 5.4, 21.5, 0.82, (5000, 16000), 20.5),
    10: (56000, 7.6, 18.6, 0.50, (10000, 28000), 19.0),
}
SOLAR_CAP = 50000.0


def main():
    rng = np.random.default_rng(20270102)
    hours = np.arange(24)
    rows = []
    for month, (base, rise, sset, peak, wrange, pk_h) in BLOCKS.items():
        offset = 1 if month in (1, 2, 3, 11, 12) else 2
        for day in range(1, 15):
            start = datetime(2019, month, day)
            weekend = start.weekday() >= 5
            shape = (0.80 + 0.10 * np.exp(-(((hours - 9) / 3.0) ** 2))
                     + 0.07 * np.exp(-(((hours - 13) / 4.0) ** 2))
                     + 0.15 * np.exp(-(((hours - pk_h) / 2.0) ** 2)))
            load = base * shape * (0.86 if weekend else 1.0) * (1 + 0.01 * rng.standard_normal(24))
            cloud = rng.uniform(0.45, 1.0)
            phase = np.clip((hours + 0.5 - rise) / (sset - rise), 0.0, 1.0)
            solar = SOLAR_CAP * peak * cloud * np.sin(np.pi * phase) ** 1.3
            solar = solar * (1 + 0.03 * rng.standard_normal(24))
            solar[solar < 50] = 0.0
            wmean = rng.uniform(*wrange)
            wind = wmean + 0.15 * wmean * np.sin(2 * np.pi * (hours + rng.uniform(0, 24)) / 24)
            wind = wind + 0.03 * wmean * rng.standard_normal(24)
            wind = np.maximum(wind, 300.0)
            for h in hours:
                local = start + timedelta(hours=int(h))
                utc = local - timedelta(hours=offset)
                rows.append([
                    utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    local.strftime("%Y-%m-%dT%H:%M:%S") + f"+0{offset}:00",
                    int(round(load[h])), int(round(solar[h])), int(round(wind[h])),
                ])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["utc_timestamp", "cet_cest_timestamp", "XX_load_actual_entsoe_transparency",
                    "XX_solar_generation_actual", "XX_wind_generation_actual"])
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    main()
