# 七类工程与运行配置参数影响核对表

项目：`realtime-drilling-engineering-system`。日期：2026-12-11。

结论：前六栏保存当前栏目实际变化字段，不发布 CONFIG_CHANGED/MODEL_CHANGED 历史重算事件，不改写其他栏目配置或历史轨迹、数值结果。单位和样式供各使用页面统一读取；防碰模型供预测防碰和规划安全校验使用；这些业务依赖仍存在。工程配置是系统级默认值，并非每个井组独立的私有配置：未来使用该默认值的新任务会读取它。已有任务结果记录保留原快照，显示单位、样式可随当前偏好变化。

第七栏是共享资源控制配置，现实现仍同步完整98项配置快照到各已部署计算服务（同URL去重），不是计算事件广播。Java还会写回未变化的运行配置行并递增修订，定时同步仍存在；Python端仅应用真正变化的算法参数，不因相同快照清空池或提交计算。不能把第七栏描述为完全局部、零同步或零跨功能影响。本轮未修改该协议。

不能保证任意合法参数组合均不会耗尽资源。细扫描步长、细弦高容差、更多候选邻井、长预测范围、更密规划采样和高并发都会增加后续计算量。防碰SQLite扫描块缓存未发现自动总容量/保留期限上限；运行配置中的防碰内存缓存上限不等于SQLite磁盘容量上限。本轮未新加磁盘配额，也未再次删除真实业务缓存。

后台周期检查仍负责接入连接器、已提交事件/任务、租约、状态推送与训练游标。无新数据时这些检查不等于轨迹几何扫描。例外包括已排队任务重试、未完成初始化补全/缺失结果修复、真实关系变化、手动提交、训练游标之后已积累但尚未训练的样本；因此“无新接入”不等于系统中绝无待办业务。

## 1. 防碰评价与误差模型

本节所有参数保存均不自动扫描历史井。数值参数用于后续明确提交或真实数据/关系事件产生的防碰任务，也可被预测防碰、邻井包络和规划候选安全校验消费；不修改再规划栏目中的约束值。颜色仅显示。

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| 模型类别/模型 modelVersion、settings.uncertainty_model.type | 选择10种不确定性模型之一，类别只是筛选模型列表；切换模型替换其专有预算 | 不同模型的传播计算成本不同 |
| radiusMethod | 决定误差半径算法；auto按井模型选取，其他为垂足曲线、误差椭球距离、ECoU或长半轴 | 精确几何算法通常比简化式耗时 |
| distanceMethod | 最近距离、法平面、水平面或三项扫描 | all同时生成三类扫描；不是固定等于3倍 |
| scanStep | 防碰输出/扫描采样步长 | 步长越小采样与缓存通常越多；1m改0.1m在同范围内采样约10倍 |
| ellipsoidColor | 误差椭球颜色 | 不改变几何、协方差或扫描缓存 |
| sfMethod | 线性叠加或独立误差平方和公式；auto半径模式下按模型锁定 | 改SF数值；不会自行创建任务 |
| k | 不确定度扩展系数，放大公式分母中的不确定度 | 同样几何下通常K越大SF越小；非采样数量 |
| referenceDiameterM | 正钻井物理井眼直径 | 依实际有效公式计入井径/碰撞几何 |
| neighborDiameterM | 邻井物理井眼直径 | 依实际有效公式计入井径/碰撞几何 |
| radiiMarginM | 井间附加安全裕度 | 依有效公式影响SF/净空，不增加测点 |
| sigmaPaM | project_rss公式中的独立位置误差标准差 | 其他公式不使用；不增加测点 |
| curveToleranceM | 曲线近似弦高误差上限 | 越小可能细分越多，CPU/内存/缓存增长 |
| neighborScreeningMethod | 邻井候选初筛方法 | 改变包络构建与候选筛选计算 |
| neighborSearchMarginM | 自动搜索包络附加裕量 | 越大候选井可能越多，井对扫描工作量增加 |
| neighborScreeningSegmentLengthM | 分段包络的井段长度 | 越短段数越多、初筛几何更细 |
| neighborManualSearchRadiusM | 人工可选邻井搜索半径 | 改候选列表；不自动把井全部加入关系 |
| thresholds.redSf | 红色SF上限 | 后续评价判级；不重写已有任务的保存结果 |
| thresholds.orangeSf | 橙色SF上限 | 后续评价判级；报警/规划读取新评价时可改变动作 |
| thresholds.yellowSf | 黄色SF上限 | 后续评价判级；必须满足阈值顺序校验 |
| thresholds.redDistance | 中心距直接判红的距离上限 | 后续风险判级，不改变测量轨迹 |

误差模型每个可编辑叶子如下；向量的N/E/V三个分量、矩阵的各元素分别控制对应轴或相关项，数组按现有协议整体提交。协方差需通过对称/半正定等校验。参数更大不必然使所有方向SF单调变化。

