# Tool theme queue

Status: `todo` → `doing` → `done`

Format: `- [status] slug | Chinese title | keywords`

## Seed themes (classroom EE lab)

- [done] load-csv-plot | 负荷 CSV 清洗与标准出图 | load, csv, plot, pandas, matlab
- [done] pid-step-compare | PID 阶跃响应参数对比沙盒 | pid, step, control
- [done] pu-convert | 有名值与标幺值互算 | per-unit, transformer, base
- [done] fft-thd | 波形傅里叶与 THD 速算 | fft, thd, harmonics
- [done] pwm-waveform | PWM 调制波形生成与演示 | pwm, carrier, modulation
- [done] motor-torque-speed | 感应/直流电机转矩-转速曲线 | motor, torque, speed
- [done] pv-daily-features | 光伏日出力特征提取 | pv, ramp, peak
- [done] load-kmeans | 典型日负荷曲线聚类 | kmeans, load-profile
- [done] voltage-drop | 线路压降估算小工具 | voltage-drop, feeder
- [done] short-circuit-mva | 短路容量/阻抗速算 | short-circuit, mva
- [done] bode-demo | 简单传递函数 Bode 图演示 | bode, tf, control
- [done] simulink-param-export | 参数表 CSV 导出约定与示例脚本 | simulink, csv, params

## Custom themes

（在下方追加；自动化优先取本文件第一条 `todo`。）

- [done] pp-fault-synth-export | pandapower 短路样本合成与标签导出 | pandapower, 故障样本, 标签, csv
  - 课堂角度：在 CIGRE-MV 或简易馈线上批量扫短路位置与类型，导出电压/电流特征与标签 CSV，作为后续分类实验的标准数据源，强调仿真标签如何对应现场保护术语。
  - 参考：https://github.com/e2nIEE/pandapower · https://arxiv.org/abs/2510.00831

- [done] load-curve-dnn-fit | 典型日负荷曲线 DNN 拟合小工具 | 负荷曲线, DNN, 拟合, 归一化
  - 课堂角度：用公开日负荷做函数逼近，对比多项式与浅层 DNN 的拟合残差，作为进入「代理模型/潮流代理」前的最小可运行模板。
  - 参考：https://arxiv.org/abs/2608.02599 · https://github.com/enliten/IEEE-course_AI-for-Power-Energy-Systems

- [done] dga-ratio-vs-rf | 三比值与随机森林 DGA 对照台 | DGA, 三比值, 随机森林, 变压器
  - 课堂角度：同一批油色谱样本并行跑 IEC 三比值编码与随机森林多分类，输出混淆矩阵与气体特征重要度，方便运维课做「规则 vs 数据」对照实验。
  - 参考：https://arxiv.org/abs/2110.11467

- [done] pmu-iforest-demo | 同步相量毛刺 Isolation Forest 演示 | PMU, Isolation Forest, 异常, 可视化
  - 课堂角度：生成含毛刺与短时频率偏移的合成相量流，调 contamination 观察告警灵敏度，输出异常时标与幅值图，对接广域监测导论。
  - 参考：https://arxiv.org/abs/2509.25612

- [done] evcs-load-window | 充电桩负荷清洗与特征窗切分 | 充电桩, 特征窗, csv, 预处理
  - 课堂角度：把原始充电会话功率清洗、重采样并切成固定窗，导出给 LSTM/基线预测脚本共用，专升本实验强调数据管线先于模型调参。
  - 参考：https://arxiv.org/abs/2510.16719

- [done] bess-tou-qlearn-toy | 分时电价储能 Q-learning 玩具环境 | 储能, Q-learning, 分时电价, 调度
  - 课堂角度：实现离散电价—SOC 网格上的表格 Q-learning，对比贪心与学习策略的一日电费，为后续 DQN 短文预留同一奖励定义。
  - 参考：https://arxiv.org/abs/2608.02599 · https://github.com/enliten/IEEE-course_AI-for-Power-Energy-Systems

