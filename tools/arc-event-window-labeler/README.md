# 电弧事件标注解析与波形切窗 (arc-event-window-labeler)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Parse IAED-style event stamps (start / load / arc / extinction / end), cut voltage and current into fixed windows, and label each window normal or arcing (Python + MATLAB).**

读取 IAED 风格的事件时间戳，把均匀采样的电压、电流按固定窗切开，给每个窗打上二分类标签：`normal`（正常，0）或 `arcing`（燃弧，1）。同时记下窗中心落在实验的哪一段（空载、负荷、燃弧、熄弧后等），导出特征表，并画出整段电流和「负荷投入后、燃弧前」与「燃弧中」两个窗的波形对比。示例是合成的 2 s、10 kHz 记录，用来给电弧检测实验准备样本，不是 Intever 的实测数据。

公开库 [inteverdata/IAED](https://github.com/inteverdata/IAED)（[IEEE DataPort](https://ieee-dataport.org/documents/intever-public-database-arcing-event-detection-iaed)）用 `time_format1.txt` / `time_format2.txt` 记录秒级时间戳，用固定窗把电压和电流标成 0/1。本工具只沿用这个文件约定和标注问题，不下载、不存放该数据库。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`。出图：`matplotlib`。不用 pandas、scipy |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱。Octave 也可运行 |

## Quick start

在仓库根目录：

```bash
python tools/arc-event-window-labeler/examples/run_demo.py
pytest -q tools/arc-event-window-labeler/tests
```

在工具目录 `tools/arc-event-window-labeler` 下：

```bash
python examples/run_demo.py
```

```matlab
cd matlab
demo_arc_event_window_labeler
```

两边打印同一段摘要，并把图和窗特征表写到 `examples/output/`（已 gitignore）。Python 写 `arc_event_window_labeler_demo.png` / `.csv`，MATLAB 写 `*_matlab.png` / `*_matlab.csv`。

重新生成示例（固定公式 + 随机种子 20261214）：`python tools/arc-event-window-labeler/examples/make_data.py`。

## Method

1. **时间戳**。跳过空行和 `#` / `%` 注释。有表头时按列名识别两种格式，列顺序可以打乱；没有表头时，5 列视为格式 1，8 列视为格式 2。多行文件用 0 起始的 `record_index` 选一行（Python 和 MATLAB 都是 0 起始）。
2. **采样率**。波形有时间列时，`fs = 1 / median(diff(t))`，并要求时间落在均匀网格上。只有电压、电流两列时必须另给 `fs`，时间从 0 起按 `k/fs` 生成。
3. **事件落点**。事件秒数换成最近的采样序号（半整数用 round-half-to-even，与 NumPy `rint` 一致）。区间是半开的：格式 1 里 `[load, arc)` 是负荷，`[arc, extinction)` 是燃弧，`[extinction, end)` 是熄弧后负荷仍在。`end` 可以正好等于记录长度（最后一个采样的下一拍）。
4. **切窗**。从采样 0 起，每 `stride` 点取一个长度为 `window_size` 的整窗，末尾不够一窗的丢掉。偶数窗的中心采样是 `start + window_size // 2`，也就是后一半的第一个点。默认 1000 点、不重叠，对应示例里的 0.1 s（10 kHz 下 5 个工频周期），和 IAED 高分辨率示例里常用的窗长同一量级。
5. **标签**。`center`：窗的状态等于中心采样的状态。`majority`：取得票最多的状态；票数并列时，若中心状态在并列里就用中心，否则用 `before < idle < load < arcing < recovered < off < after` 里更靠前的那个。二分类标签只看状态是不是 `arcing`。`arc_frac` 是窗内燃弧采样的比例；`0 < arc_frac < 1` 记为 `mixed`。`min_purity` 丢掉 `max(arc_frac, 1-arc_frac)` 达不到阈值的窗，`1` 表示只留纯窗。
6. **特征**。每个窗给出电压/电流有效值、电流波峰因数，以及电流去掉最小二乘基波 `a sin(2πft)+b cos(2πft)+c` 之后的残差有效值与原有效值之比。对比图优先取第一个纯 `load` 窗和第一个纯 `arcing` 窗。

## Input

`examples/data/ui_waveform.csv`：注释行后是 `t_s,voltage_v,current_a`，20000 行，`fs = 10000 Hz`，2.0 s。合成过程是 50 Hz、峰值 `220√2 V` 的电源；0.40 s 前只有 0.05 A 的正交泄漏；其后到燃弧前以及熄弧之后是峰值 8 A、滞后 18° 的正弦负荷（电压上有 `1.2 i` 的小压降）；`[0.95, 1.45) s` 为串联电弧：电流在过零附近被削成肩部，叠 3/5/7 次谐波，电压减去约 45 V 的电弧压降，并加上固定种子的高斯噪声。文件头写明 SYNTHETIC，不是 IAED 录波。

`examples/data/time_format1.txt`：`start load arc extinction end` = `0 0.400 0.950 1.450 2.000`（秒）。燃弧起点正好落在第 9 窗的中心采样，熄弧点正好落在第 14 窗的中心采样，所以这两窗的 `arc_frac` 都是 0.5。

`examples/data/time_format2.txt`：格式 2 的解析样例，`end = 3 s`，对不齐上面这条 2 s 波形。拿它和 `ui_waveform.csv` 一起跑会报事件超出记录。

## API

```python
arc_event_window_labeler(
    waveform_path, events_path, fs=None, window_size=1000, stride=None,
    f_line=50.0, label_rule="center", min_purity=0.0, record_index=0,
    output_csv=None, output_png=None, show=False,
)
```

`stride=None` 时等于 `window_size`。MATLAB 用同名参数对，例如 `arc_event_window_labeler(ui, stamps, 'window_size', 1000, 'label_rule', 'center')`。未写的 `stride` 同样等于窗长。

| 参数 | 默认 | 含义 |
|---|---|---|
| `fs` | 由时间列估计 | 无时间列时必填；有时间列时若相对误差超过 0.1% 则报错 |
| `window_size` | 1000 | 窗长（点），整数且 ≥ 4，且不超过记录长度 |
| `stride` | 等于窗长 | 窗起点步长（点），整数且 ≥ 1 |
| `f_line` | 50 | 残差拟合用的工频 (Hz)，必须低于奈奎斯特频率 |
| `label_rule` | `center` | `center` 或 `majority` |
| `min_purity` | 0 | 保留阈值，0 到 1；1 只留 `arc_frac` 为 0 或 1 的窗 |
| `record_index` | 0 | 时间戳文件里的行号，0 起始 |
| `output_csv` | 无 | 窗特征表 |
| `output_png` | 无 | 上：全程电流、燃弧底色和窗中心；中/下：负荷窗与燃弧窗的电压、电流 |

返回字段（Python dict / MATLAB struct）包括 `fs`、`n`、`event_format`、`columns`、`times`、`arc_intervals`、`arc_sample_ranges`、`windows`、`n_windows`、`n_normal`、`n_arcing`、`n_mixed`、`n_dropped`、`state_counts`、`compare_normal`、`compare_arcing` 和 `summary`。没有对比窗时，比较序号为 `-1`，摘要里打印 `none`。`windows` 每一项含 `window_index`、`start_sample`、`center_sample`、`label`（0/1）、`label_name`（`normal`/`arcing`）、`state`、`arc_frac`、`mixed`、`rms_v`、`rms_i`、`i_crest`、`residual_ratio`。

## Example output

格式 1，`center`，窗长 = 步长 = 1000。20 个候选窗全部保留：正常 15，燃弧 5，其中混合窗 2。纯负荷窗 5 个，纯燃弧窗 4 个。

```text
format=1 rule=center fs=10000.0 Hz n=20000 window=1000 stride=1000 f_line=50.0
events start=0.0000 load=0.4000 arc=0.9500 extinction=1.4500 end=2.0000
candidates=20 windows=20 normal=15 arcing=5 mixed=2 dropped=0
states before=0 idle=4 load=5 arcing=5 recovered=6 off=0 after=0
compare normal_window=4 arcing_window=10 normal_residual=0.0026 arcing_residual=0.1484 pure_load_n=5 pure_arcing_n=4 pure_load_rms_i=5.6571 pure_arcing_rms_i=5.0123 pure_load_residual=0.0026 pure_arcing_residual=0.1491
```

| 窗 | 中心 (s) | 状态 | 标签 | arc_frac | 电流有效值 (A) | 残差比 |
|---|---|---|---|---|---|---|
| 4 | 0.45 | load | normal / 正常 | 0 | 5.6577 | 0.0026 |
| 9 | 0.95 | arcing | arcing / 燃弧 | 0.50 | 5.3441 | 0.1226 |
| 10 | 1.05 | arcing | arcing / 燃弧 | 1 | 5.0163 | 0.1484 |
| 14 | 1.45 | recovered | normal / 正常 | 0.50 | 5.3452 | 0.1219 |
| 15 | 1.55 | recovered | normal / 正常 | 0 | 5.6569 | 0.0027 |

纯负荷窗的电流有效值约 `8/√2 = 5.657 A`。纯燃弧窗的基波残差比平均 0.1491，约是纯负荷窗 0.0026 的 56 倍。图的上半部分用红色底色标出 `[0.95, 1.45) s`，圆点是各窗中心（蓝为正常，红为燃弧），黑圈是两个混合窗。中、下两幅把窗 4（负荷，燃弧前）和窗 10（纯燃弧）叠在 100 ms 横轴上：负荷电流接近正弦，燃弧电流在过零附近出现肩部。`min_purity=1` 会丢掉窗 9 和窗 14，剩下 18 窗（正常 14、燃弧 4）。这条示例上 `majority` 与 `center` 的二分类结果相同，因为两个混合窗正好各占一半，平票时规则退回中心采样。

## Limitations & teaching disclaimer

- 只接受均匀采样。事件时间映射到最近的采样点；半个采样的舍入在 Python 与 MATLAB 中都按 round-half-to-even 处理。
- 中心规则和多数规则在短燃弧、或燃弧只盖住窗的一小段时会给出不同标签。混合窗的标签取决于中心落在分界的哪一侧：本示例里燃弧开始那个窗标成燃弧，熄弧那个窗标成正常，两者都不应直接当成纯样本。
- 空载电流只有几十毫安，噪声会把残差比抬到 0.4 附近。和燃弧对比时要用 `state=load` 的窗，不要用空载窗。
- 残差比、肩部和低次谐波都不是电弧判据。负荷投切、调光和整流器也会产生类似畸变。
- 合成波形里的电弧电压、肩部宽度和谐波幅值是人为设定的，不代表真实故障电弧，也不能代替保护整定或现场检测。

教学辅助用途。结果不作为电弧故障诊断、保护定值或工程投运依据。请勿把未公开的实测录波或学生信息提交进仓库。MIT License。
