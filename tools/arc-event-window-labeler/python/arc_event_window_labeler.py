"""Label fixed windows of a voltage/current record from IAED-style event stamps.

IAED time files use either five stamps (start, load, arc, extinction, end) or
eight (start, load, arc1, extinction1, arc2, extinction2, load_off, end), in
seconds. This module does not read the Intever recordings. A window is
``arcing`` when the chosen rule says so, and ``normal`` otherwise.

State codes, half-open on the sample index ``k``:

    before < start <= idle < load <= load < arc <= arcing < extinction
    <= recovered < load_off <= off < end <= after

Format 1 has no ``load_off``; samples from extinction up to end are
``recovered``. The center sample of an even window is
``start + window_size // 2`` (first sample of the second half).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

FORMAT1 = ("start", "load", "arc", "extinction", "end")
FORMAT2 = ("start", "load", "arc1", "extinction1", "arc2", "extinction2", "load_off", "end")
STATE_NAMES = ("before", "idle", "load", "arcing", "recovered", "off", "after")
TIME_ALIASES = ("t_s", "time_s", "time", "t")
VOLT_ALIASES = ("voltage_v", "voltage", "u_v", "u", "v")
CURR_ALIASES = ("current_a", "current", "i_a", "i")
_BEFORE, _IDLE, _LOAD, _ARCING, _RECOVERED, _OFF, _AFTER = range(7)
_CSV_COLUMNS = (
    "window_index", "start_sample", "center_sample", "t_start_s", "t_center_s", "t_end_s",
    "label", "label_name", "state", "arc_frac", "mixed", "rms_v", "rms_i", "i_crest", "residual_ratio",
)


def _as_int(name, value, minimum):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    if isinstance(value, (int, np.integer)):
        out = int(value)
    elif isinstance(value, float) and math.isfinite(value) and value.is_integer():
        out = int(value)
    else:
        raise ValueError(f"{name} must be an integer")
    if out < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return out


def _tokens(line):
    if "," in line:
        parts = [part.strip() for part in line.split(",")]
    else:
        parts = line.split()
    return [part for part in parts if part]


def _all_floats(parts):
    try:
        [float(part) for part in parts]
    except ValueError:
        return False
    return True


def read_numeric_table(path):
    """Return ``(header or None, float ndarray)``. Skips blank lines and ``#`` / ``%`` comments."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"cannot open {path}") from exc
    header = None
    rows = []
    width = None
    for line_no, line in enumerate(text.splitlines(), start=1):
        raw = line.strip()
        if not raw or raw[0] in "#%":
            continue
        parts = _tokens(raw)
        if not parts:
            continue
        if not _all_floats(parts):
            if header is None and not rows:
                header = parts
                continue
            raise ValueError(f"could not parse numeric row in {path.name} (line {line_no})")
        vals = [float(part) for part in parts]
        if width is None:
            width = len(vals)
        elif len(vals) != width:
            raise ValueError(f"columns: ragged row in {path.name}")
        rows.append(vals)
    if not rows:
        raise ValueError(f"empty: no numeric rows in {path.name}")
    data = np.asarray(rows, float)
    if not np.all(np.isfinite(data)):
        raise ValueError(f"non-finite values in {path.name}")
    return header, data


def _align_events(header, row):
    lower = [name.lower() for name in header]
    if len(set(lower)) != len(lower):
        raise ValueError("format: duplicate event column names")
    for fmt, cols in ((1, FORMAT1), (2, FORMAT2)):
        if sorted(lower) == sorted(cols):
            index = {name: lower.index(name) for name in cols}
            return fmt, cols, [float(row[index[name]]) for name in cols]
    raise ValueError(
        "format: expected columns start, load, arc, extinction, end "
        "or start, load, arc1, extinction1, arc2, extinction2, load_off, end"
    )


def load_events(path, record_index=0):
    """Parse one IAED-style stamp row. ``record_index`` is 0-based in both runtimes."""
    header, data = read_numeric_table(path)
    record_index = _as_int("record_index", record_index, 0)
    if record_index >= len(data):
        raise ValueError(f"record_index {record_index} is outside 0..{len(data) - 1}")
    row = data[record_index]
    if header is None:
        if row.size == 5:
            cols, fmt = FORMAT1, 1
        elif row.size == 8:
            cols, fmt = FORMAT2, 2
        else:
            raise ValueError(
                "format: expected 5 columns (start load arc extinction end) "
                "or 8 columns (format 2)"
            )
        times = [float(v) for v in row]
    else:
        fmt, cols, times = _align_events(header, row)
    times_arr = np.asarray(times, float)
    if np.any(np.diff(times_arr) <= 0):
        raise ValueError("event times must be strictly increasing")
    return {
        "event_format": fmt,
        "columns": cols,
        "times": tuple(times),
        "record_index": record_index,
        "n_records": int(len(data)),
    }


