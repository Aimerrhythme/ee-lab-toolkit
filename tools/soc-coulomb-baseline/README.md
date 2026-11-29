# 库仑计数 SOC 基线与误差注入演示

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2019b+](https://img.shields.io/badge/MATLAB-R2019b+-orange.svg)](https://www.mathworks.com/)

**Coulomb-counting SOC baseline with initial-SOC and current-bias injection (Python + MATLAB).**

对电池电流做安时积分得到 SOC 曲线，再人为注入“初值 SOC 偏差”和“电流传感器偏置”，画出估计值与真值的误差漂移。任何数据驱动的 SOC 模型（LSTM、卡尔曼等）都应先和这条最朴素的基线比较。公开工况数据可参考 [Mendeley Data: b5mj79w5w9](https://data.mendeley.com/datasets/b5mj79w5w9/2)；本工具不含也不下载该数据，示例全部是合成电流。

```text
SOC[k] = SOC[k-1] - eta * 100 * ∫ i dt / (3600 * Q)     (梯形积分，放电电流为正，SOC 单位 %)
误差(t) = 初值偏差 - eta * 100 * bias * t / (3600 * Q)  (电流偏置引起的线性漂移，即 theory_final_error)
```

SOC **不做 0–100% 截断**，这样漂移能被完整看见。

## Dependencies

- Python：numpy；出图需要 matplotlib；测试需要 pytest
- MATLAB：基础 MATLAB，无需工具箱（示例用 `readmatrix`，R2019a 及以上）

## Quick start

```bash
# Python（在仓库根目录）
python tools/soc-coulomb-baseline/examples/run_demo.py
pytest tools/soc-coulomb-baseline
```

```matlab
% MATLAB（在 tools/soc-coulomb-baseline/matlab 目录）
demo_soc_coulomb_baseline
```

```python
from soc_coulomb_baseline import inject_errors, read_profile
t, i = read_profile("examples/data/synthetic_battery_current.csv")
res = inject_errors(t, i, 2.5, soc0_pct=90, soc0_error_pct=5, bias_a=0.05)
```

```matlab
res = inject_errors(t, i, 2.5, 90, 5, 0.05, 1);
```

## 参数

| 参数 | 含义 | 默认 |
| --- | --- | --- |
| `time_s` | 严格递增的时间，秒 | — |
| `current_a` | 电流 A，放电为正 | — |
| `capacity_ah` | 额定容量 Ah | — |
| `soc0_pct` | 真实初始 SOC，% | 100 |
| `soc0_error_pct` | 估计的初值偏差，% 点 | 0 |
| `bias_a` | 电流传感器偏置，A（估计用 `i + bias_a`） | 0 |
| `eta` | 库仑效率（同时作用于充放电） | 1 |

返回字段（Python dict / MATLAB struct）：`time_s, soc_true, soc_est, error, max_abs_error, final_error, theory_final_error`。

## Example output

示例电流为 1 Hz、3600 s、容量 2.5 Ah、真值初值 90%：估计初值偏高 5 个百分点、电流偏置 +0.05 A。运行后打印 `max |error| = 5.000 %, final error = 3.001 %, theory final error = 3.001 %`；上图是真值与估计的 SOC 曲线，下图是误差，从 +5% 起每小时约向下漂移 2 个百分点。图保存在 `examples/output/`（已被忽略）。

## Limitations & teaching disclaimer

- 没有温度、老化、库仑效率随电流变化和自放电；容量取常数
- 初值偏差不会被积分自己纠正，偏置误差随时间线性累积——这正是需要 OCV 校正或滤波的原因
- 不截断 SOC，真实 BMS 会限幅
- 示例电流是确定性合成数据，不代表任何真实电池

教学辅助用途（MIT / 教学免责）：帮助对照安时积分与误差漂移，结果不作为电池选型、安全判据或成绩评定依据。请勿把学生姓名、学号、成绩或未公开的测试数据放进示例或提交到仓库。本工具随仓库以 MIT 许可证发布，见根目录 [LICENSE](../../LICENSE)。
