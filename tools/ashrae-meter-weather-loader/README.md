# ASHRAE 建筑电表与天气数据加载合并脚本 (ashrae-meter-weather-loader)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**Merge ASHRAE-format meter, building and weather CSVs: timezone alignment, gap filling, log1p target and a memory-compression estimate (Python + MATLAB).**

建筑能耗预测（ASHRAE Great Energy Predictor III 一类实验）的第一步是把三张表拼成一张可直接建模的表。本工具按该竞赛的文件格式读取：

| 文件 | 列 | 时间戳含义 |
|---|---|---|
| `train.csv` | `building_id, meter, timestamp, meter_reading` | 站点**本地时间** |
| `building_metadata.csv` | `site_id, building_id, primary_use, square_feet, year_built, floor_count` | — |
| `weather_train.csv` | `site_id, timestamp, air_temperature, cloud_coverage, dew_temperature, precip_depth_1_hr, sea_level_pressure, wind_direction, wind_speed` | **UTC** |

`meter` 编码：0 电、1 冷冻水、2 蒸汽、3 热水。

流水线：

1. 按 `building_id` 把建筑元数据并到电表行上，得到 `site_id`；
2. 把天气时间戳从 UTC 平移到站点本地时间：`local = UTC + utc_offset_hours(site)`；
3. 按 `(site_id, timestamp_local)` 左连接天气；
4. 天气缺失：在每个站点的逐小时网格上，两侧都有观测且长度 ≤ `max_gap_hours` 的缺口做线性插值；长缺口和首尾缺口用该站点观测值的中位数填（站点全缺时用全局中位数，再不行填 0）。`precip_depth_1_hr = -1` 视为缺失。每个天气列加一列 `was_missing_<col>` 记录填补前的状态；
5. 建筑元数据的 `year_built`、`floor_count` 缺失：用所有建筑的中位数填，并加标志列；
6. 目标变换：`meter_reading_log1p = log(1 + meter_reading)`；
7. 内存压缩估计：整数值列取能装下的最小有符号整数类型，其余数值列 float32，`primary_use` 用类别编码。

示例三张表是固定公式生成的**合成数据**，不含 Kaggle 数据、学生信息或现场记录。重新生成：在 `examples/` 下运行 `python synthesize_sample.py`。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | 核心：标准库 `csv` + `numpy`；出图：`matplotlib`；测试：`pytest` |
| MATLAB R2021b+ | 基础 MATLAB，无需工具箱 |

不依赖 pandas、pvlib 或时区数据库。

## Quick start

在仓库根目录：

```bash
python tools/ashrae-meter-weather-loader/examples/run_demo.py
pytest -q tools/ashrae-meter-weather-loader/tests
```

```matlab
% MATLAB，当前目录为 tools/ashrae-meter-weather-loader/matlab/
demo_ashrae_meter_weather_loader
```

两边打印相同的六行摘要，并把建模表 CSV 与两联图写到 `examples/output/`（已 gitignore）。Python 写 `ashrae_modeling_table.csv`、`ashrae_meter_weather_demo.png`；MATLAB 写 `*_matlab.csv`、`*_matlab.png`，便于对照。

本仓库 CI 不运行 MATLAB；本机也没有 MATLAB/Octave，MATLAB 版按与 Python 相同的公式逐段编写，但**尚未实际运行**。课前请在机房 MATLAB 中跑一遍 demo。

## 时区：为什么要平移天气

