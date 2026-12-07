# PID 阶跃性能指标与优化目标

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**Step-response metrics and a scalar PID objective for grid or Bayesian tuning (Python + MATLAB).**

在 [pid-step-compare](../pid-step-compare/) 的同一套闭环上，把一组 `Kp/Ki/Kd` 收成课堂指标：超调量、10%–90% 上升时间、调节时间、稳态误差，以及 IAE、ISE、ITAE。这些数再收成一个有限标量 `J`，网格搜索、课堂版贝叶斯优化，或 `scipy.optimize` 都可以直接最小化它。默认对象是三个相同惯性环节 `G(s) = 1/(s+1)^3`，示例增益和搜索盒都是合成的，不含装置记录或学生信息。

两侧都用基础运算。Python 依赖 `numpy` 与 `matplotlib`；`scipy` 和第三方包 `bayesian-optimization` 只在可选路径里用到。MATLAB 使用基础语言，不需要 Control System Toolbox 或 Optimization Toolbox。控制器是并联 PID，微分带一阶滤波：

```text
C(s) = Kp + Ki/s + Kd * (kd_n * s) / (s + kd_n)
```

单位负反馈，零初值，固定步长 RK4。`kd_n` 就是 MATLAB `pid` 里的滤波系数 `N`，默认 10。积分指标对 `e(t) = setpoint - y(t)` 做梯形积分。

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`、`matplotlib`（见仓库 `requirements.txt`）。核心不调用 SciPy |
| 可选 Python | `scipy`：把 `objective` 交给 `scipy.optimize.minimize`。`bayesian-optimization`：`backend='bayes_opt'` |
| MATLAB R2021b+ | 基础 MATLAB。`bayes_opt` 后端只有 Python 有 |

## Quick start

在仓库根目录执行。

### Python

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python tools/pid-step-metrics-objective/examples/run_demo.py
```

脚本读取 `examples/data/plant.csv` 和 `examples/data/pid_baseline.csv`，对 ITAE 做网格搜索和内置 GP-EI，把图写到 `examples/output/pid_step_metrics_objective_demo.png`（该目录已 gitignore）。

在自己的脚本里调用：

```python
import sys
sys.path.insert(0, "tools/pid-step-metrics-objective/python")
from pid_step_metrics_objective import (
    bayes_optimize_pid,
    grid_search_pid,
    make_pid_objective,
    pid_step_metrics,
)

objective = make_pid_objective(
    "tools/pid-step-metrics-objective/examples/data/plant.csv",
    criterion="itae",
    t_final=16,
    dt=0.02,
)
print(pid_step_metrics(
    "tools/pid-step-metrics-objective/examples/data/plant.csv",
    "tools/pid-step-metrics-objective/examples/data/pid_baseline.csv",
    t_final=16,
    dt=0.02,
).metrics)
bounds = ((0.4, 2.6), (0.15, 1.5), (0.05, 1.2))
grid = grid_search_pid(objective, bounds=bounds, n_per_axis=(4, 3, 3))
bayes = bayes_optimize_pid(objective, bounds=bounds, n_init=5, n_iter=6, seed=7, n_candidates=5)
print(grid.best_x, grid.best_cost)
print(bayes.best_x, bayes.best_cost)
```

`objective([kp, ki, kd])` 和 `objective(kp, ki, kd)` 都返回一个有限浮点数。已经有一条记录曲线时，用 `step_response_metrics(time, y)` 算同一组指标，不必再仿真。

### MATLAB

```matlab
cd('tools/pid-step-metrics-objective/matlab')
demo_pid_step_metrics_objective
```

或从仓库根目录：

```matlab
addpath('tools/pid-step-metrics-objective/matlab')
demo_pid_step_metrics_objective
```

图写到 `tools/pid-step-metrics-objective/examples/output/pid_step_metrics_objective_demo_matlab.png`。要在 IDE 里留住窗口，把 demo 里的 `'show', false` 改成 `'show', true`。