| 模型与字段 | 界面名称 | 对后续计算的作用 |
| --- | --- | --- |
| iscwsa · `header.latitude` | 纬度 | 环境纬度 |
| iscwsa · `header.longitude` | 经度 | 环境经度 |
| iscwsa · `header.b_total` | 总磁场强度 | 环境总磁场 |
| iscwsa · `header.dip` | 磁倾角 | 环境磁倾角 |
| iscwsa · `header.declination` | 磁偏角 | 环境磁偏角 |
| iscwsa · `header.convergence` | 子午线收敛角 | 子午线收敛角 |
| iscwsa · `header.azi_reference` | 方位基准 | 方位角基准 |
| iscwsa · `header.dp_basis` | 深度误差传播方法 | 深度误差传播基准 |
| iscwsa · `start_cov_nev_m2` | 起始位置协方差矩阵 | 传播起点的北/东/垂向位置协方差矩阵 |
| iscwsa · `radius_m` | 井眼物理半径 | 模型物理井眼半径 |
| constant_covariance · `uncertainty_model.cov_nev_m2` | 位置协方差矩阵 | 北/东/垂向位置协方差矩阵（表格模型中每个控制点一张矩阵） |
| constant_isotropic · `uncertainty_model.sigma_m` | 各向同性位置标准差 | 各向同性位置标准差 |
| constant_isotropic · `uncertainty_model.correlation` | 位置分量相关系数矩阵 | 三个位置分量的相关系数矩阵 |
| linear_std · `uncertainty_model.sigma0_nev_m` | 起始位置标准差 | 北/东/垂向初始标准差 |
| linear_std · `uncertainty_model.slope_nev_per_m` | 位置标准差增长率 | 各方向标准差随测深的线性增长率 |
| linear_std · `uncertainty_model.depth_origin_m` | 误差增长起算测深 | 误差增长起算测深 |
| linear_std · `uncertainty_model.correlation` | 位置分量相关系数矩阵 | 三个位置分量的相关系数矩阵 |
| random_walk · `uncertainty_model.sigma0_nev_m` | 起始位置标准差 | 北/东/垂向初始标准差 |
| random_walk · `uncertainty_model.q_nev_m2_per_m` | 单位测深方差增量 | 各方向单位测深方差增量 |
| random_walk · `uncertainty_model.depth_origin_m` | 误差增长起算测深 | 误差增长起算测深 |
| random_walk · `uncertainty_model.correlation` | 位置分量相关系数矩阵 | 三个位置分量的相关系数矩阵 |
| tabulated_covariance · `uncertainty_model.md_m` | 协方差控制点测深 | 协方差表各控制点测深；更多行增加配置/插值数据量 |
| tabulated_covariance · `uncertainty_model.cov_nev_m2` | 位置协方差矩阵 | 北/东/垂向位置协方差矩阵（表格模型中每个控制点一张矩阵） |
| md_scalar_radius · `uncertainty_model.md_break_1_m` | 第一分界测深 | 标量半径第一分界测深 |
| md_scalar_radius · `uncertainty_model.md_break_2_m` | 第二分界测深 | 标量半径第二分界测深 |
| md_scalar_radius · `uncertainty_model.radius_low_m` | 浅部井段不确定半径 | 浅部标量半径 |
| md_scalar_radius · `uncertainty_model.radius_mid_m` | 基准不确定半径 | 中部基准标量半径 |
| md_scalar_radius · `uncertainty_model.slope_after_m2_m` | 半径随测深增长率 | 深部标量半径随测深增长率 |
| simplified_mwd · `uncertainty_model.sigma_md_m` | 测深标准差 | 简化MWD测深标准差 |
| simplified_mwd · `uncertainty_model.sigma_inc_deg` | 井斜测量标准差 | 简化MWD井斜标准差 |
| simplified_mwd · `uncertainty_model.sigma_azi_deg` | 方位测量标准差 | 简化MWD方位标准差 |
| simplified_mwd · `uncertainty_model.depth_origin_m` | 误差增长起算测深 | 误差增长起算测深 |
| iscwsa_rev0 · `uncertainty_model.parameters.accel_bias_mps2` | 加速度计偏置 | 加速度计偏置误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.accel_scale` | 加速度计比例误差 | 加速度计比例误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.mag_bias_nt` | 磁传感器偏置 | 磁传感器偏置误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.mag_scale` | 磁传感器比例误差 | 磁传感器比例误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.sag_deg` | 钻具下垂误差 | 钻具下垂角误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.misalignment_x_deg` | X 向安装误差 | X向安装角误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.misalignment_y_deg` | Y 向安装误差 | Y向安装角误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.amid_constant_deg` | 轴向磁干扰常数误差 | 轴向磁干扰常数项幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.amid_direction_deg` | 轴向磁干扰方向误差 | 轴向磁干扰方向项幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.declination_sigma_deg` | 磁偏角标准差 | 磁偏角不确定度 |
| iscwsa_rev0 · `uncertainty_model.parameters.dbh_deg_nt` | 地磁方位误差系数 | 磁场相关方位误差系数 |
| iscwsa_rev0 · `uncertainty_model.parameters.dip_sigma_deg` | 磁倾角标准差 | 磁倾角不确定度 |
| iscwsa_rev0 · `uncertainty_model.parameters.total_field_sigma_nt` | 总磁场标准差 | 总磁场强度不确定度 |
| iscwsa_rev0 · `uncertainty_model.parameters.depth_random_m` | 随机深度误差 | 随机深度误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.depth_system_m` | 系统深度误差 | 系统深度误差幅值 |
| iscwsa_rev0 · `uncertainty_model.parameters.depth_scale` | 深度比例误差 | 深度比例误差系数 |
| iscwsa_rev0 · `uncertainty_model.parameters.depth_stretch_per_m` | 深度拉伸系数 | 深度拉伸误差系数 |
| iscwsa_rev0 · `uncertainty_model.parameters.b_total_nt` | 总磁场强度 | 误差传播使用的总磁场环境量 |
| iscwsa_rev0 · `uncertainty_model.parameters.dip_deg` | 磁倾角 | 误差传播使用的磁倾角环境量 |
| iscwsa_rev0 · `uncertainty_model.parameters.declination_deg` | 磁偏角 | 误差传播使用的磁偏角环境量 |
| iscwsa_rev0 · `uncertainty_model.parameters.gravity` | 重力加速度 | 重力环境量 |
| iscwsa_rev0 · `uncertainty_model.parameters.toolface_deg` | 工具面角 | 工具面方向环境量 |
| iscwsa_rev0 · `uncertainty_model.parameters.asz_divide_by_gravity` | 轴向加速度计比例误差重力归一化 | 轴向加速度比例误差是否按重力归一化 |
| iscwsa_rev0 · `uncertainty_model.propagation_basis` | 不确定性传播方法 | 选取协方差传播积分方法 |
| wdw · `uncertainty_model.parameters.compass_sigma_deg` | 磁罗盘方位标准差 | 磁罗盘方位不确定度 |
| wdw · `uncertainty_model.parameters.magnetization_sigma_deg` | 磁化误差标准差 | 磁化方位不确定度 |
| wdw · `uncertainty_model.parameters.gyro_sigma_deg` | 陀螺方位标准差 | 陀螺方位不确定度 |
| wdw · `uncertainty_model.parameters.inclination_sigma_deg` | 井斜标准差 | 井斜不确定度 |
| wdw · `uncertainty_model.parameters.depth_scale_sigma` | 深度比例误差标准差 | 深度比例不确定度 |
| wdw · `uncertainty_model.parameters.misalignment_sigma_deg` | 安装误差标准差 | 安装不确定度 |
| wdw · `uncertainty_model.parameters.magnetization_mean_deg` | 磁化误差均值 | 磁化误差均值 |
| wdw · `uncertainty_model.propagation_basis` | 不确定性传播方法 | 选取协方差传播积分方法 |
| wdw · `uncertainty_model.quadrature_order` | 数值积分阶数 | 数值积分阶数，2～64；阶数升高增加积分成本 |

ISCWSA环境扩展字段（仅原生/已存settings含该字段时显示）逐项：

| 字段 | 名称 | 作用 |
| --- | --- | --- |
| settings.header.altitude | 海拔高程 | 环境高程 |
| settings.header.G | 重力加速度 | 重力环境量 |
| settings.header.earth_rate | 地球自转角速度 | 地球自转角速度 |
| settings.header.vertical_inc_limit | 近垂直井斜界限 | 近垂直传播分支界限 |
| settings.header.grid_scale_factor | 网格比例因子 | 网格比例因子 |
| settings.header.vertical_section_azimuth | 垂直剖面方位角 | 垂直剖面投影方位 |
| settings.header.deg | 使用角度制输入 | 输入角度制标记 |
| settings.header.depth_unit | 深度单位 | 模型测深输入单位 |
| settings.header.surface_unit | 地面坐标单位 | 地面坐标输入单位 |
| settings.header.xcl_representation | 协方差表示方式 | 协方差表示方式 |
| settings.header.tie_on | 采用接点误差 | 是否使用接点误差 |
| settings.header.first_station_allowance | 首测点误差处理 | 首测点误差处理方式 |

ISCWSA的测斜工具代码 `settings.error_model` 选择工具预算；切换时清除旧工具误差幅值与标定覆盖。每个 `tool_error_parameters.<code>` 改变原生权重函数中该误差项的幅值，按其 random/systematic/global/well/within_pad 相关性传播。这里的global/全局是误差相关性术语，**不是软件广播**。每个 `tool_model_parameters.<key>` 改变相应工具标定量，不能跨工具使用。

| 动态工具标定字段 | 名称 | 作用 |
| --- | --- | --- |
| gxy_running_speed | 横向陀螺运行速度 | 横向陀螺工具运行速度标定值 |
| gz_running_speed | 轴向陀螺运行速度 | 轴向陀螺工具运行速度标定值 |
| xy_static_gyro_end_inc | 静态陀螺截止井斜 | 静态陀螺传播截止井斜角 |
| noise_reduction_factor | 噪声衰减系数 | 工具噪声衰减标定系数 |

本地引擎共有62个工具预算、1675个工具误差项记录，合并代码/单位/传播类型/权重函数后139种定义。逐工具完整字段、默认幅值、单位、传播类型、权重函数及影响保存在 [机器可查参数清单](configuration-parameter-impact-20261211.json)。JSON逐项列出，未把不同工具的同名项当作完全相同参数。支持的可选header输入按误差模型元数据解释；当前实际显示项以所选工具/模型返回的settings为准。协方差文件不能填服务器路径，后端要求导入为测深/矩阵表。

