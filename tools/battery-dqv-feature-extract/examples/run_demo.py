"""Run the early-cycle dQ(V) feature demo on the shared synthetic data."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from battery_dqv_feature_extract import battery_dqv_feature_extract, format_summary  # noqa: E402


def main():
    data = HERE / "data" / "synthetic_dqv_cells.csv"
    if not data.is_file():
        spec = importlib.util.spec_from_file_location("battery_dqv_make_data", HERE / "make_data.py")
        md = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(md)
        md.generate(data)
    out = HERE / "output" / "battery_dqv_feature_extract"
    res = battery_dqv_feature_extract(data, output_dir=out)
    print(format_summary(res))
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
