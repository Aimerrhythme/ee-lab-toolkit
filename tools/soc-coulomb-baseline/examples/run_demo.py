"""Run the SOC coulomb-counting error-injection demo on synthetic data."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from soc_coulomb_baseline import format_summary, inject_errors, plot_result, read_profile

    t, i = read_profile(tool_dir / "examples" / "data" / "synthetic_battery_current.csv")
    res = inject_errors(t, i, 2.5, soc0_pct=90.0, soc0_error_pct=5.0, bias_a=0.05)
    out_png = tool_dir / "examples" / "output" / "soc_coulomb_baseline_demo.png"
    plot_result(res, out_png)
    print(format_summary(res))
    print("figure:", out_png)


if __name__ == "__main__":
    main()
