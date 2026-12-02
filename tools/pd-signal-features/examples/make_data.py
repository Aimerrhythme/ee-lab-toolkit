"""Generate the deterministic synthetic PD-like line signal (no real data)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

FS = 500e3
N = 20000  # two 50 Hz cycles
# (cycle, phase_deg, polarity): positive pulses near +peak, negative near -peak
PULSES = [(0, 30, 1), (0, 45, 1), (0, 70, 1), (0, 85, 1), (0, 205, -1), (0, 225, -1), (0, 250, -1),
          (1, 35, 1), (1, 55, 1), (1, 80, 1), (1, 215, -1), (1, 240, -1)]


def synthetic_signal(seed: int = 7):
    """Return t, v and the true pulse start indices."""
    rng = np.random.default_rng(seed)
    t = np.arange(N) / FS
    v = np.sin(2 * np.pi * 50 * t) + 0.15 * np.sin(2 * np.pi * 150 * t + 0.4) + 0.02 * rng.standard_normal(N)
    tau = np.arange(60) / FS
    starts = []
    for cyc, ph, pol in PULSES:
        amp = rng.uniform(0.4, 0.9)
        i0 = cyc * 10000 + int(round(ph / 360 * 10000))
        v[i0 : i0 + 60] += pol * amp * np.exp(-tau / 6e-6) * np.sin(2 * np.pi * 120e3 * tau)
        starts.append(i0)
    return t, v, starts


def main() -> None:
    t, v, _ = synthetic_signal()
    out = Path(__file__).resolve().parent / "data" / "synthetic_pd_signal.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as fh:
        fh.write("t_s,voltage_pu\n")
        for a, b in zip(t, v):
            fh.write(f"{a:.6f},{b:.5f}\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
