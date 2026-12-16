"""Run the SCADA normal-behavior residual demo on the synthetic CARE-style sample and save table + figure."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool / "python"))
    from scada_normal_behavior_residual import format_summary, scada_normal_behavior_residual

    out = tool / "examples" / "output"
    res = scada_normal_behavior_residual(
        tool / "examples" / "data" / "scada_dataset_synth.csv",
        tool / "examples" / "data" / "event_info_synth.csv",
        output_csv=out / "scada_normal_behavior_residual_demo.csv",
        output_png=out / "scada_normal_behavior_residual_demo.png",
    )
    print(format_summary(res))
    print("saved:", out)


if __name__ == "__main__":
    main()