竞赛讨论中指出天气文件的钟点与电表文件不一致（[discussion 114447](https://www.kaggle.com/c/ashrae-energy-prediction/discussion/114447)）。公开的 rank-1 方案在预处理里给天气时间戳加上站点常数偏移（[02_preprocess_data.py](https://github.com/buds-lab/ashrae-great-energy-predictor-3-solution-analysis/blob/master/solutions/rank-1/scripts/02_preprocess_data.py)）：

```text
site:    0   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15
offset: -5   0  -7  -5  -8   0  -5  -5  -5  -6  -7  -5   0  -6  -5  -5
```

本工具内置这张表，约定：电表时间戳是本地时间，天气时间戳是 UTC，`local = UTC + offset`。这些偏移是社区估计的常数，**不含夏令时切换**，也不是官方站点元数据。其他站点或不同偏移可用 `offset_csv`（列 `site_id,utc_offset_hours`）覆盖或补充；出现没有偏移的站点会报错。

合成示例里站点 2 的偏移是 −7 h：左图把气温分别按天气文件钟点（UTC）和本地时间按「一天中的小时」平均，UTC 曲线的午后峰值出现在 21 时左右，本地曲线回到 14 时左右。

## API

Python：

```python
ashrae_meter_weather_loader(train_csv, building_csv, weather_csv, offset_csv=None,
                           max_gap_hours=3, precip_minus_one_is_missing=True,
                           output_csv=None, output_png=None, show=False)
```

MATLAB：

```matlab
ashrae_meter_weather_loader(train_csv, building_csv, weather_csv, 'offset_csv', '', ...
    'max_gap_hours', 3, 'precip_minus_one_is_missing', true, 'output_csv', '', 'output_png', '')
```

| 参数 | 默认 | 含义 |
|---|---|---|
| `offset_csv` | 空 | 可选 `site_id,utc_offset_hours`，覆盖/补充内置 0–15 偏移；偏移须为 [−12, 14] 内整数 |
| `max_gap_hours` | 3 | 内部缺口长度（小时）不超过它才线性插值 |
| `precip_minus_one_is_missing` | true | 把 `precip_depth_1_hr = -1` 当作缺失 |
| `output_csv` | 无 | 建模表输出路径 |
| `output_png` | 无 | 两联图输出路径 |

返回（Python `dict` / MATLAB `struct`）：`columns`（列名 → 列）、`names`、`n_rows`、`n_buildings`、`n_sites`、`n_series`、`offsets`、缺失统计、`compression`（逐列估计）、`mem_before_bytes`、`mem_after_bytes`、`mem_ratio`、`summary`。输出行顺序与 `train.csv` 一致。

### 输出列

| 列 | 含义 |
|---|---|
| `timestamp_local` | 电表本地时间 `yyyy-mm-dd HH:MM:SS` |
| `building_id`, `meter`, `site_id` | 楼、表计类型、站点 |
| `primary_use`, `square_feet`, `year_built`, `floor_count` | 建筑元数据（后两列可能已用中位数填补） |
| `meter_reading`, `meter_reading_log1p` | 原始读数与 log1p 目标 |
| 7 个天气列 | 对齐到本地时间并填补后的天气 |
| `was_missing_year_built`, `was_missing_floor_count` | 建筑元数据原为空 |
| `was_missing_<天气列>` | 该站点该本地小时的天气原为缺失（空、NaN、整行缺失，或降水 −1） |

### 输入检查

以下情况报错（Python `ValueError` / MATLAB `error`）：缺少必需列；时间戳不是整点或日期非法；`building_metadata` 中 `building_id` 重复；`train` 引用了元数据里没有的楼；`train` 中 `(building_id, meter, timestamp)` 重复；`meter_reading` 为空或为负（log1p 无定义）；天气在平移后出现重复的 `(site_id, local time)`；站点没有偏移。

## 内存压缩估计怎么算

这是一个**载荷估计**，不是 pandas `memory_usage(deep=True)` 的实测值，两边用同一规则，所以数字一致：

- 压缩前：每个数值列按 8 字节/行（相当于 CSV 读入后的 float64/int64）；字符串列按各单元格 UTF-8 字节数之和；
- 压缩后：所有值都是整数的数值列 → 能装下最小/最大值的最小有符号整数（int8/int16/int32/int64）；其他数值列 → float32；`timestamp_local` 不变；`primary_use` → 类别编码（每行一个 int8 代码）+ 去重后的标签字典。

float32 会带来很小的舍入（例如 25.1 → 25.1000004）。导出的 CSV 仍是文本，文件大小不等于内存大小。

## Example output

合成示例：3 个站点（偏移 −5、0、−7）、6 栋楼、7 组（楼, 表计），本地时间 2016-01-01 00:00 至 2016-01-03 23:00，共 504 行。天气里人为放入：站点 0 云量的 2 小时短缺口和 10 小时长缺口，站点 1 气温的开头缺失和 2 小时缺口，站点 1 一整行天气缺失，站点 2 降水的 −1 与空值等；建筑表里楼 1 缺 `floor_count`、楼 2 缺 `year_built`。

```text
n_rows=504 n_buildings=6 n_sites=3 n_series=7
utc_offset_hours: site0=-5 site1=+0 site2=-7
weather_missing_cells_before=33 interpolated=22 median_filled=11 after=0 absent_weather_rows=1
building_missing: year_built=1 (fill 1998) floor_count=1 (fill 3)
meter_reading_mean=45.1919 log1p_mean=3.5745
mem_before_bytes=111384 mem_after_bytes=32809 mem_ratio=0.2946
```

天气缺失按「站点 × 本地小时 × 天气列」在站点网格上计数：33 个缺失单元中 22 个线性插值、11 个用中位数（10 个来自长缺口，1 个来自开头缺口）。楼 1 的 `floor_count` 填 3（已知楼层 1, 2, 3, 4, 6 的中位数），楼 2 的 `year_built` 填 1998（1976, 1988, 1998, 2006, 2011 的中位数）。压缩估计从 111384 字节降到 32809 字节，约 29%。

图为左右两幅：左图是站点 2 的气温日变化，灰虚线按天气文件钟点（UTC）分箱，红线按本地时间分箱；右图是站点 0 的云量，蓝点为观测，绿色三角为短缺口线性插值，橙色叉为长缺口的站点中位数。

## Limitations & teaching disclaimer

只做数据整理，不训练模型，也不划分训练/验证集。时区偏移是常数，不处理夏令时；真实数据里若站点跨夏令时，需要按时段给偏移。缺口填补只用同一站点的时间邻近值或中位数，不做跨站点借用。内存数字是按上述规则的估计。教学辅助用途，结果不作为工程或节能核算依据。MIT License。不要提交学生姓名、学号或未公开的真实能耗数据；使用 Kaggle 数据请遵守竞赛条款，不要把原始数据提交进仓库。
