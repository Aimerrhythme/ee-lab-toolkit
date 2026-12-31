# 天空图像云量红蓝比与光伏爬坡特征提取 (skippd-sky-cloud-ratio)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Estimate instantaneous cloud fraction from sky-image red-blue ratios, then compare it with PV power and with the 5 min and 15 min forward ramp rates (Python + MATLAB).**

读取一组按时间排列的天空图像和同一时刻的光伏功率，演示「图像视觉特征如何服务光伏超短期预测」的第一步：

1. 对每个像素计算红蓝比 **RBR = R / max(B, 1)**。蓝天的蓝通道明显高于红通道，RBR 较低；白云偏灰白，RBR 接近 1。
2. 当 **RBR ≥ rbr_threshold**（默认 0.6）时把该像素记为云。饱和的太阳圆盘（R ≥ 245、G ≥ 235、B ≥ 180）不计入有效像素，避免把太阳当成云。
3. **云量占比** cloud_fraction = 云像素数 / 有效像素数。同时给出有效像素上的平均 RBR，以及归一化红蓝比 **NRBR = (R − B) / (R + B)** 的平均值。
4. 按时间戳对齐光伏功率，计算向前的爬坡率：

   ramp_h = (P(t + h) − P(t)) / h    （kW/min，h = 5 或 15 分钟）

   序列末尾没有未来样本的行记为 `nan`，不参与相关计算。
5. 另外给出过去 5 分钟云量占比的变化 d_cloud_5min，用来对照「瞬时云量」和「云量变化」哪个更贴近随后的爬坡。

输出逐帧特征表、汇总相关，以及一张六宫格图：云量最低 / 中位 / 最高的三张天空图，云量与功率的双轴曲线，云量对 15 分钟爬坡的散点，以及 5 分钟云量变化对 15 分钟爬坡的散点。

