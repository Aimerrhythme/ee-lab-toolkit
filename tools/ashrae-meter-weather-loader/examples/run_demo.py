"""Demo: merge the synthetic ASHRAE-format tables and write the modeling CSV and a two-panel figure."""

from __future__ import annotations

import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from ashrae_meter_weather_loader import ashrae_meter_weather_loader  # noqa: E402

DATA = TOOL / "examples" / "data"
OUT = TOOL / "examples" / "output"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = ashrae_meter_weather_loader(
        DATA / "train.csv",
        DATA / "building_metadata.csv",
        DATA / "weather_train.csv",
        max_gap_hours=3,
        output_csv=OUT / "ashrae_modeling_table.csv",
        output_png=OUT / "ashrae_meter_weather_demo.png",
    )
    print(res["summary"])
    print("compression estimate (bytes):")
    for row in res["compression"]:
        print(f"  {row['column']:<34} {row['before_dtype']:>8} -> {row['after_dtype']:<16} "
              f"{row['before_bytes']:>7} -> {row['after_bytes']:>7}")
    print(f"csv saved: {OUT / 'ashrae_modeling_table.csv'}")
    print(f"figure saved: {OUT / 'ashrae_meter_weather_demo.png'}")


if __name__ == "__main__":
    main()
