"""Small, dependency-light report exporters for completed evaluation/planning tasks."""
from __future__ import annotations

from pathlib import Path
import json
import tempfile
import zipfile
import math
import os
import platform
from html import escape
from typing import Any


SECTION_LABELS = {'summary':'评价摘要','well_basic_info':'1. 井眼基本信息','anti_collision_scan':'1. 井轨道防碰扫描数据','anti_collision_safety_plot':'2. 邻井防碰安全系数示意图','anti_collision_network_plot':'3. 防碰井网水平投影图','configuration_and_audit':'参数与约束审计','source_versions':'数据来源与版本','planning_profile':'1. 井剖面设计表','planning_details':'井轨道设计明细表','profile_figure':'2. 定向井轨道剖面图','collision_profile':'防碰扫描明细','risk_segments':'风险井段','network_results':'井间关系与防碰结果','daily_alarms':'防碰日报明细','planning_segments':'规划分段参数','trajectory':'轨道数据','limitations':'使用说明'}
FIELD_LABELS = {'key':'字段','parameter':'参数','value':'数值','md':'MD (m)','neighbor_md':'邻井 MD (m)','center_distance':'中心距 (m)','horizontal_distance':'水平距 (m)','normal_distance':'法面距 (m)','sf':'分离系数 SF','risk_level':'风险等级','error_envelope_radius':'误差包络 (m)','net_distance':'净距 (m)','start_md':'起点 MD (m)','end_md':'终点 MD (m)','min_center_distance':'最小中心距 (m)','min_sf':'最小 SF','point_count':'测点数','neighbor_well_id':'邻井 ID','neighbor_survey_version_id':'邻井版本 ID','min_distance':'最小中心距 (m)','operating_sf':'最小 SF','operating_risk_level':'综合风险','reference_md':'正钻井 MD (m)','segment_no':'段号','segment_length':'段长 (m)','dogleg_deg_per_30m':'狗腿度 (°/30m)','toolface_deg':'工具面 (°)','toolface':'工具面 (°)','sliding_ratio':'滑动比例','composite_ratio':'复合比例','constraint_status':'约束状态','toolface_change_deg':'工具面变化 (°)','north':'N (m)','east':'E (m)','tvd':'TVD (m)','inclination':'井斜 (°)','azimuth':'方位 (°)','limitation':'说明'}
FIELD_LABELS.update({'normal_distance':'法面投影距 (m)','status':'计算状态','solver':'求解器','total_length':'轨迹总长度 (m)','terminal_error':'终端位置误差 (m)','target_error':'中靶误差 (m)','elapsed_seconds':'计算耗时 (s)','iterations':'迭代次数','constraint_violations':'未满足的约束','best_effort':'近似不可行方案','failure_reason':'失败原因','report_scope':'报告类型','solver_metadata':'求解信息','actual_solver':'实际求解器','engine':'数值引擎','objective':'优化目标','constraint_audit':'约束复核','feasible':'方案可行','position_error_m':'位置误差 (m)','inclination_error_deg':'井斜误差 (°)','azimuth_error_deg':'方位误差 (°)','tangent_direction_error_deg':'切向误差 (°)','minimum_scaled_constraint':'最小归一化约束裕量','minimum_sf':'最小分离系数 SF','sf_threshold':'分离系数阈值','sf_margin':'分离系数裕量','minimum_centerline_distance_m':'最小中心距 (m)','centerline_minimum_m':'中心距下限 (m)','centerline_margin_m':'中心距裕量 (m)','verification':'复核方法','input_versions':'输入测斜版本','reference_version':'正钻井版本','wellbore':'井眼','neighbors':'邻井版本','error_model':'误差模型','normal_distance_definition':'法面投影距定义','mode':'评价方法','interpolation_method':'轨迹插值方法','geometry_tolerance_m':'圆弧离散容差 (m)','date':'日期','total':'报警数量','alarm_id':'报警编号','well_code':'井号','well_name':'井名','wellbore_code':'井眼代码','wellbore_name':'井眼名','alarm_code':'报警类型','severity':'报警等级','message':'报警内容','created_at':'触发时间','acknowledged_by':'确认人','acknowledged_at':'确认时间','resolved_by':'解除人','resolved_at':'解除时间','popup_requested':'弹窗提示','sound_requested':'声音提示','replanning_job_id':'再规划任务编号','data_source':'数据来源','task_id':'评价任务编号'})

FIELD_LABELS.update({
    'screening':'邻井粗筛设置','method':'筛选方法','input_is_current':'输入数据是否为当前版本',
    'covered_survey_version_id':'已覆盖测斜版本编号','covered_through_md':'已覆盖至测深 (m)',
    'affected_md_range':'受影响测深范围 (m)','reused_md_ranges':'复用测深范围 (m)',
    'recomputed_md_ranges':'重算测深范围 (m)','incremental':'增量计算',
    'requested_from_md':'请求起始测深 (m)','requested_to_md':'请求终止测深 (m)',
    'reused_blocks':'复用数据块数','recomputed_blocks':'重算数据块数','dependency_checked':'依赖关系已校验',
    'neighbor_count':'邻井数量','candidate_count':'候选井对数量','prefiltered_count':'粗筛排除井对数量',
    'scanned_pair_count':'精细扫描井对数量','screened_pair_count':'粗筛井对数量',
    'candidate_pairs':'精细扫描邻井','candidate_well_ids':'精细扫描井号','screened_well_ids':'粗筛排除井号',
    'topology_warnings':'轨迹拓扑警告','min_distance_m':'最小中心距 (m)','horizontal_distance_m':'水平距 (m)',
    'thresholds':'防碰评价阈值','scan_step':'扫描步长 (m)','step':'扫描间距 (m)',
    'created_by':'创建人','operator':'操作人','record_id':'记录编号','record_key':'记录标识',
    'record_type':'记录类型','well_id':'井编号','well_group_id':'井组编号','survey_version_id':'测斜版本编号',
    'version_id':'版本编号','version_no':'版本号','source_name':'数据来源名称','title':'标题','name':'名称',
    'code':'编号','description':'描述','note':'备注','warnings':'警告','errors':'错误','count':'数量',
    'units':'单位','unit':'单位','enabled':'是否启用','passed':'是否通过','complete':'是否完成',
    'total_count':'总数','invalid_count':'无效记录数','duplicate_count':'重复记录数','missing_count':'缺失记录数',
    'error_count':'错误数量','warning_count':'警告数量','source':'数据来源','source_type':'来源类型',
    'source_version_id':'来源版本编号','version':'版本','timestamp':'时间戳','source_timestamp':'来源时间戳',
    'sequence':'序号','from_sequence':'起始序号','to_sequence':'终止序号','minimum':'最小值','maximum':'最大值',
    'mean':'平均值','median':'中位数','p95':'P95值','latitude':'纬度','longitude':'经度',
    'altitude':'高程 (m)','northing':'北坐标 (m)','easting':'东坐标 (m)','tvdss':'海平面垂深 (m)',
    'target':'目标','start':'起点','end':'终点','length':'长度 (m)','distance':'距离 (m)',
    'angle':'角度 (°)','factor':'系数','ratio':'比例','score':'评分','result':'结果','input':'输入',
    'output':'输出','detail':'详情','details':'明细','algorithm':'算法','model':'模型',
    'model_name':'模型名称','model_version':'模型版本','config_version':'配置版本','risk':'风险',
    'alarm_count':'报警数量','acknowledged':'已确认','resolved':'已解除','runs':'运行记录',
    'configuration':'配置','report':'报告','initialization':'初始化信息','stations':'测点'
})

VALUE_LABELS = {
    'COMPLETED':'已完成','INCOMPLETE':'未完成','SUCCESS':'成功','SUCCEEDED':'成功',
    'FAILED':'失败','ERROR':'错误','PENDING':'待处理','READY':'待提交','BUFFERED':'已缓存',
    'COMMITTED':'已提交','ACTIVE':'启用','ENABLED':'启用','DISABLED':'停用','OPEN':'待处理',
    'ACKNOWLEDGED':'已确认','RESOLVED':'已解除','RED':'红色','ORANGE':'橙色','YELLOW':'黄色',
    'GREEN':'绿色','SAFE':'安全','UNKNOWN':'未知','ACTUAL':'实钻','DESIGN':'设计','PLANNED':'规划',
    'PREDICTED':'预测','BOTH':'组合评价','ANTI_COLLISION_RED':'防碰红色报警',
    'ANTI_COLLISION_RISK':'防碰风险报警','PREDICTED_COLLISION':'预测防碰报警',
    'DESIGN_COLLISION_NOTICE':'设计防碰提示','DEVIATION_REPLANNING':'偏离再规划报警',
    'ANTI_COLLISION_NETWORK_REPORT':'全井网防碰报告','ANTI_COLLISION_DAILY_REPORT':'防碰日报',
    'TRAJECTORY_PLANNING_REPORT':'轨迹再规划报告'
}

