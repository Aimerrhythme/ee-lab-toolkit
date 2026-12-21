# 磁芯损耗 Steinmetz 公式拟合与误差对照工具 (magnet-steinmetz-baseline)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Fit the classic Steinmetz core-loss equation P_v = k·f^α·B^β by least squares in log coordinates, and report relative-error distributions as a physics baseline for neural-network loss prediction (Python + MATLAB).**

输入频率 f、磁通密度峰值 B 与磁芯损耗密度 P_v 的数据表，在对数坐标下用最小二乘拟合经典 Steinmetz 公式

`
ln(P_v) = ln(k) + α·ln(f) + β·ln(B)
`

得到参数 k、α、β，再回到原单位计算拟合损耗与相对误差 (P_fit − P_meas) / P_meas。输出参数与误差指标表、逐频率误差表、按频率分组的 P_v–B 双对数拟合图，以及相对误差直方图和相对误差随 B 的散点图。作为后续用神经网络预测磁芯损耗时的物理基线：先看一个三参数幂律能做到多准，再判断更复杂的模型带来了多少提升。

数据格式参考公开磁芯损耗数据库的测量表（频率、磁通密度、体积损耗密度），例如 [PrincetonUniversity/magnet](https://github.com/PrincetonUniversity/magnet)。示例 CSV 由 `examples/make_data.py` **合成**，不是实测数据，也不从该数据库下载。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`；测试需 `pytest`。不用 pandas / scipy |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（反斜杠最小二乘、`plot`、`bar`） |

## Quick start

`bash
# 在仓库根目录
python tools/magnet-steinmetz-baseline/examples/run_demo.py
pytest -q tools/magnet-steinmetz-baseline
`

`matlab
cd tools/magnet-steinmetz-baseline/matlab
demo_magnet_steinmetz_baseline
`

Python 把 CSV 和图片写到 `examples/output/magnet_steinmetz_baseline/`，MATLAB 写到 `examples/output/magnet_steinmetz_baseline_matlab/`。`output/` 已加入 gitignore。重新生成合成数据：在 `examples/` 下运行 `python make_data.py`（种子 20261221）。

## Input format

| Column | Unit | Meaning |
|--------|------|---------|
| `f_hz` | Hz | 激励频率 |
| `b_pk_t` | T | 磁通密度峰值 B |
| `p_v_w_m3` | W/m^3 | 体积磁芯损耗密度 |

三列都必须为正数且有限；至少 4 行；f 与 B 都要至少有两个不同取值。其他列（如 `sample_id`）会被忽略。若你的数据用 kW/m^3 或 mW/cm^3，只需换算单位，α、β 不变，k 随单位缩放。注意 k 的数值依赖 f 与 B 所用单位，比较文献参数时要先统一单位。

## Method

1. **读取与检查**：按列名读取三列，空值、非数值、非正数直接报错。
2. **对数线性化**：构造设计矩阵 `[1, ln(f), ln(B)]`，对 `ln(P_v)` 做普通最小二乘（Python `numpy.linalg.lstsq`，MATLAB `X \ y`）。
3. **参数还原**：`k = exp(截距)`，α、β 为另外两个系数。
4. **拟合值**：`P_fit = k · f^α · B^β`。
5. **误差**：相对误差 `e = (P_fit − P_meas) / P_meas`；MAPE、中位数绝对百分比误差、最大绝对百分比误差、平均相对误差（带符号，看整体偏高或偏低）；对数域 RMSE 与 R²。
6. **逐频率统计**：按文件中频率首次出现的顺序列出每个频率的样本数、MAPE 和平均相对误差。
7. **作图**：`steinmetz_fit.png` 为每个频率一组实测点加拟合直线（双对数坐标）；`steinmetz_error.png` 左为相对误差直方图，右为相对误差对 B 的散点（按频率着色）。

在对数域做最小二乘等价于最小化对数误差，而不是原单位的平方误差，这是 Steinmetz 参数拟合的常用做法；对数域 R² 很高时，原单位的相对误差仍可能达到百分之十几。

## API

`python
magnet_steinmetz_baseline(csv_path, output_dir=None)
`

`matlab
res = magnet_steinmetz_baseline(csv_path, 'output_dir', ...)
`

| Argument | Meaning |
|----------|---------|
| `csv_path` | 磁芯损耗 CSV 路径 |
| `output_dir` | 输出目录；不给则只返回结果、不写文件 |

Python 返回字典：`n`、`params`（`k`、`alpha`、`beta`）、`metrics`、`frequencies_hz`、`per_frequency`、`p_pred`、`rel_error`、`files`。MATLAB 返回同名字段的结构体（拟合值为 `p_fit`，`per_frequency` 为 n×4 矩阵 `[f_hz, n, mape_pct, mean_rel_pct]`）。

辅助函数（Python）：`load_core_loss`、`fit_steinmetz`、`steinmetz_predict`、`error_metrics`。

## Outputs

| File | Content |
|------|---------|
| `steinmetz_params.csv` | `n,k,alpha,beta,r2_log,rmse_log,mape_pct,median_ape_pct,max_ape_pct,mean_rel_pct` |
| `steinmetz_predictions.csv` | 每行一个样本：`index,f_hz,b_pk_t,p_v_w_m3,p_fit_w_m3,rel_error` |
| `steinmetz_per_frequency.csv` | `f_hz,n,mape_pct,mean_rel_pct` |
| `steinmetz_fit.png` | 双对数 P_v–B 图：每个频率的实测点与 Steinmetz 拟合直线 |
| `steinmetz_error.png` | 左：相对误差直方图；右：相对误差随 B 的变化，按频率着色 |

## Example output

合成数据：5 个频率（50、100、200、300、500 kHz）× 8 个磁通密度（0.03–0.26 T），共 40 行。生成时在幂律之外加入了随 ln(B) 变化的轻微弯曲和 4% 的对数正态噪声，所以单一 Steinmetz 公式不能完全拟合。

`text
rows=40  frequencies=50000,100000,200000,300000,500000
k=17.5735  alpha=1.5347  beta=2.4531
r2_log=0.9940  rmse_log=0.1658
MAPE=14.23%  median_APE=13.76%  max_APE=31.08%  mean_rel=1.35%
  f_hz      n   MAPE%   mean_rel%
  50000      8   16.59       2.78
  100000     8   11.15      -0.84
  200000     8   13.64       2.77
  300000     8   15.41      -1.22
  500000     8   14.34       3.24
`

对数域 R² 为 0.994，看起来拟合很好，但 MAPE 仍有 14.2%，最大绝对相对误差 31.1%。相对误差随 B 呈“中间偏高、两端偏低”的弯曲形状，这正是合成时加入的曲率：直线型的 Steinmetz 拟合无法表达它。这个残差形状可以作为引入温度项、改进 Steinmetz 公式或神经网络模型的出发点。Python 与 Octave 9.4 输出的三个 CSV 完全一致。

## Limitations & teaching disclaimer

- 示例是合成数据，只用来演示对数最小二乘拟合和误差分析，参数数值不代表任何真实磁芯材料。
- 经典 Steinmetz 公式只适用于正弦激励；非正弦波形需要 iGSE 等改进形式，本工具未实现。
- 本工具不包含温度。真实磁芯损耗随温度明显变化，跨温度拟合时应分段或加入温度项。
- 对数最小二乘对小损耗样本给予相对更大的权重；若关心绝对损耗误差，应另外报告原单位的 RMSE。
- 教学辅助用途，结果不作为磁性元件设计、损耗核算或产品选型依据。MIT 许可。请勿提交学生姓名、学号或未公开的实测数据。
