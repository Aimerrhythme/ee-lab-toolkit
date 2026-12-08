"""Smoke tests for ashrae-meter-weather-loader."""

from __future__ import annotations

import math
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib
import pytest

matplotlib.use("Agg")

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))
sys.path.insert(0, str(TOOL / "examples"))

from ashrae_meter_weather_loader import (  # noqa: E402
    ashrae_meter_weather_loader,
    format_hours,
    parse_timestamp_hours,
)
import synthesize_sample  # noqa: E402

DATA = TOOL / "examples" / "data"
TRAIN = DATA / "train.csv"
BUILDING = DATA / "building_metadata.csv"
WEATHER = DATA / "weather_train.csv"

DEMO_SUMMARY = "\n".join([
    "n_rows=504 n_buildings=6 n_sites=3 n_series=7",
    "utc_offset_hours: site0=-5 site1=+0 site2=-7",
    "weather_missing_cells_before=33 interpolated=22 median_filled=11 after=0 absent_weather_rows=1",
    "building_missing: year_built=1 (fill 1998) floor_count=1 (fill 3)",
    "meter_reading_mean=45.1919 log1p_mean=3.5745",
    "mem_before_bytes=111384 mem_after_bytes=32809 mem_ratio=0.2946",
])

WBUILD = "site_id,building_id,primary_use,square_feet,year_built,floor_count\n0,0,Office,1000,2000,2\n5,1,Office,2000,1990,1\n"


def _run(tmp_path, train, building=WBUILD, weather=None, **kw):
    t = tmp_path / "train.csv"
    b = tmp_path / "building.csv"
    w = tmp_path / "weather.csv"
    t.write_text(train, encoding="utf-8")
    b.write_text(building, encoding="utf-8")
    if weather is None:
        weather = ("site_id,timestamp,air_temperature,cloud_coverage,dew_temperature,precip_depth_1_hr,"
                   "sea_level_pressure,wind_direction,wind_speed\n"
                   "0,2016-01-01 05:00:00,10,1,5,0,1010,0,1\n5,2016-01-01 00:00:00,20,2,15,0,1011,90,2\n")
    w.write_text(weather, encoding="utf-8")
    return ashrae_meter_weather_loader(t, b, w, **kw)


def _col(res, i, name):
    return res["columns"][name][i]


def test_calendar_roundtrip():
    for s in ("2016-01-01 00:00:00", "2016-02-29 23:00:00", "2017-12-31 05:00:00", "2000-03-01 01:00:00"):
        assert format_hours(parse_timestamp_hours(s)) == s
        assert format_hours(parse_timestamp_hours(s.replace(" ", "T"))) == s
    a = parse_timestamp_hours("2016-03-01 00:00:00")
    b = parse_timestamp_hours("2016-02-28 00:00:00")
    assert a - b == 48  # 2016 is a leap year


def test_timezone_shift_uses_site_offset(tmp_path):
    # site 0 offset -5: weather UTC 05:00 -> local 00:00. site 5 offset 0: UTC == local.
    train = ("building_id,meter,timestamp,meter_reading\n"
             "0,0,2016-01-01 00:00:00,1\n1,0,2016-01-01 00:00:00,1\n")
    res = _run(tmp_path, train)
    assert _col(res, 0, "site_id") == 0 and _col(res, 0, "air_temperature") == 10
    assert _col(res, 1, "site_id") == 5 and _col(res, 1, "air_temperature") == 20
    assert _col(res, 0, "was_missing_air_temperature") == 0


def test_demo_timezone_alignment_site0():
    res = ashrae_meter_weather_loader(TRAIN, BUILDING, WEATHER)
    # weather file: site 0 UTC 2016-01-01 05:00 has air_temperature 3.7 -> local 00:00
    cols = res["columns"]
    for i in range(res["n_rows"]):
        if cols["site_id"][i] == 0 and cols["timestamp_local"][i] == "2016-01-01 00:00:00":
            assert cols["air_temperature"][i] == pytest.approx(3.7)
            break
    else:
        pytest.fail("row not found")


