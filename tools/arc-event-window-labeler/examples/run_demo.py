"""Label synthetic IAED-style windows and save the comparison figure."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from arc_event_window_labeler import arc_event_window_labeler

    out_dir = tool_dir / "examples" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = arc_event_window_labeler(
        tool_dir / "examples" / "data" / "ui_waveform.csv",
        tool_dir / "examples" / "data" / "time_format1.txt",
        window_size=1000,
        stride=1000,
        f_line=50.0,
        label_rule="center",
        min_purity=0.0,
        output_csv=out_dir / "arc_event_window_labeler_demo.csv",
        output_png=out_dir / "arc_event_window_labeler_demo.png",
    )
    print(result["summary"])
    print(f"outputs in {out_dir}")


if __name__ == "__main__":
    main()
