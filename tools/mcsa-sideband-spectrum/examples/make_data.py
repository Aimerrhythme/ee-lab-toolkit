"""Write a synthetic MCSA stator-current CSV for a healthy and a broken-bar motor.

The signal is a formula plus seeded Gaussian noise (numpy Generator, seed 20261212).
No measured motor data is used.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

FS = 2000.0
DURATION_S = 5.0
F_SUPPLY = 50.0
POLES = 4
SPEED_RPM = 1455.0
SEED = 20261212

# Peak amplitudes in amperes: (lower (1-2ks)f, upper (1+2ks)f) for k = 1 and k = 2.
FUNDAMENTAL_A = 10.0
SIDEBANDS = {
    "healthy": {1: (0.012, 0.010), 2: (0.004, 0.003)},
    "broken": {1: (0.25, 0.18), 2: (0.030, 0.020)},
}
NOISE_STD_A = 0.05


def slip_from_speed(speed_rpm=SPEED_RPM, f_supply=F_SUPPLY, poles=POLES):
    sync_rpm = 120.0 * f_supply / poles
    return (sync_rpm - speed_rpm) / sync_rpm


def synthetic_current(kind, t, rng):
    s = slip_from_speed()
    x = FUNDAMENTAL_A * np.sin(2.0 * np.pi * F_SUPPLY * t + 0.2)
    for k, (lower, upper) in SIDEBANDS[kind].items():
        x = x + lower * np.sin(2.0 * np.pi * (1.0 - 2.0 * k * s) * F_SUPPLY * t + 0.9 * k)
        x = x + upper * np.sin(2.0 * np.pi * (1.0 + 2.0 * k * s) * F_SUPPLY * t + 1.7 * k)
    x = x + 0.08 * np.sin(2.0 * np.pi * 3.0 * F_SUPPLY * t + 0.5)  # small supply 3rd harmonic
    return x + rng.normal(0.0, NOISE_STD_A, size=t.shape)


def synthetic_table():
    n = int(round(FS * DURATION_S))
    t = np.arange(n) / FS
    rng = np.random.default_rng(SEED)
    healthy = synthetic_current("healthy", t, rng)
    broken = synthetic_current("broken", t, rng)
    # Speed sensor reading: mean 1455 rpm with a little ripple and noise.
    speed = SPEED_RPM + 0.6 * np.sin(2.0 * np.pi * 0.5 * t) + rng.normal(0.0, 0.3, size=n)
    return t, healthy, broken, speed


def write_csv(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    t, healthy, broken, speed = synthetic_table()
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("t_s,i_healthy_a,i_broken_a,speed_rpm\n")
        for ti, h, b, n in zip(t, healthy, broken, speed):
            handle.write(f"{ti:.4f},{h:.4f},{b:.4f},{n:.2f}\n")
    return path


if __name__ == "__main__":
    destination = Path(__file__).resolve().parent / "data" / "mcsa_stator_current.csv"
    print(f"wrote {write_csv(destination)}")
