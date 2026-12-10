# 光伏倾斜面辐照与理论出力基线 (pvlib-poa-baseline)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Solar position, clear-sky plane-of-array irradiance, and a simplified PVWatts DC baseline (Python + MATLAB).**

输入纬度、经度、组件倾角和方位角，对一组当地标准时的天气行计算太阳位置、晴空水平辐照、倾斜面辐照（直射 / 天空散射 / 地面反射）和简化直流功率。这是光伏物理基线：实测功率减去它，就是之后做残差学习时的目标。示例是合成的夏至、冬至两日，没有电站记录。

默认链路不导入 pvlib，公式与 [pvlib 晴空文档](https://pvlib-python.readthedocs.io/en/stable/user_guide/modeling_topics/clearsky.html) 里的 Ineichen / Hay–Davies / PVWatts 一致，太阳位置用 NOAA 低精度式而不是 NREL SPA。装了 pvlib 时可以 `engine="pvlib"` 或调用 `compare_with_pvlib()` 对照；没装也能跑，测试会跳过对照。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | 核心：`numpy`。出图：`matplotlib`。可选对照：`pvlib`（以及它依赖的 `pandas`） |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱。只实现 `engine="builtin"` |

## Quick start

在仓库根目录：

```bash
python tools/pvlib-poa-baseline/examples/run_demo.py
pytest -q tools/pvlib-poa-baseline/tests
```

```matlab
cd('tools/pvlib-poa-baseline/matlab')
demo_pvlib_poa_baseline
```

两边打印同一段摘要，并把图和结果 CSV 写到 `examples/output/`（已 gitignore）。Python 写 `pvlib_poa_baseline_demo.png` / `.csv`，MATLAB 写 `*_matlab.png` / `*_matlab.csv`。

重新生成天气 CSV（固定公式，无随机数）：`python tools/pvlib-poa-baseline/examples/make_data.py`。

## Chain

1. **太阳位置**（NOAA）：分数年、时差、赤纬、时角、几何天顶角，方位角从北顺时针（0 北、90 东、180 南）。折射用 NOAA 分段式，视天顶角用于气团和辐照。
2. **气团**：Kasten & Young (1989) 相对气团，标准大气压随海拔，绝对气团 `AM * P/101325`。
3. **地外直射**：Spencer (1971)，太阳常数 1366.1 W/m²。
4. **晴空**：Ineichen & Perez (2002) 的 GHI / DNI / DHI。`perez_enhancement` 默认关闭（与 pvlib 默认一致；打开后低太阳高度可能偏大）。
5. **倾斜面**：入射角余弦。天空散射用 Hay–Davies (1980) 或各向同性；地面反射 `GHI * albedo * (1 - cos β) / 2`。
6. **电池温度**：Sandia 模型，默认开架玻璃/聚合物 `a=-3.56`、`b=-0.075`、`ΔT=3`。
7. **直流功率**：PVWatts v5，`Pdc = Pdc0 * (Gpoa/1000) * (1 + γ (Tcell - 25))`。这里把 POA 总辐照直接当作有效辐照，没有入射角损失、光谱、灰尘和逆变器。负功率裁成 0。

`hour` 是当地标准时，不是太阳时。`tz_offset_hours` 向东为正（示例东八区为 8），标准子午线是 `15 * tz_offset_hours`。

## Input

`examples/data/clearsky_weather.csv`：`date,hour,temp_air_c,wind_speed_mps`。`date` 为 `yyyy-mm-dd`，`hour` 为 0–24 的当地钟点。示例是 2026-06-21 与 2026-12-21 的逐小时行，气温是固定正弦，风速恒为 2 m/s。

## API

```python
pvlib_poa_baseline(
    csv_path, lat=30.0, lon=120.0, tz_offset_hours=8.0, altitude=10.0,
    surface_tilt=30.0, surface_azimuth=180.0, linke_turbidity=3.0, albedo=0.2,
    pdc0=5000.0, gamma_pdc=-0.004, transposition="haydavies",
    perez_enhancement=False, engine="builtin",
    output_csv=None, output_png=None, show=False,
)
```

MATLAB 使用同名参数对。`engine` 只接受 `builtin`（Python 另接受 `pvlib`）。

| 参数 | 默认 | 含义 |
|---|---|---|
| `lat`, `lon` | 30, 120 | 纬度、经度（度，北纬、东经为正） |
| `tz_offset_hours` | 8 | 当地标准时相对 UTC 的小时数，向东为正 |
| `altitude` | 10 | 海拔 (m) |
| `surface_tilt` | 30 | 组件倾角，0 为水平 (°) |
| `surface_azimuth` | 180 | 组件朝向，180 为正南 (°) |
| `linke_turbidity` | 3 | Linke 浑浊度，需为正 |
| `albedo` | 0.2 | 地面反照率 |
| `pdc0` | 5000 | 标准测试条件直流功率 (W) |
| `gamma_pdc` | -0.004 | 功率温度系数 (1/°C) |
| `transposition` | `haydavies` | `haydavies` 或 `isotropic` |
| `engine` | `builtin` | `builtin`，或 Python 的 `pvlib` |
| `output_csv` | 无 | 逐时天顶角、GHI/DNI/DHI、POA 分量、电池温度、直流功率 |
| `output_png` | 无 | 左：GHI 与 POA；右：直流功率。一日一种颜色 |

返回字段（Python dict / MATLAB struct）包括 `zenith_deg`、`apparent_zenith_deg`、`azimuth_deg`、`ghi`、`dni`、`dhi`、`poa_direct`、`poa_sky`、`poa_ground`、`poa_global`、`temp_cell_c`、`p_dc_w`、`energy_dates`、`energy_wh`、`summary`。日电量是该日功率之和乘以 `hour` 的正差分中位数（示例为 1 h 的矩形积分）。

`engine="pvlib"` 时太阳位置改用 pvlib 的 SPA，`declination_deg` 与 `hour_angle_deg` 置为 NaN。未安装 pvlib 会抛出 `ImportError`。

## Example output

站点 30°N、120°E、东八区、海拔 10 m，倾角 30° 朝南，Linke 浊度 3，反照率 0.2，5 kW，`γ=-0.004`。12:00 是钟点正午，不是严格太阳正午。

| | 2026-06-21 12:00 | 2026-12-21 12:00 |
|---|---|---|
| 天顶角 | 6.55° | 53.42° |
| GHI / DNI / DHI (W/m²) | 1014.2 / 912.3 / 107.9 | 601.9 / 864.9 / 86.3 |
| POA 总 / 直射 / 天空 / 地面 (W/m²) | 950.5 / 836.9 / 99.9 / 13.6 | 914.3 / 793.7 / 112.5 / 8.1 |
| 电池温度 / 直流功率 | 56.36°C / 4156.2 W | 36.66°C / 4358.3 W |
| 日电量 | 31.99 kWh | 28.57 kWh |

冬至正午水平面 GHI 只有 602 W/m²，30° 朝南的斜面把直射抬到 794 W/m²，电池也更凉，所以正午直流（4358 W）反而高于夏至正午（4156 W）。夏至白天更长，日电量仍然更高。同一时刻交给 pvlib SPA 时，夏至正午天顶角约 6.57°，直流差约 0.3 W。

## Limitations & teaching disclaimer

NOAA 太阳位置通常比 NREL SPA 差零点几度以内，不是 SPA。晴空模型忽略云，Linke 浊度是输入而不是 SoDa 月表。没有 IAM、光谱、灰尘、失配、逆变器或限功率。日电量是逐时瞬时值的矩形积分，不是 TMY 小时平均。阈值和系数是课堂默认值，不能直接拿去报发电量。

教学辅助用途。结果不作为电站设计、电量评估或工程投运依据。请勿把未公开的电站数据或学生信息提交进仓库。MIT License。
