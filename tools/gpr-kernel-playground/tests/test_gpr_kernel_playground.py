"""Smoke tests for the gpr-kernel-playground Python tool.

The example writer is loaded by file path under a unique module name so a
root-level ``pytest`` does not collide with other tools' ``make_data`` modules.
"""

from __future__ import annotations

import importlib.util
import math
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL / "python"))

from gpr_kernel_playground import (  # noqa: E402
    Z95,
    comparison_configs,
    gpr_posterior,
    kernel_matrix,
    latent_pv_power,
    preset_kernel,
    read_pv_csv,
    regression_scores,
    run_kernel_comparison,
    sklearn_posterior,
    synthetic_pv_series,
    write_pv_csv,
)

DATA = TOOL / "examples" / "data" / "pv_power_toy.csv"


def _at(row: dict, hour: float) -> float:
    index = np.flatnonzero(np.isclose(row["t_pred"], hour, rtol=0.0, atol=1e-8))
    assert index.size == 1
    return float(row["mean"][int(index[0])])


def test_kernel_values_rbf_periodic_and_product() -> None:
    rbf = [{"name": "rbf", "length_scale": 2.0, "variance": 1.5}]
    gram = kernel_matrix([0.0, 2.0], kernel=rbf)
    assert gram[0, 0] == pytest.approx(1.5)
    assert gram[0, 1] == pytest.approx(1.5 * math.exp(-0.5))
    assert np.allclose(gram, gram.T)

    periodic = [{"name": "periodic", "length_scale": 1.0, "period": 24.0, "variance": 2.0}]
    assert kernel_matrix([1.0], [25.0], periodic)[0, 0] == pytest.approx(2.0)
    half = kernel_matrix([0.0], [12.0], periodic)[0, 0]
    assert half == pytest.approx(2.0 * math.exp(-2.0))

    product = [{
        "name": "rbf*periodic",
        "length_scale": 18.0,
        "periodic_length_scale": 1.2,
        "period": 24.0,
        "variance": 1.5,
    }]
    assert kernel_matrix([0.0], [0.0], product)[0, 0] == pytest.approx(1.5)
    copied = kernel_matrix([0.0], [24.0], product)[0, 0]
    assert copied == pytest.approx(1.5 * math.exp(-0.5 * (24.0 / 18.0) ** 2))
    assert copied < 1.5


def test_white_kernel_is_diagonal_only() -> None:
    white = [{"name": "white", "variance": 0.3}]
    cross = kernel_matrix([0.0, 1.0], [0.0, 1.0], white)
    assert np.all(cross == 0.0)
    gram = kernel_matrix([0.0, 1.0], kernel=white)
    assert np.allclose(gram, 0.3 * np.eye(2))


def test_one_point_posterior_matches_closed_form() -> None:
    kernel = [
        {"name": "rbf", "length_scale": 1.0, "variance": 1.0},
        {"name": "white", "variance": 0.2},
    ]
    y_train = np.array([1.5])
    query = np.array([0.0, 1.0, 20.0])
    post = gpr_posterior(
        np.array([0.0]), y_train, query, kernel, normalize_y=False, jitter=0.0
    )
    variance = 1.2
    alpha = 1.5 / variance
    assert post.log_marginal_likelihood == pytest.approx(
        -0.5 * 1.5 * alpha - 0.5 * math.log(variance) - 0.5 * math.log(2.0 * math.pi)
    )
    assert post.z == Z95
    for index, time in enumerate(query):
        cross = math.exp(-0.5 * time ** 2)
        explained = cross ** 2 / variance
        assert post.mean[index] == pytest.approx(cross * alpha, abs=1e-12)
        assert post.std[index] == pytest.approx(math.sqrt(variance - explained), abs=1e-12)
        assert post.std_latent[index] == pytest.approx(math.sqrt(max(1.0 - explained, 0.0)), abs=1e-12)
        assert post.lower[index] == pytest.approx(post.mean[index] - Z95 * post.std[index])
    assert post.std[2] > post.std[0]
    assert post.mean[0] == pytest.approx(1.25)


