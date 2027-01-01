"""Closed-loop DC motor speed-step logger with classical PI baselines.

Teaching stand-in for a Gym Electric Motor (GEM) style speed-control episode:
a linear DC motor, a saturated PI speed loop, and a shared reference/load
schedule. Records current, speed and voltage, then scores each schedule
segment with overshoot, rise time, settling time, steady-state error and IAE.

This module does not import gym-electric-motor. The plant equations match the
usual separately excited DC motor model used by that environment, integrated
with fixed-step RK4 so the MATLAB port can follow the same arithmetic.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

DEFAULT_MOTOR = {
    "R": 1.0,
    "L": 0.005,
    "Ke": 0.1,
    "Kt": 0.1,
    "J": 0.002,
    "B": 1.0e-4,
    "u_max": 24.0,
}

TRAJ_COLUMNS = [
    "controller",
    "t_s",
    "w_ref_rad_s",
    "load_torque_nm",
    "speed_rad_s",
    "current_a",
    "voltage_v",
    "error_rad_s",
]

METRIC_COLUMNS = [
    "controller",
    "segment",
    "kind",
    "t_start_s",
    "t_end_s",
    "ref_rad_s",
    "load_torque_nm",
    "overshoot_pct",
    "rise_time_s",
    "settling_time_s",
    "ss_error_rad_s",
    "iae_rad",
    "peak_abs_current_a",
    "peak_dev_rad_s",
]


def load_schedule(path):
    """Read time_s, speed_ref_rad_s, load_torque_nm. Rows must be time-sorted."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        required = {"time_s", "speed_ref_rad_s", "load_torque_nm"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise ValueError("schedule CSV needs columns time_s, speed_ref_rad_s, load_torque_nm")
        for row in reader:
            rows.append(
                (
                    float(row["time_s"]),
                    float(row["speed_ref_rad_s"]),
                    float(row["load_torque_nm"]),
                )
            )
    if len(rows) < 2:
        raise ValueError("schedule needs at least two events")
    times = [r[0] for r in rows]
    if any(times[i] > times[i + 1] for i in range(len(times) - 1)):
        raise ValueError("schedule times must be non-decreasing")
    if times[0] > 0:
        raise ValueError("schedule must start at or before t = 0")
    return rows


