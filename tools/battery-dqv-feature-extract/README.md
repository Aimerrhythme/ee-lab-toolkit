# 锂电池前 100 周 ΔQ(V) 曲线与方差特征提取器 (battery-dqv-feature-extract)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Interpolate the discharge capacity Q(V) of cycle 10 and cycle 100 of lithium-ion cells onto one voltage grid, compute the ΔQ(V) = Q100(V) − Q10(V) curve and its variance, minimum, mean, skewness and kurtosis, and draw the log-log scatter of these early-cycle features against cycle life (Python + MATLAB).**

读取多只锂电池早期循环的放电数据（长表：`cell_id, cycle, voltage_v, discharge_capacity_ah`，可选 `cycle_life`），对每只电池：

1. 取第 10 周与第 100 周的放电曲线，按电压升序排列，重复电压取平均；
2. 在两周曲线共同覆盖的电压窗口上建立统一电压网格（默认 1000 点），线性插值得到 Q10(V) 与 Q100(V)；
3. 计算 **ΔQ(V) = Q100(V) − Q10(V)**；
4. 提取 ΔQ(V) 的统计特征：方差 var、最小值 min、均值 mean、偏度 skewness、峰度 kurtosis，以及 log10(var) 和 log10(|min|)；
5. 若给出 `cycle_life`，对 log10(循环寿命) 与 log10(var(ΔQ))、log10(|min ΔQ|) 分别做一元线性回归，输出斜率、Pearson 相关系数和 R²。

这是 Severson 等人（*Nature Energy*, 2019, “Data-driven prediction of battery cycle life before capacity degradation”）早期寿命预测流程的第一步：只用前 100 周的放电曲线，就能得到与循环寿命强相关的特征，再交给线性/弹性网络模型。本工具只做特征提取与相关性展示，不训练寿命预测模型。

与仓库中的 `battery-capacity-fade-extract` 不同：那个工具逐圈积分放电容量得到容量衰减曲线与 SOH；本工具比较同一只电池两个早期循环的 **Q(V) 曲线形状差异**。

示例 CSV 由 `examples/make_data.py` **合成**（24 只电池，LFP 风格的平台放电曲线，退化越快的电池 ΔQ(V) 变化越大、寿命越短），不是 MIT/Stanford 数据集，也不下载或再分发任何公开数据。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`；测试需 `pytest`。不用 pandas / scipy |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（`interp1`、`accumarray`、`polyfit`、`corrcoef`） |

## Quick start

```bash
# 在仓库根目录
python tools/battery-dqv-feature-extract/examples/run_demo.py
pytest -q tools/battery-dqv-feature-extract
```

```matlab
cd tools/battery-dqv-feature-extract/matlab
demo_battery_dqv_feature_extract
```

Python 把 CSV 和图片写到 `examples/output/battery_dqv_feature_extract/`，MATLAB 写到 `examples/output/battery_dqv_feature_extract_matlab/`。`output/` 已加入 gitignore。重新生成合成数据：在 `examples/` 下运行 `python make_data.py`（种子 20261223）。

## Input format

长表，每行一个放电采样点：

| Column | Unit | Meaning |
|--------|------|---------|
| `cell_id` | - | 电池编号，按首次出现顺序处理 |
| `cycle` | - | 循环序号，至少包含 `cycle_early` 与 `cycle_late` 两周 |
| `voltage_v` | V | 放电电压（放电过程中下降，顺序不限） |
| `discharge_capacity_ah` | Ah | 该点累计放电容量 Q，≥ 0 |
| `cycle_life` | cycles | 可选；该电池的循环寿命，同一电池必须相同 |

## Parameters

| Python 参数 / MATLAB 名称-值 | Default | Meaning |
|------|---------|---------|
| `cycle_early` | 10 | 基准早期循环 |
| `cycle_late` | 100 | 对比循环 |
| `n_grid` | 1000 | 电压网格点数（≥ 10） |
| `v_min`, `v_max` | 自动 | 可选，限制电压窗口；默认取两周曲线的公共电压范围 |
| `output_dir` | 无 | 输出目录 |
| `make_plot` | true | 是否保存三联图 |

方差、偏度、峰度都用**总体矩**（除以 N），与 MATLAB `var(x, 1)`、`skewness(x, 1)`、`kurtosis(x, 1)` 一致。

## Outputs

| File | Content |
|------|---------|
| `dqv_features.csv` | 每只电池一行：`cell_id, cycle_life, v_low, v_high, var_dq, min_dq, mean_dq, skew_dq, kurt_dq, log10_var_dq, log10_abs_min_dq, q_early_end_ah, q_late_end_ah` |
| `dqv_curves.csv` | 长表：`cell_id, voltage_v, q_early_ah, q_late_ah, delta_q_ah` |
| `dqv_life_fit.csv` | 仅当有 `cycle_life`：`feature, n, intercept, slope, pearson_r, r2` |
| `dqv_features.png` | 三联图：按寿命着色的 ΔQ(V) 曲线；log10 var(ΔQ) 对 log10 寿命散点与拟合线；log10 \|min ΔQ\| 对 log10 寿命散点与拟合线 |

## Example output

合成 24 只电池的演示结果：

- ΔQ(V) 在平台区接近一个小的负常数，在放电末端（约 3.1–3.25 V）出现明显的负峰，寿命越短的电池负峰越深；
- log10(寿命) 对 log10 var(ΔQ)：斜率 −0.3017，Pearson r = −0.9524，R² = 0.9070；
- log10(寿命) 对 log10 \|min ΔQ\|：斜率 −0.7769，Pearson r = −0.9606，R² = 0.9227。

Python 与 Octave 9.4 的 `dqv_features.csv`、`dqv_life_fit.csv` 逐字一致，`dqv_curves.csv` 数值最大差约 1e−18。

## API

```python
from battery_dqv_feature_extract import battery_dqv_feature_extract
res = battery_dqv_feature_extract("cells.csv", cycle_early=10, cycle_late=100, output_dir="out")
```

```matlab
res = battery_dqv_feature_extract('cells.csv', 'cycle_early', 10, 'cycle_late', 100, 'output_dir', 'out');
```

## Limitations

- 只处理放电曲线上的 Q(V)；要求输入已是累计放电容量，不做电流积分。
- 线性插值，未做平滑；噪声很大的曲线会抬高方差特征。
- 合成数据只用于演示流程，数值不代表真实电池。
- 教学辅助用途；结果不作为电池选型、寿命判定或工程投运依据。请勿提交学生姓名学号或未公开真实数据。

## License

MIT，见仓库根目录 [LICENSE](../../LICENSE)。