## 2. 单位配置

保存修改对应物理量/字段的显示和输入换算偏好。各业务页面、图轴和支持单位的导出/报告会统一读取它，这是单位配置的正常作用；不改写其他栏目中的规范单位数值，不重算历史轨迹。不应把“显示30ft”理解为把保存的30m数值改成30。自定义单位定义还被后续文件解析使用。

| 独立单位字段 | 物理量 | 影响 |
| --- | --- | --- |
| displayUnits.length | 长度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.angle | 角度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.angularRate | 狗腿度、造斜率和转向率 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.curvature | 轨迹曲率 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.force | 力、钻压 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.pressure | 压力 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.temperature | 温度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.speed | 机械钻速 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.flow | 排量 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.rotation | 转速 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.acceleration | 重力、冲击和振动加速度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.magnetic | 磁场强度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.resistivity | 电阻率 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.gamma | 自然伽马 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.density | 密度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.dynamicViscosity | 动力黏度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.kinematicViscosity | 运动黏度 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.torque | 扭矩 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.mass | 质量 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.volume | 体积 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.area | 面积 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.time | 时间 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.power | 功率 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.energy | 能量 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.frequency | 频率 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.dimensionless | 无量纲比值 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.permeability | 渗透率 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.inverseLength | 单位长度系数 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.varianceRate | 单位测深方差增量 | 只改变该物理量的显示/输入换算；不创建计算任务 |
| displayUnits.angularMagnetic | 地磁方位误差系数 | 只改变该物理量的显示/输入换算；不创建计算任务 |

| 逐字段覆盖 | 界面参数 | 影响 |
| --- | --- | --- |
| fieldUnits.md | 测深 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.tvd | 垂深 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.north | 北坐标 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.east | 东坐标 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.inclination | 井斜角 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.azimuth | 方位角 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.dogleg | 狗腿度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.build_rate | 造斜率 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.turn_rate | 转向率 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.referenceDiameterM | 正钻井井眼直径 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.neighborDiameterM | 邻井井眼直径 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.scanStep | 防碰扫描步长 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.thresholdM | 再规划允许偏差 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.rodLengthM | 预测单根长度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.sensorOffsetM | 钻头零长段长度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.wob | 钻压 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.torque | 扭矩 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.standpipe_pressure | 立管压力 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.differential_pressure | 压差 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.temperature | 温度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.rop | 机械钻速 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.flow_rate | 排量 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.mud_density | 钻井液密度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.viscosity | 动力黏度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.plastic_viscosity | 塑性黏度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.apparent_viscosity | 表观黏度 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.gamma | 自然伽马 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |
| fieldUnits.resistivity | 电阻率 | 覆盖该字段单位；选择“跟随”物理删除此覆盖，不改变同量纲其他字段 |

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| customUnits[].dimension | 指定新增单位的物理量 | 只允许同量纲换算 |
| customUnits[].symbol | 自定义单位符号 | 名称去重，不可覆盖标准单位 |
| customUnits[].scale | “1新单位等于”换算出的规范单位倍率 | 倍率错误会影响后续输入/解析换算；不回写旧数值 |
| customUnits[].offset | 温度“0新单位等于”确定的平移量 | 影响温度仿射换算；不回写旧数值 |
| 删除自定义单位 | 删除未使用单位定义 | 被显示/字段配置引用时禁删 |
| 换算工具.dimension | 试算物理量 | 仅当前表单试算，不保存 |
| 换算工具.value | 试算数值 | 仅当前表单试算，不保存 |
| 换算工具.from | 试算源单位 | 仅当前表单试算，不保存 |
| 换算工具.to | 试算目标单位 | 仅当前表单试算，不保存 |

兼容字段 `doglegIntervalM` 作为未选角度变化率单位时的显示基长；当前此栏目没有独立编辑控件。单位配置数据规模取决于定义/覆盖条数，不随后台轮询无限增加。保存历史每次实际修改仍新增一个配置快照，属于受操作次数控制的正常增长。

## 3. 地磁参考

来源固定为本地离线模型，禁止外部地磁API。保存不批量请求各井地磁、不改写已保存井位/测斜参考；后续查询/归算请求读取对应配置。

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| model | auto按日期选WMM或IGRF，或强制指定wmm/igrf | 改后续地磁场强、磁倾角和磁偏角参考；日期必须在模型系数有效期内 |
| cacheTtlSeconds | 相同位置、日期、模型与配置查询结果的复用期限；0不复用 | 0会增加后续实际查询计算次数；缓存最多512项，非无限缓存 |
| source（只读） | local离线来源 | 无远端地址或联网扫描 |
| 查询中的纬度/经度/高程/日期 | 属于单次地磁查询或井参考输入，不是本栏批量配置 | 只计算所请求的位置；不自行遍历历史井 |

## 4. 轨迹再规划

