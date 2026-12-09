"""Write the synthetic two-day PV CSV used by the demos.

The noise draw lives here, in Python's Generator. MATLAB reads the CSV; it does
not redraw the noise, because the two RNG streams are not the same sequence.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from gpr_kernel_playground import synthetic_pv_series, write_pv_csv  # noqa: E402

DEFAULT_CSV = TOOL / "examples" / "data" / "pv_power_toy.csv"


def write_toy_csv(path=DEFAULT_CSV, **overrides) -> Path:
    """Generate the toy series and write it. Returns the CSV path."""
    destination = Path(path)
    write_pv_csv(destination, synthetic_pv_series(**overrides))
    return destination


def main() -> None:
    path = write_toy_csv()
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
