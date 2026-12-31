"""Run the sky-image cloud-fraction and PV-ramp demo on the shared synthetic data."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from skippd_sky_cloud_ratio import skippd_sky_cloud_ratio, format_summary  # noqa: E402


def main():
    manifest = HERE / "data" / "manifest.csv"
    power = HERE / "data" / "pv_power.csv"
    if not manifest.is_file() or not power.is_file():
        spec = importlib.util.spec_from_file_location("skippd_make_data", HERE / "make_data.py")
        md = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(md)
        md.generate(HERE / "data")
    out = HERE / "output" / "skippd_sky_cloud_ratio"
    res = skippd_sky_cloud_ratio(manifest, power, rbr_threshold=0.6, output_dir=out)
    print(format_summary(res))
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