当前界面按“偏离DEVIATION”和“防碰COLLISION”分别存储场景。旧BUILD/DROP/TURN/HOLD映射偏离、OBSTACLE映射防碰。切换场景只是选择编辑对象；保存只更改选中的叶子，不覆盖另一场景。以下场景字段在两个场景各有一份。保存不运行求解器、不修改已保存规划/正式设计；提交规划时才生效。

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| surfaceDefaults.enabled | 是否采用井口默认组合 | 后续从井口创建规划的初始值 |
| surfaceDefaults.initialVerticalEnabled | 是否设首直井段 | 改后续几何组合 |
| surfaceDefaults.initialVerticalMinimumM | 首直井段长度下限 | 只约束首段，不强加其他直线段 |
| surfaceDefaults.maxSegmentLengthM | 井口起算段长默认上限 | 改后续可行域 |
| surfaceDefaults.trajectoryMode | 井口默认圆弧/直线组合 | 改后续几何模型 |
| surfaceDefaults.segmentCount | 井口默认段数 | 段数增加可增加优化维度 |
| surfaceDefaults.followTargetType | 按靶型选末段 | 改后续初始段型 |
| surfaceDefaults.roundTargetLastSegment | 圆/球靶末段类型 | 改后续几何组合 |
| surfaceDefaults.boxFirstTargetLastSegment | 盒靶首靶接入段类型 | 改后续几何组合 |
| 场景选择 | 选择偏离/防碰配置编辑对象 | 不提交任务 |

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| solver | 选求解算法，ALL竞争求解 | ALL可同时占多个进程；受运行配置限制 |
| maxIterations | 求解最大迭代次数 | 提高上限可能增加CPU占用/等待 |
| realtimeBudgetSeconds | 该规划请求可等待的时间预算 | 延长可允许运行更久；不是后台扫描频率 |
| nativeOptions.trajectory_mode | 圆弧、圆弧—直线或直线—圆弧 | 改候选曲线表达 |
| nativeOptions.n_segments | 段数 | 更多段增加变量、采样及约束计算 |
| nativeOptions.arc_segment_model | 最小曲率或恒工具面空间曲线 | 改圆弧几何模型 |
| nativeOptions.solver.random_seed | 初值/随机搜索种子 | 改候选搜索路径，不增加历史记录 |
| nativeOptions.solver.retain_feasible_iterates | 是否保存可行迭代候选 | 开启可能保存更多候选；不改原轨迹 |
| nativeOptions.solver.feasibility_max_nfev | 可行性搜索函数评价次数上限 | 更大可能耗时更多 |
| nativeOptions.solver.initial_search_attempts | 可行初值搜索次数 | 更多搜索成本更高 |
| nativeOptions.solver.optimization_starts | 优化起点数 | 更多起点增加求解成本 |
| nativeOptions.solver.max_function_evaluations | 函数评价次数上限 | 更大允许更多计算 |
| nativeOptions.solver.algorithm_options.<算法>.maxiter | 对应算法迭代上限 | 只对实际选中的原生算法有意义；仍受总预算/约束 |
| nativeOptions.solver.algorithm_options.<算法>.gtol | 对应算法梯度容差 | 更严格可能增加迭代 |
| nativeOptions.solver.algorithm_options.<算法>.tol | 对应算法收敛容差 | 更严格可能增加迭代 |
| nativeOptions.solver.algorithm_options.<算法>.rhobeg | 对应算法初始搜索半径 | 影响收敛/可行性，非扫描触发 |
| 自定义目标开关/target | 启用指定目标；关闭移除场景target | 不改变已保存任务目标 |
| target.north | 目标北坐标 | 改该次任务目标 |
| target.east | 目标东坐标 | 改该次任务目标 |
| target.tvd | 目标垂深 | 改该次任务目标 |
| target.inclination | 目标终端井斜 | 仅启用姿态约束时相应生效 |
| target.azimuth | 目标终端方位 | 仅启用姿态约束时相应生效 |
| targetToleranceM | 目标位置容差 | 更小更严格，可能难以求解 |
| targetConstraints.constrainAttitude | 是否限制终端姿态 | 开启增加约束 |
| targetConstraints.inclinationToleranceDeg | 终端井斜容差 | 更小更严格 |
| targetConstraints.azimuthToleranceDeg | 终端方位容差 | 更小更严格 |
| nativeOptions.target_position_method | 空间闭合/靶面偏差约束 | 改目标判别方式 |
| nativeOptions.target_plane_inclination_deg | 靶面法线井斜 | 改靶面方向 |
| nativeOptions.target_plane_azimuth_deg | 靶面法线方位 | 改靶面方向 |
| nativeOptions.target_deviation_limits_m[0] | 靶面纵向偏差限 | 更小更严格 |
| nativeOptions.target_deviation_limits_m[1] | 靶面横向偏差限 | 更小更严格 |
| nativeOptions.target_deviation_limits_m[2] | 靶面法向偏差限 | 更小更严格 |
| nativeOptions.optimization_target_radius_m | 优化目标半径 | 改优化目标可行域 |
| nativeOptions.collision_scene_method | 预测井段风险/绕障必要性判别 | 改采用防碰场景的判别 |
| neighborMode | 当前已选邻井/全部关联邻井 | 全部关联可能显著增加计算井对 |
| minimumSf | 规划最低SF | 改规划安全约束，不修改防碰栏目阈值 |
| nativeOptions.centerline_min_distance_m | 规划最低中心距 | 与SF同时为硬约束 |
| nativeOptions.optimization_sf_buffer | 优化SF安全裕量 | 提高可能使可行域更小 |
| nativeOptions.centerline_buffer_m | 中心距安全裕量 | 提高可能使可行域更小 |
| nativeOptions.centerline_optimization_buffer_m | 原生配置存在时的中心距优化裕量 | 改优化阶段安全余量 |
| slidingCurvatureDegPer30m | 滑动钻进曲率响应 | 改可实现钻进响应 |
| compositeCurvatureDegPer30m | 复合钻进曲率响应 | 改可实现钻进响应 |
| maxInclinationRateDegPer30m/启用开关 | 最大井斜变化率；null明确禁用该项 | 更严格可能更难求解；不取消其他约束 |
| maxAzimuthRateDegPer30m/启用开关 | 最大方位变化率；null明确禁用该项 | 更严格可能更难求解；不取消其他约束 |
| maxToolfaceChangeDeg | 最大工具面变化 | 改工程可行域 |
| constraintMode | 全局/逐段约束 | 决定约束粒度 |
| minSegmentLength | 全局最小段长 | 改所有适用段的长度下限 |
| maxSegmentLength | 全局最大段长 | 改所有适用段的长度上限 |
| minDoglegDegPer30m | 全局最小狗腿度 | 改适用弯曲段的下限 |
| maxDoglegDegPer30m | 全局最大狗腿度 | 改适用弯曲段的上限 |
| segmentBounds[i].minLength | 第i段最小长度 | 仅该段长度约束 |
| segmentBounds[i].maxLength | 第i段最大长度 | 仅该段长度约束 |
| segmentBounds[i].minDls | 第i段最小狗腿度 | 仅该段曲率约束；直段按0 |
| segmentBounds[i].maxDls | 第i段最大狗腿度 | 仅该段曲率约束；直段按0 |
| nativeOptions.inclination_bounds_deg[0] | 全轨迹井斜下限 | 改可行域 |
| nativeOptions.inclination_bounds_deg[1] | 全轨迹井斜上限 | 改可行域 |
| nativeOptions.max_segment_bend_deg | 单段最大弯曲角 | 改几何可行域 |
| nativeOptions.planned_survey_interval_m | 规划测斜输出间隔 | 越小输出点可能越多 |
| nativeOptions.planned_survey_max_step_m | 规划输出最大步长 | 越小输出点可能越多 |
| nativeOptions.optimization_cells_per_segment | 每段优化采样单元数 | 越大约束采样成本越高 |
| nativeOptions.optimization_offset_scan_step_m | 优化防碰扫描步长 | 越小防碰检查更多 |
| nativeOptions.scan_stations_per_arc | 每圆弧扫描点数 | 越大采样成本越高 |
| nativeOptions.collision_cells_per_arc（如配置存在） | 原生每弧防碰离散单元 | 越大检查更细、成本更高 |
| nativeOptions.obstacle_cylinders（原生扩展/旧快照） | 障碍圆柱集合；标准界面按邻井生成 | 更多障碍增大约束成本 |
| segmentBounds[i]原生length_m/dls_deg_per_30m/start_toolface_deg（如存在） | 对应段长度/狗腿度/工具面上下界 | 只进入该段约束；不改其他场景 |

动态ParameterFields展示已保存原生参数；旧快照可能把采样字段放在nativeOptions.solver下，界面兼容读取并保持对应别名。max_seconds_per_run隐藏，在线预算统一由工程字段处理。算法专用参数以当前实际目录为准，未被所选算法读取的参数不保证会生效。没有以取消安全约束或减少解析数据降低资源消耗。

## 5. 工程闭环配置

