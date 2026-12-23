"""Early-cycle dQ(V) curves and variance features for lithium-ion cycle-life analysis.

For each cell, discharge capacity Q(V) of an early cycle (default 10) and a later
early cycle (default 100) is interpolated onto one voltage grid. Then

    dQ(V) = Q_late(V) - Q_early(V)

and summary statistics of dQ(V) (variance, minimum, mean, skewness, kurtosis) are
computed. When a cycle_life column is present, log10(var(dQ)) is regressed on
log10(cycle_life) as in Severson et al., Nature Energy 4, 383-391 (2019).
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

REQUIRED = ["cell_id", "cycle", "voltage_v", "discharge_capacity_ah"]
FEATURE_NAMES = ["var_dq", "min_dq", "mean_dq", "skew_dq", "kurt_dq",
                 "log10_var_dq", "log10_abs_min_dq"]


def load_dqv_csv(path):
    """Read the long-format CSV. Returns dict with arrays and optional cycle_life."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.DictReader(f)
        names = rd.fieldnames or []
        missing = [c for c in REQUIRED if c not in names]
        if missing:
            raise ValueError("CSV missing columns: " + ",".join(missing))
        has_life = "cycle_life" in names
        cells, cyc, volt, cap, life = [], [], [], [], []
        for r in rd:
            cells.append(str(r["cell_id"]).strip())
            cyc.append(float(r["cycle"]))
            volt.append(float(r["voltage_v"]))
            cap.append(float(r["discharge_capacity_ah"]))
            if has_life:
                life.append(float(r["cycle_life"]) if str(r["cycle_life"]).strip() else np.nan)
    if not cells:
        raise ValueError("empty file")
    volt = np.asarray(volt)
    cap = np.asarray(cap)
    cyc = np.asarray(cyc)
    if not (np.all(np.isfinite(volt)) and np.all(np.isfinite(cap)) and np.all(np.isfinite(cyc))):
        raise ValueError("non-finite value in file")
    if np.any(cap < 0):
        raise ValueError("discharge_capacity_ah must be >= 0")
    out = {"cell_id": np.asarray(cells), "cycle": cyc.astype(int), "voltage_v": volt,
           "capacity_ah": cap, "cycle_life": None}
    if has_life:
        out["cycle_life"] = np.asarray(life)
    return out


def _qv_curve(v, q):
    """Sort by voltage ascending and average duplicate voltages."""
    order = np.argsort(v, kind="stable")
    v, q = v[order], q[order]
    uv, inv = np.unique(v, return_inverse=True)
    uq = np.zeros_like(uv)
    cnt = np.zeros_like(uv)
    np.add.at(uq, inv, q)
    np.add.at(cnt, inv, 1.0)
    return uv, uq / cnt


def _moments(dq):
    """Population moments, matching MATLAB var(x,1), skewness(x,1), kurtosis(x,1)."""
    m = float(np.mean(dq))
    c = dq - m
    m2 = float(np.mean(c ** 2))
    if m2 <= 0:
        return {"var_dq": 0.0, "skew_dq": np.nan, "kurt_dq": np.nan}
    m3 = float(np.mean(c ** 3))
    m4 = float(np.mean(c ** 4))
    return {"var_dq": m2, "skew_dq": m3 / m2 ** 1.5, "kurt_dq": m4 / m2 ** 2}


def dqv_features_from_curves(v_early, q_early, v_late, q_late, cycle_early=10, cycle_late=100,
                             n_grid=1000, v_min=None, v_max=None):
    """Interpolate two Q(V) discharge curves on one grid and summarise dQ(V)."""
    ve, qe = _qv_curve(np.asarray(v_early, float), np.asarray(q_early, float))
    vl, ql = _qv_curve(np.asarray(v_late, float), np.asarray(q_late, float))
    if len(ve) < 2 or len(vl) < 2:
        raise ValueError("each cycle needs at least 2 distinct voltage samples")
    lo = max(ve[0], vl[0])
    hi = min(ve[-1], vl[-1])
    if v_min is not None:
        lo = max(lo, float(v_min))
    if v_max is not None:
        hi = min(hi, float(v_max))
    if not hi > lo:
        raise ValueError("cycles %d and %d have no overlapping voltage window" % (cycle_early, cycle_late))
    if n_grid < 10:
        raise ValueError("n_grid must be >= 10")
    grid = np.linspace(lo, hi, int(n_grid))
    q_e = np.interp(grid, ve, qe)
    q_l = np.interp(grid, vl, ql)
    dq = q_l - q_e
    mom = _moments(dq)
    mn = float(np.min(dq))
    feat = {
        "v_low": float(lo), "v_high": float(hi),
        "var_dq": mom["var_dq"],
        "min_dq": mn,
        "mean_dq": float(np.mean(dq)),
        "skew_dq": mom["skew_dq"],
        "kurt_dq": mom["kurt_dq"],
        "log10_var_dq": float(np.log10(mom["var_dq"])) if mom["var_dq"] > 0 else np.nan,
        "log10_abs_min_dq": float(np.log10(abs(mn))) if mn != 0 else np.nan,
        "q_early_end_ah": float(q_e[0]),
        "q_late_end_ah": float(q_l[0]),
    }
    return grid, q_e, q_l, dq, feat


