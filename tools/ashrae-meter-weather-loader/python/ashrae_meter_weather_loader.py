"""ASHRAE-format meter + building + weather loader: merge, timezone alignment, missing handling,
log1p target and an in-memory compression estimate (Python).

Teaching tool. Reads three CSV files shaped like the ASHRAE Great Energy Predictor III data:

    train.csv             building_id,meter,timestamp,meter_reading          (site LOCAL time)
    building_metadata.csv site_id,building_id,primary_use,square_feet,year_built,floor_count
    weather_train.csv     site_id,timestamp,air_temperature,cloud_coverage,  (UTC)
                          dew_temperature,precip_depth_1_hr,sea_level_pressure,
                          wind_direction,wind_speed

Pipeline
1. left-join building metadata onto the meter rows by building_id (adds site_id);
2. shift each weather timestamp from UTC to the site's local time:
       local = UTC + utc_offset_hours(site)
   with the constant per-site offsets of the public rank-1 solution (no daylight-saving rules);
3. left-join weather onto (site_id, timestamp_local);
4. weather gaps: on each site's hourly grid, linearly interpolate interior gaps of at most
   max_gap_hours hours, fill every remaining gap (long gaps, leading/trailing gaps) with the
   site median of observed values, then the global median, then 0. precip_depth_1_hr == -1
   counts as missing. One was_missing_<col> flag per weather column records the state before filling;
5. building metadata gaps (year_built, floor_count): median over buildings, with flags;
6. target: meter_reading_log1p = log(1 + meter_reading);
7. compression estimate: smallest signed integer type for integer-valued columns, float32 for the
   other numeric columns, dictionary (categorical) coding for primary_use.

Core needs only the Python standard library and numpy; matplotlib is used for the figure.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

__all__ = [
    "ashrae_meter_weather_loader",
    "builtin_site_offsets",
    "format_summary",
    "parse_timestamp_hours",
    "format_hours",
]

WEATHER_COLS = [
    "air_temperature", "cloud_coverage", "dew_temperature", "precip_depth_1_hr",
    "sea_level_pressure", "wind_direction", "wind_speed",
]
BUILDING_FILL_COLS = ["year_built", "floor_count"]
TRAIN_HEADER = ["building_id", "meter", "timestamp", "meter_reading"]
BUILDING_HEADER = ["site_id", "building_id", "primary_use", "square_feet", "year_built", "floor_count"]
WEATHER_HEADER = ["site_id", "timestamp"] + WEATHER_COLS

OUTPUT_COLUMNS = (
    ["timestamp_local", "building_id", "meter", "site_id", "primary_use", "square_feet",
     "year_built", "floor_count", "meter_reading", "meter_reading_log1p"]
    + WEATHER_COLS
    + ["was_missing_year_built", "was_missing_floor_count"]
    + ["was_missing_" + c for c in WEATHER_COLS]
)
STRING_COLUMNS = {"timestamp_local", "primary_use"}

# Constant offsets (hours) that turn the weather UTC timestamp into site local time.
# Source: public rank-1 solution preprocessing, buds-lab/ashrae-great-energy-predictor-3-solution-analysis
# (solutions/rank-1/scripts/02_preprocess_data.py). Community estimates, not official site metadata.
_RANK1_OFFSETS = [-5, 0, -7, -5, -8, 0, -5, -5, -5, -6, -7, -5, 0, -6, -5, -5]

INT_LIMITS = [("int8", -128, 127), ("int16", -32768, 32767),
              ("int32", -2147483648, 2147483647), ("int64", None, None)]
DTYPE_BYTES = {"int8": 1, "int16": 2, "int32": 4, "int64": 8, "float32": 4, "float64": 8}


def builtin_site_offsets() -> dict:
    """site_id -> UTC offset in hours (local = UTC + offset), sites 0..15."""
    return {i: v for i, v in enumerate(_RANK1_OFFSETS)}


# ----------------------------------------------------------------------------- calendar
def _days_from_civil(y: int, m: int, d: int) -> int:
    y -= 1 if m <= 2 else 0
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _civil_from_days(z: int):
    z += 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    y += 1 if m <= 2 else 0
    return y, m, d


def _days_in_month(y: int, m: int) -> int:
    if m == 2:
        leap = (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)
        return 29 if leap else 28
    return 30 if m in (4, 6, 9, 11) else 31


def parse_timestamp_hours(text: str) -> int:
    """'yyyy-mm-dd HH:MM:SS' (or with 'T') on the hour -> whole hours since 1970-01-01 00:00."""
    s = str(text).strip().replace("T", " ")
    try:
        date_part, time_part = s.split(" ")
        y, m, d = (int(v) for v in date_part.split("-"))
        parts = time_part.split(":")
        hh = int(parts[0])
        mm = int(parts[1]) if len(parts) > 1 else 0
        ss = float(parts[2]) if len(parts) > 2 else 0.0
    except ValueError:
        raise ValueError(f"bad timestamp {text!r}; expected yyyy-mm-dd HH:MM:SS") from None
    if not (1 <= m <= 12) or not (1 <= d <= _days_in_month(y, m)) or not (0 <= hh <= 23):
        raise ValueError(f"bad timestamp {text!r}; date or hour out of range")
    if mm != 0 or ss != 0:
        raise ValueError(f"timestamp {text!r} is not on the hour")
    return _days_from_civil(y, m, d) * 24 + hh


def format_hours(h: int) -> str:
    days, hh = divmod(int(h), 24)
    y, m, d = _civil_from_days(days)
    return f"{y:04d}-{m:02d}-{d:02d} {hh:02d}:00:00"


# ----------------------------------------------------------------------------- readers
def _read_csv(path, required, name):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if any(c.strip() for c in r)]
    if not rows:
        raise ValueError(f"{name} is empty")
    header = [h.strip() for h in rows[0]]
    missing = [c for c in required if c not in header]
    if missing:
        raise ValueError(f"{name} is missing columns {missing}; expected {required}")
    idx = [header.index(c) for c in required]
    body = []
    for r in rows[1:]:
        if len(r) < len(header):
            r = r + [""] * (len(header) - len(r))
        body.append([r[i].strip() for i in idx])
    return body


def _int(text, what):
    try:
        v = float(text)
    except ValueError:
        raise ValueError(f"{what} must be an integer, got {text!r}") from None
    if not float(v).is_integer():
        raise ValueError(f"{what} must be an integer, got {text!r}")
    return int(v)


def _num_or_nan(text):
    if text == "" or text.lower() in ("nan", "na", "null", "none"):
        return math.nan
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"not a number: {text!r}") from None


def _load_offsets(offset_csv):
    offsets = builtin_site_offsets()
    if offset_csv:
        for r in _read_csv(offset_csv, ["site_id", "utc_offset_hours"], "offset csv"):
            site = _int(r[0], "site_id")
            off = _int(r[1], "utc_offset_hours")
            if not -12 <= off <= 14:
                raise ValueError(f"utc_offset_hours for site {site} out of range [-12, 14]")
            offsets[site] = off
    return offsets


# ----------------------------------------------------------------------------- gap filling
def _fill_series(values: np.ndarray, max_gap_hours: int, fallback: float):
    """Fill NaNs in one site's hourly series.

    Interior gaps (observed on both sides) with length <= max_gap_hours: linear in time.
    Everything else still missing: fallback (site median, decided by the caller).
    Returns (filled, method) where method: 0 observed, 1 interpolated, 2 fallback.
    """
    v = values.astype(float).copy()
    method = np.where(np.isnan(v), -1, 0)
    n = len(v)
    i = 0
    while i < n:
        if not np.isnan(v[i]):
            i += 1
            continue
        j = i
        while j < n and np.isnan(v[j]):
            j += 1
        gap_len = j - i
        if i > 0 and j < n and gap_len <= max_gap_hours:
            left, right = v[i - 1], v[j]
            for k in range(i, j):
                v[k] = left + (right - left) * (k - (i - 1)) / (j - (i - 1))
                method[k] = 1
        i = j
    rest = np.isnan(v)
    v[rest] = fallback
    method[rest] = 2
    return v, method


def _median(values) -> float:
    arr = np.asarray([x for x in values if not math.isnan(x)], dtype=float)
    return float(np.median(arr)) if arr.size else math.nan


# ----------------------------------------------------------------------------- compression
def _is_integral(col: np.ndarray) -> bool:
    return bool(np.all(np.isfinite(col)) and np.all(col == np.round(col)))


def _smallest_int(col: np.ndarray) -> str:
    lo, hi = float(np.min(col)), float(np.max(col))
    for name, a, b in INT_LIMITS:
        if a is None or (lo >= a and hi <= b):
            return name
    return "int64"


def compression_table(columns: dict, n_rows: int) -> list:
    """Estimated in-memory payload per column before and after downcasting.

    before: every numeric column 8 bytes/row (float64 / int64 as read from CSV); strings = UTF-8 bytes.
    after:  integer-valued numeric -> smallest signed int; other numeric -> float32;
            timestamp_local unchanged; primary_use -> categorical codes + dictionary of labels.
    """
    table = []
    for name in OUTPUT_COLUMNS:
        col = columns[name]
        if name in STRING_COLUMNS:
            before = sum(len(s.encode("utf-8")) for s in col)
            if name == "primary_use":
                labels = sorted(set(col))
                code_dtype = "int8" if len(labels) <= 127 else "int16"
                after = n_rows * DTYPE_BYTES[code_dtype] + sum(len(s.encode("utf-8")) for s in labels)
                after_dtype = f"category({code_dtype})"
            else:
                after, after_dtype = before, "string"
            table.append({"column": name, "before_dtype": "string", "after_dtype": after_dtype,
                          "before_bytes": before, "after_bytes": after})
            continue
        arr = np.asarray(col, dtype=float)
        dt = _smallest_int(arr) if _is_integral(arr) else "float32"
        table.append({"column": name, "before_dtype": "float64", "after_dtype": dt,
                      "before_bytes": 8 * n_rows, "after_bytes": DTYPE_BYTES[dt] * n_rows})
    return table


# ----------------------------------------------------------------------------- main API
def ashrae_meter_weather_loader(train_csv, building_csv, weather_csv, offset_csv=None,
                                max_gap_hours=3, precip_minus_one_is_missing=True,
                                output_csv=None, output_png=None, show=False) -> dict:
    """Merge ASHRAE-format meter, building and weather CSVs into one modeling table.

    Returns a dict with ``columns`` (name -> list), ``names``, counts, the compression table and
    ``summary`` (same text as the MATLAB demo prints).
    """
    if int(max_gap_hours) != max_gap_hours or max_gap_hours < 0:
        raise ValueError("max_gap_hours must be a non-negative integer")
    max_gap_hours = int(max_gap_hours)
    offsets = _load_offsets(offset_csv)

    # ---- building metadata
    meta = {}
    for r in _read_csv(building_csv, BUILDING_HEADER, "building_metadata"):
        b = _int(r[1], "building_id")
        if b in meta:
            raise ValueError(f"duplicate building_id {b} in building_metadata")
        if r[2] == "":
            raise ValueError(f"primary_use of building {b} is empty")
        meta[b] = {
            "site_id": _int(r[0], "site_id"),
            "primary_use": r[2],
            "square_feet": _num_or_nan(r[3]),
            "year_built": _num_or_nan(r[4]),
            "floor_count": _num_or_nan(r[5]),
        }
        if math.isnan(meta[b]["square_feet"]):
            raise ValueError(f"square_feet of building {b} is empty")

    # ---- meter rows (keep file order)
    train = []
    seen = set()
    for r in _read_csv(train_csv, TRAIN_HEADER, "train"):
        b = _int(r[0], "building_id")
        m = _int(r[1], "meter")
        h = parse_timestamp_hours(r[2])
        y = _num_or_nan(r[3])
        if math.isnan(y):
            raise ValueError(f"meter_reading is empty for building {b} at {r[2]}")
        if y < 0:
            raise ValueError(f"meter_reading is negative for building {b} at {r[2]}; log1p undefined")
        if b not in meta:
            raise ValueError(f"building_id {b} in train is not in building_metadata")
        key = (b, m, h)
        if key in seen:
            raise ValueError(f"duplicate meter row building {b} meter {m} at {r[2]}")
        seen.add(key)
        train.append((b, m, h, y))
    if not train:
        raise ValueError("train has no rows")

    # ---- weather, shifted from UTC to local time
    weather = {}  # (site, local_hour) -> np.array(7)
    for r in _read_csv(weather_csv, WEATHER_HEADER, "weather"):
        site = _int(r[0], "site_id")
        if site not in offsets:
            raise ValueError(f"no UTC offset for site {site}; add it to the offset csv")
        h_loc = parse_timestamp_hours(r[1]) + offsets[site]
        vals = np.array([_num_or_nan(x) for x in r[2:]], dtype=float)
        p = WEATHER_COLS.index("precip_depth_1_hr")
        if precip_minus_one_is_missing and vals[p] == -1:
            vals[p] = math.nan
        key = (site, h_loc)
        if key in weather:
            raise ValueError(f"duplicate weather row for site {site} at local {format_hours(h_loc)}")
        weather[key] = vals

    # ---- per-site hourly grids and gap filling
    sites = sorted({meta[b]["site_id"] for b, _, _, _ in train})
    meter_hours_by_site = {s: [] for s in sites}
    for b, _, h, _ in train:
        meter_hours_by_site[meta[b]["site_id"]].append(h)
    filled, raw_missing, fill_method = {}, {}, {}
    n_interp = n_fallback = n_missing_before = n_absent_rows = 0
    nw = len(WEATHER_COLS)
    global_median = [None] * nw
    for c_i in range(nw):
        global_median[c_i] = _median([v[c_i] for v in weather.values()])
    site_grids = {}
    for s in sites:
        w_hours = [h for (ss, h) in weather if ss == s]
        all_hours = meter_hours_by_site[s] + w_hours
        grid = list(range(min(all_hours), max(all_hours) + 1))
        site_grids[s] = grid
        raw = np.full((len(grid), nw), np.nan)
        meter_set = set(meter_hours_by_site[s])
        for k, h in enumerate(grid):
            if (s, h) in weather:
                raw[k] = weather[(s, h)]
            elif h in meter_set:
                n_absent_rows += 1
        for c_i in range(nw):
            col = raw[:, c_i]
            site_med = _median(col)
            if math.isnan(site_med):
                site_med = global_median[c_i]
            if math.isnan(site_med):
                site_med = 0.0
            f, meth = _fill_series(col, max_gap_hours, site_med)
            for k, h in enumerate(grid):
                filled.setdefault((s, h), np.zeros(nw))[c_i] = f[k]
                raw_missing.setdefault((s, h), np.zeros(nw, dtype=bool))[c_i] = meth[k] != 0
                fill_method.setdefault((s, h), np.zeros(nw, dtype=int))[c_i] = meth[k]
            n_interp += int(np.sum(meth == 1))
            n_fallback += int(np.sum(meth == 2))
            n_missing_before += int(np.sum(meth != 0))

    # ---- building static gaps: median over buildings
    building_fill, building_missing = {}, {}
    for c in BUILDING_FILL_COLS:
        med = _median([meta[b][c] for b in meta])
        building_fill[c] = 0.0 if math.isnan(med) else med
        building_missing[c] = sum(1 for b in meta if math.isnan(meta[b][c]))

    # ---- assemble output rows in train order
    columns = {name: [] for name in OUTPUT_COLUMNS}
    for b, m, h, y in train:
        md = meta[b]
        s = md["site_id"]
        columns["timestamp_local"].append(format_hours(h))
        columns["building_id"].append(b)
        columns["meter"].append(m)
        columns["site_id"].append(s)
        columns["primary_use"].append(md["primary_use"])
        columns["square_feet"].append(md["square_feet"])
        for c in BUILDING_FILL_COLS:
            v = md[c]
            miss = math.isnan(v)
            columns[c].append(building_fill[c] if miss else v)
            columns["was_missing_" + c].append(1 if miss else 0)
        columns["meter_reading"].append(y)
        columns["meter_reading_log1p"].append(math.log1p(y))
        fv = filled[(s, h)]
        mv = raw_missing[(s, h)]
        for c_i, c in enumerate(WEATHER_COLS):
            columns[c].append(float(fv[c_i]))
            columns["was_missing_" + c].append(1 if mv[c_i] else 0)

    n_rows = len(train)
    comp = compression_table(columns, n_rows)
    mem_before = sum(r["before_bytes"] for r in comp)
    mem_after = sum(r["after_bytes"] for r in comp)
    readings = np.asarray(columns["meter_reading"], dtype=float)
    log_readings = np.asarray(columns["meter_reading_log1p"], dtype=float)

    res = {
        "names": list(OUTPUT_COLUMNS),
        "columns": columns,
        "n_rows": n_rows,
        "n_buildings": len({b for b, _, _, _ in train}),
        "n_sites": len(sites),
        "n_series": len({(b, m) for b, m, _, _ in train}),
        "sites": sites,
        "offsets": {s: offsets[s] for s in sites},
        "max_gap_hours": max_gap_hours,
        "weather_missing_before": n_missing_before,
        "weather_interpolated": n_interp,
        "weather_fallback_filled": n_fallback,
        "weather_absent_rows": n_absent_rows,
        "building_missing_year_built": building_missing["year_built"],
        "building_missing_floor_count": building_missing["floor_count"],
        "building_fill_year_built": building_fill["year_built"],
        "building_fill_floor_count": building_fill["floor_count"],
        "meter_reading_mean": float(readings.mean()),
        "log1p_mean": float(log_readings.mean()),
        "compression": comp,
        "mem_before_bytes": mem_before,
        "mem_after_bytes": mem_after,
        "mem_ratio": mem_after / mem_before if mem_before else math.nan,
        # diagnostics for the figure
        "_weather_local": weather,
        "_offsets": offsets,
        "_filled": filled,
        "_method": fill_method,
        "_grids": site_grids,
    }
    res["summary"] = format_summary(res)

    if output_csv:
        write_output_csv(res, output_csv)
    if output_png:
        render_figure(res, output_png, show=show)
    return res


def format_summary(res: dict) -> str:
    off = " ".join(f"site{s}={res['offsets'][s]:+d}" for s in res["sites"])
    return "\n".join([
        f"n_rows={res['n_rows']} n_buildings={res['n_buildings']} n_sites={res['n_sites']} n_series={res['n_series']}",
        f"utc_offset_hours: {off}",
        (f"weather_missing_cells_before={res['weather_missing_before']} "
         f"interpolated={res['weather_interpolated']} "
         f"median_filled={res['weather_fallback_filled']} after=0 "
         f"absent_weather_rows={res['weather_absent_rows']}"),
        (f"building_missing: year_built={res['building_missing_year_built']} "
         f"(fill {res['building_fill_year_built']:g}) "
         f"floor_count={res['building_missing_floor_count']} "
         f"(fill {res['building_fill_floor_count']:g})"),
        f"meter_reading_mean={res['meter_reading_mean']:.4f} log1p_mean={res['log1p_mean']:.4f}",
        (f"mem_before_bytes={res['mem_before_bytes']} mem_after_bytes={res['mem_after_bytes']} "
         f"mem_ratio={res['mem_ratio']:.4f}"),
    ])


def _fmt_cell(name, v) -> str:
    if name in STRING_COLUMNS:
        return str(v)
    if name in ("building_id", "meter", "site_id") or name.startswith("was_missing_"):
        return str(int(v))
    fv = float(v)
    if name in ("square_feet", "year_built", "floor_count") and fv.is_integer():
        return str(int(fv))
    if name in ("meter_reading", "meter_reading_log1p"):
        return f"{fv:.6f}"
    return f"{fv:.4f}"


def write_output_csv(res: dict, path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = res["columns"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(res["names"])
        for i in range(res["n_rows"]):
            w.writerow([_fmt_cell(n, cols[n][i]) for n in res["names"]])


# ----------------------------------------------------------------------------- figure
def _diurnal_by_clock(res, site, clock):
    """Mean air temperature by hour of day, using the UTC label ('utc') or local time ('local')."""
    sums = np.zeros(24)
    cnt = np.zeros(24)
    off = res["_offsets"][site]
    for (s, h_loc), v in res["_weather_local"].items():
        if s != site or math.isnan(v[0]):
            continue
        h = h_loc - off if clock == "utc" else h_loc
        sums[h % 24] += v[0]
        cnt[h % 24] += 1
    with np.errstate(invalid="ignore"):
        return np.where(cnt > 0, sums / np.maximum(cnt, 1), np.nan)


def render_figure(res: dict, path, show=False) -> None:
    import matplotlib

    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # site with the largest |offset| shows the timezone pitfall best
    site = max(res["sites"], key=lambda s: (abs(res["offsets"][s]), -s))
    off = res["offsets"][site]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2))
    hod = np.arange(24)
    ax1.plot(hod, _diurnal_by_clock(res, site, "utc"), "o--", color="tab:gray",
             label="binned by weather-file clock (UTC)")
    ax1.plot(hod, _diurnal_by_clock(res, site, "local"), "s-", color="tab:red",
             label=f"binned by local time (UTC{off:+d} h)")
    ax1.set_xlabel("hour of day")
    ax1.set_ylabel("mean air temperature (deg C)")
    ax1.set_xticks(range(0, 24, 3))
    ax1.set_title(f"Site {site}: weather timestamps are UTC, meter timestamps are local")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)

    s0 = res["sites"][0]
    grid = res["_grids"][s0]
    c_i = WEATHER_COLS.index("cloud_coverage")
    filled = np.array([res["_filled"][(s0, h)][c_i] for h in grid])
    meth = np.array([res["_method"][(s0, h)][c_i] for h in grid])
    x = np.arange(len(grid))
    ax2.plot(x, filled, "-", color="tab:blue", lw=1, label="after filling")
    ax2.plot(x[meth == 0], filled[meth == 0], "o", color="tab:blue", ms=4, label="observed")
    ax2.plot(x[meth == 1], filled[meth == 1], "^", color="tab:green", ms=7,
             label=f"linear interp (gap <= {res['max_gap_hours']} h)")
    ax2.plot(x[meth == 2], filled[meth == 2], "x", color="tab:orange", ms=7,
             label="site median (long / edge gap)")
    step = max(1, len(grid) // 6)
    ticks = x[::step]
    ax2.set_xticks(ticks)
    ax2.set_xticklabels([format_hours(grid[k])[5:13] for k in ticks], fontsize=8)
    ax2.set_xlabel("local time (mm-dd hh)")
    ax2.set_ylabel("cloud coverage (okta)")
    ax2.set_title(f"Site {s0}: cloud coverage gaps before / after filling")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)

    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    if show:
        plt.show()
    plt.close(fig)
