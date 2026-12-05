# 负荷时序滞后与日历特征构造器 (load-lag-calendar-features)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**Build an hourly load training matrix: lags, trailing means, and calendar / holiday encodings (Python + MATLAB).**

负荷预测实验（TCN、LSTM、XGBoost）共用的特征表，一键生成，不训练模型。每一行是整点时刻 t，目标 `y = load(t)`。特征只使用 t 之前的负荷，以及在 t 之前就已知的日历：

- 滞后：默认 `load(t-1)`、`load(t-24)`、`load(t-168)`（可改 `lags`）
- 过去窗口均值：默认 24 小时和 168 小时，等于先右移 1 小时再做滚动均值，**不含** `load(t)`，也不含任何未来点
- 日历：小时、星期（0=周一 … 6=周日）、月份、是否周末、是否法定放假、是否调休上班，以及小时/星期的正余弦编码

思路参考序列模型里「已知未来的协变量 vs 只能用过去的负荷」这一区分（Bai, Kolter, Koltun, [arXiv:1803.01271](https://arxiv.org/abs/1803.01271)；[locuslab/TCN](https://github.com/locuslab/TCN)）。本工具**不安装、不调用**这些库，也不联网。示例负荷是固定种子的合成序列。

内置节假日只覆盖 **2026** 年，日期来自国务院办公厅通知〔国办发明电〔2025〕7号〕《关于 2026 年部分节假日安排的通知》（<https://www.gov.cn/zhengce/zhengceku/202511/content_7047091.htm>）。其他年份请另给节假日 CSV，不要把这张表当成别的年份。

## Dependencies

- Python 3.10+：标准库 `csv`、`numpy`、`matplotlib`（测试另需 `pytest`）
- MATLAB R2021b+：仅基础函数，无需工具箱

不依赖 `pandas`、`holidays`、`chinese-calendar` 或任何预测库。

## Quick start

在本工具目录下：

```bash
python examples/run_demo.py
pytest tests
```

从仓库根目录：

```bash
python tools/load-lag-calendar-features/examples/run_demo.py
pytest -q tools/load-lag-calendar-features/tests
```

```matlab
% MATLAB，当前目录为 matlab/
demo_load_lag_calendar_features
```

两边打印相同的四行摘要（`n_rows=840`、`n_features=15`、`y_mean=477.4374`、`n_holiday_rows=240`、`n_makeup_rows=48`）。图和特征 CSV 写到 `examples/output/`（已 gitignore）。

MATLAB 版与 Python 使用同一套公式。本仓库 CI 不跑 MATLAB。示例 CSV 已在 Octave 8.4 上核对：四行摘要一致，导出的特征矩阵逐元素相同（含正余弦列），`demo_load_lag_calendar_features` 能写出 PNG。课前仍建议在机房的 MATLAB 里跑一遍。

## Input format

负荷 CSV 二选一（两种都有时用 `timestamp`）：

| 列 | 含义 |
|---|---|
| `timestamp`, `load` | 本地时间，`yyyy-mm-ddTHH:MM:SS` 或 `yyyy-mm-dd HH:MM:SS`，必须整点 |
| `date`, `hour`, `load` | `date` 为 `yyyy-mm-dd`，`hour` 为 0–23 |

时间必须严格每小时递增，不允许缺小时、重复或夏令时 23/25 小时日。`load` 必须是有限数。不合格输入在 Python 里抛 `ValueError`，在 MATLAB 里 `error`。

可选节假日 CSV（`holiday_csv`），列 `date,kind`：

| kind | 作用 |
|---|---|
| `holiday` | 该日 `is_holiday=1`，并从调休集合里去掉 |
| `makeup` | 该日 `is_makeup_workday=1`，并从放假集合里去掉 |

文件里的日期**扩展或覆盖**内置 2026 表，不是整表替换。同一日期不能出现两次。`examples/data/holiday_extra.csv` 只加了 `2027-01-01,holiday`，演示怎么补其他年份；它不在示例负荷的时间范围内，所以演示计数与只用内置表相同。

### 2026 内置表

放假（`is_holiday=1`）：元旦 01-01..01-03，春节 02-15..02-23，清明 04-04..04-06，劳动节 05-01..05-05，端午 06-19..06-21，中秋 09-25..09-27，国庆 10-01..10-07。

调休上班（`is_makeup_workday=1`，且不是假日）：01-04、02-14、02-28、05-09、09-20、10-10。

`is_weekend` 只看公历星期（周六、周日为 1）。调休上班的周六/周日**仍然**是周末，另外用 `is_makeup_workday` 标记要上班。MATLAB 的 `weekday` 是 1=周日，这里已换成 0=周一 … 6=周日。

## API

`load_lag_calendar_features(csv_path, lags=(1, 24, 168), roll_windows=(24, 168), holiday_csv=None, output_csv=None, output_png=None, show=False)`

MATLAB：`load_lag_calendar_features(csvPath, 'lags', [1 24 168], 'roll_windows', [24 168], 'holiday_csv', '', 'output_csv', '', 'output_png', '', 'show', false)`

| 参数 | 默认 | 含义 |
|---|---|---|
| `lags` | 1, 24, 168 | 滞后小时数，正整数且不重复；列名 `load_lag_k`。空则不要滞后列 |
| `roll_windows` | 24, 168 | 过去 W 小时的均值；列名 `load_rollmean_W`。空则不要均值列 |
| `holiday_csv` | 空 | 可选 `date,kind` 表，扩展或覆盖内置 2026 日历 |
| `output_csv` | 无 | `timestamp` + 特征列 + `y` |
| `output_png` | 无 | 左：负荷与放假/调休色带；右：国庆附近特征热图 |
| `show` | false | 是否弹出图窗 |

预热长度 `n_dropped = max(lags ∪ roll_windows)`（两边都空则为 0）。这些行直接丢掉，**不插补**。默认 168 小时，`n_rows = n_input - n_dropped`。

返回（Python `dict` / MATLAB `struct`）：`timestamps`、`X`、`y`、`names`、`n_rows`、`n_features`、`lags`、`roll_windows`、`n_dropped`、`y_mean`、`X_sum`、`n_holiday_rows`、`n_makeup_rows`。节假日计数只统计导出的行。

### 特征列（默认 15 列）

| 列 | 含义 |
|---|---|
| `load_lag_k` | `load(t-k)`，顺序与 `lags` 一致 |
| `load_rollmean_W` | `mean(load(t-1), …, load(t-W))`，不含 `load(t)` |
| `hour` | 0–23 |
| `dow` | 0=周一 … 6=周日 |
| `month` | 1–12 |
| `is_weekend` | 周六或周日为 1 |
| `is_holiday` | 法定放假为 1 |
| `is_makeup_workday` | 调休上班为 1（与 `is_holiday` 互斥） |
| `hour_sin`, `hour_cos` | sin(2π·hour/24)、cos(2π·hour/24) |
| `dow_sin`, `dow_cos` | sin(2π·dow/7)、cos(2π·dow/7) |
| `y` | `load(t)`，只在目标列，不进 `X` |

## 怎样避免泄漏

1. 滞后和滑动均值只用 t 之前的负荷。居中窗口、把 `load(t)` 放进特征、或用未来小时填补，都会把答案漏进 `X`。
2. 日历在 t 时刻是事先知道的（钟点和已公布的放假安排），可以放在同一行。不要把「当天实测负荷」编码成日历。
3. 预热不足的行删掉，不要用全序列均值去填前面的 NaN——那个均值含有未来负荷。
4. `y` 不要再复制一列进 `X`。标准化如果要做，只用训练段的均值和标准差（本工具导出的是原始量）。

## Example output

`examples/data/synthetic_load_hourly.csv` 为 2026-09-01 00:00 至 2026-10-12 23:00 的合成小时负荷（42 天，种子 2026）：工作日基线更高，周末降低，法定假日再降低，调休上班略高于普通工作日。前 168 小时是预热，第一行特征对应 2026-09-08 00:00，因此中秋、国庆以及 09-20、10-10 两个调休都落在导出的矩阵里。

```text
n_rows=840 n_features=15 n_dropped=168
lags=1,24,168 roll_windows=24,168
y_mean=477.4374 n_holiday_rows=240 n_makeup_rows=48
X_sum=2029745.5082 first_row_head=505.31,456.82,458.07,529.12
```

图为左右两幅：左图是整段负荷，粉色为放假、橙色为调休上班，虚线标出预热结束（虚线以左不进入矩阵）；右图是从国庆前 24 小时起的 8 天特征热图。热图按列做了 z-score，**只为看清 0/1 日历和负荷滞后能不能画在一起**，CSV 里的数没有标准化。

重新生成示例负荷：`python examples/make_data.py`（在本工具目录下）。

## Limitations & teaching disclaimer

只构造特征，不训练 TCN / LSTM / XGBoost，也不做缺失插补或标准化。内置放假/调休表仅 2026 年；未提供节假日文件时，其他年份只有周末标志、没有法定假日。要求连续整点、无缺小时。教学辅助用途，结果不作为工程依据或调度依据。MIT License。不要提交学生姓名、学号或未公开的真实负荷数据。
