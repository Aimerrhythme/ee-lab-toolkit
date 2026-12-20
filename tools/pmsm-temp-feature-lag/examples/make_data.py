"""Generate a SYNTHETIC PMSM bench CSV that mimics the column layout of the public
deep-pmsm / electric-motor-temperature dataset (upb-lea/deep-pmsm).

This is not measured data. Each profile_id is one operating segment. Currents and
speed are piecewise profiles; stator and permanent-magnet temperatures follow a
first-order thermal lag driven by copper-loss proxies (i_d^2 + i_q^2) and speed.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

SEED = 20261220
DT = 0.5  # seconds, same order as the public 2 Hz bench records
N_PER_PROFILE = 360  # 180 s per profile

COLUMNS = [
    "profile_id", "sample", "t_s",
    "u_d", "u_q", "motor_speed", "i_d", "i_q",
    "coolant", "ambient", "torque",
    "stator_winding", "stator_tooth", "stator_yoke", "pm",
]


def _profile_signals(pid: int, n: int, rng: np.random.Generator):
    t = np.arange(n) * DT
    if pid == 1:
        speed = np.full(n, 800.0)
        iq = 25.0 + 8.0 * np.sin(2 * np.pi * t / 60.0)
        id_ = -12.0 + 2.0 * np.sin(2 * np.pi * t / 45.0)
        coolant = np.full(n, 22.0)
    elif pid == 2:
        speed = np.full(n, 1800.0)
        iq = np.where(t < 60, 20.0, np.where(t < 120, 70.0, 35.0))
        id_ = np.where(t < 90, -20.0, -45.0)
        coolant = 24.0 + 0.01 * t
    elif pid == 3:
        speed = 600.0 + 8.0 * t  # ramp
        iq = 15.0 + 0.25 * t
        id_ = -10.0 - 0.08 * t
        coolant = np.full(n, 20.0)
    else:
        speed = np.where(t < 90, 2500.0, 400.0)
        iq = np.where(t < 50, 90.0, np.where(t < 110, 10.0, 55.0))
        id_ = np.where(t < 80, -60.0, -15.0)
        coolant = 26.0 - 0.015 * t
    # small measurement noise, deterministic per seed
    iq = iq + rng.normal(0, 0.25, n)
    id_ = id_ + rng.normal(0, 0.20, n)
    speed = speed + rng.normal(0, 2.0, n)
    torque = 0.08 * iq + 0.01 * speed / 100.0 + rng.normal(0, 0.15, n)
    ambient = np.full(n, 21.0) + rng.normal(0, 0.05, n)
    ud = -0.02 * speed * iq / 50.0 - 0.4 * id_ + rng.normal(0, 0.3, n)
    uq = 0.015 * speed + 0.35 * iq + rng.normal(0, 0.3, n)
    return t, speed, iq, id_, coolant, torque, ambient, ud, uq


def _thermal(drive: np.ndarray, start: float, tau: float, gain_extra: np.ndarray) -> np.ndarray:
    """First-order lag: T <- T + dt/tau * (drive + extra - T)."""
    out = np.empty_like(drive)
    temp = start
    a = DT / tau
    for k in range(len(drive)):
        target = drive[k] + gain_extra[k]
        temp = temp + a * (target - temp)
        out[k] = temp
    return out


def generate(path: Path, seed: int = SEED) -> Path:
    rng = np.random.default_rng(seed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    sample = 0
    for pid in (1, 2, 3, 4):
        t, speed, iq, id_, coolant, torque, ambient, ud, uq = _profile_signals(pid, N_PER_PROFILE, rng)
        i_s2 = id_ ** 2 + iq ** 2
        # copper-loss proxy plus a speed-dependent iron/mechanical term
        heat = 0.010 * i_s2 + 0.0012 * np.abs(speed)
        pm = _thermal(coolant, float(coolant[0] + 4.0), tau=55.0, gain_extra=heat)
        wind = _thermal(coolant, float(coolant[0] + 6.0), tau=28.0, gain_extra=1.35 * heat)
        tooth = _thermal(coolant, float(coolant[0] + 5.0), tau=34.0, gain_extra=1.10 * heat)
        yoke = _thermal(coolant, float(coolant[0] + 4.5), tau=42.0, gain_extra=0.90 * heat)
        pm = pm + rng.normal(0, 0.04, len(pm))
        wind = wind + rng.normal(0, 0.04, len(wind))
        tooth = tooth + rng.normal(0, 0.04, len(tooth))
        yoke = yoke + rng.normal(0, 0.04, len(yoke))
        for k in range(N_PER_PROFILE):
            rows.append({
                "profile_id": pid,
                "sample": sample,
                "t_s": f"{sample * DT:.1f}",
                "u_d": f"{ud[k]:.4f}",
                "u_q": f"{uq[k]:.4f}",
                "motor_speed": f"{speed[k]:.3f}",
                "i_d": f"{id_[k]:.4f}",
                "i_q": f"{iq[k]:.4f}",
                "coolant": f"{coolant[k]:.4f}",
                "ambient": f"{ambient[k]:.4f}",
                "torque": f"{torque[k]:.4f}",
                "stator_winding": f"{wind[k]:.4f}",
                "stator_tooth": f"{tooth[k]:.4f}",
                "stator_yoke": f"{yoke[k]:.4f}",
                "pm": f"{pm[k]:.4f}",
            })
            sample += 1
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    note = path.parent / "README.txt"
    note.write_text(
        "SYNTHETIC PMSM bench record for teaching.\n"
        "Columns mimic the public electric-motor-temperature layout "
        "(profile_id, currents, voltages, speed, coolant, stator and pm temperatures).\n"
        "Not measured data and not exported from deep-pmsm. Seed 20261220, dt = 0.5 s, "
        "4 profiles x 360 samples.\n",
        encoding="utf-8",
    )
    return path


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "data" / "pmsm_bench_synth.csv"
    generate(out)
    print("wrote", out)
