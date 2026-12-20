# PMSM 台架温度数据滑窗与滞后特征构建 (pmsm-temp-feature-lag)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Build leakage-safe lag and trailing-mean features for PMSM bench temperature regression, splitting whole operating profiles into train and test (Python + MATLAB).**

读取永磁同步电机台架 CSV（`profile_id`、电流、电压、转速、冷却液温度、永磁体温度等），按连续的工况段 `profile_id` 切分，避免滑动窗口或滞后跨越工况边界而造成数据泄漏。生成电流幅值 `i_s`、铜耗代理 `i_s2 = i_d^2 + i_q^2`、电压幅值 `u_s`，以及 `i_s2` 的尾随滑动均值和 `i_s2`/`i_s` 的滞后项。每个工况段开头历史不足的样本会被丢掉。训练/测试按整段工况划分：按首次出现顺序，最后 `n_test_profiles` 个 `profile_id` 作为测试集。同时计算这些热效应特征与永磁体温度 `pm` 的皮尔逊相关系数，并画温度/电流平方时序图和相关性散点图，给后续温度回归实验打底。

列布局参考公开的电机温度数据集（[upb-lea/deep-pmsm](https://github.com/upb-lea/deep-pmsm)）。示例 CSV 由 `examples/make_data.py` **合成**，不是实测台架数据，也不从该仓库下载。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`；测试需 `pytest`。不用 pandas |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（`readtable`、`plot`、`scatter`） |

## Quick start

```bash
# 在仓库根目录
python tools/pmsm-temp-feature-lag/examples/run_demo.py
pytest -q tools/pmsm-temp-feature-lag
```

```matlab
cd tools/pmsm-temp-feature-lag/matlab
demo_pmsm_temp_feature_lag
```

Python 把 CSV 和图片写到 `examples/output/pmsm_temp_feature_lag/`，MATLAB 写到 `examples/output/pmsm_temp_feature_lag_matlab/`。`output/` 已加入 gitignore。重新生成合成数据：在 `examples/` 下运行 `python make_data.py`（种子 20261220）。

## Method

1. **读取**：CSV 必须含 `profile_id`、`i_d`、`i_q`、`pm`。可选列若存在则带入特征：`t_s`、`u_d`、`u_q`、`motor_speed`、`torque`、`coolant`、`ambient`、`stator_winding`。空值或非数值会报错。
2. **工况段**：把文件中连续相同的 `profile_id` 当作一段。滑动均值和滞后只在这一段内部计算。
3. **瞬时特征**：`i_s = sqrt(i_d^2 + i_q^2)`，`i_s2 = i_d^2 + i_q^2`，若有电压则 `u_s = hypot(u_d, u_q)`。
4. **滑动均值**：`i_s2_roll_w` 是以当前样本结尾、长度为 `w` 的尾随均值，包含当前点，不含未来点。默认 `w = 5, 20`。
5. **滞后**：`i_s2_lag_k = i_s2(t-k)`，`i_s_lag_k = i_s(t-k)`。默认 `k = 1, 5, 10`。
6. **预热丢弃**：每段开头丢掉 `history = max(max(lags), max(rolls) - 1)` 个样本。默认 `history = 19`。
7. **按工况划分**：不同 `profile_id` 按首次出现排序，最后 `n_test_profiles` 个划为 `test`，其余为 `train`。同一 `profile_id` 的所有段进入同一侧。默认测试集是最后一个工况。
8. **相关性**：在保留下来的全部样本上，计算 `i_s2`、各滑动均值、各 `i_s2` 滞后与目标温度的皮尔逊相关系数。

## API

```python
pmsm_temp_feature_lag(csv_path, output_dir=None, lags=(1, 5, 10), rolls=(5, 20), n_test_profiles=1, target="pm")
```

```matlab
res = pmsm_temp_feature_lag(csv_path, 'output_dir', ..., 'lags', [1 5 10], 'rolls', [5 20], 'n_test_profiles', 1, 'target', 'pm')
```

| Argument | Meaning |
|----------|---------|
| `csv_path` | 台架 CSV 路径 |
| `output_dir` | 输出目录；不给则只返回结果、不写文件 |
| `lags` | 正整数滞后步长，默认 1、5、10 |
| `rolls` | 正整数尾随窗口长度，默认 5、20 |
| `n_test_profiles` | 划入测试集的末尾工况数，默认 1 |
| `target` | 目标温度列，默认 `pm` |

Python 返回字典。MATLAB 返回结构体并打印同样的摘要。字段包括 `rows`、`feature_names`、`n_kept`、`n_dropped`、`train_profile_ids`、`test_profile_ids`、`segments`、`correlations`。

### Output files

| File | Content |
|------|---------|
| `features.csv` | 每行一个保留样本：`profile_id,segment,index_in_profile,split,t_s`、特征列、目标列 |
| `profile_summary.csv` | `segment,profile_id,n_raw,n_kept,n_dropped,split` |
| `correlations.csv` | `feature,pearson_with_pm` |
| `pmsm_overview.png` | 上图永磁体温度，下图 `i_d^2+i_q^2`；测试工况用黄色底纹标出，虚线为工况边界 |
| `pmsm_correlation.png` | 左：`pm` 对瞬时 `i_s2`；右：`pm` 对最长窗口的滑动均值；按工况着色 |

## Example output

合成数据：4 个工况 × 360 点，采样间隔 0.5 s，共 1440 行。

```text
rows_raw=1440  kept=1364  dropped_warmup=76  history=19
profiles=1,2,3,4  train=1,2,3  test=4
train_rows=1023  test_rows=341  features=20
feature columns: i_d, i_q, i_s, i_s2, u_d, u_q, u_s, motor_speed, torque, coolant, ambient, stator_winding, i_s2_roll_5, i_s2_roll_20, i_s2_lag_1, i_s_lag_1, i_s2_lag_5, i_s_lag_5, i_s2_lag_10, i_s_lag_10
segment  profile  n_raw  n_kept  dropped  split
      0        1    360     341       19  train
      1        2    360     341       19  train
      2        3    360     341       19  train
      3        4    360     341       19  test
Pearson correlation with pm:
  i_s2              0.6177
  i_s2_roll_5       0.6332
  i_s2_roll_20      0.6843
  i_s2_lag_1        0.6242
  i_s2_lag_5        0.6485
  i_s2_lag_10       0.6763
```

滑动均值和稍早的滞后与 `pm` 的相关高于瞬时 `i_s2`，因为合成温度对电流平方有热惯性。每个工况从接近冷却液的温度重新开始，所以时序图在工况边界处会跳变；这也是不能跨工况做窗口的原因之一。

## Limitations & teaching disclaimer

- 示例是合成曲线，只用来演示按工况切分、滞后和滑动均值。真实台架的采样间隔、传感器噪声和工况切换方式可能不同。
- 特征包含当前时刻的电流、电压和转速，适合“用当前电气量加历史热效应估计当前温度”的课堂设定。若任务是预测未来温度，需要再把目标改成未来时刻，并确认特征没有用到未来样本。
- 默认不把过去的 `pm` 当作特征，避免把自回归项和电流热效应混在一起。需要时可以自行加入段内滞后温度。
- 皮尔逊相关只描述线性关系，不能代替回归误差。
- 教学辅助用途，结果不作为电机设计、热保护或投运依据。MIT 许可。请勿提交学生姓名、学号或未公开的实测数据。