换一组参数可以直接传结构体：

```matlab
plant = struct('form', 'tf', 'num', 1, 'den', [1 3 3 1]);
objective = make_pid_objective(plant, 'criterion', 'itae', 't_final', 16, 'dt', 0.02);
cost = objective.evaluate([1.2, 0.6, 0.4]);
[cost, sim] = objective.detail([1.2, 0.6, 0.4]);
```

`pid` 也可以是 `1×3` 的 `[kp ki kd]`。

## Parameters

Python 关键字与 MATLAB 名值对使用同一套名字。

`pid_step_metrics` / `pid_step_metrics.m`：

| Name | Default | Description |
|------|---------|-------------|
| `plant` | `1/(s+1)^3` | 结构体 / `dict`，或对象参数 CSV。MATLAB 用 `[]` 表示默认 |
| `pid` | `Kp=1, Ki=0.5, Kd=0.2` | 结构体 / `dict`、`[kp ki kd]`，或 PID CSV 的第一行 |
| `t_final` | `20` | 仿真时长，秒。步数按 `round(t_final/dt)`（半数远离零取整） |
| `dt` | `0.01` | 固定步长，秒。需要盖住对象极点和 `kd_n`，经验上 `dt * 最快速率 < 2` |
| `setpoint` | `1` | 阶跃给定。`t = 0` 起为常数，初值为 0 |
| `kd_n` | `10` | 微分滤波系数 `N` |
| `settle_pct` | `2` | 调节时间带宽，取 `\|y_final\|` 的百分比 |

对象字段与 [pid-step-compare](../pid-step-compare/) 相同：`form` 为 `second_order`、`fopdt` 或 `tf`；`tf` 的 `num`、`den` 高次在前，必须严格真，阶数 1 到 8。`theta` 是输入纯滞后，按 `round(theta/dt)` 个采样保持。

`make_pid_objective`：

| Name | Default | Description |
|------|---------|-------------|
| `criterion` | `itae` | `iae`、`ise`、`itae` 或 `weighted`。只在没给 `weights` 时选择预设 |
| `weights` | 由 criterion 决定 | 替换预设。键：`iae`、`ise`、`itae`、`mp_pct`、`tr`、`ts`、`ess` |
| `t_final` | `20` | 每次评估的仿真时长 |
| `dt` | `0.02` | 每次评估的步长 |
| `setpoint` | `1` | 阶跃给定 |
| `kd_n` | `10` | 微分滤波系数 |
| `settle_pct` | `2` | 调节带宽 |
| `penalty` | `1e6` | 不稳定或出现非有限数时返回的代价 |

`weighted` 的预设是 `J = ITAE + 0.02*Mp% + 0.15*ts + 5*|ess|`。`ess` 项用稳态误差的绝对值。上升时间或调节时间是 NaN 时，该项改用 `t_final`。传入 `weights` 会整表替换预设，没写到的键视为 0。

`grid_search_pid` 的 `bounds` 是 `kp`、`ki`、`kd` 三组 `(low, high)`；MATLAB 写成 `3×2` 矩阵。`n_per_axis` 是一个整数或三个计数。`low == high` 或计数为 1 时，该轴只取这一个端点。循环顺序是 kp、ki、kd，kd 变得最快。

`bayes_optimize_pid` 另有 `n_init`（默认 6）、`n_iter`（默认 8）、`seed`（默认 0）、`xi`（默认 0.01，单位是已观测代价的样本标准差）、`n_candidates`（默认 6，单位立方体上每轴的格点数）和 `backend`。`builtin` 用 Halton 初始设计（`seed` 平移起点）、长度尺度 0.35 的平方指数核，以及期望改进。Python 还可以设 `backend='bayes_opt'` 或 `'auto'`。

## API

`pid_step_metrics` 的结果字段两侧一致。

