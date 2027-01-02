# EE Lab Toolkit

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MATLAB R2021b+](https://img.shields.io/badge/MATLAB-R2021b+-orange.svg)](https://www.mathworks.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![Python CI](https://github.com/Aimerrhythme/ee-lab-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/Aimerrhythme/ee-lab-toolkit/actions/workflows/ci.yml)

**[English quick start](README.en.md)** · [本地运行](#quick-start) · [工具目录](#tool-index) · [实验数据来源](labs/data/README.md)

## 三个可以直接运行的实验

**Try now** to explore the data in your browser without signing in. Download the notebook with your settings, or run the original in Colab.

选「免登录」直接调参、看图并下载对应的 Notebook。选 Colab 后点击「运行时 → 全部运行」可执行原版 Python，首次使用可能需要登录。

| 实验 / Lab | 课堂问题 | 在线运行 | 预览与代码 |
| --- | --- | --- | --- |
| 01 · Harmonics | 去掉五次谐波后，还剩多少电流畸变？ | [免登录](https://aimerrhythme.github.io/Yiding.github.io/labs/?lang=zh#harmonics) · [Colab](https://colab.research.google.com/github/Aimerrhythme/ee-lab-toolkit/blob/main/notebooks/01-harmonics.ipynb) | [Notebook](notebooks/01-harmonics.ipynb) · [工具](tools/fft-thd/) |
| 02 · Solar PV | 多云与晴天的发电量相差多少？ | [免登录](https://aimerrhythme.github.io/Yiding.github.io/labs/?lang=zh#solar) · [Colab](https://colab.research.google.com/github/Aimerrhythme/ee-lab-toolkit/blob/main/notebooks/02-solar.ipynb) | [Notebook](notebooks/02-solar.ipynb) · [工具](tools/pv-daily-features/) |
| 03 · Load fitting | 神经网络能否更准确地拟合晚高峰？ | [免登录](https://aimerrhythme.github.io/Yiding.github.io/labs/?lang=zh#load) · [Colab](https://colab.research.google.com/github/Aimerrhythme/ee-lab-toolkit/blob/main/notebooks/03-load-fit.ipynb) | [Notebook](notebooks/03-load-fit.ipynb) · [工具](tools/load-curve-dnn-fit/) |

[![谐波分析运行结果，合成样本的 THD 为 24.72%，五次谐波最突出](docs/results/harmonics.png)](notebooks/01-harmonics.ipynb)

*50 Hz 合成电流，统计第 2 至 7 次谐波。* [查看光伏结果](docs/results/solar.png) · [查看负荷拟合结果](docs/results/load-fit.png) · [延伸到 LC 滤波器仿真](https://github.com/Aimerrhythme/ee-sim-case-cards/tree/main/cases/lc-harmonic-filter)

## About

面向电气工程教学与实验的 **Matlab + Python 双版本**小工具集：负荷处理、PID 演示、标幺换算、波形分析等。每个工具目录结构统一，课堂可直接跑示例。

> 教学辅助用途；结果不作为工程投运依据。请勿提交学生隐私或未授权数据。

## Features

- **Dual runtime** — 同一功能同时提供 `matlab/` 与 `python/` 实现，输入输出约定尽量一致
- **One tool, one folder** — `tools/<slug>/` 自带 README、示例与最小测试
- **Classroom-ready** — 示例数据与一键出图，降低机房环境摩擦
- **Daily growth** — 工作日自动从主题队列选题并新增工具（见 `themes.md`）

## Repository layout

```text
ee-lab-toolkit/
├── README.md
├── LICENSE
├── CHANGELOG.md
├── CONTRIBUTING.md
├── themes.md                 # 待做 / 已做工具主题队列
├── pyproject.toml            # Python 项目元数据
├── requirements.txt
├── docs/
│   ├── getting-started.md
│   └── tool-convention.md    # 单工具目录约定（高星仓风格）
├── tools/
│   └── <slug>/
│       ├── README.md
│       ├── python/
│       ├── matlab/
│       ├── examples/
│       └── tests/
└── .github/
    └── workflows/ci.yml      # Python 语法/测试冒烟
```

## Quick start

### Python

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python labs/run_labs.py                       # 三个实验，出图到 labs/output/
python tools/fft-thd/examples/run_demo.py    # 单个工具示例
```

### MATLAB

在仓库根目录执行 `addpath('labs'); run_labs` 运行三个实验。单独运行一个工具时，可按以下步骤操作。

1. 进入 `tools/<slug>/matlab` 目录
2. 运行对应 `demo_*.m`（见各工具 README）

### 与原始数据仓库联动

教材配套数据来自 [ee-open-data-samples](https://github.com/Aimerrhythme/ee-open-data-samples)。默认读取仓库内的合成数据副本。若两个仓库位于同一父目录，可直接读取数据仓库，无需手工处理时间戳或重命名列。

```bash
python labs/run_labs.py --data ../ee-open-data-samples/datasets
```

```matlab
addpath('labs')
run_labs('../ee-open-data-samples/datasets')
```

三组实验的参数、实测结果和延伸问题见 [English walkthrough](README.en.md)。负荷实验评估样本内拟合，预测能力需要使用未参与训练的时段另行检验。

## Tool index

| Slug | Status | Summary |
|------|--------|---------|
| [load-csv-plot](./tools/load-csv-plot/) | done | 负荷 CSV 清洗与标准出图：时间解析、缺失填补、尖峰标记、可选日均，并保存标准曲线 |
| [pid-step-compare](./tools/pid-step-compare/) | done | PID 阶跃响应参数对比沙盒：叠加多组 Kp/Ki/Kd 阶跃曲线，并计算上升时间、超调、调节时间与稳态误差 (PID step-response sandbox) |
| [pu-convert](./tools/pu-convert/) | done | 有名值与标幺值互算：由 S_base、V_base 求 I_base、Z_base，并在 V/I/S/P/Q/Z/R/X 与 pu 之间换算，含双绕组阻抗归算 (SI and per-unit conversion) |
| [fft-thd](./tools/fft-thd/) | done | 波形傅里叶与 THD 速算：单边幅度谱、基波检测、各次谐波幅值/百分比与 THD；非整周期用窗函数和最小二乘拟合 (FFT spectrum and THD) |
| [pwm-waveform](./tools/pwm-waveform/) | done | PWM 调制波形生成与演示：正弦-三角载波的单极性/双极性 SPWM，门极与桥口电压，并核对线性区基波峰值和 THD (sine-triangle PWM waveforms) |
| [motor-torque-speed](./tools/motor-torque-speed/) | done | 感应/直流电机转矩-转速曲线：由三相感应电机每相等效电路扫转差，给出起动转矩、最大转矩及临界转差和额定点，并对比直流他励/并励/串励及电压、转子电阻、磁场变化 (induction and DC torque-speed curves) |
| [pv-daily-features](./tools/pv-daily-features/) | done | 光伏日出力特征提取：按日给出峰值功率与时刻、发电量与容量因子、开机窗口、步长/窗口爬坡和波动指数 (PV daily peak, ramp, and variability) |
| [load-kmeans](./tools/load-kmeans/) | done | 典型日负荷曲线聚类：按日峰值归一化后做 k-means，给出每日簇标签、典型日质心、簇内平方和与轮廓系数 (k-means on peak-normalized daily load profiles) |
| [voltage-drop](./tools/voltage-drop/) | done | 线路压降估算小工具：用教材近似公式由线路 R/X 与负荷 P/Q 或 I/pf 估算三相或单相压降和百分数，并可沿放射状馈线逐段累加母线电压 (approximate feeder voltage drop) |
| [short-circuit-mva](./tools/short-circuit-mva/) | done | 短路容量/阻抗速算：由短路容量、短路电流或阻抗互算，并用容量法把电源、变压器和线路按串联倒数、并联相加折成三相短路电流，同时给出 X/R 相量校核 (short-circuit MVA and impedance) |
| [bode-demo](./tools/bode-demo/) | done | 简单传递函数 Bode 图演示：由分子/分母系数在对数频率网格上计算幅值 (dB) 与相位 (deg)，并给出增益/相位裕度及穿越频率；示例含一阶、二阶阻尼扫描和 PID 回路 (Bode plot, margins, and crossover frequencies) |
| [simulink-param-export](./tools/simulink-param-export/) | done | 参数表 CSV 导出约定与示例脚本：用 name/value/unit/description 等列读写块、模型和工作区参数，检查类型与范围并做 CSV 往返；核心不依赖 Simulink (parameter-table CSV round trip) |
| [pp-fault-synth-export](./tools/pp-fault-synth-export/) | done | pandapower 短路样本合成与标签导出：在放射状馈线上按母线、故障类型和过渡电阻批量计算相电压与相电流，导出保护术语标签 CSV；可选用 pandapower 的 CIGRE-MV，列与简化模型相同 (short-circuit sample synthesis and protection labels) |
| [load-curve-dnn-fit](./tools/load-curve-dnn-fit/) | done | 典型日负荷曲线 DNN 拟合小工具：峰值或最小-最大归一化后，用可调次数的多项式和一层 tanh 的浅层 MLP 拟合负荷对时刻的函数，并比较 RMSE、MAE 与最大绝对误差 (polynomial and shallow DNN fit of a daily load curve) |
| [dga-ratio-vs-rf](./tools/dga-ratio-vs-rf/) | done | 三比值与随机森林 DGA 对照台：同一批合成油色谱样本并行跑简化 IEC 60599 三比值规则和手写随机森林多分类，输出测试集混淆矩阵与气体特征重要度 (IEC three-ratio rule vs random forest on DGA) |
| [pmu-iforest-demo](./tools/pmu-iforest-demo/) | done | 同步相量毛刺 Isolation Forest 演示：合成 30 帧/秒 PMU 流，手写 Isolation Forest 按帧间变化和频率偏差打分，输出异常时标与三联图 (Isolation Forest on PMU glitches) |
| [evcs-load-window](./tools/evcs-load-window/) | done | 充电桩负荷清洗与特征窗切分：清洗充电会话记录，按重叠时间折算成固定步长站级功率，再切成输入窗 X 与预测窗 y 导出 CSV (EV charging sessions to forecasting windows) |
| [bess-tou-qlearn-toy](./tools/bess-tou-qlearn-toy/) | done | 分时电价储能 Q-learning 玩具环境：在小时×SOC 网格上做表格 Q-learning，与阈值贪心策略比较一日电费并导出调度表 (tabular Q-learning for battery TOU arbitrage) |
| [grid-to-graph-export](./tools/grid-to-graph-export/) | done | pandapower 电网拓扑转图结构导出：把母线、线路和变压器写成 0 起始的节点/有向边特征、二进制邻接矩阵和导纳矩阵 G/B；课堂默认走同一份合成 4 母线 CSV，Python 可选 pandapower 算例 (grid topology to graph and Ybus CSV) |
| [meter-weekly-heatmap](./tools/meter-weekly-heatmap/) | done | 电表日用电周矩阵热图与缺失处理：缺失（空/NaN/负数）标记，仅对中间短缺口线性插值，按户 min-max 后折成「周×星期」矩阵并出热图 (smart-meter weekly heatmap with gap handling) |
| [el-image-loader-aug](./tools/el-image-loader-aug/) | done | 光伏 EL 图像读取、划分与增强：按 elpv 风格标签 CSV 读入灰度图，按类别确定性分层划分 train/val/test，仅对 train 做翻转/旋转增强并出清单与样例拼图 (EL image loader, stratified split and flip/rotate augmentation) |
| [wind-curve-binning-filter](./tools/wind-curve-binning-filter/) | done | 风速—功率分箱曲线与离群点过滤：按风速分箱求中位数与四分位距，标记负功率、停机、限电和围栏离群点，输出清洗前后散点与三次方铭牌曲线 (binned wind-power curve with IQR fences) |
| [epf-naive-baselines](./tools/epf-naive-baselines/) | done | 日前电价朴素基线评估：对逐小时电价实现「昨日同时刻」「上周同日」两种预测，在同一批评估日上输出 MAE/sMAPE/RMSE 表与分时 MAE 图 (naive day-ahead price baselines) |
| [epf-lear-feature-builder](./tools/epf-lear-feature-builder/) | done | 日前电价 LEAR 特征矩阵构造器：把逐小时电价/负荷预测整理成按日一行的特征矩阵（D-1/2/3/7 滞后价格 + 负荷 + 星期哑变量） (LEAR input feature matrix builder) |
| [bearing-envelope-spectrum](./tools/bearing-envelope-spectrum/) | done | 电机轴承振动包络谱与特征提取：带通、希尔伯特包络和 Hann 窗幅值谱，按转速与轴承几何算 BPFO/BPFI 并标注，导出时域与包络域特征及信噪比 (bearing envelope spectrum with fault-frequency markers) |
| [theft-imbalance-metrics](./tools/theft-imbalance-metrics/) | done | 窃电检测不平衡分类评估台：对带标签的检测分数在固定阈值与最佳 F1 阈值两个工作点输出混淆矩阵、精确率/召回率/F1、ROC-AUC 与 AP，并对比"全判正常"基线 (imbalanced-classification bench for theft detection) |
| [insulator-yolo-label-convert](./tools/insulator-yolo-label-convert/) | done | 绝缘子巡检图 VOC→YOLO 标注转换与框可视化：裁剪越界框、跳过退化框，按排序位置确定性 7:2:1 划分，输出 classes.txt/data.yaml，并把写出的标签画回图上核对 (VOC to YOLO labels with split and overlay check) |
| [pv-clearsky-index](./tools/pv-clearsky-index/) | done | 光伏晴空指数计算与晴/多云/阴天划分：Haurwitz 晴空模型算理论辐照，与实测相除得日 kt，按阈值分晴/多云/阴并出图 (clear-sky index and sky-type classification) |
| [battery-capacity-fade-extract](./tools/battery-capacity-fade-extract/) | done | 锂电循环数据容量衰减曲线提取：逐圈积分放电容量、换算 SOH、提取前 100 圈统计特征 (capacity fade and SOH extraction) |
| [nilm-window-prep](./tools/nilm-window-prep/) | done | 非侵入式负荷分解数据对齐与滑窗切分：总表与分项功率按时间戳分箱对齐、补短缺口，并切出「总功率窗→中点电器功率」样本对 (aggregate/appliance alignment and seq2point windowing for NILM) |
| [ett-window-loader](./tools/ett-window-loader/) | done | ETT 变压器油温数据加载与滑窗切分：读取 ETTh1/ETTm1 格式 CSV，按时间划分训练/验证/测试，只用训练段均值与标准差标准化，窗口不跨分段，附油温—负荷对照图与无泄露测试 (ETT loader with train-only scaling and leak-free sliding windows) |
| [soc-coulomb-baseline](./tools/soc-coulomb-baseline/) | done | 库仑计数 SOC 基线与误差注入演示：对电池电流做梯形安时积分得到 SOC，人为注入初值偏差与电流偏置并画出误差漂移，输出与理论漂移对照 (coulomb-counting SOC baseline with error injection) |
| [cwru-segment-loader](./tools/cwru-segment-loader/) | done | CWRU 轴承数据读取、分段与标签整理：读取 CWRU 风格 .mat 振动文件，按固定点数切段（可重叠），由 manifest 整理故障类型/直径/载荷标签表，并按文件、分类别分层做 train/val/test 划分以避免重叠片段泄露 (CWRU-style segmenting, label table and leak-free file-level split) |
| [pinball-coverage-eval](./tools/pinball-coverage-eval/) | done | 概率预测评估台：对多分位预测输出各分位 Pinball Loss、观测频率与校准误差、最外侧区间覆盖率与平均宽度、分位交叉比例，并画区间图和可靠性图 (pinball loss, interval coverage and reliability for quantile forecasts) |
| [pd-signal-features](./tools/pd-signal-features/) | done | 局放高频信号去噪与峰值特征提取：对含工频、噪声和局放样脉冲的合成电压信号做 FFT 高通和 Haar 小波软阈值去噪，统计脉冲数、幅值、极性、宽度与工频相位分布，导出特征表并画去噪前后对比图 (PD signal denoising and pulse features) |
| [dc-motor-sim-dataset](./tools/dc-motor-sim-dataset/) | done | 直流电机阶跃仿真数据生成器（带噪声）：按电枢回路与机械方程用 RK4 生成电压阶跃（可加负载转矩阶跃）下的电流/转速，叠加可调高斯测量噪声并导出 CSV，供最小二乘/SINDy 辨识实验使用 (noisy DC motor step-response dataset for system identification) |
| [load-lag-calendar-features](./tools/load-lag-calendar-features/) | done | 负荷时序滞后与日历特征构造器：由逐小时负荷生成 t-1/t-24/t-168 滞后、只含过去的滑动均值，以及小时/星期/月份/周末/节假日/调休和正余弦编码，丢掉预热行以免插补泄露，导出训练矩阵 (hourly load lags, trailing means, and calendar encodings) |
| [shap-plot-helper](./tools/shap-plot-helper/) | done | 树模型 SHAP 解释出图小工具：对训练好的树回归模型计算干预式 Shapley 值（自带精确/排列采样算法，装了 shap 则可用 TreeExplainer），输出统一中文标注的蜂群图、依赖图和单样本瀑布图 (Shapley explanation plots for tree models) |
| [pid-step-metrics-objective](./tools/pid-step-metrics-objective/) | done | PID 阶跃性能指标与优化目标：在与 pid-step-compare 相同的滤波 PID 闭环上计算超调、上升/调节时间、稳态误差和 IAE/ISE/ITAE，并收成可交给网格搜索或贝叶斯优化的标量目标 (step metrics and a scalar ITAE objective) |
| [ashrae-meter-weather-loader](./tools/ashrae-meter-weather-loader/) | done | ASHRAE 建筑电表与天气数据加载合并脚本：按 building_id 合并建筑元数据，把天气 UTC 时间戳按站点偏移平移到本地时间后与电表行连接，短缺口线性插值、长缺口用站点中位数并加缺失标志，加 log1p 目标，并给出内存压缩估计 (ASHRAE meter/building/weather merge with timezone alignment and gap filling) |
| [gpr-kernel-playground](./tools/gpr-kernel-playground/) | done | 高斯过程核函数与置信带演示台：在合成两日光伏功率上切换 RBF、周期核、白噪声和局部周期核，用手写 Cholesky 后验比较均值、95% 置信带、对数边缘似然、测试 RMSE 与覆盖率 (GP kernel playground: mean, 95% band and marginal likelihood) |
| [pvlib-poa-baseline](./tools/pvlib-poa-baseline/) | done | 光伏倾斜面辐照与理论出力基线：由经纬度和当地钟点算太阳位置，用 Ineichen 晴空模型得到 GHI/DNI/DHI，再按 Hay–Davies 或各向同性模型分解倾斜面直射/散射/地面反射，并用 PVWatts 直流公式给出理论出力；不装 pvlib 也能跑 (clear-sky POA irradiance and a PVWatts DC baseline) |
| [mcsa-sideband-spectrum](./tools/mcsa-sideband-spectrum/) | done | 定子电流频谱与断条边频标注工具：读取含健康与断条两路定子电流的合成 CSV，由转速估算转差率 s，加窗 FFT 得到相对基波的 dB 谱，在 (1±2ks)f 附近标注边频，输出健康与断条频谱对比图和边频幅值表，作为断条分类实验的特征来源 (MCSA stator-current spectrum with broken-rotor-bar sideband markers) |
| [tsa-feature-table-baseline](./tools/tsa-feature-table-baseline/) | done | 暂态稳定特征表加载与基线分类评估：读取每行一次故障仿真的合成特征表，统计稳定/失稳比例，做确定性分层划分与训练集标准化，跑多数类、加权逻辑回归和 CART 决策树基线，输出混淆矩阵、漏判率（失稳判成稳定）、误报率与逻辑回归阈值扫描，强调漏判代价 (TSA feature table baselines with confusion matrices and miss counts) |
| [arc-event-window-labeler](./tools/arc-event-window-labeler/) | done | 电弧事件标注解析与波形切窗：解析 IAED 风格的 start/load/arc/extinction/end（及两段燃弧的格式 2）时间戳，把合成电压电流按固定窗切开并标成正常/燃弧，导出残差等特征，并画燃弧前后波形对比 (IAED-style event stamps, fixed windows, normal/arcing labels) |
| [steel-power-factor-eda](./tools/steel-power-factor-eda/) | done | 工业负荷功率因数与负荷类型探索分析：按负荷类型×工作日/周末统计样本量与功率因数分位数，重算并核对功率因数，画有功—无功散点与功率因数箱线图 (steel-plant style load type and power-factor EDA) |
| [scada-normal-behavior-residual](./tools/scada-normal-behavior-residual/) | done | SCADA 正常行为模型残差与异常评分台：只用正常训练段拟合岭回归，计算残差并平滑，按训练残差阈值与连续点数生成告警，与事件标注窗口对照输出检出、延迟与误告警指标 (CARE-style SCADA normal-behavior residual and anomaly scoring) |
| [pv-dust-image-grid-split](./tools/pv-dust-image-grid-split/) | done | 光伏积灰图像样例拼图与数据集划分：读取按类别子目录存放的光伏组件图像，统计各类数量与亮度/对比度/尺寸，生成带类别标注的样例拼图，按类别做固定种子的分层训练/验证/测试划分并导出划分清单 CSV (PV dust image class counts, labelled sample grid and seeded stratified split) |
| [pv-ir-metadata-explorer](./tools/pv-ir-metadata-explorer/) | done | 光伏红外图像元数据统计与类别拼图工具：读取 InfraredSolarModules 风格的 module_metadata.json，统计 12 类故障的样本数与占比，计算不平衡比（最多类/最少类），画按样本数排序的类别分布柱状图，按固定种子从每类抽取红外缩略图拼成带类别名与样本数的类别对照板 (PV infrared metadata class counts, imbalance ratio and seeded class comparison board) |
| [pmsm-temp-feature-lag](./tools/pmsm-temp-feature-lag/) | done | PMSM 台架温度数据滑窗与滞后特征构建：按连续工况段 profile_id 计算电流平方热效应、尾随滑动均值与滞后特征，丢掉段首历史不足的样本，并按整段工况划分训练/测试，输出特征表、与永磁体温度的相关系数和相关性图 (PMSM bench temperature lag and sliding-window features, split by profile) |
| [magnet-steinmetz-baseline](./tools/magnet-steinmetz-baseline/) | done | 磁芯损耗 Steinmetz 公式拟合与误差对照工具：读取频率、磁通密度峰值与损耗密度 CSV，在对数坐标下用最小二乘拟合 P_v = k·f^α·B^β 的 k、α、β，输出相对误差、MAPE、对数域 R² 与逐频率误差，画按频率分组的双对数拟合图和相对误差分布图，作为神经网络损耗预测的物理基线 (Steinmetz core-loss fit by log-domain least squares with relative-error analysis) |
| [citylearn-rbc-kpi-eval](./tools/citylearn-rbc-kpi-eval/) | done | CityLearn 峰谷电价规则控制与 KPI 评估脚本：在合成的 CityLearn 风格多建筑逐时数据上，为每栋建筑的电池运行谷价均摊充电、峰价均摊放电（不反送）、平时段光伏富余充电的规则控制器，与无电池基线比较小区峰值净负荷、日峰值平均、爬坡量、负荷率、电费和碳排放等 KPI，输出时序与 KPI 对照 CSV 和净负荷/SOC/电价三联图，作为强化学习策略的可比基线 (CityLearn-style TOU rule-based battery control and demand-response KPI evaluation) |
| [battery-dqv-feature-extract](./tools/battery-dqv-feature-extract/) | done | 锂电池前 100 周 ΔQ(V) 曲线与方差特征提取器：把每只电池第 10 周与第 100 周的放电容量曲线插值到统一电压网格，计算 ΔQ(V) = Q100(V) − Q10(V) 及其方差、最小值、均值、偏度与峰度，并画按寿命着色的 ΔQ(V) 曲线和特征对循环寿命的对数散点与线性拟合，复现早期寿命预测的第一步 (early-cycle ΔQ(V) curves and variance features for lithium-ion cycle life) |
| [lv-voltage-corr-phase-cluster](./tools/lv-voltage-corr-phase-cluster/) | done | 智能电表电压相关性矩阵与相位聚类演示：读取低压台区用户电压宽表，对一阶差分序列计算皮尔逊相关矩阵，以 1−r 为距离做平均连接层次聚类分成 A/B/C 三相，结合档案相位表枚举簇到相别的最优一一映射，输出相序识别准确率与误判用户列表，并画按簇着色的电压曲线、相关性热力图和簇内平均相关柱状图 (smart-meter voltage correlation matrix and phase clustering) |
| [skippd-sky-cloud-ratio](./tools/skippd-sky-cloud-ratio/) | done | 天空图像云量红蓝比与光伏爬坡特征提取：读取天空图像清单与同时刻光伏功率，按像素红蓝比 RBR = R/max(B,1) 判定云像素并排除饱和太阳圆盘，得到瞬时云量占比，再计算 5/15 分钟向前爬坡率，输出云量与功率、云量与爬坡、5 分钟云量变化与 15 分钟爬坡的相关，并画天空样例、双轴曲线和散点 (sky-image red-blue ratio cloud fraction and PV ramp features) |
| [gem-motor-step-logger](./tools/gem-motor-step-logger/) | done | 电机仿真环境阶跃响应与转速控制基线采集：在线性直流电机上跑三组 PI 转速环，按共享日程做 100 rad/s 上升阶跃、负载扰动和 60 rad/s 下降阶跃，记录电流、转速与电压，并按分段给出超调、上升时间、调节时间、稳态误差和 IAE，作为后续学习型控制器的对照基线 (PI speed-step baselines on a DC motor) |
| [opsd-duck-curve-ramp](./tools/opsd-duck-curve-ramp/) | done | 区域电网净负荷「鸭子曲线」与爬坡率统计工具：读取 OPSD 风格的逐时负荷、光伏、风电 CSV，计算净负荷 = 负荷 − 光伏 − 风电，按冬春夏秋求 24 小时平均净负荷曲线，并逐日统计午间谷值、傍晚峰值、鸭肚落差和傍晚窗口内 1 h / 3 h 最大爬坡，输出逐日与季节汇总 CSV 和曲线/爬坡图，帮学生在负荷预测前看懂高比例风光下的调峰压力 (seasonal net-load duck curves and evening ramp statistics) |

更多主题见 [`themes.md`](./themes.md)。完成后继续追加本表。

## Design principles

1. **Small & focused** — 一个工具只做一件课堂用得到的事  
2. **Parity** — Python / Matlab 同输入字段、同主要输出图/表含义  
3. **Reproducible** — 示例数据进仓；随机种子固定  
4. **Documented** — 每个工具 README 含：用途、依赖、运行、参数、截图位、常见问题  

## Automation

工作日定时：读取 `themes.md` 第一条 `todo` → 按 `docs/tool-convention.md` 生成双版本工具 → 更新索引与 changelog → 推送到本仓库 → 在对话中通知。

## License

MIT — 见 [LICENSE](./LICENSE)。
