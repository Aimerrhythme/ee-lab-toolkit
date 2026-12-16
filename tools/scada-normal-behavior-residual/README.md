# SCADA 正常行为模型残差与异常评分台 (scada-normal-behavior-residual)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Fit a simple normal-behavior model on normal training rows of a CARE-style wind-turbine SCADA sub-dataset, score smoothed residuals, raise threshold alarms and compare them with the annotated event window (Python + MATLAB).**

读取 CARE to Compare 风格的风电机组 SCADA 子数据集，只用 `train_test == train` 且状态正常的行，拟合「目标温度 ~ 其他运行量」的岭回归正常行为模型；在全部数据上算残差（实测 − 预测），做尾部滑动平均平滑，用训练残差的 `mean + k·std` 定阈值，连续超阈值若干点才记为告警；再把预测段的告警与事件标注窗口对照，给出是否检出、检出延迟、事件外误告警数等简单指标，为后续 CARE 评分做准备。示例是**合成数据**，列名沿用 [CARE to Compare](https://zenodo.org/records/15846963) 的布局，不含也不下载原数据集。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`；出图需 `matplotlib`；测试需 `pytest`。不用 pandas / scikit-learn |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（回归用正规方程 + 反斜杠）。Octave 也可运行 |

## Quick start

```bash
python tools/scada-normal-behavior-residual/examples/run_demo.py
pytest -q tools/scada-normal-behavior-residual/tests
```

```matlab
cd tools/scada-normal-behavior-residual/matlab
demo_scada_normal_behavior_residual
```

两边打印同一份摘要，残差表和图写到 `examples/output/`（已 gitignore）：Python 写 `scada_normal_behavior_residual_demo.csv/.png`，MATLAB 写 `*_matlab.csv/.png`。重新生成示例数据：`python examples/make_data.py`（种子 20261216）。

## Method

1. 跳过空行与 `#` 注释，自动识别 `;` 或 `,` 分隔；按列名取 `id`、`train_test`、`status_type_id` 和传感器列。
2. 拟合行 = `train_test == train` 且 `status_type_id ∈ normal_status`（默认 0、2）且数值有限。特征用拟合行的均值/标准差标准化。
3. 岭回归 `target ~ 1 + features`：解正规方程 `(AᵀA + ridge·diag(0,1,…,1)) β = Aᵀy`，只惩罚斜率，不惩罚截距。
4. 残差 `r = measured − predicted`；得分 `s` = 最近 `smooth_window` 个残差的尾部滑动平均（开头窗口不足时用已有点数）。
5. 阈值 `thr = mean(s_fit) + k_sigma · std(s_fit)`（总体标准差）。得分连续 `min_consecutive` 个点高于阈值才记告警。这是单侧阈值，适合「温度偏高」类故障。
6. 只在预测段评估告警：事件内告警数、事件外告警数（误告警）、是否检出、首个事件内告警相对 `event_start_id` 的延迟（步数与小时）、事件覆盖率、事件外误告警率。
7. 出图：上图实测与预测目标；下图残差、平滑得分、阈值、告警标记；两图都画训练/预测分界线和事件窗口阴影。

## Input

- `examples/data/scada_dataset_synth.csv`：合成，7200 行 10 分钟数据（42 天训练 + 8 天预测），`;` 分隔，列为 `time_stamp;asset_id;id;train_test;status_type_id;wind_speed_3_avg;power_30_avg;sensor_5_avg;sensor_0_avg;sensor_11_avg;sensor_12_avg`。训练段里有停机、检修、故障停运等非正常状态行。文件头写明 SYNTHETIC。
- `examples/data/event_info_synth.csv`：合成事件表，列为 `event_id;event_label;event_start;event_end;event_start_id;event_end_id;event_description;asset_id`，示例是一个 `anomaly` 事件（齿轮箱发热，id 6608..6948）。
- 传感器含义映射是教学用的假设：`sensor_5_avg` 发电机转速，`sensor_0_avg` 环境温度，`sensor_11_avg` 机舱温度，`sensor_12_avg` 齿轮箱油温。

## API

```python
scada_normal_behavior_residual(csv_path, event_csv=None, target="sensor_12_avg", features=DEFAULT_FEATURES,
                               ridge=1e-6, smooth_window=6, k_sigma=4.0, min_consecutive=6,
                               normal_status=(0, 2), event_id=None, minutes_per_step=10.0,
                               output_csv=None, output_png=None, show=False)
```

```matlab
res = scada_normal_behavior_residual(csv_path, event_csv, target, features, ridge, smooth_window, ...
    k_sigma, min_consecutive, normal_status, event_id, minutes_per_step, output_csv, output_png)  % 可省略或 []
```

| Argument | Meaning |
|----------|---------|
| `csv_path` | SCADA 子数据集 CSV |
| `event_csv` | 事件信息 CSV，可不给（不给则只输出告警计数） |
| `target` | 被预测的目标传感器，默认 `sensor_12_avg` |
| `features` | 解释变量列名列表，默认风速、功率、转速、环境温度、机舱温度 |
| `ridge` | 斜率的岭惩罚，默认 1e-6 |
| `smooth_window` | 残差尾部滑动平均窗口（点数），默认 6（1 小时） |
| `k_sigma` | 阈值 = 均值 + k·标准差，默认 4 |
| `min_consecutive` | 连续超阈值点数，默认 6 |
| `normal_status` | 视为正常的 `status_type_id`，默认 `[0 2]` |
| `event_id` | 事件表中选取的事件，默认第一行 |
| `minutes_per_step` | 每个采样点的分钟数，用于把延迟换成小时，默认 10 |
| `output_csv` / `output_png` | 残差表与图的输出路径，可不给 |

返回：`n_fit`、`coef`、`threshold`、`residual`、`score`、`alarm`、`in_event`、`event`、`metrics`、`train_rmse` 等。列缺失时 Python 抛 `ValueError`，MATLAB 抛 `error`。

## Example output

示例摘要：7200 行，拟合行 5956，训练拟合 RMSE 约 2.06；阈值约 7.28。预测段告警 87 个，其中事件内 86 个、事件外误告警 1 个；事件检出，首个事件内告警在 id 6719，延迟 111 步（18.5 小时），事件覆盖率约 0.25。残差表列为 `id,time_stamp,train_test,status_type_id,measured,predicted,residual,score,threshold,alarm,in_event`。

## Limitations & teaching disclaimer

- 合成数据只用来演示流程，数值不代表任何真实机组；换成 CARE 原数据后需重新选目标传感器、特征和阈值。
- 只用线性/岭回归，没有做 PCA 重构，也没有按状态再细分；单侧阈值只针对目标偏高的异常。
- 输出的是简化指标，**不是完整的 CARE 评分**（CARE 评分还包含 Coverage、Accuracy、Reliability、Earliness 等多项）。
- 特征之间高度相关时系数不易单独解释，但预测值仍可用。
- 教学辅助用途，结果不作为风机运维或故障诊断依据。MIT 许可。
