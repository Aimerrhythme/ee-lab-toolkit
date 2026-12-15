"""Load-type / power-factor EDA for a steel-plant style 15-min CSV (numpy only; matplotlib for the figure)."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

LOAD_ORDER = ("Light_Load", "Medium_Load", "Maximum_Load")
WEEK_ORDER = ("Weekday", "Weekend")
COLS = {
    "usage": "Usage_kWh",
    "q_lag": "Lagging_Current_Reactive_Power_kVarh",
    "q_lead": "Leading_Current_Reactive_Power_kVarh",
    "pf_lag": "Lagging_Current_Power_Factor",
    "pf_lead": "Leading_Current_Power_Factor",
    "week": "WeekStatus",
    "load": "Load_Type",
}


def load_steel_csv(path):
    """Read the CSV (lines starting with # are skipped) into a dict of columns."""
    with open(path, newline="", encoding="utf-8") as fh:
        lines = [ln for ln in fh if ln.strip() and not ln.startswith("#")]
    rd = list(csv.reader(lines))
    head, body = rd[0], rd[1:]
    idx = {k: head.index(v) for k, v in COLS.items()}
    out = {}
    for k in ("usage", "q_lag", "q_lead", "pf_lag", "pf_lead"):
        out[k] = np.array([float(r[idx[k]]) for r in body])
    for k in ("week", "load"):
        out[k] = np.array([r[idx[k]] for r in body])
    return out


def steel_power_factor_eda(csv_path, pf_threshold=0.90, output_csv=None, output_png=None, show=False):
    """Group by Load_Type x WeekStatus and summarise active power and power factor.

    pf_calc = P / hypot(P, Q_lag - Q_lead), with P = Usage_kWh per 15 min and Q in kVarh.
    Returns a dict: n_rows, table (list of dicts), pf_calc, max_abs_pf_diff, low_pf_frac, data.
    """
    d = load_steel_csv(csv_path)
    p = d["usage"]
    q = d["q_lag"] - d["q_lead"]
    pf = p / np.hypot(p, q)
    pf_given = np.where(d["q_lag"] >= d["q_lead"], d["pf_lag"], d["pf_lead"]) / 100.0
    n = len(p)
    table = []
    for lt in LOAD_ORDER:
        for wk in WEEK_ORDER:
            m = (d["load"] == lt) & (d["week"] == wk)
            if not m.any():
                continue
            q1, med, q3 = np.percentile(pf[m], [25, 50, 75])
            table.append(
                dict(
                    load_type=lt, week_status=wk, n=int(m.sum()), share=float(m.sum()) / n,
                    mean_kwh=float(p[m].mean()), mean_kvarh=float(q[m].mean()),
                    pf_min=float(pf[m].min()), pf_q1=float(q1), pf_median=float(med), pf_q3=float(q3),
                    low_pf_frac=float((pf[m] < pf_threshold).mean()),
                )
            )
    res = dict(
        n_rows=n, table=table, pf_calc=pf, pf_given=pf_given,
        max_abs_pf_diff=float(np.abs(pf - pf_given).max()),
        low_pf_frac=float((pf < pf_threshold).mean()), pf_threshold=pf_threshold, data=d,
    )
    if output_csv:
        Path(output_csv).parent.mkdir(parents=True, exist_ok=True)
        with open(output_csv, "w", encoding="utf-8", newline="") as fh:
            fh.write("load_type,week_status,n,share,mean_kwh,mean_kvarh,pf_min,pf_q1,pf_median,pf_q3,low_pf_frac\n")
            for r in table:
                fh.write(
                    "%s,%s,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f\n"
                    % (r["load_type"], r["week_status"], r["n"], r["share"], r["mean_kwh"], r["mean_kvarh"],
                       r["pf_min"], r["pf_q1"], r["pf_median"], r["pf_q3"], r["low_pf_frac"])
                )
    if output_png or show:
        _plot(res, q, output_png, show)
    return res


def format_summary(res):
    lines = ["rows=%d  max|pf_calc-pf_given|=%.4f  pf<%.2f: %.1f%%"
             % (res["n_rows"], res["max_abs_pf_diff"], res["pf_threshold"], 100 * res["low_pf_frac"])]
    for r in res["table"]:
        lines.append(
            "%-13s %-8s n=%4d mean_kWh=%7.2f mean_kvarh=%7.2f pf_q1=%.3f pf_med=%.3f pf_q3=%.3f low_pf=%5.1f%%"
            % (r["load_type"], r["week_status"], r["n"], r["mean_kwh"], r["mean_kvarh"],
               r["pf_q1"], r["pf_median"], r["pf_q3"], 100 * r["low_pf_frac"])
        )
    return "\n".join(lines)


def _plot(res, q, output_png, show):
    import matplotlib.pyplot as plt

    d, pf = res["data"], res["pf_calc"]
    colors = ["tab:blue", "tab:orange", "tab:red"]
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    for lt, c in zip(LOAD_ORDER, colors):
        m = d["load"] == lt
        ax[0].scatter(d["usage"][m], q[m], s=6, c=c, label=lt)
    ax[0].set_xlabel("Active energy per 15 min (kWh)")
    ax[0].set_ylabel("Net reactive (lag - lead, kVarh)")
    ax[0].legend()
    ax[0].set_title("P vs Q by load type")
    boxes = [pf[d["load"] == lt] for lt in LOAD_ORDER]
    ax[1].boxplot(boxes, tick_labels=[s.replace("_Load", "") for s in LOAD_ORDER])
    ax[1].axhline(res["pf_threshold"], color="gray", ls="--", lw=1)
    ax[1].set_ylabel("Power factor")
    ax[1].set_title("Power factor by load type")
    fig.tight_layout()
    if output_png:
        Path(output_png).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_png, dpi=120)
    if show:
        plt.show()
    plt.close(fig)
