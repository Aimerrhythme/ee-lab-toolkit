# CWRU 轴承数据读取、分段与标签整理

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**Read CWRU-style bearing `.mat` files, cut fixed-length vibration segments, build a fault/diameter/load label table and split by file (Python + MATLAB).**

批量读取 CWRU 风格的 `.mat` 振动文件（变量名形如 `X105_DE_time`、`X105_FE_time`、`X105RPM`），按固定点数切段（可重叠），根据一张 `manifest.csv`（`file_id,fault,diameter_mil,load_hp`）整理出「故障类型 / 直径 / 载荷」标签表，并**按文件、分类别分层**划分训练/验证/测试。输出的 `X`、`y` 和标签表可以直接给后续包络谱特征（见 `bearing-envelope-spectrum`）和 1D-CNN 实验共用。课堂重点：

1. 相邻（尤其是重叠）的片段几乎是同一段信号，若把片段随机或按段号分到不同集合，测试成绩会被"同文件泄露"抬高；本工具默认整文件进同一个集合（`split_by='file'`）；
2. 每个类别内的文件按载荷从低到高排序再切分，因此默认训练见 0、1 HP，验证 2 HP，测试 3 HP，考察跨载荷泛化；
3. 类别名由故障类型+直径组成（`IR007` = 内圈 0.007 英寸，`Normal` 无直径），排序后的下标即标签，Python 从 0 起，MATLAB 从 1 起。

CWRU 数据来自 [Case Western Reserve University Bearing Data Center](https://engineering.case.edu/bearingdatacenter)。**本仓库不含真实 CWRU 数据**；`examples/data/` 里是 `examples/make_data.py` 以固定种子生成的合成文件（5 类 × 4 种载荷共 20 个 `.mat`，每个 4096 点、12 kHz，故障冲击按 6205 轴承特征频率系数叠加 3 kHz 共振），文件名、变量名、`manifest.csv` 格式模仿真实数据，没有任何私人信息。使用真实文件时请自行从上述网站下载，按相同格式写 `manifest.csv`，并遵守其使用条款。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`scipy`（`scipy.io.loadmat` 读 `.mat`）；示例出图用 `matplotlib`（没有也能跑，只是跳过图）；测试用 `pytest` |
| MATLAB R2021b+ | 基础 MATLAB，不需要工具箱 |

## Quick start

在仓库根目录执行。

### Python

```bash
pip install -r requirements.txt
python tools/cwru-segment-loader/examples/run_demo.py
python -m pytest tools/cwru-segment-loader -q
```

```python
import sys
sys.path.insert(0, "tools/cwru-segment-loader/python")
from cwru_segment_loader import cwru_segment_loader, export_label_table

d = "tools/cwru-segment-loader/examples/data"
ds = cwru_segment_loader(d, d + "/manifest.csv", seg_len=1024, overlap=0.5,
                         split=(0.5, 0.25, 0.25), channel="DE")
ds.classes          # ['B007', 'IR007', 'IR014', 'Normal', 'OR007']
ds.train.X.shape    # (70, 1024)
ds.test.y           # 类别下标（0 起）
export_label_table(ds, "label_table.csv")
```

### MATLAB

```matlab
cd tools/cwru-segment-loader/matlab
demo_cwru_segment_loader
d = '../examples/data';
res = cwru_segment_loader(d, [d '/manifest.csv'], 1024, 'overlap', 0.5, ...
                          'split', [0.5 0.25 0.25], 'channel', 'DE');
size(res.train.X)    % 70 x 1024
```

MATLAB 版在本仓库的自动流程里没有用 MATLAB 本体运行，而是用 GNU Octave 跑通了数值部分（出图步骤受环境字体限制未验证），并与 Python 版逐行核对：同一数据下两边导出的标签表（文件、起点、划分、类别、标签，下标差 1 已换算）完全一致。如发现差异请以 Python 版和测试为准。

## 参数

| 参数 | 默认 | 含义 |
|------|------|------|
| `data_dir` | — | 存放 `<file_id>.mat` 的目录 |
| `manifest_csv` | — | 列 `file_id,fault,diameter_mil,load_hp`；`fault` 取 `Normal/IR/B/OR`，正常样本 `diameter_mil` 填 0 |
| `seg_len` | `1024` | 每段点数（至少 2） |
| `overlap` | `0.5` | 相邻段重叠比例，范围 [0, 1)，步长为 `round(seg_len*(1-overlap))`；末尾不足一段的点丢弃 |
| `split` | `(0.5, 0.25, 0.25)` | 训练/验证/测试比例，三个正数且和为 1；每类文件数按四舍五入取整，每类至少各 1 个文件 |
| `channel` | `'DE'` | 通道：`DE`（驱动端）、`FE`（风扇端）、`BA`（基座，需文件里有） |
| `normalize` | `'segment'` | `'segment'` 每段零均值单位方差；`'none'` 保持原幅值 |
| `split_by` / `splitBy` | `'file'` | `'file'` 整文件分配；`'segment'` 每个文件内按时间顺序切比例（各集合共享文件和载荷，仅用于对照"泄露"） |
| `fs` | `12000` | 采样率（Hz），只用于出图时间轴 |

返回值：`train`、`val`、`test` 各含 `X`（段×点）、`y`（类别下标）、`file_id`、`start`（段起点，Python 0 起，MATLAB 1 起）、`load_hp`；另有 `classes`、`fs`、`seg_len`、`table`（每段一条记录）。`export_label_table(ds, path)` 写出 `file_id,start,split,fault,diameter_mil,load_hp,class,label`。摘要用 `ds.summary()`，MATLAB 里是字符串字段 `res.summary`。

## Example output

默认参数下，4096 点、步长 512，每个文件 7 段；5 类各 4 个文件，按 2/1/1 分到训练/验证/测试：

```text
cwru-segment-loader: classes=5 seg_len=1024 split_by=file train=70 val=35 test=35 segments
classes: B007, IR007, IR014, Normal, OR007
train: X(70, 1024) per-class=[14, 14, 14, 14, 14] loads=[0, 1] files=10
val: X(35, 1024) per-class=[7, 7, 7, 7, 7] loads=[2] files=5
test: X(35, 1024) per-class=[7, 7, 7, 7, 7] loads=[3] files=5
```

图 `examples/output/cwru_segment_loader_demo.png`（该目录已 gitignore）：每类取第一个训练段的波形，可以看到故障类有周期性的衰减冲击，正常类只有噪声和轴频成分。标签表 `examples/output/label_table.csv` 共 140 行。

可以做的小实验：改成 `split_by='segment'` 比较各集合里的文件与载荷分布；把 `overlap` 从 0 调到 0.9，看同一文件的片段数和相似度怎么变；换 `channel='FE'` 看信号幅值。

## Limitations

- 示例是合成数据，冲击形状和频率只是示意，不代表真实 CWRU 的幅值、噪声和共振；真实文件的长度、采样率（12k/48k）和变量名（有的缺 FE 或 BA）都需要自行核对
- 每个文件只读一个通道，且需恰好匹配一个 `*_<channel>_time` 变量；`fs` 不从文件推断
- 每类至少 3 个文件才能做三方文件级划分；文件少时请改用交叉验证或自行设计划分
- 只做分段、标签和划分，不含特征提取、不是任何模型的训练代码；`manifest.csv` 里的标签需要使用者按数据说明自行核对
- 仅供教学演示，不能用于轴承状态评估或运维决策

## License

MIT — 见仓库根目录 [LICENSE](../../LICENSE)。教学示例，不构成工程建议。
