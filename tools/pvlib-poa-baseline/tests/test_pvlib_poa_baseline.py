"""Smoke tests for the pvlib-poa-baseline builtin chain.

``examples/make_data.py`` is loaded by file path under a unique module name
so a root-level pytest does not cache it as ``make_data``.
"""

from __future__ import annotations

import importlib.util
import math
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from pvlib_poa_baseline import (  # noqa: E402
    SOLAR_CONSTANT,
    absolute_airmass,
    cell_temperature,
    clearsky_ineichen,
    compare_with_pvlib,
    extraterrestrial_dni,
    load_weather,
    poa_components,
    pvlib_poa_baseline,
    pvwatts_dc,
    relative_airmass,
    site_pressure_pa,
    solar_position,
    sun_angles,
)

DATA = TOOL / "examples" / "data" / "clearsky_weather.csv"
DEMO = dict(
    lat=30.0, lon=120.0, tz_offset_hours=8.0, altitude=10.0,
    surface_tilt=30.0, surface_azimuth=180.0, linke_turbidity=3.0,
    albedo=0.2, pdc0=5000.0, gamma_pdc=-0.004, transposition="haydavies",
)


def _noon(result, day):
    idx = np.flatnonzero(np.asarray(result["dates"]) == day)
    return int(idx[np.argmin(np.abs(result["hour_local"][idx] - 12.0))])


def test_sun_angles_noon_and_morning():
    zenith, azimuth, elevation = sun_angles(30.0, 10.0, 0.0)
    assert float(zenith) == pytest.approx(20.0)
    assert float(azimuth) == pytest.approx(180.0)
    assert float(elevation) == pytest.approx(70.0)
    zenith_s, azimuth_s, _ = sun_angles(-30.0, 0.0, 0.0)
    assert float(zenith_s) == pytest.approx(30.0)
    assert float(azimuth_s) == pytest.approx(0.0)
    _, azimuth_am, _ = sun_angles(40.0, 0.0, -15.0)
    assert 0.0 < float(azimuth_am) < 180.0


def test_solar_noon_tracks_declination_and_equation_of_time():
    june = solar_position(172, 12.0, 30.0, 120.0, 8.0)
    assert float(june["hour_angle_deg"]) == pytest.approx(float(june["equation_of_time_min"]) / 4.0)
    assert float(june["zenith_deg"]) == pytest.approx(abs(30.0 - float(june["declination_deg"])), abs=0.2)
    assert abs(float(june["azimuth_deg"]) - 180.0) < 5.0
    tropics = solar_position(172, 12.0, 10.0, 120.0, 8.0)
    assert float(tropics["declination_deg"]) > 10.0
    assert min(float(tropics["azimuth_deg"]), 360.0 - float(tropics["azimuth_deg"])) < 8.0
    night = solar_position(172, 0.0, 30.0, 120.0, 8.0)
    assert float(night["zenith_deg"]) > 90.0


def test_spencer_dni_and_kasten_airmass():
    summer = float(extraterrestrial_dni(182))
    winter = float(extraterrestrial_dni(3))
    assert winter > summer
    assert 1320.0 < summer < 1420.0 and 1320.0 < winter < 1420.0
    # doy 1 -> day angle 0, so only the cos terms of Spencer's series survive
    assert float(extraterrestrial_dni(1, SOLAR_CONSTANT)) == pytest.approx(
        SOLAR_CONSTANT * (1.00011 + 0.034221 + 0.000719)
    )
    overhead = float(relative_airmass(0.0))
    assert overhead == pytest.approx(1.0, abs=1e-3)
    assert math.isnan(float(relative_airmass(95.0)))
    assert site_pressure_pa(0.0) == pytest.approx(101325.0, rel=1e-3)
    assert float(absolute_airmass(2.0, 0.0)) == pytest.approx(2.0 * site_pressure_pa(0.0) / 101325.0)