def _fit_loglog(x_log, y_log):
    ok = np.isfinite(x_log) & np.isfinite(y_log)
    if ok.sum() < 3:
        return None
    b, a = np.polyfit(x_log[ok], y_log[ok], 1)
    pred = a + b * x_log[ok]
    ss_res = float(np.sum((y_log[ok] - pred) ** 2))
    ss_tot = float(np.sum((y_log[ok] - np.mean(y_log[ok])) ** 2))
    r = float(np.corrcoef(x_log[ok], y_log[ok])[0, 1])
    return {"intercept": float(a), "slope": float(b), "pearson_r": r,
            "r2": 1 - ss_res / ss_tot if ss_tot > 0 else np.nan, "n": int(ok.sum())}


def battery_dqv_feature_extract(csv_path, cycle_early=10, cycle_late=100, n_grid=1000,
                                v_min=None, v_max=None, output_dir=None, make_plot=True):
    """Compute dQ(V) curves and features for every cell in csv_path."""
    if int(cycle_early) == int(cycle_late):
        raise ValueError("cycle_early and cycle_late must differ")
    d = load_dqv_csv(csv_path)
    ids = list(dict.fromkeys(d["cell_id"].tolist()))
    rows, curves = [], {}
    grid_ref = None
    for cid in ids:
        mc = d["cell_id"] == cid
        me = mc & (d["cycle"] == int(cycle_early))
        ml = mc & (d["cycle"] == int(cycle_late))
        if me.sum() == 0 or ml.sum() == 0:
            raise ValueError(f"{cid}: missing cycle {cycle_early if me.sum() == 0 else cycle_late}")
        grid, qe, ql, dq, feat = dqv_features_from_curves(
            d["voltage_v"][me], d["capacity_ah"][me], d["voltage_v"][ml], d["capacity_ah"][ml],
            cycle_early, cycle_late, n_grid, v_min, v_max)
        life = np.nan
        if d["cycle_life"] is not None:
            vals = np.unique(d["cycle_life"][mc][np.isfinite(d["cycle_life"][mc])])
            if len(vals) > 1:
                raise ValueError(f"{cid}: cycle_life is not constant")
            if len(vals) == 1:
                life = float(vals[0])
        row = {"cell_id": cid, "cycle_life": life}
        row.update(feat)
        rows.append(row)
        curves[cid] = (grid, qe, ql, dq)
    fit = None
    if d["cycle_life"] is not None:
        life = np.array([r["cycle_life"] for r in rows])
        lv = np.array([r["log10_var_dq"] for r in rows])
        lm = np.array([r["log10_abs_min_dq"] for r in rows])
        with np.errstate(invalid="ignore", divide="ignore"):
            ll = np.where(life > 0, np.log10(life), np.nan)
        fit = {"var": _fit_loglog(lv, ll), "min": _fit_loglog(lm, ll)}
    result = {"rows": rows, "curves": curves, "fit": fit, "cycle_early": int(cycle_early),
              "cycle_late": int(cycle_late), "files": []}
    if output_dir is not None:
        result["files"] = _write_outputs(result, Path(output_dir), make_plot)
    return result


def _fmt(x):
    if isinstance(x, str):
        return x
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "NaN"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    return f"{float(x):.6g}"


