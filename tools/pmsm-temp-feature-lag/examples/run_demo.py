"""Run the PMSM temperature lag-feature demo on the synthetic bench CSV."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool / "python"))
    from pmsm_temp_feature_lag import format_summary, pmsm_temp_feature_lag

    out = tool / "examples" / "output" / "pmsm_temp_feature_lag"
    res = pmsm_temp_feature_lag(tool / "examples" / "data" / "pmsm_bench_synth.csv", output_dir=out)
    print(format_summary(res))
    print("saved:", out)


if __name__ == "__main__":
    main()
