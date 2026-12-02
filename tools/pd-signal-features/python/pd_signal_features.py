"""Denoise a high-frequency line-voltage signal and extract PD-like pulse features.

Pipeline (same in the MATLAB version ``analyze_pd_signal.m``):

1. ``highpass_fft``  - zero FFT bins below ``fc_hz`` (removes 50 Hz and low harmonics).
2. ``haar_denoise``  - multi-level Haar DWT, universal soft threshold
   ``sigma * sqrt(2 ln N)`` with ``sigma = median(|d1|) / 0.6745``; padded
   by edge replication to a multiple of ``2**level`` and cropped back.
3. ``detect_pulses`` - |y| > ``k_sigma * sigma_hp`` where ``sigma_hp`` is the MAD
   sigma of the high-passed (pre-wavelet) signal. Supra-threshold samples closer
   than ``merge_gap`` samples (gap <= merge_gap) belong to one pulse.

Per pulse: peak amplitude |y|, polarity, width above threshold (us), phase of the
peak in degrees of the power-frequency cycle, 0-based start/end sample indices.
Educational sketch on synthetic data, not a diagnostic instrument.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

FEATURE_COLUMNS = ["id", "t_s", "phase_deg", "polarity", "amplitude", "width_us", "start_idx", "end_idx"]


def read_signal(path):
    """Read a ``t_s,voltage_pu`` CSV (one header line) -> (t, v)."""
    data = np.loadtxt(path, delimiter=",", skiprows=1)
    return data[:, 0], data[:, 1]


def highpass_fft(x, fs, fc_hz):
    """Brick-wall zero-phase high-pass: drop FFT bins with |f| < fc_hz."""
    x = np.asarray(x, dtype=float)
    n = x.size
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / fs)
    X[f < fc_hz] = 0.0
    return np.fft.irfft(X, n)


def mad_sigma(x):
    """Robust noise sigma: median(|x - median(x)|) / 0.6745."""
    x = np.asarray(x, dtype=float)
    return float(np.median(np.abs(x - np.median(x))) / 0.6745)


def haar_denoise(x, level=4):
    """Haar DWT soft-threshold denoise. Returns (y, sigma, threshold)."""
    x = np.asarray(x, dtype=float)
    n = x.size
    pad = (-n) % (2 ** level)
    approx = np.concatenate([x, np.full(pad, x[-1])])
    m = approx.size
    details = []
    for _ in range(level):
        a, b = approx[0::2], approx[1::2]
        details.append((a - b) / np.sqrt(2.0))
        approx = (a + b) / np.sqrt(2.0)
    sigma = float(np.median(np.abs(details[0])) / 0.6745)
    thr = sigma * np.sqrt(2.0 * np.log(m))
    for l in range(level):
        d = details[l]
        details[l] = np.sign(d) * np.maximum(np.abs(d) - thr, 0.0)
    for d in reversed(details):
        out = np.empty(2 * approx.size)
        out[0::2] = (approx + d) / np.sqrt(2.0)
        out[1::2] = (approx - d) / np.sqrt(2.0)
        approx = out
    return approx[:n], sigma, float(thr)


def detect_pulses(y, t, fs, threshold, f_line=50.0, merge_gap=10):
    """Group supra-threshold |y| samples into pulses -> feature columns (dict of arrays)."""
    y = np.asarray(y, dtype=float)
    a = np.abs(y)
    idx = np.flatnonzero(a > threshold)
    cols = {k: [] for k in FEATURE_COLUMNS}
    if idx.size == 0:
        return {k: np.array(v) for k, v in cols.items()}
    brk = np.flatnonzero(np.diff(idx) > merge_gap)
    starts = idx[np.concatenate([[0], brk + 1])]
    ends = idx[np.concatenate([brk, [idx.size - 1]])]
    for i, (s, e) in enumerate(zip(starts, ends), start=1):
        p = s + int(np.argmax(a[s : e + 1]))
        cols["id"].append(i)
        cols["t_s"].append(t[p])
        cols["phase_deg"].append(360.0 * ((f_line * t[p]) % 1.0))
        cols["polarity"].append(1 if y[p] >= 0 else -1)
        cols["amplitude"].append(a[p])
        cols["width_us"].append((e - s + 1) / fs * 1e6)
        cols["start_idx"].append(int(s))
        cols["end_idx"].append(int(e))
    return {k: np.array(v) for k, v in cols.items()}


@dataclass
class PDResult:
    t: np.ndarray
    raw: np.ndarray
    highpassed: np.ndarray
    denoised: np.ndarray
    features: dict
    summary: dict = field(default_factory=dict)
    phase_edges: np.ndarray = None
    phase_counts: np.ndarray = None


def analyze_pd_signal(t, v, fc_hz=10e3, level=4, k_sigma=5.0, merge_gap=10, f_line=50.0, n_phase_bins=12):
    """Run high-pass -> Haar denoise -> pulse detection. ``t`` in seconds, ``v`` in p.u. or V."""
    t = np.asarray(t, dtype=float)
    v = np.asarray(v, dtype=float)
    fs = 1.0 / float(np.mean(np.diff(t)))
    hp = highpass_fft(v, fs, fc_hz)
    y, sigma_w, thr_w = haar_denoise(hp, level)
    sigma_hp = mad_sigma(hp)
    threshold = k_sigma * sigma_hp
    feat = detect_pulses(y, t, fs, threshold, f_line, merge_gap)
    edges = np.linspace(0.0, 360.0, n_phase_bins + 1)
    counts, _ = np.histogram(feat["phase_deg"], bins=edges)
    n = feat["id"].size
    summary = {
        "fs_hz": fs,
        "n_samples": int(v.size),
        "n_peaks": int(n),
        "n_positive": int(np.sum(feat["polarity"] > 0)),
        "n_negative": int(np.sum(feat["polarity"] < 0)),
        "amp_mean": float(np.mean(feat["amplitude"])) if n else 0.0,
        "amp_max": float(np.max(feat["amplitude"])) if n else 0.0,
        "width_mean_us": float(np.mean(feat["width_us"])) if n else 0.0,
        "sigma_hp": sigma_hp,
        "threshold": threshold,
        "wavelet_sigma": sigma_w,
        "wavelet_threshold": thr_w,
        "rms_raw": float(np.sqrt(np.mean(v**2))),
        "rms_highpassed": float(np.sqrt(np.mean(hp**2))),
        "rms_denoised": float(np.sqrt(np.mean(y**2))),
    }
    return PDResult(t, v, hp, y, feat, summary, edges, counts)


def write_features_csv(feat, path):
    """Write the feature table (columns FEATURE_COLUMNS) to CSV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(FEATURE_COLUMNS)
        for i in range(feat["id"].size):
            w.writerow([
                int(feat["id"][i]), f"{feat['t_s'][i]:.6f}", f"{feat['phase_deg'][i]:.2f}",
                int(feat["polarity"][i]), f"{feat['amplitude'][i]:.4f}", f"{feat['width_us'][i]:.1f}",
                int(feat["start_idx"][i]), int(feat["end_idx"][i]),
            ])