def _pick(header, aliases):
    lower = [name.lower() for name in header]
    for alias in aliases:
        if alias in lower:
            return lower.index(alias)
    return None


def load_waveform(path, fs=None):
    """Read ``t,v,i`` or ``v,i``. Without a time column, ``fs`` is required and ``t`` starts at 0."""
    header, data = read_numeric_table(path)
    if header is None:
        if data.shape[1] == 3:
            it, iv, ic = 0, 1, 2
        elif data.shape[1] == 2:
            it, iv, ic = None, 0, 1
        else:
            raise ValueError("columns: expected t,v,i or v,i")
    else:
        iv = _pick(header, VOLT_ALIASES)
        ic = _pick(header, CURR_ALIASES)
        it = _pick(header, TIME_ALIASES)
        if iv is None or ic is None:
            raise ValueError(f"missing column voltage or current; found {header}")
    voltage = np.asarray(data[:, iv], float)
    current = np.asarray(data[:, ic], float)
    n = int(voltage.size)
    if n < 4:
        raise ValueError("waveform needs at least 4 samples")
    if it is None:
        if fs is None:
            raise ValueError("fs is required when the waveform has no time column")
        fs = float(fs)
        if not math.isfinite(fs) or fs <= 0:
            raise ValueError("fs must be positive")
        t = np.arange(n, dtype=float) / fs
        return {"t": t, "voltage": voltage, "current": current, "fs": fs, "time_source": "fs"}
    t = np.asarray(data[:, it], float)
    dt = np.diff(t)
    if np.any(dt <= 0):
        raise ValueError("time column must be strictly increasing")
    fs_hat = 1.0 / float(np.median(dt))
    if fs is not None:
        fs = float(fs)
        if not math.isfinite(fs) or fs <= 0:
            raise ValueError("fs must be positive")
        if abs(fs - fs_hat) / fs_hat > 1e-3:
            raise ValueError("fs does not match the time column")
    idx = np.rint((t - t[0]) * fs_hat).astype(np.int64)
    expected = np.arange(n, dtype=np.int64)
    if idx[0] != 0 or not np.array_equal(idx, expected):
        raise ValueError("time column is not a uniform grid at the inferred sampling rate")
    return {"t": t, "voltage": voltage, "current": current, "fs": fs_hat, "time_source": "column"}


def event_sample_index(t_event, t0, fs):
    """Nearest sample index of an event time (round half to even, same as ``numpy.rint``)."""
    return int(np.rint((float(t_event) - float(t0)) * float(fs)))


def paint_state_codes(n, event_format, indices):
    """Paint length-``n`` codes from strictly increasing 0-based boundaries. ``indices[-1]`` may equal ``n``."""
    k = [int(v) for v in indices]
    if len(k) != (5 if event_format == 1 else 8):
        raise ValueError("format: wrong number of event boundaries")
    if any(b - a <= 0 for a, b in zip(k, k[1:])):
        raise ValueError("event times collapse onto the same sample")
    if k[0] < 0 or k[-1] > n:
        raise ValueError("event times are outside the waveform")
    codes = np.full(n, _AFTER, dtype=np.int16)
    if k[0] > 0:
        codes[:k[0]] = _BEFORE
    if event_format == 1:
        spans = (
            (k[0], k[1], _IDLE),
            (k[1], k[2], _LOAD),
            (k[2], k[3], _ARCING),
            (k[3], k[4], _RECOVERED),
        )
        arc_ranges = ((k[2], k[3]),)
    else:
        spans = (
            (k[0], k[1], _IDLE),
            (k[1], k[2], _LOAD),
            (k[2], k[3], _ARCING),
            (k[3], k[4], _LOAD),
            (k[4], k[5], _ARCING),
            (k[5], k[6], _RECOVERED),
            (k[6], k[7], _OFF),
        )
        arc_ranges = ((k[2], k[3]), (k[4], k[5]))
    for start, stop, code in spans:
        codes[start:stop] = code
    return codes, arc_ranges


def rms(x):
    x = np.asarray(x, float)
    return float(math.sqrt(float(np.mean(x * x))))


def crest_factor(x):
    level = rms(x)
    if level < 1e-15:
        return 0.0
    return float(np.max(np.abs(x)) / level)


