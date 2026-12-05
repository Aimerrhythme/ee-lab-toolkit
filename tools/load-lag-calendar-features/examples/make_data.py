"""Synthetic hourly load covering 2026-09-01 through 2026-10-12 (42 days).

Fixed seed.  Daily shape plus lower weekends, lower official holidays, and a
small bump on makeup workdays.  The holiday labels are NOT written into the
CSV; the feature tool applies the 2026 calendar itself.  holiday_extra.csv
only adds 2027-01-01 so the demo exercises the override reader without
changing this sample.
"""

from __future__ import annotations

import csv
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from load_lag_calendar_features import builtin_calendar

HOLIDAYS, MAKEUPS = builtin_calendar()


def synthetic_rows(n_days=42, start=date(2026, 9, 1), seed=2026):
    rng = np.random.default_rng(seed)
    h = np.arange(24)
    shape = (
        70.0 * np.exp(-0.5 * ((h - 10) / 2.2) ** 2)
        + 120.0 * np.exp(-0.5 * ((h - 19) / 2.6) ** 2)
        + 18.0 * np.sin(2.0 * np.pi * (h - 4) / 24.0)
    )
    rows = []
    for d in range(n_days):
        day = start + timedelta(days=d)
        if day in HOLIDAYS:
            level = 330.0
        elif day in MAKEUPS:
            level = 515.0
        elif day.weekday() >= 5:
            level = 400.0
        else:
            level = 480.0
        load = level + shape + rng.normal(0.0, 8.0, 24)
        for hour in range(24):
            stamp = datetime(day.year, day.month, day.day, hour).strftime("%Y-%m-%dT%H:%M:%S")
            rows.append((stamp, round(float(load[hour]), 2)))
    return rows


def write_csv(path, rows=None):
    rows = synthetic_rows() if rows is None else rows
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "load"])
        writer.writerows(rows)


def write_holiday_extra(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "kind"])
        writer.writerow(["2027-01-01", "holiday"])


if __name__ == "__main__":
    data = Path(__file__).resolve().parent / "data"
    write_csv(data / "synthetic_load_hourly.csv")
    write_holiday_extra(data / "holiday_extra.csv")
    print(f"wrote {data / 'synthetic_load_hourly.csv'}")
