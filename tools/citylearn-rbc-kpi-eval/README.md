# CityLearn 峰谷电价规则控制与 KPI 评估脚本 (citylearn-rbc-kpi-eval)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Run a simple time-of-use rule-based controller (RBC) for building batteries on CityLearn-style multi-building hourly data, compare it with a no-battery baseline, and report demand-response KPIs such as peak net load, ramping, load factor, electricity cost and carbon emissions (Python + MATLAB).**

读取 CityLearn 风格的多建筑逐时数据（每栋建筑的不可转移负荷、光伏发电、分时电价，可选电网碳强度），给每栋建筑配一块电池，运行一个只看电价时段的规则控制器（RBC）：

- **谷价时段**（电价 ≤ 谷价阈值）：从电网充电，把这一谷段需要补的电量平均分摊到谷段剩余的每个小时，避免谷段一开始就满功率充电形成新的夜间尖峰（填谷）；
- **峰价时段**（电价 ≥ 峰价阈值）：放电供给本楼净负荷，放电量同样平均分摊到峰段剩余小时，且不超过本楼当前净负荷，电池不向电网反送（削峰）；
- **平时段**：只用本楼光伏富余充电，不放电。

同时计算“无电池”基线，在小区（所有建筑之和）净负荷上统计峰值负荷、日峰值平均、爬坡量、负荷率、电费、碳排放、购电量、反送电量、电池吞吐量和等效循环次数，输出基线与 RBC 的对照表。画出小区净负荷（基线 vs RBC）、电池平均 SOC 与充放电功率、分时电价三幅对照图。它给后续强化学习策略提供一个**不需要训练**的可比基线：强化学习至少要超过这条规则曲线才有意义。

与仓库中的 `bess-tou-qlearn-toy` 不同：那个工具在单块电池的“小时 × SOC”网格上训练表格 Q-learning；本工具不做任何学习，而是在多建筑数据上评估固定规则，并给出需求响应常用的一组 KPI。

