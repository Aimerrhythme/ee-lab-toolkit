"""Generate the SYNTHETIC steel-plant style 15-min CSV (not the UCI data). Seed 20261215."""

from __future__ import annotations

from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent / "data" / "steel_sample.csv"


def main() -> None:
    rng = np.random.default_rng(20261215)
    rows = []
    # 14 days from Monday 2018-01-01, 15-min steps (96 per day)
    for day in range(14):
        dow = day % 7
        weekend = dow >= 5
        for k in range(96):
            hour = k / 4.0
            nsm = k * 900
            day_shift = 8 <= hour < 20 and not weekend
            shoulder = (6 <= hour < 8) or (20 <= hour < 22) or (8 <= hour < 20 and weekend)
            if day_shift and rng.random() > 0.08:
                load, p, pf = "Maximum_Load", rng.normal(68, 7), rng.uniform(0.965, 1.0)
            elif shoulder or day_shift:
                load, p, pf = "Medium_Load", rng.normal(28, 5), rng.uniform(0.86, 0.95)
            else:
                load, p, pf = "Light_Load", rng.normal(4.0, 0.8), rng.uniform(0.66, 0.80)
            p = max(round(float(p), 2), 0.5)
            q_lag, q_lead, pf_lag, pf_lead = 0.0, 0.0, 100.0, 100.0
            leading = load == "Light_Load" and hour < 5 and not weekend and rng.random() < 0.3
            if leading:
                pf_l = rng.uniform(0.85, 0.99)
                q_lead = round(p * np.tan(np.arccos(pf_l)), 2)
                pf_lead = round(pf_l * 100, 2)
            else:
                q_lag = round(p * np.tan(np.arccos(pf)), 2)
                pf_lag = round(pf * 100, 2)
            date = f"{1 + day:02d}/01/2018 {int(hour):02d}:{int(k % 4) * 15:02d}"
            rows.append(
                f"{date},{p:.2f},{q_lag:.2f},{q_lead:.2f},{pf_lag:.2f},{pf_lead:.2f},{nsm},"
                f"{'Weekend' if weekend else 'Weekday'},{['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][dow]},{load}"
            )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# SYNTHETIC steel-plant style sample (column names follow the UCI Steel Industry Energy Consumption layout); not real plant data.\n"
        "date,Usage_kWh,Lagging_Current_Reactive_Power_kVarh,Leading_Current_Reactive_Power_kVarh,"
        "Lagging_Current_Power_Factor,Leading_Current_Power_Factor,NSM,WeekStatus,Day_of_week,Load_Type\n"
    )
    OUT.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