- [done] grid-to-graph-export | pandapower 电网拓扑转图结构导出 | pandapower, 邻接矩阵, 图, GNN 预处理
  - 课堂角度：把 IEEE/CIGRE 算例的母线、线路导出为邻接矩阵、节点特征与边特征 CSV，作为 GNN 状态估计类实验的通用数据接口，顺便复习导纳矩阵概念。
  - 参考：https://github.com/e2nIEE/pandapower · https://arxiv.org/abs/2201.04056

- [done] meter-weekly-heatmap | 电表日用电周矩阵热图与缺失处理 | 智能电表, 热图, 缺失值, 窃电预处理
  - 课堂角度：将用户日用电序列补缺、归一化并折成「周×星期」矩阵热图，直观对比正常用户与异常用户的用电纹理，为窃电 CNN 分类准备输入。
  - 参考：https://github.com/henryRDlab/ElectricityTheftDetection · https://arxiv.org/abs/2102.06039

- [done] el-image-loader-aug | 光伏 EL 图像读取、划分与增强脚本 | 光伏, EL 图像, 数据增强, 数据集划分
  - 课堂角度：读取公开 EL 电池片图像与标签，做分层划分、旋转/翻转增强并导出样例拼图，让学生在建模前先看懂图像数据集的结构与类别分布。
  - 参考：https://github.com/zae-bayern/elpv-dataset

- [done] epf-naive-baselines | 日前电价数据下载与朴素基线评估 | 电价, 基线, MAE, sMAPE
  - 课堂角度：加载开源电价基准数据，实现「昨日同时刻」「上周同日」两种朴素预测并输出 MAE/sMAPE 表，作为任何电价模型都要先打败的参照线。
  - 参考：https://github.com/jeslago/epftoolbox · https://arxiv.org/abs/2008.08004

- [done] wind-curve-binning-filter | 风速—功率分箱曲线与离群点过滤 | 风电, 功率曲线, 分箱, 离群点
  - 课堂角度：按风速分箱求中位数与四分位距，标记并剔除限电/停机点，输出清洗前后散点对比图与理论功率曲线，可直接用于风电实验课数据预处理。
  - 参考：https://arxiv.org/abs/2307.08539

- [done] bearing-envelope-spectrum | 电机轴承振动包络谱与特征提取 | 轴承故障, 包络谱, 振动, 特征
  - 课堂角度：对 CWRU 类振动信号做带通滤波、希尔伯特包络与频谱，计算内圈/外圈特征频率并标注在谱图上，再导出时域/频域统计特征供分类器使用。
  - 参考：https://arxiv.org/abs/2407.14625

## 2026-11-20 补货（对接教辅短文 todo 的数据准备/评估工具）

- [done] theft-imbalance-metrics | 窃电检测不平衡分类评估台 | 不平衡分类, PR 曲线, F1, 混淆矩阵
  - 课堂角度：用公开窃电数据（正负样本悬殊）演示为什么准确率会"骗人"，同一份预测分别画混淆矩阵、ROC 与 PR 曲线，并对比阈值移动与类别权重的效果。
  - 参考：https://github.com/henryRDlab/ElectricityTheftDetection

- [done] insulator-yolo-label-convert | 绝缘子巡检图 VOC→YOLO 标注转换与框可视化 | 绝缘子, YOLO, 标注格式, 数据集划分
  - 课堂角度：把 XML 框标注批量转换为 YOLO txt 格式，随机抽图叠加检测框核对，并按 7:2:1 划分训练/验证/测试，给后续目标检测实验备好数据。
  - 参考：https://github.com/InsulatorData/InsulatorDataSet

- [done] epf-lear-feature-builder | 日前电价 LEAR 特征矩阵构造器 | 电价预测, LEAR, 滞后特征, 日历特征
  - 课堂角度：把逐时电价与负荷/新能源预测整理成"按日 24 列"的特征矩阵（D-1/D-2/D-7 滞后价格 + 星期哑变量），学生能看清 LEAR 输入到底长什么样。
  - 参考：https://github.com/jeslago/epftoolbox · https://arxiv.org/abs/2008.08004

