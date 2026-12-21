"""Generate a SYNTHETIC core-loss table for teaching the Steinmetz equation.

This is not measured data and is not taken from the MagNet database
(PrincetonUniversity/magnet). Rows are a frequency x flux-density grid.
The loss follows a Steinmetz law with a mild extra curvature in log(B)
(so a single (k, alpha, beta) cannot fit perfectly) plus small
multiplicative log-normal noise. Seed 20261221.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

SEED = 20261221
FREQS_HZ = (50000.0, 100000.0, 200000.0, 300000.0, 500000.0)
B_T = (0.03, 0.05, 0.07, 0.10, 0.14, 0.18, 0.22, 0.26)
K_TRUE = 12.0
ALPHA_TRUE = 1.55
BETA_TRUE = 2.45
CURVATURE = 0.35  # extra loss at the edges of the B range
NOISE_SIGMA = 0.04  # std of log loss
B_REF = 0.09


def generate(path):
    rng = np.random.default_rng(SEED)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["sample_id", "f_hz", "b_pk_t", "p_v_w_m3"])
        sid = 0
        for fr in FREQS_HZ:
            for b in B_T:
                sid += 1
                base = K_TRUE * fr ** ALPHA_TRUE * b ** BETA_TRUE
                curve = np.exp(CURVATURE * np.log(b / B_REF) ** 2)
                noise = np.exp(rng.normal(0.0, NOISE_SIGMA))
                p = base * curve * noise
                w.writerow([sid, f"{fr:.0f}", f"{b:.3f}", f"{p:.6g}"])
    return path


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "data" / "core_loss_synth.csv"
    print(generate(out))
