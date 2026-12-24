"""Run the voltage-correlation phase-clustering demo on the shared synthetic data."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from lv_voltage_corr_phase_cluster import lv_voltage_corr_phase_cluster, format_summary  # noqa: E402


def main():
    data = HERE / "data" / "synthetic_lv_voltage.csv"
    labels = HERE / "data" / "synthetic_lv_phase_labels.csv"
    if not data.is_file() or not labels.is_file():
        spec = importlib.util.spec_from_file_location("lv_phase_make_data", HERE / "make_data.py")
        md = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(md)
        md.generate(data, labels)
    out = HERE / "output" / "lv_voltage_corr_phase_cluster"
    res = lv_voltage_corr_phase_cluster(data, labels_csv=labels, n_clusters=3, output_dir=out)
    print(format_summary(res))
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
