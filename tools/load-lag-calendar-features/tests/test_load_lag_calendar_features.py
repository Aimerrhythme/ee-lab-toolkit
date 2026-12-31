"""Smoke tests for load-lag-calendar-features."""

from __future__ import annotations

import runpy
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import matplotlib
import numpy as np
import pytest

matplotlib.use("Agg")

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from load_lag_calendar_features import (  # noqa: E402
    builtin_calendar,
    format_summary,
    load_holiday_calendar,
    load_lag_calendar_features,
    load_series,
)

_generator = runpy.run_path(str(TOOL / "examples" / "make_data.py"))
synthetic_rows = _generator["synthetic_rows"]
write_csv = _generator["write_csv"]

DATA = TOOL / "examples" / "data" / "synthetic_load_hourly.csv"
DEMO_SUMMARY = "\n".join([
    "n_rows=840 n_features=15 n_dropped=168",
    "lags=1,24,168 roll_windows=24,168",
    "y_mean=477.4374 n_holiday_rows=240 n_makeup_rows=48",
    "X_sum=2029745.5082 first_row_head=505.31,456.82,458.07,529.12",
])


def _write_loads(path, start, loads, date_hour=False):
    lines = ["date,hour,load" if date_hour else "timestamp,load"]
    for i, value in enumerate(loads):
        ts = start + timedelta(hours=i)
        if date_hour:
            lines.append(f"{ts.date().isoformat()},{ts.hour},{value}")
        else:
            lines.append(f"{ts.strftime('%Y-%m-%dT%H:%M:%S')},{value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _col(result, stamp, name):
    return result["X"][result["timestamps"].index(stamp), result["names"].index(name)]


def test_lag_alignment_known_series(tmp_path):
    # Monday 2026-09-14, hand-checked. warmup = max(1, 2, 3) = 3.
    loads = [5, 7, 4, 10, 6, 9, 3, 8]
    csv = tmp_path / "known.csv"
    _write_loads(csv, datetime(2026, 9, 14), loads)
    r = load_lag_calendar_features(csv, lags=(1, 2), roll_windows=(3,))
    assert r["n_dropped"] == 3 and r["n_rows"] == 5 and r["n_features"] == 13
    assert r["timestamps"][0] == "2026-09-14T03:00:00"
    assert r["y"][0] == 10  # load(t); not a feature column
    assert r["X"][0, 0] == 4  # load(t-1)
    assert r["X"][0, 1] == 7  # load(t-2)
    assert r["X"][0, 2] == pytest.approx((5 + 7 + 4) / 3)  # mean of the three past hours
    assert r["X"][0, 2] != pytest.approx((7 + 4 + 10) / 3)  # that window would include load(t)
    assert np.allclose(r["y"], [10, 6, 9, 3, 8])
    assert np.allclose(r["X"][:, 0], [4, 10, 6, 9, 3])
    assert np.allclose(r["X"][:, 1], [7, 4, 10, 6, 9])
    assert r["names"][:3] == ["load_lag_1", "load_lag_2", "load_rollmean_3"]
    assert _col(r, "2026-09-14T03:00:00", "hour") == 3
    assert _col(r, "2026-09-14T03:00:00", "dow") == 0
    assert _col(r, "2026-09-14T03:00:00", "hour_sin") == pytest.approx(np.sin(2 * np.pi * 3 / 24))


def test_rollmean_uses_only_past(tmp_path):
    loads = [float(v) for v in range(1, 49)]
    csv = tmp_path / "ramp.csv"
    _write_loads(csv, datetime(2026, 9, 14), loads, date_hour=True)
    r = load_lag_calendar_features(csv, lags=(1,), roll_windows=(5,))
    assert r["timestamps"][0] == "2026-09-14T05:00:00"
    series = np.asarray(loads)
    for i, t in enumerate(range(5, len(series))):
        assert r["y"][i] == series[t]
        assert r["X"][i, 0] == series[t - 1]
        past = series[t - 5:t].sum() / 5  # Python slice excludes load[t]
        assert r["X"][i, 1] == pytest.approx(past)
        includes_now = series[t - 4:t + 1].sum() / 5
        assert abs(r["X"][i, 1] - includes_now) > 0.1


def test_holiday_makeup_and_wednesday(tmp_path):
    hol, mk = builtin_calendar()
    assert len(hol) == 33 and len(mk) == 6 and hol.isdisjoint(mk)
    assert date(2026, 10, 1) in hol and date(2026, 10, 7) in hol and date(2026, 10, 8) not in hol
    assert date(2026, 10, 10) in mk and date(2026, 10, 10) not in hol
    assert date(2026, 9, 20) in mk and date(2026, 9, 25) in hol and date(2026, 1, 4) in mk
    assert date(2027, 1, 1) not in hol

    start = datetime(2026, 9, 14)
    hours = int((datetime(2026, 10, 11) - start).total_seconds() // 3600)
    csv = tmp_path / "span.csv"
    _write_loads(csv, start, [100.0] * hours, date_hour=True)
    r = load_lag_calendar_features(csv, lags=(1,), roll_windows=(24,))
    wed = datetime(2026, 9, 16, 12)
    assert wed.weekday() == 2  # Wednesday, Monday=0
    assert _col(r, "2026-09-16T12:00:00", "dow") == 2
    assert _col(r, "2026-09-16T12:00:00", "is_holiday") == 0
    assert _col(r, "2026-09-16T12:00:00", "is_makeup_workday") == 0
    assert _col(r, "2026-09-16T12:00:00", "is_weekend") == 0
    assert _col(r, "2026-10-01T00:00:00", "is_holiday") == 1
    assert _col(r, "2026-10-01T00:00:00", "is_makeup_workday") == 0
    assert _col(r, "2026-10-03T00:00:00", "is_holiday") == 1
    assert _col(r, "2026-10-03T00:00:00", "is_weekend") == 1
    assert _col(r, "2026-10-10T15:00:00", "is_holiday") == 0
    assert _col(r, "2026-10-10T15:00:00", "is_makeup_workday") == 1

    override = tmp_path / "override.csv"
    override.write_text("date,kind\n2026-10-01,makeup\n2026-11-01,holiday\n", encoding="utf-8")
    long_hours = int((datetime(2026, 11, 2) - start).total_seconds() // 3600)
    long_csv = tmp_path / "long.csv"
    _write_loads(long_csv, start, [80.0] * long_hours)
    over = load_lag_calendar_features(long_csv, lags=(1,), roll_windows=(1,), holiday_csv=override)
    assert _col(over, "2026-10-01T00:00:00", "is_holiday") == 0
    assert _col(over, "2026-10-01T00:00:00", "is_makeup_workday") == 1
    assert _col(over, "2026-11-01T00:00:00", "is_holiday") == 1
    assert _col(over, "2026-11-01T00:00:00", "is_makeup_workday") == 0


def test_weekend_and_monday_dow(tmp_path):
    start = datetime(2026, 9, 14)  # Monday
    csv = tmp_path / "week.csv"
    _write_loads(csv, start, [50.0] * (7 * 24))
    r = load_lag_calendar_features(csv, lags=(), roll_windows=())
    assert r["n_dropped"] == 0 and r["n_rows"] == 7 * 24
    dow_i = r["names"].index("dow")
    weekend_i = r["names"].index("is_weekend")
    for i, stamp in enumerate(r["timestamps"]):
        ts = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S")
        assert r["X"][i, r["names"].index("hour")] == ts.hour
        assert r["X"][i, dow_i] == ts.weekday()
        assert r["X"][i, weekend_i] == float(ts.weekday() >= 5)
        assert r["X"][i, r["names"].index("month")] == ts.month
    assert _col(r, "2026-09-14T00:00:00", "dow") == 0
    assert _col(r, "2026-09-14T00:00:00", "is_weekend") == 0
    assert _col(r, "2026-09-14T00:00:00", "hour_cos") == pytest.approx(1.0)
    assert _col(r, "2026-09-14T00:00:00", "dow_cos") == pytest.approx(1.0)
    assert _col(r, "2026-09-19T00:00:00", "dow") == 5  # Saturday
    assert _col(r, "2026-09-19T00:00:00", "is_weekend") == 1
    assert _col(r, "2026-09-20T00:00:00", "dow") == 6  # Sunday
    assert _col(r, "2026-09-20T00:00:00", "is_weekend") == 1


def test_warmup_dropped_on_demo_csv(tmp_path):
    stamps, load = load_series(DATA)
    assert stamps[0] == datetime(2026, 9, 1) and stamps[168] == datetime(2026, 9, 8)
    assert len(load) == 42 * 24
    regen = tmp_path / "regen.csv"
    write_csv(regen, synthetic_rows())
    assert regen.read_bytes() == DATA.read_bytes()
    r = load_lag_calendar_features(DATA)
    assert r["n_dropped"] == 168
    assert r["n_rows"] == len(load) - r["n_dropped"]
    assert r["timestamps"][0] == "2026-09-08T00:00:00"
    assert r["y"][0] == pytest.approx(load[168])
    names = r["names"]
    assert names == [
        "load_lag_1", "load_lag_24", "load_lag_168",
        "load_rollmean_24", "load_rollmean_168",
        "hour", "dow", "month", "is_weekend", "is_holiday", "is_makeup_workday",
        "hour_sin", "hour_cos", "dow_sin", "dow_cos",
    ]
    assert r["X"][0, names.index("load_lag_1")] == pytest.approx(load[167])
    assert r["X"][0, names.index("load_lag_24")] == pytest.approx(load[144])
    assert r["X"][0, names.index("load_lag_168")] == pytest.approx(load[0])
    assert r["X"][0, names.index("load_rollmean_24")] == pytest.approx(load[144:168].sum() / 24)
    assert r["X"][0, names.index("load_rollmean_168")] == pytest.approx(load[0:168].sum() / 168)
    assert abs(r["X"][0, names.index("load_rollmean_24")] - load[145:169].sum() / 24) > 1e-6
    assert r["n_holiday_rows"] == 240 and r["n_makeup_rows"] == 48
    again = load_lag_calendar_features(DATA, holiday_csv=TOOL / "examples" / "data" / "holiday_extra.csv")
    assert np.allclose(r["X"], again["X"]) and np.allclose(r["y"], again["y"])


def test_bad_inputs(tmp_path):
    gap = tmp_path / "gap.csv"
    gap.write_text("timestamp,load\n2026-09-01T00:00:00,1\n2026-09-01T02:00:00,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="1 hour"):
        load_series(gap)
    gap.write_text("timestamp,load\n2026-09-01T02:00:00,1\n2026-09-01T01:00:00,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="strictly increasing"):
        load_series(gap)
    gap.write_text("timestamp,load\n2026-09-01T00:00:00,nan\n2026-09-01T01:00:00,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="finite"):
        load_series(gap)
    gap.write_text("timestamp,load\n2026-09-01T00:30:00,1\n2026-09-01T01:30:00,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="on the hour"):
        load_series(gap)
    gap.write_text("date,hour,load\n2026-09-14,24,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hour"):
        load_series(gap)
    gap.write_text("time,kw\n2026-09-01T00:00:00,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="timestamp,load"):
        load_series(gap)
    short = tmp_path / "short.csv"
    _write_loads(short, datetime(2026, 9, 1), [1.0, 2.0, 3.0])
    with pytest.raises(ValueError, match="warmup"):
        load_lag_calendar_features(short)
    with pytest.raises(ValueError, match="positive"):
        load_lag_calendar_features(short, lags=(0,), roll_windows=(1,))
    with pytest.raises(ValueError, match="unique"):
        load_lag_calendar_features(short, lags=(1, 1), roll_windows=(1,))
    bad_kind = tmp_path / "kind.csv"
    bad_kind.write_text("date,kind\n2026-10-01,vacation\n", encoding="utf-8")
    with pytest.raises(ValueError, match="kind"):
        load_lag_calendar_features(short, lags=(1,), roll_windows=(1,), holiday_csv=bad_kind)
    dup = tmp_path / "dup.csv"
    dup.write_text("date,kind\n2026-11-02,holiday\n2026-11-02,makeup\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_holiday_calendar(dup)


def test_outputs_and_demo_script(tmp_path):
    out_csv = tmp_path / "features.csv"
    out_png = tmp_path / "features.png"
    result = load_lag_calendar_features(DATA, output_csv=out_csv, output_png=out_png)
    lines = out_csv.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("timestamp,load_lag_1,") and lines[0].endswith(",y")
    assert len(lines) == result["n_rows"] + 1
    assert out_png.stat().st_size > 0
    assert format_summary(result) == DEMO_SUMMARY
    proc = subprocess.run(
        [sys.executable, str(TOOL / "examples" / "run_demo.py")],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert DEMO_SUMMARY in proc.stdout
    assert "n_rows=840" in proc.stdout and "n_features=15" in proc.stdout
    assert "y_mean=477.4374" in proc.stdout
    assert "n_holiday_rows=240" in proc.stdout and "n_makeup_rows=48" in proc.stdout
    out_dir = TOOL / "examples" / "output"
    assert (out_dir / "load_lag_calendar_demo.csv").is_file()
    assert (out_dir / "load_lag_calendar_demo.png").is_file()
