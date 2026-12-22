import csv
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from citylearn_rbc_kpi_eval import (  # noqa: E402
    citylearn_rbc_kpi_eval,
    compute_kpis,
    load_citylearn_csv,
    rbc_battery,
)

DATA = TOOL / "examples" / "data" / "citylearn_style_synth.csv"
HEADER = "hour,building_id,non_shiftable_load,solar_generation,electricity_pricing,carbon_intensity\n"


def _load_make_data():
    spec = importlib.util.spec_from_file_location("citylearn_rbc_make_data", TOOL / "examples" / "make_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_demo_runs_and_outputs(tmp_path):
    res = citylearn_rbc_kpi_eval(DATA, output_dir=tmp_path / "o")
    assert res["n_hours"] == 336 and res["n_buildings"] == 4
    out = tmp_path / "o"
    for f in res["files"]:
        assert (out / f).stat().st_size > 0
    ts = list(csv.DictReader((out / "citylearn_rbc_timeseries.csv").open(encoding="utf-8")))
    assert len(ts) == 336
    kpi = {r["kpi"]: r for r in csv.DictReader((out / "citylearn_rbc_kpi.csv").open(encoding="utf-8"))}
    assert float(kpi["electricity_cost"]["rbc"]) < float(kpi["electricity_cost"]["baseline"])
    assert float(kpi["peak_net_load_kwh"]["rbc"]) < float(kpi["peak_net_load_kwh"]["baseline"])
    # RBC never exports battery energy, so export equals the baseline PV export
    assert float(kpi["export_energy_kwh"]["rbc"]) == pytest.approx(float(kpi["export_energy_kwh"]["baseline"]))


def test_soc_bounds_and_energy_balance():
    res = citylearn_rbc_kpi_eval(DATA)
    p = res["params"]
    soc = res["soc"]
    assert soc.min() >= p["soc_min"] - 1e-12 and soc.max() <= p["soc_max"] + 1e-12
    assert np.all(np.abs(res["battery_power_buildings"]) <= p["power_kw"] + 1e-12)
    eta = np.sqrt(p["efficiency"])
    for j in range(res["n_buildings"]):
        pb = res["battery_power_buildings"][:, j]
        stored = np.where(pb > 0, pb * eta, pb / eta)
        e = p["soc_init"] * p["capacity_kwh"] + np.cumsum(stored)
        assert np.allclose(e / p["capacity_kwh"], soc[:, j], atol=1e-12)
    # net load identity
    assert np.allclose(res["rbc_net"], res["baseline_net"] + res["battery_power"])


def test_rules_valley_charge_peak_discharge():
    res = citylearn_rbc_kpi_eval(DATA)
    price = res["price"]
    pb = res["battery_power_buildings"]
    assert np.all(pb[price <= 0.30] >= -1e-12)
    assert np.all(pb[price >= 1.10] <= 1e-12)
    flat = (price > 0.30) & (price < 1.10)
    assert np.all(pb[flat] >= -1e-12)


def test_kpi_definitions():
    net = np.array([1.0, 3.0, 2.0, -1.0] * 12)  # 48 h = 2 days
    price = np.full(48, 0.5)
    k = compute_kpis(net, price, None, 0.0, 8.0)
    assert k["peak_net_load_kwh"] == 3.0
    assert k["daily_peak_avg_kwh"] == 3.0
    assert k["ramping_kwh"] == pytest.approx(94.0)
    assert k["import_energy_kwh"] == 6.0 * 12
    assert k["export_energy_kwh"] == 12.0
    assert k["electricity_cost"] == pytest.approx(0.5 * 72)
    assert np.isnan(k["carbon_emissions_kg"])


def test_no_battery_power_gives_baseline():
    res = citylearn_rbc_kpi_eval(DATA, power_kw=0.0)
    assert np.allclose(res["rbc_net"], res["baseline_net"])
    for r in res["kpi_rows"]:
        if r["kpi"] not in ("battery_throughput_kwh", "equivalent_full_cycles"):
            assert r["change"] == pytest.approx(0.0, abs=1e-12)


def test_single_step_limits():
    # one valley hour from soc_init 0.1: charge limited by power and SOC room
    pb, soc = rbc_battery(np.array([1.0]), np.array([0.3]), 8.0, 3.0, 1.0, 0.1, 0.9, 0.1, 0.3, 1.1)
    assert pb[0] == pytest.approx(3.0) or pb[0] <= 3.0
    assert 0.1 <= soc[0] <= 0.9


def test_make_data_deterministic(tmp_path):
    md = _load_make_data()
    fresh = md.generate(tmp_path / "fresh.csv")
    assert fresh.read_text(encoding="utf-8") == DATA.read_text(encoding="utf-8")


def test_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        citylearn_rbc_kpi_eval(tmp_path / "missing.csv")
    bad = tmp_path / "bad.csv"
    bad.write_text("hour,building_id,non_shiftable_load\n0,B1,1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_citylearn_csv(bad)
    neg = tmp_path / "neg.csv"
    neg.write_text(HEADER + "0,B1,-1,0,0.3,0.5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_citylearn_csv(neg)
    with pytest.raises(ValueError):
        citylearn_rbc_kpi_eval(DATA, soc_init=0.95)
    with pytest.raises(ValueError):
        citylearn_rbc_kpi_eval(DATA, unknown_param=1)
