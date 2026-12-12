"""MCSA stator-current spectrum with broken-rotor-bar sideband markers.

Teaching tool. numpy for the FFT, matplotlib only for the figure.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

WINDOWS = ("hann", "hamming", "rect")
_FLOOR = 1e-300


def synchronous_speed_rpm(f_supply=50.0, poles=4):
    """Synchronous speed n_s = 120 f / p (rpm)."""
    if not f_supply > 0:
        raise ValueError("f_supply must be positive")
    if poles < 2 or int(poles) != poles or int(poles) % 2:
        raise ValueError("poles must be an even integer >= 2")
    return 120.0 * float(f_supply) / int(poles)


def slip_from_speed(speed_rpm, f_supply=50.0, poles=4):
    """Slip s = (n_s - n) / n_s."""
    n_s = synchronous_speed_rpm(f_supply, poles)
    speed = float(speed_rpm)
    if not math.isfinite(speed) or speed <= 0 or speed > n_s:
        raise ValueError(f"speed_rpm must be in (0, n_s={n_s:g}] for a motoring induction machine")
    return (n_s - speed) / n_s


def load_mcsa_csv(csv_path, healthy_col="i_healthy_a", broken_col="i_broken_a",
                  time_col="t_s", speed_col="speed_rpm"):
    """Read the CSV. Returns dict with t, fs, healthy, broken, speed (or None)."""
    with open(csv_path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        names = [name.strip() for name in (reader.fieldnames or [])]
        for col in (time_col, healthy_col, broken_col):
            if col not in names:
                raise ValueError(f"missing column {col!r}; found {names}")
        has_speed = bool(speed_col) and speed_col in names
        cols = {time_col: [], healthy_col: [], broken_col: []}
        if has_speed:
            cols[speed_col] = []
        for row in reader:
            row = {k.strip(): v for k, v in row.items() if k is not None}
            for col in cols:
                cols[col].append(float(row[col]))
    t = np.asarray(cols[time_col], float)
    healthy = np.asarray(cols[healthy_col], float)
    broken = np.asarray(cols[broken_col], float)
    speed = np.asarray(cols[speed_col], float) if has_speed else None
    if len(t) < 64:
        raise ValueError("need at least 64 samples")
    for arr in (t, healthy, broken) + ((speed,) if has_speed else ()):
        if not np.all(np.isfinite(arr)):
            raise ValueError("CSV contains non-finite values")
    dt = np.diff(t)
    if np.any(dt <= 0):
        raise ValueError(f"{time_col} must be strictly increasing")
    fs = 1.0 / float(np.median(dt))
    return {"t": t, "fs": fs, "healthy": healthy, "broken": broken, "speed": speed}


def window_values(n, window="hann"):
    """Symmetric Hann / Hamming / rectangular window (numpy.hanning convention)."""
    window = str(window).lower()
    if window not in WINDOWS:
        raise ValueError(f"window must be one of {WINDOWS}")
    if window == "rect":
        return np.ones(n)
    k = np.arange(n)
    if window == "hann":
        return 0.5 - 0.5 * np.cos(2.0 * np.pi * k / (n - 1))
    return 0.54 - 0.46 * np.cos(2.0 * np.pi * k / (n - 1))


def amplitude_spectrum(x, fs, window="hann"):
    """Single-sided peak-amplitude spectrum (mean removed, coherent-gain corrected)."""
    x = np.asarray(x, float)
    x = x - np.mean(x)
    w = window_values(len(x), window)
    spec = np.abs(np.fft.rfft(x * w)) * 2.0 / np.sum(w)
    spec[0] *= 0.5
    if len(x) % 2 == 0:
        spec[-1] *= 0.5
    freqs = np.fft.rfftfreq(len(x), 1.0 / fs)
    return freqs, spec


def to_db(amp, ref):
    return 20.0 * np.log10(np.maximum(amp, _FLOOR) / max(ref, _FLOOR))


def peak_near(freqs, amp, f0, tol_hz):
    """Largest bin within [f0 - tol, f0 + tol]; returns (f_peak, amp_peak, index)."""
    mask = np.abs(freqs - f0) <= tol_hz + 1e-12
    if not np.any(mask):
        raise ValueError(f"no FFT bin within {tol_hz} Hz of {f0:.3f} Hz")
    idx = np.flatnonzero(mask)
    j = idx[int(np.argmax(amp[idx]))]
    return float(freqs[j]), float(amp[j]), int(j)


def sideband_table(spectra, slip, f_supply, k_max, tol_hz, threshold_db):
    """Rows for each record, order k and side, with dB relative to that record's fundamental."""
    rows = []
    fundamentals = {}
    for name, (freqs, amp) in spectra.items():
        f1, a1, _ = peak_near(freqs, amp, f_supply, max(tol_hz, 0.5))
        fundamentals[name] = {"f_hz": f1, "amp_a": a1}
    for name, (freqs, amp) in spectra.items():
        a1 = fundamentals[name]["amp_a"]
        for k in range(1, k_max + 1):
            for side, sign in (("lower", -1.0), ("upper", 1.0)):
                f_exp = (1.0 + sign * 2.0 * k * slip) * f_supply
                f_pk, a_pk, _ = peak_near(freqs, amp, f_exp, tol_hz)
                rows.append({
                    "record": name, "k": k, "side": side,
                    "f_expected_hz": f_exp, "f_peak_hz": f_pk,
                    "amp_a": a_pk, "db_rel_fundamental": float(to_db(a_pk, a1)),
                })
    # healthy-to-broken rise for the same (k, side)
    lookup = {(r["record"], r["k"], r["side"]): r["db_rel_fundamental"] for r in rows}
    for r in rows:
        if "healthy" in lookup_records(rows) and "broken" in lookup_records(rows):
            r["rise_db"] = lookup[("broken", r["k"], r["side"])] - lookup[("healthy", r["k"], r["side"])]
        else:
            r["rise_db"] = float("nan")
        r["above_threshold"] = r["db_rel_fundamental"] >= threshold_db
    return rows, fundamentals


