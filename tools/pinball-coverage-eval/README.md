# 概率预测评估台：Pinball Loss 与区间覆盖率

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2019b+](https://img.shields.io/badge/MATLAB-R2019b+-orange.svg)](https://www.mathworks.com/)

**Pinball loss, interval coverage and reliability diagram for quantile forecasts (Python + MATLAB).**

输入真实值和多个分位数预测，输出各分位的 Pinball Loss、"观测频率 vs 名义分位"校准误差、最外侧区间的覆盖率与平均宽度，并画区间图和可靠性图。目的是让学生学会"评价"概率预测，而不只是把它做出来。方法背景见 Hong 等的概率负荷预测综述 [doi:10.1016/j.ijforecast.2016.02.001](https://doi.org/10.1016/j.ijforecast.2016.02.001)；示例全部为合成数据。

```text
pinball(y, q, tau) = mean( max(tau*(y-q), (tau-1)*(y-q)) )
observed_freq(tau) = mean(y <= q_tau)         # 理想值 = tau
coverage           = mean(q_lo <= y <= q_hi)  # 理想值 = tau_hi - tau_lo
```

## Dependencies

- Python：numpy；出图需要 matplotlib；测试需要 pytest
- MATLAB：基础 MATLAB，无需工具箱（示例用 `readmatrix`，R2019a 及以上）

## Quick start

```bash
# Python（在仓库根目录）
python tools/pinball-coverage-eval/examples/run_demo.py
pytest tools/pinball-coverage-eval
```

```matlab
% MATLAB（在 tools/pinball-coverage-eval/matlab 目录）
demo_pinball_coverage_eval
```

```python
from pinball_coverage_eval import evaluate_quantiles, read_forecasts
t, y, Q, taus = read_forecasts("examples/data/synthetic_quantile_forecasts.csv")
res = evaluate_quantiles(y, Q, taus)
```

```matlab
res = evaluate_quantiles(y, Q, taus);
```

## 参数

| 参数 | 含义 | 默认 |
| --- | --- | --- |
| `y` | 真实值，长度 n | — |
| `Q` | 分位预测矩阵，n × K，列顺序同 `taus` | — |
| `taus` | 严格递增的分位水平，(0,1)，至少 2 个 | — |

CSV 约定：列 `t, y, q<tau>...`（如 `q0.1`）。返回字段（Python dict / MATLAB struct）：`taus, pinball, mean_pinball, observed_freq, calib_error, interval_nominal, coverage, mean_width, crossing_rate`。

## Example output

合成 14 天逐小时数据，预测标准差故意只取真实值的 0.7 倍（过度自信）。运行后打印各分位 Pinball、观测频率与校准误差，以及 80% 名义区间的实际覆盖率（明显低于 80%）和平均宽度；左图为前 96 点的区间与观测，右图为可靠性曲线，偏离对角线。图保存在 `examples/output/`（已被忽略）。

## Limitations & teaching disclaimer

- 覆盖率只看最外侧一对分位；不含 CRPS、Winkler 分数和条件覆盖检验
- 分位交叉只统计比例，不做排序修复
- 小样本下观测频率噪声很大，不能据此严格判定校准好坏
- 示例数据是确定性合成数据，不代表任何真实系统

教学辅助用途（MIT / 教学免责）：帮助对照概率预测的评价指标，结果不作为调度、报价或成绩评定依据。请勿把学生姓名、学号、成绩或未公开的真实数据放进示例或提交到仓库。本工具随仓库以 MIT 许可证发布，见根目录 [LICENSE](../../LICENSE)。
