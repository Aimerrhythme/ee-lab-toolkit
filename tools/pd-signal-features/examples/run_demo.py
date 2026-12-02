"""Run the PD signal denoise + feature demo on the synthetic CSV."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from pd_signal_features import analyze_pd_signal, format_summary, plot_result, read_signal, write_features_csv

    t, v = read_signal(tool_dir / "examples" / "data" / "synthetic_pd_signal.csv")
    res = analyze_pd_signal(t, v)
    out = tool_dir / "examples" / "output"
    write_features_csv(res.features, out / "pd_signal_features_demo.csv")
    plot_result(res, out / "pd_signal_features_demo.png")
    print(format_summary(res))
    print("features:", out / "pd_signal_features_demo.csv")
    print("figure:", out / "pd_signal_features_demo.png")


if __name__ == "__main__":
    main()
