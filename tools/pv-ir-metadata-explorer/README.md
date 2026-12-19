# 光伏红外图像元数据统计与类别拼图工具 (pv-ir-metadata-explorer)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Read an InfraredSolarModules-style `module_metadata.json`, count the 12 PV infrared anomaly classes, compute the imbalance ratio, draw a sorted class-distribution bar chart, and build a seeded class comparison board of infrared thumbnails (Python + MATLAB).**

读取 InfraredSolarModules 风格数据集的 `module_metadata.json`（图像 id → `{"image_filepath": "images/<id>.jpg", "anomaly_class": "<class>"}`），统计 12 类故障（Cell、Cell-Multi、Cracking、Diode、Diode-Multi、Hot-Spot、Hot-Spot-Multi、No-Anomaly、Offline-Module、Shadowing、Soiling、Vegetation）的样本数与占比，计算**不平衡比**（最多类 / 最少类），画按样本数排序的类别分布柱状图，并按固定种子从每类随机抽取若干张 24×40 红外缩略图，拼成**每行一个类别、带类别名和样本数标注的类别对照板**。用于学生训练红外故障分类器之前，直观看到热斑、二极管、阴影等类别的热图差异与严重的类别不平衡。示例数据由 `examples/make_data.py` **合成**，不下载、不包含真实 InfraredSolarModules 图像。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`（读 JPG、出图）；测试需 `pytest`。不用 pandas / scikit-learn；Pillow 只在重新生成示例数据时需要 |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（`imread`、`barh`、`imagesc`、`print`）；元数据用正则解析，不依赖 `jsondecode` |

## Quick start

```bash
# 在仓库根目录
python tools/pv-ir-metadata-explorer/examples/run_demo.py
pytest -q tools/pv-ir-metadata-explorer
```

```matlab
cd tools/pv-ir-metadata-explorer/matlab
demo_pv_ir_metadata_explorer
```

两边打印同一份摘要；CSV 和图片写到 `examples/output/pv_ir_metadata_explorer/`（Python）和 `examples/output/pv_ir_metadata_explorer_matlab/`（MATLAB），`output/` 已 gitignore。重新生成合成数据：在 `examples/` 下运行 `python make_data.py`（种子 20261219）。

## Method

1. **读取元数据**：解析 `module_metadata.json`，按图像 id 的数值大小排序（非数字 id 排在后面、按文本排序）。
2. **类别统计**：统计每类样本数与占比；类别按样本数从多到少排序，样本数相同按类别名排序。
3. **不平衡比**：`max(count) / min(count)`。
4. **分布柱状图**：水平条形图，最多的一类标红，条末标注样本数与百分比，标题给出总数、类别数和不平衡比。
5. **固定种子抽样**：每类内部按 id 顺序给图像编号 `j = 0..n-1`，计算键值 `u = frac((j + 1 + seed) · φ)`，`φ = (√5 − 1)/2 ≈ 0.618`；取 `u` 最小的 `per_class` 张（不足则全取），按 `u` 从小到大排列。算法不含随机数发生器，只依赖种子，因此 Python 与 MATLAB 抽到的图像完全一致。
6. **类别对照板**：每行一个类别（顺序与柱状图相同），行首标注类别名和样本数；缩略图按最近邻放大 `scale` 倍，用热色图显示，左上角标注图像 id；样本不足的位置用深色空块补齐。
7. **导出**：`class_counts.csv`、`board_samples.csv`、`class_distribution.png`、`class_board.png`。

## Input

- `examples/data/ir_synth/module_metadata.json` + `examples/data/ir_synth/images/<id>.jpg`：合成 24×40 灰度 JPG，共 133 张、12 类：No-Anomaly 60、Cell 12、Vegetation 10、Diode 9、Hot-Spot 8、Shadowing 7、Cell-Multi 6、Diode-Multi 5、Soiling 5、Cracking 4、Offline-Module 4、Hot-Spot-Multi 3（故意不平衡）。`README.txt` 注明 SYNTHETIC。
- 换成真实数据时，把解压后的 InfraredSolarModules 目录（含 `module_metadata.json` 和 `images/`）作为 `data_dir` 传入即可；也可以直接传 `module_metadata.json` 的路径。

## API

```python
pv_ir_metadata_explorer(data_dir, output_dir=None, per_class=4, seed=42, scale=4)
```

```matlab
res = pv_ir_metadata_explorer(data_dir, 'output_dir', ..., 'per_class', 4, 'seed', 42, 'scale', 4)
```

| Argument | Meaning |
|----------|---------|
| `data_dir` | 含 `module_metadata.json` 的数据目录，或 `module_metadata.json` 文件本身 |
| `output_dir` | CSV 与 PNG 的输出目录，不给则不写 |
| `per_class` | 对照板中每类抽取的缩略图数，默认 4 |
| `seed` | 抽样种子（非负整数），默认 42；同种子结果完全一致 |
| `scale` | 缩略图最近邻放大倍数，默认 4（24×40 → 96×160） |

Python 返回字典，MATLAB 返回结构体：`classes`、`counts`、`shares`、`total`、`imbalance_ratio`、`majority_class`、`minority_class`、`sample_ids`（每类抽到的图像 id）、`board` 等；MATLAB 还会直接打印摘要。找不到元数据、条目缺少字段、参数非法或图像缺失时 Python 抛 `ValueError`，MATLAB 抛 `error`。

### Output files

| File | Columns / content |
|------|-------------------|
| `class_counts.csv` | `rank,class,count,share`，按样本数从多到少 |
| `board_samples.csv` | `class,slot,id,image_filepath`，对照板上每张缩略图一行 |
| `class_distribution.png` | 类别分布水平柱状图 |
| `class_board.png` | 类别对照板（行 = 类别） |

## Example output

示例摘要（133 张、12 类、seed 42、per_class 4）：

```text
images=133  classes=12  seed=42  per_class=4
rank  class           count   share  board ids
   1  No-Anomaly         60   45.1%  107,45,129,9
   2  Cell               12    9.0%  25,78,6,46
   3  Vegetation         10    7.5%  84,132,43,89
   4  Diode               9    6.8%  62,10,98,48
   5  Hot-Spot            8    6.0%  90,52,105,67
   6  Shadowing           7    5.3%  80,30,111,61
   7  Cell-Multi          6    4.5%  99,82,95,32
   8  Diode-Multi         5    3.8%  131,56,85,41
   9  Soiling             5    3.8%  108,51,104,1
  10  Cracking            4    3.0%  66,124,28,122
  11  Offline-Module      4    3.0%  97,118,3,114
  12  Hot-Spot-Multi      3    2.3%  86,70,102