- [done] pv-clearsky-index | 光伏晴空指数计算与晴/多云/阴天划分 | 光伏, 晴空模型, 晴空指数, 天气分型
  - 课堂角度：用晴空模型算出理论辐照/出力，与实测相除得到晴空指数，按阈值把日子分成晴/多云/阴三类并分别出图，为光伏预测的"分天气建模"做铺垫。
  - 参考：https://github.com/pvlib/pvlib-python

- [done] battery-capacity-fade-extract | 锂电循环数据容量衰减曲线提取 | 锂电池, 容量衰减, SOH, 特征提取
  - 课堂角度：从公开循环老化数据中逐圈积分得到放电容量，画容量—循环数曲线并换算 SOH，再提取前 100 圈的简单统计特征，对接寿命/SOH 预测实验。
  - 参考：https://www.nature.com/articles/s41560-019-0356-8

- [done] nilm-window-prep | 非侵入式负荷分解数据对齐与滑窗切分 | NILM, 重采样, 滑动窗口, 数据对齐
  - 课堂角度：把总表功率与分项电器功率按时间戳对齐、重采样并补缺，再按固定窗长切出"总功率窗→中点电器功率"样本对，作为 seq2point 类模型的输入准备。
  - 参考：https://github.com/nilmtk/nilmtk

## 2026-11-27 补货（对接教辅短文新 todo 的数据准备/评估工具）

- [done] ett-window-loader | ETT 变压器油温数据加载与滑窗切分 | ETT, 滑动窗口, 归一化, 时序预处理
  - 课堂角度：读取 ETTh1/ETTm1 CSV，按时间顺序划分训练/验证/测试、只用训练集统计量做标准化，切出「输入窗→预测窗」样本并画油温—负荷对照图，避免学生踩"未来信息泄露"的坑。
  - 参考：https://github.com/zhouhaoyi/ETDataset · https://arxiv.org/abs/2012.07436

- [done] soc-coulomb-baseline | 库仑计数 SOC 基线与误差注入演示 | SOC, 安时积分, 传感器偏置, 锂电池
  - 课堂角度：对公开电池工况电流做安时积分得到 SOC 曲线，人为注入初值误差与电流偏置并画误差漂移，作为任何数据驱动 SOC 模型都要比较的基线。
  - 参考：https://data.mendeley.com/datasets/b5mj79w5w9/2

- [done] cwru-segment-loader | CWRU 轴承数据读取、分段与标签整理 | CWRU, 振动, 数据集划分, 分段
  - 课堂角度：批量读取 .mat 振动文件，按固定点数切段并整理成「故障类型/直径/载荷」标签表，按工况分层划分，给包络谱特征与 1D-CNN 实验共用同一份数据接口。
  - 参考：https://engineering.case.edu/bearingdatacenter

- [done] pinball-coverage-eval | 概率预测评估台：Pinball Loss 与区间覆盖率 | 概率预测, 分位数, Pinball Loss, 可靠性图
  - 课堂角度：输入多分位数预测结果，输出各分位 Pinball Loss、预测区间覆盖率与平均宽度，并画可靠性图，让学生会"评价"概率预测而不仅是做出来。
  - 参考：https://doi.org/10.1016/j.ijforecast.2016.02.001

- [done] pd-signal-features | 局放高频信号去噪与峰值特征提取 | 局部放电, 小波去噪, 峰值统计, 特征工程
  - 课堂角度：对架空线高频电压信号做高通/小波去噪，统计峰值数量、幅值、宽度与相位分布，导出特征表并画去噪前后对比图，作为局放分类实验的预处理环节。
  - 参考：https://www.kaggle.com/c/vsb-power-line-fault-detection

- [done] dc-motor-sim-dataset | 直流电机阶跃仿真数据生成器（带噪声） | 直流电机, 仿真, 数据生成, 系统辨识
  - 课堂角度：按电枢回路与机械方程用 ODE 求解生成电流/转速数据，可调参数、采样率与测量噪声，导出 CSV 供 SINDy/最小二乘辨识实验使用，同时复习电机方程。
  - 参考：https://github.com/dynamicslab/pysindy · https://arxiv.org/abs/2111.08481

