"""Compare six GP priors on the synthetic two-day PV series."""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from gpr_kernel_playground import (  # noqa: E402
    TOY_DEFAULTS,
    format_summary,
    read_pv_csv,
    render_kernel_figure,
    run_kernel_comparison,
    write_metrics_csv,
)


def main() -> None:
    data = read_pv_csv(TOOL / "examples" / "data" / "pv_power_toy.csv")
    rows = run_kernel_comparison(data["t_hour"], data["power_kw"], data["split"])
    text = format_summary(
        data["t_hour"],
        data["power_true_kw"],
        rows,
        n_train=data["n_train"],
        n_test=data["n_test"],
        dt_hours=TOY_DEFAULTS["dt_hours"],
        peak_kw=TOY_DEFAULTS["peak_kw"],
        noise_kw=TOY_DEFAULTS["noise_kw"],
        seed=TOY_DEFAULTS["seed"],
        gap_start=TOY_DEFAULTS["gap_start"],
        gap_end=TOY_DEFAULTS["gap_end"],
        cloud_center=TOY_DEFAULTS["cloud_center"],
    )
    print(text)
    out_dir = TOOL / "examples" / "output"
    figure = out_dir / "gpr_kernel_playground_demo.png"
    table = out_dir / "gpr_kernel_metrics.csv"
    render_kernel_figure(
        data["t_hour"],
        data["power_kw"],
        data["power_true_kw"],
        data["split"],
        rows,
        figure,
        gap=(TOY_DEFAULTS["gap_start"], TOY_DEFAULTS["gap_end"]),
        show=False,
    )
    write_metrics_csv(table, rows)
    print(f"figure: {figure}")
    print(f"metrics: {table}")


if __name__ == "__main__":
    main()