FIELD_LABELS.update({
    'automation_job_id':'自动评价作业编号','automation_event_id':'自动评价事件编号',
    'closed_loop_seconds':'闭环处理耗时 (s)','transport_timing':'请求传输计时',
    'nearest_pair':'最近井对','screened_pairs':'粗筛排除井对','failed_pairs':'计算失败井对',
    'activation_state':'方案发布状态','operational_risk_level':'作业风险等级',
    'engineering_config_version':'工程配置版本','automatic_proposal':'自动生成方案',
    'timing':'耗时明细','scope':'计时范围','origin':'计时起点类型',
    'started_at_epoch_ms':'开始时间戳 (ms)','completed_at_epoch_ms':'完成时间戳 (ms)',
    'job_started_at_epoch_ms':'作业开始时间戳 (ms)','algorithm_seconds':'算法耗时 (s)',
    'algorithm_http_seconds':'算法请求耗时 (s)','input_preparation_seconds':'输入准备耗时 (s)',
    'queue_and_upstream_seconds':'排队及上游耗时 (s)','upstream_preparation_seconds':'上游准备耗时 (s)',
    'job_execution_seconds':'作业执行耗时 (s)','result_persistence_seconds':'结果保存耗时 (s)',
    'end_to_end_seconds':'端到端耗时 (s)','trigger_to_result_seconds':'触发至结果耗时 (s)',
    'unavailable_reason':'不可用原因','recovered_from_history':'由历史记录恢复',
    'gateway_preparation_seconds':'网关准备耗时 (s)','gateway_total_seconds':'网关总耗时 (s)',
    'diagnostics':'诊断信息','checked_segments':'已检查轨迹段数','interpolation':'插值方法',
    'evaluation_policy_version':'评价规则版本','evaluation_from_md':'评价起始测深 (m)',
    'from_md':'起始测深 (m)','to_md':'终止测深 (m)','reference_point':'正钻井最近点 (N/E/TVD, m)',
    'neighbor_point':'邻井最近点 (N/E/TVD, m)','neighbor_name':'邻井名称',
    'remark':'站点说明','apparent_horizontal_length':'视平移 (m)','dogleg':'狗腿度 (°/30m)',
    'red_sf':'红色分离系数阈值','orange_sf':'橙色分离系数阈值','yellow_sf':'黄色分离系数阈值',
    'red_distance':'中心距红线 (m)'
})
FIELD_LABELS.update({
    'evaluation_context':'评价参数快照','evaluation_scope':'评价范围','evaluation_state':'评价状态',
    'policy_version':'规则版本','defaults':'工程参数','neighbor_versions':'邻井测斜版本',
    'scope_hash':'输入快照校验码','alarm_positions':'报警位置','profiles_stored_separately':'扫描明细独立存储',
    'data_pending':'等待新数据','wellbore_id':'井眼编号','parent_wellbore_id':'母井眼编号',
    'reference_json':'井眼基准信息','create_time':'创建时间','update_time':'更新时间',
    'catalog_status':'目录状态','catalog_row_version':'目录修订号','engineering_status':'工程状态',
    'well_status':'井状态','purpose':'用途','actual_version_id':'实钻版本编号','design_version_id':'设计版本编号',
    'actual_quality_status':'实钻数据质量','design_quality_status':'设计数据质量',
    'block_id':'区块编号','block_code':'区块编码','block_name':'区块名称','well_group_name':'井组名称',
    'owner_well_group_id':'所属井组编号','context_well_group_id':'当前井组编号',
    'request_characters':'请求字符数','response_characters':'响应字符数',
    'http_round_trip_seconds':'HTTP 往返耗时 (s)','response_decode_seconds':'响应解析耗时 (s)',
    'request_serialization_seconds':'请求序列化耗时 (s)','persistence_breakdown':'保存耗时明细',
    'task_and_pairs_seconds':'任务及井对保存耗时 (s)','profile_blocks_seconds':'扫描数据块保存耗时 (s)',
    'alarms_seconds':'报警保存耗时 (s)','alarmPositions':'报警位置保存耗时 (s)',
    'alarmSources':'报警来源保存耗时 (s)','alarmTransitions':'报警变更保存耗时 (s)',
    'interval_candidate_pairs':'区间筛选候选段对数','range_m':'搜索范围 (m)',
    'total_segment_pairs':'轨迹段对总数','spatial_index':'空间索引方法','envelope_tests':'包络校验次数',
    'safe_distance_expansion':'安全距离扩展量 (m)','segment_length_m':'粗筛分段长度 (m)',
    'candidate_segment_pairs':'候选轨迹段对数','interval_algorithm':'区间筛选算法',
    'interval_axis':'区间筛选轴','uncertainty_expansion':'不确定度扩展量 (m)','kd_candidate_pairs':'空间索引候选段对数',
    'survey_models':'测斜误差模型','reference_radius':'正钻井误差半径 (m)','neighbor_radius':'邻井误差半径 (m)',
    'sf_reference_point':'分离系数对应正钻井点 (N/E/TVD, m)',
    'sf_neighbor_point':'分离系数对应邻井点 (N/E/TVD, m)','sf_neighbor_md':'分离系数对应邻井测深 (m)',
    'sf_reference_md':'分离系数对应正钻井测深 (m)','spacing':'井间距评价','separation_factor':'分离系数评价',
    'separation_factor_risk_level':'分离系数风险等级','spacing_risk_level':'井间距风险等级',
    'distance_d':'评价距离 (m)','reference_radius_method':'正钻井误差半径方法',
    'neighbor_radius_method':'邻井误差半径方法','distance_method':'距离评价方法','evaluations':'分项评价',
    'reused_ranges':'复用测深范围 (m)','recomputed_ranges':'重算测深范围 (m)',
    'normal':'法面距评价','horizontal':'水平距评价','redSf':'红色分离系数阈值',
    'orangeSf':'橙色分离系数阈值','yellowSf':'黄色分离系数阈值','redDistance':'中心距红线 (m)',
    'errorNetRatioOrange':'橙色净距比阈值','errorNetRatioYellow':'黄色净距比阈值',
    'origin_north':'起算北坐标 (m)','origin_east':'起算东坐标 (m)','origin_tvd':'起算垂深 (m)',
    'origin_md':'起算测深 (m)','wellhead_north':'井口北坐标 (m)','wellhead_east':'井口东坐标 (m)',
    'wellhead_n':'井口北坐标 (m)','wellhead_e':'井口东坐标 (m)','wellhead_tvd':'井口垂深 (m)',
    'coordinate_system':'坐标系','coordinate_system_text':'坐标系说明','coordinate_datum_name':'坐标基准名称',
    'north_reference':'方位基准','depth_datum':'深度基准','depth_datum_elevation_m':'深度基准高程 (m)',
    'meridian_convergence':'子午线收敛角 (°)','length_unit':'长度单位','angle_unit':'角度单位',
    'local_frame_id':'局部坐标系编号','local_frame_explicit':'局部坐标系已明确',
    'coordinates_are_offsets':'采用井口相对坐标','reference_status':'基准确认状态',
    'evaluation_eligibility':'评价准入状态','evaluation_message':'评价准入说明',
    'quality_status':'数据质量状态','source_review_status':'来源复核状态','trajectory_kind':'轨迹类别',
    'entity_kind':'井眼类型','version_policy':'邻井版本策略','included':'参与评价','usable':'数据可用',
    'relationship_confirmed':'邻井关系已确认','relationship_source':'邻井关系来源',
    'coordinate_compatible':'坐标系兼容','selection_dirty':'邻井选择待保存',
    'within_search_range':'位于搜索范围内','auto_candidate':'自动筛选候选井',
    'well':'归属井','well_group':'归属井组','block':'归属区块','basin':'盆地','oilfield':'油田',
    'well_type':'井型','well_category':'井类别','field':'油田','site':'井场','engineering':'工程信息',
    'uncertainty':'测量不确定度','errorModel':'误差模型','modelVersion':'模型版本','sf_method':'分离系数方法',
    'sfMethod':'分离系数方法','radius_method':'误差半径方法','radiusMethod':'误差半径方法',
    'uncertainty_model':'轨道不确定性模型','parameters':'测量误差参数','modelSource':'模型来源',
    'propagation_basis':'不确定度传播方法','reference_diameter_m':'正钻井直径 (m)',
    'neighbor_diameter_m':'邻井直径 (m)','radii_margin_m':'安全裕度 (m)',
    'sigma_pa_m':'独立位置误差标准差 (m)','curve_tolerance_m':'轨迹离散误差限 (m)',
    'ACTUAL':'实钻轨迹','DESIGN':'设计轨迹','PREDICTED':'预测轨迹','PLANNED':'规划轨迹',
    'REFERENCE':'正钻井','NEIGHBOR':'邻井','COLLISION':'防碰','DEVIATION':'偏离评价'
})
FIELD_LABELS.update({
    'accel_bias_mps2':'加速度计偏置 (m/s²)','accel_scale':'加速度计比例误差',
    'mag_bias_nt':'磁传感器偏置 (nT)','mag_scale':'磁传感器比例误差','sag_deg':'钻具下垂误差 (°)',
    'misalignment_x_deg':'X 向安装误差 (°)','misalignment_y_deg':'Y 向安装误差 (°)',
    'amid_constant_deg':'轴向磁干扰常数误差 (°)','amid_direction_deg':'轴向磁干扰方向误差 (°)',
    'declination_sigma_deg':'磁偏角标准差 (°)','dbh_deg_nt':'地磁方位误差系数 (°·nT)',
    'dip_sigma_deg':'磁倾角标准差 (°)','total_field_sigma_nt':'总磁场标准差 (nT)',
    'depth_random_m':'随机深度误差 (m)','depth_system_m':'系统深度误差 (m)',
    'depth_scale':'深度比例误差','depth_stretch_per_m':'深度拉伸系数 (1/m)',
    'b_total_nt':'总磁场强度 (nT)','dip_deg':'磁倾角 (°)','declination_deg':'磁偏角 (°)',
    'gravity':'重力加速度 (m/s²)','asz_divide_by_gravity':'轴向加速度计比例误差重力归一化',
    'k':'不确定度扩展系数 K','settings':'模型设置','native_model':'原生误差模型',
    'type':'类型','parameter_source':'参数来源','tool':'测量工具','_calculation_frame':'计算坐标基准',
    'reference':'正钻井基准','neighbor':'邻井参数','neighbor_well_name':'邻井名称'
})
VALUE_LABELS.update({
    'BLUE':'蓝色（安全）','NOT_APPLICABLE':'不适用','PROPOSED':'待确认','OUTDATED':'已过期',
    'MANUAL':'手动','AUTOMATIC':'自动','MANUAL_REQUEST':'手动请求','GATEWAY_RECEIVE':'网关接收',
    'CONNECTOR_RECEIVE':'连接器接收','EVENT':'事件触发','REPLANNING_TRIGGER':'再规划触发',
    'REQUEST_TO_RESULT_COMMIT':'请求发起至结果提交','TRIGGER_TO_RESULT_COMMIT':'触发至结果提交',
    'DATA_RECEIVED_TO_RESULT_COMMIT':'数据接收至结果提交','EVENT_TO_RESULT_COMMIT':'事件触发至结果提交',
    'EVENT_TO_TASK_FINISH':'事件触发至任务结束','minimum_curvature':'最小曲率法',
    'conservative-bound':'保守边界法','iscwsa_rev0':'ISCWSA Rev.0 协方差模型',
    'GRID_NORTH':'网格北','TRUE_NORTH':'真北','MAGNETIC_NORTH':'磁北',
    'ENGINEERING_DEFAULT':'工程配置','LOCAL':'局部坐标系','closest':'最近距离法',
    'major_axis_sum':'误差椭球长半轴之和','auto':'自动','CURRENT':'当前版本',
    'CONFIRMED':'已确认','UNCONFIRMED':'待确认','VALID':'有效','ELIGIBLE':'允许评价'
})