数据格式参考 [CityLearn](https://github.com/citylearn-project/CityLearn)（[citylearn.net](https://www.citylearn.net/)）的建筑 CSV 列名。示例 CSV 由 `examples/make_data.py` **合成**，不是 CityLearn 数据，也不下载任何数据；本工具不依赖 `citylearn` 包。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`；测试需 `pytest`。不用 pandas / scipy，也不用 citylearn |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（`plot`、`bar`、`plotyy`、`stairs`） |

## Quick start

```bash
# 在仓库根目录
python tools/citylearn-rbc-kpi-eval/examples/run_demo.py
pytest -q tools/citylearn-rbc-kpi-eval
```

```matlab
cd tools/citylearn-rbc-kpi-eval/matlab
demo_citylearn_rbc_kpi_eval
```

Python 把 CSV 和图片写到 `examples/output/citylearn_rbc_kpi_eval/`，MATLAB 写到 `examples/output/citylearn_rbc_kpi_eval_matlab/`。`output/` 已加入 gitignore。重新生成合成数据：在 `examples/` 下运行 `python make_data.py`（种子 20261222）。

## Input format

长表，每行一个“小时 × 建筑”：

| Column | Unit | Meaning |
|--------|------|---------|
| `hour` | h | 全局小时序号，从任意整数开始的连续整数 |
| `building_id` | - | 建筑编号，按首次出现顺序排列 |
| `non_shiftable_load` | kWh | 该小时不可转移负荷 |
| `solar_generation` | kWh | 该小时光伏发电量（CityLearn 原列为 W/kW，这里已换算为 kWh） |
| `electricity_pricing` | 货币/kWh | 分时电价，同一小时各建筑必须相同 |
| `carbon_intensity` | kgCO2/kWh | 可选；电网碳强度，同一小时各建筑必须相同 |

每栋建筑每个小时都必须有一行，不能重复。负荷、光伏、电价、碳强度必须为非负有限数。

## Parameters

| Parameter (Python kwarg / MATLAB name-value) | Default | Meaning |
|---|---|---|
| `capacity_kwh` | 8.0 | 每栋建筑电池容量 (kWh) |
| `power_kw` | 3.0 | 每栋建筑电池充放电功率上限 (kW，1 小时步长下等于 kWh/h) |
| `efficiency` | 0.95 | 往返效率，充、放各取平方根 |
| `soc_min`, `soc_max` | 0.10, 0.90 | SOC 上下限 |
| `soc_init` | 0.10 | 初始 SOC |
| `valley_price` | 0.30 | 电价 ≤ 该值为谷价 |
| `peak_price` | 1.10 | 电价 ≥ 该值为峰价 |
| `output_dir` | 无 | 输出目录；不给则只返回结果、不写文件 |

## Method

1. **读取与整理**：按列名读取长表，整理成“小时 × 建筑”矩阵；检查缺列、空值、重复、缺失小时和电价不一致。
2. **基线**：每栋建筑净负荷 = `non_shiftable_load − solar_generation`，小区净负荷为各建筑之和。
3. **RBC**：对每栋建筑逐时执行上面的三条规则。谷段/峰段“剩余小时数”由电价序列向前看得到（TOU 电价表是事先公布的）；若最后一段被数据末尾截断，用同类完整时段中最长的长度估计，避免末尾满功率动作。SOC 更新：充电 `E += p·√η`，放电 `E += p/√η`（p 为交流侧功率，充电为正），并限制在 SOC 上下限内。
4. **KPI**（在小区净负荷上，购电按 `max(净负荷, 0)` 计）：

| KPI | Definition |
|-----|------------|
| `peak_net_load_kwh` | 小区净负荷最大值 |
| `daily_peak_avg_kwh` | 每个完整 24 h 日的净负荷峰值的平均 |
| `ramping_kwh` | 相邻小时净负荷变化绝对值之和 |
| `load_factor` | 平均净负荷 / 峰值净负荷 |
| `electricity_cost` | Σ 电价 × 购电量（反送不计收益） |
| `carbon_emissions_kg` | Σ 碳强度 × 购电量（无碳强度列时为 nan） |
| `import_energy_kwh`, `export_energy_kwh` | 购电量、反送电量 |
| `battery_throughput_kwh` | 所有电池交流侧充放电量绝对值之和 |
| `equivalent_full_cycles` | 吞吐量 / (2 × 总容量) |

5. **作图**：`citylearn_rbc_kpi.png` 上图为小区净负荷基线与 RBC 曲线，中图为电池平均 SOC（含 SOC 上下限虚线）和小区电池功率（右轴，充电为正），下图为分时电价阶梯线。

## API

```python
citylearn_rbc_kpi_eval(csv_path, output_dir=None, capacity_kwh=8.0, power_kw=3.0, ...)
```

```matlab
res = citylearn_rbc_kpi_eval(csv_path, 'output_dir', ..., 'capacity_kwh', 8.0, ...)
```

Python 返回字典：`n_hours`、`n_buildings`、`buildings`、`params`、`baseline_net`、`rbc_net`、`battery_power`、`soc_mean`、`soc`、`kpi_baseline`、`kpi_rbc`、`kpi_rows`、`per_building`、`files` 等。MATLAB 返回同名字段的结构体（KPI 对照为 `kpi_names` 与 n×4 矩阵 `kpi_table`，逐建筑结果为 n×6 矩阵 `per_building`）。

辅助函数（Python）：`load_citylearn_csv`、`rbc_battery`、`compute_kpis`。

## Outputs

| File | Content |
|------|---------|
| `citylearn_rbc_timeseries.csv` | `hour,hour_of_day,electricity_pricing,carbon_intensity,load_total_kwh,solar_total_kwh,baseline_net_kwh,battery_power_kwh,rbc_net_kwh,soc_mean` |
| `citylearn_rbc_kpi.csv` | `kpi,baseline,rbc,change,change_pct`，每行一个 KPI |
| `citylearn_rbc_buildings.csv` | 每栋建筑：`building_id,baseline_peak_kwh,rbc_peak_kwh,baseline_cost,rbc_cost,throughput_kwh,soc_end` |
| `citylearn_rbc_kpi.png` | 净负荷、SOC/电池功率、分时电价三联图 |

## Example output

合成数据：4 栋建筑、14 天、336 小时；Building_4 没有光伏。默认电池参数，每栋 8 kWh / 3 kW。

```text
hours=336  buildings=4 (Building_1, Building_2, Building_3, Building_4)
battery per building: capacity=8 kWh  power=3 kW  eff=0.95  SOC [0.1, 0.9]  init=0.1
kpi                         baseline         rbc      change   change%
peak_net_load_kwh            11.4098     10.9050     -0.5048     -4.42
daily_peak_avg_kwh            9.5863     10.0037      0.4174      4.35
ramping_kwh                 398.2157    482.2411     84.0254     21.10
load_factor                   0.3606      0.3832      0.0226      6.26
electricity_cost           1078.5688    806.5045   -272.0644    -25.22
carbon_emissions_kg         927.7749    869.3746    -58.4003     -6.29
import_energy_kwh          1523.4104   1545.0190     21.6086      1.42
export_energy_kwh           141.0453    141.0453      0.0000      0.00
battery_throughput_kwh        0.0000    717.9760    717.9760         -
equivalent_full_cycles        0.0000     11.2184     11.2184         -
```

RBC 把电费降低约 25%，碳排放降低约 6%，小区峰值净负荷从 11.41 降到 10.91 kWh。但只看电价的规则并不关心峰值出现在几点：谷段充电把夜间净负荷抬高到 10 kWh 左右，部分日子的日峰值反而落在夜间，所以日峰值平均上升约 4%，爬坡量也增加约 21%。这正是讨论“电费最优”和“削峰”两个目标可能冲突的好例子，也说明为什么需要同时看多个 KPI。若谷段一开始就满功率充电，夜间会形成接近 19 kWh 的新尖峰，课堂可以对比这种做法。Python 与 Octave 9.4 输出的三个 CSV 完全一致。

## Limitations & teaching disclaimer

- 示例是合成数据，只用来演示规则控制和 KPI 计算，数值不代表任何真实小区或 CityLearn 数据集。
- 控制器只根据电价时段动作，不预测负荷，也不在建筑之间协调；它不是最优策略。
- 电池不向电网反送电，反送电量不计收益；没有考虑需量电费、电池老化和热负荷。
- 峰值按小时电量计算；数据不足一天时，日峰值平均取全时段峰值。
- 教学辅助用途，结果不作为储能配置、电费结算或需求响应考核依据。MIT 许可。请勿提交学生姓名、学号或未公开的实测数据。
