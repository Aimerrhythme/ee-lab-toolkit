# 智能电表电压相关性矩阵与相位聚类演示 (lv-voltage-corr-phase-cluster)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Cluster low-voltage smart-meter users into phases A/B/C from the correlation matrix of first-differenced voltage series, using from-scratch average-linkage agglomerative clustering, and compare with archive phase labels (Python + MATLAB).**

读取低压台区智能电表的用户电压时序（宽表 CSV：第一列为时间，其后每列一个用户），按以下步骤演示**户变相位辨识**：

1. 对每个用户的电压序列做**一阶差分**，去掉各自的电压偏置和缓慢漂移，只保留波动；
2. 计算用户两两之间差分序列的**皮尔逊相关系数**，得到相关性矩阵；同一相的用户共享该相电压波动，相关系数明显更高；
3. 以 `d = 1 − r` 为距离，做**平均连接（average linkage）层次聚类**，合并到剩 3 簇为止（簇数可改）。算法用基础循环实现，Python 与 MATLAB 的合并顺序完全一致；
4. 若提供档案相位表（`user_id, archive_phase`），枚举簇到相别的一一对应，取一致数最多的映射，输出**相序识别准确率**与**误判用户列表**。

输出相关性矩阵、用户聚类/相位判定表、汇总指标、误判列表，以及三联图：按簇着色的首日电压曲线、按簇排序的相关性热力图、每个用户的簇内平均相关系数（误判用户涂黑）。

示例 CSV 由 `examples/make_data.py` **合成**：30 个用户（档案相位 A×12、B×10、C×8），3 天 15 分钟采样共 288 点。其中 U06（档案 A）和 U21（档案 B）额外叠加了邻相波动，用来模拟档案相位错误或强相间耦合，因此演示中会出现一份很短的误判列表。数据不含真实用户信息。思路参考 [PhaseIdentification](https://github.com/AlexanderHoogsteyn/PhaseIdentification) 与电压相关性相位辨识文献（如 [arXiv:2204.06372](https://arxiv.org/abs/2204.06372)），但不依赖这些代码。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`；出图需 `matplotlib`（缺失时只写 CSV）；测试需 `pytest`。不用 pandas / scipy / scikit-learn |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱（聚类自己实现，不用 Statistics Toolbox 的 `linkage`） |

## Quick start

```bash
# 在仓库根目录
python tools/lv-voltage-corr-phase-cluster/examples/run_demo.py
pytest -q tools/lv-voltage-corr-phase-cluster
```

```matlab
cd tools/lv-voltage-corr-phase-cluster/matlab
demo_lv_voltage_corr_phase_cluster
```

Python 把 CSV 和图片写到 `examples/output/lv_voltage_corr_phase_cluster/`，MATLAB 写到 `examples/output/lv_voltage_corr_phase_cluster_matlab/`。`output/` 已加入 gitignore。重新生成合成数据：在 `examples/` 下运行 `python make_data.py`（种子 20261224）。

在自己的代码里调用：

```python
import sys
sys.path.insert(0, "tools/lv-voltage-corr-phase-cluster/python")
from lv_voltage_corr_phase_cluster import lv_voltage_corr_phase_cluster

res = lv_voltage_corr_phase_cluster("voltage.csv", labels_csv="labels.csv", n_clusters=3, output_dir="out")
print(res["summary"]["accuracy"], res["misclassified"])
```

```matlab
res = lv_voltage_corr_phase_cluster('voltage.csv', 'labels_csv', 'labels.csv', 'n_clusters', 3, 'output_dir', 'out');
```

## Input format

电压宽表 `synthetic_lv_voltage.csv`：

| Column | Unit | Meaning |
|--------|------|---------|
| 第 1 列（如 `timestamp`） | - | 时间或序号，只用于阅读，不参与计算；各行按时间先后排列、等间隔 |
| `U01` … `U30` | V | 每个用户一列电压；空单元格视为缺失 |

档案相位表 `synthetic_lv_phase_labels.csv`（可选）：

| Column | Meaning |
|--------|---------|
| `user_id` | 与电压表列名一致 |
| `archive_phase` | 档案记录的相别，如 `A`/`B`/`C` |

缺失处理：内部长度不超过 `max_gap`（默认 4）个点的缺口做线性插值；仍含缺失的行整行删除，并在汇总里记录 `n_rows_dropped`。

## Parameters

| Python 参数 | MATLAB 选项 | Default | Meaning |
|-------------|-------------|---------|---------|
| `voltage_csv` | 第 1 个参数 | - | 电压宽表路径 |
| `labels_csv` | `'labels_csv'` | 无 | 档案相位表；不给时输出簇名 `C1`、`C2`…，不计算准确率 |
| `n_clusters` | `'n_clusters'` | 3 | 聚类簇数 |
| `output_dir` | `'output_dir'` | 无 | 输出目录；不给时只返回结果 |
| `make_plot` | `'make_plot'` | true | 是否输出三联图 |
| `max_gap` | `'max_gap'` | 4 | 可线性插值的最长内部缺口（点数） |

## Outputs

| File | Content |
|------|---------|
| `lv_voltage_corr.csv` | 差分电压的皮尔逊相关矩阵，首行首列为用户编号 |
| `lv_phase_assignment.csv` | 每个用户的 `cluster`、`predicted_phase`、（有档案时）`archive_phase`、`correct`、簇内/簇外平均相关系数 |
| `lv_phase_summary.csv` | 用户数、使用样本数、删除行数、各簇大小与对应相别、（有档案时）准确率与误判数、簇内/簇间平均相关 |
| `lv_phase_misclassified.csv` | 误判用户：`user_id, archive_phase, predicted_phase, cluster` |
| `lv_phase_cluster.png` | 三联图 |

## Example output

合成示例（30 用户，288 点）：

```text
users=30 samples_used=288 rows_dropped=0 clusters=3
cluster sizes: 1->A n=11, 2->B n=10, 3->C n=9
mean corr within=0.8213 between=0.2086
accuracy=0.9333 (28/30) misclassified: U06, U21
```

- 簇 1/2/3 分别对应 A/B/C；U06 被分到 B 簇、U21 被分到 C 簇，与档案不一致。
- 这两个用户的簇内平均相关（约 0.67 和 0.72）低于同簇其他用户（约 0.81–0.85），簇外平均相关（约 0.44 和 0.37）偏高，可在第三幅图里看到黑色柱。
- 热力图按簇排序后呈三个深色对角块。

Octave 9.4 运行 MATLAB 版，四个输出 CSV 与 Python 逐字节一致。

## Limitations

- 假设各行等间隔、按时间排序；不做时间戳对齐或重采样。
- 只用电压幅值的一阶差分相关；没有用有功/无功、也没有处理光伏倒送、三相不平衡严重或电压调节设备频繁动作的情形。
- 层次聚类固定簇数，不会自动判断相数；簇到相别的命名依赖档案标签。
- 合成数据只用于演示流程，相关系数和准确率不代表真实现场水平。
- 教学辅助用途；结果不作为现场相位核查、线损分摊或工程投运依据。请勿提交学生姓名学号或未公开真实数据。

## License

MIT，见仓库根目录 [LICENSE](../../LICENSE)。