def _weather_series(site, values, start=datetime(2016, 1, 1)):
    lines = ["site_id,timestamp,air_temperature,cloud_coverage,dew_temperature,precip_depth_1_hr,"
             "sea_level_pressure,wind_direction,wind_speed"]
    for k, v in enumerate(values):
        ts = (start + timedelta(hours=k)).strftime("%Y-%m-%d %H:%M:%S")
        lines.append(f"{site},{ts},0,{v},0,0,1000,0,0")
    return "\n".join(lines) + "\n"


def _train_hours(building, n, start=datetime(2016, 1, 1)):
    lines = ["building_id,meter,timestamp,meter_reading"]
    for k in range(n):
        ts = (start + timedelta(hours=k)).strftime("%Y-%m-%d %H:%M:%S")
        lines.append(f"{building},0,{ts},5")
    return "\n".join(lines) + "\n"


def test_short_gap_linear_long_gap_median_edge_median(tmp_path):
    building = "site_id,building_id,primary_use,square_feet,year_built,floor_count\n5,1,Office,2000,1990,1\n"
    # site 5 offset 0. observed cloud: 0, 3, ?, ?, 9, ?, ?, ?, ?, 4, 8 ... leading gap at none
    vals = ["0", "3", "", "", "9", "", "", "", "", "4", "8", "6"]
    res = _run(tmp_path, _train_hours(1, 12), building, _weather_series(5, vals), max_gap_hours=3)
    c = res["columns"]["cloud_coverage"]
    flag = res["columns"]["was_missing_cloud_coverage"]
    assert c[2] == pytest.approx(5.0) and c[3] == pytest.approx(7.0)   # between 3 and 9, 3 steps
    assert flag[2] == 1 and flag[3] == 1 and flag[1] == 0
    observed = [0, 3, 9, 4, 8, 6]
    med = sorted(observed)[2:4]
    site_med = (med[0] + med[1]) / 2  # 5
    assert c[5:9] == [pytest.approx(site_med)] * 4                    # gap of 4 > 3 -> median
    assert res["weather_interpolated"] == 2 and res["weather_fallback_filled"] == 4


def test_leading_gap_and_absent_row(tmp_path):
    building = "site_id,building_id,primary_use,square_feet,year_built,floor_count\n5,1,Office,2000,1990,1\n"
    weather = _weather_series(5, ["", "2", "4", "6", "8"])
    # drop the row for hour 2 entirely
    lines = weather.splitlines()
    weather = "\n".join(l for i, l in enumerate(lines) if i != 3) + "\n"
    res = _run(tmp_path, _train_hours(1, 5), building, weather)
    c = res["columns"]["cloud_coverage"]
    assert c[0] == pytest.approx(6.0)            # leading edge -> median of 2,6,8 (hour 2 row dropped)
    assert c[2] == pytest.approx(4.0)            # absent interior row -> linear between 2 and 6
    assert res["weather_absent_rows"] == 1
    assert res["columns"]["was_missing_cloud_coverage"][:3] == [1, 0, 1]


def test_precip_minus_one_is_missing(tmp_path):
    building = "site_id,building_id,primary_use,square_feet,year_built,floor_count\n5,1,Office,2000,1990,1\n"
    weather = ("site_id,timestamp,air_temperature,cloud_coverage,dew_temperature,precip_depth_1_hr,"
               "sea_level_pressure,wind_direction,wind_speed\n"
               "5,2016-01-01 00:00:00,0,0,0,0,1000,0,0\n"
               "5,2016-01-01 01:00:00,0,0,0,-1,1000,0,0\n"
               "5,2016-01-01 02:00:00,0,0,0,6,1000,0,0\n")
    res = _run(tmp_path, _train_hours(1, 3), building, weather)
    assert res["columns"]["precip_depth_1_hr"][1] == pytest.approx(3.0)
    assert res["columns"]["was_missing_precip_depth_1_hr"] == [0, 1, 0]
    keep = _run(tmp_path, _train_hours(1, 3), building, weather, precip_minus_one_is_missing=False)
    assert keep["columns"]["precip_depth_1_hr"][1] == -1
    assert keep["columns"]["was_missing_precip_depth_1_hr"] == [0, 0, 0]


