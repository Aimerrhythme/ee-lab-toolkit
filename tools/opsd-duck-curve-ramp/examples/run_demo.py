"""Run the duck-curve / evening-ramp tool on the synthetic OPSD-style sample."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from opsd_duck_curve_ramp import format_summary, opsd_duck_curve_ramp  # noqa: E402


def main():
    out = HERE / "output" / "opsd_duck_curve_ramp"
    res = opsd_duck_curve_ramp(
        HERE / "data" / "opsd_like_hourly.csv",
        output_dir=out,
        evening_start=15,
        evening_end=21,
        midday_start=10,
        midday_end=16,
    )
    print(f"columns: {res['columns']}")
    print(format_summary(res))
    if "figure" not in res["outputs"]:
        print("matplotlib not available: figure skipped")
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
