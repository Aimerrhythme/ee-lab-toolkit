"""Smoke tests for the duck-curve / evening-ramp tool."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
DATA = TOOL / "examples" / "data" / "opsd_like_hourly.csv"
sys.path.insert(0, str(TOOL / "python"))

from opsd_duck_curve_ramp import (  # noqa: E402
    day_metrics,
    opsd_duck_curve_ramp,
    resolve_columns,
)


def test_resolve_opsd_style_and_plain_columns():
    header = ["utc_timestamp", "cet_cest_timestamp", "DE_load_actual_entsoe_transparency",
              "DE_solar_generation_actual", "DE_wind_generation_actual"]
    cols = resolve_columns(header)
    assert cols == {
        "time": "cet_cest_timestamp",
        "load": "DE_load_actual_entsoe_transparency",
        "solar": "DE_solar_generation_actual",
        "wind": "DE_wind_generation_actual",
    }
    assert resolve_columns(header, time_col="utc_timestamp")["time"] == "utc_timestamp"
    assert resolve_columns(["timestamp", "load", "solar", "wind"])["load"] == "load"
    with pytest.raises(ValueError):
        resolve_columns(["timestamp", "load", "solar"])


def test_day_metrics_on_hand_made_day():
    load = np.full(24, 100.0)
    solar = np.zeros(24)
    solar[10:17] = [20, 40, 60, 70, 60, 40, 20]
    wind = np.zeros(24)
    load[18:22] = [130, 160, 150, 120]
    m = day_metrics(load, solar, wind)
    np.testing.assert_allclose(m["net"], load - solar - wind)
    assert m["midday_min_mw"] == 30.0 and m["midday_min_hour"] == 13
    assert m["evening_peak_mw"] == 160.0 and m["evening_peak_hour"] == 19
    assert m["duck_depth_mw"] == 130.0
    # 1 h: 16->17 is 80->100 (+20), 17->18 100->130 (+30), 18->19 +30 -> first wins
    assert m["ramp_1h_mw"] == 30.0 and m["ramp_1h_start_hour"] == 17
    # 3 h: 16->19 is 80->160 (+80)
    assert m["ramp_3h_mw"] == 80.0 and m["ramp_3h_start_hour"] == 16


def test_demo_sample_shows_spring_summer_duck():
    res = opsd_duck_curve_ramp(DATA, make_plot=False)
    assert len(res["daily"]) == 56 and res["skipped_days"] == []
    by = {r["season"]: r for r in res["summary"]}
    assert list(by) == ["winter", "spring", "summer", "autumn"]
    assert all(r["n_days"] == 14 for r in by.values())
    assert by["spring"]["duck_depth_mw"] > by["winter"]["duck_depth_mw"]
    assert by["summer"]["ramp_3h_mean_mw"] > by["winter"]["ramp_3h_mean_mw"]
    for r in res["daily"]:
        assert 15 <= r["ramp_1h_start_hour"] <= 20
        assert 15 <= r["ramp_3h_start_hour"] <= 18
        assert r["ramp_3h_mw"] >= r["ramp_1h_mw"] or r["ramp_3h_mw"] > 0
    assert len(res["profile"]) == 4 * 24


def test_incomplete_days_are_skipped(tmp_path):
    path = tmp_path / "toy.csv"
    lines = ["timestamp,load,solar,wind"]
    for day in ["2020-06-01", "2020-06-02", "2020-06-03"]:
        for h in range(24):
            if day == "2020-06-02" and h == 5:
                continue  # missing hour
            lines.append(f"{day} {h:02d}:00,{100 + h},{0},{10}")
    lines.append("2020-06-03 07:00,1,1,1")  # duplicated hour
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = opsd_duck_curve_ramp(path, make_plot=False)
    assert [r["date"] for r in res["daily"]] == ["2020-06-01"]
    assert res["skipped_days"] == ["2020-06-02", "2020-06-03"]
    assert res["summary"][0]["season"] == "summer"


def test_writes_csv_outputs(tmp_path):
    res = opsd_duck_curve_ramp(DATA, output_dir=tmp_path, make_plot=False)
    daily = (tmp_path / "daily_ramp.csv").read_text(encoding="utf-8").splitlines()
    assert daily[0].startswith("date,season,renewable_share_pct")
    assert len(daily) == 57
    summary = (tmp_path / "season_summary.csv").read_text(encoding="utf-8").splitlines()
    assert len(summary) == 5 and summary[1].startswith("winter,14,")
    assert set(res["outputs"]) == {"daily", "profile", "summary"}
