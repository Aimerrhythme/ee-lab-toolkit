"""Core-loss Steinmetz equation fit by log-domain least squares."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

REQUIRED = ("f_hz", "b_pk_t", "p_v_w_m3")


def load_core_loss(csv_path):
    """Read a core-loss CSV with columns f_hz, b_pk_t, p_v_w_m3 (all > 0)."""
    path = Path(csv_path)
    if not path.is_file():
        raise ValueError(f"CSV not found: {path}")
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header")
        names = [c.strip() for c in reader.fieldnames]
        missing = [c for c in REQUIRED if c not in names]
        if missing:
            raise ValueError("missing columns: " + ", ".join(missing))
        cols = {c: [] for c in REQUIRED}
        for i, raw in enumerate(reader):
            row = {(k.strip() if k else k): v for k, v in raw.items()}
            for c in REQUIRED:
                val = row.get(c)
                if val is None or str(val).strip() == "":
                    raise ValueError(f"empty value in column {c} at data row {i + 1}")
                try:
                    x = float(val)
                except ValueError as exc:
                    raise ValueError(f"non-numeric value in column {c} at data row {i + 1}") from exc
                if not np.isfinite(x) or x <= 0:
                    raise ValueError(f"column {c} must be positive and finite at data row {i + 1}")
                cols[c].append(x)
    n = len(cols["f_hz"])
    if n < 4:
        raise ValueError("need at least 4 rows to fit 3 Steinmetz parameters")
    return {c: np.asarray(v, dtype=float) for c, v in cols.items()}


def fit_steinmetz(f_hz, b_pk_t, p_v):
    """Least squares of ln(P) = ln(k) + alpha*ln(f) + beta*ln(B)."""
    f_hz = np.asarray(f_hz, dtype=float)
    b_pk_t = np.asarray(b_pk_t, dtype=float)
    p_v = np.asarray(p_v, dtype=float)
    X = np.column_stack([np.ones_like(f_hz), np.log(f_hz), np.log(b_pk_t)])
    if np.linalg.matrix_rank(X) < 3:
        raise ValueError("frequency and flux density must each take at least two distinct values")
    coef, *_ = np.linalg.lstsq(X, np.log(p_v), rcond=None)
    return {"k": float(np.exp(coef[0])), "alpha": float(coef[1]), "beta": float(coef[2])}


def steinmetz_predict(params, f_hz, b_pk_t):
    f_hz = np.asarray(f_hz, dtype=float)
    b_pk_t = np.asarray(b_pk_t, dtype=float)
    return params["k"] * f_hz ** params["alpha"] * b_pk_t ** params["beta"]


def error_metrics(p_meas, p_pred):
    p_meas = np.asarray(p_meas, dtype=float)
    p_pred = np.asarray(p_pred, dtype=float)
    rel = (p_pred - p_meas) / p_meas
    log_meas = np.log(p_meas)
    ss_res = float(np.sum((np.log(p_pred) - log_meas) ** 2))
    ss_tot = float(np.sum((log_meas - log_meas.mean()) ** 2))
    return {
        "rel_error": rel,
        "mape_pct": float(np.mean(np.abs(rel)) * 100.0),
        "median_ape_pct": float(np.median(np.abs(rel)) * 100.0),
        "max_ape_pct": float(np.max(np.abs(rel)) * 100.0),
        "rmse_log": float(np.sqrt(np.mean((np.log(p_pred) - log_meas) ** 2))),
        "r2_log": float(1.0 - ss_res / ss_tot) if ss_tot > 0 else float("nan"),
        "mean_rel_pct": float(np.mean(rel) * 100.0),
    }


def _write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def _plot(out, data, p_pred, rel, params, freqs):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f_hz, b, p = data["f_hz"], data["b_pk_t"], data["p_v_w_m3"]
    fig, ax = plt.subplots(figsize=(7.2, 5.0))
    cmap = plt.get_cmap("viridis")
    b_line = np.logspace(np.log10(b.min()), np.log10(b.max()), 60)
    for i, fr in enumerate(freqs):
        color = cmap(i / max(len(freqs) - 1, 1))
        m = f_hz == fr
        ax.loglog(b[m], p[m], "o", color=color, ms=5, label=f"{fr / 1e3:g} kHz measured")
        ax.loglog(b_line, steinmetz_predict(params, fr, b_line), "-", color=color, lw=1.2)
    ax.set_xlabel("Peak flux density B (T)")
    ax.set_ylabel("Core loss density P_v (W/m^3)")
    ax.set_title(
        f"Steinmetz fit: k={params['k']:.4g}, alpha={params['alpha']:.3f}, beta={params['beta']:.3f}"
    )
    ax.grid(True, which="both", ls=":", alpha=0.6)
    ax.legend(fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(out / "steinmetz_fit.png", dpi=120)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2))
    rel_pct = rel * 100.0
    axes[0].hist(rel_pct, bins=min(15, max(5, len(rel_pct) // 3)), color="#4C72B0", edgecolor="white")
    axes[0].axvline(0.0, color="k", lw=1)
    axes[0].set_xlabel("Relative error (P_fit - P_meas) / P_meas (%)")
    axes[0].set_ylabel("Count")
    axes[0].set_title("Relative error distribution")
    for i, fr in enumerate(freqs):
        m = f_hz == fr
        axes[1].scatter(b[m], rel_pct[m], s=22, color=cmap(i / max(len(freqs) - 1, 1)), label=f"{fr / 1e3:g} kHz")
    axes[1].axhline(0.0, color="k", lw=1)
    axes[1].set_xscale("log")
    axes[1].set_xlabel("Peak flux density B (T)")
    axes[1].set_ylabel("Relative error (%)")
    axes[1].set_title("Relative error vs flux density")
    axes[1].legend(fontsize=7)
    axes[1].grid(True, ls=":", alpha=0.6)
    fig.tight_layout()
    fig.savefig(out / "steinmetz_error.png", dpi=120)
    plt.close(fig)


def magnet_steinmetz_baseline(csv_path, output_dir=None):
    """Fit P_v = k * f^alpha * B^beta and report relative errors.

    Returns a dict with params, metrics, predictions and (if written) files.
    """
    data = load_core_loss(csv_path)
    params = fit_steinmetz(data["f_hz"], data["b_pk_t"], data["p_v_w_m3"])
    p_pred = steinmetz_predict(params, data["f_hz"], data["b_pk_t"])
    m = error_metrics(data["p_v_w_m3"], p_pred)
    rel = m.pop("rel_error")
    freqs = []
    for fr in data["f_hz"]:
        if fr not in freqs:
            freqs.append(float(fr))
    per_freq = []
    for fr in freqs:
        sel = data["f_hz"] == fr
        per_freq.append({
            "f_hz": fr,
            "n": int(sel.sum()),
            "mape_pct": float(np.mean(np.abs(rel[sel])) * 100.0),
            "mean_rel_pct": float(np.mean(rel[sel]) * 100.0),
        })
    res = {
        "n": int(len(rel)),
        "params": params,
        "metrics": m,
        "frequencies_hz": freqs,
        "per_frequency": per_freq,
        "p_pred": p_pred,
        "rel_error": rel,
        "files": [],
    }
    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        _write_csv(
            out / "steinmetz_params.csv",
            ["n", "k", "alpha", "beta", "r2_log", "rmse_log", "mape_pct", "median_ape_pct", "max_ape_pct", "mean_rel_pct"],
            [[res["n"], f"{params['k']:.8g}", f"{params['alpha']:.6f}", f"{params['beta']:.6f}",
              f"{m['r2_log']:.6f}", f"{m['rmse_log']:.6f}", f"{m['mape_pct']:.4f}",
              f"{m['median_ape_pct']:.4f}", f"{m['max_ape_pct']:.4f}", f"{m['mean_rel_pct']:.4f}"]],
        )
        _write_csv(
            out / "steinmetz_predictions.csv",
            ["index", "f_hz", "b_pk_t", "p_v_w_m3", "p_fit_w_m3", "rel_error"],
            [[i + 1, f"{data['f_hz'][i]:.10g}", f"{data['b_pk_t'][i]:.10g}", f"{data['p_v_w_m3'][i]:.10g}",
              f"{p_pred[i]:.8g}", f"{rel[i]:.6f}"] for i in range(res["n"])],
        )
        _write_csv(
            out / "steinmetz_per_frequency.csv",
            ["f_hz", "n", "mape_pct", "mean_rel_pct"],
            [[f"{r['f_hz']:.10g}", r["n"], f"{r['mape_pct']:.4f}", f"{r['mean_rel_pct']:.4f}"] for r in per_freq],
        )
        _plot(out, data, p_pred, rel, params, freqs)
        res["files"] = ["steinmetz_params.csv", "steinmetz_predictions.csv", "steinmetz_per_frequency.csv",
                        "steinmetz_fit.png", "steinmetz_error.png"]
    return res


def print_summary(res):
    p, m = res["params"], res["metrics"]
    print(f"rows={res['n']}  frequencies={','.join(f'{fr:g}' for fr in res['frequencies_hz'])}")
    print(f"k={p['k']:.6g}  alpha={p['alpha']:.4f}  beta={p['beta']:.4f}")
    print(f"r2_log={m['r2_log']:.4f}  rmse_log={m['rmse_log']:.4f}")
    print(f"MAPE={m['mape_pct']:.2f}%  median_APE={m['median_ape_pct']:.2f}%  max_APE={m['max_ape_pct']:.2f}%  mean_rel={m['mean_rel_pct']:.2f}%")
    print("  f_hz      n   MAPE%   mean_rel%")
    for r in res["per_frequency"]:
        print(f"  {r['f_hz']:<9g} {r['n']:>2d}  {r['mape_pct']:6.2f}  {r['mean_rel_pct']:9.2f}")