- [done] load-lag-calendar-features | 负荷时序滞后与日历特征构造器 | 滞后特征, 日历特征, 节假日, 负荷预测
  - 课堂角度：一键生成 t-1/t-24/t-168 滞后、滑动均值、小时/星期/节假日编码，导出训练矩阵，供 TCN/LSTM/XGBoost 负荷预测实验共用，并讲解数据泄漏的避免方法。
  - 参考：https://arxiv.org/abs/1803.01271 · https://github.com/locuslab/TCN

- [done] shap-plot-helper | 树模型 SHAP 解释出图小工具 | SHAP, XGBoost, 可解释性, 出图
  - 课堂角度：读入训练好的树模型与特征表，输出蜂群图、依赖图和单样本瀑布图并统一中文标注，学生只需关心"图怎么读"。
  - 参考：https://github.com/shap/shap · https://arxiv.org/abs/1705.07874

- [done] pid-step-metrics-objective | PID 阶跃性能指标计算与优化目标封装 | PID, 超调量, 调节时间, ITAE, 贝叶斯优化
  - 课堂角度：给定传递函数与 Kp/Ki/Kd，计算超调量、上升/调节时间、IAE/ITAE，并封装成可直接交给优化器的目标函数，衔接 pid-step-compare 与贝叶斯优化整定主题。
  - 参考：https://github.com/python-control/python-control · https://github.com/bayesian-optimization/BayesianOptimization

- [done] ashrae-meter-weather-loader | ASHRAE 建筑电表与天气数据加载合并脚本 | 建筑能耗, 数据合并, 缺失值, 对数变换
  - 课堂角度：完成 train/building/weather 三表合并、时区与缺失处理、log1p 变换和内存压缩，产出可直接建模的数据表，练习真实数据清洗流程。
  - 参考：https://www.kaggle.com/c/ashrae-energy-prediction

- [done] gpr-kernel-playground | 高斯过程核函数与置信带演示台 | 高斯过程, 核函数, RBF, 置信区间
  - 课堂角度：在一维光伏功率玩具数据上切换 RBF/周期/白噪声核与长度尺度，实时观察均值曲线和置信带变化，帮学生建立"核=先验假设"的直觉。
  - 参考：https://scikit-learn.org/stable/modules/gaussian_process.html · https://gaussianprocess.org/gpml/

- [done] pvlib-poa-baseline | pvlib 倾斜面辐照与理论出力基线计算 | pvlib, 太阳位置, 倾斜面辐照, 光伏基线
  - 课堂角度：输入经纬度、倾角与方位角，计算太阳位置、晴空辐照、倾斜面辐照（POA）与简化功率，作为光伏物理基线或残差学习的输入。
  - 参考：https://github.com/pvlib/pvlib-python · https://pvlib-python.readthedocs.io/en/stable/user_guide/modeling_topics/clearsky.html

## 2026-12-11 补货（对接教辅短文 todo 的数据准备/评估工具）

- [done] mcsa-sideband-spectrum | 定子电流频谱与断条边频标注工具 | MCSA, 频谱, 转差率, 边频
  - 课堂角度：读取 MCSA 断条数据 CSV，由转速估算转差率 s，对定子电流做 FFT 并在 (1±2s)f 处标注边频，输出健康与断条频谱对比图和边频幅值表，作为断条分类实验的特征来源。
  - 参考：https://github.com/lias-laboratory/mcsa-dc · https://doi.org/10.3390/s22239494

- [done] tsa-feature-table-baseline | 暂态稳定特征表加载与基线分类评估 | 暂态稳定, 特征表, 混淆矩阵, 基线
  - 课堂角度：加载 39 节点暂态稳定特征表，检查稳定/不稳定样本比例、做标准化与分层划分，跑逻辑回归/决策树基线并输出混淆矩阵与漏判（不稳定判成稳定）统计，强调漏判代价。
  - 参考：https://zenodo.org/records/7350829