FIELD_LABELS.update({
    'evaluation_scope':'评价范围','evaluation_state':'评价结果时效','data_pending':'等待新数据',
    'profiles_stored_separately':'扫描明细独立存储','profile_blocks':'扫描数据块','profile_count':'扫描测点数',
    'evaluation_profile':'评价剖面','risk_segments':'风险井段','obstacle_cylinders':'防碰障碍圆柱体',
    'targets':'靶点','excluded_locators':'排除来源位置','bore_relationships':'井眼关联关系',
    'source_wells':'来源井信息','source_namespace':'来源命名空间','provider':'数据提供方','conflicts':'标识冲突',
    'neighbor_candidates':'邻井候选','grid':'网格参数','wellbores':'井眼设置',
    'customUnits':'自定义单位','fieldUnits':'字段单位','displayUnits':'显示单位',
    'basic':'基本信息','automation':'自动运行设置','planning':'规划设置','prediction':'预测设置',
    'deviation':'偏离评价设置','visualization':'图形设置','algorithm_options':'算法选项',
    'activeRuntimeVersion':'当前运行版本','engineVersion':'引擎版本','nativeOptions':'数值求解器选项',
    'allowFallback':'允许备用求解器','cache':'缓存设置','cacheTtlSeconds':'缓存有效期 (s)',
    'maxRetries':'最大重试次数','timeoutSeconds':'请求超时 (s)','taskTimeoutSeconds':'任务超时 (s)',
    'realtimeBudgetSeconds':'实时处理预算 (s)','realtimeExecutionTimeoutSeconds':'实时作业超时 (s)',
    'maximumResultAgeSeconds':'结果有效期 (s)','minimumNewSamples':'最小新增测点数',
    'collisionEnabled':'启用防碰评价','collisionMinimumAdvanceM':'防碰最小进尺 (m)',
    'collisionMinimumIntervalSeconds':'防碰最小间隔 (s)','collisionMinimumNewSamples':'防碰最小新增测点数',
    'predictionEnabled':'启用轨迹预测','predictionMinimumAdvanceM':'预测最小进尺 (m)',
    'predictionMinimumIntervalSeconds':'预测最小间隔 (s)','predictionMinimumNewSamples':'预测最小新增测点数',
    'predictionStep':'预测步长 (m)','popupAlarmEnabled':'启用弹窗报警','soundAlarmEnabled':'启用声音报警',
    'alertMinimumLevel':'报警最低等级','eventBatchWindowMs':'事件合并窗口 (ms)',
    'recalculateOnRevision':'版本修订后重算','triggerEvents':'触发事件','replanningEnabled':'启用再规划',
    'replanningDeviationEnabled':'启用偏离再规划','replanningConsecutiveResults':'再规划连续触发次数',
    'replanningCooldownSeconds':'再规划冷却时间 (s)','replanningMinimumLevel':'再规划最低风险等级',
    'replanningSources':'再规划触发来源','replanningTriggerMode':'再规划触发方式',
    'trainingEnabled':'启用模型训练','autoIncrementalTraining':'启用增量训练','trainingIntervalSeconds':'训练间隔 (s)',
    'trajectoryAssessment':'轨迹评价设置','trajectoryMode':'轨迹组合','trajectory_mode':'轨迹组合',
    'arc_segment_model':'圆弧段计算模型','branch_evaluation':'分支轨迹评价',
    'collisionConstraint':'防碰约束','collision_scene_method':'防碰场景判别方法',
    'evaluationMode':'评价方法','distanceMethod':'距离评价方法','scanStep':'扫描步长 (m)',
    'screening_method':'粗筛方法','neighborMode':'邻井选择方式','neighborScreeningMethod':'邻井粗筛方法',
    'neighborScreeningSegmentLengthM':'邻井粗筛分段长度 (m)','neighborManualSearchRadiusM':'邻井手动搜索半径 (m)',
    'manual_search_radius_m':'手动搜索半径 (m)','candidate_search_radius_m':'候选搜索半径 (m)',
    'neighborSearchMarginM':'邻井搜索裕量 (m)','referenceDiameterM':'正钻井直径 (m)',
    'neighborDiameterM':'邻井直径 (m)','radiiMarginM':'误差半径裕量 (m)','sigmaPaM':'位置误差标准差 (m)',
    'curveToleranceM':'圆弧离散容差 (m)','uncertainty_origin_md':'不确定度起算测深 (m)',
    'centerline_min_distance_m':'中心距下限 (m)','centerline_buffer_m':'中心距优化裕量 (m)',
    'minimumSf':'分离系数下限','physical_clearance':'井眼物理净距 (m)',
    'maxIterations':'最大迭代次数','maxiter':'最大迭代次数','max_function_evaluations':'最大函数评价次数',
    'feasibility_max_nfev':'可行性求解最大评价次数','max_seconds_per_run':'单次求解时限 (s)',
    'initial_search_attempts':'初始搜索次数','optimization_starts':'优化初始点数量',
    'optimization_cells_per_segment':'每段优化网格数','optimization_offset_scan_step_m':'偏移扫描步长 (m)',
    'optimization_sf_buffer':'分离系数优化裕量','optimization_target_radius_m':'目标搜索半径 (m)',
    'random_seed':'随机种子','retain_feasible_iterates':'保留可行迭代结果',
    'rhobeg':'初始信赖域半径','gtol':'梯度收敛容差','tol':'求解收敛容差',
    'max_segment_bend_deg':'分段最大弯曲角 (°)','scan_stations_per_arc':'每圆弧扫描测点数',
    'segmentCount':'轨迹段数','n_segments':'轨迹段数','segment':'轨迹段','segmentBounds':'分段约束',
    'minLength':'最小段长 (m)','maxLength':'最大段长 (m)','minSegmentLength':'最小段长 (m)',
    'maxSegmentLength':'最大段长 (m)','maxSegmentLengthM':'最大段长 (m)',
    'minDls':'最小狗腿度 (°/30m)','maxDls':'最大狗腿度 (°/30m)',
    'minDoglegDegPer30m':'最小狗腿度 (°/30m)','maxDoglegDegPer30m':'最大狗腿度 (°/30m)',
    'maxToolfaceChangeDeg':'最大工具面变化 (°)','maxInclinationRateDegPer30m':'最大井斜变化率 (°/30m)',
    'minInclinationRateDegPer30m':'最小井斜角变化率 (°/30m)','minAzimuthRateDegPer30m':'最小方位角变化率 (°/30m)',
    'maxAzimuthRateDegPer30m':'最大方位变化率 (°/30m)','doglegIntervalM':'狗腿度基准间距 (m)',
    'slidingCurvatureDegPer30m':'滑动曲率 (°/30m)','compositeCurvatureDegPer30m':'复合曲率 (°/30m)',
    'inclination_bounds_deg':'井斜角范围 (°)','inclinationToleranceDeg':'井斜容差 (°)',
    'azimuthToleranceDeg':'方位容差 (°)','constrainAttitude':'约束终端姿态','constraintMode':'约束模式',
    'controlRods':'控制钻杆数','trendRods':'趋势钻杆数','rodLengthM':'钻杆长度 (m)',
    'sensorOffsetM':'测量仪器偏移 (m)','followTargetType':'跟随目标类型',
    'targetConstraints':'目标约束','targetToleranceM':'目标位置容差 (m)',
    'target_deviation_limits_m':'目标偏离限值 (m)','target_metadata':'目标点元数据',
    'target_plane_azimuth_deg':'靶面方位 (°)','target_plane_inclination_deg':'靶面倾角 (°)',
    'target_position_method':'目标位置计算方法','boxFirstTargetLastSegment':'矩形靶首点末段约束',
    'roundTargetLastSegment':'圆靶末段约束','horizontal_box_distance_m':'矩形靶水平距离 (m)',
    'initialVerticalEnabled':'启用首直井段','initialVerticalMinimumM':'首直井段最小长度 (m)',
    'planned_survey_interval_m':'设计测斜间距 (m)','planned_survey_max_step_m':'设计测斜最大步长 (m)',
    'surfaceDefaults':'地面参数默认值','geomagneticReference':'地磁参考参数','quantityUnits':'工程量单位',
    'project_name':'项目名称','project_group':'项目分组','source_project':'来源项目',
    'administrative_location':'行政位置','location':'位置','operator_name':'作业单位','engineer':'工程师',
    'development_block':'开发区块','geological_structure':'地质构造','structural_position':'构造位置',
    'formation':'地层','drilling_purpose':'钻井目的','design_basis':'设计依据','completion_status':'完井状态',
    'parent_wellbore':'主井眼','has_actual':'包含实钻数据','instrument_status':'仪器状态','device':'设备',
    'site_kind':'井场类型','usage_state':'使用状态','coordinate_group':'坐标分组','crs':'坐标参考系统',
    'change_reason':'变更原因','confirmed':'已确认','confirmed_at':'确认时间','confirmed_by':'确认人',
    'source_format':'来源格式','source_row':'来源行号','source_column':'来源列名',
    'source_reference':'来源基准','source_north_reference':'来源方位基准','source_phase':'来源阶段',
    'source_engineering_basic':'来源工程基本信息','source_business_identity':'来源业务标识',
    'business_cleaning':'业务数据清洗','business_parser_version':'业务解析版本','business_revision':'业务修订版本',
    'identity_evidence':'标识提取依据','survey_metadata_evidence':'测斜元数据依据','evidence':'来源依据',
    'extracted_reference':'提取的基准参数','excluded_semantic_types':'排除的内容类型',
    'directory_well':'目录井名','directory_wellbore':'目录井眼名','filename_well':'文件井名',
    'import_mode':'导入方式','original_preserved':'保留原始文件','workbook_sheets':'工作表清单',
    'document_purpose':'文档用途','document_role':'文档类型','document_roles':'文档类型清单',
    'engineering_table_role':'工程表格类型','subject_basic_form':'工程基本信息表',
    'templateRuntimePath':'模板运行路径','dependency':'数据依赖','locator':'来源位置',
    'outcome_name':'成果名称','phase':'作业阶段','raw_value':'原始值','series_name':'数据系列名称',
    'styles':'图形样式','label':'标签','text':'文字','line':'线条','color':'颜色',
    'ellipsoidColor':'误差椭球颜色','dash':'线型','width':'线宽','opacity':'透明度',
    'nodeSize':'节点大小','planes':'投影面','vertical':'垂直剖面','scenarios':'工程场景',
    'thresholdM':'阈值 (m)',
    'reused_network':'复用井网结果','stop_reason':'停止原因','solver_converged':'求解已收敛',
    'solver_success':'求解器成功','feasible_solution':'已获得可行解','global_optimum_proven':'全局最优已证明',
    'iteration_limit_reached':'达到迭代次数上限','time_limit_reached':'达到求解时限',
    'function_evaluation_limit_reached':'达到函数评价次数上限','plan_id':'规划方案编号',
    'algorithm_total_seconds':'算法总耗时 (s)','algorithm_wall_seconds':'算法实际耗时 (s)',
    'algorithm_parallel_total_seconds':'算法并行总耗时 (s)','execution_total_seconds':'执行总耗时 (s)',
    'timing_breakdown':'耗时分项','total_seconds':'总耗时 (s)','preparation_seconds':'准备耗时 (s)',
    'initialization_seconds':'初始化耗时 (s)','geometric_fit_seconds':'几何拟合耗时 (s)',
    'optimization_seconds':'优化累计耗时 (s)','optimization_wall_seconds':'优化实际耗时 (s)',
    'feasibility_construction_seconds':'可行解构造耗时 (s)','feasibility_restoration_seconds':'可行性恢复耗时 (s)',
    'restoration_seconds':'恢复耗时 (s)','validation_seconds':'验证耗时 (s)',
    'validation_and_restoration_seconds':'验证及恢复耗时 (s)',
    'coarse_constraint_validation_and_control_seconds':'粗约束验证及控制耗时 (s)',
    'final_1m_verification_seconds':'最终一米间距复核耗时 (s)','final_verification_seconds':'最终复核耗时 (s)',
    'collision_result_adaptation_seconds':'防碰结果转换耗时 (s)','collision_review_seconds':'防碰复核耗时 (s)',
    'post_planning_response_seconds':'规划结果整理耗时 (s)','result_serialization_seconds':'结果序列化耗时 (s)',
    'worker_json_serialization_seconds':'求解进程序列化耗时 (s)','trajectory_table_seconds':'轨道表生成耗时 (s)',
    'max_wait_seconds':'最大等待时间 (s)','timeout_seconds':'超时时间 (s)',
    'assessment_basis':'评价依据','attempt':'尝试序号','attempts':'尝试记录','history':'迭代记录',
    'iteration':'迭代序号','index':'序号','stage':'阶段','run':'运行序号','execution':'执行信息',
    'reason':'原因','check':'检查项','coarse_check':'粗筛复核','final_check':'最终复核',
    'geometry_check':'几何复核','implementation':'实现版本','policy':'评价策略',
    'initial_total_length_m':'初始轨迹总长 (m)','final_total_length_m':'最终轨迹总长 (m)',
    'nfev':'函数评价次数','objective_calls':'目标函数调用次数','shooting_evaluations':'打靶求解评价次数',
    'projected_gradient':'投影梯度','parallel_algorithms':'并行算法','parallel_worker_limit':'并行进程上限',
    'shared_across_algorithms':'算法间共享','solver_selection':'求解器选择','selection':'候选方案选择',
    'selected_candidate':'选定候选方案','selected_candidate_solver_success':'候选求解器成功',
    'selected_solver':'选定求解器','selected_source':'选定结果来源','selected_scene':'选定工程场景',
    'raw_candidate_controls_normalized':'原始候选归一化控制量',
    'retained_candidate_controls_normalized':'保留候选归一化控制量',
    'drilling_response_audit':'钻进响应审计','rate_audit':'角度变化率审计',
    'minimum_inclination_rate_deg_per_30m':'最小井斜角变化率','minimum_azimuth_rate_deg_per_30m':'最小方位角变化率',
    'inclination_minimum_limit':'井斜角变化率下限','azimuth_minimum_limit':'方位角变化率下限',
    'scene':'工程场景','scene_audit':'工程场景审计','requires_adjustment':'需要调整',
    'target_position_audit':'目标位置审计','segment_variable_bounds_satisfied':'分段变量满足边界约束',
    'default_segment_bounds':'默认分段边界','segment_bounds':'分段边界',
    'start_toolface_deg':'起点工具面 (°)','length_m':'长度 (m)','zero_length_m':'零长度容差 (m)',
    'dls_deg_per_30m':'狗腿度 (°/30m)','max_dls_deg_per_30m':'最大狗腿度 (°/30m)',
    'maximum_dls_deg_per_30m':'最大狗腿度 (°/30m)',
    'sliding_curvature_deg_per_30m':'滑动曲率 (°/30m)',
    'composite_curvature_deg_per_30m':'复合曲率 (°/30m)',
    'sliding_length_m':'滑动钻进长度 (m)','composite_length_m':'复合钻进长度 (m)',
    'control_rods':'控制钻杆数','trend_rods':'趋势钻杆数','rod_length_m':'钻杆长度 (m)',
    'maximum_azimuth_rate_deg_per_30m':'最大方位变化率 (°/30m)',
    'maximum_inclination_rate_deg_per_30m':'最大井斜变化率 (°/30m)',
    'maximum_segment_bend_deg':'轨迹段最大弯曲角 (°)',
    'maximum_inclination_deg':'最大井斜角 (°)','minimum_inclination_deg':'最小井斜角 (°)',
    'inclination_deg':'井斜角 (°)','azimuth_deg':'方位角 (°)',
    'inclination_tolerance_deg':'井斜角容差 (°)','azimuth_tolerance_deg':'方位角容差 (°)',
    'bit_md':'钻头测深 (m)','last_measured_md':'最新测点测深 (m)',
    'control_end_md':'控制井段终点测深 (m)','trend_end_md':'趋势井段终点测深 (m)',
    'collision_evaluated_from_md':'防碰复核起始测深 (m)',
    'collision_evaluated_to_md':'防碰复核终止测深 (m)',
    'collision_cells_per_arc':'每圆弧防碰网格数','collision_constraint':'防碰约束',
    'collision_risk':'防碰风险','centerline_details':'中心距复核明细','separation_details':'分离系数复核明细',
    'refined_segment_pairs':'精细扫描轨迹段对数','verified_step_m':'复核步长 (m)',
    'curve_step_m':'圆弧离散步长 (m)','curve_error_bound_m':'圆弧离散误差限 (m)',
    'distance_lower_bound_m':'距离保守下界 (m)','distance_m':'距离 (m)',
    'maximum_distance_m':'目标容差 (m)','terminal_distance_m':'轨迹终点与靶点距离 (m)',
    'intersection_distance_m':'入靶点与靶点距离 (m)','entry_distance_m':'入靶点与靶点距离 (m)',
    'extension_m':'终点至入靶点延长距离 (m)','intersection_tolerance_m':'入靶点距离容差 (m)',
    'target_intersection_status':'入靶点状态',
    'nearest_channel_distance_m':'最近轨道通道距离 (m)',
    'terminal_deviations_m':'终端偏离量 (m)','position_error_components_m':'位置误差分量 (m)',
    'delta_north_m':'北坐标增量 (m)','delta_east_m':'东坐标增量 (m)','delta_tvd_m':'垂深增量 (m)',
    'north_difference_m':'北坐标差值 (m)','east_difference_m':'东坐标差值 (m)','tvd_difference_m':'垂深差值 (m)',
    'lateral_component_m':'横向偏离分量 (m)','normal_inclination_component_m':'法面井斜方向分量 (m)',
    'position_m':'位置坐标 (m)','position_mode':'位置约束方式','position_tolerance_m':'位置容差 (m)',
    'value_m':'数值 (m)','threshold_m':'阈值 (m)','horizon_m':'评价范围 (m)',
    'design':'设计轨迹','predicted':'预测轨迹','design_endpoint':'设计轨迹终点',
    'predicted_endpoint':'预测轨迹终点','prediction_window':'预测窗口',
    'projection_design':'设计轨迹投影','projection_trend_extended':'趋势延伸投影',
    'normal_trend_extended':'趋势延伸法面投影','plane_samples':'投影面采样',
    'planned_chord_index':'规划轨迹弦段序号','offset_chord_index':'邻井轨迹弦段序号',
    'exceeded':'超过限值','exceeded_planes':'超过限值的投影面','entry':'入靶点',
    'closure_azimuth':'闭合方位 (°)','closure_distance':'闭合距 (m)',
    'horizontal_length':'水平位移 (m)','dogleg_angle':'狗腿角 (°)','curvature':'曲率 (1/m)',
    'full_trajectory_rows':'完整轨道表','planning_details':'井轨道设计明细表',
    'realtime_response':'实时响应信息','_display_units':'显示单位'
})

