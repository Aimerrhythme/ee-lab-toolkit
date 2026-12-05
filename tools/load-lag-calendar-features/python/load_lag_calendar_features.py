"""Build a leakage-safe hourly load feature matrix (no model is trained).

Each output row is one timestamp t after warmup.  y = load(t).
Lags are load(t-k).  Rolling means are the mean of load(t-1) .. load(t-W)
only (shift by 1, then a trailing window) and never include load(t) or any
future hour.  Calendar columns describe time t, which is known in advance.

The built-in holiday table is the 2026 PRC public-holiday schedule from
国务院办公厅通知 国办发明电〔2025〕7号
(https://www.gov.cn/zhengce/zhengceku/202511/content_7047091.htm).
It does not cover other years.  An optional holiday CSV (date, kind) extends
or overrides that table.  dow is 0=Monday .. 6=Sunday.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

# Inclusive ranges of official off-days, then makeup (调休) workdays.
_HOLIDAY_RANGES = (
    ("2026-01-01", "2026-01-03"),  # New Year
    ("2026-02-15", "2026-02-23"),  # Spring Festival
    ("2026-04-04", "2026-04-06"),  # Qingming
    ("2026-05-01", "2026-05-05"),  # Labor Day
    ("2026-06-19", "2026-06-21"),  # Dragon Boat
    ("2026-09-25", "2026-09-27"),  # Mid-Autumn
    ("2026-10-01", "2026-10-07"),  # National Day
)
_MAKEUP_DATES = (
    "2026-01-04",
    "2026-02-14",
    "2026-02-28",
    "2026-05-09",
    "2026-09-20",
    "2026-10-10",
)
CALENDAR_NAMES = (
    "hour",
    "dow",
    "month",
    "is_weekend",
    "is_holiday",
    "is_makeup_workday",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
)
_TS_FORMATS = ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S")


def _dates_between(start, end):
    d = date.fromisoformat(start)
    last = date.fromisoformat(end)
    out = []
    while d <= last:
        out.append(d)
        d += timedelta(days=1)
    return out


def builtin_calendar():
    """Return (holidays, makeup_workdays) as frozensets of datetime.date.

    2026 only.  The two sets are disjoint: a makeup day is not an off-day.
    """
    holidays = []
    for start, end in _HOLIDAY_RANGES:
        holidays.extend(_dates_between(start, end))
    makeups = [date.fromisoformat(s) for s in _MAKEUP_DATES]
    holidays, makeups = frozenset(holidays), frozenset(makeups)
    if holidays & makeups:
        raise ValueError("built-in holiday and makeup dates overlap")
    return holidays, makeups


def _as_positive_ints(values, label):
    try:
        seq = list(values)
    except TypeError as exc:
        raise ValueError(f"{label} must be positive integers") from exc
    out = []
    for v in seq:
        if isinstance(v, bool) or not isinstance(v, (int, np.integer, float, np.floating)):
            raise ValueError(f"{label} must be positive integers")
        if isinstance(v, (float, np.floating)) and (not np.isfinite(v) or float(v) != int(v)):
            raise ValueError(f"{label} must be positive integers")
        iv = int(v)
        if iv < 1:
            raise ValueError(f"{label} must be positive integers")
        out.append(iv)
    if len(set(out)) != len(out):
        raise ValueError(f"{label} must be unique")
    return tuple(out)


def _parse_timestamp(text):
    text = text.strip()
    if "Z" in text or "+" in text or text.count("-") > 2:
        raise ValueError(f"timestamps must be naive ISO local time (no timezone): {text}")
    for fmt in _TS_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"bad timestamp: {text}")


def _parse_hour(text):
    text = text.strip()
    if not text.isdigit():
        raise ValueError("hour must be an integer 0..23")
    hour = int(text)
    if hour > 23:
        raise ValueError("hour must be an integer 0..23")
    return hour


def load_series(csv_path):
    """Read an hourly load CSV.  Return (list[datetime], float64 array).

    Required columns: timestamp,load  or  date,hour,load.
    If both are present, timestamp is used.  Timestamps must be strictly
    increasing, on the hour, and exactly one hour apart.
    """
    stamps, loads = [], []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = [c.strip() for c in (reader.fieldnames or [])]
        use_ts = "timestamp" in fields and "load" in fields
        use_dh = "date" in fields and "hour" in fields and "load" in fields
        if not use_ts and not use_dh:
            raise ValueError("CSV needs timestamp,load or date,hour,load")
        for row in reader:
            if row is None or not any((v or "").strip() for v in row.values()):
                continue
            try:
                load = float(row["load"].strip())
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("load must be finite") from exc
            if use_ts:
                ts = _parse_timestamp(row["timestamp"])
            else:
                try:
                    day = date.fromisoformat(row["date"].strip())
                except (AttributeError, ValueError) as exc:
                    raise ValueError(f"bad date: {row.get('date')}") from exc
                ts = datetime(day.year, day.month, day.day, _parse_hour(row["hour"]))
            if ts.minute or ts.second or ts.microsecond:
                raise ValueError("timestamps must fall on the hour")
            stamps.append(ts)
            loads.append(load)
    if not loads:
        raise ValueError("CSV has no data rows")
    load = np.asarray(loads, dtype=float)
    if not np.all(np.isfinite(load)):
        raise ValueError("load must be finite")
    for prev, cur in zip(stamps, stamps[1:]):
        if cur - prev != timedelta(hours=1):
            raise ValueError("timestamps must be strictly increasing by 1 hour (no gaps or DST)")
    return stamps, load


def load_holiday_calendar(holiday_csv=None):
    """Built-in 2026 table, extended or overridden by an optional CSV.

    Columns: date (yyyy-mm-dd), kind (holiday or makeup).  A listed date
    replaces the built-in label.  holiday and makeup are mutually exclusive.
    Duplicate dates in the file are an error.
    """
    holidays, makeups = set(builtin_calendar()[0]), set(builtin_calendar()[1])
    if not holiday_csv:
        return holidays, makeups
    with open(holiday_csv, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = [c.strip() for c in (reader.fieldnames or [])]
        if "date" not in fields or "kind" not in fields:
            raise ValueError("holiday CSV needs columns date,kind")
        seen = set()
        for row in reader:
            if row is None or not any((v or "").strip() for v in row.values()):
                continue
            raw = (row.get("date") or "").strip()
            kind = (row.get("kind") or "").strip().lower()
            try:
                day = date.fromisoformat(raw)
            except ValueError as exc:
                raise ValueError(f"bad holiday date: {raw}") from exc
            if day in seen:
                raise ValueError(f"duplicate holiday date: {raw}")
            seen.add(day)
            if kind == "holiday":
                holidays.add(day)
                makeups.discard(day)
            elif kind == "makeup":
                makeups.add(day)
                holidays.discard(day)
            else:
                raise ValueError("kind must be holiday or makeup")
    if holidays & makeups:
        raise ValueError("a date cannot be both holiday and makeup")
    return holidays, makeups


def load_lag_calendar_features(
    csv_path,
    lags=(1, 24, 168),
    roll_windows=(24, 168),
    holiday_csv=None,
    output_csv=None,
    output_png=None,
    show=False,
):
    """Return the feature matrix for one regular hourly load series.

    Rows with an incomplete lag or rolling window are dropped (not imputed).
    n_dropped is max(lags ∪ roll_windows), or 0 when both are empty.
    """
    lags = _as_positive_ints(lags, "lags")
    roll_windows = _as_positive_ints(roll_windows, "roll_windows")
    stamps, load = load_series(csv_path)
    holidays, makeups = load_holiday_calendar(holiday_csv)
    spans = lags + roll_windows
    warmup = max(spans) if spans else 0
    n = len(load)
    if n <= warmup:
        raise ValueError("series shorter than warmup (max lag/window)")
    idx = np.arange(warmup, n)
    columns, names = [], []
    for lag in lags:
        columns.append(load[idx - lag])
        names.append(f"load_lag_{lag}")
    for window in roll_windows:
        # load[t-window:t] is load(t-W)..load(t-1): the current hour is excluded.
        columns.append(np.array([load[t - window:t].sum() / window for t in idx]))
        names.append(f"load_rollmean_{window}")
    kept = [stamps[t] for t in idx]
    hour = np.array([ts.hour for ts in kept], dtype=float)
    dow = np.array([ts.weekday() for ts in kept], dtype=float)  # 0=Mon .. 6=Sun
    month = np.array([ts.month for ts in kept], dtype=float)
    is_weekend = (dow >= 5).astype(float)
    is_holiday = np.array([1.0 if ts.date() in holidays else 0.0 for ts in kept])
    is_makeup = np.array([1.0 if ts.date() in makeups else 0.0 for ts in kept])
    ang_h = 2.0 * np.pi * hour / 24.0
    ang_d = 2.0 * np.pi * dow / 7.0
    calendar = np.column_stack([
        hour, dow, month, is_weekend, is_holiday, is_makeup,
        np.sin(ang_h), np.cos(ang_h), np.sin(ang_d), np.cos(ang_d),
    ])
    names.extend(CALENDAR_NAMES)
    X = calendar if not columns else np.column_stack(columns + [calendar])
    y = load[idx]
    timestamps = [ts.strftime("%Y-%m-%dT%H:%M:%S") for ts in kept]
    result = {
        "timestamps": timestamps,
        "X": X,
        "y": y,
        "names": names,
        "n_rows": int(X.shape[0]),
        "n_features": int(X.shape[1]),
        "lags": lags,
        "roll_windows": roll_windows,
        "n_dropped": int(warmup),
        "y_mean": float(y.sum() / y.size),
        "X_sum": float(X.sum()),
        "n_holiday_rows": int(is_holiday.sum()),
        "n_makeup_rows": int(is_makeup.sum()),
    }
    if output_csv:
        _write_csv(result, output_csv)
    if output_png or show:
        _plot(stamps, load, holidays, makeups, result, output_png, show)
    return result


def _write_csv(result, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", *result["names"], "y"])
        for i, ts in enumerate(result["timestamps"]):
            writer.writerow([ts, *[f"{v:.6f}" for v in result["X"][i]], f"{result['y'][i]:.6f}"])


def _shade(ax, stamps, dayset, color, label):
    n = len(stamps)
    i = 0
    labeled = False
    while i < n:
        if stamps[i].date() not in dayset:
            i += 1
            continue
        j = i + 1
        while j < n and stamps[j].date() in dayset:
            j += 1
        ax.axvspan(i - 0.5, j - 0.5, color=color, alpha=0.45, lw=0,
                   label=None if labeled else label, zorder=0)
        labeled = True
        i = j


def _heatmap_bounds(result):
    """8-day window starting 24 h before National Day, else the first holiday."""
    ts = result["timestamps"]
    n = len(ts)
    start = None
    for i, stamp in enumerate(ts):
        if stamp.startswith("2026-10-01"):
            start = max(0, i - 24)
            break
    if start is None:
        hol = np.flatnonzero(result["X"][:, result["names"].index("is_holiday")] == 1.0)
        if hol.size:
            start = max(0, int(hol[0]) - 24)
        else:
            start = max(0, n - min(n, 168))
    stop = min(n, start + 192)
    return start, max(stop, start + 1)


def _plot(stamps, load, holidays, makeups, result, path, show):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.0), gridspec_kw={"width_ratios": [1.05, 1.2]})
    ax = axes[0]
    x = np.arange(len(load))
    _shade(ax, stamps, holidays, "#f4a3a0", "holiday")
    _shade(ax, stamps, makeups, "#f6c56b", "makeup workday")
    ax.plot(x, load, color="#1f4e79", lw=0.8, label="load", zorder=2)
    if result["n_dropped"] > 0:
        ax.axvline(result["n_dropped"] - 0.5, color="0.2", ls="--", lw=0.8, label="warmup end")
    ax.set_xlabel("hour index")
    ax.set_ylabel("load")
    ax.set_title("Load with holiday / makeup spans")
    ax.legend(fontsize=7, loc="best")

    start, stop = _heatmap_bounds(result)
    block = result["X"][start:stop]
    mu = block.mean(axis=0)
    sd = block.std(axis=0)
    sd = np.where(sd < 1e-12, 1.0, sd)
    # Transpose so each row is one feature and each column is an hour.
    heat = axes[1].imshow(((block - mu) / sd).T, aspect="auto", cmap="coolwarm", interpolation="nearest")
    axes[1].set_yticks(range(result["n_features"]))
    axes[1].set_yticklabels(result["names"], fontsize=8)
    axes[1].set_xlabel("hour in window")
    axes[1].set_title("Feature heatmap (column z-score, display only)")
    fig.colorbar(heat, ax=axes[1], fraction=0.046, pad=0.04)
    fig.tight_layout()
    if path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=110)
    if show:
        plt.show()
    plt.close(fig)


def format_summary(result):
    """Lines shared with the MATLAB demo.  Do not change one side only."""
    head = ",".join(f"{v:.2f}" for v in result["X"][0, :4])
    lags = ",".join(str(v) for v in result["lags"])
    windows = ",".join(str(v) for v in result["roll_windows"])
    return "\n".join([
        f"n_rows={result['n_rows']} n_features={result['n_features']} n_dropped={result['n_dropped']}",
        f"lags={lags} roll_windows={windows}",
        f"y_mean={result['y_mean']:.4f} n_holiday_rows={result['n_holiday_rows']} n_makeup_rows={result['n_makeup_rows']}",
        f"X_sum={result['X_sum']:.4f} first_row_head={head}",
    ])