def test_white_marginal_likelihood_closed_form() -> None:
    y_train = np.array([0.2, -0.4, 0.1, 0.5])
    noise = 0.3
    jitter = 1e-8
    post = gpr_posterior(
        np.arange(4.0),
        y_train,
        np.array([0.0, 3.0]),
        [{"name": "white", "variance": noise}],
        normalize_y=False,
        jitter=jitter,
    )
    scale = noise + jitter
    expected = (
        -0.5 * float(y_train @ y_train) / scale
        - 0.5 * y_train.size * math.log(scale)
        - 0.5 * y_train.size * math.log(2.0 * math.pi)
    )
    assert post.log_marginal_likelihood == pytest.approx(expected, rel=1e-12)
    assert np.allclose(post.mean, 0.0, atol=1e-12)
    assert np.allclose(post.std, math.sqrt(noise), rtol=1e-10)
    assert np.allclose(post.std_latent, 0.0)


def test_sklearn_matches_handwritten_posterior() -> None:
    series = synthetic_pv_series()
    train = series["split"] == "train"
    query = np.array([0.0, 9.75, 12.0, 14.0, 36.0, 37.0, 47.75])
    for cfg in comparison_configs():
        kernel = preset_kernel(
            cfg["kind"],
            length_scale=cfg["length_scale"] if math.isfinite(cfg["length_scale"]) else 3.0,
            variance=cfg["variance"],
            noise_variance=cfg["noise_variance"],
            period=cfg["period"] if math.isfinite(cfg["period"]) else 24.0,
            periodic_length_scale=(
                cfg["periodic_length_scale"] if math.isfinite(cfg["periodic_length_scale"]) else 1.0
            ),
        )
        post = gpr_posterior(series["t_hour"][train], series["power_kw"][train], query, kernel)
        mean, std, lml = sklearn_posterior(
            series["t_hour"][train], series["power_kw"][train], query, kernel
        )
        assert mean == pytest.approx(post.mean, abs=1e-8)
        assert std == pytest.approx(post.std, abs=1e-8)
        assert lml == pytest.approx(post.log_marginal_likelihood_normalized, abs=1e-6)


def test_kernel_prior_changes_gap_and_evidence() -> None:
    series = synthetic_pv_series()
    rows = {
        row["label"]: row
        for row in run_kernel_comparison(series["t_hour"], series["power_kw"], series["split"])
    }
    assert rows["rbf_l1"]["train_rmse"] < rows["rbf_l3"]["train_rmse"] < rows["rbf_l10"]["train_rmse"]
    assert rows["rbf_l3"]["test_rmse"] < rows["rbf_l1"]["test_rmse"]
    assert rows["rbf_l3"]["test_rmse"] < rows["periodic"]["test_rmse"]
    assert rows["rbf_l3"]["test_rmse"] < rows["local_per"]["test_rmse"] < rows["white"]["test_rmse"]
    assert rows["rbf_l1"]["lml"] > rows["rbf_l3"]["lml"] > rows["local_per"]["lml"] > rows["white"]["lml"]
    assert _at(rows["white"], 12.0) == pytest.approx(rows["white"]["y_mean"])
    assert _at(rows["rbf_l3"], 12.0) == pytest.approx(5.0, abs=0.15)
    assert _at(rows["periodic"], 12.0) < 3.2
    assert _at(rows["rbf_l1"], 12.0) < 2.0
    assert rows["rbf_l3"]["coverage_95"] == 1.0
    assert rows["rbf_l10"]["coverage_95"] == 0.0
    assert rows["white"]["coverage_95"] == 0.0
    assert rows["periodic"]["coverage_95"] == 0.0
    assert rows["rbf_l1"]["coverage_95"] < 0.5
    assert rows["white"]["mean_width_latent"] == pytest.approx(0.0, abs=1e-12)
    assert rows["white"]["train_rmse"] == pytest.approx(rows["white"]["y_std"])
    assert rows["rbf_l3"]["test_rmse"] == pytest.approx(0.1193, abs=1e-3)
    assert rows["rbf_l3"]["lml"] == pytest.approx(-51.475, abs=1e-2)
    assert rows["rbf_l1"]["lml"] == pytest.approx(17.111, abs=1e-2)
    assert series["n_train"] == 176 and series["n_test"] == 16


def test_latent_noon_peak_and_day2_cloud() -> None:
    assert latent_pv_power([12.0])[0] == pytest.approx(5.0)
    assert latent_pv_power([3.0])[0] == 0.0
    fraction = (13.0 - 6.0) / 12.0
    clear = 5.0 * math.sin(math.pi * fraction) ** 1.5
    assert latent_pv_power([37.0])[0] == pytest.approx(clear * 0.3)
    series = synthetic_pv_series()
    assert series["n"] == 192
    held = series["t_hour"][series["split"] == "test"]
    assert held[0] == pytest.approx(10.0)
    assert held[-1] == pytest.approx(13.75)
    assert np.all(series["split"][series["t_hour"] == 36.0] == "train")