VALUE_LABELS.update({
    'FEASIBLE_NOT_CONVERGED':'已获得可行解，尚未收敛','CONVERGED':'已收敛',
    'ITERATION_LIMIT':'达到迭代次数上限','TIME_LIMIT':'达到求解时限',
    'PASS':'通过','FAIL':'未通过','SPACING':'井间距评价','SEPARATION_FACTOR':'分离系数评价',
    'LOCAL_ENU':'局部东—北—垂向坐标系','WELLHEAD':'井口基准','NOT_RECORDED':'未记录',
    'HISTORICAL':'历史记录','kd_tree':'KD 树空间索引','sweep_and_prune':'区间排序筛选',
    'none_horizontal_projection':'水平投影无需区间轴','major_axis':'误差椭球长半轴',
    'precise-adaptive':'自适应精细扫描','wellpath-minimum-curvature':'最小曲率轨迹模型'
})

def _field_label(key, section=None):
    if section == 'daily_alarms' and key == 'status':return '处理状态'
    if section in {'planning_profile', 'planning_details', 'trajectory'}:
        return {
            'remark': '站点说明', 'md': '测深（m）', 'inclination': '井斜角（°）',
            'azimuth': '方位角（°）', 'tvd': '垂深（m）', 'north': '北坐标（m）',
            'east': '东坐标（m）', 'apparent_horizontal_length': '视平移（m）',
            'dogleg': '狗腿度（°/30m）', 'dogleg_deg_per_30m': '狗腿度（°/30m）',
            'toolface': '工具面（°）', 'toolface_deg': '工具面（°）',
            'sliding_ratio': '滑动比例', 'composite_ratio': '复合比例',
        }.get(key, FIELD_LABELS.get(key,key))
    return FIELD_LABELS.get(key,key)

def _parameter_label(path):
    import re
    return ' / '.join(FIELD_LABELS.get(re.sub(r'\[\d+\]','',key),re.sub(r'\[\d+\]','',key))+''.join(re.findall(r'\[\d+\]',key)) for key in path.split('.'))


def _safe_value(value: Any) -> str:
    if value is None:return ''
    if isinstance(value,bool):return '是' if value else '否'
    if isinstance(value,float):return format(value,'.8g')
    if isinstance(value,str):return VALUE_LABELS.get(value,value)
    if isinstance(value,(list,tuple)):return '；'.join(_safe_value(item) for item in value)
    return json.dumps(value,ensure_ascii=False) if isinstance(value,dict) else str(value)


def _finite(value: Any) -> bool:
    try:return value is not None and math.isfinite(float(value))
    except (TypeError,ValueError):return False


def _office_title(title: str) -> str:
    """Return a readable office title when the headless renderer lacks CJK glyphs."""
    return title


