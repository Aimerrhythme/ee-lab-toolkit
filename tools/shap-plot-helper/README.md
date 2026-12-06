# 树模型 SHAP 解释出图小工具 (shap-plot-helper)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**Explain a tree regressor with Shapley values and draw beeswarm, dependence and single-sample waterfall figures with unified Chinese labels (Python + MATLAB).**

读入特征表（最后一列为目标 `y`），训练（或传入）一个树模型，输出三张图：**蜂群图**（各特征对输出的贡献分布，颜色为特征值高低）、**依赖图**（某特征取值 vs 它的 SHAP 值，颜色为相关性最强的另一特征）、**单样本瀑布图**（从基准值 `base` 出发，逐特征加减到该样本的预测）。学生只需关心「图怎么读」。图中中文标注来自 `feature_labels_zh.csv`（`name,label_zh`）。

方法参考 SHAP（Lundberg & Lee, [arXiv:1705.07874](https://arxiv.org/abs/1705.07874)；[shap/shap](https://github.com/shap/shap)）。本工具的数值默认是**自带的 Shapley 计算**（见下），`shap` 与 `xgboost` 都是**可选**依赖，不装也能完整运行。示例数据为固定种子（2026）的合成光伏特征表，不含真实数据。

## Dependencies

- Python 3.10+：`numpy`、`matplotlib`、`scikit-learn`（测试另需 `pytest`）
- 可选：`xgboost`（有则用 `XGBRegressor`，否则用 sklearn `GradientBoostingRegressor`）；`shap`（有则 `method="auto"` 用 `shap.TreeExplainer`，否则用自带精确算法）
- MATLAB R2021b+：Statistics and Machine Learning Toolbox（`fitrensemble`）

## Quick start

```bash
# 在本工具目录下
python examples/run_demo.py
pytest tests
# 从仓库根目录
python tools/shap-plot-helper/examples/run_demo.py
pytest -q tools/shap-plot-helper/tests
```

```matlab
% MATLAB，当前目录为 matlab/
demo_shap_plot_helper
```

图写到 `examples/output/`（已 gitignore）。Python 与 MATLAB 的树模型不同（GradientBoosting/XGBoost vs `fitrensemble` LSBoost），所以具体 SHAP 数值不会逐位相同；输入输出字段、算法和图的含义一致，`top_feature=irradiance` 两边应一致。本仓库 CI 不跑 MATLAB；**MATLAB 版在编写时没有 MATLAB/Octave 环境可运行，课前请先在机房跑一遍 demo。**

## Method

采用对「背景样本」的**干预式 (interventional) Shapley 值**：

- `v(S, x) = mean_b f(x_S, b_{非S})`，即 S 里的特征取样本 x 的值，其余取背景样本 b 的值再对 b 平均
- `base = mean_b f(b)`，每个样本满足 `base + sum(phi) = f(x)`（返回字段 `max_efficiency_err` 检查这一点）
- `exact`：枚举全部 2^d 个子集（d ≤ 10，默认）；`perm`：随机排列采样（d 大时用，`n_perm` 默认 200，效率性依然精确成立）；`tree`：`shap.TreeExplainer(model, data=背景, feature_perturbation="interventional")`，与 `exact` 在 1e-6 内一致（测试里验证，没装 `shap` 时该测试自动跳过）
- 自带算法只需要 `model.predict`，不要求是树模型；对一般模型 d 大时较慢

## API

`shap_plot_helper(csv_path, labels_csv=None, output_dir=None, method="auto", n_background=30, n_explain=200, sample_index=0, feature=None, seed=2026, model=None, use_zh=True, show=False)`

MATLAB：`shap_plot_helper(csvPath, 'labels_csv', '', 'output_dir', '', 'method', 'auto', 'n_background', 30, 'n_explain', 200, 'sample_index', 1, 'feature', '', 'seed', 2026, 'use_zh', true, 'show', false)`

| 参数 | 默认 | 含义 |
|---|---|---|
| `csv_path` | — | 表头 + 数值列，最后一列为 `y`；含非数值或 NaN/Inf 时抛 `ValueError`（MATLAB `error`） |
| `labels_csv` | 无 | `name,label_zh` 中文标注；缺项回退为列名 |
| `output_dir` | 无 | 写出 `shap_beeswarm.png`、`shap_dependence.png`、`shap_waterfall.png`（MATLAB 文件名加 `_matlab`） |
| `method` | auto | `auto` / `exact` / `perm` / `tree`（`tree` 仅 Python） |
| `n_background` | 30 | 背景样本数（决定 `base`，越多越稳越慢） |
| `n_explain` | 200 | 被解释并画进图的样本数 |
| `sample_index` | 0（MATLAB 为 1） | 瀑布图取被解释样本中的第几个 |
| `feature` | 最重要特征 | 依赖图的特征名 |
| `model` | None | Python：传入已训练、带 `predict` 的模型；不传则内部训练 |
| `use_zh` | true | 是否使用中文标注；找不到中文字体时自动回退为英文列名并用英文标题 |

返回（Python `dict` / MATLAB `struct`）：`names`、`phi`（n×d）、`base`、`pred`、`importance`（平均 |SHAP|）、`top_feature`、`model_name`、`method`、`max_efficiency_err`、`zh_font`、`figures`。

中文字体：Python 依次尝试 Noto Sans CJK SC、WenQuanYi、SimHei、微软雅黑、苹方等，都没有则回退英文并不报错。

## 怎样读图

1. 蜂群图：行按平均 |SHAP| 从大到小排；点在 0 右侧表示该样本里此特征把预测推高，颜色红代表特征值高。辐照度那一行「红在右、蓝在左」说明辐照越高出力越大。
2. 依赖图：看 SHAP 随特征值的变化形状（线性、饱和、阶跃），颜色只提示可能的交互，不是因果。
3. 瀑布图：从虚线 `base`（背景样本平均预测）出发，红色条为推高，蓝色为拉低，黑线为该样本的模型预测。
4. SHAP 解释的是**模型**，不是现实世界；特征相关时干预式取值会产生不真实组合，结论要谨慎。

## Example output

`examples/data/synthetic_pv_features.csv`：600 行，列 `irradiance, temp_air, cloud_cover, hour, humidity, wind_speed, y`。`y` 主要由辐照度和温度决定，`humidity` 是没有真实作用的干扰特征，应排在最后。再生成：`python examples/make_data.py`。

```text
model=GradientBoostingRegressor method=exact n_explained=200 n_features=6
base_value=95.211 max_efficiency_err=8.53e-14
top_feature=irradiance
mean_abs_shap: irradiance=37.248,temp_air=1.019,...,humidity=0.056,...
```

（装了 `shap` 时 `method=tree`，数值一致到 1e-6 量级。）

## Limitations & teaching disclaimer

只解释回归树模型的输出，不做分类、多输出或交互值；合成数据上的结论不能直接外推到真实电站。教学辅助用途，结果不作为工程依据或调度依据。MIT License。不要提交学生姓名、学号或未公开的真实数据。