imbalance ratio (max/min class count) = 20.000  (max No-Anomaly=60, min Hot-Spot-Multi=3)
```

- `class_distribution.png`：No-Anomaly 一根长红条（60 张，45.1%），其余 11 类都在 12 张以下，一眼看出不平衡比 20。
- `class_board.png`：12 行 × 4 列。No-Anomaly 只有均匀的电池片栅格；Cell / Cell-Multi 有 1 个 / 多个发亮的方形电池片；Hot-Spot / Hot-Spot-Multi 有 1 个 / 多个亮斑；Diode / Diode-Multi 有 1 段 / 2 段约三分之一宽度的发亮区域；Offline-Module 整块偏亮；Shadowing 有一条暗带；Soiling 有模糊的暗斑；Vegetation 上下边缘有不规则暗边；Cracking 有一条细暗裂纹。Hot-Spot-Multi 只有 3 张，第 4 格为空块。

## Limitations & teaching disclaimer

- 合成缩略图只模仿各类的典型外观，用来演示流程；真实红外图受辐照度、拍摄角度、组件型号影响，类间差异没有这么明显，也存在标注噪声。
- 抽样只用于展示，不是训练/测试划分；类别不平衡需要在划分和评估（如宏平均 F1、分层划分）时另行处理。
- 键值法是教学用的确定性伪随机抽样，不等同于 `numpy.random` 或 MATLAB `randperm` 的抽样结果。
- 对照板按各缩略图自身灰度显示并统一色标 [0, 1]；真实数据若为 16 位或带温度标定，需要先做合适的归一化。
- 教学辅助用途，结果不作为光伏电站红外检测或运维决策依据。MIT 许可。
