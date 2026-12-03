"""DC motor step-response dataset generator with measurement noise.

Model (armature circuit + mechanics, SI units):
    L di/dt = v - R i - Ke w
    J dw/dt = Kt i - B w - T_load
Input v is 0 before ``t_step`` and ``v_step`` after; T_load is 0 before
``t_load`` and ``load_torque`` after. Integration is fixed-step RK4 with
``substeps`` steps per sample (deterministic, no solver toolbox needed).
Measured columns = clean + N(0, noise^2); noise streams differ between
Python and MATLAB, the clean columns match to rounding.
Output CSV columns: t,v,tload,i_clean,w_clean,i_meas,w_meas
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

DEFAULTS = dict(R=1.0, L=0.005, Ke=0.1, Kt=0.1, J=0.002, B=1e-4,
                v_step=24.0, t_step=0.1, t_end=1.5, fs=1000.0,
                load_torque=0.0, t_load=0.8, noise_i=0.0, noise_w=0.0,
                seed=0, substeps=10)


def _deriv(x, v, tl, p):
    i, w = x
    return np.array([(v - p["R"] * i - p["Ke"] * w) / p["L"],
                     (p["Kt"] * i - p["B"] * w - tl) / p["J"]])


def dc_motor_sim_dataset(output_csv=None, output_png=None, show=False, **kwargs):
    unknown = set(kwargs) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown parameters: {sorted(unknown)}")
    p = {**DEFAULTS, **kwargs}
    for k in ("R", "L", "Ke", "Kt", "J", "fs", "t_end"):
        if not p[k] > 0:
            raise ValueError(f"{k} must be > 0")
    if p["B"] < 0 or p["noise_i"] < 0 or p["noise_w"] < 0:
        raise ValueError("B and noise levels must be >= 0")
    if int(p["substeps"]) < 1:
        raise ValueError("substeps must be >= 1")
    n = int(round(p["t_end"] * p["fs"])) + 1
    t = np.arange(n) / p["fs"]
    ts = 1.0 / p["fs"]
    h = ts / int(p["substeps"])
    v = np.where(t >= p["t_step"] - 1e-12, p["v_step"], 0.0)
    tl = np.where(t >= p["t_load"] - 1e-12, p["load_torque"], 0.0)
    x = np.zeros(2)
    clean = np.zeros((n, 2))
    for k in range(n - 1):
        clean[k] = x
        for _ in range(int(p["substeps"])):  # v, tl held over the sample (ZOH)
            k1 = _deriv(x, v[k], tl[k], p)
            k2 = _deriv(x + h / 2 * k1, v[k], tl[k], p)
            k3 = _deriv(x + h / 2 * k2, v[k], tl[k], p)
            k4 = _deriv(x + h * k3, v[k], tl[k], p)
            x = x + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    clean[n - 1] = x
    rng = np.random.default_rng(int(p["seed"]))
    i_meas = clean[:, 0] + p["noise_i"] * rng.standard_normal(n)
    w_meas = clean[:, 1] + p["noise_w"] * rng.standard_normal(n)
    # no-load steady speed for the step voltage: Kt v / (R B + Ke Kt)
    w_ss = p["Kt"] * p["v_step"] / (p["R"] * p["B"] + p["Ke"] * p["Kt"])
    result = dict(t=t, v=v, tload=tl, i_clean=clean[:, 0], w_clean=clean[:, 1],
                  i_meas=i_meas, w_meas=w_meas, n_samples=n,
                  i_peak_clean=float(clean[:, 0].max()),
                  w_final_clean=float(clean[-1, 1]), w_ss_noload_theory=float(w_ss),
                  params=p)
    if output_csv:
        Path(output_csv).parent.mkdir(parents=True, exist_ok=True)
        with open(output_csv, "w", encoding="utf-8", newline="") as f:
            f.write("t,v,tload,i_clean,w_clean,i_meas,w_meas\n")
            for r in range(n):
                f.write(f"{t[r]:.6f},{v[r]:.6g},{tl[r]:.6g},{clean[r, 0]:.6f},"
                        f"{clean[r, 1]:.6f},{i_meas[r]:.6f},{w_meas[r]:.6f}\n")
    if output_png or show:
        _plot(result, output_png, show)
    return result


def _plot(r, output_png, show):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    ax[0].plot(r["t"], r["w_meas"], lw=0.6, color="0.6", label="measured")
    ax[0].plot(r["t"], r["w_clean"], lw=1.5, label="clean")
    ax[0].set_ylabel("speed (rad/s)")
    ax[0].legend()
    ax[1].plot(r["t"], r["i_meas"], lw=0.6, color="0.6", label="measured")
    ax[1].plot(r["t"], r["i_clean"], lw=1.5, label="clean")
    ax[1].set_ylabel("armature current (A)")
    ax[1].set_xlabel("time (s)")
    ax[1].legend()
    fig.tight_layout()
    if output_png:
        Path(output_png).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_png, dpi=120)
    if show:
        plt.show()
    plt.close(fig)


def format_summary(r):
    return "\n".join([
        f"n_samples={r['n_samples']}",
        f"i_peak_clean={r['i_peak_clean']:.4f}",
        f"w_final_clean={r['w_final_clean']:.4f}",
        f"w_ss_noload_theory={r['w_ss_noload_theory']:.4f}",
    ])
