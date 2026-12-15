# 工业负荷功率因数与负荷类型探索分析 (steel-power-factor-eda)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Explore load type and power factor of a steel-plant style 15-min CSV: P–Q scatter, power-factor box statistics and a per-group summary table (Python + MATLAB).**

读取钢厂用电风格的 15 分钟 CSV，按「负荷类型 × 工作日/周末」统计样本量、平均有功/无功和功率因数分位数，再由有功、无功重算功率因数并与表中给定值核对，最后画「有功—无功散点」和「分负荷类型的功率因数箱线图」。让学生在建模前先看懂数据：各类别各有多少样本、轻载为什么功率因数最低。示例是**合成数据**，列名沿用 [UCI Steel Industry Energy Consumption](https://archive.ics.uci.edu/dataset/851/steel%2Bindustry%2Benergy%2Bconsumption) 的布局，不含也不下载原数据集。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`；出图需 `matplotlib`；测试需 `pytest`。不用 pandas |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（箱线图手绘）。Octave 也可运行 |

## Quick start

```bash
python tools/steel-power-factor-eda/examples/run_demo.py
pytest -q tools/steel-power-factor-eda/tests
```

```matlab
cd tools/steel-power-factor-eda/matlab
demo_steel_power_factor_eda
```

两边打印同一份摘要，图和分组表写到 `examples/output/`（已 gitignore）：Python 写 `steel_power_factor_eda_demo.png/.csv`，MATLAB 写 `*_matlab.png/.csv`。重新生成示例数据：`python examples/make_data.py`（种子 20261215）。

## Method

1. 跳过空行与 `#` 注释，按列名取 `Usage_kWh`、滞后/超前无功、滞后/超前功率因数、`WeekStatus`、`Load_Type`。
2. 每行 15 分钟：`P = Usage_kWh`，`Q = Lagging_kVarh − Leading_kVarh`（净无功，超前为负）。
3. 重算 `pf_calc = P / hypot(P, Q)`；表中给定功率因数取滞后列（滞后无功 ≥ 超前无功时）或超前列，除以 100 后与 `pf_calc` 比较，输出最大绝对差。
4. 分组 `Light_Load / Medium_Load / Maximum_Load` × `Weekday / Weekend`：样本量、占比、均值、`pf` 的最小值与 Q1/中位数/Q3（线性插值分位数，与 NumPy 默认一致），以及 `pf < pf_threshold`（默认 0.90）的比例。
5. 出图：左 P–Q 散点按负荷类型着色；右功率因数箱线图并画阈值虚线。

## Input

`examples/data/steel_sample.csv`：合成，1344 行（2018-01-01 起 14 天、每天 96 点）。白班工作日以最大负荷为主、功率因数约 0.97–1.0；过渡时段为中负荷、约 0.86–0.95；夜间轻载、约 0.66–0.80，工作日凌晨有约 30% 的超前无功行。文件头写明 SYNTHETIC。

## API

```python
steel_power_factor_eda(csv_path, pf_threshold=0.90, output_csv=None, output_png=None, show=False)
```

```matlab
res = steel_power_factor_eda(csv_path, pf_threshold, output_csv, output_png)  % 后三个可省略或 []
```

| Argument | Meaning |
|----------|---------|
| `csv_path` | 输入 CSV 路径 |
| `pf_threshold` | 低功率因数阈值，默认 0.90 |
| `output_csv` / `output_png` | 分组表与图的输出路径，可不给 |

返回 `n_rows`、`table`（每组一行）、`pf_calc`、`pf_given`、`max_abs_pf_diff`、`low_pf_frac`。列缺失时 Python 抛 `ValueError`，MATLAB 抛 `error`。

## Example output

示例摘要：1344 行，`max|pf_calc−pf_given|` 小于 0.001；轻载中位功率因数约 0.73–0.75，中载约 0.90，最大负荷约 0.98；最大负荷只出现在工作日。图中轻载点沿高 Q/P 斜线分布，箱线图三箱逐级上移。

## Limitations & teaching disclaimer

- 合成数据只用来演示流程，数值不代表任何真实钢厂；换成 UCI 原表后分组结果会不同。
- 负荷类型沿用文件里的标签，本工具不重新分类；功率因数是 15 分钟能量比，不是瞬时值。
- 教学辅助用途，结果不作为工程投运或电费考核依据。MIT 许可。
