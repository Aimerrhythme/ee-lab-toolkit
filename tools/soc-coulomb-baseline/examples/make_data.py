"""Generate the synthetic battery-current profile (deterministic, no real data)."""

from __future__ import annotations

import math
from pathlib import Path

HEADER = "time_s,current_a"


def synthetic_rows(n=3600):
    """1 Hz current, discharge positive. 600 s cycle: 300 s @1 A, 60 s rest,
    120 s @2 A, 60 s rest, 60 s charge @-1 A, then 0; plus a small 0.05 A ripple on load steps."""
    rows = []
    for k in range(n):
        s = k % 600
        if s < 300:
            base = 1.0
        elif s < 360:
            base = 0.0
        elif s < 480:
            base = 2.0
        elif s < 540:
            base = 0.0
        else:
            base = -1.0
        ripple = 0.05 * math.sin(2 * math.pi * k / 50.0) if base != 0.0 else 0.0
        rows.append((float(k), round(base + ripple, 4)))
    return rows


def write_csv(path, rows=None):
    rows = synthetic_rows() if rows is None else rows
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        f.write(HEADER + "\n")
        for t, i in rows:
            f.write("%d,%.4f\n" % (t, i))


if __name__ == "__main__":
    write_csv(Path(__file__).resolve().parent / "data" / "synthetic_battery_current.csv")
