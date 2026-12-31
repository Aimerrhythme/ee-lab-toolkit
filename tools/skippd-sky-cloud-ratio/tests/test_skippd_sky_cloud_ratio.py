"""Smoke tests for skippd-sky-cloud-ratio."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

TOOL = Path(__file__).resolve().parents[1]
DATA = TOOL / "examples" / "data"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


core = _load("skippd_sky_cloud_ratio_core", TOOL / "python" / "skippd_sky_cloud_ratio.py")


def test_cloud_features_separates_blue_sky_and_white_cloud():
    img = np.zeros((10, 10, 3), dtype=float)
    img[..., 0] = 60
    img[..., 1] = 120
    img[..., 2] = 200
    img[:5, :, :] = (225, 228, 230)  # top half cloud-like
    feat = core.cloud_features(img, rbr_threshold=0.6)
    assert feat["cloud_fraction"] == pytest.approx(0.5)
    assert feat["mean_rbr"] > 0.3
    assert feat["valid_fraction"] == pytest.approx(1.0)


def test_sun_disk_pixels_are_excluded():
    img = np.zeros((10, 10, 3), dtype=float)
    img[..., 0] = 60
    img[..., 1] = 120
    img[..., 2] = 200
    img[0, 0] = (255, 250, 210)
    feat = core.cloud_features(img, rbr_threshold=0.6)
    assert feat["valid_fraction"] == pytest.approx(0.99)
    assert feat["cloud_fraction"] == pytest.approx(0.0)


def test_pearson_matches_known_value():
    x = np.array([1.0, 2.0, 3.0, 4.0])
    y = np.array([2.0, 4.0, 6.0, 8.0])
    c, n = core.pearson(x, y)
    assert n == 4
    assert c == pytest.approx(1.0)
    c2, n2 = core.pearson(x, -y)
    assert c2 == pytest.approx(-1.0)
    c3, n3 = core.pearson([1.0, np.nan, 3.0], [1.0, 2.0, 3.0])
    assert n3 == 2 and np.isnan(c3)


def test_demo_outputs_and_expected_signs(tmp_path):
    res = core.skippd_sky_cloud_ratio(
        DATA / "manifest.csv",
        DATA / "pv_power.csv",
        rbr_threshold=0.6,
        output_dir=tmp_path,
        make_plot=True,
    )
    s = res["summary"]
    assert s["n_images"] == 97
    assert s["corr_cloud_power"] < -0.4
    assert s["n_ramp5"] == 96
    assert s["n_ramp15"] == 94
    assert (tmp_path / "sky_cloud_features.csv").is_file()
    assert (tmp_path / "sky_cloud_summary.csv").is_file()
    assert (tmp_path / "sky_cloud_ratio.png").is_file()
    # first row has no previous cloud fraction
    assert not np.isfinite(res["records"][0]["d_cloud_5min"])
    # last rows have no 15 min future sample
    assert not np.isfinite(res["records"][-1]["ramp_15min_kw_per_min"])


def test_threshold_changes_cloud_fraction():
    loose = core.skippd_sky_cloud_ratio(
        DATA / "manifest.csv", DATA / "pv_power.csv", rbr_threshold=0.2, make_plot=False
    )
    strict = core.skippd_sky_cloud_ratio(
        DATA / "manifest.csv", DATA / "pv_power.csv", rbr_threshold=0.95, make_plot=False
    )
    assert loose["summary"]["mean_cloud_fraction"] > strict["summary"]["mean_cloud_fraction"]


def test_generator_is_deterministic(tmp_path):
    md = _load("skippd_make_data", TOOL / "examples" / "make_data.py")
    md.generate(tmp_path)
    assert (tmp_path / "manifest.csv").read_text(encoding="utf-8") == (DATA / "manifest.csv").read_text(encoding="utf-8")
    assert (tmp_path / "pv_power.csv").read_text(encoding="utf-8") == (DATA / "pv_power.csv").read_text(encoding="utf-8")
    # PNG compression can change with zlib and Pillow. Compare every decoded
    # pixel with the checked-in images, and compare bytes on a second local run.
    repeat = tmp_path / "repeat"
    md.generate(repeat)
    names = sorted(p.name for p in (DATA / "images").glob("*.png"))
    assert names and names == sorted(p.name for p in (tmp_path / "images").glob("*.png"))
    for name in names:
        actual = tmp_path / "images" / name
        assert actual.read_bytes() == (repeat / "images" / name).read_bytes()
        with Image.open(actual) as a, Image.open(DATA / "images" / name) as b:
            assert a.mode == b.mode
            np.testing.assert_array_equal(np.asarray(a), np.asarray(b))


def test_demo_script_runs():
    mod = _load("skippd_run_demo", TOOL / "examples" / "run_demo.py")
    mod.main()
    out = TOOL / "examples" / "output" / "skippd_sky_cloud_ratio"
    assert (out / "sky_cloud_summary.csv").is_file()