- [done] arc-event-window-labeler | 电弧事件标注解析与波形切窗工具 | 电弧故障, 标注, 滑动窗口, 波形
  - 课堂角度：解析 IAED 的事件时间戳文件（start/load/arc/extinction/end），把电压电流波形按固定窗切分并打上"正常/燃弧"标签，画燃弧前后波形对比图，给电弧检测实验准备样本。
  - 参考：https://github.com/inteverdata/IAED · https://ieee-dataport.org/documents/intever-public-database-arcing-event-detection-iaed

- [done] steel-power-factor-eda | 工业负荷功率因数与负荷类型探索分析 | 功率因数, 无功, 负荷类型, EDA
  - 课堂角度：读取钢厂用电 CSV，按负荷类型与工作日/周末画有功—无功散点和功率因数箱线图，输出各类别样本量与特征统计表，让学生建模前先看懂数据。
  - 参考：https://archive.ics.uci.edu/dataset/851/steel%2Bindustry%2Benergy%2Bconsumption

- [done] scada-normal-behavior-residual | SCADA 正常行为模型残差与异常评分台 | SCADA, 残差, 异常评分, 阈值
  - 课堂角度：读取 CARE 数据集中一个子数据集，只用标注的正常训练段拟合简单正常行为模型，计算预测/重构残差并按阈值生成告警，输出残差曲线与事件标注对照图，为 CARE 评分做准备。
  - 参考：https://zenodo.org/records/15846963 · https://github.com/aefdi/EnergyFaultDetector

- [done] pv-dust-image-grid-split | 光伏积灰图像样例拼图与数据集划分 | 光伏, 积灰, 图像, 数据集划分
  - 课堂角度：读取积灰/清洁光伏图像目录，统计各类数量，生成带类别标注的样例拼图，并做分层训练/验证/测试划分，方便学生在训练分类模型前检查图像质量与类别平衡。
  - 参考：https://www.kaggle.com/datasets/safwanshamsir99/solar-photovoltaics-panell-for-dust-dectection
## 2026-12-18 补货（对接教辅短文 todo 的数据准备/评估工具）

- [done] pv-ir-metadata-explorer | 光伏红外图像元数据统计与类别拼图工具 | 光伏, 红外热成像, 类别不平衡, EDA
  - 课堂角度：读取 InfraredSolarModules 的 `module_metadata.json`，统计 12 类故障的样本分布并画柱状图，随机抽取各类红外缩略图拼成对照板，让学生训练分类器前直观看到热斑/二极管/阴影的热图差异与类别不平衡。
  - 参考：https://github.com/RaptorMaps/InfraredSolarModules · https://ai4earthscience.github.io/iclr-2020-workshop/papers/ai4earth22.pdf

- [done] pmsm-temp-feature-lag | PMSM 台架温度数据滑窗与滞后特征构建 | PMSM, 温度预测, 滑窗, 特征工程
  - 课堂角度：读取电机台架 CSV（电流、电压、转速、冷却液温度等），按工况段（profile_id）切分防数据泄漏，生成电流平方热效应项与滑动均值滞后特征，并画永磁体温度与电流相关性图，给温度回归实验打底。
  - 参考：https://github.com/upb-lea/deep-pmsm

- [done] magnet-steinmetz-baseline | 磁芯损耗 Steinmetz 公式拟合与误差对照工具 | 磁芯损耗, Steinmetz, 对数拟合, 电力电子
  - 课堂角度：输入频率、磁通密度幅值与实测损耗表，用最小二乘在对数坐标下拟合经典 Steinmetz 参数（k, α, β），输出拟合曲线与相对误差分布图，作为神经网络损耗预测的物理基线。
  - 参考：https://github.com/PrincetonUniversity/magnet · https://mag-net.princeton.edu/

