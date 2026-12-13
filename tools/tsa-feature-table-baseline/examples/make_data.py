"""Write a synthetic transient-stability feature table (one row per simulated fault).

Formula plus seeded noise (numpy Generator, seed 20261213). Column names are
classroom-style and loosely follow the kind of features found in public
IEEE 39-bus TSA tables; no row comes from a real simulation or dataset.

Label ``unstable`` = 1 when the fault clearing time exceeds a hidden
critical clearing time (CCT) that shrinks with loading and with fault closeness.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

N_SAMPLES = 600
SEED = 20261213
COLUMNS = (
    "sample_id", "load_level_pu", "fault_dist", "clear_time_s", "p_acc_pu",
    "delta_clear_deg", "omega_dev_clear_pu", "v_min_pu", "ke_clear_pu", "unstable",
)


def synthetic_rows(n=N_SAMPLES, seed=SEED):
    rng = np.random.default_rng(seed)
    load = rng.uniform(0.80, 1.20, n)
    dist = rng.uniform(0.0, 1.0, n)            # electrical distance fault -> nearest generator
    clear = np.round(rng.uniform(0.06, 0.26, n), 3)
    cct = 0.28 - 0.30 * (load - 0.80) + 0.10 * (dist - 0.5) + rng.normal(0.0, 0.012, n)
    unstable = (clear > cct).astype(int)
    p_acc = load * (1.0 - 0.6 * dist) + rng.normal(0.0, 0.04, n)
    delta = 25.0 + 900.0 * p_acc * clear**2 + rng.normal(0.0, 4.0, n)
    omega = 0.004 * p_acc * clear / 0.1 + rng.normal(0.0, 0.0004, n)
    vmin = np.clip(0.05 + 0.65 * dist + rng.normal(0.0, 0.05, n), 0.0, 1.0)
    ke = 30.0 * (omega * 100.0) ** 2 / 10.0 + rng.normal(0.0, 0.05, n)
    rows = []
    for i in range(n):
        rows.append((
            i + 1, load[i], dist[i], clear[i], p_acc[i], delta[i], omega[i], vmin[i], ke[i], unstable[i],
        ))
    return rows


def write_csv(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(",".join(COLUMNS) + "\n")
        for r in synthetic_rows():
            handle.write(
                f"{r[0]},{r[1]:.4f},{r[2]:.4f},{r[3]:.3f},{r[4]:.4f},{r[5]:.2f},"
                f"{r[6]:.5f},{r[7]:.4f},{r[8]:.4f},{r[9]}\n"
            )
    return path


if __name__ == "__main__":
    destination = Path(__file__).resolve().parent / "data" / "tsa_feature_table.csv"
    print(f"wrote {write_csv(destination)}")