def test_ineichen_published_coefficients_and_night():
    ghi, dni, dhi = clearsky_ineichen(30.0, 1.5, 2.0, 0.0, 1364.0, False)
    cos_z = math.cos(math.radians(30.0))
    trans = math.exp(-0.0387 * 1.5 * (1.0 + 1.0 * (2.0 - 1.0)))
    expect_ghi = 0.868 * 1364.0 * cos_z * trans
    bnci = 1364.0 * (0.664 + 0.163) * math.exp(-0.09 * 1.5 * (2.0 - 1.0))
    factor = 1.0 - (0.1 - 0.2 * math.exp(-2.0)) / (0.1 + 0.882)
    expect_dni = min(bnci, expect_ghi * factor / cos_z)
    assert float(ghi) == pytest.approx(expect_ghi)
    assert float(dni) == pytest.approx(expect_dni)
    assert float(dhi) == pytest.approx(expect_ghi - expect_dni * cos_z)
    night = clearsky_ineichen(100.0, 1.0, 3.0, 0.0, 1364.0)
    assert float(night[0]) == 0.0 and float(night[1]) == 0.0 and float(night[2]) == 0.0


def test_poa_identities_and_pvwatts_stc():
    tilt = 30.0
    view_sky = 0.5 * (1.0 + math.cos(math.radians(tilt)))
    view_ground = 0.5 * (1.0 - math.cos(math.radians(tilt)))
    iso = poa_components(tilt, 180.0, 40.0, 180.0, 800.0, 900.0, 200.0, 1360.0, 0.2, "isotropic")
    assert float(iso["poa_sky"]) == pytest.approx(200.0 * view_sky)
    assert float(iso["poa_ground"]) == pytest.approx(800.0 * 0.2 * view_ground)
    dark = poa_components(tilt, 180.0, 40.0, 180.0, 800.0, 0.0, 200.0, 1360.0, 0.2, "haydavies")
    assert float(dark["poa_sky"]) == pytest.approx(float(iso["poa_sky"]))
    facing = poa_components(30.0, 180.0, 30.0, 180.0, 900.0, 1000.0, 150.0, 1360.0, 0.2, "haydavies")
    assert float(facing["cos_aoi"]) == pytest.approx(1.0, abs=1e-9)
    assert float(facing["poa_direct"]) == pytest.approx(1000.0)
    assert float(facing["poa_sky"]) > 150.0 * view_sky
    behind = poa_components(90.0, 0.0, 45.0, 180.0, 600.0, 800.0, 100.0, 1360.0, 0.2, "haydavies")
    assert float(behind["cos_aoi"]) < 0.0
    assert float(behind["poa_direct"]) == pytest.approx(0.0)
    flat = poa_components(0.0, 180.0, 25.0, 170.0, 700.0, 850.0, 120.0, 1360.0, 0.2, "isotropic")
    assert float(flat["poa_ground"]) == pytest.approx(0.0)
    assert float(flat["poa_sky"]) == pytest.approx(120.0)
    assert pvwatts_dc(1000.0, 25.0, 5000.0, -0.004) == pytest.approx(5000.0)
    assert pvwatts_dc(1000.0, 45.0, 5000.0, -0.004) == pytest.approx(4600.0)
    assert pvwatts_dc(0.0, 25.0, 5000.0, -0.004) == pytest.approx(0.0)
    assert pvwatts_dc(1000.0, 300.0, 5000.0, -0.004) == pytest.approx(0.0)
    assert float(cell_temperature(0.0, 22.0, 2.0)) == pytest.approx(22.0)
    hot = float(cell_temperature(1000.0, 25.0, 2.0))
    assert hot > 25.0


