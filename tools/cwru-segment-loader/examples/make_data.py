"""Generate SYNTHETIC CWRU-style .mat files and a manifest (not real CWRU data).

Variable names follow the public CWRU convention (X<id>_DE_time, X<id>_FE_time, X<id>RPM).
Fault impulses repeat at BPFO/BPFI/2*BSF of a 6205-type bearing and ring a 3 kHz resonance.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
from scipy.io import savemat

FS = 12000
N = 4096
LOAD_RPM = {0: 1797, 1: 1772, 2: 1750, 3: 1730}
# (fault, diameter_mil) -> first file id of four consecutive ids for loads 0..3
CATALOG = {("Normal", 0): 97, ("IR", 7): 105, ("B", 7): 118, ("OR", 7): 130, ("IR", 14): 169}
FACTOR = {"IR": 5.4152, "OR": 3.5848, "B": 2 * 2.357}


def make_signal(fault, dia, rpm, rng, n=N):
    t = np.arange(n) / FS
    fr = rpm / 60.0
    x = 0.05 * np.sin(2 * np.pi * fr * t) + 0.02 * np.sin(2 * np.pi * 2 * fr * t) + rng.normal(0, 0.04, n)
    if fault != "Normal":
        amp = 0.25 * dia / 7.0
        period = FS / (FACTOR[fault] * fr)
        k = np.arange(0, n, period)
        tt = np.arange(0, 240) / FS
        burst = np.exp(-tt * 900) * np.sin(2 * np.pi * 3000 * tt)
        for i, pos in enumerate(k):
            p = int(pos + rng.normal(0, 0.01 * period))
            if p < 0 or p >= n:
                continue
            a = amp * (1 + 0.5 * np.sin(2 * np.pi * fr * p / FS)) if fault == "IR" else amp
            m = min(len(burst), n - p)
            x[p:p + m] += a * burst[:m]
    return x


def main(out=None):
    out = Path(out) if out else Path(__file__).resolve().parent / "data"
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2026)
    rows = []
    for (fault, dia), first in CATALOG.items():
        for load, rpm in LOAD_RPM.items():
            fid = first + load
            de = make_signal(fault, dia, rpm, rng)
            fe = 0.5 * make_signal(fault, dia, rpm, rng)
            savemat(out / f"{fid}.mat", {f"X{fid:03d}_DE_time": de.reshape(-1, 1),
                                         f"X{fid:03d}_FE_time": fe.reshape(-1, 1),
                                         f"X{fid:03d}RPM": np.array([[float(rpm)]])})
            rows.append([fid, fault, dia, load])
    with open(out / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file_id", "fault", "diameter_mil", "load_hp"])
        w.writerows(rows)
    print(f"wrote {len(rows)} .mat files + manifest.csv to {out}")


if __name__ == "__main__":
    main()
