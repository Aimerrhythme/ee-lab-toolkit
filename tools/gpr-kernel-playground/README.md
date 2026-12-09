# 高斯过程核函数与置信带演示台 (gpr-kernel-playground)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**Switch RBF, periodic and white-noise kernels on a one-dimensional PV toy series and watch the posterior mean, 95% band and log marginal likelihood (Python + MATLAB).**

核函数就是高斯过程的先验：它规定「相距多远的两点还应该像」。本工具在一条合成的两日光伏功率上，用手写的核与 Cholesky 后验（Rasmussen & Williams, *Gaussian Processes for Machine Learning* 算法 2.1，式 2.25–2.26 与 2.30）比较六组先验。训练点是 15 分钟一点的观测；第一日 10:00–14:00 整段被拿掉，当作插值考试。第二日 13:00 附近有一块云，所以「每天重复」这个先验会在缺口里露馅。

示例数据由固定公式和种子生成，不含电站记录或学生信息。重新生成：在 `examples/` 下运行 `python make_data.py`。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | 核心：`numpy`。出图：`matplotlib`。可选对照：`scikit-learn`（`sklearn_posterior`） |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱。95% 分位数用写死的 `Φ^{-1}(0.975)`，不调用 `norminv` |

不估计信号方差，也不调用优化器。长度尺度是输入，方便课堂里来回拨。

## Quick start

在仓库根目录：

```bash
python tools/gpr-kernel-playground/examples/run_demo.py
pytest -q tools/gpr-kernel-playground/tests
```

```matlab
cd('tools/gpr-kernel-playground/matlab')
demo_gpr_kernel_playground
```

两边打印同一张表，把六联图和指标 CSV 写到 `examples/output/`（已 gitignore）。Python 写 `gpr_kernel_playground_demo.png`、`gpr_kernel_metrics.csv`；MATLAB 写 `*_matlab.png`、`*_matlab.csv`。

本机没有 MATLAB。GNU Octave 8.4.0 跑通了 `demo_gpr_kernel_playground`，打印表与 Python 逐字一致，并写出了 MATLAB 侧的图。

在自己的脚本里换一个核：

```python
import sys
sys.path.insert(0, "tools/gpr-kernel-playground/python")
from gpr_kernel_playground import gpr_posterior, preset_kernel

kernel = preset_kernel("rbf", length_scale=3.0, variance=1.0, noise_variance=0.01)
posterior = gpr_posterior(t_train, y_train, t_pred, kernel)
```

`variance` 和 `noise_variance` 都在回归所用的 y 空间里。默认 `normalize_y=True`：先减训练均值、除以总体标准差（`numpy.std`，除以 n，与 scikit-learn 的 `normalize_y` 相同），核的方差就定义在这组标准化目标上。

## 六个先验

信号方差固定为 1（标准化后，先验幅度约等于样本标准差）。除纯白噪声外，每个核再加白噪声方差 0.01。标准化标准差约为 1.288 kW，所以这条白噪声折回原单位大约是 0.129 kW，和生成观测时用的 0.12 kW 同一量级。

| 标签 | 核 | 长度尺度 |
|---|---|---|
| `rbf_l1` | RBF + 白噪声 | 1 h |
| `rbf_l3` | RBF + 白噪声 | 3 h |
| `rbf_l10` | RBF + 白噪声 | 10 h |
| `periodic` | 周期核 + 白噪声 | 周期 24 h，长度尺度 1.2 |
| `local_per` | RBF × 周期核 + 白噪声 | 包络 18 h，周期 24 h，周期长度尺度 1.2 |
| `white` | 只有白噪声 | 方差 1，没有时间相关 |

平方指数（RBF）：`k(d) = σ² exp(-0.5 (d / ℓ)²)`。

周期核（与 scikit-learn `ExpSineSquared` 相同）：`k(d) = σ² exp(-2 sin²(π d / p) / ℓ²)`。

乘积核的对角是 `σ²`，24 小时处的相关被 RBF 包络压低：`exp(-0.5 (24/18)²) ≈ 0.41`，所以它只部分复制前一天，而不是强制两天相同。