本栏目只保存automation/prediction；不顺带保存planning。开关控制真实事件/已积累待办的后续调度，保存本身不发布历史井重算。训练策略对话框使用独立井组策略接口；不随顶部“保存当前栏目”提交。

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| automation.enabled | 工程闭环总开关 | 启用后允许处理符合条件的待办，不重造配置事件 |
| automation.maxRetries | 现有失败作业最大重试次数 | 提高可能增加失败任务重试量 |
| automation.triggerEvents.VERSION_CHANGED | 允许正式轨迹版本变化事件 | 真实新增/修订版本才产生对应事件 |
| automation.triggerEvents.SCOPE_CHANGED | 允许工程关系/邻井范围变化事件 | 真实关系变化可在没有新测点时触发 |
| automation.triggerEvents.STARTUP | 允许初始化/缺失结果补全 | 无新数据时可处理尚未完成的初始化/修复 |
| automation.collisionEnabled | 数据发布后自动防碰 | 关闭不终止已运行计算 |
| automation.recalculateOnRevision | 真实复测/修订后重算 | 只针对修订事件，不是修改配置 |
| automation.eventBatchWindowMs | 合并事件时间窗 | 更短可能合并更少、真实事件任务更多 |
| automation.collisionMinimumNewSamples | 新增测点数门槛 | 更低允许更频繁防碰 |
| automation.collisionMinimumAdvanceM | 新进尺门槛 | 更低允许更频繁防碰 |
| automation.collisionMinimumIntervalSeconds | 防碰最短间隔 | 更短允许更频繁处理 |
| automation.predictionEnabled | 自动轨迹预测开关 | 后续符合条件的数据触发预测 |
| automation.predictionMinimumNewSamples | 预测新增测点门槛 | 更低允许更频繁预测 |
| automation.predictionMinimumAdvanceM | 预测新增进尺门槛 | 更低允许更频繁预测 |
| automation.predictionMinimumIntervalSeconds | 预测最短间隔 | 更短允许更频繁预测 |
| prediction.modelSource | 内置姿态/自定义模型来源 | 改后续推理实现 |
| prediction.modelVersionId | 选择自定义已登记模型版本 | 改后续预测，原结果不改 |
| prediction.activeRuntimeVersion | 内置模型仓库启用版本 | 改后续预测；模型激活不广播历史重算 |
| prediction.templateRuntimePath | 自定义推理适配器 | 改后续模型输入输出适配 |
| prediction.device | auto/cpu/cuda:0；内置模型固定CPU | 可改变CPU/GPU资源占用 |
| prediction.timeoutSeconds | 推理时限 | 更长允许占用更久 |
| prediction.trajectoryAssessment.enabledWindows | 启用N0/Nc/Np预测区间 | 远端区间包含前面的必要区间；更多预测可增加点数/防碰量 |
| prediction.sensorOffsetSource | BHA钻具组合/手动 | 决定零长段长度来源 |
| prediction.sensorOffsetM | 手动零长段长度 | 修改此输入自动切为手动；更长增加预测范围 |
| prediction.trajectoryAssessment.rodLengthM | 单根长度 | 以根数控制时影响实际预测长度 |
| prediction.trajectoryAssessment.controlMode | Nc以根数/长度控制 | 改控制区间换算方式 |
| prediction.trajectoryAssessment.controlRods | Nc根数 | 增大可增加预测区间 |
| prediction.trajectoryAssessment.controlLengthM | Nc米数 | 增大可增加预测区间 |
| prediction.trajectoryAssessment.trendMode | Np以根数/长度控制 | 改趋势区间换算方式 |
| prediction.trajectoryAssessment.trendRods | Np根数 | 增大可增加预测区间 |
| prediction.trajectoryAssessment.trendLengthM | Np米数 | 增大可增加预测区间；当前上限1000m |
| prediction.trajectoryAssessment.displayWindows | 预测图默认显示区间 | 只改展示；不改变预测区间或触发计算 |
| automation.trainingEnabled | 允许自动训练调度 | 可放行训练游标后已积累样本；不必等待保存之后再来新点 |
| prediction.autoIncrementalTraining | 内置姿态模型增量训练开关 | 后续预测/学习检查中按游标与阈值调度 |
| prediction.autoActivate | 验证通过后切换内置版本 | 改未来推理版本，原模型/结果保留 |
| prediction.minimumNewSamples | 内置模型新增测点阈值 | 更低可能更频繁训练并增加模型文件 |
| prediction.trainingIntervalSeconds | 内置模型训练检查间隔 | 更短更频繁检查；仍受数据/游标/活动任务约束 |
| prediction.alarmTone | 报警音色 | 只影响浏览器提示音 |
| 报警声音试听 | 本地播放预览 | 不创建业务报警或计算 |
| automation.alarmPositions | MEASURED/BIT/NC/NP评价范围 | 较远位置需包含前面位置/井段；取消不删除旧报警 |
| automation.alarmRules[position,level].popup | 对应位置×等级弹窗 | 只改变后续通知动作 |
| automation.alarmRules[position,level].sound | 对应位置×等级声音 | 只改变后续通知动作 |
| automation.alarmRules[position,level].autoReplan | 对应位置×等级是否自动规划 | 可能在真实新风险后创建规划任务，受总开关/连续命中/冷却约束 |
| automation.alarmRules[position,level].message | 提醒内容 | 不改变数值计算或历史报警记录 |
| automation.alarmMinimumLevel | 最低通知等级 | 改后续通知筛选 |
| automation.alarmTransitions | 首次/升级/降级/解除 | 改后续风险变化通知 |
| automation.maximumResultAgeSeconds | 真实追加数据时旧升级证据允许时限 | 0禁用；不能用于修订/参数/关系变化或用旧结果解除风险 |
| automation.replanningEnabled | 自动再规划总开关 | 只允许后续符合条件的风险触发 |
| automation.replanningConsecutiveResults | 连续风险命中次数 | 更小可能触发更频繁 |
| automation.replanningCooldownSeconds | 自动规划最短间隔 | 更短可能触发更频繁 |
| automation.replanningSources | 实钻/预测风险来源 | 改触发来源，不改规划约束 |

防碰新增点数、进尺和间隔门槛按原业务约束组合判断；关系变化/初始化属于独立事件路径，不能把所有事件都等同新增测点。预测窗口调整可能规范化同栏目报警范围，避免报警引用已关闭区间，不修改其他栏目。

独立增量训练对话框逐项：

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| enabled | 启用当前井组增量更新 | 同井眼已有游标时可使用已积累未训练样本；首次启用/换井通常以当前MD作基线 |
| trainOnRevision | 历史复测是否触发修订训练 | 修订可能读取较完整实测数据，成本高于短窗口增量 |
| autoActivate | 验证通过后启用新版本 | 只影响后续预测 |
| wellboreId / wellId | 选择实测来源井眼/关联井 | 只关联训练来源；不改井轨迹，活动训练中限制换井 |
| templateId | 增量训练适配器 | 需支持继续训练 |
| minimumNewSamples | 当前游标后新增点数门槛 | 更低可能增加训练频率 |
| intervalSeconds | 训练检查间隔 | 更短增加检查频率，不无条件造任务 |
| windowSize | 每次实测窗口点数 | 越大训练数据和内存可能更多 |
| epochs | 每次更新轮数 | 越大通常训练耗时更多 |
| learningRate | 优化学习率 | 改训练收敛/稳定性 |
| batchSize | 批大小 | 越大CPU/GPU峰值内存通常更多 |
| validationRatio | 验证集比例 | 改训练/验证样本划分 |
| replayRatio | 历史回放比例 | 改历史样本混合，可能增加训练成本 |
| maximumValidationLoss | 验证损失上限 | 控制新版本通过验收 |
| maximumRegressionRatio | 相对原模型允许退化倍数 | 控制新版本通过验收 |
| device | auto/cpu/cuda:0 | 改训练资源选择 |

## 6. 轨迹可视化

只更改渲染样式，不触发服务器扫描、重建协方差或模型训练。系统工程样式供二维/三维页面读取，当前账号浏览器私有样式可优先覆盖它；风险井段仍按风险等级着色。

| 参数 | 实际作用 | 后续资源影响 |
| --- | --- | --- |
| role | 参考井/邻井 | 指定样式对象，不改井身份或关系 |
| type | 实钻/设计/规划/预测轨迹 | 指定样式对象，不切换轨迹版本 |
| scope | 同类全部/指定井眼 | 限定样式目标 |
| wellboreIds | 指定井眼集合 | 只新增这些井的样式覆盖 |
| color | 线颜色 | 只渲染 |
| width | 线宽 | 只渲染 |
| dash | 实/虚/点/点划线 | 只渲染 |
| opacity | 不透明度 | 只渲染 |
| nodeSize | 设计/规划节点大小 | 只渲染 |
| grid.color | 网格颜色 | 只渲染 |
| grid.width | 网格线宽 | 只渲染 |
| 更新样式 | 更新选中对象草稿 | 需保存当前栏目持久化 |
| 恢复默认/恢复同类 | 删除对应样式覆盖 | 只恢复对应对象，不删轨迹 |
| 重置全部样式 | 清空工程样式覆盖草稿 | 需保存；不清空业务数据 |