def _structured_sections(payload: dict[str, Any]) -> list[tuple[str, list[str], list[list[Any]]]]:
    """Return stable tabular sections for office reports.

    The scalar summary remains useful for integrations, while these sections
    make the exported artefacts auditable by an engineer without opening the
    raw JSON response.
    """
    # Keep the first page useful as a summary.  Large repeated arrays belong in
    # their own tables; serialising them into one ``value`` cell makes Word wrap
    # JSON at every character and produces an unreadable report.
    repeated_keys = {
        "profile", "planning_profile", "planning_details", "reference", "risk_segments", "segments", "trajectory", "observations",
        "results", "pairs", "metric_summaries", "per_well_summaries", "limitations", "collision_evaluation", "solver_metadata", "error_model", "input_versions", "reference_version", "wellbore", "neighbors", "report_sections", "daily_alarms",
    }
    sections: list[tuple[str, list[str], list[list[Any]]]] = [
        (
            "summary",
            ["key", "value"],
            [[FIELD_LABELS.get(key,key), _safe_value(value)] for key, value in payload.items() if key not in repeated_keys and not isinstance(value,(dict,list,tuple))],
        )
    ]
    if payload.get('report_scope') in {'ANTI_COLLISION_NETWORK_REPORT','ANTI_COLLISION_DAILY_REPORT'}:
        snapshot=_anticollision_snapshot(payload)
        rows=_anticollision_scan_rows(snapshot)
        sections=[]
        if payload.get('report_scope')=='ANTI_COLLISION_DAILY_REPORT':
            sections.append(('well_basic_info',['parameter','value'],_collision_report_context(snapshot,len(snapshot['collision_evaluation']['pairs']),sum(len(pair['profile']) for pair in snapshot['collision_evaluation']['pairs']))))
        sections.extend([
            ('anti_collision_scan',COLLISION_COLUMNS,[[row.get(key) for key in COLLISION_COLUMNS] for row in rows]),
            ('anti_collision_safety_plot',['neighbor_name','distance_method','md','sf'],[]),
            ('anti_collision_network_plot',['neighbor_name','north','east'],[]),
        ])
        if payload.get('report_scope')=='ANTI_COLLISION_NETWORK_REPORT' and isinstance(payload.get('results'),(list,tuple)):
            results=payload['results']
            columns=['neighbor_well_id','neighbor_survey_version_id','min_distance','operating_sf','operating_risk_level','reference_md','neighbor_md']
            sections.append(('network_results',columns,[[row.get(key) for key in columns] for row in results if isinstance(row,dict)]))
        return sections
    metadata=[]
    sources=[]
    def flatten(value, prefix='', destination=None):
        destination = metadata if destination is None else destination
        if isinstance(value,dict):
            for key,item in value.items():
                flatten(item,f'{prefix}.{key}' if prefix else key,destination)
        elif isinstance(value,(list,tuple)):
            if value and all(not isinstance(item,(dict,list,tuple)) for item in value):
                destination.append([_parameter_label(prefix),_safe_value(value)])
            else:
                for i,item in enumerate(value):flatten(item,f'{prefix}[{i}]',destination)
        elif isinstance(value,(str,int,float,bool)) or value is None:
            destination.append([_parameter_label(prefix),value])
    structured_roots = {'profile','planning_profile','risk_segments','segments','trajectory','results','pairs','daily_alarms','limitations','report_sections','collision_evaluation'}
    source_roots = {'wellbore','reference','input_versions','reference_version','neighbors','input_snapshot'}
    for key,value in payload.items():
        if key in structured_roots or not isinstance(value,(dict,list,tuple)):
            continue
        flatten(value,key,sources if key in source_roots else metadata)
    if metadata:sections.append(('configuration_and_audit',['parameter','value'],metadata))
    if sources:sections.append(('source_versions',['parameter','value'],sources))
    collision=payload.get('collision_evaluation')
    if isinstance(collision,dict):
        sections.extend((name,headers,rows) for name,headers,rows in _structured_sections(collision) if name in ('network_results','risk_segments','collision_profile'))
    profile = payload.get("profile")
    if isinstance(profile, (list, tuple)) and profile:
        columns = ["md", "neighbor_md", "center_distance", "sf", "risk_level"]
        sections.append(("collision_profile", columns, [[row.get(column) for column in columns] for row in profile if isinstance(row, dict)]))
    risk_segments = payload.get("risk_segments")
    if isinstance(risk_segments, (list, tuple)) and risk_segments:
        columns = ["start_md", "end_md", "risk_level", "min_center_distance", "min_sf", "point_count"]
        sections.append(("risk_segments", columns, [[row.get(column) for column in columns] for row in risk_segments if isinstance(row, dict)]))
    results = payload.get("results")
    if isinstance(results, (list, tuple)) and results:
        columns = ["neighbor_well_id", "neighbor_survey_version_id", "min_distance", "operating_sf", "operating_risk_level", "reference_md", "neighbor_md"]
        sections.append(("network_results", columns, [[row.get(column) for column in columns] for row in results if isinstance(row, dict)]))
    daily_alarms = payload.get("daily_alarms")
    if isinstance(daily_alarms, (list, tuple)) and payload.get('report_scope') not in {'ANTI_COLLISION_NETWORK_REPORT','ANTI_COLLISION_DAILY_REPORT'}:
        columns = ["alarm_id", "well_code", "well_name", "wellbore_code", "wellbore_name", "alarm_code", "severity", "status", "message", "created_at", "acknowledged_by", "acknowledged_at", "resolved_by", "resolved_at", "popup_requested", "sound_requested", "replanning_job_id", "data_source", "task_id"]
        sections.append(("daily_alarms", columns, [[row.get(column) for column in columns] for row in daily_alarms if isinstance(row, dict)]))
    segments = payload.get("segments")
    if isinstance(segments, (list, tuple)) and segments:
        columns = ["segment_no", "start_md", "end_md", "segment_length", "dogleg_deg_per_30m", "toolface_deg", "sliding_ratio", "composite_ratio", "constraint_status", "toolface_change_deg"]
        sections.append(("planning_segments", columns, [[row.get(column) for column in columns] for row in segments if isinstance(row, dict)]))
    planning_profile = payload.get("planning_profile")
    if isinstance(planning_profile, (list, tuple)) and planning_profile:
        columns = ["remark", "md", "inclination", "azimuth", "tvd", "north", "east", "apparent_horizontal_length", "dogleg", "toolface", "sliding_ratio", "composite_ratio"]
        sections.append(("planning_profile", columns, [[row.get(column) for column in columns] for row in planning_profile if isinstance(row, dict)]))
    details = payload.get("planning_details")
    if isinstance(details, (list, tuple)) and details:
        columns = ["remark", "md", "inclination", "azimuth", "tvd", "north", "east", "apparent_horizontal_length", "dogleg", "toolface", "sliding_ratio", "composite_ratio"]
        sections.append(("planning_details", columns, [[row.get(column) for column in columns] for row in details if isinstance(row, dict)]))
    trajectory = payload.get("trajectory")
    if isinstance(trajectory, (list, tuple)) and trajectory:
        columns = ["md", "north", "east", "tvd", "inclination", "azimuth", "dogleg_deg_per_30m", "toolface"]
        sections.append(("trajectory", columns, [[row.get(column) for column in columns] for row in trajectory if isinstance(row, dict)]))
    limitations = payload.get("limitations")
    if isinstance(limitations, (list, tuple)) and limitations:
        sections.append(("limitations", ["limitation"], [[item] for item in limitations]))
    selected=payload.get('report_sections')
    if isinstance(selected,list):
        groups={'trajectory':{'trajectory','planning_segments','planning_profile','planning_details'},'constraints':{'configuration_and_audit','limitations'},'collision':{'profile_figure','collision_profile','risk_segments','network_results'},'sources':{'source_versions'}}
        allowed={'summary'}|set().union(*(groups.get(name,set()) for name in selected))
        sections=[section for section in sections if section[0] in allowed]
    if payload.get('report_scope') == 'TRAJECTORY_PLANNING_REPORT':
        order=['summary','planning_profile','planning_details','profile_figure','collision_profile','risk_segments','network_results','planning_segments','trajectory','configuration_and_audit','source_versions','limitations']
        sections.sort(key=lambda section: order.index(section[0]) if section[0] in order else len(order))
    return sections


def _anticollision_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    from .planning_report import _collision_pairs
    collision=payload.get('collision_evaluation') if isinstance(payload.get('collision_evaluation'),dict) else {}
    raw_pairs=_collision_pairs(collision)
    if not raw_pairs:
        raw_pairs=payload.get('results') or payload.get('pairs') or []
    def identity(item):
        for field in ('neighbor_survey_version_id','survey_version_id'):
            if item.get(field) is not None:return ('version',str(item[field]))
        for field in ('neighbor_wellbore_id','wellbore_id'):
            if item.get(field) is not None:return ('bore',str(item[field]))
        return ('well',str(item.get('neighbor_well_id',item.get('well_id'))))
    def label(item):
        return ' / '.join(str(v) for v in (item.get('well_name') or item.get('well_code'),item.get('wellbore_name') or item.get('wellbore_code')) if v) or item.get('name')
    neighbors=[item for item in payload.get('neighbors') or [] if isinstance(item,dict)]
    neighbor_names={identity(item):label(item) for item in neighbors}
    pairs=[];seen=set()
    for index,value in enumerate(raw_pairs):
        if not isinstance(value,dict):continue
        pair=dict(value);key=identity(pair)
        candidates=[item for item in neighbors if str(item.get('well_id'))==str(pair.get('neighbor_well_id'))]
        matched=next((item for item in neighbors if identity(item)==key),None)
        if matched is None and key[0]=='well' and len(candidates)==1:matched=candidates[0]
        if matched is not None:
            key=identity(matched)
            pair.setdefault('neighbor_survey_version_id',matched.get('survey_version_id'))
            pair.setdefault('neighbor_wellbore_id',matched.get('wellbore_id'))
        pair['neighbor_name']=pair.get('neighbor_name') or neighbor_names.get(key) or f'邻井{index+1}'
        pair['profile']=pair.get('profile') or pair.get('points') or []
        pairs.append(pair);seen.add(key)
    for item in neighbors:
        key=identity(item)
        if key in seen:continue
        pairs.append({'neighbor_well_id':item.get('neighbor_well_id',item.get('well_id')),'neighbor_survey_version_id':item.get('survey_version_id'),'neighbor_wellbore_id':item.get('wellbore_id'),'neighbor_name':label(item) or f'邻井{key[1]}','profile':[],'screening_status':item.get('screening_status')})
    result=dict(payload)
    result['collision_evaluation']={**collision,'pairs':pairs,
        'minimum_sf':collision.get('minimum_sf',payload.get('minimum_sf')),
        'min_distance':collision.get('min_distance',payload.get('min_distance'))}
    result.setdefault('trajectory',payload.get('stations') or [])
    return result


COLLISION_COLUMNS=['sequence','neighbor_name','distance_method','md','neighbor_md','center_distance','sf','risk_level']
COLLISION_METHODS={'closest':'最近距离','normal_plane':'法平面距离','horizontal_plane':'水平面距离'}
COLLISION_RISKS={'RED':'危险','ORANGE':'警告','YELLOW':'关注','BLUE':'安全','GREEN':'安全','UNKNOWN':'未评价'}


def _anticollision_scan_rows(snapshot):
    # The detail table selects threshold crossings and each pair's minima, in
    # pair/profile order. A summary is never substituted for a scan station.
    source=snapshot.get('report_scan_rows')
    if source is None:
        source=[]
        thresholds=snapshot.get('thresholds') or {}
        center_limit=float(thresholds.get('redDistance',thresholds.get('red_distance',5)))
        sf_limit=float(thresholds.get('yellowSf',thresholds.get('yellow_sf',2.5)))
        for pair in snapshot['collision_evaluation']['pairs']:
            points=[r for r in pair.get('profile',[]) if isinstance(r,dict)]
            center=[r for r in points if _finite(r.get('center_distance')) and float(r['center_distance'])<=center_limit]
            sf=[r for r in points if _finite(r.get('sf',r.get('operating_sf'))) and float(r.get('sf',r.get('operating_sf')))<=sf_limit]
            chosen=center+sf
            distances=[r for r in points if _finite(r.get('center_distance'))]
            if not center and distances:chosen.append(min(distances,key=lambda r:float(r['center_distance'])))
            factors=[r for r in points if _finite(r.get('sf',r.get('operating_sf')))]
            if not sf and factors:chosen.append(min(factors,key=lambda r:float(r.get('sf',r.get('operating_sf')))))
            seen=set()
            for row in chosen:
                key=(row.get('md'),row.get('neighbor_md'),row.get('distance_method'))
                if key not in seen:source.append({**row,'neighbor_name':pair['neighbor_name']});seen.add(key)
    rows=[]
    for index,point in enumerate(source):
        row={**point,'sequence':index+1}
        row['distance_method']=COLLISION_METHODS.get(row.get('distance_method') or 'closest',row.get('distance_method'))
        row['sf']=row.get('sf',row.get('operating_sf'))
        risk=row.get('risk_level',row.get('operating_risk_level'))
        row['risk_level']=COLLISION_RISKS.get(risk,risk or '—')
        rows.append(row)
    return rows


def _collision_cell(row,key):
    value=row.get(key)
    if key in {'md','neighbor_md','center_distance','sf'}:
        if not _finite(value):return '—'
        return f'{float(value):.3f}' if key=='sf' else f'{float(value):.10g}'
    return _safe_value(value)


def _anticollision_headers(snapshot):
    unit=snapshot.get('report_length_unit') or 'm'
    units=snapshot.get('report_column_units') or {}
    return ['序号','井号 / 井眼','扫描方法',f"本井测深（{units.get('md',unit)}）",f"邻井测深（{units.get('neighbor_md',unit)}）",f"两井间中心距离（{units.get('center_distance',unit)}）",'分离系数','风险等级']


COLLISION_FIGURES = {
    'sf': ('邻井防碰安全系数示意图', '暂无可绘制的分离系数扫描数据'),
    'cylinder': ('安全圆柱防碰扫描图', '暂无可绘制的井对坐标或井眼方向'),
    'horizontal': ('防碰井网水平投影图', '暂无可绘制的井网轨迹'),
}


def _collision_report_context(snapshot, pair_count, scan_count):
    bore=snapshot.get('wellbore') or {}
    rows=[('井号 / 井眼',' / '.join(str(x) for x in (bore.get('well_name') or bore.get('well_code'),bore.get('wellbore_name') or bore.get('wellbore_code')) if x) or '—'),
          ('评价版本',snapshot.get('reference_version')),('防碰任务',snapshot.get('task_id')),
          ('井对数',pair_count),('扫描记录数',scan_count)]
    if snapshot.get('report_scope')=='ANTI_COLLISION_DAILY_REPORT':
        coverage=snapshot.get('daily_coverage')
        if coverage is None and _finite(snapshot.get('from_md')) and _finite(snapshot.get('to_md')) and snapshot.get('point_count',0):
            coverage='OBSERVED'
        rows.extend([('日报日期',snapshot.get('date')),('当日实钻测点数',snapshot.get('point_count',0))])
        if coverage=='OBSERVED':
            start_md=float(snapshot['from_md']);end_md=float(snapshot['to_md'])
            rows.extend([('当日新增井段 MD',f'{start_md:.1f} 至 {end_md:.1f} m'),('起始测深（m）',snapshot.get('from_md')),('终止测深（m）',snapshot.get('to_md'))])
            if not scan_count:rows.append(('扫描范围','当日实钻测深范围内暂无防碰扫描记录'))
        elif coverage=='DESIGN':rows.append(('扫描范围','所选评价使用设计轨迹，无当日实钻测点'))
        else:rows.append(('扫描范围','所选实钻版本无可归入当日的测点'))
        rows.append(('井网水平投影范围','所选评价的完整井网，供位置对照'))
    return rows


