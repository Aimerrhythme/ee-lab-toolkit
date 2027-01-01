"""Run the PI speed-step baseline logger on the shared synthetic schedule."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from gem_motor_step_logger import format_summary, gem_motor_step_logger  # noqa: E402


def main():
    out = HERE / "output" / "gem_motor_step_logger"
    res = gem_motor_step_logger(
        HERE / "data" / "reference_schedule.csv",
        HERE / "data" / "pi_controllers.csv",
        output_dir=out,
        t_end=3.0,
        dt=0.001,
    )
    print(format_summary(res))
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
