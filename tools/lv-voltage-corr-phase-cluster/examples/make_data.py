"""Generate a synthetic low-voltage smart-meter voltage table for the phase-clustering demo.

The data are SYNTHETIC (seed 20261224). They are not real meter readings.
Model per 15-min sample: 230 V + shared feeder component + phase-specific fluctuation
+ small customer load drop + measurement noise. Two meters (U06, U21) get an extra
fluctuation from a neighbouring phase, mimicking archive/phase mismatches or
strong cross-phase coupling, so the demo has a short misclassified list.
"""

from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

import numpy as np

SEED = 20261224
N_STEPS = 288  # 3 days at 15 min
STEP_MIN = 15
PHASES = "A" * 12 + "B" * 10 + "C" * 8
# user index (0-based) -> (foreign phase, weight)
MIXED = {5: ("B", 1.2), 20: ("C", 1.2)}
HERE = Path(__file__).resolve().parent


def _ar1(rng, n, phi, sd):
    x = np.zeros(n)
    e = rng.normal(0.0, sd, n)
    for k in range(1, n):
        x[k] = phi * x[k - 1] + e[k]
    return x


def generate(voltage_csv: Path | None = None, labels_csv: Path | None = None):
    voltage_csv = Path(voltage_csv or HERE / "data" / "synthetic_lv_voltage.csv")
    labels_csv = Path(labels_csv or HERE / "data" / "synthetic_lv_phase_labels.csv")
    rng = np.random.default_rng(SEED)
    t = np.arange(N_STEPS)
    common = 1.0 * np.sin(2 * np.pi * t / 96) + _ar1(rng, N_STEPS, 0.9, 0.15)
    ph = {p: _ar1(rng, N_STEPS, 0.8, 0.35) for p in "ABC"}
    users = [f"U{i + 1:02d}" for i in range(len(PHASES))]
    cols = []
    for i, p in enumerate(PHASES):
        load = _ar1(rng, N_STEPS, 0.7, 0.12)
        v = 230.0 + common + ph[p] + load + rng.normal(0.0, 0.08, N_STEPS)
        if i in MIXED:
            q, w = MIXED[i]
            v = v + w * ph[q]
        cols.append(v)
    V = np.column_stack(cols)
    start = dt.datetime(2026, 12, 1, 0, 0)
    voltage_csv.parent.mkdir(parents=True, exist_ok=True)
    with voltage_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["timestamp"] + users)
        for k in range(N_STEPS):
            ts = (start + dt.timedelta(minutes=STEP_MIN * k)).strftime("%Y-%m-%d %H:%M")
            w.writerow([ts] + [f"{V[k, j]:.3f}" for j in range(len(users))])
    with labels_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["user_id", "archive_phase"])
        for u, p in zip(users, PHASES):
            w.writerow([u, p])
    return voltage_csv, labels_csv


if __name__ == "__main__":
    for p in generate():
        print(p)
