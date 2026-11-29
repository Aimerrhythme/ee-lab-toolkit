"""Coulomb-counting (ampere-hour integration) SOC baseline with error injection.

Matches ``matlab/soc_coulomb_baseline.m``. Sign convention: discharge current
is positive, so SOC falls when current > 0. SOC is in percent and is NOT
clipped to [0, 100], so drift stays visible.

    SOC[k] = SOC[k-1] - eta * 100 * trapz(i) / (3600 * capacity_ah)

Only numpy (and matplotlib for the optional figure) are needed.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np


def read_profile(csv_path):
    """Read ``time_s,current_a`` columns from a CSV with one header row."""
    data = np.genfromtxt(csv_path, delimiter=",", skip_header=1)
    return data[:, 0].astype(float), data[:, 1].astype(float)


def soc_coulomb_baseline(time_s, current_a, capacity_ah, soc0_pct=100.0, eta=1.0):
    """Trapezoid ampere-hour integration. Returns SOC in percent, same length as input."""
    t = np.asarray(time_s, dtype=float).ravel()
    i = np.asarray(current_a, dtype=float).ravel()
    if t.size != i.size or t.size < 2:
        raise ValueError("time_s and current_a must have the same length >= 2")
    if np.any(np.diff(t) <= 0):
        raise ValueError("time_s must be strictly increasing")
    if capacity_ah <= 0:
        raise ValueError("capacity_ah must be positive")
    dq_as = np.concatenate(([0.0], np.cumsum(0.5 * (i[1:] + i[:-1]) * np.diff(t))))
    return soc0_pct - eta * 100.0 * dq_as / (3600.0 * capacity_ah)


def inject_errors(time_s, current_a, capacity_ah, soc0_pct=100.0,
                  soc0_error_pct=0.0, bias_a=0.0, eta=1.0):
    """Compare a truth run with a run that has a wrong initial SOC and a biased sensor.

    Truth uses ``current_a`` and ``soc0_pct``; the estimate uses
    ``current_a + bias_a`` and ``soc0_pct + soc0_error_pct``.
    Returns a dict: time_s, soc_true, soc_est, error (est - true, % points),
    max_abs_error, final_error, theory_final_error.
    """
    i = np.asarray(current_a, dtype=float).ravel()
    t = np.asarray(time_s, dtype=float).ravel()
    soc_true = soc_coulomb_baseline(t, i, capacity_ah, soc0_pct, eta)
    soc_est = soc_coulomb_baseline(t, i + bias_a, capacity_ah, soc0_pct + soc0_error_pct, eta)
    err = soc_est - soc_true
    theory = soc0_error_pct - eta * 100.0 * bias_a * (t[-1] - t[0]) / (3600.0 * capacity_ah)
    return {
        "time_s": t,
        "soc_true": soc_true,
        "soc_est": soc_est,
        "error": err,
        "max_abs_error": float(np.max(np.abs(err))),
        "final_error": float(err[-1]),
        "theory_final_error": float(theory),
    }


def format_summary(res):
    return (
        "max |error| = %.3f %%, final error = %.3f %%, theory final error = %.3f %%"
        % (res["max_abs_error"], res["final_error"], res["theory_final_error"])
    )


def plot_result(res, out_png):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    h = res["time_s"] / 3600.0
    fig, ax = plt.subplots(2, 1, figsize=(7, 5), sharex=True)
    ax[0].plot(h, res["soc_true"], label="true")
    ax[0].plot(h, res["soc_est"], "--", label="coulomb estimate")
    ax[0].set_ylabel("SOC (%)")
    ax[0].legend()
    ax[1].plot(h, res["error"], color="C3")
    ax[1].set_ylabel("error (% points)")
    ax[1].set_xlabel("time (h)")
    ax[1].grid(True)
    ax[0].grid(True)
    fig.tight_layout()
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=120)
    plt.close(fig)
