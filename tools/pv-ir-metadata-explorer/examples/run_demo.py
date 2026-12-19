"""Run the PV infrared metadata explorer demo on the synthetic InfraredSolarModules-style data."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool / "python"))
    from pv_ir_metadata_explorer import format_summary, pv_ir_metadata_explorer

    out = tool / "examples" / "output" / "pv_ir_metadata_explorer"
    res = pv_ir_metadata_explorer(tool / "examples" / "data" / "ir_synth", output_dir=out)
    print(format_summary(res))
    print("saved:", out)


if __name__ == "__main__":
    main()
