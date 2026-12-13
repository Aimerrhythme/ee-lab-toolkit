# 暂态稳定特征表加载与基线分类评估 (tsa-feature-table-baseline)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Transient-stability assessment (TSA) feature table: class balance, deterministic stratified split, z-score, majority / logistic-regression / decision-tree baselines, confusion matrices and miss counts (unstable predicted as stable) (Python + MATLAB).**

读取一份「每行一次故障仿真」的暂态稳定特征表（标签 `unstable`：1 = 失稳，0 = 稳定），先看稳定与失稳样本比例，再做确定性分层划分、用训练集统计量标准化，跑三个基线：恒判稳定的多数类基线、带 L2 正则的加权逻辑回归、CART 决策树。在测试集上输出混淆矩阵、**漏判率**（失稳判成稳定，FN / 失稳样本数）、误报率、平衡准确率，并对逻辑回归扫描判定阈值，直观看到「降低阈值换更少漏判、代价是更多误报」。多数类基线专门用来说明：样本不平衡时准确率很高也可能一个失稳都没抓到。

示例数据是合成的 600 行特征表（列名仿照 IEEE 39 节点暂态稳定公开特征表的常见字段风格），不是任何真实仿真结果。思路参考公开数据集 [Zenodo 7350829](https://zenodo.org/records/7350829)，本工具不下载、不读取该数据集；换成真实特征表时只要给出标签列名（以及可选的特征列名列表）即可。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`。出图：`matplotlib`。不需要 scikit-learn：逻辑回归（Newton/IRLS）和决策树（加权 Gini CART）都是手写的；在示例数据上已与 scikit-learn 1.x 的 `LogisticRegression(C=1, class_weight="balanced")`、`DecisionTreeClassifier(max_depth=3, min_samples_leaf=5, class_weight="balanced")` 核对，系数与分裂一致 |
| MATLAB R2021b+ | 基础 MATLAB，无 Statistics Toolbox（不用 `fitglm` / `fitctree`）。Octave 9 可算出与 Python 逐字节一致的摘要与指标 CSV；Octave 导出 PNG 需要系统装有 Ghostscript |

## Quick start

在仓库根目录：

```bash
python tools/tsa-feature-table-baseline/examples/run_demo.py
pytest -q tools/tsa-feature-table-baseline/tests
```

```matlab
cd tools/tsa-feature-table-baseline/matlab
demo_tsa_feature_table_baseline
```

两边打印同一段摘要和树规则，并把图和指标表写到 `examples/output/`（已 gitignore）。Python 写 `tsa_feature_table_baseline_demo.png` / `.csv`，MATLAB 写 `*_matlab.png` / `*_matlab.csv`。

重新生成示例 CSV（固定公式 + 固定随机种子 20261213）：`python tools/tsa-feature-table-baseline/examples/make_data.py`。

## Method

1. **读取**：表头 + 纯数值行。默认特征 = 除标签列和 `sample_id` 外的全部列。标签必须是 0/1 且两类都有。
2. **分层划分（不用随机数，两种语言结果相同）**：每一类内部按文件顺序编号 j = 0, 1, …，当 `floor((j+1)·test_frac) > floor(j·test_frac)` 时放进测试集，所以每类恰好 `floor(n_c·test_frac)` 个样本、均匀分布在文件里。示例 CSV 本身是随机顺序生成的。若真实表按工况排序，请先打乱再用。
3. **标准化**：只用训练集的均值与总体标准差（ddof = 0），防止测试集信息泄漏。
4. **类别权重**：`balanced` 时 `w_c = n / (2 n_c)`（与 scikit-learn 相同），`none` 时全为 1。
5. **多数类基线**：恒预测训练集多数类（失稳占比低时即「全判稳定」）。
6. **逻辑回归**：最小化 `Σ w_i·logloss_i + ½·l2·‖β‖²`（截距不惩罚），Newton 迭代到步长 < 1e-10。系数基于标准化特征，可以直接比大小。
7. **决策树**：CART，加权 Gini，在相邻不同取值的中点切分；`max_depth`、`min_leaf` 控制规模。增益相同时取先出现的特征和更小的阈值。叶子输出加权失稳概率。树用原始单位的特征，规则可直接读。
8. **评估**：正类 = 失稳。`miss_rate = FN/(FN+TP)`，`false_alarm_rate = FP/(FP+TN)`，`balanced_accuracy = (召回 + 特异度)/2`。另对逻辑回归在阈值 0.1…0.9 上扫描漏判率与误报率。

## Input

`examples/data/tsa_feature_table.csv`：600 行，失稳 134 行（22.3%）。

| 列 | 含义（合成） |
|---|---|
| `sample_id` | 样本编号（不作为特征） |
| `load_level_pu` | 负荷水平 0.8–1.2 pu |
| `fault_dist` | 故障点到最近发电机的电气距离指标 0–1（越小越近） |
| `clear_time_s` | 故障切除时间 0.06–0.26 s |
| `p_acc_pu` | 故障期间加速功率 |
| `delta_clear_deg` | 切除时刻最大功角偏移 |
| `omega_dev_clear_pu` | 切除时刻最大转速偏差 |
| `v_min_pu` | 故障期间最低母线电压 |
| `ke_clear_pu` | 切除时刻转子动能指标 |
| `unstable` | 标签：切除时间超过隐含的临界切除时间（随负荷升高、故障变近而缩短，带噪声）则为 1 |

## API

```python
tsa_feature_table_baseline(
    csv_path, label_col="unstable", id_col="sample_id", features=None, test_frac=0.3,
    class_weight="balanced", l2=1.0, max_depth=3, min_leaf=5, threshold=0.5,
    output_csv=None, output_png=None, show=False,
)
```

MATLAB 使用同名参数对，例如 `tsa_feature_table_baseline(csv, 'test_frac', 0.3, 'max_depth', 3)`；`features` 传元胞数组。

| 参数 | 默认 | 含义 |
|---|---|---|
| `label_col` | `unstable` | 标签列，1 = 失稳 |
| `id_col` | `sample_id` | 编号列，不参与建模（缺省时用行号） |
| `features` | 全部其余列 | 特征列名列表 |
| `test_frac` | 0.3 | 测试集比例 |
| `class_weight` | `balanced` | `balanced` 或 `none` |
| `l2` | 1.0 | 逻辑回归 L2 系数（相当于 scikit-learn 的 `1/C`） |
| `max_depth` / `min_leaf` | 3 / 5 | 决策树深度与叶子最少样本数 |
| `threshold` | 0.5 | 判失稳的概率阈值（逻辑回归与树共用） |
| `output_csv` | 无 | 三个模型的指标表 |
| `output_png` | 无 | 2×2 图：类别比例、逻辑回归与树的混淆矩阵（漏判格标红）、阈值扫描 |

返回字段（Python dict / MATLAB struct）：`n`、`feature_names`、`balance`（all/train/test）、`train_idx`、`test_idx`、`test_ids`、`mu`、`sd`、`logistic`（`b0`、`beta`、`n_iter`、`p_test`）、`tree`（节点数组）、`tree_rules`、`p_tree`、`table`、`threshold_scan`、`summary`。MATLAB 的索引从 1 开始，树的 `feature = 0` 表示叶子；Python 中为 -1。

## Example output

训练 421 行（失稳 94），测试 179 行（失稳 40），`class_weight=balanced`，阈值 0.5：

| 模型 | TN | FP | FN（漏判） | TP | 准确率 | 漏判率 | 误报率 | 平衡准确率 |
|---|---|---|---|---|---|---|---|---|
| majority（全判稳定） | 139 | 0 | 40 | 0 | 0.777 | 1.000 | 0.000 | 0.500 |
| logistic | 135 | 4 | 2 | 38 | 0.966 | 0.050 | 0.029 | 0.961 |
| tree (depth 3) | 126 | 13 | 6 | 34 | 0.894 | 0.150 | 0.094 | 0.878 |

逻辑回归阈值扫描（漏判率 / 误报率）：0.2 → 0.000 / 0.129，0.5 → 0.050 / 0.029，0.8 → 0.225 / 0.000。标准化系数绝对值最大的是 `clear_time_s`；树的根节点是 `delta_clear_deg <= 49.16`。多数类基线准确率 77.7%，但 40 个失稳样本全部漏判，这正是不能只看准确率的原因。

## Limitations & teaching disclaimer

- 合成数据的失稳边界是人为设定的近似线性关系，逻辑回归因此表现很好；真实 39 节点数据的边界更复杂，基线成绩不能外推。
- 确定性分层划分只做一次，没有交叉验证，测试集只有 40 个失稳样本，漏判率一格的变化就是 2.5 个百分点。
- 阈值扫描是在测试集上做的，仅用于课堂展示权衡；正式实验应在验证集上选阈值，再在测试集上报告。
- 只覆盖「稳定/失稳」二分类，不涉及临界切除时间回归、时序输入或在线评估。
- 本工具的指标和阈值不对应任何电网规程或安全稳定标准。

教学辅助用途。结果不作为电网安全稳定分析、调度或保护决策依据。请勿把未公开的仿真/实测数据或学生信息提交进仓库。MIT License。
