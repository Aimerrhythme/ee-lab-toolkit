# 定子电流频谱与断条边频标注工具 (mcsa-sideband-spectrum)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Motor current signature analysis (MCSA): slip from speed, windowed FFT of the stator current, and broken-rotor-bar sideband markers at (1±2ks)f (Python + MATLAB).**

读取一份同时含健康电机与断条电机定子电流的 CSV，由转速估算转差率 `s = (n_s - n) / n_s`，对两路电流分别加窗做 FFT，得到以各自基波为 0 dB 的幅值谱，在 `(1 ± 2ks)f` 附近搜索边频峰值，输出健康与断条频谱对比图和边频幅值表。表里的边频 dB 值可以直接作为断条分类实验的特征。示例数据是合成的 5 s、2 kHz 记录，没有实测电机数据。

思路参考公开的 MCSA 断条数据集 [lias-laboratory/mcsa-dc](https://github.com/lias-laboratory/mcsa-dc) 及其配套论文（[Sensors 2022, 22, 9494](https://doi.org/10.3390/s22239494)），但本工具不下载、不读取该数据集。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`。出图：`matplotlib`。不用 pandas、scipy |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（不用 Signal Processing Toolbox 的 `hann`，窗函数手写）。Octave 9 也可运行 |

## Quick start

在仓库根目录：

```bash
python tools/mcsa-sideband-spectrum/examples/run_demo.py
pytest -q tools/mcsa-sideband-spectrum/tests
```

在工具目录 `tools/mcsa-sideband-spectrum` 下：

```bash
python examples/run_demo.py
```

```matlab
cd matlab
demo_mcsa_sideband_spectrum
```

两边打印同一段摘要，并把图和边频幅值表写到 `examples/output/`（已 gitignore）。Python 写 `mcsa_sideband_spectrum_demo.png` / `.csv`，MATLAB 写 `*_matlab.png` / `*_matlab.csv`。

重新生成示例 CSV（固定公式 + 固定随机种子）：`python tools/mcsa-sideband-spectrum/examples/make_data.py`。

## Method

1. **采样率**：由 `t_s` 相邻差分的中位数得到 `fs`。
2. **转差率**：同步转速 `n_s = 120 f / p`。优先级：直接给 `slip` > 给 `speed_rpm` > 转速列 `speed_rpm` 的中位数。
3. **频谱**：去掉均值，乘对称 Hann（或 Hamming、矩形）窗，单边峰值幅值 `2|X| / Σw`。dB 以该条记录在 `f` 附近的基波峰值为 0 dB。
4. **边频**：对 `k = 1..k_max`，期望频率 `(1 - 2ks)f`（lower）与 `(1 + 2ks)f`（upper），在 ±`search_tol_hz` 内取最大的 FFT 频点，不做插值。
5. **对比**：`rise_db` 是同一 `(k, side)` 上断条 dB 减健康 dB；`above_threshold` 表示该边频 dB 不低于 `threshold_db`。特征 `k1_mean_db` 是 k=1 上下边频 dB 的平均。

## Input

`examples/data/mcsa_stator_current.csv`：`t_s,i_healthy_a,i_broken_a,speed_rpm`，10000 行，`fs = 2000 Hz`，5 s。电流为 50 Hz 基波（峰值 10 A）加 `(1±2s)f`、`(1±4s)f` 边频、很小的 3 次谐波和高斯噪声；断条记录的 k=1 边频约为基波的 2.5% / 1.8%，健康记录约为 0.12% / 0.10%。转速列均值 1455 rpm，带少量波动。转速列可以省略，此时必须传 `slip` 或 `speed_rpm`。

## API

```python
mcsa_sideband_spectrum(
    csv_path, f_supply=50.0, poles=4, speed_rpm=None, slip=None,
    healthy_col="i_healthy_a", broken_col="i_broken_a", time_col="t_s", speed_col="speed_rpm",
    window="hann", k_max=2, search_tol_hz=0.6, threshold_db=-50.0, span_hz=12.0,
    output_csv=None, output_png=None, show=False,
)
```

MATLAB 使用同名参数对，例如 `mcsa_sideband_spectrum(csv, 'poles', 4, 'k_max', 2)`。

| 参数 | 默认 | 含义 |
|---|---|---|
| `f_supply` | 50 | 电源频率 f (Hz) |
| `poles` | 4 | 极数 p，偶数且 ≥ 2 |
| `speed_rpm` | 无 | 直接给转速；覆盖转速列 |
| `slip` | 无 | 直接给转差率；优先级最高 |
| `healthy_col`, `broken_col` | `i_healthy_a`, `i_broken_a` | 两路电流列名 |
| `time_col`, `speed_col` | `t_s`, `speed_rpm` | 时间列、转速列列名 |
| `window` | `hann` | `hann`、`hamming` 或 `rect` |
| `k_max` | 2 | 边频阶数上限 |
| `search_tol_hz` | 0.6 | 边频搜索半宽 (Hz)，必须小于边频间距 `2sf` |
| `threshold_db` | -50 | 边频“明显”的课堂阈值 (dB) |
| `span_hz` | 12 | 频谱图横轴范围 `f ± span_hz` |
| `output_csv` | 无 | 边频幅值表 |
| `output_png` | 无 | 上：前 0.2 s 电流；下：健康与断条 dB 谱及边频标注 |

返回字段（Python dict / MATLAB struct）包括 `fs`、`n`、`slip`、`speed_rpm`、`speed_source`、`sync_rpm`、`spectra`、`fundamental`、`table`、`features`、`summary`。`table` 每行含 `record`、`k`、`side`、`f_expected_hz`、`f_peak_hz`、`amp_a`、`db_rel_fundamental`、`rise_db`、`above_threshold`。

## Example output

4 极、50 Hz，`n_s = 1500 rpm`，转速列中位数 1455.11 rpm，`s = 0.02993`，`2sf = 2.993 Hz`，Hann 窗。

| 记录 | k | 边频 | 期望 (Hz) | 峰值频点 (Hz) | 相对基波 (dB) | 断条 − 健康 (dB) |
|---|---|---|---|---|---|---|
| healthy | 1 | lower | 47.007 | 47.000 | -58.14 | 26.08 |
| healthy | 1 | upper | 52.993 | 53.000 | -60.85 | 25.89 |
| healthy | 2 | lower | 44.015 | 44.000 | -66.99 | 16.37 |
| healthy | 2 | upper | 55.985 | 56.000 | -67.77 | 13.72 |
| broken | 1 | lower | 47.007 | 47.000 | -32.06 | 26.08 |
| broken | 1 | upper | 52.993 | 53.000 | -34.96 | 25.89 |
| broken | 2 | lower | 44.015 | 44.000 | -50.62 | 16.37 |
| broken | 2 | upper | 55.985 | 56.000 | -54.05 | 13.72 |

k=1 特征：健康 `k1_mean = -59.49 dB`，断条 `k1_mean = -33.51 dB`。图的下半部分把两条 dB 谱叠在一起，灰色虚线标出 `(1±2s)f` 与 `(1±4s)f`，圆圈是搜到的峰值；断条的红色峰明显高于健康的蓝色峰。频率分辨率 `fs/n = 0.2 Hz`，所以峰值频点落在 47.0 与 53.0 Hz。

## Limitations & teaching disclaimer

- 只处理稳态、近似恒速记录；转速波动大或变频供电时，边频会展宽甚至消失，本工具不做阶次跟踪。
- 边频取搜索窗内最大频点，受频率分辨率与窗泄漏影响；轻载（s 很小）时边频贴近基波，可能被基波旁瓣淹没。记录越长，分辨率越高。
- 边频升高也可能来自负载周期性波动、气隙偏心或电源不平衡，不能单凭边频判定断条。
- `threshold_db = -50 dB` 只是课堂演示用的默认值，不是标准判据。
- 合成数据的边频幅值是人为设定的，不代表真实电机。

教学辅助用途。结果不作为电机故障诊断、检修决策或工程投运依据。请勿把未公开的实测数据或学生信息提交进仓库。MIT License。
