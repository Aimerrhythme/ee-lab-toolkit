"""Run the pinball-loss / coverage demo on synthetic quantile forecasts."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from pinball_coverage_eval import evaluate_quantiles, format_summary, plot_result, read_forecasts

    t, y, Q, taus = read_forecasts(tool_dir / "examples" / "data" / "synthetic_quantile_forecasts.csv")
    res = evaluate_quantiles(y, Q, taus)
    out_png = tool_dir / "examples" / "output" / "pinball_coverage_eval_demo.png"
    plot_result(t, y, Q, res, out_png)
    print(format_summary(res))
    print("figure:", out_png)


if __name__ == "__main__":
    main()
