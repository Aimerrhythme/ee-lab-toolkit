# 区域电网净负荷「鸭子曲线」与爬坡率统计工具 (opsd-duck-curve-ramp)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Seasonal net-load duck curves and daily evening ramp statistics from OPSD-style hourly load, solar and wind series (Python + MATLAB).**

做负荷预测之前，先看懂高比例风光下「系统还要火电/储能补多少」。本工具读取 [Open Power System Data (OPSD) time_series](https://github.com/Open-Power-System-Data/time_series) 风格的逐时 CSV（时间戳、负荷、光伏、风电），计算

```text
净负荷 net_load = load - solar - wind
```

按气象季节（冬 12–2 月、春 3–5 月、夏 6–8 月、秋 9–11 月）把完整的日子分组，求每个季节 24 小时的平均净负荷曲线（午间被光伏压低、傍晚陡升的「鸭子曲线」），并给每一天打分：

| 指标 | 定义 |
|------|------|
| `midday_min_mw` | 午间窗口（默认 10–16 时，含端点）内净负荷最小值，及对应时刻 `midday_min_hour` |
| `evening_peak_mw` | 傍晚窗口（默认 15–21 时，含端点）内净负荷最大值，及对应时刻 `evening_peak_hour` |
| `duck_depth_mw` | `evening_peak_mw - midday_min_mw`，「鸭肚子」到「鸭脖子」的落差 |
| `ramp_1h_mw` | 傍晚窗口内相邻两个整点净负荷之差的最大值（1 小时爬坡），及起点 `ramp_1h_start_hour` |
| `ramp_3h_mw` | 傍晚窗口内 `net[h+3] - net[h]` 的最大值（3 小时爬坡），及起点 `ramp_3h_start_hour` |
| `renewable_share_pct` | 当天 (光伏 + 风电) 电量 / 负荷电量 × 100 |

并列时取最早的时刻。季节汇总给出天数、合并电量算出的风光占比、上述指标的季节均值，以及 1 h / 3 h 爬坡的最大值和 3 h 最大爬坡出现的日期。

时刻直接取时间戳文本里的「钟点」，不做时区换算。OPSD 的 `utc_timestamp` 是 UTC，`cet_cest_timestamp` 是当地时间；看当地傍晚爬坡应使用后者（自动识别时也优先选它）。只有 24 个整点都恰好出现一次且数值有限的日子才参与统计，缺点、重复点、夏令时切换日（23/25 小时）都会跳过并列在 `skipped_days`。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`；出图需 `matplotlib`；测试需 `pytest` |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱。本仓库用 Octave 9 核对数值 |

不需要 pandas，也不需要联网下载 OPSD 数据。

## Quick start

```bash
# 在仓库根目录
python tools/opsd-duck-curve-ramp/examples/run_demo.py
pytest -q tools/opsd-duck-curve-ramp
```

```matlab
cd tools/opsd-duck-curve-ramp/matlab
demo_opsd_duck_curve_ramp
```

Python 把结果写到 `examples/output/opsd_duck_curve_ramp/`，MATLAB 写到 `examples/output/opsd_duck_curve_ramp_matlab/`。`output/` 已加入 gitignore。

在自己的代码里调用：

```python
import sys
sys.path.insert(0, "tools/opsd-duck-curve-ramp/python")
from opsd_duck_curve_ramp import opsd_duck_curve_ramp

res = opsd_duck_curve_ramp(
    "time_series_60min_singleindex.csv",   # 自行从 OPSD 下载的逐时文件
    load_col="DE_load_actual_entsoe_transparency",
    solar_col="DE_solar_generation_actual",
    wind_col="DE_wind_generation_actual",
    output_dir="out",
)
print(res["summary"][1]["ramp_3h_mean_mw"])
```

```matlab
res = opsd_duck_curve_ramp('opsd_like_hourly.csv', 'output_dir', 'out', 'evening_start', 15, 'evening_end', 21);
```

OPSD 的完整逐时文件包含很多国家的列，自动识别只会取第一个匹配的国家前缀，分析真实数据时建议显式传入三列列名。

## Input format

| 角色 | 自动识别顺序（先精确名，再后缀） |
|------|------|
| 时间 | `cet_cest_timestamp`, `utc_timestamp`, `timestamp`, `datetime`, `time` |
| 负荷 | `load`, `load_mw`，或以 `_load_actual_entsoe_transparency` 结尾的列 |
| 光伏 | `solar`, `solar_mw`，或以 `_solar_generation_actual` 结尾的列 |
| 风电 | `wind`, `wind_mw`，或以 `_wind_generation_actual` 结尾的列 |

时间戳需以 `YYYY-MM-DD HH` 或 `YYYY-MM-DDTHH` 开头（后面的分、秒、时区后缀忽略）。功率单位按 MW 理解，空单元格视为缺失。数据应为逐时（每小时一行）。

## Parameters

| 参数 | 默认 | 含义 |
|------|------|------|
| `time_col`, `load_col`, `solar_col`, `wind_col` | 自动识别 | 显式指定列名 |
| `evening_start`, `evening_end` | 15, 21 | 傍晚窗口（整点标签，含端点），要求 `start + 3 <= end` |
| `midday_start`, `midday_end` | 10, 16 | 午间谷值窗口（整点标签，含端点） |
| `output_dir` | 不写文件 | 写出三个 CSV 和图 |
| `make_plot` | True | 是否出图（需 matplotlib；MATLAB 出图失败只给警告） |

MATLAB 用同名 name/value，例如 `'evening_start', 16`。

## Output

`daily_ramp.csv`：每个完整日一行，`date, season, renewable_share_pct, midday_min_mw, midday_min_hour, evening_peak_mw, evening_peak_hour, duck_depth_mw, ramp_1h_mw, ramp_1h_start_hour, ramp_3h_mw, ramp_3h_start_hour`。

`season_profile.csv`：每季节 × 24 小时一行，`season, hour, n_days, load_mw, solar_mw, wind_mw, net_load_mw`（季节平均）。

`season_summary.csv`：每季节一行，`season, n_days, renewable_share_pct, midday_min_mw, evening_peak_mw, duck_depth_mw, ramp_1h_mean_mw, ramp_1h_max_mw, ramp_3h_mean_mw, ramp_3h_max_mw, ramp_3h_max_date`。

`duck_curve_ramp.png`：左图四个季节的平均净负荷曲线（GW），右图每天的 3 h 傍晚最大爬坡散点，横线为季节均值。

示例数据（合成，见下）默认参数下的季节汇总：

| season | 天数 | 风光占比 | 午间谷值均值 | 傍晚峰值均值 | 鸭肚落差均值 | 1 h 爬坡均值 | 3 h 爬坡均值 | 3 h 爬坡最大 |
|--------|------|----------|--------------|--------------|--------------|--------------|--------------|--------------|
| winter | 14 | 48.4% | 19008 MW | 35110 MW | 16101 MW | 4864 MW | 8686 MW | 12643 MW（01-14） |
| spring | 14 | 57.8% | 372 MW | 33653 MW | 33281 MW | 8471 MW | 21348 MW | 26860 MW（04-04） |
| summer | 14 | 47.6% | 6065 MW | 38309 MW | 32244 MW | 8202 MW | 20521 MW | 25121 MW（07-10） |
| autumn | 14 | 56.7% | 7073 MW | 29828 MW | 22755 MW | 7138 MW | 17080 MW | 22076 MW（10-11） |

冬季风电多、光伏少，曲线只在午间浅浅下凹，傍晚 3 h 爬坡约 8.7 GW；春季光伏把午间净负荷压到接近零，傍晚 3 h 平均要补约 21 GW，是冬季的 2.5 倍左右。这正是「风光占比差不多，调峰压力却完全不同」的课堂讨论点：占比看电量，爬坡看时序。

Python 与 Octave 9.4 写出的三个 CSV 逐字节一致。

## Example data

`examples/data/opsd_like_hourly.csv` 是**合成数据**，不是从 OPSD 下载或摘录的真实数据，只是模仿 OPSD 逐时单索引文件的列名（`utc_timestamp`, `cet_cest_timestamp`, `XX_load_actual_entsoe_transparency`, `XX_solar_generation_actual`, `XX_wind_generation_actual`，`XX` 表示虚构区域）。四段各 14 天（2019 年 1、4、7、10 月），由 `examples/make_data.py` 以固定随机种子生成，可重复再生。

## Limitations

- 只统计整点逐时数据；15 分钟数据需先自行聚合到小时。
- 夏令时切换日和有缺点的日子直接跳过，不做插值。
- CSV 按逗号简单切分，不支持带引号且含逗号的字段（OPSD 原始文件没有这种字段）。
- 净负荷只扣光伏和风电，未考虑水电、跨区联络线、储能和弃风弃光。
- 爬坡只看傍晚窗口内的上升，没有统计早间爬坡和下降爬坡。
- 示例数据为合成值，数值大小不代表任何真实电网。
- MATLAB 数值在 Octave 上核对，未在商业 MATLAB 里实跑。无显示器的 Linux 上 Octave 出图需要 `xvfb-run` 和可用字体，否则只写 CSV 并给出警告。

## 教学声明

教学辅助用途；结果不作为电网调度、备用容量配置或规划依据。请勿提交学生姓名学号或未公开真实数据。

## License

MIT