def _collision_image_files(snapshot,folder):
    import base64
    from PIL import Image
    images=snapshot.get('report_images') or {}
    if images or snapshot.get('report_content_version'):
        paths={}
        for key in COLLISION_FIGURES:
            if key not in images:
                if not snapshot.get('report_content_version') and key!='cylinder':raise ValueError('防碰报告图形缺失')
                continue
            value=images[key]
            if not isinstance(value,str) or not value.startswith('data:image/png;base64,') or len(value)>24_000_000:
                raise ValueError('防碰报告图形必须为有效 PNG 图片')
            data=base64.b64decode(value.split(',',1)[1],validate=True)
            path=folder/(key+'.png');path.write_bytes(data)
            with Image.open(path) as image:
                if image.format!='PNG' or image.width*image.height>20_000_000:raise ValueError('防碰报告图形尺寸无效')
                image.verify()
            paths[key]=path
        return paths
    # Offline/report-center callers have no browser image. Their full profile
    # is still used; browser exports always use the page's Plotly components.
    from .planning_report import _figures,_collision_horizontal_figure
    curves=[]
    for pair in snapshot['collision_evaluation']['pairs']:
        methods=list(dict.fromkeys(r.get('distance_method') or 'closest' for r in pair.get('profile',[])))
        for method in methods:curves.append({**pair,'neighbor_name':pair['neighbor_name']+' · '+COLLISION_METHODS.get(method,method),'profile':[r for r in pair['profile'] if (r.get('distance_method') or 'closest')==method]})
    chart_snapshot={**snapshot,'collision_evaluation':{**snapshot['collision_evaluation'],'pairs':curves}}
    _,_,sf=_figures(chart_snapshot,folder)
    return {'sf':sf,'horizontal':_collision_horizontal_figure(snapshot,folder/'network-horizontal.png')}


def _export_anticollision_single(title: str,payload: dict[str,Any],fmt: str,suffix: str) -> Path:
    handle=tempfile.NamedTemporaryFile(suffix=suffix,delete=False)
    path=Path(handle.name);handle.close()
    snapshot=_anticollision_snapshot(payload)
    pairs=snapshot['collision_evaluation']['pairs']
    scan_rows=_anticollision_scan_rows(snapshot)
    headers=_anticollision_headers(snapshot)
    scan_title='1. 井轨道防碰扫描数据'
    modern=snapshot.get('report_content_version')
    figure_keys=list(COLLISION_FIGURES) if modern or 'cylinder' in (snapshot.get('report_images') or {}) else ['sf','horizontal']
    figure_start=3 if snapshot.get('report_scope')=='ANTI_COLLISION_DAILY_REPORT' else 2
    figures=[(key,f'{n}. {COLLISION_FIGURES[key][0]}',*COLLISION_FIGURES[key]) for n,key in enumerate(figure_keys,figure_start)]
    section_names=[scan_title,*[figure[1] for figure in figures]]
    has_daily_scope=any(snapshot.get(key) is not None for key in ('date','from_md','to_md','point_count'))
    context=(_collision_report_context(snapshot,len(pairs),len(scan_rows))
             if snapshot.get('report_scope')=='ANTI_COLLISION_DAILY_REPORT' and (modern or has_daily_scope) else [])
    if fmt=='json':
        path.write_text(json.dumps({'title':title,'scope':snapshot.get('report_scope'),'sections':section_names,'columns':headers,'rows':scan_rows,'context':context},ensure_ascii=False,indent=2),encoding='utf-8');return path
    with tempfile.TemporaryDirectory(prefix='anticollision-report-') as temp:
        image_files=_collision_image_files(snapshot,Path(temp))
        if fmt in {'xlsx','excel'}:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment,Font,PatternFill
            from openpyxl.utils import get_column_letter
            from openpyxl.drawing.image import Image
            workbook=Workbook();scan=workbook.active;scan.title='井轨道防碰扫描数据'
            scan.append([title]);scan.append(headers)
            for row in scan_rows:scan.append([row[key] if _finite(row.get(key)) and key in {'sequence','md','neighbor_md','center_distance','sf'} else _collision_cell(row,key) for key in COLLISION_COLUMNS])
            scan.freeze_panes='A3';scan.auto_filter.ref=f'A2:H{max(2,scan.max_row)}';scan.row_dimensions[1].height=28
            scan.cell(1,1).font=Font(bold=True,size=14,color='1F4E78')
            for cell in scan[2]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='1F4E78');cell.alignment=Alignment(wrap_text=True)
            for col,width in enumerate((10,34,20,20,20,26,18,14),1):scan.column_dimensions[get_column_letter(col)].width=width
            for row in scan.iter_rows(min_row=3,min_col=4,max_col=7):
                for cell in row:cell.number_format='0.000' if cell.column==7 else '0.##########'
            if context:
                info=workbook.create_sheet('评价与报表范围' if modern else '井眼基本信息');info.append(['项目','数值']);info.column_dimensions['A'].width=25;info.column_dimensions['B'].width=55
                for field,value in context:info.append([field,_safe_value(value) if value is None else value])
            for key,name,label,note in figures:
                sheet=workbook.create_sheet(label);sheet.append([name])
                if key in image_files:
                    image=Image(str(image_files[key]));scale=min(1100/image.width,780/image.height);image.width*=scale;image.height*=scale
                    sheet.add_image(image,'A3')
                else:sheet.append([note])
            workbook.save(path);return path
        if fmt=='docx':
            from docx import Document
            from docx.shared import Inches,Pt
            from docx.oxml.ns import qn
            from docx.oxml import OxmlElement
            document=Document();normal=document.styles['Normal'];normal.font.size=Pt(8)
            for style_name in ('Normal','Title','Heading 1','Heading 2'):
                style=document.styles[style_name];style.font.name=os.getenv('DRILLING_REPORT_FONT') or ('Arial Unicode MS' if __import__('sys').platform=='darwin' else 'Noto Sans CJK SC')
                fonts=style._element.get_or_add_rPr().get_or_add_rFonts()
                for attribute in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):fonts.attrib.pop(qn('w:'+attribute),None)
                for attribute in ('ascii','hAnsi','eastAsia','cs'):fonts.set(qn('w:'+attribute),style.font.name)
            def add_table(labels, rows):
                table=document.add_table(rows=1,cols=len(labels));table.style='Table Grid'
                table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
                for cell,label in zip(table.rows[0].cells,labels):cell.text=label
                for row in rows:
                    for cell,value in zip(table.add_row().cells,row):cell.text=_safe_value(value)
            document.add_heading(title,0)
            if context:
                if not modern:document.add_heading('1. 井眼基本信息',1)
                add_table(('项目','数值'),context)
            document.add_heading('2. 井轨道防碰扫描数据' if snapshot.get('report_scope')=='ANTI_COLLISION_DAILY_REPORT' else scan_title,1)
            if scan_rows or not modern:add_table(headers,([_collision_cell(row,key) for key in COLLISION_COLUMNS] for row in scan_rows))
            else:document.add_paragraph('暂无防碰扫描记录')
            for key,name,label,note in figures:
                from PIL import Image
                if key in image_files:
                    figure=image_files[key];document.add_page_break();document.add_heading(name,1)
                    with Image.open(figure) as source:w,h=source.size
                    scale=min(6.4/w,8/h);document.add_picture(str(figure),width=Inches(w*scale),height=Inches(h*scale))
                else:
                    document.add_heading(name,1);document.add_paragraph(note)
            paragraphs=list(document.paragraphs)+[p for table in document.tables for row in table.rows for cell in row.cells for p in cell.paragraphs]
            for paragraph in paragraphs:
                for run in paragraph.runs:
                    run.font.name=normal.font.name;fonts=run._element.get_or_add_rPr().get_or_add_rFonts()
                    for attribute in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):fonts.attrib.pop(qn('w:'+attribute),None)
                    for attribute in ('ascii','hAnsi','eastAsia','cs'):fonts.set(qn('w:'+attribute),normal.font.name)
            document.save(path);return path
        if fmt=='pdf':
            from reportlab.lib.pagesizes import A4,landscape
            from reportlab.platypus import SimpleDocTemplate,Paragraph,LongTable,TableStyle,Image,PageBreak
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib import colors
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.cidfonts import UnicodeCIDFont
            pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'));styles=getSampleStyleSheet()
            for style in ('Normal','Title','Heading2'):styles[style].fontName='STSong-Light'
            document=SimpleDocTemplate(str(path),pagesize=landscape(A4),leftMargin=28,rightMargin=28,topMargin=30,bottomMargin=30,title=title)
            story=[Paragraph(escape(title),styles['Title'])]
            def cell(value):return Paragraph(escape(_safe_value(value)),styles['Normal'])
            def add_table(labels,rows,widths):
                data=[[cell(h) for h in labels]]+[[cell(value) for value in row] for row in rows]
                table=LongTable(data,colWidths=[document.width*w for w in widths],repeatRows=1,splitInRow=1)
                table.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.35,colors.grey),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#EAF0F6')),('VALIGN',(0,0),(-1,-1),'TOP')]))
                story.append(table)
            if context:add_table(('项目','数值'),context,(.28,.72))
            story.append(Paragraph(scan_title,styles['Heading2']))
            if scan_rows or not modern:add_table(headers,([_collision_cell(row,key) for key in COLLISION_COLUMNS] for row in scan_rows),(.05,.21,.12,.12,.12,.17,.1,.11))
            else:story.append(cell('暂无防碰扫描记录'))
            for key,name,label,note in figures:
                if key in image_files:
                    from PIL import Image as PillowImage
                    figure=image_files[key]
                    with PillowImage.open(figure) as source:w,h=source.size
                    scale=min(document.width/w,(document.height-60)/h)
                    story.extend([PageBreak(),Paragraph(name,styles['Heading2']),Image(str(figure),width=w*scale,height=h*scale)])
                else:story.extend([Paragraph(name,styles['Heading2']),cell(note)])
            document.build(story);return path
    raise ValueError('不支持的防碰报告格式')


