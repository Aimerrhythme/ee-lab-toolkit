"""Build the lag / calendar feature matrix for the synthetic hourly load."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from load_lag_calendar_features import format_summary, load_lag_calendar_features

    out_dir = tool_dir / "examples" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = load_lag_calendar_features(
        tool_dir / "examples" / "data" / "synthetic_load_hourly.csv",
        lags=(1, 24, 168),
        roll_windows=(24, 168),
        holiday_csv=tool_dir / "examples" / "data" / "holiday_extra.csv",
        output_csv=out_dir / "load_lag_calendar_demo.csv",
        output_png=out_dir / "load_lag_calendar_demo.png",
    )
    print(format_summary(result))
    print(f"outputs in {out_dir}")


if __name__ == "__main__":
    main()
