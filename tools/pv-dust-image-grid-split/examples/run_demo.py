"""Run the PV dust image grid & split demo on the synthetic class folders and save tables + grid PNG."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool / "python"))
    from pv_dust_image_grid_split import format_summary, pv_dust_image_grid_split

    out = tool / "examples" / "output"
    res = pv_dust_image_grid_split(
        tool / "examples" / "data" / "pv_dust_synth",
        output_dir=out / "pv_dust_image_grid_split",
        output_png=out / "pv_dust_sample_grid.png",
    )
    print(format_summary(res))
    print("saved:", out)


if __name__ == "__main__":
    main()