| Field | Meaning |
|-------|---------|
| `time`, `y`, `u`, `error` | 时间、输出、控制量和 `setpoint - y` |
| `setpoint` | 阶跃给定 |
| `metrics` | 下表这一条记录 |
| `plant` | 规范化后的对象，含实际使用的 `num`、`den` |
| `t_final`, `dt`, `kd_n`, `settle_pct` | 本次仿真用的设置 |

`metrics` 字段：

| Field | Meaning |
|-------|---------|
| `name`, `kp`, `ki`, `kd` | 名字和增益。缺省名字按 P / PI / PD / PID |
| `tr` | 输出从终值的 10% 到 90% 的时间。终值过小或没有跨过这两档时为 NaN |
| `mp_pct` | 超调百分比：`(峰值 - 终值) / \|终值\| * 100`。不超过终值时为 0 |
| `ts` | `\|y - y_final\|` 进入并保持在带宽内的最后一次进入时刻。结束时仍在带外则为 NaN |
| `ess` | `setpoint - y_final` |
| `iae`, `ise`, `itae` | 对 `e = setpoint - y` 的梯形积分：`∫\|e\|`、`∫e²`、`∫t\|e\|`，区间就是记录本身 |
| `y_final` | 最后 5% 采样的平均（至少 5 点） |
| `y_peak`, `peak_time` | 沿终值方向的极值及其时刻 |
| `stable` | 全程有限，且末尾没有相对中点明显甩开 |
| `settled` | `ts` 有限时为真 |

Python 调用目标函数就是 `objective(x)`。MATLAB 是 `objective.evaluate(x)`；`[cost, sim] = objective.detail(x)` 同时给出仿真。Python 的 `detail` 返回 `(cost, result)`。Python 还会把最近一次调用记在 `last_cost` 和 `last_result` 上。

搜索结果两侧都有 `method`、`best_x`（`[kp, ki, kd]`）、`best_cost`、`history_x`、`history_cost`、`best_so_far`、`bounds`、`n_eval`、`seed`、`backend`。`best_so_far` 是代价的前缀最小值。

`format_metrics_table` / `format_metrics_table.m` 打出 demo 那张表。`render_tuning_figure` 画阶跃曲线和「迄今最佳代价」。

## Example output

默认对象 `G(s) = 1/(s+1)^3`，给定为 1，`t_final = 16`，`dt = 0.02`，`criterion = itae`。基线来自 `examples/data/pid_baseline.csv`。搜索盒是 `Kp ∈ [0.4, 2.6]`、`Ki ∈ [0.15, 1.5]`、`Kd ∈ [0.05, 1.2]`，网格 `4×3×3`。贝叶斯用 `seed = 7` 的 5 个 Halton 点再加 6 步期望改进。下面是 Python demo 的数字；MATLAB 用同一组公式，网格最优应落在同一点。

```text
name               kp       ki       kd       tr      Mp%       ts      ess      IAE      ISE     ITAE     cost
baseline        0.600    0.250    0.100    5.984    0.151   12.350    0.015    3.946    2.424   12.512   12.512
grid            1.867    0.825    1.200    1.710    5.466    5.107    0.000    1.442    0.971    1.582    1.582
bayes           2.600    1.163    1.200    1.267   20.949    6.914    0.000    1.593    0.922    2.632    2.632
```

可以顺着这张表讲四件事：

- **baseline**（`Kp=0.6, Ki=0.25, Kd=0.1`）几乎没有超调，但上升要大约 6 s，16 s 记录上的 ITAE 大约 12.5。积分项把静差拉到 0 附近。
- **grid**（36 次评估）把 ITAE 降到大约 1.58，超调大约 5%，调节时间大约 5.1 s。`Kd` 停在搜索盒的上沿 1.2，说明盒子本身也是设计的一部分。
- **bayes**（11 次评估）上升更快，ITAE 大约 2.63，介于基线和网格之间，超调大约 21%。短预算的期望改进不一定胜过一张更密的网格。
- 同一组增益再用加权目标 `J = ITAE + 0.02*Mp% + 0.15*ts + 5*|ess|` 打分，大约是 baseline 14.44、grid 2.46、bayes 4.09。超调惩罚让网格那组更占优。要换目标，改 `criterion='weighted'` 再搜一次即可，不必改仿真。

