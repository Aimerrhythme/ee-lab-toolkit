"""Generate a noisy DC motor step-test dataset and plot it."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool / "python"))
    from dc_motor_sim_dataset import dc_motor_sim_dataset, format_summary

    out = tool / "examples" / "output"
    out.mkdir(parents=True, exist_ok=True)
    r = dc_motor_sim_dataset(output_csv=out / "dc_motor_sim_demo.csv",
                             output_png=out / "dc_motor_sim_demo.png",
                             load_torque=0.05, noise_i=0.05, noise_w=0.5, seed=7)
    print(format_summary(r))
    print(f"outputs in {out}")


if __name__ == "__main__":
    main()