样式本身不增加轨迹点数；浏览器同时展示大量既有轨迹/误差椭球仍会占内存/GPU，不能据样式保存无计算事件而承诺任意视图都零内存开销。

## 7. 系统运行配置：98个参数

本栏持久化/同步和前六栏不同，仍是完整快照协议。本轮审计保留现有运行配置行为并明确列出：保存写98行设置并递增修订；每个同步周期向已部署算法端点发快照；Java反复调用运行池配置；Python比较变更键、相同快照直接返回、仅受影响空闲池重建，restart项待重启，不取消在途业务。资源/定时参数本来就是多个功能共享的策略，不能承诺完全隔离吞吐影响。下表初始值为schema默认，**不是宣称当前生产实际值**。

### 计算服务请求并发

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `concurrency.connector` · 连接器读写并发请求数 | 12 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |
| `concurrency.ingest` · 实时数据归算并发请求数 | 8 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |
| `concurrency.collision` · 防碰评价并发请求数 | 2 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |
| `concurrency.planning` · 再规划接口并发请求数 | 2 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |
| `concurrency.parsing` · 文件解析接口并发请求数 | 2 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |
| `concurrency.prediction` · 模型预测并发请求数 | 4 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |
| `concurrency.screening` · 邻井初筛并发请求数 | 4 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |
| `concurrency.general` · 其他计算接口并发请求数 | 8 | 后续请求/热生效 | 仅对应请求通道准入；提高允许同时运行更多请求，降低不终止已接收请求。共享CPU/内存竞争可能影响其他通道。 |

### 再规划计算进程

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `planning.workers` · 同时运行的再规划任务数 | 2 | 相关计算池空闲后 | 全局同时规划任务上限；提高会增加规划进程与内存压力。 |
| `planning.raceWorkers` · 每个全部并行任务的求解器进程数 | 2 | 相关计算池空闲后 | 每个ALL任务同时竞争求解器数；提高会增加进程数；其余算法仍排队执行。 |
| `planning.numericThreads` · 每个数值计算进程的底层数学库线程数 | 1 | 相关计算池空闲后 | 每个数值进程数学库线程数；任务数×求解器进程数×此值会放大CPU竞争。 |
| `planning.startupSeconds` · 再规划计算进程启动最长等待时间 | 20 | 后续请求/热生效 | 规划进程启动等待预算；过短可能报启动失败，更长占用请求更久。 |

### 文件解析

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `parsing.workers` · 文件解析进程数 | 2 | 相关计算池空闲后 | 解析进程数；提高可增加CPU与每进程内存。 |
| `parsing.outstanding` · 文件解析在途任务上限 | 4 | 相关计算池空闲后 | 运行及已提交解析任务上限；提高可留存更多解析输入。 |
| `parsing.queueLimit` · 文件解析等待队列容量 | 256 | 后续请求/热生效 | 接口等待队列容量；提高允许更多等待请求与内存。 |
| `parsing.queueWaitSeconds` · 文件解析排队最长等待时间 | 180 | 后续请求/热生效 | 解析排队等待时间；过短可能拒绝繁忙请求。 |
| `parsing.recycleTasks` · 解析进程累计任务回收数 | 20 | 相关计算池空闲后 | 解析进程完成多少任务后回收；越大重建更少但单进程存活更长。 |
| `parsing.requestSeconds` · 单份文件解析最长执行时间（macOS） | 180 | 后续请求/热生效 | 单文件解析执行时限；提高允许复杂文件运行更久。 |
| `parsing.maxReplyMiB` · 单份文件解析结果大小上限（macOS） | 256 | 后续请求/热生效 | 解析完整结果体上限；提高允许更大内存结果，超限明确失败不截断。 |
| `parsing.wordSeconds` · 旧版Word解析与回写超时 | 120 | 后续请求/热生效 | 旧版Word解析与回写超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `parsing.wordHeapMiB` · 旧版Word解析程序堆内存上限 | 768 | 后续请求/热生效 | 旧Word转换程序最大堆；提高直接放宽该子进程内存上限。 |
| `parsing.convertSeconds` · Office格式转换超时 | 90 | 后续请求/热生效 | Office格式转换超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `parsing.ocrSeconds` · 单张图片文字识别超时 | 90 | 后续请求/热生效 | 单张图片文字识别超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `parsing.ocrCompileSeconds` · macOS文字识别组件编译超时 | 180 | 后续请求/热生效 | macOS文字识别组件编译超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `parsing.ocrProbeSeconds` · OCR语言包探测超时 | 10 | 后续请求/热生效 | OCR语言包探测超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |

### 预测与训练

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `prediction.workers` · 每个姿态模型的推理副本数 | 4 | 相关计算池空闲后 | 每个缓存模型的推理副本数；提高增加模型内存/并发。 |
| `prediction.cacheVersions` · 姿态模型缓存版本数 | 3 | 相关计算池空闲后 | 同时缓存的姿态模型版本数；提高增加内存。 |
| `prediction.waitSeconds` · 姿态模型副本最长等待时间 | 10 | 后续请求/热生效 | 等待可用推理副本时限；过短繁忙失败，更长等待请求存活更久。 |
| `training.queueEnabled` · 启用 Redis 训练队列 | True | 对应服务重启 | Redis训练队列开关；重启生效，须具备Redis，切换前保留已有队列业务约束。 |
| `training.queueRetries` · 训练队列最大重试次数 | 2 | 后续请求/热生效 | 现有训练队列失败重试次数；提高增加重试工作量。 |
| `training.gpuWaitSeconds` · GPU锁最长等待时间 | 0 | 后续请求/热生效 | 等待GPU锁时限；提高允许更长排队。 |
| `training.callbackRetries` · 训练回调最大尝试次数 | 8 | 后续请求/热生效 | 训练结果回调重试次数；只重试回调，不重跑成功训练。 |
| `training.callbackDelaySeconds` · 训练回调初始重试间隔 | 0.5 | 后续请求/热生效 | 回调初始退避间隔；短间隔增加失败时请求频率。 |
| `training.callbackMaxDelaySeconds` · 训练回调最大重试间隔 | 8 | 后续请求/热生效 | 回调退避间隔上限；改变失败通知重试节奏。 |
| `training.maxSeconds` · 训练任务默认最长运行时间 | 3600 | 后续请求/热生效 | 训练默认运行时限；模板声明可优先，仍受24小时既有上限。 |
| `training.callbackTimeoutSeconds` · 训练事件回调请求超时 | 3 | 后续请求/热生效 | 训练事件回调请求超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |

