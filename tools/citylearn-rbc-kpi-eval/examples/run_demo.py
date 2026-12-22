"""Run the CityLearn-style TOU rule-based control and KPI demo on synthetic data."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from citylearn_rbc_kpi_eval import citylearn_rbc_kpi_eval  # noqa: E402


def main():
    data = HERE / "data" / "citylearn_style_synth.csv"
    if not data.is_file():
        sys.path.insert(0, str(HERE))
        from make_data import generate
        generate(data)
    out = HERE / "output" / "citylearn_rbc_kpi_eval"
    citylearn_rbc_kpi_eval(data, output_dir=out)
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
