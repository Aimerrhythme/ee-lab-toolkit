"""Generate a synthetic multi-cell early-cycle discharge dataset for the dQ(V) demo.

Synthetic only: no Severson/MIT-Stanford dataset is downloaded or redistributed.
Each row is one discharge sample: cell_id, cycle, voltage_v, discharge_capacity_ah, cycle_life.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

SEED = 20261223
N_CELLS = 24
CYCLES = (10, 100)
N_SAMPLES = 400
Q_NOM = 1.10  # Ah
HEADER = ["cell_id", "cycle", "voltage_v", "discharge_capacity_ah", "cycle_life"]


def discharge_curve(q_scale, shift, shape, rng, n=N_SAMPLES):
    """LFP-like discharge: flat ~3.3 V plateau, then a drop toward 2.0 V.

    q_scale scales the delivered capacity, shift moves the plateau voltage,
    shape bends the plateau. Returns (voltage, cumulative discharge capacity).
    """
    x = np.linspace(0.0, 1.0, n)  # fraction of the cell's delivered capacity
    v = 3.30 + shift - 0.05 * x - shape * x ** 2 - 1.25 / (1.0 + np.exp(-(x - 0.965) / 0.018))
    v = v + rng.normal(0.0, 0.0006, n)
    v = np.minimum.accumulate(v)  # discharge voltage is non-increasing
    q = x * Q_NOM * q_scale
    return v, q


def generate(path, seed=SEED, n_cells=N_CELLS):
    rng = np.random.default_rng(seed)
    rows = []
    summary = []
    sev = np.linspace(0.15, 1.0, n_cells)
    rng.shuffle(sev)
    for i, s in enumerate(sev, start=1):
        cell = f"cell_{i:02d}"
        s = float(s * (1 + rng.normal(0, 0.04)))
        life = int(round(2300 * np.exp(-1.15 * s) * (1 + rng.normal(0, 0.06))))
        base_shift = rng.normal(0, 0.003)
        curves = {}
        for cyc in CYCLES:
            age = s * (cyc / 100.0)
            q_scale = 1.0 - 0.004 * (cyc / 100.0) - 0.012 * age
            shift = base_shift - 0.004 * age
            shape = 0.020 + 0.030 * age
            curves[cyc] = discharge_curve(q_scale, shift, shape, rng)
        # keep only the voltage window both cycles cover
        lo = max(curves[c][0].min() for c in CYCLES) + 0.002
        for cyc in CYCLES:
            v, q = curves[cyc]
            m = v >= lo
            for vv, qq in zip(v[m], q[m]):
                rows.append([cell, cyc, f"{vv:.5f}", f"{qq:.6f}", life])
        summary.append((cell, life, s))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "data" / "synthetic_dqv_cells.csv"
    print(generate(out))
