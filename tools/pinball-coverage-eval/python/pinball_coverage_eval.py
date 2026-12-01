"""Evaluate multi-quantile forecasts: pinball loss, interval coverage/width, reliability.

Convention: quantile columns are named q<tau> (e.g. q0.1); tau values must be
strictly increasing in (0, 1). Crossing quantiles are reported, not repaired.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np


def pinball_loss(y, q, tau: float) -> float:
    """Mean pinball loss of quantile forecast q at level tau."""
    y = np.asarray(y, float)
    q = np.asarray(q, float)
    if not 0.0 < tau < 1.0:
        raise ValueError("tau must be in (0, 1)")
    if y.shape != q.shape or y.size == 0:
        raise ValueError("y and q must be non-empty and the same shape")
    d = y - q
    return float(np.mean(np.maximum(tau * d, (tau - 1.0) * d)))


def evaluate_quantiles(y, Q, taus) -> dict:
    """Evaluate forecasts. Q has shape (n, len(taus)), columns ordered like taus.

    Returns dict: taus, pinball (per tau), mean_pinball, observed_freq (share of y <= q_tau),
    calib_error (observed - tau), interval_nominal (tau_hi - tau_lo of outermost pair),
    coverage (share of y inside [q_lo, q_hi]), mean_width, crossing_rate.
    """
    y = np.asarray(y, float)
    Q = np.asarray(Q, float)
    taus = np.asarray(taus, float)
    if Q.ndim != 2 or Q.shape != (y.size, taus.size):
        raise ValueError("Q must have shape (len(y), len(taus))")
    if taus.size < 2 or np.any(np.diff(taus) <= 0):
        raise ValueError("need at least two strictly increasing taus")
    pin = np.array([pinball_loss(y, Q[:, j], t) for j, t in enumerate(taus)])
    freq = np.mean(y[:, None] <= Q, axis=0)
    lo, hi = Q[:, 0], Q[:, -1]
    return {
        "taus": taus,
        "pinball": pin,
        "mean_pinball": float(pin.mean()),
        "observed_freq": freq,
        "calib_error": freq - taus,
        "interval_nominal": float(taus[-1] - taus[0]),
        "coverage": float(np.mean((y >= lo) & (y <= hi))),
        "mean_width": float(np.mean(hi - lo)),
        "crossing_rate": float(np.mean(np.any(np.diff(Q, axis=1) < 0, axis=1))),
    }


def read_forecasts(path):
    """Read CSV with columns t, y, q<tau>...; return (t, y, Q, taus)."""
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    qcols = [i for i, h in enumerate(head) if h.startswith("q")]
    taus = np.array([float(head[i][1:]) for i in qcols])
    data = np.array([[float(v) for v in r] for r in rows[1:]])
    return data[:, 0], data[:, head.index("y")], data[:, qcols], taus


def format_summary(res: dict) -> str:
    lines = ["tau   pinball  observed  calib_err"]
    for t, p, f, e in zip(res["taus"], res["pinball"], res["observed_freq"], res["calib_error"]):
        lines.append(f"{t:.2f}  {p:7.4f}  {f:8.3f}  {e:+9.3f}")
    lines.append(
        f"mean pinball = {res['mean_pinball']:.4f}, nominal {100*res['interval_nominal']:.0f}% interval: "
        f"coverage = {100*res['coverage']:.1f} %, mean width = {res['mean_width']:.3f}, "
        f"crossing rate = {100*res['crossing_rate']:.1f} %"
    )
    return "\n".join(lines)


def plot_result(t, y, Q, res: dict, out_png) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    n = min(len(t), 96)
    ax[0].fill_between(t[:n], Q[:n, 0], Q[:n, -1], alpha=0.25, label="outer interval")
    ax[0].plot(t[:n], Q[:n, Q.shape[1] // 2], lw=1, label="median")
    ax[0].plot(t[:n], y[:n], "k.", ms=3, label="observed")
    ax[0].set_xlabel("t (h)")
    ax[0].set_title("First 96 samples")
    ax[0].legend()
    ax[1].plot([0, 1], [0, 1], "k--", lw=1, label="ideal")
    ax[1].plot(res["taus"], res["observed_freq"], "o-", label="observed")
    ax[1].set_xlabel("nominal tau")
    ax[1].set_ylabel("observed frequency")
    ax[1].set_title("Reliability diagram")
    ax[1].legend()
    fig.tight_layout()
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=120)
    plt.close(fig)
