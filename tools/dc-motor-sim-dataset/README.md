# 直流电机阶跃仿真数据生成器 (dc-motor-sim-dataset)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)

**Generate noisy DC motor step-response datasets (current and speed) from the armature-circuit and mechanical equations, as CSV for system-identification labs (Python + MATLAB).**

按电枢回路与机械方程生成直流电机阶跃实验数据：电压在 `t_step` 阶跃，可选在 `t_load` 加负载转矩阶跃；输出干净的电流/转速和叠加高斯测量噪声后的"实测"列。CSV 可直接交给最小二乘或 SINDy 类辨识实验（如 [PySINDy](https://github.com/dynamicslab/pysindy)，思路参见 [arXiv:2111.08481](https://arxiv.org/abs/2111.08481)），同时复习电机方程。本工具**不联网、不依赖 PySINDy**，数据全是合成的。

```text
L di/dt = v - R i - Ke w
J dw/dt = Kt i - B w - T_load
```

积分用固定步长 RK4，每个采样周期内 `substeps` 步，电压和负载转矩在采样周期内保持不变（零阶保持），不依赖 ODE 求解器或工具箱。

## Dependencies

- Python 3.10+：`numpy`、`matplotlib`（测试另需 `pytest`）
- MATLAB R2021b+：只用基础函数，无需工具箱

## Quick start

```bash
# Python
python examples/run_demo.py
pytest tests
```

```matlab
% MATLAB (from the matlab/ folder)
demo_dc_motor_sim_dataset
```

两边打印相同的摘要行（`n_samples=1501`、`i_peak_clean`、`w_final_clean`、`w_ss_noload_theory`），输出写入 `examples/output/`（已 gitignore）。`examples/data/dc_motor_step_sample.csv` 是 200 Hz 的小样例（由 `examples/make_data.py` 生成）。

## Output format

`t,v,tload,i_clean,w_clean,i_meas,w_meas`：时间 s、电压 V、负载转矩 N·m、电流 A、转速 rad/s。`*_clean` 是无噪声解，`*_meas` 是加噪后的测量值。

## API

`dc_motor_sim_dataset(output_csv=None, output_png=None, show=False, **params)`

MATLAB：`dc_motor_sim_dataset('R', 1, ..., 'output_csv', '', 'output_png', '', 'show', false)`

| 参数 | 默认 | 含义 |
|---|---|---|
| `R`, `L` | 1.0 Ω, 0.005 H | 电枢电阻、电感 |
| `Ke`, `Kt` | 0.1, 0.1 | 反电势常数 (V·s/rad)、转矩常数 (N·m/A) |
| `J`, `B` | 0.002, 1e-4 | 转动惯量 (kg·m²)、粘性摩擦 (N·m·s/rad) |
| `v_step`, `t_step` | 24 V, 0.1 s | 电压阶跃幅值与时刻 |
| `load_torque`, `t_load` | 0, 0.8 s | 负载转矩阶跃幅值与时刻 |
| `t_end`, `fs` | 1.5 s, 1000 Hz | 总时长与采样率（样本数 `round(t_end*fs)+1`） |
| `noise_i`, `noise_w` | 0, 0 | 电流 (A)、转速 (rad/s) 测量噪声标准差 |
| `seed` | 0 | 随机种子 |
| `substeps` | 10 | 每个采样周期的 RK4 步数 |

返回：`t`、`v`、`tload`、`i_clean`、`w_clean`、`i_meas`、`w_meas`、`n_samples`、`i_peak_clean`、`w_final_clean`、`w_ss_noload_theory`、`params`。

空载稳态转速理论值：`w_ss = Kt*v / (R*B + Ke*Kt)`。

## Example output

示例默认参数下机械时间常数约 `R*J/(Ke*Kt)=0.2 s`，起动电流峰值约 22 A；图上为转速、下为电流，灰色是加噪测量，彩色是干净解，0.8 s 处的负载阶跃使转速下降。

## Limitations

- 两种语言的**干净列**一致（到舍入），但**噪声序列不同**（各自的随机数发生器），所以测量列逐点不同
- 噪声只有独立高斯白噪声，没有量化、偏置、传感器延迟或电枢饱和/电刷压降
- 模型是线性的，参数是教学用的，不对应任何真实电机铭牌
- MATLAB 版未在 MATLAB 环境实跑，仅按与 Python 相同语义人工核对

## FAQ

**采样率太低会怎样？** 积分内部有 `substeps` 细分，所以仿真本身稳定；但电气时间常数 `L/R=5 ms` 在低于约 400 Hz 时会被采样漏掉，辨识时要留意。

**怎么做辨识实验？** 对 `i_meas`、`w_meas` 做差分或积分后用最小二乘拟合 `R, L, Ke, J, B`，再和这里已知的真值比较。

## Teaching disclaimer

教学辅助用途（MIT / 教学免责）：帮助理解电机方程与"仿真数据—辨识"实验流程，结果不作为设计、选型或成绩评定依据。请勿把学生姓名、学号、成绩或未公开的真实测量数据放进示例或提交到仓库。本工具随仓库以 MIT 许可证发布，见根目录 [LICENSE](../../LICENSE)。
