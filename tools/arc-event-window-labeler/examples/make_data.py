"""Write a synthetic IAED-style event file and a matching voltage/current CSV.

The waveform is a formula plus seeded Gaussian noise (numpy Generator, seed 20261214).
It is not a recording from the Intever IAED database and contains no personal data.
Format 1 stamps are aligned with the waveform. Format 2 is a parser example whose
end time is past the waveform, so the demo does not label the CSV with it.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

FS = 10000.0
DURATION_S = 2.0
N = int(round(FS * DURATION_S))
F_LINE = 50.0
V_PEAK = 220.0 * math.sqrt(2.0)
I_PEAK = 8.0
PHI = math.radians(18.0)
V_ARC = 45.0
SEED = 20261214

COLUMNS_F1 = ("start", "load", "arc", "extinction", "end")
EVENTS_F1 = (0.0, 0.40, 0.95, 1.45, 2.0)
COLUMNS_F2 = ("start", "load", "arc1", "extinction1", "arc2", "extinction2", "load_off", "end")
EVENTS_F2 = (0.0, 0.30, 0.70, 1.10, 1.50, 1.90, 2.30, 3.0)

COMMENTS_F1 = (
    "SYNTHETIC IAED-style event stamps in seconds. Not an Intever IAED recording.",
    "format 1 columns: start load arc extinction end",
    "states: start, turn on load, arc, extinction, end",
)
COMMENTS_F2 = (
    "SYNTHETIC IAED-style format 2 stamps in seconds. Not an Intever IAED recording.",
    "Parser example only: end is 3 s, so this file does not match ui_waveform.csv (2 s).",
    "format 2 columns: start load arc1 extinction1 arc2 extinction2 load_off end",
)


def event_indices(times, fs=FS):
    return [int(np.rint(float(t) * fs)) for t in times]


def synthetic_waveform():
    """50 Hz source, idle leakage, lagging load, then a shouldered series-arc current."""
    k_start, k_load, k_arc, k_ext, k_end = event_indices(EVENTS_F1)
    if (k_start, k_load, k_arc, k_ext, k_end) != (0, 4000, 9500, 14500, N):
        raise RuntimeError("event stamps are not on this sampling grid")
    t = np.arange(N, dtype=float) / FS
    wt = 2.0 * math.pi * F_LINE * t
    vs = V_PEAK * np.sin(wt)
    i_load = I_PEAK * np.sin(wt - PHI)
    voltage = vs.copy()
    current = np.zeros(N)

    current[:k_load] = 0.05 * np.cos(wt[:k_load])
    current[k_load:k_arc] = i_load[k_load:k_arc]
    voltage[k_load:k_arc] = vs[k_load:k_arc] - 1.2 * current[k_load:k_arc]
    current[k_ext:k_end] = i_load[k_ext:k_end]
    voltage[k_ext:k_end] = vs[k_ext:k_end] - 1.2 * current[k_ext:k_end]

    shoulder = np.abs(i_load[k_arc:k_ext]) < 0.22 * I_PEAK
    harm = (
        1.10 * np.sin(3.0 * wt[k_arc:k_ext])
        + 0.55 * np.sin(5.0 * wt[k_arc:k_ext])
        + 0.25 * np.sin(7.0 * wt[k_arc:k_ext])
    )
    i_arc = np.where(shoulder, 0.0, 0.88 * i_load[k_arc:k_ext] + harm)
    current[k_arc:k_ext] = i_arc
    sign = np.sign(i_arc)
    v_arc = vs[k_arc:k_ext] - V_ARC * sign
    voltage[k_arc:k_ext] = np.where(shoulder, vs[k_arc:k_ext], v_arc)

    rng = np.random.default_rng(SEED)
    voltage = voltage + rng.normal(0.0, 0.40, size=N)
    current = current + rng.normal(0.0, 0.015, size=N)
    current[k_arc:k_ext] = current[k_arc:k_ext] + rng.normal(0.0, 0.12, size=k_ext - k_arc)
    return t, voltage, current


def write_events(path, columns, times, comments):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for line in comments:
            handle.write(f"# {line}\n")
        handle.write(" ".join(columns) + "\n")
        handle.write(" ".join(f"{v:.3f}" for v in times) + "\n")
    return path


def write_waveform(path, t, voltage, current):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("# SYNTHETIC voltage and current. Not an IAED recording. fs=10000 Hz.\n")
        handle.write("t_s,voltage_v,current_a\n")
        for ti, vi, ii in zip(t, voltage, current):
            handle.write(f"{ti:.4f},{vi:.4f},{ii:.5f}\n")
    return path


def write_all(directory):
    directory = Path(directory)
    t, voltage, current = synthetic_waveform()
    return {
        "waveform": write_waveform(directory / "ui_waveform.csv", t, voltage, current),
        "events": write_events(directory / "time_format1.txt", COLUMNS_F1, EVENTS_F1, COMMENTS_F1),
        "events_format2": write_events(directory / "time_format2.txt", COLUMNS_F2, EVENTS_F2, COMMENTS_F2),
    }


if __name__ == "__main__":
    written = write_all(Path(__file__).resolve().parent / "data")
    for key, path in written.items():
        print(f"{key}: {path}")
