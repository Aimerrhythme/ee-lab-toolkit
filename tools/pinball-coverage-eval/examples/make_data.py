"""Generate the deterministic synthetic forecast CSV (no real data)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

TAUS = [0.1, 0.25, 0.5, 0.75, 0.9]
Z = {0.1: -1.2816, 0.25: -0.6745, 0.5: 0.0, 0.75: 0.6745, 0.9: 1.2816}


def synthetic_rows(n_days: int = 14, seed: int = 7, sigma_scale: float = 0.7):
    """Hourly load-like series; forecast sigma is sigma_scale * true sigma (over-confident if < 1)."""
    rng = np.random.default_rng(seed)
    t = np.arange(24 * n_days, dtype=float)
    mu = 100 + 25 * np.sin(2 * np.pi * (t - 8) / 24) + 5 * np.sin(2 * np.pi * t / 168)
    sigma = 4 + 0.05 * (mu - 75)
    y = mu + rng.normal(0, sigma)
    rows = []
    for k in range(t.size):
        row = [t[k], y[k]] + [mu[k] + Z[q] * sigma[k] * sigma_scale for q in TAUS]
        rows.append([round(v, 3) for v in row])
    return rows


def main() -> None:
    out = Path(__file__).resolve().parent / "data" / "synthetic_quantile_forecasts.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    head = "t,y," + ",".join(f"q{q}" for q in TAUS)
    lines = [head] + [",".join(f"{v:g}" for v in r) for r in synthetic_rows()]
    out.write_text("\n".join(lines) + "\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
