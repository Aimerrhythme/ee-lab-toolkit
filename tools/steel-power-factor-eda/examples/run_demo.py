"""Run the steel power-factor EDA on the synthetic sample and save table + figure."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool / "python"))
    from steel_power_factor_eda import format_summary, steel_power_factor_eda

    out = tool / "examples" / "output"
    res = steel_power_factor_eda(
        tool / "examples" / "data" / "steel_sample.csv", 0.90,
        out / "steel_power_factor_eda_demo.csv", out / "steel_power_factor_eda_demo.png",
    )
    print(format_summary(res))
    print("saved:", out)


if __name__ == "__main__":
    main()