白噪声只加在训练 Gram 矩阵的对角线上，也加在预测点的 `k(x*, x*)` 上；交叉协方差 `k(x*, X)` 恒为 0，哪怕测试时刻和某个训练时刻重合。这和 scikit-learn 的 `WhiteKernel` 一致。`std` 因此带噪声地板，`std_latent` 去掉可加白噪声，表示平滑函数本身的不确定度。图上的色带和覆盖率都用 `std`（含白噪声）。

对数边缘似然报告的是原单位 kW 下的值：标准化空间的 LML 再减去 `n log(s_y)`。同一批训练点上这个校正是常数，不改变核之间的排序。`log_marginal_likelihood_normalized` 不含校正，可与 `GaussianProcessRegressor.log_marginal_likelihood_value_` 对照。

## API

Python：

```python
gpr_posterior(t, y, t_pred, kernel, jitter=1e-10, normalize_y=True, z=Z95)
preset_kernel(kind, length_scale=3, variance=1, noise_variance=0.01,
              period=24, periodic_length_scale=1)
kernel_matrix(x1, x2=None, kernel=None)   # x2 省略时返回含白噪声对角的 Gram
run_kernel_comparison(t, y, split)
regression_scores(y_true, mean, lower, upper)
sklearn_posterior(t, y, t_pred, kernel)    # 可选，需要 scikit-learn
```

`kind` 取 `rbf`、`periodic`、`rbf*periodic`、`white`，也接受 `locally_periodic`、`rbf+white` 这些别名。`kernel` 也可以直接传分量字典的列表，字段是 `name`、`length_scale`、`variance`、`period`、`periodic_length_scale`。

MATLAB 同名函数。`gpr_posterior(t, y, tPred, kernel, 'jitter', 1e-10, 'normalize_y', true, 'z', 1.959963984540054)`。`preset_kernel` 用同名的名值对。`kernel_matrix(x1, [], kernel)` 是 Gram；传入 `x2` 则是交叉协方差。

| 参数 | 默认 | 含义 |
|---|---|---|
| `length_scale` | 3 | RBF 或周期核的长度尺度，小时，必须 > 0 |
| `variance` | 1 | 信号方差；`white` 时就是白噪声方差。标准化空间，≥ 0 |
| `noise_variance` | 0.01 | 加在信号核上的白噪声方差。`kind='white'` 时忽略 |
| `period` | 24 | 周期核的周期，小时 |
| `periodic_length_scale` | 1 | 乘积核里周期因子的长度尺度 |
| `jitter` | 1e-10 | 只加在训练对角上，对应 scikit-learn 的 `alpha` |
| `normalize_y` | true | 用训练均值和总体标准差标准化。常数序列的标准差按 1 处理 |
| `z` | 1.959963984540054 | 置信带半宽的标准差倍数 |

`gpr_posterior` 的结果两侧字段一致：`mean`、`std`、`std_latent`、`lower`、`upper`、`log_marginal_likelihood`、`log_marginal_likelihood_normalized`、`y_mean`、`y_std`、`n_var_clipped`。`lower/upper = mean ± z * std`。

`regression_scores` 返回 `rmse`、`mae`、`coverage`（含端点）、`mean_width`、`n`。比较表里的 `cover95` 是测试点落在观测置信带里的比例，`width` 是这些测试点上带的平均宽度，`train_rmse` 是训练位置上后验均值对观测的 RMSE（有噪声时不会是 0）。

以下情况报错（Python `ValueError` / MATLAB `error`）：长度尺度或周期不是正数；方差为负；核矩阵不正定（提示加大白噪声或 jitter）；`t` 与 `y` 长度不同或含非有限数；`split` 不是 `train`/`test`，或只含其中一种。

## 玩具序列

`latent_pv_power`：当地小时落在 [6, 18] 时，`5 * sin(π (hour-6)/12) ^ 1.5` kW，夜间为 0。再乘上一块云 `1 - 0.70 * exp(-0.5 ((t-37)/1.15)²)`，中心在第二日 13:00。观测是潜在功率加 `N(0, 0.12²)` kW，种子 7，不截断，所以夜间可以出现大约零点几 kW 的负值。

`t_hour` 从第一日 0:00 起算，步长 0.25 h，两日共 192 点。`split=test` 的是 `t ∈ [10, 14)`，16 个点；其余 176 个点训练。CSV 列为 `t_hour,power_kw,power_true_kw,split`。噪声只在 Python 里抽一次并写入 CSV；MATLAB 读这份文件，不再另抽，避免两套随机数序列对不上。

