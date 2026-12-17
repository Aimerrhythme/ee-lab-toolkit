# 光伏积灰图像样例拼图与数据集划分 (pv-dust-image-grid-split)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Scan PV panel image folders organised by class (clean / dusty / bird drop), count each class, draw a labelled sample grid, and make a seeded, reproducible stratified train/val/test split with CSV manifests (Python + MATLAB).**

读取按类别分子目录存放的光伏组件图像（如 `clean/`、`dusty/`、`bird_drop/`），统计各类数量与占比，计算每张图的亮度、对比度和尺寸以粗查图像质量，生成**带类别标注和样本数的样例拼图**，再按类别做**分层（stratified）训练/验证/测试划分**（固定随机种子、可复现），导出划分清单 CSV。用于学生训练积灰分类模型之前检查图像质量与类别平衡。目录布局参考公开的光伏积灰分类数据集（Kaggle “Solar panel dust detection”），但示例图像全部由 `examples/make_data.py` **合成**，不下载、不包含任何真实照片。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`（读图、拼图出图）；测试需 `pytest`。不用 pandas / scikit-learn / Pillow |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱。Octave 9 也可运行（`imread`/`imwrite` 与出图在本机 Octave 9.4 上可用） |

## Quick start

```bash
# 在仓库根目录
python tools/pv-dust-image-grid-split/examples/run_demo.py
pytest -q tools/pv-dust-image-grid-split
```

```matlab
cd tools/pv-dust-image-grid-split/matlab
demo_pv_dust_image_grid_split
```

两边打印同一份摘要；CSV 写到 `examples/output/pv_dust_image_grid_split/`（Python）和 `examples/output/pv_dust_image_grid_split_matlab/`（MATLAB），拼图为 `examples/output/pv_dust_sample_grid.png` 与 `*_matlab.png`（`output/` 已 gitignore）。重新生成合成图像：`python examples/make_data.py`（种子 20261217）。

## Method

1. **扫描**：类别 = 数据目录下的子目录名，按名称排序；每个类别目录里取扩展名为 png/jpg/jpeg/bmp/tif/tiff 的文件，按文件名排序。全局顺序为「类别 → 文件名」。
2. **质量统计**：每张图记录宽、高、亮度（R、G、B 三通道均值，归一化到 [0, 1]）、对比度（逐像素 RGB 均值的总体标准差）；汇总各类平均亮度/对比度与全部图像的尺寸分布。灰度图按三通道处理，带透明通道时丢弃 alpha。
3. **分层划分**：在每个类别内部，按文件名给图像编号 `j = 0..n-1`，计算带种子的键值 `u = frac((j + 1 + seed) · φ)`，`φ = (√5 − 1)/2 ≈ 0.618`；按 `u` 从小到大排序，前 `n_train` 张进 train，接着 `n_val` 张进 val，其余进 test。各子集数量用**最大余数法**分配 `n × fractions`，保证每类三份之和等于该类总数。算法不含随机数发生器，只依赖种子，因此 Python 与 MATLAB 的划分逐行一致。
4. **样例拼图**：每类取 `per_class` 张（在文件名顺序上等间隔抽取；不足则用灰色空块补齐），最近邻缩放到 `tile × tile`，每行一个类别，行首标注类别名与样本数。
5. **导出**：`split_manifest.csv`（每张图一行）、`class_counts.csv`、`split_counts.csv`、`image_quality.csv`。

## Input

- `examples/data/pv_dust_synth/<class>/*.png`：合成 64×64 图像，共 72 张：`clean` 36、`dusty` 24、`bird_drop` 12（故意不平衡，便于讨论类别平衡）。`README.txt` 注明 SYNTHETIC。
- 换成自己的数据时，把图像按类别放进各自子目录即可；子目录名就是类别名。

## API

```python
pv_dust_image_grid_split(data_dir, output_dir=None, output_png=None,
                         fractions=(0.7, 0.15, 0.15), seed=42, per_class=6, tile=64)
```

```matlab
res = pv_dust_image_grid_split(data_dir, 'output_dir', ..., 'output_png', ..., ...
    'fractions', [0.7 0.15 0.15], 'seed', 42, 'per_class', 6, 'tile', 64)
```

| Argument | Meaning |
|----------|---------|
| `data_dir` | 含各类别子目录的图像根目录 |
| `output_dir` | 四个 CSV 的输出目录，不给则不写 |
| `output_png` | 带标注样例拼图的输出路径，不给则不写 |
| `fractions` | 训练/验证/测试比例，三个非负数且和为 1，默认 0.7/0.15/0.15 |
| `seed` | 划分种子（非负整数），默认 42；同种子结果完全一致 |
| `per_class` | 拼图中每类显示的样例数，默认 6 |
| `tile` | 拼图中每张缩略图的边长（像素），默认 64 |

Python 返回字典，MATLAB 返回结构体：`classes`、`records`（每张图的路径、类别、划分、尺寸、亮度、对比度）、`counts`、`split_counts`、`sizes`、`imbalance_ratio`、`grid` 等。目录不存在或没有图像时 Python 抛 `ValueError`，MATLAB 抛 `error`。

### Output files

| File | Columns |
|------|---------|
| `split_manifest.csv` | `path,class,split,width,height,brightness,contrast`（`path` 相对 `data_dir`，用 `/`） |
| `class_counts.csv` | `class,count,share,brightness_mean,brightness_std,contrast_mean` |
| `split_counts.csv` | `class,train,val,test,total`，末行 `all` |
| `image_quality.csv` | `width,height,count`（尺寸分布） |

## Example output

示例摘要（72 张、3 类、0.70/0.15/0.15、seed 42）：

```text
bird_drop  12 张，train/val/test = 8/2/2
clean      36 张，train/val/test = 25/6/5
dusty      24 张，train/val/test = 17/4/3
all        72 张，train/val/test = 50/12/10
imbalance ratio (max/min class count) = 3.000
```

拼图为 3 行 × 6 列：第一行 `bird_drop` 可见白色鸟粪斑，第二行 `clean` 为干净的蓝色电池片与栅线，第三行 `dusty` 整体偏黄褐、栅线对比度下降。`dusty` 的平均对比度约 0.116，低于 `clean` 的 0.196，可作为「积灰降低纹理对比度」的课堂观察点。Python 与 Octave 生成的四个 CSV 逐字节一致。

## Limitations & teaching disclaimer

- 合成图像只用来演示流程，外观与真实积灰照片差别很大；真实数据中还可能有阴影、反光、拍摄角度和标注错误，需要人工抽查。
- 亮度和对比度只是粗略的质量提示，不能自动判定图像是否可用或标签是否正确。
- 划分按单张图像分层，假设每张图相互独立；若同一块组件有多张连拍图，应按组件/场景分组划分，否则会有信息泄露。
- 分层只保证各类比例接近，样本很少的类别在 val/test 中可能只有 1 张甚至 0 张。
- 键值法是教学用的确定性划分，不等同于 scikit-learn 的 `train_test_split(stratify=...)`，两者的具体分配不同。
- 教学辅助用途，结果不作为光伏电站运维或清洗决策依据。MIT 许可。
