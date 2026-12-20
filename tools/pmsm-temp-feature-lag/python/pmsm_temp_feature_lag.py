"""PMSM bench temperature: sliding-window and lag features, split by profile_id."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

REQUIRED = ("profile_id", "i_d", "i_q", "pm")
OPTIONAL_INSTANT = ("u_d", "u_q", "motor_speed", "torque", "coolant", "ambient", "stator_winding")


def load_bench(csv_path):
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
        rows = []
        for i, raw in enumerate(reader):
            row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in raw.items()}
            rec = {"_row": i}
            for c in names:
                if c == "":
                    continue
                val = row.get(c, "")
                if val == "":
                    raise ValueError(f"empty value in column {c} at data row {i}")
                try:
                    rec[c] = float(val)
                except ValueError as exc:
                    raise ValueError(f"non-numeric value in column {c} at data row {i}") from exc
            rows.append(rec)
    if not rows:
        raise ValueError("CSV has no data rows")
    return rows, names


def _segments(profile_ids):
    """Contiguous runs of the same profile_id. Returns list of (profile_id, start, end)."""
    segs = []
    start = 0
    n = len(profile_ids)
    for i in range(1, n + 1):
        if i == n or profile_ids[i] != profile_ids[start]:
            segs.append((profile_ids[start], start, i))
            start = i
    return segs


def _pearson(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.size < 2:
        return float("nan")
    xd = x - x.mean()
    yd = y - y.mean()
    den = np.sqrt(np.sum(xd * xd) * np.sum(yd * yd))
    if den == 0:
        return float("nan")
    return float(np.sum(xd * yd) / den)


def _check_positive_ints(values, name):
    vals = tuple(int(v) for v in values)
    if any(v < 1 for v in vals):
        raise ValueError(f"{name} must be positive integers")
    if len(set(vals)) != len(vals):
        raise ValueError(f"{name} must not contain duplicates")
    return vals


def build_features(rows, lags=(1, 5, 10), rolls=(5, 20), n_test_profiles=1, target="pm"):
    lags = _check_positive_ints(lags, "lags")
    rolls = _check_positive_ints(rolls, "rolls")
    n_test_profiles = int(n_test_profiles)
    if n_test_profiles < 1:
        raise ValueError("n_test_profiles must be >= 1")
    if target not in rows[0]:
        raise ValueError(f"target column not found: {target}")

    profile_ids = [r["profile_id"] for r in rows]
    segs = _segments(profile_ids)
    order = []
    for pid, _, _ in segs:
        if pid not in order:
            order.append(pid)
    if len(order) <= n_test_profiles:
        raise ValueError(
            f"need more than {n_test_profiles} distinct profile_id values to split by profile, got {len(order)}"
        )
    test_ids = set(order[-n_test_profiles:])

    history = max(max(lags), max(rolls) - 1)
    present_opt = [c for c in OPTIONAL_INSTANT if c in rows[0]]
    has_time = "t_s" in rows[0]

    feature_names = ["i_d", "i_q", "i_s", "i_s2", "u_s"] if ("u_d" in rows[0] and "u_q" in rows[0]) else ["i_d", "i_q", "i_s", "i_s2"]
    for c in present_opt:
        if c not in ("u_d", "u_q"):
            feature_names.append(c)
    if "u_d" in rows[0] and "u_q" in rows[0]:
        # keep voltages next to u_s for readability: already inserted u_s; add raw u_d/u_q before speeds
        feature_names = feature_names[:4] + ["u_d", "u_q", "u_s"] + [c for c in feature_names[5:]]
    for w in rolls:
        feature_names.append(f"i_s2_roll_{w}")
    for k in lags:
        feature_names.append(f"i_s2_lag_{k}")
        feature_names.append(f"i_s_lag_{k}")

    out_rows = []
    dropped = 0
    seg_stats = []
    for seg_i, (pid, a, b) in enumerate(segs):
        block = rows[a:b]
        n = len(block)
        id_ = np.array([r["i_d"] for r in block])
        iq = np.array([r["i_q"] for r in block])
        i_s = np.sqrt(id_ ** 2 + iq ** 2)
        i_s2 = id_ ** 2 + iq ** 2
        kept_here = 0
        for i in range(n):
            if i < history:
                dropped += 1
                continue
            src = block[i]
            feat = {
                "profile_id": pid,
                "segment": seg_i,
                "index_in_profile": i,
                "split": "test" if pid in test_ids else "train",
                "i_d": float(id_[i]),
                "i_q": float(iq[i]),
                "i_s": float(i_s[i]),
                "i_s2": float(i_s2[i]),
                target: float(src[target]),
            }
            if has_time:
                feat["t_s"] = float(src["t_s"])
            if "u_d" in src and "u_q" in src:
                feat["u_d"] = float(src["u_d"])
                feat["u_q"] = float(src["u_q"])
                feat["u_s"] = float(np.hypot(src["u_d"], src["u_q"]))
            for c in present_opt:
                if c not in ("u_d", "u_q"):
                    feat[c] = float(src[c])
            for w in rolls:
                feat[f"i_s2_roll_{w}"] = float(np.mean(i_s2[i - w + 1:i + 1]))
            for k in lags:
                feat[f"i_s2_lag_{k}"] = float(i_s2[i - k])
                feat[f"i_s_lag_{k}"] = float(i_s[i - k])
            out_rows.append(feat)
            kept_here += 1
        seg_stats.append({
            "segment": seg_i,
            "profile_id": pid,
            "n_raw": n,
            "n_kept": kept_here,
            "n_dropped": n - kept_here,
            "split": "test" if pid in test_ids else "train",
        })

    if not out_rows:
        raise ValueError("no rows left after dropping the warm-up at the start of each profile")

    pm = np.array([r[target] for r in out_rows])
    corr_names = ["i_s2"] + [f"i_s2_roll_{w}" for w in rolls] + [f"i_s2_lag_{k}" for k in lags]
    correlations = []
    for name in corr_names:
        correlations.append((name, _pearson([r[name] for r in out_rows], pm)))

    return {
        "rows": out_rows,
        "feature_names": feature_names,
        "target": target,
        "lags": lags,
        "rolls": rolls,
        "history": history,
        "n_raw": len(rows),
        "n_kept": len(out_rows),
        "n_dropped": dropped,
        "profile_order": order,
        "test_profile_ids": [pid for pid in order if pid in test_ids],
        "train_profile_ids": [pid for pid in order if pid not in test_ids],
        "segments": seg_stats,
        "correlations": correlations,
        "n_train": sum(1 for r in out_rows if r["split"] == "train"),
        "n_test": sum(1 for r in out_rows if r["split"] == "test"),
    }


def _fmt(v):
    if isinstance(v, float):
        return f"{v:.6f}"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return str(v)


def write_outputs(result, output_dir, raw_rows):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = result["target"]
    lead = ["profile_id", "segment", "index_in_profile", "split"]
    if result["rows"] and "t_s" in result["rows"][0]:
        lead.append("t_s")
    cols = lead + list(result["feature_names"]) + [target]
    feat_path = out / "features.csv"
    with feat_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        int_cols = {"profile_id", "segment", "index_in_profile"}
        for r in result["rows"]:
            vals = []
            for c in cols:
                if c not in r:
                    vals.append("")
                elif c in int_cols:
                    vals.append(str(int(r[c])))
                else:
                    vals.append(_fmt(r[c]))
            w.writerow(vals)

    seg_path = out / "profile_summary.csv"
    with seg_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["segment", "profile_id", "n_raw", "n_kept", "n_dropped", "split"])
        for s in result["segments"]:
            w.writerow([s["segment"], int(s["profile_id"]), s["n_raw"], s["n_kept"], s["n_dropped"], s["split"]])

    corr_path = out / "correlations.csv"
    with corr_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["feature", f"pearson_with_{target}"])
        for name, val in result["correlations"]:
            w.writerow([name, f"{val:.6f}"])

    _plot(result, raw_rows, out)
    return [feat_path, seg_path, corr_path, out / "pmsm_overview.png", out / "pmsm_correlation.png"]


def _plot(result, raw_rows, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = np.array([r["t_s"] if "t_s" in r else r["_row"] for r in raw_rows], dtype=float)
    pm = np.array([r[result["target"]] for r in raw_rows], dtype=float)
    i_s2 = np.array([r["i_d"] ** 2 + r["i_q"] ** 2 for r in raw_rows], dtype=float)
    pids = [r["profile_id"] for r in raw_rows]
    test_ids = set(result["test_profile_ids"])

    fig, axes = plt.subplots(2, 1, figsize=(9.2, 6.2), sharex=True)
    axes[0].plot(t, pm, color="#c0392b", lw=1.2, label=result["target"])
    axes[0].set_ylabel("temperature")
    axes[0].legend(loc="upper left")
    axes[1].plot(t, i_s2, color="#1f4e79", lw=1.0, label="i_d^2 + i_q^2")
    axes[1].set_ylabel("current square")
    axes[1].set_xlabel("t_s" if "t_s" in raw_rows[0] else "row")
    axes[1].legend(loc="upper left")
    bounds = [0]
    for i in range(1, len(pids)):
        if pids[i] != pids[i - 1]:
            bounds.append(i)
    bounds.append(len(pids))
    for ax in axes:
        for b0, b1 in zip(bounds[:-1], bounds[1:]):
            if pids[b0] in test_ids:
                ax.axvspan(t[b0], t[b1 - 1], color="#f4d03f", alpha=0.25, lw=0)
            ax.axvline(t[b0], color="0.6", lw=0.6, ls="--")
        ax.grid(True, alpha=0.3)
    axes[0].set_title("PMSM bench: magnet temperature and current-square (shaded = test profile)")
    fig.tight_layout()
    fig.savefig(out / "pmsm_overview.png", dpi=120)
    plt.close(fig)

    roll_name = f"i_s2_roll_{result['rolls'][-1]}"
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.3))
    colors = {}
    palette = ["#1f4e79", "#c0392b", "#1e8449", "#8e44ad", "#d68910", "#117a65"]
    for r in result["rows"]:
        pid = r["profile_id"]
        if pid not in colors:
            colors[pid] = palette[len(colors) % len(palette)]
    for ax, key, title in (
        (axes[0], "i_s2", "instantaneous i_s^2"),
        (axes[1], roll_name, f"trailing mean {roll_name}"),
    ):
        for pid, col in colors.items():
            xs = [r[key] for r in result["rows"] if r["profile_id"] == pid]
            ys = [r[result["target"]] for r in result["rows"] if r["profile_id"] == pid]
            ax.scatter(xs, ys, s=8, alpha=0.55, color=col, label=f"profile {pid:g}")
        corr = dict(result["correlations"]).get(key, float("nan"))
        ax.set_title(f"{title}\nPearson r = {corr:.3f}")
        ax.set_xlabel(key)
        ax.set_ylabel(result["target"])
        ax.grid(True, alpha=0.3)
    axes[1].legend(loc="best", fontsize=8, markerscale=1.6)
    fig.suptitle("Magnet temperature vs current-square features")
    fig.tight_layout()
    fig.savefig(out / "pmsm_correlation.png", dpi=120)
    plt.close(fig)


def format_summary(result):
    lines = [
        f"rows_raw={result['n_raw']}  kept={result['n_kept']}  dropped_warmup={result['n_dropped']}  history={result['history']}",
        "profiles=" + ",".join(f"{p:g}" for p in result["profile_order"])
        + "  train=" + ",".join(f"{p:g}" for p in result["train_profile_ids"])
        + "  test=" + ",".join(f"{p:g}" for p in result["test_profile_ids"]),
        f"train_rows={result['n_train']}  test_rows={result['n_test']}  features={len(result['feature_names'])}",
        "feature columns: " + ", ".join(result["feature_names"]),
        "segment  profile  n_raw  n_kept  dropped  split",
    ]
    for s in result["segments"]:
        lines.append(
            f"{s['segment']:7d}  {s['profile_id']:7g}  {s['n_raw']:5d}  {s['n_kept']:6d}  {s['n_dropped']:7d}  {s['split']}"
        )
    lines.append(f"Pearson correlation with {result['target']}:")
    for name, val in result["correlations"]:
        lines.append(f"  {name:16s}  {val:.4f}")
    return "\n".join(lines)


def pmsm_temp_feature_lag(csv_path, output_dir=None, lags=(1, 5, 10), rolls=(5, 20), n_test_profiles=1, target="pm"):
    rows, _names = load_bench(csv_path)
    result = build_features(rows, lags=lags, rolls=rolls, n_test_profiles=n_test_profiles, target=target)
    result["files"] = []
    if output_dir:
        result["files"] = [str(p) for p in write_outputs(result, output_dir, rows)]
    return result
