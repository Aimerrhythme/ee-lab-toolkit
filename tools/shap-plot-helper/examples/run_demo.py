"""Train a tree model on the synthetic PV table and draw the three SHAP figures."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from shap_plot_helper import format_summary, shap_plot_helper

    out_dir = tool_dir / "examples" / "output"
    r = shap_plot_helper(
        tool_dir / "examples" / "data" / "synthetic_pv_features.csv",
        labels_csv=tool_dir / "examples" / "data" / "feature_labels_zh.csv",
        output_dir=out_dir, n_background=30, n_explain=200, sample_index=0,
    )
    print(format_summary(r))
    print(f"cjk_font={r['zh_font']}")
    print(f"outputs in {out_dir}")


if __name__ == "__main__":
    main()