def test_log1p_and_building_fill():
    res = ashrae_meter_weather_loader(TRAIN, BUILDING, WEATHER)
    cols = res["columns"]
    for y, ly in zip(cols["meter_reading"], cols["meter_reading_log1p"]):
        assert ly == pytest.approx(math.log1p(y))
    # building 1 floor_count empty -> median of 4, 6, 2, 3, 1 = 3; building 2 year_built empty -> 1998
    for i in range(res["n_rows"]):
        if cols["building_id"][i] == 1:
            assert cols["floor_count"][i] == 3 and cols["was_missing_floor_count"][i] == 1
        if cols["building_id"][i] == 2:
            assert cols["year_built"][i] == 1998 and cols["was_missing_year_built"][i] == 1
        if cols["building_id"][i] == 0:
            assert cols["was_missing_floor_count"][i] == 0 and cols["was_missing_year_built"][i] == 0


def test_compression_estimate():
    res = ashrae_meter_weather_loader(TRAIN, BUILDING, WEATHER)
    table = {r["column"]: r for r in res["compression"]}
    assert table["building_id"]["after_dtype"] == "int8"
    assert table["square_feet"]["after_dtype"] == "int16"
    assert table["meter_reading"]["after_dtype"] == "float32"
    assert table["primary_use"]["after_dtype"] == "category(int8)"
    assert res["mem_after_bytes"] < res["mem_before_bytes"]
    assert sum(r["after_bytes"] for r in res["compression"]) == res["mem_after_bytes"]


def test_bad_inputs(tmp_path):
    ok_train = "building_id,meter,timestamp,meter_reading\n0,0,2016-01-01 00:00:00,1\n"
    with pytest.raises(ValueError, match="not in building_metadata"):
        _run(tmp_path, ok_train.replace("0,0,2016", "9,0,2016"))
    with pytest.raises(ValueError, match="negative"):
        _run(tmp_path, ok_train.replace(",1\n", ",-3\n"))
    with pytest.raises(ValueError, match="on the hour"):
        _run(tmp_path, ok_train.replace("00:00:00", "00:30:00"))
    with pytest.raises(ValueError, match="duplicate meter row"):
        _run(tmp_path, ok_train + "0,0,2016-01-01 00:00:00,2\n")
    with pytest.raises(ValueError, match="missing columns"):
        _run(tmp_path, "a,b\n1,2\n")
    with pytest.raises(ValueError, match="max_gap_hours"):
        _run(tmp_path, ok_train, max_gap_hours=-1)
    off = tmp_path / "off.csv"
    off.write_text("site_id,utc_offset_hours\n0,3\n", encoding="utf-8")
    res = _run(tmp_path, ok_train, offset_csv=off)
    # site 0 offset now +3: weather UTC 05:00 -> local 08:00, so local 00:00 has no weather -> filled
    assert res["offsets"][0] == 3
    assert _col(res, 0, "was_missing_air_temperature") == 1


def test_demo_script_and_sample_reproducible(tmp_path):
    regen = tmp_path
    files = synthesize_sample.build_files()
    for name, text in files.items():
        assert (DATA / name).read_text(encoding="utf-8") == text
    proc = subprocess.run([sys.executable, str(TOOL / "examples" / "run_demo.py")],
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    assert DEMO_SUMMARY in proc.stdout
    out = TOOL / "examples" / "output"
    assert (out / "ashrae_modeling_table.csv").is_file()
    assert (out / "ashrae_meter_weather_demo.png").stat().st_size > 0
    header = (out / "ashrae_modeling_table.csv").read_text(encoding="utf-8").splitlines()
    assert header[0].startswith("timestamp_local,building_id,meter,site_id,primary_use")
    assert len(header) == 505