图有上下两栏，坐标和标题都是英文。上栏是三条输出和给定（点线）；下栏是网格搜索和 Bayesian EI 的迄今最佳代价。`criterion` 为 `itae` 时，代价列等于 ITAE 列。

可选的局部搜索不进 demo。Python 里目标函数可以直接交给 SciPy（仓库依赖里已有）：

```python
from scipy.optimize import minimize
local = minimize(objective, [0.6, 0.25, 0.1], method="L-BFGS-B", bounds=bounds, options={"maxfun": 40})
```

MATLAB 基础安装里的 `fminsearch` 不带边界，把越界点夹回盒子再评估：

```matlab
boxed = @(x) objective.evaluate(min(max(x, bounds(:, 1).'), bounds(:, 2).'));
local = fminsearch(boxed, [0.6, 0.25, 0.1]);
```

装了 `bayesian-optimization` 时，Python 可以再跑 `bayes_optimize_pid(..., backend='bayes_opt')`。没装时 demo 会说明这一点，并仍使用内置 GP-EI。

## Limitations

- 只做单输入单输出、单位负反馈、零初值的一次阶跃。没有饱和，也没有抗积分饱和
- 微分是滤波后的。`kd_n` 越大越接近理想微分，也越要求小步长
- 固定步长 RK4。步长检查看的是开环极点和 `kd_n`，高增益闭环仍可能更刚，需要再把 `dt` 改小
- 传递函数必须严格真，阶数不超过 8
- IAE / ISE / ITAE 只在仿真窗口上积分。`t_final` 太短时，静差、超调和积分都会偏
- 不稳定或记录里出现非有限数时，标量目标返回 `penalty`，不再使用积分值
- 内置贝叶斯优化是教学用的 GP-EI，不是生产级贝叶斯优化。候选点是单位立方体上的规则网格
- 示例搜索盒和预算是选定的教学参数，不是这台对象的全局最优，也不能代替装置上的整定

## FAQ

**和 pid-step-compare 的上升时间、超调、调节时间是同一套定义吗？**  
是。10%–90% 上升时间、相对终值的超调百分比、按 `settle_pct` 的调节时间和 `setpoint - y_final` 与那个工具一致，仿真也是同一套 RK4。本工具多了 IAE、ISE、ITAE 和标量目标。

**为什么不稳定不直接返回很大的 ITAE？**  
发散轨迹的积分取决于你何时截断。固定的 `penalty`（默认 `1e6`）让网格搜索和贝叶斯优化可以继续跑，也不会把一个提前截断的大数当成「还不错」。

**纯 ITAE 为什么会接受大约 20% 的超调？**  
ITAE 只惩罚误差的时间加权绝对值，不单独惩罚超调。误差若能很快回到零，前面的过冲仍然可能划算。要把超调写进目标，用 `criterion='weighted'` 或自己给 `mp_pct` 权重。

**需要 Control System Toolbox 吗？**  
不需要。对象写成可控标准型，和 PID 的积分、滤波状态一起用 RK4 积分。Python 与 MATLAB 使用同一套公式。

**`backend='bayes_opt'` 在 MATLAB 里为什么会报错？**  
那个后端是 Python 包 `bayesian-optimization`。MATLAB 只实现 `builtin`。两边的 Halton 起点、核和期望改进公式是对齐的。

## Teaching disclaimer

教学辅助用途：帮助把阶跃指标收成优化目标并做一次小规模搜索，结果不作为工程整定、投运或考核依据。请勿把学生姓名、学号、成绩或未授权的现场数据放进示例或提交到仓库。