- [done] citylearn-rbc-kpi-eval | CityLearn 峰谷电价规则控制与 KPI 评估脚本 | 需求响应, 峰谷电价, 削峰填谷, KPI
  - 课堂角度：在 CityLearn 示例数据集上运行简单峰谷电价规则控制（RBC），画出净负荷曲线、储能 SOC 与分时电价对照图，输出峰值负荷与电费等核心 KPI，为后续强化学习策略提供可比基线。
  - 参考：https://github.com/citylearn-project/CityLearn · https://www.citylearn.net/

- [done] battery-dqv-feature-extract | 锂电池前 100 周 ΔQ(V) 曲线与方差特征提取器 | 锂电池, ΔQ(V), 特征提取, RUL
  - 课堂角度：读取早期循环充放电数据，将第 100 周与第 10 周的放电容量插值到统一电压网格上，计算 ΔQ(V) 曲线及其方差、最小值等关键特征，并画特征与循环寿命的对数散点图，复现经典早期寿命预测第一步。
  - 参考：https://doi.org/10.1038/s41560-019-0356-8 · https://github.com/rdbraatz/data-driven-prediction-of-battery-cycle-life-before-capacity-degradation

- [done] lv-voltage-corr-phase-cluster | 智能电表电压相关性矩阵与相位聚类演示 | 低压配网, 电压相关性, 相位辨识, 聚类
  - 课堂角度：读取（或生成带噪声的三相）用户电压时序 CSV，计算一阶差分后的皮尔逊相关系数热力图并用层次聚类/K-Means 分出 A/B/C 三相，输出相序识别准确率与误判用户列表，直观演示户变相位辨识。
  - 参考：https://github.com/AlexanderHoogsteyn/PhaseIdentification · https://arxiv.org/abs/2204.06372
## 2026-12-25 补货（电气×ML 课堂实验数据准备/基线/评估工具）

- [done] skippd-sky-cloud-ratio | 天空图像云量红蓝比与光伏爬坡特征提取 | 光伏, 天空图像, 云量特征, 短期预测
  - 课堂角度：读取 SKIPP'D 公开光伏天空图像与功率样本，用像素红蓝比（RBR）估算瞬时云量占比，并与 5–15 min 后的光伏功率爬坡率画散点对照，让学生直观体会「图像视觉特征如何服务光伏超短期预测」。
  - 参考：https://github.com/yuhao-nie/Stanford-solar-forecasting-dataset

- [done] gem-motor-step-logger | 电机仿真环境阶跃响应与转速控制基线采集 | 电机控制, 仿真数据, PID, 强化学习
  - 课堂角度：基于开源 Gym Electric Motor（GEM）搭建直流/永磁电机转速阶跃仿真，先跑经典 PI 控制记录电流、转速与超调/调节时间 CSV，作为后续强化学习或神经网络控制器的统一评测基线与数据集。
  - 参考：https://github.com/upb-lea/gym-electric-motor

- [todo] opsd-duck-curve-ramp | 区域电网净负荷「鸭子曲线」与爬坡率统计工具 | 净负荷, 鸭子曲线, 风光消纳, EDA
  - 课堂角度：读取 Open Power System Data（OPSD）公开负荷与风光出力时序，按季节绘制日净负荷曲线并统计傍晚最大爬坡率，帮专科/专升本学生在做负荷预测前先看懂高比例新能源下的调峰压力。
  - 参考：https://github.com/Open-Power-System-Data/time_series

- [todo] dcopf-surrogate-dataset | IEEE 节点系统直流最优潮流（DC-OPF）样本批量生成器 | 最优潮流, 代理模型, pandapower, 数据集生成
  - 课堂角度：用 pandapower 在 IEEE 14/30 节点算例上对负荷做随机扰动并批量求解直流最优潮流，导出「各节点负荷 → 发电机出力与线路负载率」CSV，方便学生上手训练回归代理模型替代反复潮流优化。
  - 参考：https://github.com/e2nIEE/pandapower · https://github.com/power-grid-lib/pglib-opf