def test_scores_and_constant_series() -> None:
    scores = regression_scores([0.0, 1.0, 2.0], [0.0, 1.0, 4.0], [-1.0, 0.0, 3.0], [1.0, 2.0, 5.0])
    assert scores["n"] == 3
    assert scores["rmse"] == pytest.approx(math.sqrt(4.0 / 3.0))
    assert scores["mae"] == pytest.approx(2.0 / 3.0)
    assert scores["coverage"] == pytest.approx(2.0 / 3.0)
    assert scores["mean_width"] == pytest.approx(2.0)

    post = gpr_posterior([0.0, 1.0, 2.0], [3.0, 3.0, 3.0], [0.5, 4.0], preset_kernel("rbf"))
    assert post.y_std == 1.0
    assert np.allclose(post.mean, 3.0)


def test_csv_roundtrip_and_committed_sample(tmp_path: Path) -> None:
    fresh = synthetic_pv_series()
    destination = tmp_path / "pv.csv"
    write_pv_csv(destination, fresh)
    loaded = read_pv_csv(destination)
    assert np.allclose(loaded["t_hour"], fresh["t_hour"])
    assert np.allclose(loaded["power_kw"], fresh["power_kw"], atol=5e-9)
    assert np.allclose(loaded["power_true_kw"], fresh["power_true_kw"], atol=5e-9)
    assert list(loaded["split"]) == list(fresh["split"])

    committed = read_pv_csv(DATA)
    assert committed["n_train"] == 176 and committed["n_test"] == 16
    assert np.allclose(committed["power_kw"], fresh["power_kw"], atol=5e-9)
    assert np.allclose(committed["power_true_kw"], fresh["power_true_kw"], atol=5e-9)


def test_make_data_is_loaded_by_unique_module_name(tmp_path: Path) -> None:
    assert "make_data" not in sys.modules
    script = TOOL / "examples" / "make_data.py"
    spec = importlib.util.spec_from_file_location("gpr_kernel_playground_make_data", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.__name__ == "gpr_kernel_playground_make_data"
    assert "make_data" not in sys.modules
    written = module.write_toy_csv(tmp_path / "from_make_data.csv")
    loaded = read_pv_csv(written)
    fresh = synthetic_pv_series()
    assert np.allclose(loaded["power_kw"], fresh["power_kw"], atol=5e-9)


def test_invalid_inputs_raise(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="length_scale"):
        preset_kernel("rbf", length_scale=0.0)
    with pytest.raises(ValueError, match="unknown kernel"):
        gpr_posterior([0.0], [1.0], [0.0], [{"name": "matern", "variance": 1.0}])
    with pytest.raises(ValueError, match="positive definite"):
        gpr_posterior(
            [0.0, 0.0],
            [1.0, 2.0],
            [0.0],
            [{"name": "rbf", "length_scale": 1.0, "variance": 1.0}],
            jitter=0.0,
            normalize_y=False,
        )
    with pytest.raises(ValueError, match="train and test"):
        run_kernel_comparison([0.0, 1.0], [0.0, 1.0], ["train", "train"])
    empty = tmp_path / "empty.csv"
    empty.write_text("t_hour,power_kw,power_true_kw,split\n", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        read_pv_csv(empty)
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="expected columns"):
        read_pv_csv(bad)
    with pytest.raises(ValueError, match="gap"):
        synthetic_pv_series(gap_start=0.0, gap_end=100.0)


def test_run_demo_script() -> None:
    script = TOOL / "examples" / "run_demo.py"
    completed = subprocess.run(
        [sys.executable, str(script)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "n_train=176 n_test=16" in completed.stdout
    assert "rbf_l3" in completed.stdout
    assert "probe t=12.00 truth=5.0000" in completed.stdout
    figure = TOOL / "examples" / "output" / "gpr_kernel_playground_demo.png"
    table = TOOL / "examples" / "output" / "gpr_kernel_metrics.csv"
    assert figure.is_file() and figure.stat().st_size > 1000
    assert table.is_file()