def fundamental_residual_ratio(t, current, f_line):
    """RMS of the current after removing a least-squares ``a sin + b cos + c`` at ``f_line``, over RMS."""
    current = np.asarray(current, float)
    level = rms(current)
    if level < 1e-15:
        return 0.0
    w = 2.0 * math.pi * float(f_line)
    tt = np.asarray(t, float)
    design = np.column_stack((np.sin(w * tt), np.cos(w * tt), np.ones(tt.size)))
    try:
        coef = np.linalg.solve(design.T @ design, design.T @ current)
    except np.linalg.LinAlgError as exc:
        raise ValueError("residual fit failed") from exc
    resid = current - design @ coef
    return rms(resid) / level


def _state_code(codes, start, window_size, label_rule):
    sl = codes[start:start + window_size]
    center_code = int(codes[start + window_size // 2])
    if label_rule == "center":
        return center_code, sl
    counts = np.bincount(sl, minlength=7)
    winners = np.flatnonzero(counts == counts.max())
    if center_code in winners:
        return center_code, sl
    return int(winners[0]), sl


def _pure_mean(windows, state):
    rms_vals = [w["rms_i"] for w in windows if w["state"] == state and not w["mixed"]]
    res_vals = [w["residual_ratio"] for w in windows if w["state"] == state and not w["mixed"]]
    if not rms_vals:
        return 0, float("nan"), float("nan")
    return len(rms_vals), float(np.mean(rms_vals)), float(np.mean(res_vals))


def _first_index(windows, pred):
    for window in windows:
        if pred(window):
            return int(window["window_index"])
    return -1


def _num(value):
    if not math.isfinite(value):
        return "nan"
    return f"{value:.4f}"


def _idx_text(value):
    return "none" if int(value) < 0 else str(int(value))


def format_summary(result):
    event_bits = " ".join(
        f"{name}={time:.4f}" for name, time in zip(result["columns"], result["times"])
    )
    counts = result["state_counts"]
    state_bits = " ".join(f"{name}={counts[name]}" for name in STATE_NAMES)
    lines = [
        (
            f"format={result['event_format']} rule={result['label_rule']} "
            f"fs={result['fs']:.1f} Hz n={result['n']} window={result['window_size']} "
            f"stride={result['stride']} f_line={result['f_line']:.1f}"
        ),
        f"events {event_bits}",
        (
            f"candidates={result['n_candidates']} windows={result['n_windows']} "
            f"normal={result['n_normal']} arcing={result['n_arcing']} "
            f"mixed={result['n_mixed']} dropped={result['n_dropped']}"
        ),
        f"states {state_bits}",
        (
            f"compare normal_window={_idx_text(result['compare_normal'])} "
            f"arcing_window={_idx_text(result['compare_arcing'])} "
            f"normal_residual={_num(result['compare_normal_residual'])} "
            f"arcing_residual={_num(result['compare_arcing_residual'])} "
            f"pure_load_n={result['pure_load_n']} pure_arcing_n={result['pure_arcing_n']} "
            f"pure_load_rms_i={_num(result['pure_load_rms_i'])} "
            f"pure_arcing_rms_i={_num(result['pure_arcing_rms_i'])} "
            f"pure_load_residual={_num(result['pure_load_residual'])} "
            f"pure_arcing_residual={_num(result['pure_arcing_residual'])}"
        ),
    ]
    return "\n".join(lines)


def write_windows_csv(path, windows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(",".join(_CSV_COLUMNS) + "\n")
        for w in windows:
            handle.write(
                f"{w['window_index']},{w['start_sample']},{w['center_sample']},"
                f"{w['t_start_s']:.4f},{w['t_center_s']:.4f},{w['t_end_s']:.4f},"
                f"{w['label']},{w['label_name']},{w['state']},{w['arc_frac']:.4f},{w['mixed']},"
                f"{w['rms_v']:.4f},{w['rms_i']:.4f},{w['i_crest']:.4f},{w['residual_ratio']:.6f}\n"
            )
    return path


def _window_by_index(windows, index):
    if index < 0:
        return None
    for window in windows:
        if window["window_index"] == index:
            return window
    return None


def _plot(result, output_png, show):
    import matplotlib

    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = result["t"]
    current = result["current"]
    voltage = result["voltage"]
    fig, axes = plt.subplots(3, 1, figsize=(10, 8.6))
    axes[0].plot(t, current, color="#444444", lw=0.6, label="current")
    labeled_span = False
    for a, b in result["arc_intervals"]:
        span_kw = {"color": "#d62728", "alpha": 0.18, "lw": 0}
        if not labeled_span:
            span_kw["label"] = "arcing interval"
        axes[0].axvspan(a, b, **span_kw)
        labeled_span = True
    time_map = dict(zip(result["columns"], result["times"]))
    axes[0].axvline(time_map["load"], color="0.35", ls="--", lw=0.8, label="load on")
    if "load_off" in time_map:
        axes[0].axvline(time_map["load_off"], color="0.35", ls=":", lw=0.8, label="load off")
    for label, name, color in ((0, "normal", "#1f77b4"), (1, "arcing", "#d62728")):
        xs = [w["t_center_s"] for w in result["windows"] if w["label"] == label]
        ys = [current[w["center_sample"]] for w in result["windows"] if w["label"] == label]
        if xs:
            axes[0].scatter(xs, ys, s=18, c=color, label=name, zorder=3)
    mixed_x = [w["t_center_s"] for w in result["windows"] if w["mixed"]]
    mixed_y = [current[w["center_sample"]] for w in result["windows"] if w["mixed"]]
    if mixed_x:
        axes[0].scatter(
            mixed_x, mixed_y, s=36, facecolors="none", edgecolors="k",
            linewidths=0.8, zorder=4, label="mixed",
        )
    axes[0].set(
        xlabel="t (s)", ylabel="current (A)",
        title=(
            f"Synthetic record, {result['n_arcing']} arcing / {result['n_normal']} normal "
            f"windows ({result['label_rule']})"
        ),
    )
    axes[0].legend(loc="upper right", fontsize=8, ncol=2)

    tau_ms = np.arange(result["window_size"]) / result["fs"] * 1000.0
    normal = _window_by_index(result["windows"], result["compare_normal"])
    arcing = _window_by_index(result["windows"], result["compare_arcing"])
    for ax, signal, ylabel, title in (
        (axes[1], voltage, "voltage (V)", "Voltage before and during the arc"),
        (axes[2], current, "current (A)", "Current before and during the arc"),
    ):
        drew = False
        for window, color in ((normal, "#1f77b4"), (arcing, "#d62728")):
            if window is None:
                continue
            s = window["start_sample"]
            ax.plot(
                tau_ms, signal[s:s + result["window_size"]], color=color, lw=1.0,
                label=f"window {window['window_index']} {window['state']}",
            )
            drew = True
        ax.set(xlabel="time in window (ms)", ylabel=ylabel, title=title)
        if drew:
            ax.legend(loc="upper right", fontsize=8)
        else:
            ax.text(0.5, 0.5, "no compare window", transform=ax.transAxes, ha="center", va="center")
        ax.grid(alpha=0.3)
    fig.tight_layout()
    if output_png:
        path = Path(output_png)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=120)
    if show:
        plt.show()
    plt.close(fig)


def arc_event_window_labeler(
    waveform_path, events_path, fs=None, window_size=1000, stride=None, f_line=50.0,
    label_rule="center", min_purity=0.0, record_index=0, output_csv=None, output_png=None, show=False,
):
    """Cut a uniform voltage/current record into fixed windows and label normal vs arcing.

    ``label_rule="center"`` uses the center sample. ``"majority"`` uses the state that
    covers the most samples; a tie that includes the center sample keeps the center,
    otherwise the earliest state in ``before, idle, load, arcing, recovered, off, after``.
    The binary label is arcing only when that state is ``arcing``. ``min_purity`` drops a
    window when ``max(arc_frac, 1-arc_frac)`` is below the threshold (1 keeps pure windows).
    """
    label_rule = str(label_rule).lower().strip()
    if label_rule not in ("center", "majority"):
        raise ValueError("label_rule must be center or majority")
    window_size = _as_int("window_size", window_size, 4)
    if stride is None:
        stride = window_size
    stride = _as_int("stride", stride, 1)
    min_purity = float(min_purity)
    if not math.isfinite(min_purity) or not 0.0 <= min_purity <= 1.0:
        raise ValueError("min_purity must be between 0 and 1")
    f_line = float(f_line)
    if not math.isfinite(f_line) or f_line <= 0:
        raise ValueError("f_line must be positive")

    wave = load_waveform(waveform_path, fs=fs)
    events = load_events(events_path, record_index=record_index)
    n = int(wave["t"].size)
    fs_value = float(wave["fs"])
    if f_line >= fs_value / 2.0:
        raise ValueError("f_line must be below the Nyquist frequency")
    if window_size > n:
        raise ValueError("window_size must be <= the number of samples")

    t0 = float(wave["t"][0])
    indices = [event_sample_index(t_event, t0, fs_value) for t_event in events["times"]]
    codes, arc_ranges = paint_state_codes(n, events["event_format"], indices)
    columns = events["columns"]
    time_map = dict(zip(columns, events["times"]))
    if events["event_format"] == 1:
        arc_intervals = [(float(time_map["arc"]), float(time_map["extinction"]))]
    else:
        arc_intervals = [
            (float(time_map["arc1"]), float(time_map["extinction1"])),
            (float(time_map["arc2"]), float(time_map["extinction2"])),
        ]

    windows = []
    n_candidates = 0
    for start in range(0, n - window_size + 1, stride):
        n_candidates += 1
        state_code, sl = _state_code(codes, start, window_size, label_rule)
        arc_count = int(np.count_nonzero(sl == _ARCING))
        arc_frac = arc_count / float(window_size)
        mixed = int((arc_frac > 1e-12) and (arc_frac < 1.0 - 1e-12))
        purity = max(arc_frac, 1.0 - arc_frac)
        if purity + 1e-12 < min_purity:
            continue
        sl_t = wave["t"][start:start + window_size]
        sl_v = wave["voltage"][start:start + window_size]
        sl_i = wave["current"][start:start + window_size]
        center = start + window_size // 2
        label = int(state_code == _ARCING)
        windows.append({
            "window_index": n_candidates - 1,
            "start_sample": int(start),
            "center_sample": int(center),
            "t_start_s": float(wave["t"][start]),
            "t_center_s": float(wave["t"][center]),
            "t_end_s": t0 + (start + window_size) / fs_value,
            "label": label,
            "label_name": "arcing" if label else "normal",
            "state": STATE_NAMES[state_code],
            "arc_frac": float(arc_frac),
            "mixed": mixed,
            "rms_v": rms(sl_v),
            "rms_i": rms(sl_i),
            "i_crest": crest_factor(sl_i),
            "residual_ratio": fundamental_residual_ratio(sl_t, sl_i, f_line),
        })

    state_counts = {name: 0 for name in STATE_NAMES}
    n_normal = 0
    n_arcing = 0
    n_mixed = 0
    for window in windows:
        state_counts[window["state"]] += 1
        n_mixed += window["mixed"]
        if window["label"]:
            n_arcing += 1
        else:
            n_normal += 1
    pure_load_n, pure_load_rms, pure_load_res = _pure_mean(windows, "load")
    pure_arc_n, pure_arc_rms, pure_arc_res = _pure_mean(windows, "arcing")
    compare_normal = _first_index(windows, lambda w: w["state"] == "load" and not w["mixed"])
    if compare_normal < 0:
        compare_normal = _first_index(windows, lambda w: w["label"] == 0)
    compare_arcing = _first_index(windows, lambda w: w["state"] == "arcing" and not w["mixed"])
    if compare_arcing < 0:
        compare_arcing = _first_index(windows, lambda w: w["label"] == 1)

    def _residual_of(index):
        found = _window_by_index(windows, index)
        return float("nan") if found is None else float(found["residual_ratio"])

    result = {
        "fs": fs_value,
        "n": n,
        "event_format": events["event_format"],
        "label_rule": label_rule,
        "window_size": window_size,
        "stride": stride,
        "min_purity": min_purity,
        "f_line": f_line,
        "record_index": events["record_index"],
        "columns": events["columns"],
        "times": events["times"],
        "t": wave["t"],
        "voltage": wave["voltage"],
        "current": wave["current"],
        "state_codes": codes,
        "arc_intervals": arc_intervals,
        "arc_sample_ranges": [(int(a), int(b)) for a, b in arc_ranges],
        "windows": windows,
        "n_candidates": n_candidates,
        "n_windows": len(windows),
        "n_normal": n_normal,
        "n_arcing": n_arcing,
        "n_mixed": n_mixed,
        "n_dropped": n_candidates - len(windows),
        "state_counts": state_counts,
        "pure_load_n": pure_load_n,
        "pure_arcing_n": pure_arc_n,
        "pure_load_rms_i": pure_load_rms,
        "pure_arcing_rms_i": pure_arc_rms,
        "pure_load_residual": pure_load_res,
        "pure_arcing_residual": pure_arc_res,
        "compare_normal": compare_normal,
        "compare_arcing": compare_arcing,
        "compare_normal_residual": _residual_of(compare_normal),
        "compare_arcing_residual": _residual_of(compare_arcing),
    }
    result["summary"] = format_summary(result)
    if output_csv:
        write_windows_csv(output_csv, windows)
    if output_png or show:
        _plot(result, output_png, show)
    return result