- [todo] eis-nyquist-ecm-fit | 锂电池电化学阻抗谱（EIS）奈奎斯特图与等效电路拟合 | 锂电池, EIS, 等效电路, SOH
  - 课堂角度：借助 impedance.py 读取电池阻抗频谱数据，绘制奈奎斯特（Nyquist）图并拟合 Randles 等效电路参数（欧姆内阻 R0、电荷转移电阻 Rct 等），把电工《电路》里的阻抗概念直接接到电池健康状态（SOH）特征工程。
  - 参考：https://github.com/ECSHackWeek/impedance.py

- [todo] grid2op-line-overload-eval | 电网拓扑调度基线与线路过载率评测脚本 | 电网调度, N-1, 线路过载, 强化学习
  - 课堂角度：对应教辅短文 `grid2op-rl-intro`，在 Grid2Op 轻量教学场景下运行「不做动作（do-nothing）」与简单过载重连规则基线，输出各步最大线路负载率曲线与存活步数统计，帮学生理解强化学习电网调度的评估指标。
  - 参考：https://github.com/rte-france/Grid2Op

## 2027-01-01 补货（电气×ML 课堂实验数据准备/基线/评估工具）

- [todo] sdwpf-turbine-loader | SDWPF 风机 SCADA 数据清洗与滑窗样本切分器 | 风电, 数据清洗, 滑动窗口, 功率预测
  - 课堂角度：读取 KDD Cup 2022 SDWPF 风机数据，按官方规则标记并剔除异常/缺测记录（如风速很高但功率为零），再按单台风机切分「过去 N 步 → 未来 M 步」训练样本，输出 NumPy/CSV，供短文 `sdwpf-wind-gru` 直接使用。
  - 参考：https://arxiv.org/abs/2208.04360 · https://github.com/PaddlePaddle/PaddleSpatial/tree/main/apps/wpf_baseline_gru

- [todo] grid-stability-eda-baseline | 四节点电网稳定性数据探索与分类基线脚本 | 电网稳定, EDA, 逻辑回归, 决策树
  - 课堂角度：加载 UCI 电网稳定性仿真数据，画 τ、p、g 各特征的稳定/失稳分布对比图，跑逻辑回归与决策树基线并输出混淆矩阵和特征重要性条形图，10 分钟内给学生一个完整的分类实验闭环。
  - 参考：https://archive.ics.uci.edu/dataset/471/electrical+grid+stability+simulated+data

- [todo] vanilla-load-feature-builder | 负荷预测 Vanilla 基准特征构造器（温度多项式 × 日历交互） | 负荷预测, 特征工程, 多元线性回归, 温度
  - 课堂角度：输入逐时负荷与温度 CSV，自动生成趋势项、月/星期/小时哑变量以及温度 1–3 次项与日历的交互项，拟合多元线性回归并输出 MAPE，作为短文 `gefcom-load-temperature-mlr` 的可复用基线工具。
  - 参考：https://doi.org/10.1016/j.ijforecast.2016.02.001

- [todo] pandapower-n1-screening | pandapower N-1 开断扫描与线路越限统计表 | N-1, 安全分析, pandapower, 潮流计算
  - 课堂角度：在 IEEE 14/30 节点算例上逐条断开线路运行潮流，导出每种开断下的最大线路负载率、最低节点电压与是否越限的汇总表，既可当《电力系统分析》N-1 校验演示，也可作为 ML 安全评估分类的数据来源。
  - 参考：https://github.com/e2nIEE/pandapower · https://pandapower.readthedocs.io/en/latest/

- [todo] pvlib-inverter-efficiency-curve | 光伏逆变器效率曲线（Sandia 模型）绘制与对比工具 | 光伏, 逆变器, 效率曲线, pvlib
  - 课堂角度：调用 pvlib 自带的 Sandia 逆变器参数库，绘制不同直流电压下「输入功率—效率」曲线，并对比轻载与满载效率差异，帮学生理解光伏系统交流侧出力建模，也为光伏功率预测中的「物理+ML 混合」提供逆变器环节。
  - 参考：https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.inverter.sandia.html
