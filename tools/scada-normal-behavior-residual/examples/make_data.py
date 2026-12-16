"""Generate the SYNTHETIC CARE-to-Compare style wind-turbine SCADA sub-dataset. Seed 20261216.

Writes examples/data/scada_dataset_synth.csv (semicolon separated, CARE column layout) and
examples/data/event_info_synth.csv. Not the real CARE dataset.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data"
N_TRAIN_DAYS, N_PRED_DAYS = 42, 8
PER_DAY = 144  # 10-min samples


def main() -> None:
    rng = np.random.default_rng(20261216)
    n_train, n_pred = N_TRAIN_DAYS * PER_DAY, N_PRED_DAYS * PER_DAY
    n = n_train + n_pred
    t = np.arange(n)
    hours = t / 6.0

    # Wind speed: slow AR(1) in log space
    lw = np.zeros(n)
    lw[0] = np.log(7.5)
    for i in range(1, n):
        lw[i] = np.log(7.5) + 0.985 * (lw[i - 1] - np.log(7.5)) + rng.normal(0, 0.075)
    wind = np.clip(np.exp(lw), 0.5, 24.0)

    # Power curve (rated 2000 kW, cut-in 3, rated 12, cut-out 25)
    pc = np.clip((wind**3 - 3**3) / (12**3 - 3**3), 0, 1) * 2000
    power = np.where(wind < 3, rng.uniform(0, 5, n), pc + rng.normal(0, 25, n))
    power = np.clip(power, 0, 2050)
    gen_speed = np.where(wind < 3, 300 + 40 * wind, 700 + 800 * np.clip((wind - 3) / 9, 0, 1)) + rng.normal(0, 12, n)

    amb = 9 + 6 * np.sin(2 * np.pi * (hours - 9) / 24) + 4 * np.sin(2 * np.pi * t / (n)) + rng.normal(0, 0.4, n)

    status = np.zeros(n, dtype=int)

    def block(start, length, code, pw=None):
        status[start:start + length] = code
        if pw is not None:
            power[start:start + length] = pw

    # Training: a few stops / service / downtime intervals (not normal)
    for s, L, c in [(1500, 30, 2), (2600, 48, 4), (3900, 20, 3), (4700, 36, 2), (5400, 24, 1)]:
        block(s, L, c)
    # Prediction: normal status everywhere except a short service stop late in the window
    block(n_train + 1000, 18, 4)

    stopped = np.isin(status, [2, 3, 4])
    power[stopped] = rng.uniform(0, 8, stopped.sum())
    gen_speed[stopped] = rng.uniform(0, 60, stopped.sum())
    derated = status == 1
    power[derated] *= 0.6

    # Temperatures with first-order thermal lag
    nac = np.zeros(n)
    gear = np.zeros(n)
    nac[0], gear[0] = amb[0] + 8, amb[0] + 20
    for i in range(1, n):
        nac_t = amb[i] + 6 + 0.006 * power[i]
        gear_t = amb[i] + 18 + 0.017 * power[i] + 0.004 * gen_speed[i]
        nac[i] = nac[i - 1] + 0.25 * (nac_t - nac[i - 1]) + rng.normal(0, 0.25)
        gear[i] = gear[i - 1] + 0.15 * (gear_t - gear[i - 1]) + rng.normal(0, 0.25)

    # Event window in the prediction part: gearbox heating fault, extra temperature ramps up
    ev_start = n_train + 560
    ev_end = n_train + 900
    for i in range(ev_start, n):
        ramp = min(1.0, (i - ev_start + 1) / 120.0)
        if i <= ev_end + 60:
            gear[i] += 7.5 * ramp * (1.0 if i <= ev_end else max(0.0, 1 - (i - ev_end) / 60.0))

    t0 = datetime(2023, 1, 1)
    rows = []
    for i in range(n):
        ts = (t0 + timedelta(minutes=10 * i)).strftime("%Y-%m-%d %H:%M:%S")
        tt = "train" if i < n_train else "prediction"
        rows.append(
            f"{ts};0;{i};{tt};{status[i]};{wind[i]:.2f};{power[i]:.1f};{gen_speed[i]:.1f};"
            f"{amb[i]:.2f};{nac[i]:.2f};{gear[i]:.2f}"
        )
    DATA.mkdir(parents=True, exist_ok=True)
    head = (
        "# SYNTHETIC wind-turbine SCADA sub-dataset mimicking the CARE to Compare layout (semicolon separated, 10-min samples); not the real CARE dataset.\n"
        "# Columns: sensor_5_avg = generator speed (rpm), sensor_0_avg = ambient temperature, sensor_11_avg = nacelle temperature, sensor_12_avg = gearbox oil temperature (made-up mapping for teaching).\n"
        "time_stamp;asset_id;id;train_test;status_type_id;wind_speed_3_avg;power_30_avg;sensor_5_avg;sensor_0_avg;sensor_11_avg;sensor_12_avg\n"
    )
    (DATA / "scada_dataset_synth.csv").write_text(head + "\n".join(rows) + "\n", encoding="utf-8")

    es = (t0 + timedelta(minutes=10 * ev_start)).strftime("%Y-%m-%d %H:%M:%S")
    ee = (t0 + timedelta(minutes=10 * ev_end)).strftime("%Y-%m-%d %H:%M:%S")
    ev = (
        "# SYNTHETIC event info mimicking CARE event_info.csv; not the real CARE dataset.\n"
        "event_id;event_label;event_start;event_end;event_start_id;event_end_id;event_description;asset_id\n"
        f"9001;anomaly;{es};{ee};{ev_start};{ev_end};synthetic gearbox heating;0\n"
    )
    (DATA / "event_info_synth.csv").write_text(ev, encoding="utf-8")
    print(f"wrote {n} rows (train {n_train}, prediction {n_pred}); event ids {ev_start}..{ev_end}")


if __name__ == "__main__":
    main()
