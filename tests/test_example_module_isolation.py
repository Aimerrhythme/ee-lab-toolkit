"""One pytest process must bind each tool to its own example modules.

These imports follow the same statements as the tool tests (``import`` /
``from ... import`` plus ``importlib.import_module``). ``make_data`` under
``pmu-iforest-demo`` writes its CSV at import time, so it is not executed here;
the tool tests do not import it either.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"

# Every examples/make_data.py except pmu-iforest-demo, which writes its CSV
# as soon as it is imported. Tool tests do not import that file either.
MAKE_DATA_TOOLS = (
    "bearing-envelope-spectrum",
    "dc-motor-sim-dataset",
    "epf-lear-feature-builder",
    "epf-naive-baselines",
    "ett-window-loader",
    "nilm-window-prep",
    "pd-signal-features",
    "pinball-coverage-eval",
    "pv-clearsky-index",
    "soc-coulomb-baseline",
    "theft-imbalance-metrics",
    "wind-curve-binning-filter",
    "cwru-segment-loader",
    "dga-ratio-vs-rf",
    "insulator-yolo-label-convert",
)


def _test_file(slug: str) -> Path:
    return next((TOOLS / slug / "tests").glob("test_*.py"))


def _import_from(slug: str, module: str):
    """Run a real import statement as if ``tools/<slug>/tests`` did it."""
    namespace = {
        "__file__": str(_test_file(slug)),
        "__name__": f"test_{slug.replace('-', '_')}",
        "__package__": None,
    }
    exec(f"import {module}", namespace)
    return namespace[module]


def test_make_data_follows_the_calling_tool_despite_sys_path_order() -> None:
    bearing = TOOLS / "bearing-envelope-spectrum" / "examples" / "make_data.py"
    saved_path = list(sys.path)
    # Collection inserts every examples directory. Put the bearing copy first,
    # which is the file CI actually cached, then import the other tools.
    sys.path.insert(0, str(bearing.parent))
    try:
        loaded = {slug: _import_from(slug, "make_data") for slug in MAKE_DATA_TOOLS}
    finally:
        sys.path[:] = saved_path

    for slug, module in loaded.items():
        expected = (TOOLS / slug / "examples" / "make_data.py").resolve()
        assert Path(module.__file__).resolve() == expected
        assert module is not loaded["bearing-envelope-spectrum"] or slug == "bearing-envelope-spectrum"

    bearing_mod = loaded["bearing-envelope-spectrum"]
    wind = loaded["wind-curve-binning-filter"]
    assert hasattr(bearing_mod, "synthetic_signal")
    assert not hasattr(bearing_mod, "synthetic_rows")
    assert len(wind.synthetic_rows()) == 676
    assert callable(loaded["dc-motor-sim-dataset"].main)
    assert loaded["pd-signal-features"].FS == 500e3
    assert loaded["pd-signal-features"].PULSES

    # A later from-import, the statement that raised ImportError in CI, still
    # binds this tool's main after another tool replaced sys.modules.
    namespace = {
        "__file__": str(_test_file("dc-motor-sim-dataset")),
        "__name__": "test_dc_motor_sim_dataset",
        "__package__": None,
    }
    exec("from make_data import main\nimport make_data", namespace)
    dc_file = TOOLS / "dc-motor-sim-dataset" / "examples" / "make_data.py"
    assert Path(namespace["make_data"].__file__).resolve() == dc_file.resolve()
    assert namespace["main"] is namespace["make_data"].main

    again = _import_from("bearing-envelope-spectrum", "make_data")
    assert Path(again.__file__).resolve() == bearing.resolve()
    assert hasattr(again, "synthetic_signal")


def test_make_synthetic_stays_bound_when_file_is_monkeypatched(tmp_path: Path) -> None:
    el_file = (TOOLS / "el-image-loader-aug" / "examples" / "make_synthetic.py").resolve()
    meter_file = (TOOLS / "meter-weekly-heatmap" / "examples" / "make_synthetic.py").resolve()
    el = _import_from("el-image-loader-aug", "make_synthetic")
    assert Path(el.__file__).resolve() == el_file

    # The EL test patches __file__ so main() writes under tmp_path. A second
    # import from that same test must return the patched module object.
    patched = str(tmp_path / "x" / "make_synthetic.py")
    el.__file__ = patched
    again = _import_from("el-image-loader-aug", "make_synthetic")
    assert again is el
    assert again.__file__ == patched

    meter = _import_from("meter-weekly-heatmap", "make_synthetic")
    assert Path(meter.__file__).resolve() == meter_file
    assert meter is not el
    # The held EL module keeps the patch; a fresh import from that tool loads
    # the real file again once the other tool has taken the cache slot.
    restored = _import_from("el-image-loader-aug", "make_synthetic")
    assert restored is not el
    assert Path(restored.__file__).resolve() == el_file
    assert el.__file__ == patched


def test_import_module_follows_the_calling_tool() -> None:
    wind_test = _test_file("wind-curve-binning-filter")
    namespace = {
        "__file__": str(wind_test),
        "__name__": "test_wind_curve_binning_filter",
        "__package__": None,
    }
    exec("import importlib\nmodule = importlib.import_module('make_data')\n", namespace)
    assert Path(namespace["module"].__file__).resolve() == (
        TOOLS / "wind-curve-binning-filter" / "examples" / "make_data.py"
    ).resolve()
