"""Score a baseline PID, then minimize ITAE by grid search and Bayesian EI."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")

    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from pid_step_metrics_objective import (
        bayes_optimize_pid,
        format_metrics_table,
        grid_search_pid,
        make_pid_objective,
        pid_step_metrics,
        render_tuning_figure,
        scalar_objective,
    )

    plant_csv = tool_dir / "examples" / "data" / "plant.csv"
    pid_csv = tool_dir / "examples" / "data" / "pid_baseline.csv"
    out_dir = tool_dir / "examples" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / "pid_step_metrics_objective_demo.png"

    t_final = 16.0
    dt = 0.02
    setpoint = 1.0
    kd_n = 10.0
    settle_pct = 2.0
    bounds = ((0.4, 2.6), (0.15, 1.5), (0.05, 1.2))
    objective = make_pid_objective(
        plant_csv,
        criterion="itae",
        t_final=t_final,
        dt=dt,
        setpoint=setpoint,
        kd_n=kd_n,
        settle_pct=settle_pct,
    )
    weighted = make_pid_objective(
        plant_csv,
        criterion="weighted",
        t_final=t_final,
        dt=dt,
        setpoint=setpoint,
        kd_n=kd_n,
        settle_pct=settle_pct,
    )

    grid = grid_search_pid(objective, bounds=bounds, n_per_axis=(4, 3, 3))
    bayes = bayes_optimize_pid(
        objective,
        bounds=bounds,
        n_init=5,
        n_iter=6,
        seed=7,
        xi=0.01,
        n_candidates=5,
        backend="builtin",
    )

    rows = []
    costs = []
    weighted_costs = []
    for name, gains in (
        ("baseline", pid_csv),
        ("grid", grid.best_x),
        ("bayes", bayes.best_x),
    ):
        if name == "baseline":
            sim = pid_step_metrics(
                plant_csv,
                pid_csv,
                t_final=t_final,
                dt=dt,
                setpoint=setpoint,
                kd_n=kd_n,
                settle_pct=settle_pct,
            )
            vector = [sim.metrics.kp, sim.metrics.ki, sim.metrics.kd]
        else:
            kp, ki, kd = (float(gains[0]), float(gains[1]), float(gains[2]))
            sim = pid_step_metrics(
                plant_csv,
                {"name": name, "kp": kp, "ki": ki, "kd": kd},
                t_final=t_final,
                dt=dt,
                setpoint=setpoint,
                kd_n=kd_n,
                settle_pct=settle_pct,
            )
            vector = [kp, ki, kd]
        cost = scalar_objective(sim.metrics, objective.weights, penalty=objective.penalty, t_final=t_final)
        rows.append(sim)
        costs.append(cost)
        weighted_costs.append(float(weighted(vector)))

    num = ", ".join(f"{value:g}" for value in rows[0].plant["num"])
    den = ", ".join(f"{value:g}" for value in rows[0].plant["den"])
    print(
        "pid-step-metrics-objective: "
        f"form={rows[0].plant['form']} num=[{num}] den=[{den}] "
        f"criterion={objective.criterion} setpoint={setpoint:g}"
    )
    print(format_metrics_table([item.metrics for item in rows], costs))
    print(
        "grid search: "
        f"n_eval={grid.n_eval} best_cost={grid.best_cost:.4f} "
        f"Kp={grid.best_x[0]:.4f} Ki={grid.best_x[1]:.4f} Kd={grid.best_x[2]:.4f}"
    )
    print(
        "bayes EI (builtin): "
        f"n_eval={bayes.n_eval} best_cost={bayes.best_cost:.4f} "
        f"Kp={bayes.best_x[0]:.4f} Ki={bayes.best_x[1]:.4f} Kd={bayes.best_x[2]:.4f} "
        f"seed={bayes.seed}"
    )
    print(
        "weighted J = ITAE + 0.02*Mp% + 0.15*ts + 5*|ess| "
        "(same three gains, not a second search): "
        + ", ".join(f"{row.metrics.name}={value:.4f}" for row, value in zip(rows, weighted_costs, strict=True))
    )
    _try_optional_bayes(objective, bounds)
    render_tuning_figure(
        rows,
        [grid, bayes],
        criterion=objective.criterion,
        output_png=out_png,
        show=False,
    )
    print(f"saved {out_png}")


def _try_optional_bayes(objective: object, bounds: tuple) -> None:
    from pid_step_metrics_objective import bayes_optimize_pid

    try:
        extra = bayes_optimize_pid(
            objective,
            bounds=bounds,
            n_init=3,
            n_iter=2,
            seed=7,
            backend="bayes_opt",
        )
    except ImportError:
        print(
            "optional backend bayes_opt: not installed "
            "(pip install bayesian-optimization); builtin GP-EI above is the classroom default"
        )
        return
    print(
        "optional backend bayes_opt: "
        f"n_eval={extra.n_eval} best_cost={extra.best_cost:.4f} "
        f"Kp={extra.best_x[0]:.4f} Ki={extra.best_x[1]:.4f} Kd={extra.best_x[2]:.4f}"
    )


if __name__ == "__main__":
    main()
