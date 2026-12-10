"""Solar position, clear-sky POA irradiance, and a PVWatts-style DC baseline.

The builtin chain does not import pvlib. It follows the same published
models that pvlib documents, with a short NOAA solar position instead of
NREL SPA:

- solar geometry: NOAA low-accuracy equations (fractional year, equation of
  time, declination, hour angle, zenith, azimuth clockwise from north) and
  the NOAA refraction correction
- relative airmass: Kasten & Young (1989); pressure from the standard
  atmosphere used by pvlib ``alt2pres``; absolute airmass ``AM * P/101325``
- extraterrestrial DNI: Spencer (1971), solar constant 1366.1 W/m^2
- clear sky: Ineichen & Perez (2002), Perez enhancement off unless requested
- transposition: Hay & Davies (1980) or isotropic sky, plus isotropic ground
- cell temperature: Sandia Array Performance Model, open-rack glass/polymer
- DC power: PVWatts v5 equation. POA global is used as effective irradiance
  (no incidence-angle modifier, spectral loss, soiling, or inverter)

``engine="pvlib"`` repeats the chain with pvlib's SPA solar position when
that package is installed.

Angles are degrees. Azimuth is clockwise from north (0 north, 90 east,
180 south). ``hour`` in the CSV is local standard time, not solar time.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

SOLAR_CONSTANT = 1366.1
RB_ZENITH_FLOOR = 0.01745
TEMP_A = -3.56
TEMP_B = -0.075
TEMP_DELTA = 3.0
REQUIRED_COLUMNS = ("date", "hour", "temp_air_c", "wind_speed_mps")
TRANSPOSITIONS = ("haydavies", "isotropic")
ENGINES = ("builtin", "pvlib")


def _float_array(*values):
    arrays = [np.asarray(v, dtype=float) for v in values]
    return np.broadcast_arrays(*arrays)


def refraction_deg(elevation_deg):
    """NOAA refraction in degrees, added to geometric elevation."""
    elev = np.asarray(elevation_deg, dtype=float)
    flat = np.ravel(elev)
    out = np.zeros(flat.shape, dtype=float)
    mid = (flat > -0.575) & (flat <= 5.0)
    high = (flat > 5.0) & (flat <= 85.0)
    low = flat <= -0.575
    if np.any(mid):
        e = flat[mid]
        out[mid] = (1735.0 + e * (-518.2 + e * (103.4 + e * (-12.79 + e * 0.711)))) / 3600.0
    if np.any(high):
        te = np.tan(np.deg2rad(flat[high]))
        out[high] = (58.1 / te - 0.07 / te**3 + 0.000086 / te**5) / 3600.0
    if np.any(low):
        te = np.tan(np.deg2rad(np.clip(flat[low], -89.0, -0.575)))
        out[low] = (-20.774 / te) / 3600.0
    return out.reshape(elev.shape)


def sun_angles(lat_deg, declination_deg, hour_angle_deg):
    """Geometric zenith, azimuth from north, and elevation."""
    lat, decl, ha = _float_array(
        np.deg2rad(lat_deg), np.deg2rad(declination_deg), np.deg2rad(hour_angle_deg)
    )
    cos_zen = np.sin(lat) * np.sin(decl) + np.cos(lat) * np.cos(decl) * np.cos(ha)
    zenith = np.rad2deg(np.arccos(np.clip(cos_zen, -1.0, 1.0)))
    azimuth = np.rad2deg(np.arctan2(
        np.sin(ha), np.cos(ha) * np.sin(lat) - np.tan(decl) * np.cos(lat)
    )) + 180.0
    azimuth = np.mod(azimuth, 360.0)
    return zenith, azimuth, 90.0 - zenith


def solar_position(doy, hour_local, lat_deg, lon_deg, tz_offset_hours):
    """NOAA solar position. ``hour_local`` is clock time in ``tz_offset_hours`` (east of UTC)."""
    doy_a, hour = _float_array(doy, hour_local)
    gamma = 2.0 * np.pi / 365.0 * (doy_a - 1.0 + (hour - 12.0) / 24.0)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * np.cos(gamma)
        - 0.032077 * np.sin(gamma)
        - 0.014615 * np.cos(2.0 * gamma)
        - 0.040849 * np.sin(2.0 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * np.cos(gamma)
        + 0.070257 * np.sin(gamma)
        - 0.006758 * np.cos(2.0 * gamma)
        + 0.000907 * np.sin(2.0 * gamma)
        - 0.002697 * np.cos(3.0 * gamma)
        + 0.00148 * np.sin(3.0 * gamma)
    )
    solar_min = hour * 60.0 + eqtime + 4.0 * (float(lon_deg) - 15.0 * float(tz_offset_hours))
    hour_angle = solar_min / 4.0 - 180.0
    decl_deg = np.rad2deg(decl)
    zenith, azimuth, elevation = sun_angles(lat_deg, decl_deg, hour_angle)
    apparent_elevation = elevation + refraction_deg(elevation)
    return {
        "zenith_deg": zenith,
        "apparent_zenith_deg": 90.0 - apparent_elevation,
        "azimuth_deg": azimuth,
        "elevation_deg": elevation,
        "declination_deg": decl_deg,
        "hour_angle_deg": hour_angle,
        "equation_of_time_min": eqtime,
    }


def extraterrestrial_dni(doy, solar_constant=SOLAR_CONSTANT):
    """Spencer (1971) extraterrestrial normal irradiance, W/m^2."""
    day = np.asarray(doy, dtype=float)
    angle = (2.0 * np.pi / 365.0) * (day - 1.0)
    ratio = (
        1.00011
        + 0.034221 * np.cos(angle)
        + 0.00128 * np.sin(angle)
        + 0.000719 * np.cos(2.0 * angle)
        + 7.7e-5 * np.sin(2.0 * angle)
    )
    return float(solar_constant) * ratio


def site_pressure_pa(altitude_m):
    """Standard-atmosphere pressure (Pa) from altitude (m)."""
    altitude = float(altitude_m)
    return 100.0 * ((44331.514 - altitude) / 11880.516) ** (1.0 / 0.1902632)


def relative_airmass(apparent_zenith_deg):
    """Kasten & Young (1989). NaN when the apparent zenith is above 90 degrees."""
    zenith = np.asarray(apparent_zenith_deg, dtype=float)
    am = np.full(zenith.shape, np.nan, dtype=float)
    ok = np.isfinite(zenith) & (zenith <= 90.0)
    if np.any(ok):
        z = np.where(ok, zenith, 0.0)
        am_ok = 1.0 / (
            np.cos(np.deg2rad(z)) + 0.50572 * (6.07995 + (90.0 - z)) ** (-1.6364)
        )
        am = np.where(ok, am_ok, np.nan)
    return am


def absolute_airmass(airmass_relative, altitude_m):
    return np.asarray(airmass_relative, dtype=float) * site_pressure_pa(altitude_m) / 101325.0


def clearsky_ineichen(
    apparent_zenith_deg,
    airmass_absolute,
    linke_turbidity,
    altitude_m,
    dni_extra,
    perez_enhancement=False,
):
    """Ineichen & Perez clear-sky GHI, DNI, and DHI. Night is forced to zero."""
    zenith, airmass, turbidity, extra = _float_array(
        apparent_zenith_deg, airmass_absolute, linke_turbidity, dni_extra
    )
    if np.any(turbidity <= 0) or not np.all(np.isfinite(turbidity)):
        raise ValueError("linke_turbidity must be positive")
    altitude = float(altitude_m)
    cos_z = np.maximum(np.cos(np.deg2rad(zenith)), 0.0)
    fh1 = np.exp(-altitude / 8000.0)
    fh2 = np.exp(-altitude / 1250.0)
    cg1 = 5.09e-5 * altitude + 0.868
    cg2 = 3.92e-5 * altitude + 0.0387
    trans = np.exp(-cg2 * airmass * (fh1 + fh2 * (turbidity - 1.0)))
    if perez_enhancement:
        trans = trans * np.exp(0.01 * np.power(airmass, 1.8))
    trans = np.where(np.isfinite(trans), np.maximum(trans, 0.0), 0.0)
    ghi = cg1 * extra * cos_z * trans
    beam_index = (0.664 + 0.163 / fh1) * np.exp(-0.09 * airmass * (turbidity - 1.0))
    beam_index = np.where(np.isfinite(beam_index), np.maximum(beam_index, 0.0), 0.0)
    bnci = extra * beam_index
    factor = 1.0 - (0.1 - 0.2 * np.exp(-turbidity)) / (0.1 + 0.882 / fh1)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = factor / cos_z
    ratio = np.where(cos_z > 0.0, ratio, 0.0)
    ratio = np.clip(np.where(np.isfinite(ratio), ratio, 0.0), 0.0, 1e20)
    dni = np.minimum(bnci, ghi * ratio)
    dhi = ghi - dni * cos_z
    night = (~np.isfinite(zenith)) | (zenith > 90.0) | (~np.isfinite(airmass))
    ghi = np.where(night, 0.0, ghi)
    dni = np.where(night, 0.0, dni)
    dhi = np.where(night, 0.0, dhi)
    return ghi, dni, dhi


def poa_components(
    surface_tilt,
    surface_azimuth,
    solar_zenith,
    solar_azimuth,
    ghi,
    dni,
    dhi,
    dni_extra,
    albedo=0.2,
    model="haydavies",
):
    """Direct, sky, and ground POA irradiance. ``model`` is haydavies or isotropic."""
    name = str(model).lower()
    if name not in TRANSPOSITIONS:
        raise ValueError("transposition must be 'haydavies' or 'isotropic'")
    tilt, saz, zenith, az, ghi_a, dni_a, dhi_a, extra, alb = _float_array(
        surface_tilt, surface_azimuth, solar_zenith, solar_azimuth, ghi, dni, dhi, dni_extra, albedo
    )
    if np.any(extra <= 0) or not np.all(np.isfinite(extra)):
        raise ValueError("dni_extra must be positive")
    if np.any((alb < 0) | (alb > 1)):
        raise ValueError("albedo must be in [0, 1]")
    cos_aoi = (
        np.cos(np.deg2rad(tilt)) * np.cos(np.deg2rad(zenith))
        + np.sin(np.deg2rad(tilt)) * np.sin(np.deg2rad(zenith)) * np.cos(np.deg2rad(az - saz))
    )
    cos_aoi = np.clip(cos_aoi, -1.0, 1.0)
    sky_view = 0.5 * (1.0 + np.cos(np.deg2rad(tilt)))
    ground_view = 0.5 * (1.0 - np.cos(np.deg2rad(tilt)))
    poa_direct = dni_a * np.maximum(cos_aoi, 0.0)
    poa_ground = ghi_a * alb * ground_view
    if name == "isotropic":
        poa_sky = dhi_a * sky_view
    else:
        rb = np.maximum(cos_aoi, 0.0) / np.maximum(np.cos(np.deg2rad(zenith)), RB_ZENITH_FLOOR)
        anisotropy = dni_a / extra
        poa_sky = np.maximum(dhi_a * (1.0 - anisotropy) * sky_view, 0.0) + np.maximum(
            dhi_a * anisotropy * rb, 0.0
        )
    up = np.isfinite(zenith) & (zenith <= 90.0)
    poa_direct = np.where(up, poa_direct, 0.0)
    poa_sky = np.where(up, poa_sky, 0.0)
    poa_ground = np.where(up, poa_ground, 0.0)
    return {
        "aoi_deg": np.rad2deg(np.arccos(cos_aoi)),
        "cos_aoi": cos_aoi,
        "poa_direct": poa_direct,
        "poa_sky": poa_sky,
        "poa_ground": poa_ground,
        "poa_global": poa_direct + poa_sky + poa_ground,
        "model": name,
    }


def cell_temperature(poa_global, temp_air, wind_speed, a=TEMP_A, b=TEMP_B, delta_t=TEMP_DELTA):
    """Sandia cell temperature, degrees C. Defaults are open-rack glass/polymer."""
    poa, air, wind = _float_array(poa_global, temp_air, wind_speed)
    back = poa * np.exp(float(a) + float(b) * wind) + air
    return back + poa / 1000.0 * float(delta_t)


def pvwatts_dc(poa_effective, temp_cell, pdc0, gamma_pdc=-0.004, temp_ref=25.0):
    """PVWatts v5 DC power in W. Non-positive irradiance and negative power become 0."""
    poa, cell = _float_array(poa_effective, temp_cell)
    power = poa * 0.001 * float(pdc0) * (1.0 + float(gamma_pdc) * (cell - float(temp_ref)))
    power = np.where(poa > 0.0, power, 0.0)
    return np.maximum(power, 0.0)


def load_weather(csv_path):
    """Read ``date,hour,temp_air_c,wind_speed_mps``. ``hour`` is local standard time."""
    dates, hours, temps, winds = [], [], [], []
    with open(csv_path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or any(name not in reader.fieldnames for name in REQUIRED_COLUMNS):
            raise ValueError(
                "expected columns date,hour,temp_air_c,wind_speed_mps"
            )
        for row in reader:
            if row is None or all(not str(row.get(name, "")).strip() for name in REQUIRED_COLUMNS):
                continue
            try:
                day = row["date"].strip()
                date.fromisoformat(day)
                hour = float(row["hour"])
                temp = float(row["temp_air_c"])
                wind = float(row["wind_speed_mps"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"bad row {row}: {exc}") from exc
            if not (0.0 <= hour <= 24.0) or not np.isfinite(temp) or not np.isfinite(wind) or wind < 0:
                raise ValueError(f"invalid hour, temperature, or wind in row {row}")
            dates.append(day)
            hours.append(hour)
            temps.append(temp)
            winds.append(wind)
    if not dates:
        raise ValueError("empty CSV")
    return dates, np.asarray(hours), np.asarray(temps), np.asarray(winds)


def _check_site(lat, lon, tz_offset_hours, altitude, surface_tilt, surface_azimuth,
                linke_turbidity, albedo, pdc0, solar_constant, transposition, engine):
    if not -90.0 <= float(lat) <= 90.0:
        raise ValueError("lat must be in [-90, 90]")
    if not -180.0 <= float(lon) <= 180.0:
        raise ValueError("lon must be in [-180, 180]")
    if not -12.0 <= float(tz_offset_hours) <= 14.0:
        raise ValueError("tz_offset_hours must be in [-12, 14]")
    if not -500.0 <= float(altitude) < 8000.0:
        raise ValueError("altitude must be in [-500, 8000)")
    if not 0.0 <= float(surface_tilt) <= 180.0:
        raise ValueError("surface_tilt must be in [0, 180]")
    if not 0.0 <= float(surface_azimuth) <= 360.0:
        raise ValueError("surface_azimuth must be in [0, 360]")
    if float(linke_turbidity) <= 0:
        raise ValueError("linke_turbidity must be positive")
    if not 0.0 <= float(albedo) <= 1.0:
        raise ValueError("albedo must be in [0, 1]")
    if float(pdc0) < 0 or float(solar_constant) <= 0:
        raise ValueError("pdc0 must be >= 0 and solar_constant must be positive")
    if transposition not in TRANSPOSITIONS:
        raise ValueError("transposition must be 'haydavies' or 'isotropic'")
    if engine not in ENGINES:
        raise ValueError("engine must be 'builtin' or 'pvlib'")


def _day_of_year(dates):
    return np.asarray([date.fromisoformat(day).timetuple().tm_yday for day in dates], dtype=float)


def _interval_hours(hours):
    if len(hours) < 2:
        return 1.0
    step = np.diff(np.sort(np.asarray(hours, dtype=float)))
    step = step[step > 0]
    if step.size == 0:
        return 1.0
    return float(np.median(step))


def _energy_by_day(dates, hours, power):
    order = list(dict.fromkeys(dates))
    energies = []
    for day in order:
        mask = np.asarray([item == day for item in dates])
        energies.append(float(np.sum(power[mask]) * _interval_hours(hours[mask])))
    return order, np.asarray(energies, dtype=float)


def _run_pvlib(dates, hours, temp_air, wind, lat, lon, tz_offset_hours, altitude,
               surface_tilt, surface_azimuth, linke_turbidity, albedo, pdc0, gamma_pdc,
               temp_ref, temp_a, temp_b, temp_delta, transposition, perez_enhancement,
               solar_constant):
    try:
        import pandas as pd
        import pvlib
    except ImportError as exc:
        raise ImportError("pvlib is not installed; use engine='builtin'") from exc
    if float(tz_offset_hours) != int(tz_offset_hours):
        raise ValueError("engine='pvlib' needs a whole-hour tz_offset_hours")
    # pvlib treats an integer tz as hours east of UTC and maps it to Etc/GMT.
    location = pvlib.location.Location(lat, lon, tz=int(tz_offset_hours), altitude=altitude)
    stamps = []
    for day, hour in zip(dates, hours):
        year, month, day_n = (int(part) for part in day.split("-"))
        stamps.append(datetime(year, month, day_n) + timedelta(hours=float(hour)))
    index = pd.DatetimeIndex(stamps).tz_localize(location.tz)
    solar = location.get_solarposition(index)
    dni_extra = np.asarray(
        pvlib.irradiance.get_extra_radiation(index, solar_constant=solar_constant), dtype=float
    )
    clear = location.get_clearsky(
        index,
        model="ineichen",
        solar_position=solar,
        dni_extra=dni_extra,
        linke_turbidity=linke_turbidity,
        perez_enhancement=bool(perez_enhancement),
    )
    total = pvlib.irradiance.get_total_irradiance(
        surface_tilt,
        surface_azimuth,
        solar["apparent_zenith"],
        solar["azimuth"],
        clear["dni"],
        clear["ghi"],
        clear["dhi"],
        dni_extra=dni_extra,
        albedo=albedo,
        model=transposition,
    )
    poa = np.asarray(total["poa_global"], dtype=float)
    cell = np.asarray(
        pvlib.temperature.sapm_cell(poa, temp_air, wind, temp_a, temp_b, temp_delta), dtype=float
    )
    power = np.maximum(np.asarray(
        pvlib.pvsystem.pvwatts_dc(poa, cell, pdc0, gamma_pdc, temp_ref=temp_ref), dtype=float
    ), 0.0)
    power = np.where(poa > 0.0, power, 0.0)
    return {
        "zenith_deg": np.asarray(solar["zenith"], dtype=float),
        "apparent_zenith_deg": np.asarray(solar["apparent_zenith"], dtype=float),
        "azimuth_deg": np.asarray(solar["azimuth"], dtype=float),
        "elevation_deg": np.asarray(solar["elevation"], dtype=float),
        "equation_of_time_min": np.asarray(solar["equation_of_time"], dtype=float),
        "dni_extra": dni_extra,
        "ghi": np.asarray(clear["ghi"], dtype=float),
        "dni": np.asarray(clear["dni"], dtype=float),
        "dhi": np.asarray(clear["dhi"], dtype=float),
        "aoi_deg": np.asarray(pvlib.irradiance.aoi(
            surface_tilt, surface_azimuth, solar["apparent_zenith"], solar["azimuth"]
        ), dtype=float),
        "poa_direct": np.asarray(total["poa_direct"], dtype=float),
        "poa_sky": np.asarray(total["poa_sky_diffuse"], dtype=float),
        "poa_ground": np.asarray(total["poa_ground_diffuse"], dtype=float),
        "poa_global": poa,
        "temp_cell_c": cell,
        "p_dc_w": power,
    }


def pvlib_poa_baseline(
    csv_path,
    lat=30.0,
    lon=120.0,
    tz_offset_hours=8.0,
    altitude=10.0,
    surface_tilt=30.0,
    surface_azimuth=180.0,
    linke_turbidity=3.0,
    albedo=0.2,
    pdc0=5000.0,
    gamma_pdc=-0.004,
    temp_ref=25.0,
    temp_a=TEMP_A,
    temp_b=TEMP_B,
    temp_delta=TEMP_DELTA,
    transposition="haydavies",
    perez_enhancement=False,
    solar_constant=SOLAR_CONSTANT,
    engine="builtin",
    output_csv=None,
    output_png=None,
    show=False,
):
    """Clear-sky POA irradiance and DC power for every weather row."""
    transposition = str(transposition).lower()
    engine = str(engine).lower()
    _check_site(
        lat, lon, tz_offset_hours, altitude, surface_tilt, surface_azimuth,
        linke_turbidity, albedo, pdc0, solar_constant, transposition, engine,
    )
    dates, hours, temp_air, wind = load_weather(csv_path)
    doy = _day_of_year(dates)
    sun = solar_position(doy, hours, lat, lon, tz_offset_hours)
    dni_extra = extraterrestrial_dni(doy, solar_constant)
    airmass_rel = relative_airmass(sun["apparent_zenith_deg"])
    airmass_abs = absolute_airmass(airmass_rel, altitude)
    ghi, dni, dhi = clearsky_ineichen(
        sun["apparent_zenith_deg"], airmass_abs, linke_turbidity, altitude, dni_extra, perez_enhancement
    )
    poa = poa_components(
        surface_tilt, surface_azimuth, sun["apparent_zenith_deg"], sun["azimuth_deg"],
        ghi, dni, dhi, dni_extra, albedo, transposition,
    )
    cell = cell_temperature(poa["poa_global"], temp_air, wind, temp_a, temp_b, temp_delta)
    power = pvwatts_dc(poa["poa_global"], cell, pdc0, gamma_pdc, temp_ref)
    result = {
        "dates": dates,
        "hour_local": hours,
        "temp_air_c": temp_air,
        "wind_speed_mps": wind,
        "doy": doy,
        "dni_extra": dni_extra,
        "airmass_relative": airmass_rel,
        "airmass_absolute": airmass_abs,
        "ghi": ghi,
        "dni": dni,
        "dhi": dhi,
        "temp_cell_c": cell,
        "p_dc_w": power,
        "n": len(dates),
        "lat": float(lat),
        "lon": float(lon),
        "tz_offset_hours": float(tz_offset_hours),
        "altitude": float(altitude),
        "surface_tilt": float(surface_tilt),
        "surface_azimuth": float(surface_azimuth),
        "linke_turbidity": float(linke_turbidity),
        "albedo": float(albedo),
        "pdc0": float(pdc0),
        "gamma_pdc": float(gamma_pdc),
        "transposition": transposition,
        "engine": engine,
        **sun,
        **poa,
    }
    if engine == "pvlib":
        replaced = _run_pvlib(
            dates, hours, temp_air, wind, lat, lon, tz_offset_hours, altitude,
            surface_tilt, surface_azimuth, linke_turbidity, albedo, pdc0, gamma_pdc,
            temp_ref, temp_a, temp_b, temp_delta, transposition, perez_enhancement, solar_constant,
        )
        result.update(replaced)
        result["declination_deg"] = np.full(len(dates), np.nan)
        result["hour_angle_deg"] = np.full(len(dates), np.nan)
    energy_dates, energy_wh = _energy_by_day(dates, hours, result["p_dc_w"])
    result["energy_dates"] = energy_dates
    result["energy_wh"] = energy_wh
    result["summary"] = format_summary(result)
    if output_csv:
        _write_csv(output_csv, result)
    if output_png or show:
        _plot(result, output_png, show)
    return result


def format_summary(result):
    lines = [
        f"n={result['n']} transposition={result['transposition']} engine={result['engine']}",
        (
            f"site lat={result['lat']:.2f} lon={result['lon']:.2f} "
            f"tilt={result['surface_tilt']:.1f} surface_azimuth={result['surface_azimuth']:.1f}"
        ),
    ]
    dates = result["dates"]
    hours = np.asarray(result["hour_local"], dtype=float)
    for day, energy in zip(result["energy_dates"], result["energy_wh"]):
        idx = np.flatnonzero(np.asarray(dates) == day)
        i = int(idx[np.argmin(np.abs(hours[idx] - 12.0))])
        lines.append(
            f"noon {day} zenith={result['zenith_deg'][i]:.2f} azimuth={result['azimuth_deg'][i]:.1f} "
            f"ghi={result['ghi'][i]:.1f} dni={result['dni'][i]:.1f} dhi={result['dhi'][i]:.1f} "
            f"poa={result['poa_global'][i]:.1f} direct={result['poa_direct'][i]:.1f} "
            f"sky={result['poa_sky'][i]:.1f} ground={result['poa_ground'][i]:.1f} "
            f"tcell={result['temp_cell_c'][i]:.2f} p_dc_w={result['p_dc_w'][i]:.1f}"
        )
        lines.append(f"day_energy_wh {day}={float(energy):.1f}")
    return "\n".join(lines)


def compare_with_pvlib():
    """Max absolute difference versus pvlib on one shared clear-sky point.

    Raises ``ImportError`` when pvlib is not installed. Solar position is not
    compared: both sides receive the same zenith, azimuth, and airmass.
    """
    try:
        import pvlib
    except ImportError as exc:
        raise ImportError("pvlib is not installed; the builtin engine does not need it") from exc
    zenith, azimuth, tilt, surface_az = 30.0, 180.0, 30.0, 180.0
    airmass, turbidity, altitude, extra = 1.5, 3.0, 10.0, 1361.0
    ghi, dni, dhi = clearsky_ineichen(zenith, airmass, turbidity, altitude, extra, False)
    ref = pvlib.clearsky.ineichen(zenith, airmass, turbidity, altitude, extra, False)
    poa = poa_components(tilt, surface_az, zenith, azimuth, ghi, dni, dhi, extra, 0.2, "haydavies")
    total = pvlib.irradiance.get_total_irradiance(
        tilt, surface_az, zenith, azimuth, dni, ghi, dhi, dni_extra=extra, albedo=0.2, model="haydavies"
    )
    iso = poa_components(tilt, surface_az, zenith, azimuth, ghi, dni, dhi, extra, 0.2, "isotropic")
    total_iso = pvlib.irradiance.get_total_irradiance(
        tilt, surface_az, zenith, azimuth, dni, ghi, dhi, dni_extra=extra, albedo=0.2, model="isotropic"
    )
    cell = float(cell_temperature(float(poa["poa_global"]), 25.0, 2.0))
    cell_ref = float(pvlib.temperature.sapm_cell(
        float(poa["poa_global"]), 25.0, 2.0, TEMP_A, TEMP_B, TEMP_DELTA
    ))
    power = float(pvwatts_dc(float(poa["poa_global"]), cell, 5000.0, -0.004))
    power_ref = float(pvlib.pvsystem.pvwatts_dc(float(poa["poa_global"]), cell, 5000.0, -0.004))
    def gap(left, right):
        return float(np.max(np.abs(np.asarray(left, dtype=float) - np.asarray(right, dtype=float))))
    return {
        "ghi": gap(ghi, ref["ghi"]),
        "dni": gap(dni, ref["dni"]),
        "dhi": gap(dhi, ref["dhi"]),
        "poa_global": gap(poa["poa_global"], total["poa_global"]),
        "poa_isotropic": gap(iso["poa_global"], total_iso["poa_global"]),
        "temp_cell": abs(cell - cell_ref),
        "p_dc": abs(power - power_ref),
    }


def _write_csv(path, result):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = [
        "date", "hour", "zenith_deg", "apparent_zenith_deg", "azimuth_deg",
        "ghi", "dni", "dhi", "aoi_deg", "poa_direct", "poa_sky", "poa_ground",
        "poa_global", "temp_cell_c", "p_dc_w",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for i, day in enumerate(result["dates"]):
            writer.writerow([
                day,
                f"{result['hour_local'][i]:.4f}",
                f"{result['zenith_deg'][i]:.4f}",
                f"{result['apparent_zenith_deg'][i]:.4f}",
                f"{result['azimuth_deg'][i]:.4f}",
                f"{result['ghi'][i]:.4f}",
                f"{result['dni'][i]:.4f}",
                f"{result['dhi'][i]:.4f}",
                f"{result['aoi_deg'][i]:.4f}",
                f"{result['poa_direct'][i]:.4f}",
                f"{result['poa_sky'][i]:.4f}",
                f"{result['poa_ground'][i]:.4f}",
                f"{result['poa_global'][i]:.4f}",
                f"{result['temp_cell_c'][i]:.4f}",
                f"{result['p_dc_w'][i]:.4f}",
            ])


def _plot(result, output_png, show):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    colors = ("tab:orange", "tab:blue", "tab:green", "tab:purple")
    for n, day in enumerate(result["energy_dates"]):
        mask = np.asarray(result["dates"]) == day
        order = np.argsort(result["hour_local"][mask])
        hour = result["hour_local"][mask][order]
        color = colors[n % len(colors)]
        axes[0].plot(hour, result["ghi"][mask][order], color=color, ls="--", lw=1.2, label=f"GHI {day}")
        axes[0].plot(hour, result["poa_global"][mask][order], color=color, lw=1.6, label=f"POA {day}")
        axes[1].plot(hour, result["p_dc_w"][mask][order], color=color, lw=1.6, label=f"Pdc {day}")
    axes[0].set(xlabel="local hour", ylabel="irradiance (W/m$^2$)", title="Clear-sky GHI and POA")
    axes[1].set(xlabel="local hour", ylabel="DC power (W)", title="PVWatts DC baseline")
    axes[0].legend(fontsize=8)
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    if output_png:
        path = Path(output_png)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=120)
    if show:
        plt.show()
    plt.close(fig)