## Example output

```text
n_train=176 n_test=16 dt_h=0.25 peak_kw=5.0 noise_kw=0.12 seed=7
gap_h=[10,14) cloud_center_h=37 y_mean=0.8663 y_std=1.2884
label                ls        lml  test_rmse  cover95    width train_rmse
rbf_l1             1.00     17.111     2.1967    0.312    3.260     0.0866
rbf_l3             3.00    -51.475     0.1193    1.000    0.758     0.1585
rbf_l10           10.00  -2112.383     1.8833    0.000    0.524     0.6303
periodic           1.20   -476.251     1.8044    0.000    0.525     0.3148
local_per         18.00   -181.462     0.2683    0.812    0.660     0.2071
white                --   -294.337     3.8282    0.000    5.051     1.2884
probe t=12.00 truth=5.0000 rbf_l1=1.7054 rbf_l3=5.0592 rbf_l10=2.9140 periodic=2.8544 local_per=5.2931 white=0.8663
probe t=37.00 truth=1.4240 rbf_l1=1.4686 rbf_l3=1.9207 rbf_l10=2.5532 periodic=2.4942 local_per=2.1428 white=0.8663
```

`probe` 是后验均值。`t=12` 在缺口正中（晴空峰值，真值 5 kW）；`t=37` 是第二天云的中心，真值约 1.424 kW，而且在训练集里。

可以顺着这张表讲五件事：

- **长度尺度太短（`rbf_l1`）**：训练 RMSE 只有 0.087，边缘似然还是六者里最高的（17.1）。0.25 h 的采样对 1 h 的核来说很密，训练点都被拟合得很好。缺口宽 4 h，等于四个长度尺度，相关已经掉光，正午的均值掉回 1.71，朝先验均值 0.87 靠。色带虽然宽（3.26 kW），中心偏了，16 个测试点只盖住 5 个（31%）。边缘似然看不见你故意挖掉的洞。
- **长度尺度匹配缺口（`rbf_l3`）**：正午均值 5.06，测试 RMSE 0.119，16/16 落在带内，平均带宽 0.76 kW。它是这道插值题上最好的先验，但边缘似然低于 `rbf_l1`。课堂要分清「训练证据」和「你关心的那块区域」。
- **长度尺度太长（`rbf_l10`）**：日夜对比和云都表示不了，数据拟合项把 LML 打到 −2112。后验方差被稠密的训练点压得很窄（测试带宽 0.52），均值又是错的（正午 2.91），覆盖率是 0。这是过分自信的错误先验。
- **周期先验**：第二天正午被云压到约 2.60 kW，周期核把这个形状抄回第一天，缺口中心的均值是 2.85，覆盖率 0。纯白噪声的 LML（−294）还高于它（−476）：一个和数据打架的结构先验，可以输给「没有时间结构」。
- **局部周期（`local_per`）**：18 h 的包络让两天不必完全一样，测试 RMSE 0.268，覆盖 13/16，介于中等 RBF 和纯周期之间。白噪声的均值是一条水平线（训练均值 0.866），`std_latent` 为 0，测试 RMSE 3.83。

图是 3×2。灰线是潜在功率，黑点是训练观测，红点是缺口里的测试点，蓝线是后验均值，蓝色色带是 95% 观测区间，竖虚线是两日分界。坐标和标题是英文。

装了 scikit-learn 时，`sklearn_posterior` 对这六个核的均值、含噪声标准差和标准化 LML 与手写实现一致（测试里绝对误差分别到 1e-8 和 1e-6）。

## Limitations & teaching disclaimer

只做一维、常数均值、固定信号方差的回归，不优化超参数，也不外推成电站功率预测。输入大约两百点以内；核矩阵是 O(n³)。白噪声的交叉协方差在新点上为 0。观测噪声按高斯生成且不截断，夜间的小负值是测量噪声，不是物理出力。教学辅助用途，结果不作为预测或调度依据。MIT License。不要提交学生姓名、学号或未公开的真实功率数据。

参考：[scikit-learn Gaussian processes](https://scikit-learn.org/stable/modules/gaussian_process.html) · [Gaussian Processes for Machine Learning](https://gaussianprocess.org/gpml/)
