"""Generate a tiny synthetic ASHRAE-format sample (train / building_metadata / weather_train).

Synthetic only: no Kaggle data. Fixed formulas, no randomness, so the files are reproducible.
Layout follows the ASHRAE Great Energy Predictor III files:
  train.csv             building_id,meter,timestamp,meter_reading      (timestamp = site LOCAL time)
  building_metadata.csv site_id,building_id,primary_use,square_feet,year_built,floor_count
  weather_train.csv     site_id,timestamp,air_temperature,...          (timestamp = UTC)
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
START = datetime(2016, 1, 1)
N_HOURS = 72  # 2016-01-01 00:00 .. 2016-01-03 23:00 local

# Rank-1 public solution offsets (hours, added to weather UTC to get local time), sites 0..2
OFFSET = {0: -5, 1: 0, 2: -7}

BUILDINGS = [
    # site_id, building_id, primary_use, square_feet, year_built, floor_count
    (0, 0, "Education", 12000, "1998", "4"),
    (0, 1, "Office", 8500, "2006", ""),
    (1, 2, "Lodging/residential", 15000, "", "6"),
    (1, 3, "Education", 6400, "1976", "2"),
    (2, 4, "Office", 9100, "2011", "3"),
    (2, 5, "Public services", 4700, "1988", "1"),
]
SERIES = [(0, 0), (1, 0), (1, 1), (2, 0), (3, 0), (4, 0), (5, 2)]  # (building_id, meter)
SITE_OF = {b[1]: b[0] for b in BUILDINGS}
SQFT = {b[1]: b[3] for b in BUILDINGS}
TBASE = {0: 8.0, 1: 16.0, 2: 2.0}

# Missing injections, keyed by LOCAL hour index h = 0..71
MISSING = {
    (0, "cloud_coverage"): {4, 5} | set(range(18, 28)),       # short gap (2) + long gap (10)
    (1, "air_temperature"): {0, 60, 61},                      # leading edge + short gap (2)
    (0, "dew_temperature"): {40},
    (2, "sea_level_pressure"): {33, 34, 35},
    (1, "wind_direction"): {12, 50},
}
PRECIP_MINUS_ONE = {(2, h) for h in (8, 9, 30)}
PRECIP_BLANK = {(2, 50), (0, 70)}
DROP_WEATHER_ROW = {(1, 10)}  # whole weather row absent -> all weather columns missing there


def fmt(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def r1(x: float) -> str:
    return f"{x:.1f}"


def local_temp(site: int, h: int) -> float:
    hod = h % 24
    day = h // 24
    return TBASE[site] + 5.0 * math.cos(2 * math.pi * (hod - 14) / 24) + 0.8 * day


def weather_values(site: int, h: int) -> dict:
    hod = h % 24
    t = local_temp(site, h)
    return {
        "air_temperature": t,
        "cloud_coverage": float((3 * h + 2 * site) % 9),
        "dew_temperature": t - 4.0 - 0.5 * ((h + site) % 3),
        "precip_depth_1_hr": float((h * 7 + site) % 5 == 0) * 2.0,
        "sea_level_pressure": 1015.0 + 3.0 * math.sin(2 * math.pi * h / 48) + site,
        "wind_direction": float((30 * h + 40 * site) % 360),
        "wind_speed": 2.0 + 1.5 * (1 + math.sin(2 * math.pi * (hod - 3) / 24)) + 0.3 * site,
    }


def meter_reading(b: int, meter: int, h: int) -> float:
    hod = h % 24
    ts = START + timedelta(hours=h)
    weekend = ts.weekday() >= 5
    site = SITE_OF[b]
    if meter == 0:  # electricity
        shape = 0.5 + 0.5 * math.sin(2 * math.pi * (hod - 8) / 24)
        val = 20.0 + 0.004 * SQFT[b] + 25.0 * shape
        if weekend:
            val *= 0.7
    elif meter == 1:  # chilled water, follows local temperature
        val = 5.0 + 3.0 * max(0.0, local_temp(site, h) - 12.0)
    else:  # steam / hot water, higher when cold
        val = 10.0 + 2.0 * max(0.0, 6.0 - local_temp(site, h))
    return val


def build_files() -> dict:
    train = ["building_id,meter,timestamp,meter_reading"]
    for h in range(N_HOURS):
        ts = fmt(START + timedelta(hours=h))
        for b, m in SERIES:
            train.append(f"{b},{m},{ts},{meter_reading(b, m, h):.4f}")

    meta = ["site_id,building_id,primary_use,square_feet,year_built,floor_count"]
    for s, b, use, sq, yb, fl in BUILDINGS:
        meta.append(f"{s},{b},{use},{sq},{yb},{fl}")

    cols = ["air_temperature", "cloud_coverage", "dew_temperature", "precip_depth_1_hr",
            "sea_level_pressure", "wind_direction", "wind_speed"]
    weather = ["site_id,timestamp," + ",".join(cols)]
    rows = []
    for site in sorted(OFFSET):
        for h in range(N_HOURS):
            if (site, h) in DROP_WEATHER_ROW:
                continue
            utc = START + timedelta(hours=h - OFFSET[site])  # utc = local - offset
            vals = weather_values(site, h)
            cells = []
            for c in cols:
                if h in MISSING.get((site, c), set()):
                    cells.append("")
                elif c == "precip_depth_1_hr" and (site, h) in PRECIP_MINUS_ONE:
                    cells.append("-1")
                elif c == "precip_depth_1_hr" and (site, h) in PRECIP_BLANK:
                    cells.append("")
                else:
                    cells.append(r1(vals[c]))
            rows.append((site, utc, f"{site},{fmt(utc)}," + ",".join(cells)))
    rows.sort(key=lambda r: (r[0], r[1]))
    weather.extend(r[2] for r in rows)
    return {
        "train.csv": "\n".join(train) + "\n",
        "building_metadata.csv": "\n".join(meta) + "\n",
        "weather_train.csv": "\n".join(weather) + "\n",
    }


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    for name, text in build_files().items():
        (DATA / name).write_text(text, encoding="utf-8")
        print(f"wrote {DATA / name} ({text.count(chr(10)) - 1} rows)")


if __name__ == "__main__":
    main()