def _write_svg_curve(path: Path, title: str, rows: list[dict[str, Any]], x_key: str, y_keys: list[str]) -> None:
    width, panel, left, right = 960, 220, 88, 30
    height = 50 + panel * len(y_keys)
    elements = [f'<rect width="100%" height="100%" fill="white"/><text x="{left}" y="28" font-size="18">{escape(title)}</text>']
    palette = ["#1976b9", "#da751b", "#3c9060", "#8b60a6"]
    def number(value):
        try:
            result = float(value)
            return result if math.isfinite(result) else None
        except (ValueError, TypeError): return None
    for index, key in enumerate(y_keys):
        pairs = [(number(row.get(x_key)), number(row.get(key))) for row in rows if isinstance(row, dict)]
        valid = [(x,y) for x,y in pairs if x is not None and y is not None]
        top = 52 + panel * index
        bottom = top + 150
        label = FIELD_LABELS.get(key,key)
        elements.append(f'<text x="{left}" y="{top-8}" font-size="13">{escape(label)}</text>')
        if not valid:
            elements.append(f'<text x="{left}" y="{top+40}" font-size="12">未生成该字段结果</text>')
            continue
        xs,ys=zip(*valid);xmin,xmax=min(xs),max(xs);ymin,ymax=min(0,min(ys)),max(ys)
        if xmax<=xmin:xmax=xmin+1
        if ymax<=ymin:ymax=ymin+1
        def xy(x,y):return left+(x-xmin)/(xmax-xmin)*(width-left-right), bottom-(y-ymin)/(ymax-ymin)*150
        for tick in range(5):
            y=ymin+(ymax-ymin)*tick/4;py=xy(xmin,y)[1]
            x=xmin+(xmax-xmin)*tick/4;px=xy(x,ymin)[0]
            elements.append(f'<line x1="{left}" y1="{py}" x2="{width-right}" y2="{py}" stroke="#e1e5e9"/><text x="{left-8}" y="{py+4}" text-anchor="end" font-size="11">{y:.5g}</text><text x="{px}" y="{bottom+18}" text-anchor="middle" font-size="11">{x:.5g}</text>')
        commands=[];connected=False
        for x,y in pairs:
            if x is None or y is None:connected=False;continue
            px,py=xy(x,y);commands.append(f'{"L" if connected else "M"} {px:.2f},{py:.2f}');connected=True
            elements.append(f'<circle cx="{px}" cy="{py}" r="2" fill="{palette[index%4]}"/>')
        elements.append(f'<path d="{" ".join(commands)}" fill="none" stroke="{palette[index%4]}" stroke-width="1.7"/><text x="{width-right}" y="{bottom+38}" text-anchor="end" font-size="12">{escape(FIELD_LABELS.get(x_key,x_key))}</text>')
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="sans-serif">'+"".join(elements)+"</svg>",encoding="utf-8")


def _generic_txt_content(title: str, payload: dict[str, Any]) -> str:
    sections = _structured_sections(payload)
    lines = [title, "=" * max(12, min(72, len(title) * 2)), ""]
    for name, headers, rows in sections:
        if not rows:
            continue
        lines.extend((SECTION_LABELS.get(name, name), "-" * 48))
        if name in {"summary", "configuration_and_audit", "source_versions", "limitations"} and len(headers) == 2:
            for row in rows:
                if len(row) >= 2:
                    lines.append(f"{_safe_value(row[0])}\t{_safe_value(row[1])}")
        else:
            lines.append("\t".join(_field_label(header, name) for header in headers))
            for row in rows:
                lines.append("\t".join(_safe_value(value).replace("\t", " ").replace("\r", " ").replace("\n", " ") for value in row))
        lines.append("")
    return "\ufeff" + "\r\n".join(lines).rstrip() + "\r\n"


def _planning_txt_content(title: str, payload: dict[str, Any]) -> str:
    lines = [title, "=" * max(12, min(72, len(title) * 2))]
    instructions = [row for row in payload.get('planning_details') or [] if isinstance(row, dict)]
    profile = [row for row in payload.get('planning_profile') or payload.get('design_nodes') or [] if isinstance(row, dict)]
    trajectory = [row for row in payload.get('trajectory') or [] if isinstance(row, dict)]

    # Next-control exports contain one instruction row per steering step. Keep
    # that dedicated table while using the same concise TXT layout as planning
    # reports, without the former metadata summary block.
    if instructions and any(row.get('end_md') is not None for row in instructions):
        columns = ['step', 'end_md', 'end_inclination', 'end_azimuth', 'end_tvd', 'end_north', 'end_east', 'drilling_mode', 'toolface_deg', 'sliding_ratio', 'composite_ratio']
        aliases = {'end_md': 'md', 'end_inclination': 'inclination', 'end_azimuth': 'azimuth', 'end_tvd': 'tvd', 'end_north': 'north', 'end_east': 'east'}
        header_labels = {'end_md': '单根终点测深（m）'}
        lines.extend(("", "单根导向控制表", "-" * 48))
        lines.append("\t".join(header_labels.get(key, _field_label(aliases.get(key, key), 'trajectory')) for key in columns))
        for row in instructions:
            lines.append("\t".join(
                _safe_value(row.get(key)).replace("\t", " ").replace("\r", " ").replace("\n", " ")
                for key in columns
            ))
        return "\ufeff" + "\r\n".join(lines).rstrip() + "\r\n"

    details = instructions or trajectory
    if not profile and details:
        segments = [row for row in payload.get('segments') or [] if isinstance(row, dict)]
        depths = set()
        for segment in segments:
            for key in ('start_md', 'end_md'):
                value = segment.get(key)
                try:
                    if value is not None and math.isfinite(float(value)):
                        depths.add(float(value))
                except (TypeError, ValueError):
                    pass
        for row in (details[0], details[-1]):
            try:
                if row.get('md') is not None and math.isfinite(float(row['md'])):
                    depths.add(float(row['md']))
            except (TypeError, ValueError):
                pass
        def is_profile_node(row: dict[str, Any]) -> bool:
            try:
                md = float(row.get('md'))
                return math.isfinite(md) and any(abs(md - depth) < 1e-4 for depth in depths)
            except (TypeError, ValueError):
                return False
        profile = [row for row in details if is_profile_node(row)]

    columns = [
        ('remark', '站点'), ('md', '测深（m）'), ('inclination', '井斜（°）'),
        ('azimuth', '网格方位（°）'), ('tvd', '垂深（m）'), ('north', '北坐标（m）'),
        ('east', '东坐标（m）'), ('apparent_horizontal_length', '视平移（m）'),
        ('dogleg', '狗腿度（°/30m）'), ('toolface', '工具面角（°）'),
        ('sliding_ratio', '滑动比例'), ('composite_ratio', '复合比例'),
    ]

    def append_design_table(heading: str, rows: list[dict[str, Any]], detailed: bool) -> None:
        lines.extend(("", heading, "-" * 48))
        lines.append("\t".join(label for _, label in columns))
        for index, row in enumerate(rows, 1):
            values = []
            for key, _ in columns:
                if key == 'remark':
                    value = row.get('remark') or row.get('source_label')
                    formatted = _safe_value(value) if value else (f'{index:03d}' if detailed else '')
                else:
                    value = row.get(key, row.get('dogleg_deg_per_30m') if key == 'dogleg' else None)
                    try:
                        numeric = float(value)
                        valid = math.isfinite(numeric)
                    except (TypeError, ValueError):
                        valid = False
                    if not valid:
                        formatted = '—'
                    elif key in {'sliding_ratio', 'composite_ratio'}:
                        formatted = f'{numeric:.1%}'
                    else:
                        formatted = f'{numeric:.2f}'
                values.append(formatted.replace("\t", " ").replace("\r", " ").replace("\n", " "))
            lines.append("\t".join(values))

    append_design_table('1.1 井剖面设计表', profile, False)
    append_design_table('1.2 井轨道设计明细表', details, True)
    return "\ufeff" + "\r\n".join(lines).rstrip() + "\r\n"


