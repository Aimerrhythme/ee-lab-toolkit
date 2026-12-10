"""Clear-sky POA and PVWatts baseline for the synthetic June and December days."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from pvlib_poa_baseline import pvlib_poa_baseline

    out_dir = tool_dir / "examples" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = pvlib_poa_baseline(
        tool_dir / "examples" / "data" / "clearsky_weather.csv",
        lat=30.0,
        lon=120.0,
        tz_offset_hours=8.0,
        altitude=10.0,
        surface_tilt=30.0,
        surface_azimuth=180.0,
        linke_turbidity=3.0,
        albedo=0.2,
        pdc0=5000.0,
        gamma_pdc=-0.004,
        transposition="haydavies",
        engine="builtin",
        output_csv=out_dir / "pvlib_poa_baseline_demo.csv",
        output_png=out_dir / "pvlib_poa_baseline_demo.png",
    )
    print(result["summary"])
    print(f"outputs in {out_dir}")


if __name__ == "__main__":
    main()