def load_controllers(path):
    """Read name, kp, ki."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        required = {"name", "kp", "ki"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise ValueError("controller CSV needs columns name, kp, ki")
        for row in reader:
            name = str(row["name"]).strip()
            if not name:
                raise ValueError("controller name is empty")
            rows.append({"name": name, "kp": float(row["kp"]), "ki": float(row["ki"])})
    if not rows:
        raise ValueError("controller CSV is empty")
    return rows


def _event_at(schedule, t):
    ref = schedule[0][1]
    load = schedule[0][2]
    for te, r, ld in schedule:
        if te <= t + 1e-12:
            ref, load = r, ld
        else:
            break
    return ref, load


def _rk4_step(i, w, u, load, dt, motor):
    R, L, Ke, Kt, J, B = motor["R"], motor["L"], motor["Ke"], motor["Kt"], motor["J"], motor["B"]

    def deriv(ii, ww):
        di = (u - R * ii - Ke * ww) / L
        dw = (Kt * ii - B * ww - load) / J
        return di, dw

    k1i, k1w = deriv(i, w)
    k2i, k2w = deriv(i + 0.5 * dt * k1i, w + 0.5 * dt * k1w)
    k3i, k3w = deriv(i + 0.5 * dt * k2i, w + 0.5 * dt * k2w)
    k4i, k4w = deriv(i + dt * k3i, w + dt * k3w)
    i_next = i + (dt / 6.0) * (k1i + 2.0 * k2i + 2.0 * k3i + k4i)
    w_next = w + (dt / 6.0) * (k1w + 2.0 * k2w + 2.0 * k3w + k4w)
    return i_next, w_next


def simulate_pi(schedule, kp, ki, motor=None, t_end=3.0, dt=0.001):
    """Simulate one PI speed loop. Returns dict of arrays sampled on [0, t_end]."""
    if dt <= 0 or t_end <= 0:
        raise ValueError("dt and t_end must be positive")
    m = dict(DEFAULT_MOTOR)
    if motor:
        m.update(motor)
    n = int(round(t_end / dt)) + 1
    t = np.arange(n, dtype=float) * dt
    ref = np.zeros(n)
    load = np.zeros(n)
    speed = np.zeros(n)
    current = np.zeros(n)
    voltage = np.zeros(n)
    error = np.zeros(n)

    i = 0.0
    w = 0.0
    integ = 0.0
    u_max = float(m["u_max"])

    for k in range(n):
        r, ld = _event_at(schedule, t[k])
        e = r - w
        u_unsat = kp * e + ki * integ
        u = min(u_max, max(-u_max, u_unsat))
        ref[k] = r
        load[k] = ld
        speed[k] = w
        current[k] = i
        voltage[k] = u
        error[k] = e
        if k == n - 1:
            break
        i, w = _rk4_step(i, w, u, ld, dt, m)
        pushing_high = u_unsat > u_max and e > 0
        pushing_low = u_unsat < -u_max and e < 0
        if not (pushing_high or pushing_low):
            integ = integ + e * dt

    return {
        "t": t,
        "w_ref": ref,
        "load": load,
        "speed": speed,
        "current": current,
        "voltage": voltage,
        "error": error,
        "motor": m,
        "dt": dt,
    }


def _segment_bounds(schedule, t_end):
    """Segments start at each schedule event that lies in (0, t_end], plus t=0."""
    starts = [0.0]
    for te, _, _ in schedule:
        if te > 1e-12 and te < t_end - 1e-12 and abs(te - starts[-1]) > 1e-12:
            starts.append(te)
    bounds = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else t_end
        bounds.append((s, e))
    return bounds


def _first_cross(t, y, level, rising, i0, i1):
    for k in range(i0, i1):
        if rising and y[k] >= level:
            return t[k]
        if (not rising) and y[k] <= level:
            return t[k]
    return np.nan


def segment_metrics(sim, schedule):
    """Score each schedule segment of one simulation."""
    t = sim["t"]
    speed = sim["speed"]
    ref = sim["w_ref"]
    load = sim["load"]
    current = sim["current"]
    t_end = float(t[-1])
    bounds = _segment_bounds(schedule, t_end)
    rows = []
    for seg_i, (ts, te) in enumerate(bounds, start=1):
        idx = np.where((t >= ts - 1e-12) & (t < te - 1e-12 if te < t_end - 1e-12 else t <= te + 1e-12))[0]
        if idx.size == 0:
            continue
        i0 = int(idx[0])
        i1 = int(idx[-1])
        # Include the sample at the segment end when it is an interior boundary,
        # so the last value before the next event is kept, but metrics of this
        # segment should not jump to the next reference. Use samples with t < te
        # for interior ends, already done. For the final segment include t_end.
        w = speed[i0 : i1 + 1]
        rr = ref[i0 : i1 + 1]
        ii = current[i0 : i1 + 1]
        tt = t[i0 : i1 + 1]
        ref_now = float(rr[0])
        load_now = float(load[i0])
        w_start = float(w[0])
        delta = ref_now - w_start

        prev_ref = float(ref[i0 - 1]) if i0 > 0 else ref_now
        prev_load = float(load[i0 - 1]) if i0 > 0 else load_now
        if i0 == 0:
            kind = "start"
        elif abs(ref_now - prev_ref) > 1e-9:
            kind = "speed_step"
        elif abs(load_now - prev_load) > 1e-12:
            kind = "load_step"
        else:
            kind = "hold"

        if kind in ("speed_step", "start") and abs(delta) > 1e-9:
            if delta > 0:
                overshoot = max(0.0, float(np.max(w)) - ref_now) / abs(delta) * 100.0
                t10 = _first_cross(tt, w, w_start + 0.1 * delta, True, 0, len(w))
                t90 = _first_cross(tt, w, w_start + 0.9 * delta, True, 0, len(w))
            else:
                overshoot = max(0.0, ref_now - float(np.min(w))) / abs(delta) * 100.0
                t10 = _first_cross(tt, w, w_start + 0.1 * delta, False, 0, len(w))
                t90 = _first_cross(tt, w, w_start + 0.9 * delta, False, 0, len(w))
            rise = float(t90 - t10) if np.isfinite(t10) and np.isfinite(t90) else np.nan
            band = 0.02 * abs(delta)
        else:
            rise = np.nan
            band = 0.02 * max(abs(ref_now), 1.0)
            overshoot = np.nan

        peak_dev = float(np.max(np.abs(w - ref_now)))
        outside = np.where(np.abs(w - ref_now) > band)[0]
        if outside.size == 0:
            settling = 0.0
        elif int(outside[-1]) == len(w) - 1:
            settling = np.nan
        else:
            settling = float(tt[int(outside[-1]) + 1] - tt[0])

        tail = max(1, int(round(0.1 * len(w))))
        ss_error = ref_now - float(np.mean(w[-tail:]))
        iae = float(np.trapezoid(np.abs(rr - w), tt)) if hasattr(np, "trapezoid") else float(np.trapz(np.abs(rr - w), tt))
        rows.append(
            {
                "segment": seg_i,
                "kind": kind,
                "t_start_s": float(ts),
                "t_end_s": float(te),
                "ref_rad_s": ref_now,
                "load_torque_nm": load_now,
                "overshoot_pct": float(overshoot) if np.isfinite(overshoot) else np.nan,
                "rise_time_s": float(rise) if np.isfinite(rise) else np.nan,
                "settling_time_s": float(settling) if np.isfinite(settling) else np.nan,
                "ss_error_rad_s": float(ss_error),
                "iae_rad": iae,
                "peak_abs_current_a": float(np.max(np.abs(ii))),
                "peak_dev_rad_s": peak_dev,
            }
        )
    return rows


def _fmt(value):
    if isinstance(value, str):
        return value
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "nan"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    return f"{float(value):.6f}"


def _write_csv(path, columns, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_fmt(row[c]) for c in columns])


def _plot(path, trajectories, metrics):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(3, 1, figsize=(8.2, 7.4), sharex=True)
    first = next(iter(trajectories.values()))
    axes[0].plot(first["t"], first["w_ref"], "k--", linewidth=1.2, label="reference")
    for name, sim in trajectories.items():
        axes[0].plot(sim["t"], sim["speed"], label=name)
        axes[1].plot(sim["t"], sim["current"], label=name)
        axes[2].plot(sim["t"], sim["voltage"], label=name)
    axes[0].set_ylabel("speed (rad/s)")
    axes[1].set_ylabel("current (A)")
    axes[2].set_ylabel("voltage (V)")
    axes[2].set_xlabel("time (s)")
    axes[0].set_title("PI speed-control baseline on a DC motor")
    for ax in axes:
        ax.grid(True, alpha=0.3)
        ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)


def gem_motor_step_logger(
    schedule_csv,
    controllers_csv,
    output_dir=None,
    t_end=3.0,
    dt=0.001,
    motor=None,
    make_plot=True,
):
    """Run every PI baseline on the shared schedule and optionally write CSV/PNG."""
    schedule = load_schedule(schedule_csv)
    controllers = load_controllers(controllers_csv)
    trajectories = {}
    metric_rows = []
    traj_rows = []
    for ctrl in controllers:
        sim = simulate_pi(schedule, ctrl["kp"], ctrl["ki"], motor=motor, t_end=t_end, dt=dt)
        trajectories[ctrl["name"]] = sim
        for k in range(len(sim["t"])):
            traj_rows.append(
                {
                    "controller": ctrl["name"],
                    "t_s": float(sim["t"][k]),
                    "w_ref_rad_s": float(sim["w_ref"][k]),
                    "load_torque_nm": float(sim["load"][k]),
                    "speed_rad_s": float(sim["speed"][k]),
                    "current_a": float(sim["current"][k]),
                    "voltage_v": float(sim["voltage"][k]),
                    "error_rad_s": float(sim["error"][k]),
                }
            )
        for row in segment_metrics(sim, schedule):
            item = {"controller": ctrl["name"]}
            item.update(row)
            metric_rows.append(item)

    outputs = {}
    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        traj_path = out / "step_trajectory.csv"
        met_path = out / "step_metrics.csv"
        _write_csv(traj_path, TRAJ_COLUMNS, traj_rows)
        _write_csv(met_path, METRIC_COLUMNS, metric_rows)
        outputs["trajectory_csv"] = str(traj_path)
        outputs["metrics_csv"] = str(met_path)
        if make_plot:
            png = out / "step_response.png"
            _plot(png, trajectories, metric_rows)
            outputs["figure"] = str(png)

    return {
        "schedule": schedule,
        "controllers": controllers,
        "trajectories": trajectories,
        "metrics": metric_rows,
        "outputs": outputs,
    }


def format_summary(result):
    lines = []
    names = [c["name"] for c in result["controllers"]]
    lines.append(f"controllers={len(names)} segments={len(result['metrics']) // max(len(names), 1)}")
    for row in result["metrics"]:
        def show(key):
            v = row[key]
            return "nan" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"{v:.4f}"

        lines.append(
            "{controller} seg{segment} {kind} ref={ref:.1f} overshoot={os}% rise={rise}s settle={settle}s "
            "ss_err={ss} iae={iae} i_peak={ip}A".format(
                controller=row["controller"],
                segment=row["segment"],
                kind=row["kind"],
                ref=row["ref_rad_s"],
                os=show("overshoot_pct"),
                rise=show("rise_time_s"),
                settle=show("settling_time_s"),
                ss=show("ss_error_rad_s"),
                iae=show("iae_rad"),
                ip=show("peak_abs_current_a"),
            )
        )
    return "\n".join(lines)