def test_synthetic_days_and_outputs(tmp_path):
    result = pvlib_poa_baseline(DATA, output_csv=tmp_path / "out.csv", output_png=tmp_path / "out.png", **DEMO)
    assert result["n"] == 48
    assert result["engine"] == "builtin"
    june = _noon(result, "2026-06-21")
    december = _noon(result, "2026-12-21")
    assert result["ghi"][0] == pytest.approx(0.0)
    assert result["p_dc_w"][0] == pytest.approx(0.0)
    assert result["p_dc_w"][june] > 3000.0
    assert 4.0 < result["zenith_deg"][june] < 9.0
    beam_horizontal = result["dni"][december] * np.cos(np.deg2rad(result["apparent_zenith_deg"][december]))
    assert result["poa_direct"][december] > beam_horizontal
    assert result["energy_wh"][1] < result["energy_wh"][0]
    daytime = result["apparent_zenith_deg"] <= 90.0
    closure = result["dni"] * np.cos(np.deg2rad(result["apparent_zenith_deg"])) + result["dhi"]
    assert np.allclose(result["ghi"][daytime], closure[daytime], atol=1e-6)
    text = (tmp_path / "out.csv").read_text(encoding="utf-8")
    assert text.startswith("date,hour,zenith_deg")
    assert len(text.splitlines()) == 49
    assert (tmp_path / "out.png").stat().st_size > 1000
    assert "n=48 transposition=haydavies engine=builtin" in result["summary"]
    assert "noon 2026-06-21" in result["summary"]
    assert "noon 2026-12-21" in result["summary"]


def test_make_data_is_loaded_by_unique_module_name(tmp_path):
    assert "make_data" not in sys.modules
    script = TOOL / "examples" / "make_data.py"
    spec = importlib.util.spec_from_file_location("pvlib_poa_baseline_make_data", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.__name__ == "pvlib_poa_baseline_make_data"
    assert "make_data" not in sys.modules
    written = module.write_csv(tmp_path / "weather.csv")
    committed = DATA.read_text(encoding="utf-8")
    assert written.read_text(encoding="utf-8") == committed
    dates, hours, _, _ = load_weather(written)
    assert dates[0] == "2026-06-21" and float(hours[12]) == pytest.approx(12.0)
    assert len(dates) == 48


def test_invalid_inputs(tmp_path):
    with pytest.raises(ValueError, match="surface_tilt"):
        pvlib_poa_baseline(DATA, surface_tilt=-1)
    with pytest.raises(ValueError, match="albedo"):
        pvlib_poa_baseline(DATA, albedo=1.2)
    with pytest.raises(ValueError, match="transposition"):
        pvlib_poa_baseline(DATA, transposition="perez")
    with pytest.raises(ValueError, match="engine"):
        pvlib_poa_baseline(DATA, engine="spa")
    empty = tmp_path / "empty.csv"
    empty.write_text("date,hour,temp_air_c,wind_speed_mps\n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        load_weather(empty)
    bad = tmp_path / "bad.csv"
    bad.write_text("date,hour,temp_air_c,wind_speed_mps\n2026-06-21,0,20,-1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="wind"):
        load_weather(bad)
    with pytest.raises(ValueError, match="linke_turbidity"):
        clearsky_ineichen(30.0, 1.5, 0.0, 0.0, 1364.0)


def test_optional_pvlib_matches_builtin_components():
    pytest.importorskip("pvlib")
    gaps = compare_with_pvlib()
    assert gaps["ghi"] < 1e-6
    assert gaps["dni"] < 1e-6
    assert gaps["dhi"] < 1e-6
    assert gaps["poa_global"] < 1e-4
    assert gaps["poa_isotropic"] < 1e-4
    assert gaps["temp_cell"] < 1e-6
    assert gaps["p_dc"] < 1e-4


def test_optional_pvlib_engine_runs():
    pytest.importorskip("pvlib")
    result = pvlib_poa_baseline(DATA, engine="pvlib", **DEMO)
    june = _noon(result, "2026-06-21")
    assert result["engine"] == "pvlib"
    assert np.isfinite(result["p_dc_w"]).all()
    assert result["p_dc_w"][june] > 3000.0
    assert math.isnan(float(result["declination_deg"][june]))


def test_run_demo_script():
    completed = subprocess.run(
        [sys.executable, str(TOOL / "examples" / "run_demo.py")],
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert "n=48 transposition=haydavies engine=builtin" in completed.stdout
    assert "noon 2026-06-21" in completed.stdout
    figure = TOOL / "examples" / "output" / "pvlib_poa_baseline_demo.png"
    table = TOOL / "examples" / "output" / "pvlib_poa_baseline_demo.csv"
    assert figure.is_file() and figure.stat().st_size > 1000
    assert table.is_file()
