"""TSA feature table: class balance, stratified split, logistic/tree baselines and miss counts."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    tool_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(tool_dir / "python"))
    from tsa_feature_table_baseline import tsa_feature_table_baseline

    out_dir = tool_dir / "examples" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    result = tsa_feature_table_baseline(
        tool_dir / "examples" / "data" / "tsa_feature_table.csv",
        label_col="unstable",
        test_frac=0.3,
        class_weight="balanced",
        l2=1.0,
        max_depth=3,
        min_leaf=5,
        threshold=0.5,
        output_csv=out_dir / "tsa_feature_table_baseline_demo.csv",
        output_png=out_dir / "tsa_feature_table_baseline_demo.png",
    )
    print(result["summary"])
    print("tree rules:")
    print("\n".join(result["tree_rules"]))
    print(f"outputs in {out_dir}")


if __name__ == "__main__":
    main()