### 防碰计算资源

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `collision.bandWorkers` · 防碰区间并行线程数 | 8 | 后续请求/热生效 | 防碰区间线程并发；提高增加同任务CPU/内存竞争。 |
| `collision.boundWorkers` · 邻井包络并行线程数 | 4 | 后续请求/热生效 | 邻井包络线程并发；提高增加几何计算竞争。 |
| `collision.pairWorkers` · 井对防碰并行线程数 | 4 | 后续请求/热生效 | 井对扫描线程并发；提高增加同时扫描井对及内存。 |
| `collision.geometryPoints` · 邻井几何缓存及压缩轨迹最大测点数 | 200000 | 后续请求/热生效 | 轨迹几何内存缓存及压缩轨迹协议测点上限；提高允许更大轨迹输入/内存。 |
| `collision.geometryEntries` · 邻井几何缓存条数 | 256 | 后续请求/热生效 | 轨迹几何内存缓存条数；提高允许更多缓存，不限制SQLite扫描块。 |
| `collision.networkMiB` · 防碰汇总缓存大小 | 16 | 后续请求/热生效 | 防碰汇总内存缓存字节预算；提高允许更多RAM，不限制SQLite磁盘。 |
| `collision.networkEntries` · 防碰汇总缓存条数 | 32 | 后续请求/热生效 | 防碰汇总内存缓存条数；与字节预算同时约束。 |
| `collision.preparedMiB` · 防碰预计算轨迹缓存大小 | 128 | 后续请求/热生效 | 防碰预计算轨迹内存缓存预算；提高允许更多RAM，不限制SQLite磁盘。 |
| `collision.preparedEntries` · 防碰预计算轨迹缓存条数 | 128 | 后续请求/热生效 | 防碰预计算轨迹内存缓存条数；与字节预算同时约束。 |
| `collision.screeningShapes` · 邻井初筛形状缓存条数 | 8192 | 后续请求/热生效 | 算法邻井初筛形状缓存条数；提高允许更多内存。 |

### 文件连接器

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `connector.filesPerPoll` · 文件连接器每轮读取文件数 | 4 | 后续请求/热生效 | 文件连接器单轮读取数量；提高增加单轮解析/发布工作，但需有实际源内容变化。 |
| `connector.maxSources` · 单个连接器最大源文件数 | 50 | 后续请求/热生效 | 单连接器允许源文件总数；放宽后可处理更多真实文件。 |
| `connector.maxFileMiB` · 单个连接器源文件大小上限 | 8 | 后续请求/热生效 | 单源文件最大大小；提高允许更大输入和内存。 |
| `connector.maxWorkbookMiB` · 连接器工作簿解压大小上限 | 32 | 后续请求/热生效 | 工作簿解压大小上限；提高允许更大解压内存/临时内容。 |
| `connector.xmlSeconds` · WITSML结构校验进程超时 | 30 | 后续请求/热生效 | WITSML结构校验进程超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |

### 后端工作线程与缓存

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `scheduler.workers` · 后台定时调度线程数 | 8 | 后续请求/热生效 | 共享后台定时线程数；影响连接器、任务调度、通知等多个定时功能吞吐。 |
| `connector.workers` · 连接器工作线程数 | 8 | 后续请求/热生效 | 业务后端连接器工作池线程数；提高接入并行与数据库/HTTP压力。 |
| `automation.liveWorkers` · 实钻归算工作线程数 | 2 | 后续请求/热生效 | 实钻归算工作池线程数；提高同时归算任务数。 |
| `automation.collisionWorkers` · 后台防碰工作线程数 | 2 | 后续请求/热生效 | 后台防碰工作池线程数；提高同时防碰任务数。 |
| `automation.predictionWorkers` · 后台预测工作线程数 | 2 | 后续请求/热生效 | 后台预测工作池线程数；提高同时预测任务数。 |
| `automation.planningWorkers` · 后台规划与训练工作线程数 | 2 | 后续请求/热生效 | 规划和学习任务共享工作池线程数；明确同时影响这两个阶段。 |
| `events.snapshotWorkers` · 状态快照推送线程数 | 1 | 后续请求/热生效 | 状态快照推送线程数；影响连接浏览器的快照吞吐，不创建几何扫描。 |
| `events.workers` · 告警通知推送线程数 | 4 | 后续请求/热生效 | 告警通知线程数；影响通知推送吞吐。 |
| `screening.workers` · 邻井包络请求线程数 | 4 | 后续请求/热生效 | Java邻井包络请求池线程数；影响初筛请求并行。 |
| `screening.cacheEntries` · 邻井包络缓存条数 | 512 | 后续请求/热生效 | Java邻井包络缓存数量；提高允许更多内存条目。 |
| `stations.cacheEntries` · 每类归算与存储轨迹缓存条数 | 512 | 对应服务重启 | 原始测点和坐标归算两类缓存各自条数上限；提高放宽业务后端RAM。 |
| `stations.cachePoints` · 每类归算与存储轨迹缓存测点总数 | 1000000 | 对应服务重启 | 原始测点和坐标归算两类缓存各自测点总数上限；提高放宽RAM。 |

### 后端工作队列

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `connector.queueCapacity` · 连接器工作队列容量 | 128 | 对应服务重启 | 对应工作队列容量；提高允许更多待办驻留内存，重启生效；不凭空创建作业。 |
| `automation.queueCapacity` · 每类后台计算队列容量 | 64 | 对应服务重启 | 对应工作队列容量；提高允许更多待办驻留内存，重启生效；不凭空创建作业。 |
| `events.queueCapacity` · 告警通知队列容量 | 64 | 对应服务重启 | 对应工作队列容量；提高允许更多待办驻留内存，重启生效；不凭空创建作业。 |
| `screening.queueCapacity` · 邻井包络请求队列容量 | 128 | 对应服务重启 | 对应工作队列容量；提高允许更多待办驻留内存，重启生效；不凭空创建作业。 |

### 后端定时调度

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `automation.pollMs` · 自动任务与事件调度间隔 | 200 | 对应服务重启 | 自动任务与事件调度间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `automation.heartbeatMs` · 自动任务租约续期间隔 | 10000 | 对应服务重启 | 对应任务租约续期间隔；越短更多DB更新，不是几何扫描。 |
| `automation.reconcileMs` · 工程数据变更核对间隔 | 1000 | 对应服务重启 | 工程数据变更核对间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `events.alarmPollMs` · 告警通知补偿推送间隔 | 100 | 对应服务重启 | 告警通知补偿推送间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `events.pollMs` · 告警与状态推送间隔 | 1000 | 对应服务重启 | 告警与状态推送间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `connector.pollMs` · 连接器调度检查间隔 | 1000 | 对应服务重启 | 连接器调度检查间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `connector.heartbeatMs` · 连接器租约续期间隔 | 10000 | 对应服务重启 | 对应任务租约续期间隔；越短更多DB更新，不是几何扫描。 |
| `connector.cleanupMs` · 连接器异常记录清理间隔 | 86400000 | 对应服务重启 | 对应异常/过期暂存内容清理检查间隔；过长可能延后清理、暂存积累。 |
| `parsing.cleanupMs` · 暂存解析内容过期清理间隔 | 60000 | 对应服务重启 | 对应异常/过期暂存内容清理检查间隔；过长可能延后清理、暂存积累。 |
| `training.learningPollMs` · 增量训练调度间隔 | 10000 | 对应服务重启 | 增量训练调度间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `prediction.reconcileMs` · 内置模型任务核对间隔 | 10000 | 对应服务重启 | 内置模型任务核对间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `events.collectMs` · 数据异常日志同步间隔 | 30000 | 对应服务重启 | 数据异常日志同步间隔；缩短增加对应状态/事件/租约/游标检查频率，仍需真实待办或未完成业务；重启生效。 |
| `events.sseSeconds` · 告警推送连接有效期 | 300 | 后续请求/热生效 | 新建SSE连接有效期；短值增加续接频率，不重算轨迹。 |
| `automation.leaseSeconds` · 后台计算任务租约有效期 | 60 | 对应服务重启 | 对应任务租约有效期；过短可能误判任务失联，受至少3倍续期间隔校验；重启生效。 |
| `connector.leaseSeconds` · 连接器任务租约有效期 | 120 | 对应服务重启 | 对应任务租约有效期；过短可能误判任务失联，受至少3倍续期间隔校验；重启生效。 |

