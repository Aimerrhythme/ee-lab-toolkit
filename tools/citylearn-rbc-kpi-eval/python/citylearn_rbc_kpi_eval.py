"""CityLearn-style TOU rule-based battery control (RBC) and demand-response KPIs.

Mirrors matlab/citylearn_rbc_kpi_eval.m. No citylearn package is needed.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

REQUIRED = ["hour", "building_id", "non_shiftable_load", "solar_generation", "electricity_pricing"]
HOURS_PER_DAY = 24

DEFAULTS = dict(
    capacity_kwh=8.0,
    power_kw=3.0,
    efficiency=0.95,
    soc_min=0.10,
    soc_max=0.90,
    soc_init=0.10,
    valley_price=0.30,
    peak_price=1.10,
)

KPI_NAMES = [
    "peak_net_load_kwh",
    "daily_peak_avg_kwh",
    "ramping_kwh",
    "load_factor",
    "electricity_cost",
    "carbon_emissions_kg",
    "import_energy_kwh",
    "export_energy_kwh",
    "battery_throughput_kwh",
    "equivalent_full_cycles",
]


def load_citylearn_csv(csv_path):
    """Read the long-format table. Returns dict with hours, buildings, matrices (n_hours x n_buildings)."""
    csv_path = Path(csv_path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV not found: {csv_path}")
    with csv_path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            raise ValueError(f"missing column(s): {', '.join(missing)}")
        rows = []
        for i, row in enumerate(reader, start=1):
            row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k is not None}
            if not any(row.values()):
                continue
            rec = {"hour": row["hour"], "building_id": row["building_id"]}
            for c in REQUIRED[2:] + (["carbon_intensity"] if "carbon_intensity" in header else []):
                s = row.get(c, "")
                if s in ("", None):
                    raise ValueError(f"empty value in column {c} at data row {i}")
                try:
                    rec[c] = float(s)
                except ValueError as e:
                    raise ValueError(f"non-numeric value in column {c} at data row {i}") from e
                if not math.isfinite(rec[c]):
                    raise ValueError(f"non-finite value in column {c} at data row {i}")
            try:
                rec["hour"] = int(float(rec["hour"]))
            except ValueError as e:
                raise ValueError(f"non-numeric hour at data row {i}") from e
            rows.append(rec)
    if not rows:
        raise ValueError("CSV has no data rows")

    buildings = []
    for r in rows:
        if r["building_id"] not in buildings:
            buildings.append(r["building_id"])
    hours = sorted({r["hour"] for r in rows})
    if hours != list(range(hours[0], hours[0] + len(hours))):
        raise ValueError("hour column must be a contiguous integer sequence")
    hidx = {h: k for k, h in enumerate(hours)}
    bidx = {b: k for k, b in enumerate(buildings)}
    nh, nb = len(hours), len(buildings)
    load = np.full((nh, nb), np.nan)
    solar = np.full((nh, nb), np.nan)
    price = np.full(nh, np.nan)
    carbon = np.full(nh, np.nan)
    has_carbon = "carbon_intensity" in header
    for r in rows:
        i, j = hidx[r["hour"]], bidx[r["building_id"]]
        if not math.isnan(load[i, j]):
            raise ValueError(f"duplicate row for hour {r['hour']} building {r['building_id']}")
        load[i, j] = r["non_shiftable_load"]
        solar[i, j] = r["solar_generation"]
        if np.isnan(price[i]):
            price[i] = r["electricity_pricing"]
        elif price[i] != r["electricity_pricing"]:
            raise ValueError(f"electricity_pricing differs between buildings at hour {r['hour']}")
        if has_carbon:
            if np.isnan(carbon[i]):
                carbon[i] = r["carbon_intensity"]
            elif carbon[i] != r["carbon_intensity"]:
                raise ValueError(f"carbon_intensity differs between buildings at hour {r['hour']}")
    if np.isnan(load).any() or np.isnan(solar).any():
        raise ValueError("every building must have a row for every hour")
    if (load < 0).any() or (solar < 0).any():
        raise ValueError("non_shiftable_load and solar_generation must be >= 0")
    if (price < 0).any():
        raise ValueError("electricity_pricing must be >= 0")
    if has_carbon and (carbon < 0).any():
        raise ValueError("carbon_intensity must be >= 0")
    return dict(hours=np.array(hours), buildings=buildings, load=load, solar=solar, price=price,
                carbon=carbon if has_carbon else None)


def rbc_battery(base_net, price, capacity_kwh, power_kw, efficiency, soc_min, soc_max, soc_init,
                valley_price, peak_price):
    """TOU rule-based controller for one building battery.

    base_net = load - PV (kWh per hour, >0 import). Positive battery power = charging.
    Rule per hour:
      1. valley price (price <= valley_price): charge from the grid, spread evenly over the rest of the valley block;
      2. peak price (price >= peak_price): discharge, spread evenly over the rest of the peak block, capped by the building net load
         (no battery export);
      3. otherwise (flat price): charge only from PV surplus, no discharge.
    Limits: power, SOC bounds, round-trip efficiency split as sqrt(efficiency) per direction.
    Returns (p_batt, soc) where soc[t] is the SOC at the end of hour t.
    """
    n = len(base_net)
    eta = math.sqrt(efficiency)
    p_batt = np.zeros(n)
    soc = np.zeros(n)
    e = soc_init * capacity_kwh

    def hours_left_in_block(t, inside):
        """Hours left in the current price block, including t.

        If the block is cut off by the end of the series, its length is estimated
        from the longest complete block of the same type, so the last hours do not
        charge or discharge at full power.
        """
        k = 0
        while t + k < n and inside(price[t + k]):
            k += 1
        if t + k < n:
            return max(k, 1)
        typical = 0
        i = 0
        while i < n:
            if inside(price[i]):
                j = i
                while j < n and inside(price[j]):
                    j += 1
                if i > 0 and j < n:
                    typical = max(typical, j - i)
                i = j
            else:
                i += 1
        b = 0
        while t - b - 1 >= 0 and inside(price[t - b - 1]):
            b += 1
        return max(k, typical - b, 1)

    for t in range(n):
        p = 0.0
        if price[t] <= valley_price:
            # spread the charge over the rest of this valley block (削峰填谷, avoids a new night peak)
            left = hours_left_in_block(t, lambda x: x <= valley_price)
            p = min(power_kw, max(0.0, soc_max * capacity_kwh - e) / eta / left)
        elif price[t] >= peak_price:
            # spread the discharge over the rest of this peak block, capped by the building net load
            if base_net[t] > 0:
                left = hours_left_in_block(t, lambda x: x >= peak_price)
                p = -min(power_kw, base_net[t], max(0.0, e - soc_min * capacity_kwh) * eta / left)
        else:
            surplus = max(0.0, -base_net[t])
            p = min(power_kw, surplus, max(0.0, soc_max * capacity_kwh - e) / eta)
        if p > 0:
            e += p * eta
        elif p < 0:
            e += p / eta
        e = min(max(e, soc_min * capacity_kwh), soc_max * capacity_kwh)
        p_batt[t] = p
        soc[t] = e / capacity_kwh
    return p_batt, soc


def compute_kpis(net, price, carbon, throughput_kwh, capacity_total_kwh):
    """Demand-response KPIs on a district net-load series (kWh per hour)."""
    net = np.asarray(net, dtype=float)
    n = len(net)
    imp = np.maximum(net, 0.0)
    peak = float(net.max())
    n_days = n // HOURS_PER_DAY
    if n_days >= 1:
        daily = [float(net[d * HOURS_PER_DAY:(d + 1) * HOURS_PER_DAY].max()) for d in range(n_days)]
        daily_peak_avg = float(np.mean(daily))
    else:
        daily_peak_avg = peak
    k = dict(
        peak_net_load_kwh=peak,
        daily_peak_avg_kwh=daily_peak_avg,
        ramping_kwh=float(np.sum(np.abs(np.diff(net)))),
        load_factor=float(net.mean() / peak) if peak > 0 else float("nan"),
        electricity_cost=float(np.sum(price * imp)),
        carbon_emissions_kg=float(np.sum(carbon * imp)) if carbon is not None else float("nan"),
        import_energy_kwh=float(imp.sum()),
        export_energy_kwh=float(np.maximum(-net, 0.0).sum()),
        battery_throughput_kwh=float(throughput_kwh),
        equivalent_full_cycles=float(throughput_kwh / (2.0 * capacity_total_kwh)) if capacity_total_kwh > 0 else 0.0,
    )
    return k


def _fmt(x, nd=6):
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "nan"
    return f"{x:.{nd}f}"


def citylearn_rbc_kpi_eval(csv_path, output_dir=None, **params):
    """Run the no-battery baseline and the TOU RBC on a CityLearn-style CSV and compute KPIs."""
    p = dict(DEFAULTS)
    for k, v in params.items():
        if k not in DEFAULTS:
            raise ValueError(f"unknown parameter: {k}")
        p[k] = float(v)
    if not (0 < p["efficiency"] <= 1):
        raise ValueError("efficiency must be in (0, 1]")
    if not (p["capacity_kwh"] > 0 and p["power_kw"] >= 0):
        raise ValueError("capacity_kwh must be > 0 and power_kw >= 0")
    if not (0 <= p["soc_min"] < p["soc_max"] <= 1):
        raise ValueError("need 0 <= soc_min < soc_max <= 1")
    if not (p["soc_min"] <= p["soc_init"] <= p["soc_max"]):
        raise ValueError("soc_init must be within [soc_min, soc_max]")
    if not (p["valley_price"] < p["peak_price"]):
        raise ValueError("valley_price must be < peak_price")

    d = load_citylearn_csv(csv_path)
    hours, price, carbon = d["hours"], d["price"], d["carbon"]
    nh, nb = d["load"].shape
    base_b = d["load"] - d["solar"]
    pb = np.zeros((nh, nb))
    soc = np.zeros((nh, nb))
    for j in range(nb):
        pb[:, j], soc[:, j] = rbc_battery(base_b[:, j], price, p["capacity_kwh"], p["power_kw"],
                                          p["efficiency"], p["soc_min"], p["soc_max"], p["soc_init"],
                                          p["valley_price"], p["peak_price"])
    rbc_b = base_b + pb
    base_net = base_b.sum(axis=1)
    rbc_net = rbc_b.sum(axis=1)
    p_total = pb.sum(axis=1)
    soc_mean = soc.mean(axis=1)
    throughput = float(np.abs(pb).sum())
    kpi_base = compute_kpis(base_net, price, carbon, 0.0, nb * p["capacity_kwh"])
    kpi_rbc = compute_kpis(rbc_net, price, carbon, throughput, nb * p["capacity_kwh"])

    kpi_rows = []
    for name in KPI_NAMES:
        b, r = kpi_base[name], kpi_rbc[name]
        ch = r - b
        pct = (r - b) / abs(b) * 100.0 if (b != 0 and math.isfinite(b)) else float("nan")
        if name in ("battery_throughput_kwh", "equivalent_full_cycles"):
            pct = float("nan")
        kpi_rows.append(dict(kpi=name, baseline=b, rbc=r, change=ch, change_pct=pct))

    per_building = []
    for j, bname in enumerate(d["buildings"]):
        per_building.append(dict(
            building_id=bname,
            baseline_peak_kwh=float(base_b[:, j].max()),
            rbc_peak_kwh=float(rbc_b[:, j].max()),
            baseline_cost=float(np.sum(price * np.maximum(base_b[:, j], 0.0))),
            rbc_cost=float(np.sum(price * np.maximum(rbc_b[:, j], 0.0))),
            throughput_kwh=float(np.abs(pb[:, j]).sum()),
            soc_end=float(soc[-1, j]),
        ))

    res = dict(n_hours=nh, n_buildings=nb, buildings=d["buildings"], params=p, hours=hours,
               hour_of_day=(hours - hours[0]) % HOURS_PER_DAY, price=price, carbon=carbon,
               load_total=d["load"].sum(axis=1), solar_total=d["solar"].sum(axis=1),
               baseline_net=base_net, rbc_net=rbc_net, battery_power=p_total, soc_mean=soc_mean,
               soc=soc, battery_power_buildings=pb, kpi_baseline=kpi_base, kpi_rbc=kpi_rbc,
               kpi_rows=kpi_rows, per_building=per_building, files=[])
    print_summary(res)
    if output_dir is None:
        return res
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_outputs(res, out)
    return res


def write_outputs(res, out: Path):
    hod = res["hour_of_day"]
    carbon = res["carbon"]
    with (out / "citylearn_rbc_timeseries.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["hour", "hour_of_day", "electricity_pricing", "carbon_intensity", "load_total_kwh",
                    "solar_total_kwh", "baseline_net_kwh", "battery_power_kwh", "rbc_net_kwh", "soc_mean"])
        for t in range(res["n_hours"]):
            w.writerow([int(res["hours"][t]), int(hod[t]), _fmt(res["price"][t]),
                        _fmt(carbon[t]) if carbon is not None else "nan",
                        _fmt(res["load_total"][t]), _fmt(res["solar_total"][t]), _fmt(res["baseline_net"][t]),
                        _fmt(res["battery_power"][t]), _fmt(res["rbc_net"][t]), _fmt(res["soc_mean"][t])])
    with (out / "citylearn_rbc_kpi.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["kpi", "baseline", "rbc", "change", "change_pct"])
        for r in res["kpi_rows"]:
            w.writerow([r["kpi"], _fmt(r["baseline"]), _fmt(r["rbc"]), _fmt(r["change"]), _fmt(r["change_pct"], 4)])
    with (out / "citylearn_rbc_buildings.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["building_id", "baseline_peak_kwh", "rbc_peak_kwh", "baseline_cost", "rbc_cost",
                    "throughput_kwh", "soc_end"])
        for r in res["per_building"]:
            w.writerow([r["building_id"], _fmt(r["baseline_peak_kwh"]), _fmt(r["rbc_peak_kwh"]),
                        _fmt(r["baseline_cost"]), _fmt(r["rbc_cost"]), _fmt(r["throughput_kwh"]), _fmt(r["soc_end"])])
    plot_results(res, out / "citylearn_rbc_kpi.png")
    res["files"] = ["citylearn_rbc_timeseries.csv", "citylearn_rbc_kpi.csv", "citylearn_rbc_buildings.csv",
                    "citylearn_rbc_kpi.png"]


def plot_results(res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = np.arange(res["n_hours"])
    fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
    ax[0].plot(t, res["baseline_net"], color="#888888", lw=1.2, label="Baseline (no battery)")
    ax[0].plot(t, res["rbc_net"], color="#1f77b4", lw=1.2, label="TOU rule-based control")
    ax[0].axhline(0, color="k", lw=0.6)
    ax[0].set_ylabel("District net load (kWh/h)")
    ax[0].set_title(f"CityLearn-style RBC vs baseline: {res['n_buildings']} buildings, {res['n_hours']} h")
    ax[0].legend(loc="upper right", fontsize=8)
    ax[0].grid(alpha=0.3)

    ax[1].plot(t, res["soc_mean"], color="#2ca02c", lw=1.4, label="Mean battery SOC")
    ax[1].axhline(res["params"]["soc_min"], color="#2ca02c", ls=":", lw=0.8)
    ax[1].axhline(res["params"]["soc_max"], color="#2ca02c", ls=":", lw=0.8)
    ax[1].set_ylabel("SOC (-)")
    ax[1].set_ylim(0, 1)
    axb = ax[1].twinx()
    axb.bar(t, res["battery_power"], color="#ff7f0e", alpha=0.35, width=0.9, label="Battery power (+ charge)")
    axb.set_ylabel("Battery power (kWh/h)")
    h1, l1 = ax[1].get_legend_handles_labels()
    h2, l2 = axb.get_legend_handles_labels()
    ax[1].legend(h1 + h2, l1 + l2, loc="upper right", fontsize=8)
    ax[1].grid(alpha=0.3)

    ax[2].step(t, res["price"], where="post", color="#d62728", lw=1.3, label="TOU price")
    ax[2].set_ylabel("Price (currency/kWh)")
    ax[2].set_xlabel("Hour")
    ax[2].legend(loc="upper right", fontsize=8)
    ax[2].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def print_summary(res):
    print(f"hours={res['n_hours']}  buildings={res['n_buildings']} ({', '.join(res['buildings'])})")
    p = res["params"]
    print(f"battery per building: capacity={p['capacity_kwh']:g} kWh  power={p['power_kw']:g} kW  "
          f"eff={p['efficiency']:g}  SOC [{p['soc_min']:g}, {p['soc_max']:g}]  init={p['soc_init']:g}")
    print(f"{'kpi':<24}{'baseline':>12}{'rbc':>12}{'change':>12}{'change%':>10}")
    for r in res["kpi_rows"]:
        pct = "     -" if math.isnan(r["change_pct"]) else f"{r['change_pct']:6.2f}"
        print(f"{r['kpi']:<24}{r['baseline']:12.4f}{r['rbc']:12.4f}{r['change']:12.4f}{pct:>10}")
