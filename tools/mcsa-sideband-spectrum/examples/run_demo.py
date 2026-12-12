"""Healthy vs broken-bar stator-current spectrum with (1±2ks)f sideband markers."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from mcsa_sideband_spectrum import mcsa_sideband_spectrum

    out_dir = tool_dir / "examples" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = mcsa_sideband_spectrum(
        tool_dir / "examples" / "data" / "mcsa_stator_current.csv",
        f_supply=50.0,
        poles=4,
        window="hann",
        k_max=2,
        search_tol_hz=0.6,
        threshold_db=-50.0,
        output_csv=out_dir / "mcsa_sideband_spectrum_demo.csv",
        output_png=out_dir / "mcsa_sideband_spectrum_demo.png",
    )
    print(result["summary"])
    print(f"outputs in {out_dir}")


if __name__ == "__main__":
    main()