def _write_outputs(res, out, make_plot):
    out.mkdir(parents=True, exist_ok=True)
    files = []
    cols = ["cell_id", "cycle_life", "v_low", "v_high", "var_dq", "min_dq", "mean_dq", "skew_dq",
            "kurt_dq", "log10_var_dq", "log10_abs_min_dq", "q_early_end_ah", "q_late_end_ah"]
    p = out / "dqv_features.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in res["rows"]:
            w.writerow([_fmt(r[c]) if c != "cell_id" else r[c] for c in cols])
    files.append(p.name)
    p = out / "dqv_curves.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cell_id", "voltage_v", "q_early_ah", "q_late_ah", "delta_q_ah"])
        for cid, (g, qe, ql, dq) in res["curves"].items():
            for i in range(len(g)):
                w.writerow([cid, f"{g[i]:.6g}", f"{qe[i]:.6g}", f"{ql[i]:.6g}", f"{dq[i]:.6g}"])
    files.append(p.name)
    if res["fit"] is not None:
        p = out / "dqv_life_fit.csv"
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["feature", "n", "intercept", "slope", "pearson_r", "r2"])
            for key, name in (("var", "log10_var_dq"), ("min", "log10_abs_min_dq")):
                ft = res["fit"][key]
                if ft is None:
                    w.writerow([name, 0, "NaN", "NaN", "NaN", "NaN"])
                else:
                    w.writerow([name, ft["n"], _fmt(ft["intercept"]), _fmt(ft["slope"]),
                                _fmt(ft["pearson_r"]), _fmt(ft["r2"])])
        files.append(p.name)
    if make_plot:
        p = out / "dqv_features.png"
        _plot(res, p)
        files.append(p.name)
    return files


def _plot(res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = res["rows"]
    life = np.array([r["cycle_life"] for r in rows], float)
    has_life = np.all(np.isfinite(life))
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.4))
    cmap = plt.get_cmap("viridis")
    if has_life:
        norm = plt.Normalize(life.min(), life.max())
        colors = [cmap(norm(v)) for v in life]
    else:
        colors = [cmap(i / max(1, len(rows) - 1)) for i in range(len(rows))]
    for (cid, (g, qe, ql, dq)), c in zip(res["curves"].items(), colors):
        ax[0].plot(g, dq * 1000, color=c, lw=1.2)
    ax[0].axhline(0, color="k", lw=0.6)
    ax[0].set_xlabel("voltage (V)")
    ax[0].set_ylabel(f"dQ = Q{res['cycle_late']} - Q{res['cycle_early']} (mAh)")
    ax[0].set_title("dQ(V) curves" + (" (color = cycle life)" if has_life else ""))
    if has_life:
        sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
        fig.colorbar(sm, ax=ax[0], label="cycle life")
    for k, (col, label) in enumerate((("log10_var_dq", "log10 var(dQ(V))"),
                                     ("log10_abs_min_dq", "log10 |min dQ(V)|")), start=1):
        x = np.array([r[col] for r in rows], float)
        if has_life:
            y = np.log10(life)
            ax[k].scatter(x, y, c=colors, edgecolor="k", s=36)
            ft = res["fit"]["var" if k == 1 else "min"] if res["fit"] else None
            if ft is not None:
                xs = np.linspace(np.nanmin(x), np.nanmax(x), 50)
                ax[k].plot(xs, ft["intercept"] + ft["slope"] * xs, "r--",
                           label=f"slope {ft['slope']:.3f}, r = {ft['pearson_r']:.3f}")
                ax[k].legend(loc="best", fontsize=8)
            ax[k].set_ylabel("log10 cycle life")
        else:
            ax[k].bar(range(len(rows)), x)
            ax[k].set_ylabel(label)
        ax[k].set_xlabel(label)
        ax[k].set_title(label + " vs cycle life")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def format_summary(res):
    lines = [f"cells={len(res['rows'])} cycles={res['cycle_early']}->{res['cycle_late']}"]
    for r in res["rows"]:
        lines.append(f"{r['cell_id']}: life={_fmt(r['cycle_life'])} var={r['var_dq']:.4e} "
                     f"min={r['min_dq']:.4e} log10var={r['log10_var_dq']:.4f}")
    if res["fit"]:
        for key in ("var", "min"):
            ft = res["fit"][key]
            if ft:
                lines.append(f"fit log10(life) ~ log10({key}): slope={ft['slope']:.4f} "
                             f"r={ft['pearson_r']:.4f} R2={ft['r2']:.4f} n={ft['n']}")
    return "\n".join(lines)