示例数据由 `examples/make_data.py` **合成**：97 张 64×64 天空图，2026-06-15 08:00 到 16:00，每 5 分钟一张，并配合同一时间戳的光伏功率。图像是蓝天、饱和太阳圆盘和灰白云块，云块数量和大小随合成云量变化。功率是晴空钟形曲线乘以 (1 − 0.78 × 滞后一步的云量)，再加很小的噪声。它模仿 [SKIPP'D](https://github.com/yuhao-nie/Stanford-solar-forecasting-dataset) 的「天空图像 + 光伏功率」配对形式，但**没有下载**该数据集，也不含真实相机或电站记录。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`；读 PNG 和出图需 `matplotlib`；测试需 `pytest`。不用 pandas / Pillow |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（`imread` 读 PNG）。本仓库用 Octave 9.4 核对，双轴曲线使用 `plotyy`，不用 Octave 没有的 `yyaxis` |

## Quick start

```bash
# 在仓库根目录
python tools/skippd-sky-cloud-ratio/examples/run_demo.py
pytest -q tools/skippd-sky-cloud-ratio
```

```matlab
cd tools/skippd-sky-cloud-ratio/matlab
demo_skippd_sky_cloud_ratio
```

Python 把 CSV 和图片写到 `examples/output/skippd_sky_cloud_ratio/`，MATLAB 写到 `examples/output/skippd_sky_cloud_ratio_matlab/`。`output/` 已加入 gitignore。重新生成合成数据：在 `examples/` 下运行 `python make_data.py`（种子 20261231）。

在自己的代码里调用：

```python
import sys
sys.path.insert(0, "tools/skippd-sky-cloud-ratio/python")
from skippd_sky_cloud_ratio import skippd_sky_cloud_ratio

res = skippd_sky_cloud_ratio("manifest.csv", "pv_power.csv", rbr_threshold=0.6, output_dir="out")
print(res["summary"]["corr_cloud_power"])
```

```matlab
res = skippd_sky_cloud_ratio('manifest.csv', 'pv_power.csv', 'rbr_threshold', 0.6, 'output_dir', 'out');
```

## Input format

`manifest.csv`：

| Column | Meaning |
|--------|---------|
| `timestamp` | `yyyy-mm-dd HH:MM`，与功率表按字符串精确对齐 |
| `image` | 相对 manifest 所在目录的图像路径，PNG |

`pv_power.csv`：

| Column | Unit | Meaning |
|--------|------|---------|
| `timestamp` | - | 与 manifest 相同的时间戳 |
| `pv_power_kw` | kW | 该时刻光伏功率 |

图像路径相对 manifest 文件所在目录解析。manifest 中的每个时间戳都必须能在功率表里找到。

## Parameters

| Python 参数 | MATLAB 选项 | Default | Meaning |
|-------------|-------------|---------|---------|
| `manifest_csv` | 第 1 个参数 | - | 图像清单 |
| `power_csv` | 第 2 个参数 | - | 光伏功率表 |
| `rbr_threshold` | `'rbr_threshold'` | 0.6 | 像素判为云的 RBR 阈值 |
| `output_dir` | `'output_dir'` | 无 | 输出目录；不给时只返回结果 |
| `make_plot` | `'make_plot'` | true | 是否输出六宫格图 |
| `horizons` | 固定 5 与 15 | (5, 15) | 向前爬坡的分钟数。MATLAB 版固定为 5 和 15 |

## Outputs

| File | Content |
|------|---------|
| `sky_cloud_features.csv` | 每帧的 `mean_rbr`、`mean_nrbr`、`cloud_fraction`、`valid_fraction`、`d_cloud_5min`、`pv_power_kw`，以及 5/15 分钟的功率差和爬坡率 |
| `sky_cloud_summary.csv` | 帧数、阈值、云量均值/最小/最大，以及云量与功率、云量与 5/15 分钟爬坡、云量变化与 15 分钟爬坡的皮尔逊相关和有效样本数 |
| `sky_cloud_ratio.png` | 六宫格图 |

## Example output

合成示例（97 帧，阈值 0.6）：

```text
images: 97
rbr_threshold: 0.600
cloud_fraction mean/min/max: 0.2262 / 0.0522 / 0.6139
corr(cloud_fraction, pv_power): -0.6422  n=97
corr(cloud_fraction, ramp_5min): -0.1498  n=96
corr(cloud_fraction, ramp_15min): -0.0260  n=94
corr(d_cloud_5min, ramp_15min): -0.2608  n=93
```

- 云量占比和同时刻功率明显负相关（−0.64）：云多时功率偏低。曲线上两次云量抬升都对应功率下凹。
- 瞬时云量占比和随后 5 分钟、15 分钟爬坡的相关很弱（−0.15 和 −0.03）。云量高说明此刻功率已经被压低，并不直接等于接下来还会继续下降。
- 过去 5 分钟云量的变化和 15 分钟爬坡的相关稍强一些（−0.26）：云量正在增加时，随后功率更倾向于下降。这个关系仍然不强，因为功率还跟着晴空曲线走，而且合成功率相对云量滞后了一步。
- 课堂可以据此讨论：做超短期爬坡预测时，图像特征往往要做成变化量、差分或短序列，而不是只放一张图的瞬时云量。

Octave 9.4 运行 MATLAB 版，两个输出 CSV 与 Python 逐字节一致。

## Limitations

- RBR 阈值是固定值，没有按相机、曝光或太阳高度自适应。真实全天空图像还要处理镜头畸变、遮挡和太阳周围的光晕。
- 太阳圆盘排除规则是简单的亮度阈值，只适合示例里这种饱和亮斑。
- 爬坡按时间戳精确匹配 t+h，不做插值；缺帧时该行爬坡为 `nan`。
- 合成数据只用于演示流程，相关数值不代表真实 SKIPP'D 或电站的预测效果。
- 教学辅助用途；结果不作为光伏功率预测投运或调度依据。请勿提交学生姓名学号或未公开真实数据。

## License

MIT，见仓库根目录 [LICENSE](../../LICENSE)。
