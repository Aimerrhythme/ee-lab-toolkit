# 局放高频信号去噪与峰值特征提取

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**High-pass + Haar-wavelet denoising of a line-voltage signal, then pulse count, amplitude, width and phase features (Python + MATLAB).**

对一段含 50 Hz 工频、噪声和局放样脉冲的线路电压信号：先用 FFT 高通去掉工频和低次谐波，再做多层 Haar 小波软阈值去噪，然后统计超过阈值的脉冲，导出每个脉冲的峰值幅值、极性、宽度、所在工频相位，并画去噪前后对比图和相位分布直方图。它是局放分类实验里的预处理环节，思路参考 Kaggle [VSB Power Line Fault Detection](https://www.kaggle.com/c/vsb-power-line-fault-detection)（800 000 点/20 ms 的三相信号，高通后找脉冲）。本工具的数据完全合成，不含该竞赛数据。

处理步骤（Python 与 MATLAB 一致）：

1. `highpass_fft`：把频率低于 `fc_hz` 的 FFT 频点置零（零相位、矩形窗，会有吉布斯振铃，课堂上可对照讨论）。
2. `haar_denoise`：`level` 层 Haar DWT，通用阈值 `thr = sigma * sqrt(2 ln N)`，`sigma = median(|d1|) / 0.6745`，对所有细节系数做软阈值，再重构。长度不是 `2^level` 的倍数时，末端用边缘值补齐，结果裁回原长。
3. `detect_pulses`：阈值 `k_sigma * sigma_hp`，`sigma_hp` 是高通后（小波前）信号的 MAD 噪声估计，`MAD = median(|x - median(x)|) / 0.6745`。|去噪信号| 超过阈值的样点，若相邻间隔 ≤ `merge_gap` 个样点，合并为同一个脉冲。
4. 每个脉冲：峰值幅值 = 该段 |y| 最大值，极性 = 峰值处符号，宽度 = 超阈值样点数 / fs（µs），相位 = `360 * mod(f_line * t_peak, 1)`（度），起止样点下标从 0 开始。相位直方图默认 12 个 30° 箱。

软阈值会让短脉冲的幅值偏小、超阈值宽度偏窄（Haar 小波尤其明显），所以输出的幅值与宽度是**去噪后**的相对量，不等于真实放电量。

示例信号：fs = 500 kHz，两个工频周期共 20 000 点；50 Hz 基波 + 0.15 的 3 次谐波 + σ = 0.02 的高斯噪声 + 12 个阻尼振荡脉冲（120 kHz、衰减常数 6 µs，正脉冲在正半周、负脉冲在负半周）。没有学生信息，也不是真实运行数据。`examples/make_data.py` 可重新生成该 CSV。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`（见仓库 `requirements.txt`）；`pytest` 仅测试用。高通与小波都用 numpy 手写，**不需要** SciPy 或 PyWavelets |
| MATLAB R2021b+ | 基础 MATLAB 即可，不需要工具箱（用到 `readmatrix`、`histcounts`、`yline`） |

## Quick start

在仓库根目录执行。

### Python

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python tools/pd-signal-features/examples/run_demo.py
```

读取 `examples/data/synthetic_pd_signal.csv`（列 `t_s,voltage_pu`），把特征表写到 `examples/output/pd_signal_features_demo.csv`，对比图写到同名 `.png`（该目录已 gitignore）。

```python
import sys
sys.path.insert(0, "tools/pd-signal-features/python")
from pd_signal_features import analyze_pd_signal, read_signal

t, v = read_signal("tools/pd-signal-features/examples/data/synthetic_pd_signal.csv")
res = analyze_pd_signal(t, v, fc_hz=10e3, level=4, k_sigma=5.0)
res.summary["n_peaks"], res.features["amplitude"], res.phase_counts
```

### MATLAB

```matlab
cd tools/pd-signal-features/matlab
demo_pd_signal_features
% 或直接调用：
data = readmatrix('../examples/data/synthetic_pd_signal.csv', 'NumHeaderLines', 1);
res = analyze_pd_signal(data(:,1), data(:,2), 'fc_hz', 10e3, 'level', 4, 'k_sigma', 5);
res.summary.n_peaks
```

演示把特征表写到 `examples/output/pd_signal_features_demo_matlab.csv`（列和 Python 相同），图写到同名 `.png`。

### 测试

```bash
python -m pytest tools/pd-signal-features/tests
```

## 参数

| Python / MATLAB | 默认 | 含义 |
|-----------------|------|------|
| `fc_hz` | 10000 | 高通截止频率 (Hz) |
| `level` | 4 | Haar 分解层数 |
| `k_sigma` | 5.0 | 检测阈值 = `k_sigma * sigma_hp` |
| `merge_gap` | 10 | 样点间隔 ≤ 该值的超阈值样点并入同一脉冲 |
| `f_line` | 50 | 工频 (Hz)，用于计算相位 |
| `n_phase_bins` | 12 | 相位直方图箱数（覆盖 0–360°） |

返回值：`features`（列 `id, t_s, phase_deg, polarity, amplitude, width_us, start_idx, end_idx`）、`summary`（脉冲数、正负极性数、平均/最大幅值、平均宽度、噪声 σ、阈值、去噪前后 RMS）、`phase_edges`、`phase_counts`，以及 `raw`、`highpassed`、`denoised` 三条波形。

## Example output

演示图三联：上图是原始电压（工频占满量程，脉冲几乎看不见）；中图灰线是高通后的信号，蓝线是小波去噪后的信号，红色虚线是检测阈值，红色三角标出检出的 12 个脉冲；下图是脉冲数随工频相位的分布，正脉冲集中在 0–90°，负脉冲集中在 180–270°。

## Limitations & teaching disclaimer

- 合成信号、单相、单通道，白噪声假设；真实现场的电晕、载波通信等窄带干扰不会被这套阈值剔除。
- 脉冲宽度是超阈值的宽度，不是放电波形的上升/衰减时间；幅值是去噪后的相对值，不是视在放电量 (pC)。
- 阈值和高通频率没有按任何设备调过，仅用于教学演示，不能用于缺陷诊断或检修决策。
- 本工具按 MIT 许可发布，仅供教学与学习；MATLAB 脚本未在所有版本上逐一验证，请先用演示数据核对结果与 Python 一致。
