"""Regional net-load duck curve and evening ramp statistics.

Reads an hourly time series with Open Power System Data (OPSD) style columns
(timestamp, load, solar, wind), computes

    net_load = load - solar - wind

groups complete days by meteorological season (DJF/MAM/JJA/SON), averages the
24-hour net-load curve per season (the "duck curve"), and scores every day's
midday valley, evening peak and evening ramp (largest 1 h and 3 h rise of net
load inside the evening window).

Hours are read from the wall-clock text of the timestamp (no timezone
conversion). Use OPSD's `cet_cest_timestamp` for local-time curves.
Only days with all 24 hourly values present and finite are analysed, so DST
change days (23/25 h) and days with gaps are skipped and listed.

Pure numpy + csv so the MATLAB port can follow the same arithmetic.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import numpy as np

SEASONS = ["winter", "spring", "summer", "autumn"]
MONTH_TO_SEASON = {
    12: "winter", 1: "winter", 2: "winter",
    3: "spring", 4: "spring", 5: "spring",
    6: "summer", 7: "summer", 8: "summer",
    9: "autumn", 10: "autumn", 11: "autumn",
}

# Exact names are tried first, then the first column ending with a suffix.
ALIASES = {
    "time": {"exact": ["cet_cest_timestamp", "utc_timestamp", "timestamp", "datetime", "time"], "suffix": []},
    "load": {"exact": ["load", "load_mw"], "suffix": ["_load_actual_entsoe_transparency"]},
    "solar": {"exact": ["solar", "solar_mw"], "suffix": ["_solar_generation_actual"]},
    "wind": {"exact": ["wind", "wind_mw"], "suffix": ["_wind_generation_actual"]},
}

DAILY_COLUMNS = [
    "date", "season", "renewable_share_pct",
    "midday_min_mw", "midday_min_hour",
    "evening_peak_mw", "evening_peak_hour", "duck_depth_mw",
    "ramp_1h_mw", "ramp_1h_start_hour",
    "ramp_3h_mw", "ramp_3h_start_hour",
]
PROFILE_COLUMNS = ["season", "hour", "n_days", "load_mw", "solar_mw", "wind_mw", "net_load_mw"]
SUMMARY_COLUMNS = [
    "season", "n_days", "renewable_share_pct",
    "midday_min_mw", "evening_peak_mw", "duck_depth_mw",
    "ramp_1h_mean_mw", "ramp_1h_max_mw",
    "ramp_3h_mean_mw", "ramp_3h_max_mw", "ramp_3h_max_date",
]
INT_COLUMNS = {"midday_min_hour", "evening_peak_hour", "ramp_1h_start_hour", "ramp_3h_start_hour", "hour", "n_days"}

_TS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2})")


def resolve_columns(header, time_col=None, load_col=None, solar_col=None, wind_col=None):
    """Map roles (time/load/solar/wind) to column names in `header`."""
    given = {"time": time_col, "load": load_col, "solar": solar_col, "wind": wind_col}
    out = {}
    for role in ["time", "load", "solar", "wind"]:
        name = given[role]
        if name is None:
            for cand in ALIASES[role]["exact"]:
                if cand in header:
                    name = cand
                    break
        if name is None:
            for suffix in ALIASES[role]["suffix"]:
                for col in header:
                    if col.endswith(suffix):
                        name = col
                        break
                if name is not None:
                    break
        if name is None or name not in header:
            raise ValueError(f"cannot find a {role} column; pass {role}_col=... (header: {header})")
        out[role] = name
    return out


def _num(text):
    text = text.strip()
    if text == "":
        return float("nan")
    try:
        return float(text)
    except ValueError:
        return float("nan")


def load_series(path, time_col=None, load_col=None, solar_col=None, wind_col=None):
    """Read the CSV and return (columns, days).

    `days` maps date 'YYYY-MM-DD' -> dict(month, load, solar, wind) with
    24-element arrays (NaN where an hour is missing or duplicated).
    """
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = [h.strip() for h in next(reader)]
        cols = resolve_columns(header, time_col, load_col, solar_col, wind_col)
        idx = {role: header.index(name) for role, name in cols.items()}
        days = {}
        counts = {}
        for row in reader:
            if not row:
                continue
            m = _TS.match(row[idx["time"]].strip())
            if m is None:
                continue
            date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            hour = int(m.group(4))
            if hour > 23:
                continue
            if date not in days:
                days[date] = {
                    "month": int(m.group(2)),
                    "load": np.full(24, np.nan),
                    "solar": np.full(24, np.nan),
                    "wind": np.full(24, np.nan),
                }
                counts[date] = np.zeros(24, dtype=int)
            counts[date][hour] += 1
            for role in ["load", "solar", "wind"]:
                days[date][role][hour] = _num(row[idx[role]])
        for date, c in counts.items():
            dup = c != 1
            for role in ["load", "solar", "wind"]:
                days[date][role][dup] = np.nan
    return cols, days


def day_metrics(load, solar, wind, evening_start=15, evening_end=21, midday_start=10, midday_end=16):
    """Score one complete day (24 hourly values). Windows are inclusive hour labels."""
    net = load - solar - wind
    mid = np.arange(midday_start, midday_end + 1)
    eve = np.arange(evening_start, evening_end + 1)
    k_min = int(np.argmin(net[mid]))
    k_pk = int(np.argmax(net[eve]))
    r1 = net[eve[1:]] - net[eve[:-1]]
    r3 = net[eve[3:]] - net[eve[:-3]]
    k1 = int(np.argmax(r1))
    k3 = int(np.argmax(r3))
    midday_min = float(net[mid][k_min])
    peak = float(net[eve][k_pk])
    return {
        "net": net,
        "renewable_share_pct": 100.0 * float(np.sum(solar) + np.sum(wind)) / float(np.sum(load)),
        "midday_min_mw": midday_min,
        "midday_min_hour": int(mid[k_min]),
        "evening_peak_mw": peak,
        "evening_peak_hour": int(eve[k_pk]),
        "duck_depth_mw": peak - midday_min,
        "ramp_1h_mw": float(r1[k1]),
        "ramp_1h_start_hour": int(eve[k1]),
        "ramp_3h_mw": float(r3[k3]),
        "ramp_3h_start_hour": int(eve[k3]),
    }


def _fmt(col, value):
    if isinstance(value, str):
        return value
    if col in INT_COLUMNS:
        return str(int(value))
    return f"{float(value):.6f}"


def _write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_fmt(c, row[c]) for c in columns])


def _plot(path, profile, daily):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"winter": "tab:blue", "spring": "tab:green", "summer": "tab:red", "autumn": "tab:orange"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    ax = axes[0]
    for season in SEASONS:
        rows = [r for r in profile if r["season"] == season]
        if rows:
            ax.plot([r["hour"] for r in rows], [r["net_load_mw"] / 1000 for r in rows],
                    marker="o", ms=3, color=colors[season], label=f"{season} (n={rows[0]['n_days']})")
    ax.set_xlabel("hour of day")
    ax.set_ylabel("mean net load (GW)")
    ax.set_title("Seasonal net-load curve (duck curve)")
    ax.set_xticks(range(0, 24, 3))
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    ax = axes[1]
    for i, season in enumerate(SEASONS):
        vals = [r["ramp_3h_mw"] / 1000 for r in daily if r["season"] == season]
        if vals:
            x = i + np.linspace(-0.2, 0.2, len(vals))
            ax.scatter(x, vals, s=14, color=colors[season])
            ax.hlines(np.mean(vals), i - 0.3, i + 0.3, color="k", lw=1.5)
    ax.set_xticks(range(len(SEASONS)))
    ax.set_xticklabels(SEASONS)
    ax.set_ylabel("daily max 3 h evening ramp (GW)")
    ax.set_title("Evening ramp per day (line = mean)")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def opsd_duck_curve_ramp(
    csv_path,
    output_dir=None,
    time_col=None,
    load_col=None,
    solar_col=None,
    wind_col=None,
    evening_start=15,
    evening_end=21,
    midday_start=10,
    midday_end=16,
    make_plot=True,
):
    """Seasonal duck curves and daily evening ramps; optionally write CSV/PNG."""
    if not (0 <= evening_start and evening_start + 3 <= evening_end <= 23):
        raise ValueError("evening window must satisfy 0 <= start, start + 3 <= end <= 23")
    if not (0 <= midday_start <= midday_end <= 23):
        raise ValueError("midday window must satisfy 0 <= start <= end <= 23")
    cols, days = load_series(csv_path, time_col, load_col, solar_col, wind_col)

    daily, skipped = [], []
    stacks = {s: {"load": [], "solar": [], "wind": [], "net": []} for s in SEASONS}
    for date in sorted(days):
        d = days[date]
        if not all(np.all(np.isfinite(d[r])) for r in ["load", "solar", "wind"]):
            skipped.append(date)
            continue
        season = MONTH_TO_SEASON[d["month"]]
        m = day_metrics(d["load"], d["solar"], d["wind"], evening_start, evening_end, midday_start, midday_end)
        row = {"date": date, "season": season}
        row.update({k: v for k, v in m.items() if k != "net"})
        daily.append(row)
        for r in ["load", "solar", "wind"]:
            stacks[season][r].append(d[r])
        stacks[season]["net"].append(m["net"])

    profile, summary = [], []
    for season in SEASONS:
        n = len(stacks[season]["net"])
        if n == 0:
            continue
        mean = {r: np.mean(np.vstack(stacks[season][r]), axis=0) for r in ["load", "solar", "wind", "net"]}
        for h in range(24):
            profile.append({
                "season": season, "hour": h, "n_days": n,
                "load_mw": float(mean["load"][h]), "solar_mw": float(mean["solar"][h]),
                "wind_mw": float(mean["wind"][h]), "net_load_mw": float(mean["net"][h]),
            })
        rows = [r for r in daily if r["season"] == season]
        ren = float(np.sum(np.vstack(stacks[season]["solar"])) + np.sum(np.vstack(stacks[season]["wind"])))
        tot = float(np.sum(np.vstack(stacks[season]["load"])))
        r3 = np.array([r["ramp_3h_mw"] for r in rows])
        r1 = np.array([r["ramp_1h_mw"] for r in rows])
        summary.append({
            "season": season,
            "n_days": n,
            "renewable_share_pct": 100.0 * ren / tot,
            "midday_min_mw": float(np.mean([r["midday_min_mw"] for r in rows])),
            "evening_peak_mw": float(np.mean([r["evening_peak_mw"] for r in rows])),
            "duck_depth_mw": float(np.mean([r["duck_depth_mw"] for r in rows])),
            "ramp_1h_mean_mw": float(np.mean(r1)),
            "ramp_1h_max_mw": float(np.max(r1)),
            "ramp_3h_mean_mw": float(np.mean(r3)),
            "ramp_3h_max_mw": float(np.max(r3)),
            "ramp_3h_max_date": rows[int(np.argmax(r3))]["date"],
        })

    outputs = {}
    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        outputs["daily"] = out / "daily_ramp.csv"
        outputs["profile"] = out / "season_profile.csv"
        outputs["summary"] = out / "season_summary.csv"
        _write_csv(outputs["daily"], DAILY_COLUMNS, daily)
        _write_csv(outputs["profile"], PROFILE_COLUMNS, profile)
        _write_csv(outputs["summary"], SUMMARY_COLUMNS, summary)
        if make_plot:
            try:
                _plot(out / "duck_curve_ramp.png", profile, daily)
                outputs["figure"] = out / "duck_curve_ramp.png"
            except ImportError:
                pass
    return {
        "columns": cols,
        "daily": daily,
        "profile": profile,
        "summary": summary,
        "skipped_days": skipped,
        "outputs": outputs,
    }


def format_summary(result):
    """One line per season, same fields the MATLAB demo prints."""
    lines = [f"days={len(result['daily'])} skipped={len(result['skipped_days'])}"]
    for r in result["summary"]:
        lines.append(
            "{season} n={n} RE={re:.1f}% midday_min={mn:.0f}MW evening_peak={pk:.0f}MW depth={dp:.0f}MW "
            "ramp1h_mean={r1:.0f}MW ramp3h_mean={r3:.0f}MW ramp3h_max={r3x:.0f}MW@{d}".format(
                season=r["season"], n=r["n_days"], re=r["renewable_share_pct"], mn=r["midday_min_mw"],
                pk=r["evening_peak_mw"], dp=r["duck_depth_mw"], r1=r["ramp_1h_mean_mw"],
                r3=r["ramp_3h_mean_mw"], r3x=r["ramp_3h_max_mw"], d=r["ramp_3h_max_date"],
            )
        )
    return "\n".join(lines)