def lookup_records(rows):
    return {r["record"] for r in rows}


TABLE_COLUMNS = ("record", "k", "side", "f_expected_hz", "f_peak_hz", "amp_a",
                 "db_rel_fundamental", "rise_db", "above_threshold")


def write_table(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(",".join(TABLE_COLUMNS) + "\n")
        for r in rows:
            handle.write(
                f"{r['record']},{r['k']},{r['side']},{r['f_expected_hz']:.4f},{r['f_peak_hz']:.4f},"
                f"{r['amp_a']:.6f},{r['db_rel_fundamental']:.3f},{r['rise_db']:.3f},"
                f"{int(bool(r['above_threshold']))}\n"
            )
    return path


def format_summary(result):
    lines = [
        (f"fs={result['fs']:.1f} Hz n={result['n']} window={result['window']} "
         f"f={result['f_supply']:g} Hz poles={result['poles']} n_s={result['sync_rpm']:.1f} rpm"),
        (f"speed={result['speed_rpm']:.2f} rpm ({result['speed_source']}) "
         f"slip={result['slip']:.5f} 2sf={2.0 * result['slip'] * result['f_supply']:.3f} Hz"),
    ]
    for name, fund in result["fundamental"].items():
        lines.append(f"{name}: fundamental {fund['f_hz']:.2f} Hz, {fund['amp_a']:.4f} A (0 dB)")
    lines.append("record,k,side,f_expected_hz,f_peak_hz,db_rel_fundamental,rise_db")
    for r in result["table"]:
        lines.append(
            f"{r['record']},{r['k']},{r['side']},{r['f_expected_hz']:.3f},{r['f_peak_hz']:.3f},"
            f"{r['db_rel_fundamental']:.2f},{r['rise_db']:.2f}"
        )
    for name, feat in result["features"].items():
        lines.append(
            f"{name} features: k1_lower={feat['k1_lower_db']:.2f} dB k1_upper={feat['k1_upper_db']:.2f} dB "
            f"k1_mean={feat['k1_mean_db']:.2f} dB upper-lower={feat['k1_upper_minus_lower_db']:.2f} dB"
        )
    return "\n".join(lines)


def _features(rows):
    feats = {}
    for r in rows:
        if r["k"] != 1:
            continue
        feats.setdefault(r["record"], {})[f"k1_{r['side']}_db"] = r["db_rel_fundamental"]
    for feat in feats.values():
        lo = feat.get("k1_lower_db", float("nan"))
        up = feat.get("k1_upper_db", float("nan"))
        feat["k1_mean_db"] = 0.5 * (lo + up)
        feat["k1_upper_minus_lower_db"] = up - lo
    return feats


def _plot(result, output_png, show, span_hz):
    import matplotlib

    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f = result["f_supply"]
    s = result["slip"]
    fig, axes = plt.subplots(2, 1, figsize=(10, 7.5))
    t = result["t"]
    n_show = min(len(t), int(round(0.2 * result["fs"])))
    colors = {"healthy": "#1f77b4", "broken": "#d62728"}
    for name in result["spectra"]:
        axes[0].plot(t[:n_show], result["signals"][name][:n_show], lw=0.8,
                     color=colors.get(name), label=name)
    axes[0].set(xlabel="t (s)", ylabel="stator current (A)",
                title=f"Stator current, first {t[n_show - 1] - t[0]:.2f} s")
    axes[0].legend(loc="upper right")
    for name, (freqs, amp) in result["spectra"].items():
        db = to_db(amp, result["fundamental"][name]["amp_a"])
        axes[1].plot(freqs, db, lw=0.9, color=colors.get(name), label=name)
    for k in range(1, result["k_max"] + 1):
        for sign in (-1.0, 1.0):
            fx = (1.0 + sign * 2.0 * k * s) * f
            axes[1].axvline(fx, color="gray", ls="--", lw=0.7)
            axes[1].text(fx, -3.0 - 6.0 * (k - 1), f"(1{'+' if sign > 0 else '-'}{2 * k}s)f",
                         ha="center", va="top", fontsize=8, color="dimgray")
    for r in result["table"]:
        axes[1].plot(r["f_peak_hz"], r["db_rel_fundamental"], "o", ms=5,
                     mfc="none", color=colors.get(r["record"]))
    axes[1].axvline(f, color="black", ls=":", lw=0.7)
    axes[1].set(xlim=(f - span_hz, f + span_hz), ylim=(-90, 5),
                xlabel="frequency (Hz)", ylabel="dB relative to fundamental",
                title=f"MCSA spectrum, slip s={s:.4f}, window={result['window']}")
    axes[1].legend(loc="lower right")
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    if output_png:
        Path(output_png).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_png, dpi=120)
    if show:
        plt.show()
    plt.close(fig)


