"""Write a synthetic two-day weather CSV (no measurements, no random numbers)."""

from __future__ import annotations

import math
from pathlib import Path

DAYS = (
    ("2026-06-21", 26.0, 6.0),
    ("2026-12-21", 8.0, 5.0),
)


def diurnal_temp(hour, mean_c, amplitude_c):
    return round(mean_c + amplitude_c * math.sin(2.0 * math.pi * (hour - 9) / 24.0), 2)


def synthetic_rows():
    rows = []
    for day, mean_c, amplitude_c in DAYS:
        for hour in range(24):
            rows.append((day, hour, diurnal_temp(hour, mean_c, amplitude_c), 2.0))
    return rows


def write_csv(path, rows=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = synthetic_rows() if rows is None else rows
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("date,hour,temp_air_c,wind_speed_mps\n")
        for day, hour, temp, wind in body:
            handle.write(f"{day},{hour},{temp:.2f},{wind:.1f}\n")
    return path


if __name__ == "__main__":
    destination = Path(__file__).resolve().parent / "data" / "clearsky_weather.csv"
    print(f"wrote {write_csv(destination)}")