def format_summary(res):
    s = res.summary
    lines = [
        f"fs = {s['fs_hz']/1e3:.0f} kHz, samples = {s['n_samples']}",
        f"noise sigma (high-passed, MAD) = {s['sigma_hp']:.4f}, detect threshold = {s['threshold']:.4f}",
        f"Haar sigma = {s['wavelet_sigma']:.4f}, wavelet threshold = {s['wavelet_threshold']:.4f}",
        f"rms raw / high-passed / denoised = {s['rms_raw']:.4f} / {s['rms_highpassed']:.4f} / {s['rms_denoised']:.4f}",
        f"pulses = {s['n_peaks']} (+{s['n_positive']} / -{s['n_negative']}), "
        f"mean amp = {s['amp_mean']:.3f}, max amp = {s['amp_max']:.3f}, mean width = {s['width_mean_us']:.1f} us",
        "phase counts (30 deg bins): " + " ".join(str(int(c)) for c in res.phase_counts),
    ]
    return "\n".join(lines)


def plot_result(res, path):
    """Three panels: raw, high-passed vs denoised with peaks, phase histogram."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tm = res.t * 1e3
    f = res.features
    fig, ax = plt.subplots(3, 1, figsize=(10, 9))
    ax[0].plot(tm, res.raw, lw=0.6, color="0.3")
    ax[0].set_title("Before: raw line voltage (50 Hz + noise + PD bursts)")
    ax[0].set_ylabel("voltage (p.u.)")
    ax[1].plot(tm, res.highpassed, lw=0.5, color="0.7", label="high-passed")
    ax[1].plot(tm, res.denoised, lw=0.8, color="tab:blue", label="high-pass + Haar denoise")
    ax[1].axhline(res.summary["threshold"], color="r", ls=":", lw=0.8)
    ax[1].axhline(-res.summary["threshold"], color="r", ls=":", lw=0.8, label="detect threshold")
    if f["id"].size:
        ax[1].plot(f["t_s"] * 1e3, f["polarity"] * f["amplitude"], "rv", ms=5, label="peaks")
    ax[1].set_title(f"After: {res.summary['n_peaks']} pulses detected")
    ax[1].set_xlabel("time (ms)")
    ax[1].set_ylabel("voltage (p.u.)")
    ax[1].legend(loc="upper right", fontsize=8, ncol=4)
    centers = 0.5 * (res.phase_edges[:-1] + res.phase_edges[1:])
    ax[2].bar(centers, res.phase_counts, width=res.phase_edges[1] - res.phase_edges[0] - 2)
    ax[2].set_title("Pulse count vs power-frequency phase")
    ax[2].set_xlabel("phase (deg)")
    ax[2].set_ylabel("count")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
