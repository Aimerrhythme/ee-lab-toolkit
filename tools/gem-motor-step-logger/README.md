# 电机仿真环境阶跃响应与转速控制基线采集 (gem-motor-step-logger)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../../LICENSE)

**Log classical PI speed-control baselines on a linear DC motor: step reference, load disturbance, current, voltage, overshoot and settling time (Python + MATLAB).**

给转速控制实验准备一条可重复的经典基线。思路对应开源 [Gym Electric Motor (GEM)](https://github.com/upb-lea/gym-electric-motor) 里「先用 PI 跑转速阶跃，再拿同一套指标去评强化学习或神经网络控制器」的做法，但本工具**不安装、不调用** GEM，也不依赖 gymnasium。电机用与直流电机实验相同的线性方程，固定步长 RK4 积分，Python 和 MATLAB 使用同一更新顺序：

```text
L di/dt = u - R i - Ke w
J dw/dt = Kt i - B w - T_load
```

转速 PI 在每个积分步开始时计算：

```text
e = w_ref - w
u_unsat = Kp e + Ki ∫e dt
u = sat(u_unsat, -u_max, u_max)
```

电压饱和且误差还在把电压往饱和方向推时，暂停积分，避免抗饱和失效。参考转速和负载转矩由事件表给出，事件之间保持不变。

示例日程（合成，不是实测，也不是 GEM 导出）：

1. 0.05 s，转速参考从 0 阶跃到 100 rad/s
2. 1.20 s，负载转矩从 0 加到 0.20 N·m，参考仍为 100 rad/s
3. 2.10 s，转速参考降到 60 rad/s，负载保持 0.20 N·m

三组 PI 作为对照：`slow_pi`、`baseline_pi`、`aggressive_pi`。

每个日程分段给出：

| 指标 | 定义 |
|------|------|
| `overshoot_pct` | 转速阶跃：越过新参考的峰值 / 阶跃幅值 × 100。负载阶跃和起始段记为 `nan` |
| `rise_time_s` | 转速阶跃从阶跃幅值的 10% 到 90% 的时间 |
| `settling_time_s` | 最后一次离开 ±2% 误差带之后、重新进入误差带的时刻，相对本段起点。转速阶跃的误差带是阶跃幅值的 2%；负载扰动的误差带是 `0.02 * max(|ref|, 1)`。段末仍在带外则记 `nan` |
| `ss_error_rad_s` | 参考减去本段最后 10% 样本的平均转速 |
| `iae_rad` | `∫ |w_ref - w| dt`，梯形积分 |
| `peak_abs_current_a` | 本段电流绝对值的最大值 |
| `peak_dev_rad_s` | 本段 `|w - w_ref|` 的最大值 |

## Dependencies

| Runtime | Requirements |
|---------|----------------|
| Python 3.10+ | `numpy`；出图需 `matplotlib`；测试需 `pytest` |
| MATLAB R2021b+ | 基础 MATLAB，无工具箱。本仓库用 Octave 核对数值 |

不需要 Gym Electric Motor、Simulink 或 Control System Toolbox。

## Quick start

```bash
# 在仓库根目录
python tools/gem-motor-step-logger/examples/run_demo.py
pytest -q tools/gem-motor-step-logger
```

```matlab
cd tools/gem-motor-step-logger/matlab
demo_gem_motor_step_logger
```

Python 把结果写到 `examples/output/gem_motor_step_logger/`，MATLAB 写到 `examples/output/gem_motor_step_logger_matlab/`。`output/` 已加入 gitignore。

在自己的代码里调用：

```python
import sys
sys.path.insert(0, "tools/gem-motor-step-logger/python")
from gem_motor_step_logger import gem_motor_step_logger

res = gem_motor_step_logger(
    "tools/gem-motor-step-logger/examples/data/reference_schedule.csv",
    "tools/gem-motor-step-logger/examples/data/pi_controllers.csv",
    output_dir="out",
)
print(res["metrics"][1]["overshoot_pct"])
```

```matlab
res = gem_motor_step_logger('reference_schedule.csv', 'pi_controllers.csv', 'output_dir', 'out');
```

## Input format

`reference_schedule.csv`：

| Column | Meaning |
|--------|---------|
| `time_s` | 事件时刻 (s)，非递减，第一行不晚于 0 |
| `speed_ref_rad_s` | 该时刻起的转速参考 (rad/s) |
| `load_torque_nm` | 该时刻起的负载转矩 (N·m) |

`pi_controllers.csv`：

| Column | Meaning |
|--------|---------|
| `name` | 控制器名称，写入输出表 |
| `kp` | 比例增益 (V·s/rad) |
| `ki` | 积分增益 (V/rad) |

## Parameters

| 参数 | 默认 | 含义 |
|------|------|------|
| `R`, `L` | 1.0 Ω, 0.005 H | 电枢电阻、电感 |
| `Ke`, `Kt` | 0.1, 0.1 | 反电势常数、转矩常数 |
| `J`, `B` | 0.002, 1e-4 | 转动惯量、粘性摩擦 |
| `u_max` | 24 V | 电枢电压对称限幅 |
| `t_end`, `dt` | 3.0 s, 0.001 s | 仿真时长与积分步长 |

Python 通过 `motor={"R": 1.0, ...}` 覆盖电机参数。MATLAB 用同名 name/value，例如 `'u_max', 24`。

## Output

`step_trajectory.csv`：`controller, t_s, w_ref_rad_s, load_torque_nm, speed_rad_s, current_a, voltage_v, error_rad_s`。

`step_metrics.csv`：每个控制器、每个日程分段一行。

`step_response.png`：上图转速与参考，中图电流，下图电压。

示例默认参数下，100 rad/s 上升段：

| controller | overshoot | rise time | settling time | peak current |
|------------|-----------|-----------|---------------|--------------|
| slow_pi | 0.00% | 0.833 s | 未进入 2% 带 | 4.03 A |
| baseline_pi | 4.47% | 0.215 s | 0.692 s | 11.84 A |
| aggressive_pi | 8.28% | 0.088 s | 0.267 s | 22.32 A |

aggressive_pi 在 0.05 s 附近电压顶到 24 V。2.10 s 的下降阶跃上，它的超调为 20.81%，电流反向到约 −13.7 A。slow_pi 在 3 s 结束时仍有明显转速误差。这组对照用来说明：更快的 PI 会换来更大超调和更大电流，后续若接入学习型控制器，应使用同一日程和同一指标。

Python 与 Octave 9 写出的两个 CSV 逐字节一致。

## Limitations

- 这是 GEM 风格的教学基线，不是 GEM 环境本身，状态、奖励和动作接口都没有复刻。
- 只做了他励直流电机的线性模型，没有永磁同步电机的 dq 轴、逆变器开关或磁饱和。
- 控制器只有 PI，没有微分项、电流内环或转速测量滤波。
- 示例日程和电机参数是教学用合成值，不对应具体电机铭牌。
- MATLAB 数值在 Octave 上核对，未在商业 MATLAB 里实跑。

## 教学声明

教学辅助用途；结果不作为电机控制投运或控制器整定依据。请勿提交学生姓名学号或未公开真实数据。

## License

MIT