def _export_single(title: str, payload: dict[str, Any], file_format: str) -> Path:
    fmt = file_format.lower()
    suffix = {"xlsx": ".xlsx", "excel": ".xlsx", "docx": ".docx", "pdf": ".pdf", "json": ".json", "txt": ".txt"}.get(fmt)
    if not suffix:
        raise ValueError("format must be xlsx, docx, pdf, json or txt")
    if payload.get('report_scope') in {'ANTI_COLLISION_NETWORK_REPORT','ANTI_COLLISION_DAILY_REPORT'}:
        return _export_anticollision_single(title,payload,fmt,suffix)
    handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    path = Path(handle.name)
    handle.close()
    if fmt == "txt":
        content = (_planning_txt_content(title, payload)
                   if payload.get('report_scope') == 'TRAJECTORY_PLANNING_REPORT'
                   else _generic_txt_content(title, payload))
        path.write_text(content, encoding="utf-8")
    elif fmt == "json":
        path.write_text(json.dumps({"title": title, "payload": payload}, ensure_ascii=False, indent=2), encoding="utf-8")
    elif fmt in {"xlsx", "excel"}:
        try:
            from openpyxl import Workbook
        except ImportError:
            raise RuntimeError("缺少 openpyxl，无法生成完整 Excel 报告；请安装项目依赖")
        else:
            from openpyxl.styles import Alignment, Font, PatternFill
            from openpyxl.utils import get_column_letter
            import unicodedata
            workbook = Workbook()
            first = True
            for name, headers, rows in _structured_sections(payload):
                sheet = workbook.active if first else workbook.create_sheet()
                first = False
                sheet.title = SECTION_LABELS.get(name,name)[:31]
                sheet.append([title if name == "summary" else SECTION_LABELS.get(name,name)])
                sheet.append([_field_label(h,name) for h in headers])
                for row in rows:
                    sheet.append([value if isinstance(value,(int,float)) and not isinstance(value,bool) else _safe_value(value) for value in row])
                sheet.freeze_panes = "A3"
                sheet.auto_filter.ref = f'A2:{get_column_letter(len(headers))}{max(2,sheet.max_row)}'
                sheet.merge_cells(start_row=1,start_column=1,end_row=1,end_column=len(headers))
                sheet.row_dimensions[1].height = 28
                sheet.row_dimensions[2].height = 32
                sheet.cell(1,1).font = Font(name='Arial',size=14,bold=True,color='1F4E78')
                for cell in sheet[2]:
                    cell.font = Font(name='Arial',bold=True,color='FFFFFF')
                    cell.fill = PatternFill('solid',fgColor='1F4E78')
                    cell.alignment = Alignment(vertical='center',wrap_text=True)
                for index,header in enumerate(headers,1):
                    def text_width(value):
                        return max((sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in line) for line in str(value or '').splitlines()),default=0)
                    width=max(16,text_width(_field_label(header,name))+3,
                              *(min(64,text_width(sheet.cell(row,index).value)+2) for row in range(3,min(sheet.max_row,202)+1)))
                    sheet.column_dimensions[get_column_letter(index)].width=min(64,width)
                    if name in {'planning_profile', 'planning_details'} and header in {'sliding_ratio', 'composite_ratio'}:
                        for row_index in range(3, sheet.max_row + 1):
                            sheet.cell(row_index, index).number_format = '0.0%'
                for row in sheet.iter_rows(min_row=3):
                    for cell in row:cell.alignment=Alignment(vertical='top',wrap_text=True)
                sheet.sheet_properties.pageSetUpPr.fitToPage=True
                sheet.page_setup.orientation='landscape'
                sheet.page_setup.paperSize=sheet.PAPERSIZE_A4
                sheet.page_setup.fitToWidth=1
                sheet.page_setup.fitToHeight=0
                sheet.print_title_rows='1:2'
            workbook.save(path)
    elif fmt == "docx":
        if payload.get('report_scope') == 'TRAJECTORY_PLANNING_REPORT':
            from .planning_report import export_planning_document
            return export_planning_document(path, title, payload)
        try:
            from docx import Document
            from docx.enum.section import WD_ORIENT
            from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.oxml import OxmlElement
            from docx.oxml.ns import qn
            from docx.shared import Inches, Pt, RGBColor
        except ImportError:
            raise RuntimeError("缺少 python-docx，无法生成完整 Word 报告；请安装项目依赖")
        else:
            document = Document()
            # Engineering tables are wider than portrait A4.  A single
            # landscape layout keeps field names and values on the same line,
            # while the small table font remains readable when printed.
            for section in document.sections:
                section.orientation = WD_ORIENT.LANDSCAPE
                section.page_width, section.page_height = section.page_height, section.page_width
                section.top_margin = Inches(0.45)
                section.bottom_margin = Inches(0.45)
                section.left_margin = Inches(0.45)
                section.right_margin = Inches(0.45)
            normal = document.styles["Normal"]
            # STSong is a PDF CID font name, not an installed Office font.
            # Select a real CJK family on the export host so headless rendering
            # preserves Chinese text as well as Word on the operator's machine.
            report_font = os.getenv('DRILLING_REPORT_FONT') or ('Arial Unicode MS' if platform.system()=='Darwin' else 'Noto Sans CJK SC')
            normal.font.name = report_font
            normal._element.rPr.rFonts.set(qn("w:eastAsia"), report_font)
            normal.font.size = Pt(8)
            for style_name in ('Title', 'Heading 1', 'Heading 2', 'Heading 3'):
                style = document.styles[style_name]
                style.font.name = report_font
                style._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), report_font)
                style.font.color.rgb = RGBColor(0, 0, 0)
                # Some office templates put a decorative rule on headings.
                ppr = style._element.find(qn('w:pPr'))
                if ppr is not None:
                    for border in list(ppr.findall(qn('w:pBdr'))):ppr.remove(border)
            title_paragraph = document.add_paragraph(_office_title(title), style="Title")
            document.add_paragraph('本报告记录所选版本的计算结果、参数和约束状态。实际施工前请核对工程基准与误差参数。')
            for run in title_paragraph.runs:
                run.font.name = report_font
                run._element.rPr.rFonts.set(qn("w:eastAsia"), report_font)
                run.font.color.rgb = RGBColor(0, 0, 0)

            def _set_repeat_header(row) -> None:
                tr_pr = row._tr.get_or_add_trPr()
                tbl_header = OxmlElement("w:tblHeader")
                tbl_header.set(qn("w:val"), "true")
                tr_pr.append(tbl_header)

            def _shade(cell, fill: str) -> None:
                tc_pr = cell._tc.get_or_add_tcPr()
                shading = OxmlElement("w:shd")
                shading.set(qn("w:fill"), fill)
                tc_pr.append(shading)

            for name, headers, rows in _structured_sections(payload):
                heading = document.add_heading(SECTION_LABELS.get(name,name), level=2)
                for run in heading.runs:
                    run.font.name = report_font
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), report_font)
                    run.font.color.rgb = RGBColor(0, 0, 0)
                if not rows:
                    if name == "daily_alarms":
                        document.add_paragraph("当日无防碰报警记录。")
                    continue
                if name == "daily_alarms":
                    for alarm in rows:
                        alarm_id = next((value for key,value in zip(headers,alarm) if key == "alarm_id"), None)
                        document.add_heading(f"报警记录 {alarm_id if alarm_id is not None else ''}".strip(), level=3)
                        table = document.add_table(rows=0, cols=2)
                        table.style = "Table Grid"
                        for header,value in zip(headers,alarm):
                            cells = table.add_row().cells
                            cells[0].text = _field_label(header,name)
                            cells[1].text = _safe_value(value)
                    continue
                table = document.add_table(rows=1, cols=len(headers))
                table.style = "Table Grid"
                table.autofit = False
                # Allocate more space to identifiers and narrative fields while
                # keeping short numeric/unit columns compact.
                available_width = 10.0
                weights = [max(0.65, min(1.5, len(str(header)) / 9.0)) for header in headers]
                scale = available_width / sum(weights)
                widths = [Inches(weight * scale) for weight in weights]
                for index, (cell, header) in enumerate(zip(table.rows[0].cells, headers)):
                    cell.text = FIELD_LABELS.get(header,str(header))
                    cell.width = widths[index]
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    _shade(cell, "1F4E78")
                    for paragraph in cell.paragraphs:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in paragraph.runs:
                            run.font.name = report_font
                            run._element.rPr.rFonts.set(qn("w:eastAsia"), report_font)
                            run.font.bold = True
                            run.font.color.rgb = RGBColor(255, 255, 255)
                            run.font.size = Pt(7)
                _set_repeat_header(table.rows[0])
                for row in rows:
                    cells = table.add_row().cells
                    for index, (cell, value) in enumerate(zip(cells, row)):
                        cell.text = _safe_value(value)
                        cell.width = widths[index]
                        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                        for paragraph in cell.paragraphs:
                            paragraph.paragraph_format.space_after = Pt(0)
                            for run in paragraph.runs:
                                run.font.name = report_font
                                run._element.rPr.rFonts.set(qn("w:eastAsia"), report_font)
                                run.font.size = Pt(7)
            document.save(path)
    else:
        try:
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.pdfgen import canvas
        except ImportError:
            raise RuntimeError("缺少 ReportLab，无法生成完整中文 PDF 报告；请安装项目依赖")
        else:
            from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,LongTable,TableStyle
            from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
            from reportlab.lib import colors
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.cidfonts import UnicodeCIDFont
            pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
            styles=getSampleStyleSheet()
            for style in ('Normal','Title','Heading2'):styles[style].fontName='STSong-Light'
            styles['Normal'].fontSize=9;styles['Normal'].leading=12
            styles['Title'].textColor=colors.black;styles['Heading2'].textColor=colors.black
            labels={'summary':'评价摘要','configuration_and_audit':'参数与约束审计','collision_profile':'防碰扫描明细','risk_segments':'风险井段','network_results':'井间关系与防碰结果','planning_segments':'规划分段参数','trajectory':'轨道数据','limitations':'使用说明'}
            document=SimpleDocTemplate(str(path),pagesize=landscape(A4),leftMargin=28,rightMargin=28,topMargin=30,bottomMargin=30,title=title)
            story=[Paragraph(escape(title),styles['Title']),Paragraph('本报告记录所选版本的计算结果、参数和约束状态。实际施工前请核对工程基准与误差参数。',styles['Normal']),Spacer(1,10)]
            for name,headers,rows in _structured_sections(payload):
                story.append(Paragraph(SECTION_LABELS.get(name,name),styles['Heading2']))
                if not rows:
                    if name == 'daily_alarms':story.append(Paragraph('当日无防碰报警记录。',styles['Normal']))
                    continue
                if name == 'daily_alarms':
                    for index,row in enumerate(rows,1):
                        alarm_id=next((value for key,value in zip(headers,row) if key=='alarm_id'),None)
                        story.append(Paragraph(escape(f"报警记录 {alarm_id if alarm_id is not None else index}"),styles['Heading2']))
                        for header,value in zip(headers,row):
                            label=escape(_field_label(header,name))
                            text=escape(_safe_value(value)).replace('\n','<br/>')
                            story.append(Paragraph(f'<b>{label}：</b>{text}',styles['Normal']))
                        story.append(Spacer(1,6))
                    continue
                def cell(value):
                    if value is None:return ''
                    if isinstance(value,float):value=format(value,'.6g')
                    return Paragraph(escape(_safe_value(value)).replace('\n','<br/>'),styles['Normal'])
                weights=[max(1.0,min(2.5,len(FIELD_LABELS.get(h,h))/5)) for h in headers]
                widths=[document.width*weight/sum(weights) for weight in weights]
                table=LongTable([[cell(_field_label(h,name)) for h in headers]]+[[cell(v) for v in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT',splitInRow=1)
                table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#EAF0F6')),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#D9D9D9')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
                story.extend([table,Spacer(1,10)])
            def footer(canvas,doc):
                canvas.setFont('STSong-Light',8);canvas.drawRightString(doc.pagesize[0]-28,15,str(doc.page))
            document.build(story,onFirstPage=footer,onLaterPages=footer)

    return path


def export_report(title: str, payload: dict[str, Any], file_format: str) -> Path:
    """Export one report or a default Word/PDF/Excel delivery bundle.

    ``bundle`` is deliberately a ZIP so one authenticated download contains
    the three requested office formats.  Single-format exports remain
    available for integrations that need a particular media type.
    """
    fmt = file_format.lower()
    payload = dict(payload)
    if "profile" in payload:
        payload.setdefault("report_scope", "ANTI_COLLISION_DAILY_REPORT")
    elif "results" in payload:
        payload.setdefault("report_scope", "ANTI_COLLISION_NETWORK_REPORT")
    elif "segments" in payload:
        payload.setdefault("report_scope", "TRAJECTORY_PLANNING_REPORT")
    if fmt not in {"bundle", "all"}:
        return _export_single(title, payload, fmt)
    output = Path(tempfile.NamedTemporaryFile(suffix=".zip", delete=False).name)
    members = []
    try:
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for child_fmt, name in (("docx", "drilling-report.docx"), ("pdf", "drilling-report.pdf"), ("xlsx", "drilling-report.xlsx")):
                child = _export_single(title, payload, child_fmt)
                members.append(child)
                archive.write(child, arcname=name)
            if payload.get("report_scope") == "TRAJECTORY_PLANNING_REPORT":
                child = _export_single(title, payload, "txt")
                members.append(child)
                archive.write(child, arcname="drilling-report.txt")
            collision_report=payload.get('report_scope') in {'ANTI_COLLISION_NETWORK_REPORT','ANTI_COLLISION_DAILY_REPORT'}
            if collision_report:
                with tempfile.TemporaryDirectory(prefix='collision-bundle-') as folder:
                    for key,image in _collision_image_files(_anticollision_snapshot(payload),Path(folder)).items():archive.write(image,arcname=f'collision-{key}.png')
            profile = None if collision_report else payload.get("profile")
            if isinstance(profile, (list, tuple)) and profile and ('report_sections' not in payload or 'collision' in payload['report_sections']):
                curve = Path(tempfile.NamedTemporaryFile(suffix=".svg", delete=False).name)
                members.append(curve)
                _write_svg_curve(curve, "防碰扫描曲线", profile, "md", ["center_distance", "sf"])
                archive.write(curve, arcname="collision-profile.svg")
            segments = payload.get("segments")
            if isinstance(segments, (list, tuple)) and segments and ('report_sections' not in payload or 'trajectory' in payload['report_sections']):
                curve = Path(tempfile.NamedTemporaryFile(suffix=".svg", delete=False).name)
                members.append(curve)
                _write_svg_curve(curve, "规划段长 / 狗腿曲线", list(segments), "segment_no", ["segment_length", "dogleg_deg_per_30m"])
                archive.write(curve, arcname="planning-segments.svg")
            results = payload.get("results")
            if isinstance(results, (list, tuple)) and results and not (collision_report and payload.get('report_images')) and ('report_sections' not in payload or 'collision' in payload['report_sections']):
                curve = Path(tempfile.NamedTemporaryFile(suffix=".svg", delete=False).name)
                members.append(curve)
                _write_svg_curve(curve, "全邻井最小中心距 / 分离系数", list(results), "neighbor_well_id", ["min_distance", "operating_sf"])
                archive.write(curve, arcname="network-results.svg")
            # Preserve the original three-file bundle for scalar-only API
            # callers.  Structured engineering reports receive a manifest so
            # their extra tables/curves are self-describing.
            sections = _structured_sections(payload)
            if len(sections) > 1:
                manifest = Path(tempfile.NamedTemporaryFile(suffix=".json", delete=False).name)
                members.append(manifest)
                manifest.write_text(json.dumps({
                    "report_scope": payload.get("report_scope", "DRILLING_PROTOTYPE"),
                    "structured_sections": [name for name, _, _ in sections],
                    "graphics": [name for name in ("collision-profile.svg", "planning-segments.svg", "network-results.svg", "collision-sf.png", "collision-cylinder.png", "collision-horizontal.png") if name in archive.namelist()],
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                archive.write(manifest, arcname="manifest.json")
    except Exception:
        output.unlink(missing_ok=True)
        raise
    finally:
        for child in members:
            child.unlink(missing_ok=True)
    return output