### 配置同步

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `runtime.syncSeconds` · 运行配置同步重试间隔 | 10 | 后续请求/热生效 | 配置同步/失败重试间隔；越短HTTP/DB控制检查更频繁，不等于扫描频率。 |

### 后端计算请求与缓存

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `http.connectSeconds` · 计算服务HTTP连接超时 | 10 | 对应服务重启 | 计算服务HTTP连接超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `http.validateSeconds` · 工程计算参数校验超时 | 15 | 后续请求/热生效 | 工程计算参数校验超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `http.reduceSeconds` · 轨迹归算请求超时 | 30 | 后续请求/热生效 | 轨迹归算请求超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `http.requestSeconds` · 普通计算请求超时 | 180 | 后续请求/热生效 | 普通计算请求超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `http.exportSeconds` · 计算结果导出超时 | 180 | 后续请求/热生效 | 计算结果导出超时；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `http.inspectSeconds` · 文件上传解析请求总等待时间 | 600 | 后续请求/热生效 | 文件上传解析请求总等待时间；提高允许此操作等待/执行更久，降低过多可能超时；不会发起无输入历史计算。 |
| `http.capacityRetries` · 计算资源繁忙最大重试次数 | 5 | 后续请求/热生效 | 计算资源繁忙重试次数；提高允许更多提交重试，非历史井广播。 |
| `http.confirmationSeconds` · 坐标归算确认缓存有效期 | 300 | 后续请求/热生效 | 坐标归算确认缓存复用期限；更长可保留结果更久，仍受条数限制。 |
| `http.confirmationEntries` · 坐标归算确认缓存条数 | 128 | 后续请求/热生效 | 坐标归算确认缓存条数；提高增加允许内存。 |
| `http.geometryEntries` · 轨迹几何校验缓存条数 | 256 | 后续请求/热生效 | 轨迹几何校验缓存条数；提高增加允许内存。 |
| `parsing.cacheMinutes` · 暂存解析内容有效期 | 30 | 后续请求/热生效 | 上传解析暂存有效期；更长允许更多暂存内容积累，并非永久业务数据保留期限。 |

### 连接协议资源上限

| 参数 | 初始默认 | 生效时机 | 实际影响/资源方向 |
| --- | --- | --- | --- |
| `connector.maxMessageMiB` · 连接器文本及ETP单消息大小上限 | 8 | 后续请求/热生效 | 文本/ETP单消息大小上限；提高允许更大解析对象。 |
| `connector.maxObjectMiB` · WITSML单对象大小上限 | 256 | 后续请求/热生效 | WITSML单对象大小上限；提高允许更大内存对象。 |
| `connector.etpChunkKiB` · ETP发送分块大小 | 512 | 后续请求/热生效 | ETP发送分块大小；影响协议分片/峰值缓冲，不能超过单消息上限。 |
| `connector.lisRecordKiB` · LIS逻辑记录大小上限 | 1024 | 后续请求/热生效 | LIS逻辑记录大小上限；提高允许更大记录。 |

关联校验保留：解析在途数≥解析进程数；回调最大间隔≥初始间隔；每轮文件数≤源文件上限；任务租约≥3倍续期间隔；ETP分块≤单消息上限。数值范围由schema校验，但单参数合法不代表所有高值组合都适合机器物理资源。运行配置不切换工程历史版本，也不修改原始井数据。

## 8. 本轮修复与实际回归范围



本轮修复：①前端差异补丁显式表达删除路径，恢复默认/跟随单位/移除目标可持久化；②后端删除路径限制当前栏目，null仍保留“禁用约束”等语义；③单个settings叶子深合并，不覆盖同模型其他参数，切模型/工具通过显式删除移除旧字段；④启用历史栏目先替换该栏目根对象，避免递归合并残留新增配置；⑤更新两处保存/事件说明。没有改计算公式、源轨迹、解析内容或资源策略。

- Java全量383项：359通过，24项条件跳过，失败/错误0；扩展模型切换/路径边界用例后定向4项再次通过。Java打包通过。

- 前端全量201项通过；生产构建通过。

- Python运行配置/缓存/地磁相关20项通过，12项按筛选未运行；仅使用隔离临时夹具。

- 可见浏览器在独立端口15178、18081、18001和独立数据库操作：钻具下垂误差0.2→0.21；测深ft覆盖保存再取消；参考井实钻样式恢复默认；偏离场景目标开启保存再关闭；颜色变更后启用历史可视化栏目。数据库9个新版本每次只变化一个预期叶子或子树，其他栏目值逐次一致；旧误差0.21仍保留。无CONFIG_CHANGED/MODEL_CHANGED事件、无自动作业、防碰任务或预测任务新增。

- 单个STARTUP事件属于独立实例初始化记录，测试自动总控关闭，未产生计算。单次接口返回后需等待异步保存结束再做下一步；对过快连续UI操作未当作有效验收证据。

- 独立数据库已DROP，测试进程已停止，新增业务测试文件物理删除。未修改Volve或鄂尔多斯真实实验井数据。

- 正式本地服务加载本轮修复后，前端5173、后端8080、算法8000健康检查及验证码直连/代理均返回200（验证码为JPEG）；57.05秒观察内事件、自动作业、防碰任务、预测任务数量增量均为0，工程配置版本仍为49。

- 未逐一执行所有98个运行参数的在线热切换，也未对62工具的1675误差幅值逐项跑数值扰动、训练/导入/报告全流程或长时间压力测试。逐项影响来自保存路径、消费者与原生元数据核对，不能替代所有组合的端到端验收。第七栏全量同步、SQLite容量上限缺失仍是明确限制。

前一轮历史批量重算清理和新增真实数据管线验收见 [配置隔离与清理记录](configuration-isolation-20261211.md)，属于前一轮证据，不冒充本轮重新执行。

本轮字段差异、计数、服务与测试证据见 [参数回归记录](configuration-parameter-regression-20261211.json)。

## 9. 主要核对入口



- [ruoyi-vue3/src/views/drilling/basic/ConfigPage.vue](../../ruoyi-vue3/src/views/drilling/basic/ConfigPage.vue)
- [ruoyi-vue3/src/utils/engineeringConfigPatch.js](../../ruoyi-vue3/src/utils/engineeringConfigPatch.js)
- [ruoyi-vue3/src/utils/engineeringErrorModels.js](../../ruoyi-vue3/src/utils/engineeringErrorModels.js)
- [ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringConfigPatch.java](../../ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringConfigPatch.java)
- [ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringConfigService.java](../../ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringConfigService.java)
- [ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringComputationConfig.java](../../ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringComputationConfig.java)
- [ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/AutomationCoordinator.java](../../ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/AutomationCoordinator.java)
- [ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/IncrementalLearningService.java](../../ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/IncrementalLearningService.java)
- [ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/RuntimeConfigurationService.java](../../ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/RuntimeConfigurationService.java)
- [ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/RuntimeParameters.java](../../ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/RuntimeParameters.java)
- [algorithm-server/app/shared/runtime_parameters.json](../../algorithm-server/app/shared/runtime_parameters.json)
- [algorithm-server/app/shared/runtime_configuration.py](../../algorithm-server/app/shared/runtime_configuration.py)
- [algorithm-server/app/adapters/welleng_reference.py](../../algorithm-server/app/adapters/welleng_reference.py)
- [algorithm-server/app/tasks/anticollision/evaluation.py](../../algorithm-server/app/tasks/anticollision/evaluation.py)
- [algorithm-server/app/tasks/anticollision/tool_parameters.py](../../algorithm-server/app/tasks/anticollision/tool_parameters.py)
- [algorithm-server/app/tasks/prediction/attitude_v1/runtime.py](../../algorithm-server/app/tasks/prediction/attitude_v1/runtime.py)