def mcsa_sideband_spectrum(csv_path, f_supply=50.0, poles=4, speed_rpm=None, slip=None,
                           healthy_col="i_healthy_a", broken_col="i_broken_a",
                           time_col="t_s", speed_col="speed_rpm", window="hann",
                           k_max=2, search_tol_hz=0.6, threshold_db=-50.0,
                           span_hz=12.0, output_csv=None, output_png=None, show=False):
    """Analyse healthy and broken-bar stator currents from one CSV.

    Slip precedence: ``slip`` > ``speed_rpm`` > median of the ``speed_col`` column.
    Returns a dict with slip, spectra, sideband table rows, features and a summary string.
    """
    window = str(window).lower()
    if window not in WINDOWS:
        raise ValueError(f"window must be one of {WINDOWS}")
    k_max = int(k_max)
    if k_max < 1:
        raise ValueError("k_max must be >= 1")
    if not search_tol_hz > 0:
        raise ValueError("search_tol_hz must be positive")
    data = load_mcsa_csv(csv_path, healthy_col, broken_col, time_col, speed_col)
    n_s = synchronous_speed_rpm(f_supply, poles)
    if slip is not None:
        s = float(slip)
        speed = n_s * (1.0 - s)
        source = "slip"
    elif speed_rpm is not None:
        speed = float(speed_rpm)
        s = slip_from_speed(speed, f_supply, poles)
        source = "speed_rpm"
    elif data["speed"] is not None:
        speed = float(np.median(data["speed"]))
        s = slip_from_speed(speed, f_supply, poles)
        source = f"median {speed_col}"
    else:
        raise ValueError(f"no slip given and no {speed_col!r} column; pass slip or speed_rpm")
    if not (0.0 < s < 0.5 / k_max):
        raise ValueError("slip must satisfy 0 < s < 0.5/k_max so the lower sidebands stay positive")
    if 2.0 * s * f_supply <= search_tol_hz:
        raise ValueError("search_tol_hz must be smaller than the sideband spacing 2*s*f")
    fs = data["fs"]
    if (1.0 + 2.0 * k_max * s) * f_supply + search_tol_hz >= fs / 2.0:
        raise ValueError("sampling rate too low for the requested sidebands")

    spectra = {
        "healthy": amplitude_spectrum(data["healthy"], fs, window),
        "broken": amplitude_spectrum(data["broken"], fs, window),
    }
    rows, fundamentals = sideband_table(spectra, s, float(f_supply), k_max,
                                        float(search_tol_hz), float(threshold_db))
    result = {
        "fs": fs, "n": len(data["t"]), "t": data["t"], "window": window,
        "f_supply": float(f_supply), "poles": int(poles), "sync_rpm": n_s,
        "speed_rpm": speed, "speed_source": source, "slip": s,
        "k_max": k_max, "search_tol_hz": float(search_tol_hz),
        "spectra": spectra, "fundamental": fundamentals, "table": rows,
        "features": _features(rows),
        "signals": {"healthy": data["healthy"], "broken": data["broken"]},
    }
    result["summary"] = format_summary(result)
    if output_csv:
        write_table(output_csv, rows)
    if output_png or show:
        _plot(result, output_png, show, float(span_hz))
    return result
