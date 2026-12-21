"""Run the Steinmetz baseline demo on the synthetic core-loss table."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

from magnet_steinmetz_baseline import magnet_steinmetz_baseline, print_summary  # noqa: E402


def main():
    data = HERE / "data" / "core_loss_synth.csv"
    if not data.is_file():
        sys.path.insert(0, str(HERE))
        from make_data import generate
        generate(data)
    out = HERE / "output" / "magnet_steinmetz_baseline"
    res = magnet_steinmetz_baseline(data, output_dir=out)
    print_summary(res)
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
