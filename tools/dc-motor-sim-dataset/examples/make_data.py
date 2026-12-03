"""Write the tiny synthetic sample CSV (noisy step test with a load-torque step)."""

from __future__ import annotations

import sys
from pathlib import Path


def main(out=None):
    tool = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool / "python"))
    from dc_motor_sim_dataset import dc_motor_sim_dataset

    out = out or tool / "examples" / "data" / "dc_motor_step_sample.csv"
    dc_motor_sim_dataset(output_csv=out, fs=200.0, t_end=1.5, load_torque=0.05,
                         noise_i=0.05, noise_w=0.5, seed=7)
    return out


if __name__ == "__main__":
    print(main())
