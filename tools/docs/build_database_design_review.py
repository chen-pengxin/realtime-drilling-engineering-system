"""Build and verify the database review from saved read-only metadata; never connects to a DB."""
from pathlib import Path
import ast
import csv
import hashlib
import re
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[2]
assert ROOT.name == 'realtime-drilling-engineering-system'
E = ROOT / 'docs/evidence/database-design-review-20261207'
OUT = ROOT / 'docs/数据库表及字段功能总表.md'

def read(name):
    with (E / (name + '.tsv')).open() as stream:
        return list(csv.DictReader(stream, delimiter='\t'))

tables, columns, indexes, constraints, foreign_keys, refs = map(read,
    ['tables', 'columns', 'indexes', 'constraints', 'foreign-keys', 'runtime-references'])
assert len(tables) == 109 and len(columns) == 1062
assert len({r['table'] for r in tables}) == 109
assert len({(r['table'], r['column']) for r in columns}) == 1062
assert not any('snippet' in r for r in refs)
# Read descriptive literals only. Do not execute the legacy schema generator.
legacy = ast.parse((ROOT / 'tools/docs/build_database_dictionary.py').read_text())
descriptions = next(ast.literal_eval(n.value) for n in legacy.body
                    if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'descriptions' for t in n.targets))
descriptions.update({
 'drilling_collision_profile_block': ('防碰扫描明细分块', '按块键保存压缩的历史扫描剖面，支持重启后曲线恢复与增量复用。'),
 'drilling_source_measurement': ('来源测量数据', '按原件行及井眼保存系统需要的MWD等测量值、时间、测深和单位。'),
 'trajectory_plan_collision_design': ('规划防碰设计成果', '保存特定再规划方案所对应的防碰评价结果，独立于实钻防碰历史。'),
 'drilling_account_lock': ('旧账号锁定记录', '表结构记录被锁账号、锁定时间及管理员；本轮未找到生产静态读写。'),
 'drilling_alarm_notification': ('报警通知', '记录工程报警的等级跃变、是否需要提示及通知内容。'),
 'drilling_alarm_notification_read': ('报警通知已读关系', '分别记录各接收用户对同一报警通知的已读时间。'),
 'drilling_alarm_reference_guard': ('报警并发控制', '以井场和参考井眼为键协调同一参考井眼的报警更新。'),
 'drilling_automation_approval': ('旧工程配置批准记录', '保存按井场登记的批准配置摘要和仪器参数；现有手工确认接口仍可写入。'),
 'drilling_automation_cursor': ('旧事件消费者游标', '保存消费者最后处理的事件编号；本轮仅发现初始化定义。'),
 'drilling_automation_event': ('闭环控制事件', '记录轨迹版本变化等控制输入、派发状态与分阶段计时。'),
 'drilling_automation_job': ('闭环控制任务', '记录控制阶段、执行状态、重试和租约、输入输出与起止时间，供故障恢复。'),
 'drilling_automation_pending': ('待处理井眼事件', '合并同一井眼尚未处理的新数据事件，减少重复计算。'),
 'drilling_automation_scope': ('闭环依赖范围', '记录井场邻井关系等依赖摘要，用于检测依赖变化。'),
 'drilling_automation_trigger_state': ('闭环触发进度', '记录各井眼、各阶段上次触发的版本、测深、测点数、风险和配置版本。'),
 'drilling_document_parse': ('原件结构解析版本', '记录解析器版本、原件与内容摘要、解析状态和结构目录。'),
 'drilling_document_section': ('原件段落表格与插图', '记录原件章节、表格、正文和插图定位，供分页查看和来源核对。'),
 'drilling_engineering_config': ('全系统工程配置版本', '保存全系统统一使用的工程算法默认配置及其历史版本。'),
 'drilling_engineering_file_identity': ('工程文件唯一性约束', '用节点、文件名、主要用途、文件版次及内容摘要约束工程文件身份。'),
 'drilling_realtime_event_identity': ('实时事件稳定身份', '记录来源事件的稳定身份与内容摘要，支持重复或冲突识别。'),
 'drilling_role_node': ('旧角色节点授权', '按角色及工程节点记录授权；现有生产静态读写未检出。'),
 'drilling_trajectory_provenance': ('轨迹版本来源链', '记录根版本、父版本、来源类型及确认或接入依据。'),
 'drilling_trajectory_target_point': ('实钻入靶数据', '按井眼和轨迹版本保存实钻入靶测深、姿态、位置与偏差指标。'),
 'drilling_ui_preference': ('旧用户界面偏好', '按用户保存偏好对象；本轮未找到生产静态读写。'),
 'drilling_role_policy': ('账号等级模块上限', '定义账号等级允许访问的模块，与具体角色授权取交集。'),
 'drilling_center_snapshot': ('业务运行输入副本', '按任务类型和成果编号另存执行时的输入、配置与起止时间。'),
 'drilling_engine_confirmation': ('旧工程参数确认记录', '保存用户、会话及参数确认内容；现行计算入口已不以其作为强制门槛。'),
})

# Each entry states why to persist it, and the limitation of that decision.
review = {}
def set_review(names, decision, reason):
    for name in names.split():
        assert name not in review, name
        review[name] = (decision, reason)

set_review('drilling_block drilling_field', '保留主表，收敛字段', '工程层级必需；井口坐标不属于该层，description/remark、status/enabled及基础数据来源需按已确定需求清理；不能直接删整表。')
set_review('drilling_well', '保留，归属单一来源', '井号、井名、井口位置和井型属于井实体；与well_catalog重复的field_id及metadata中的同义属性需确定唯一权威来源。')
set_review('drilling_well_catalog', '归属关系待合并', '当前目录查询使用其field_id，旧路径又使用well.field_id；合并前先核对归属、身份键、坐标参考，避免邻井被移组。')
set_review('drilling_wellbore', '必须持久化', '井的分支及父井眼关系、施工状态和轨迹误差参考必须重启后保留；不等于井场共享关系。')
set_review('drilling_field_wellbore', '必须持久化', '保存本井场引用的井眼及用途，支持跨井场邻井共享；不得用其覆盖井的物理归属。')
set_review('drilling_neighbor_selection', '必须持久化', '保存人工包含/排除邻井及固定版本/当前版本策略；自动初筛的每次候选全集不必再另建永久副本。')
set_review('drilling_target', '保留，核对井眼绑定', '设计靶区为求解依据，需保留几何和容差；本表显式归属到井，缺少井眼列，多井眼隔离依赖业务绑定，需专项验证。')
set_review('drilling_well_alias', '遗留候选，先查依赖', '原件井号别名若用于身份匹配可保留；本轮未发现生产静态读写，不能以它证明已实现别名匹配，也不能直接删。')
set_review('data_file', '必须持久化', '保留原件地址、哈希、大小和所有者；文件字节保存在文件存储；物理文件版本不应另作工程业务版本权威来源。')
set_review('drilling_source_document', '保留登记，减少大对象', '保留原件、用途与解析状态；metadata当前还保存工程解析内容和确认副本，建议改为引用解析/确认记录，仅保留索引和必要摘要。')
set_review('drilling_source_extraction', '保留解析版本，限制副本', '未确认解析值必须与正式测点隔离；成功发布后保留来源定位、映射和修改依据，不再无限复制与section/station完全相同的数值行。')
set_review('drilling_source_measurement', '必须持久化，明确值归属', '保存MWD等本系统需要的测量值、原件行、单位和时间；不应把套管等不需要的业务全量导入；重复轨迹列可引用正式测点。')
set_review('drilling_source_review', '保留确认依据，减少复制', '人工修正、确认人和确认时间需保留；建议提案引用解析版本、人工修改存差异，避免proposed/confirmed及metadata重复保存完整相同对象。')
set_review('drilling_document_parse', '保留结构版本', '原件哈希、解析器版本及结构目录用于解释解析结果；它不是正式轨迹版本，不应互相替代。')
set_review('drilling_document_section', '按预览与溯源需要保留', '当前分页内容和插图接口确实读取；完整原件已在文件存储，可将大正文/图像内容移至文件存储并留定位摘要，但不能先删后破坏预览。')
set_review('drilling_reference_material', '独立参考资料，条件保留', '有共享规范或参考文件需求时保留文件索引；不应自动加入区块井场井眼的业务层级，也无需重复存文件字节。')
set_review('drilling_import_batch', '遗留候选，先查依赖', '批量上传目前按文件事务执行，本轮未检出该表生产静态读写；批次清单不能作为解析/入库成功的替代证据。')
set_review('drilling_engineering_node', '保留目录，限制实体复制', '树目录、资料类别和并发版本有实际用途；井名、井眼名和物理归属应引用实体ID，不宜在properties另立可独立修改的一份主数据。')
set_review('drilling_engineering_document', '必须持久化', '逻辑文档区别于物理文件，描述资料用途和归属；一个成果的PDF、DOCX等表示可共用业务身份。')
set_review('drilling_engineering_document_file', '必须持久化', '登记逻辑文档的原件和版次、格式、使用状态；原件、文件版次、业务修订及轨迹版本不能混为同一编号。')
set_review('drilling_engineering_file_identity', '保留数据库唯一性保护', '已存在节点+文件名、节点+主要用途+版次、节点+主要用途+内容哈希三组唯一索引；它是约束投影，需事务同步。多用途的附加用途在JSON内，未逐项建立同类唯一约束。')
set_review('drilling_engineering_revision', '必须持久化', '保存工程成果的修订号、阶段、父修订和修订说明；它与解析器版本、物理文件版次含义不同。')
set_review('drilling_engineering_revision_data', '必须持久化', '用外键关联同一设计业务修订与正式数值轨迹版本，避免剖面节点与详细点分别误建业务版次。')
set_review('drilling_engineering_head', '保留，规定指针职责', '指向节点当前业务修订；不得与trajectory_head分别选择出互相冲突的当前数值版本，发布必须在同一事务更新相关关系。')
set_review('drilling_engineering_migration', '迁移记录保留，缩小清单', '用于避免重复目录迁移，不是日常工程成果；保留执行编号、脚本摘要和结果，巨大迁移明细可另存受控文件。')
set_review('drilling_survey_version', '保留版本主体，退役旧当前标志', '保存轨迹版本ID、来源及导入方式；井级version_no/is_current属旧兼容语义，多井眼当前版本应由井眼+用途head确定。')
set_review('drilling_survey_station', '必须持久化', '正式轨迹测点是计算、显示和版本恢复的依据；版本+测深已有唯一索引；raw_json限于该测点来源，不应装入整份文档。')
set_review('drilling_trajectory_version', '保留，逐步合并一对一扩展', '以survey_version_id一对一扩展井眼、设计/实钻类别、来源及内容哈希；可重构成单一轨迹版本实体，但不能直接删除该层映射。')
set_review('drilling_trajectory_head', '必须持久化，当前版本权威源', '主键为井眼+轨迹类别，适用于多分支井；历史任务必须引用固定版本，不能读当前head替代当时版本。')
set_review('drilling_trajectory_revision', '必须持久化', '变化测深区间支持增量防碰与复测追溯；只存结果而不存变化依据会导致重启后重新全量计算。')
set_review('drilling_trajectory_provenance', '必须持久化', '保存人工确认根版本与实时派生关系，防止未确认原件直接成为可信轨迹；可作为版本主体的一对一扩展。')
set_review('drilling_trajectory_target_point', '必须持久化', '实钻入靶点与设计靶区不同，按井眼和轨迹版本保存；不能用设计靶心覆盖实钻结果。')
set_review('drilling_engineering_config', '必须持久化，全系统权威配置', '全系统参数及历史版本在此保存；任务引用执行时配置版本或实际值，不能因现在是全局配置就丢弃历史计算条件。')
set_review('drilling_field_config', '旧算法副本待退役', '当前有效算法默认值已被全局配置覆盖；坐标参考需分清井场基准与井眼参考，不能无区别整表删除。')
set_review('drilling_engine_confirmation drilling_automation_approval', '旧确认机制候选退役', 'requireConfiguration现行只校验参数，不要求人工确认；旧确认接口仍会写这些表。应一起核对前端、接口、历史引用后退役，不能再作强制计算门槛。')
set_review('drilling_workspace_draft', '用户主动保存时持久化', '实现用户保存未完成的规划输入；不应每次轮询或每次鼠标操作保存完整轨迹，需按用户/任务区分及管理生命周期。')
set_review('drilling_ui_preference', '遗留候选或用户偏好', '视图偏好允许保存在浏览器；若要跨设备才需数据库。本轮未检出此表生产静态读写，不能声称当前保存视图靠它实现。')
set_review('anti_collision_task', '必须持久化', '保存扫描采用的固定版本、参数、计时和汇总，支撑自动更新历史；汇总不应包含另一份全部井对曲线。')
set_review('anti_collision_task_well', '必须持久化', '保存参与井及版本，防止当前轨迹更新改变旧扫描含义；主键含task/well/version，分支需由版本关联到井眼。')
set_review('anti_collision_result', '必须持久化，结果引用去重', '井对距离、SF、风险和关键测深必须持久化；大剖面明细宜引用已保存分块，避免JSON再嵌整条同一曲线。')
set_review('drilling_collision_profile_block', '必须保留被引用的明细块', '重启后曲线展示与增量复用正在读取此表；当前manifest在JSON内，未见引用关系表及自动无引用块清理，需建立可核对引用后才能清理孤立块。')
set_review('drilling_alarm', '必须持久化，限工程风险', '保留防碰/偏离风险跃变、井眼、规则、确认与解除；算法超时、服务异常不应成为工程报警。')
set_review('drilling_alarm_notification', '通知状态需要持久化', '保存报警跃变提示以便重连补收；报警主体不能在payload中无限重复复制；可按投递与审计要求确定期限。')
set_review('drilling_alarm_notification_read', '需要逐用户已读时保留', '同一报警多用户可分别未读/已读；不能把已读直接当作工程报警已确认。随通知删除，不需永久独立保留。')
set_review('drilling_alarm_reference_guard', '短小并发状态，非业务成果', '用于同一井眼的报警更新协调；可与明确的并发锁方案合并，删除前需验证防止重复跃变报警的机制。')
set_review('trajectory_plan', '必须持久化，分离重复子结果', '保存用户认可或需追溯的求解状态、约束和轨迹成果；当前result_json含collision_evaluation又被另存到防碰设计表。')
set_review('trajectory_plan_segment', '保留分段成果或受控投影', '段长、曲率及端点用于剖面表；若result_json也保存segments，应规定一份权威源和重建规则，不能分别独立编辑。')
set_review('trajectory_plan_collision_design', '保留规划防碰历史，消除双份完整结果', '再规划段的防碰设计不同于实钻防碰评价，应保留；但与plan.result_json内同一collision_evaluation无需双份永久保存。')
set_review('drilling_realtime_connector', '必须持久化', '配置端点、协议、凭据引用、游标与租约，使重启重连、补拉可行；凭据必须密文或环境变量引用，密钥不应与密文一起入库。')
set_review('drilling_connector_run', '必须持久化，至少90天', '现有每日清理按max(90,配置保留天数)执行；保存对账、解析率、延迟和重连摘要，不应重复存每条全报文。')
set_review('drilling_realtime_ingest_event', '必须保留去重/恢复依据', '记录事件身份、处理结果及生成版本；已提交大原文可归档或缩减，但去重有效期内不能丢身份依据导致重复入库。')
set_review('drilling_realtime_event_identity', '必须保留稳定去重身份', '稳定来源身份与内容哈希用于辨别重发和内容冲突；可与接入事件整合，前提是不改变幂等与补拉语义。')
set_review('drilling_data_quality_issue', '需要可追溯隔离', '非法值、缺项、冲突等不能混入正式轨迹；保存问题行和处理结果，不必把整批文件重复写进每个问题。')
set_review('drilling_automation_event', '需要持久化事件依据', '数据版本提交与自动计算派发需可靠衔接；已完成事件可按历史追溯期限归档，不应无限存全量测点。')
set_review('drilling_automation_job', '恢复期间必需，限制完成态内容', '重试、租约和运行状态用于进程重启恢复；完成后保留成果ID、版本和耗时即可，完整input/result需与成果去重。任务故障不是永久工程报警。')
set_review('drilling_automation_pending', '需要持久化待办状态', '合并待处理井眼，完成后现有代码会删除；它是有界调度状态，不是新增业务历史。')
set_review('drilling_automation_scope drilling_automation_trigger_state', '必须保留增量控制进度', '记录依赖变化和最近触发条件，避免服务重启或页面切换后只能手动全量扫描；按井眼/阶段保存小状态即可。')
set_review('drilling_automation_cursor', '遗留候选，先查依赖', '当前事件派发使用事件标记与pending/job；未见生产静态读写旧消费者游标，初始化定义不代表仍参与运行。')
set_review('drilling_task_event', '幂等回调需要时保留', '算法/训练回调事件的唯一身份有用途；与automation_event不同入口，应避免记录两份相同大结果，只保存事件摘要和成果引用。')
set_review('prediction_task', '必须持久化可追溯预测', '预测依赖固定轨迹版本和模型版本；结果用于显示与控制，不能只保存浏览器内存，也不需每个界面刷新重建业务记录。')
set_review('model_version', '模型版本必需', '模型文件索引、训练指标和激活状态用于可重复预测；现库估算行数为0不能证明所有预测没有模型，存在包内模型路径需一起核对。')
set_review('training_dataset', '训练来源需要时保留', '保存训练用数据版本/文件和字段说明；runtime_path是部署路径，不应代替可迁移的文件身份或复制生产轨迹全量。')
set_review('training_template', '条件保留，禁止无限脚本副本', '当前训练执行依赖脚本适配配置；算法代码应由代码版本管理，数据库留版本/入口/参数，不宜变成另一套任意脚本仓库。')
set_review('training_task', '自动增量训练需要持久化', '保留模型、数据、参数、状态、指标和产物，便于回退模型；设备采样和大量训练文本日志可放受控日志文件。')
set_review('drilling_incremental_learning', '保留策略与进度，核对全局配置边界', '训练进度可以按数据范围保存；全局自动训练参数不应在该表policy_json与全局工程闭环配置中各自形成可冲突默认值。')
set_review('gpu_device', '运行资源候选，不属工程主数据', '设备实时指标可由服务探测或监控缓存提供；本轮未检出此表生产静态读写，无需为将来可能用GPU永久保存采样。')
set_review('drilling_center_execution', '收敛为一份任务状态', '现有start保存input/config，complete再复制至center_snapshot并保留自身；应使用统一任务索引或只保留一份输入/配置引用。失败无成果记录当前会删除。')
set_review('drilling_center_snapshot', '与执行表合并或改引用', '同一任务输入/配置存在明确INSERT SELECT复制；历史恢复需要当时依据，但不要求execution与本表同时保存同一大对象。')
set_review('drilling_center_origin', '多类型成果聚合需要时保留', '统一中心来源键到原始成果ID的索引，有助历史定位；保留引用，不复制成果正文。')
set_review('drilling_center_report', '生成并保存报告时需要', '报告文件索引与来源需保留；snapshot_json仅保留当时报告必要参数/版本，不应再复制全部原件和曲线。')
set_review('drilling_maintenance_result', '运维结果条件保留', '与工程成果分开；保留维护结果摘要与文件索引，不必永久保留所有临时维护输出。')
set_review('sys_user', '账号主体必须持久化', '身份、登录状态和凭证摘要是必要基础；邮箱/手机号/性别等非工程必填。当前登录摘要算法为MD5，且登录名未见数据库唯一索引，应列入账号设计改进。')
set_review('drilling_account_identifier', '保留稳定账号标识映射', '它不是第二套用户主体；identifier主键唯一，user_id仅普通索引，因此不能声称数据库已约束一用户只有一个标识。')
set_review('drilling_account_policy', '保留账号等级策略', '与sys_user一对一扩展等级、游客有效期与强制改密；账号个体模块仅游客参与限制，不能误解为所有账号都用此字段独立授权。')
set_review('drilling_role_policy', '保留等级模块上限', '账号等级允许模块与角色模块取交集，属于权限上限，不是第二份井场工程参数。')
set_review('drilling_role_module', '保留角色业务模块授权', '把现有角色限定到业务模块与账号等级，防止只改菜单就越权；与sys_role_menu分别控制模块和具体操作。')
set_review('drilling_role_node drilling_account_lock', '遗留权限候选，先查依赖', '本轮未检出生产静态读写；真正权限由账号状态、等级、角色模块和井场数据范围控制，不应保留一个无效授权入口误导管理员。')
set_review('drilling_revoked_session', '失效前必须保留', '保存会话摘要和到期时间，不是账号密码；到期后可清理，维护代码已有过期清理，不需永久保存。')
set_review('sys_role sys_user_role sys_role_menu sys_menu', '基础权限必须持久化', '分别表示角色、用户角色关系、角色操作权限及菜单定义；多对多关系不能当重复账号数据删除。')
set_review('sys_dept sys_role_dept drilling_field_organization drilling_field_member', '当前数据授权依赖，保留', '部门/角色部门范围/井场组织及用户成员决定数据可见范围；这些是权限关系，不是公司工程实体，也不是按井场配置算法。')
set_review('drilling_menu_setting', '保留扩展菜单开关', '模块启用和父菜单停用会参与实际权限求交集；可向菜单主体整合，但先保住操作级授权。')
set_review('sys_post sys_user_post', '人员岗位条件保留', '岗位与岗位关系不是轨迹计算必需；若无需岗位管理可在权限核对后退出，不能把岗位直接当角色权限。')
set_review('drilling_account_audit', '保留账号授权审计', '管理员对账号/角色/策略的修改需要追溯；只保存变更摘要，不保存密码、密钥或整份模型与轨迹。')
set_review('drilling_audit_log', '保留业务操作审计', '记录发布、修改、重命名等业务变化；与请求审计不同，EngineeringTableService当前会保存前后rows，需避免审计成为全量轨迹副本。')
set_review('drilling_system_audit', '请求审计条件保留，统一检索', '现有切面保存操作者、资源、请求ID、结果和耗时摘要，不是全量请求正文；可与其他日志统一索引，不能说该表没有用。')
set_review('sys_oper_log', '通用管理审计，控制重叠', '若依操作日志机制仍在使用；与钻井业务审计范围不同，需明确统一入口与保留策略，不应一个请求在多表复制大正文。')
set_review('sys_logininfor', '安全登录记录需要保留', '登录成功/失败审计与工程报警不同；按安全策略确定期限，注意客户端信息不需作为工程主数据。')
set_review('sys_user_online', '在线期间有用，过期清理', '保存在线会话与最后活动时间，属于临时安全状态；过期会话不应当作永久工程记录。')
set_review('sys_config', '系统运行配置保留', '保存通用运行开关和日志期限；工程算法参数以engineering_config为准，不再在此分散出第二套权威默认值。')
set_review('sys_dict_type sys_dict_data', '实际枚举引用时保留', '用于字典维护；固定工程枚举若已经在代码契约中管理，不宜数据库和代码各保一份可冲突的同义枚举。')
set_review('sys_notice sys_notice_read', '公告功能条件保留', '公告发布/已读属于管理配套，不是工程报警；若无需公告可退出相关页面与接口后退役，当前存在实际代码引用。')
set_review('sys_job', '已启用调度任务需要保留', '若依调度定义有实际运行用途；它与闭环按数据事件触发的automation_job不是同一任务类型。')
set_review('sys_job_log', '调度日志按期限保留', '不必永久保存技术任务异常；它不同于工程报警，不应在报警记录页混合展示。')
set_review('gen_table gen_table_column', '开发工具，非生产工程必需', '仅服务代码生成器；可从运行库拆至开发环境，但需同步移除生成器入口及依赖，不能留可用页面而直接删表。')
set_review('drilling_schema_version', '必须保留迁移历史', '虽无Java/Python逐表静态命中，多个SQL初始化脚本实际读写以防重复迁移；不能按扫描0命中当作废表删除。')

assert set(review) == {r['table'] for r in tables}, (set(review) ^ {r['table'] for r in tables})
assert {r['table'] for r in tables} <= set(descriptions)

by_col, by_idx, by_fk, by_ref = (defaultdict(list) for _ in range(4))
for r in columns: by_col[r['table']].append(r)
for r in indexes: by_idx[r['table']].append(r)
for r in foreign_keys: by_fk[r['table']].append(r)
for r in refs:
    assert (ROOT / r['source']).is_file(), r['source']
    assert 0 < int(r['line']) <= len((ROOT / r['source']).read_text().splitlines()), r
    by_ref[r['table']].append(r)

# Resolve schema-only references explicitly instead of declaring unreferenced tables unused.
resource_refs = defaultdict(list)
all_names = {r['table'] for r in tables}
pattern = re.compile(r'\b(' + '|'.join(sorted(all_names, key=len, reverse=True)) + r')\b')
for base in [ROOT / 'ruoyi-java/ruoyi-admin/src/main/resources', ROOT / 'ruoyi-java/ruoyi-framework/src/main/resources']:
    for file in sorted(base.rglob('*.sql')):
        for lineno, text in enumerate(file.read_text().splitlines(), 1):
            for name in set(pattern.findall(text)):
                resource_refs[name].append((file.relative_to(ROOT).as_posix(), lineno))

D = 'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/'
F = 'ruoyi-java/ruoyi-framework/src/main/java/com/ruoyi/framework/'
O = 'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/operations/'

def src(file, label):
    assert (ROOT / file).is_file(), file
    return f'[{label}](../{file})'

def esc(value):
    return str(value).replace('|', '&#124;').replace('\n', ' ')

def code(value):
    return '`' + esc(value) + '`'

def keys(name):
    groups = defaultdict(list)
    for row in sorted(by_idx[name], key=lambda r: (r['name'], int(r['sequence']))):
        if row['non_unique'] == '0': groups[row['name']].append(row['column'])
    out = ['主键：' + code(', '.join(groups.pop('PRIMARY')))]
    for key, cols in groups.items(): out.append('唯一：' + code(', '.join(cols)))
    fk_groups = defaultdict(list)
    for r in sorted(by_fk[name], key=lambda r: (r['name'], int(r['ordinal']))): fk_groups[r['name']].append(r)
    for rows in fk_groups.values():
        out.append('外键：' + code(', '.join(r['column'] for r in rows)) + ' → ' + code(rows[0]['referenced_table']) + '(' + code(', '.join(r['referenced_column'] for r in rows)) + ')')
    if not fk_groups: out.append('本表未定义外键；引用可能由应用校验')
    return '<br>'.join(out)

def runtime_sources(name):
    candidates = sorted((r for r in by_ref[name] if r['kind'] != 'sql'),
                        key=lambda r: (r['operation'] not in ('WRITE', 'READ'),
                                       r['operation'] != 'WRITE', r['source'], int(r['line'])))
    chosen = []
    for r in candidates:
        if any(x['source'] == r['source'] for x in chosen): continue
        chosen.append(r)
        if len(chosen) == 2: break
    if chosen:
        return '<br>'.join(src(r['source'], f"{Path(r['source']).name}，第{r['line']}行") for r in chosen)
    extra = resource_refs[name]
    if extra:
        file, line = extra[0]
        return '未检出Java/Python/XML运行静态引用；SQL定义/初始化见' + src(file, f'{Path(file).name}，第{line}行')
    return '本轮未检出生产静态引用；不能据此直接删除'

# Keep SQL-resource references separate from runtime code references.
with (E / 'runtime-summary.tsv').open('w', newline='') as stream:
    fields = ['table'] + [scope + '_' + metric for scope in ('runtime', 'schema_sql')
                          for metric in ('read', 'write', 'ddl', 'reference', 'files')]
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter='\t', quoting=csv.QUOTE_ALL,
                            lineterminator='\n')
    writer.writeheader()
    for table in tables:
        name = table['table']; row = {'table': name}
        for scope, sql in [('runtime', False), ('schema_sql', True)]:
            selected = [r for r in by_ref[name] if (r['kind'] == 'sql') == sql]
            for metric in ('read', 'write', 'ddl', 'reference'):
                row[scope + '_' + metric] = sum(r['operation'] == metric.upper() for r in selected)
            row[scope + '_files'] = len({r['source'] for r in selected})
        writer.writerow(row)

size_gib = sum(int(t['data_bytes']) + int(t['index_bytes']) for t in tables) / 1024**3
counts = Counter(r['type'] for r in constraints)
assert counts == {'PRIMARY KEY': 109, 'FOREIGN KEY': 85, 'UNIQUE': 37, 'CHECK': 15}
assert len(indexes) == 386

intro = '''# 数据库表设计、用途与持久化审查

项目：**realtime-drilling-engineering-system**。结构采集日期：**2026-12-07**；说明整理日期：**2026-12-08**。本文件替换原先只有表名和字段列表的说明，将当前设计、用户权限、设计问题及逐表建议放在同一份文档。

## 1. 审查结论与范围

**当前设计确实存在不符合既定业务需求的字段，也存在同一内容被重复持久化的问题。不能将现有109张表全部解释为钻井业务必需；也不能仅凭表名或空表就删除。** 问题应分别处理：不属于本层级的字段、同一业务的多个权威来源、完整大对象重复写入、开发工具遗留、缺少保留期限的运行记录。

本轮核对实际本地MySQL库`ry`的结构元数据，以及Java、Mapper、Python和初始化SQL的引用。数据库连接为只读事务，只查询`information_schema`，最后`ROLLBACK`；没有查询用户账号行、口令、原始报文或其他业务记录，没有执行建表、修改、迁移、删除、系统启动或功能调用。因此以下可确认结构与源码行为，不能据此确认已有业务行全部一致、历史数据全部有效或已回收任何空间。

当前结构为**109张表、1062列、109个主键、37个唯一约束、85个外键约束、15个检查约束**。386条索引列记录不等于386个独立索引。63张表未定义本表发出的外键；这不等于它们无业务关联，部分关系由应用或JSON维护。上一版文档的107表、1055列已过时。

证据：[实际表元数据](evidence/database-design-review-20261207/tables.tsv)、[1062列](evidence/database-design-review-20261207/columns.tsv)、[索引](evidence/database-design-review-20261207/indexes.tsv)、[约束](evidence/database-design-review-20261207/constraints.tsv)、[外键](evidence/database-design-review-20261207/foreign-keys.tsv)、[只读查询](evidence/database-design-review-20261207/read-only-query.sql)。源码引用证据另见[逐位置清单](evidence/database-design-review-20261207/runtime-references.tsv)和[逐表静态计数](evidence/database-design-review-20261207/runtime-summary.tsv)。计数采用同一行SQL关键词启发式，不能识别所有多行拼接和动态SQL；0次命中只能作为人工核查线索。

本次读取的是当前工作区代码，其中已有其他工作尚未提交的修改；本次文档提交不包含那些修改。结构元数据采集时系统其他进程可能仍在运行，数据页估算不是跨查询严格一致的业务数据时点。

## 2. 数据为什么要分层保存

| 层次 | 当前主要表 | 应保存的内容 | 不应混入的内容 |
| --- | --- | --- | --- |
| 工程实体 | block、field、well、wellbore | 区块、井场/井组、井、井眼身份及关系；井口、井型等所属层的基础信息 | 区块井场的虚构井口位置、每次界面展示的复制数据 |
| 原件与解析 | data_file、source_document、document_parse/section、source_extraction、source_review | 原件索引、解析版本和来源定位、清洗映射、人工修正与确认依据 | 在每张表复制整份原件、整张已入库轨迹或不需要的业务数据 |
| 正式轨迹与靶点 | survey_version/station、trajectory_version/head、target、trajectory_target_point | 可计算测点、版本身份、当前指针、设计靶区及实钻入靶数据 | 用解析候选直接覆盖已确认正式数据；用设计靶心冒充实钻入靶点 |
| 计算成果 | anti_collision_*、trajectory_plan*、prediction_task | 执行依据、实际参数、结果、历史与报告引用 | 为每个入口再复制全部输入和全部结果 |
| 自动运行 | realtime_*、automation_*、connector_run | 幂等身份、消费进度、断点、租约、待办、触发状态与必要对账 | 把所有瞬时状态永久保存为工程成果；把任务故障混入工程报警 |
| 账号和配套 | sys_user/role/menu等、account_*、授权关系、审计 | 身份、权限、数据范围、会话撤销和必要操作记录 | 公司业务模型、与本系统无关的通用开发样例、明文口令或密钥 |

`field`在当前项目中表示井场/井组，`block`才是区块。数据库物理列名与前端变量名允许通过明确映射对应；本审查不要求跨前端、后端、数据库机械统一命名。

下图表示数据职责与引用方向，不代表所有连线都有数据库外键。

```mermaid
flowchart LR
    A[原件文件索引] --> B[解析版本与人工确认]
    B --> C[正式轨迹版本与测点]
    C --> D[防碰、预测、再规划成果]
    E[全系统工程配置版本] --> D
    D --> F[工程报警及处理记录]
    D --> G[报告文件索引]
    H[闭环事件与增量进度] --> D
    C --> H
```

### 2.1 工程关系与多分支井

物理归属为“区块→井场/井组→井→井眼”，一个井可以有多个井眼，井眼可以有父分支。`drilling_field_wellbore`表达井场引用的井眼，包含共享邻井用途；`drilling_neighbor_selection`表达某个参考井眼对邻井眼的包含/排除及版本策略。这两种引用不能当成物理归属。

当前`drilling_well.field_id`与`drilling_well_catalog.field_id`并存，部分目录查询使用`COALESCE(catalog.field_id,well.field_id)`。`drilling_engineering_node`还保存目录节点名及扩展属性。它们构成多处可能描述同一归属的来源，应确定实体外键为权威、目录只引用。未检查现有业务行前，不能说已经发生具体井串组，也不能直接删除任何一份关系。

防碰参与表以井ID与轨迹版本ID记录参与者，井眼需通过`drilling_trajectory_version`追溯。当前版本指针按“井眼+设计/实钻”区分是正确方向。`drilling_target`显式只有井归属、没有井眼外键，井眼选择依赖更上层业务绑定；多井眼各自靶区是否始终隔离仍需专项数据与接口验证，不作已通过结论。

### 2.2 原件、文件版次、业务修订与数值版本

以下几种版本具有不同含义，并非只要名字都叫“版本”就应合并：

| 版本 | 由什么区分 | 主要存储 | 解决的问题 |
| --- | --- | --- | --- |
| 原件文件版次 | 同一工程节点、用途下更换了哪个原件 | engineering_document_file及file_identity；data_file保存物理文件信息 | 文件名/用途/版次唯一、保留修订说明、下载正确原件 |
| 解析版本 | 同一原件由哪一版解析器解析、内容摘要是否变化 | document_parse及section；source_extraction保存候选轨迹 | 解析逻辑改变后能够比对，不覆盖当时人工核对依据 |
| 设计业务修订 | 原始设计、变更设计等成果修订 | engineering_revision及revision_data | 业务修订说明与成果归属；同一剖面节点和详细点应共用业务修订 |
| 正式数值轨迹版本 | 某井眼某类轨迹的可计算数据发生变化 | survey_version、trajectory_version、station、revision、provenance | 增量接入、复测、内容去重、固定历史计算输入 |
| 当前版本 | 当前正式采用哪一版 | trajectory_head；engineering_head管理当前业务修订 | 切换当前版本不改写过去的计算记录 |

当前`file_identity`已有“节点+文件名”“节点+主要用途+版次”“节点+主要用途+内容哈希”唯一索引，这是有价值的数据库保护。额外多用途目前在JSON中记录，而唯一约束只覆盖单列`document_role`：不能将它描述为对每个附加用途都已建立同类数据库约束。是否需要每个用途都唯一，应先明确多用途文件的同一版次语义，再设计用途关联，避免任意新建另一套文件版号。

`survey_version.version_no`仍是旧井级序号，`trajectory_version.trajectory_version_no`是井眼与用途内的业务数值序号；当前代码还同步旧`is_current`。它们需要兼容迁移，不能把井级标志当多井眼唯一当前值。正式发布应同时验证井眼归属、来源确认、版本类型、预期当前版本，再事务性更新相关指针。

## 3. 用户、角色与数据范围

### 3.1 账号如何存储

`sys_user`是唯一账号主体，存用户ID、登录名、显示名、状态及密码摘要等。`drilling_account_policy`是它的访问策略扩展；`drilling_account_identifier`是不可变标识映射，并不是第二套独立用户。映射表只保证标识字符串唯一，用户ID是普通索引，不能声称数据库强制一用户只对应一个标识。

目前代码支持ADMIN（管理员）、ENGINEER（工程人员）、GUEST（游客）三类账号。管理员具有全部模块和操作权限；工程人员通过角色、模块和数据范围授权；游客同时受有效访问时段与模块限制。一个用户可关联多个角色，也可访问多个授权井场；一个井场可以授权多名用户。

| 权限层 | 表 | 实际作用 |
| --- | --- | --- |
| 账号是否可用 | sys_user、account_policy、revoked_session | 停用/删除、游客有效期、强制改密、撤销会话 |
| 等级允许模块 | role_policy | 为账号等级设置模块上限 |
| 角色允许模块 | sys_user_role、sys_role、role_module | 用户有效角色授予哪些模块，不能突破等级上限 |
| 账号个体限制 | account_policy.modules_json | 当前仅游客作为额外模块限制；工程人员不是依靠这一字段独立授权 |
| 页面与操作 | sys_menu、sys_role_menu、menu_setting | 菜单开关、父菜单停用与具体操作权限；页面可见不等于自动有数据写权限 |
| 工程数据范围 | sys_dept、sys_role_dept、field_organization、field_member | 用户可查看/操作哪些井场数据；这里使用field_id合理，不表示算法配置按井场生效 |
| 岗位信息 | sys_post、sys_user_post | 人员岗位资料，与角色授权不同，非轨迹计算必需 |

实际模块权限取“等级允许模块∩有效角色授权模块∩游客自身限制（适用时）∩已启用模块”；工程数据范围另由`DrillingDataScope`计算。当前部门用于组织与授权，不代表系统要求增加公司主数据。施工单位是工程资料属性，不能直接等同于账号部门或公司。

### 3.2 账号设计的实际不足

当前`SysPasswordService.encryptPassword`使用`MD5(登录名+密码+salt)`，不能称为现代自适应密码散列。若后续修复，应采用Argon2id、bcrypt等带成本参数的散列，并设计旧账号登录后的渐进升级；现有`password varchar(50)`也需要按所选方案扩大，而不能只换算法不迁移字段。此次没有读取任何密码值或变更账号。

实际索引元数据中`sys_user`只有用户主键，未见登录名的数据库唯一索引。即使接口有重复检查，也需要进一步检查并发建号和删除账号重用规则，再增加适当的数据库唯一性保护。不能未经检查直接对历史账号加唯一约束。

`drilling_account_lock`、`drilling_role_node`未发现现有生产静态读写，属于遗留候选；不要将其展示为一套能生效的权限机制。`drilling_role_policy`、`drilling_role_module`和`sys_role_menu`有不同职责，不能仅因都与权限相关就全部合并成一列JSON。

## 4. 已确认的问题及处理建议

以下“确认”针对结构和明确源码写入，不代表已逐行验证历史业务数据。

| 问题 | 当前证据与影响 | 应如何处理 | 结论强度 |
| --- | --- | --- | --- |
| 区块/井场井口坐标 | block和field均有wellhead_n/e；井口位置属于井，井眼分支参考另行处理 | 取消这些字段的写入口，检查旧值迁移，确认无读取后退役列 | 已确认层级设计偏离需求 |
| 重复基础信息列 | description与remark、status与enabled、source_reference并存；用户已明确无需基础来源及重复备注 | 说明和启用状态分别只保留一套含义，不再保存重复输入；需追踪历史读取后迁移 | 已确认字段重叠，尚未核对每行业务值 |
| 井的归属多来源 | well.field_id、well_catalog.field_id及目录扩展可能描述同一关系 | 确定一个权威归属外键，目录和共享邻井只引用，不各自允许修改 | 已确认多来源，是否已有冲突未查 |
| 旧井场算法默认值 | engineering_config是全局算法权威，但field_config和field.config_json还在库中 | 退役旧算法副本；有实际含义的坐标基准不能随之误删；全局参数不新增field_id | 已确认兼容层并存，不能说当前全局覆盖未实现 |
| 当前轨迹双重标志 | trajectory_head按井眼/用途维护，同时兼容更新survey_version.is_current | 全部运行读取迁移至井眼head后再退出旧标志，固定历史版本不受当前切换影响 | 已确认双重状态 |
| 执行输入/配置双存 | center_execution.start先写input/config，complete通过INSERT SELECT复制到center_snapshot且执行行留存 | 同一任务保留一份权威执行依据，其他中心表改为引用或查询；没有正式版本引用的独立计算仍需保留必要输入 | 已确认相同列复制 |
| 再规划防碰结果双存 | AlgorithmResultStore先将整个result写plan.result_json，再将其中collision_evaluation写plan_collision_design | 保留防碰设计实体及引用，去掉另一份相同完整子结果；兼容旧历史和报告读取 | 已确认同对象重复写入 |
| 解析提案/确认重复内容 | 导入时metadata复制到review.proposed；确认时confirmed又写review和source_document.metadata | 正式确认值留一份，提案引用解析版本，人工改动保留差异及来源；保留修订可追溯性 | 已确认复制行为，不估算所有历史内容相同 |
| 全文预览与正式数据界限不清 | section服务分页原文和插图，extraction服务轨迹候选，station服务正式计算；多个载荷可能包含相同行 | 原件保留于文件存储；正文可按需解析/外置，正式值只在业务版本权威存储；不应因此减少必要解析字段 | 功能不同，存在载荷重叠风险 |
| 防碰分块缺少显式引用关系 | 块表只有block_key/payload/created_at，任务manifest通过JSON引用；代码会验证块存在并解压读取 | 建立任务-块引用与保留规则后清理无引用块；不能按创建时间直接删，不能让重启丢曲线 | 已确认引用设计及未检出自动回收；是否存在孤块未查 |
| 调度完成态载荷与保留边界 | automation_job保留input/result/error/租约；进程恢复需状态，但成果在领域表中也存在 | 完成后保存版本/成果引用及耗时；运行故障不做永久工程报警；恢复重试窗口与最终历史分开 | 结构与运行用途确认，具体历史负载未查 |
| 多套审计 | account_audit记录授权变更，audit_log记录业务变更，system_audit记录请求结果，若依另有oper_log | 分清职责并统一检索，避免多处复制大正文；不能一概删登录与接口日志 | 已确认多机制存在，不等于所有日志均重复 |
| 开发工具留在运行库 | gen_table/gen_table_column属于代码生成器 | 如生产不提供代码生成器，可移至开发环境并移除运行入口 | 已确认非钻井业务必需，但有工具代码依赖 |
| 账号凭证算法与唯一性 | 旧加盐MD5及未见登录名唯一索引 | 单独做兼容登录迁移与重复账号检查，保住现有账号可用性 | 已确认代码/索引事实，未检查账号实际数据 |

不需要在数据库永久保存的典型内容：可重建且没有用户保存要求的界面瞬时状态、GPU高频指标、调度已结束后的整份重复输入输出、重复的解析确认全文，以及无业务需求的开发工具配置。但待办进度、去重身份、正式版本、历史防碰结果和报警处理状态是不同性质，不应放入上述清理范围。

已有的去重处理也需要保留：`CollisionResultStorage.summary`会从任务汇总剔除完整`profile`，井对数据由结果与分块恢复；`CenterTaskSnapshots.auditInput`在有正式版本引用时会去掉完整历史轨迹和邻井几何，但保留不可由实测版本重建的预测扩展段。因此不能把所有任务输入都说成完整轨迹副本，整改应针对仍存在的双份执行依据与重复子结果。

### 4.1 体积证据

以下来自`information_schema.TABLES`的InnoDB数据页与索引分配估算，**不是精确业务数据量、精确行数或可回收空间**。删除记录也未必立即降低文件占用。此次没有扫描大型业务JSON，也没有测量重复载荷的实际比例。

'''
intro += '| 表 | 数据页+索引分配估算（MiB） | 行数估算 | 审查关注点 |\n| --- | ---: | ---: | --- |\n'
size_notes = {
 'drilling_collision_profile_block':'历史扫描明细分块的引用与生命周期；保留所有仍被引用的块',
 'trajectory_plan':'轨迹完整成果及嵌套防碰结果',
 'anti_collision_result':'井对成果与历史曲线引用',
 'trajectory_plan_collision_design':'与plan内嵌防碰子结果的双份写入',
 'drilling_center_execution':'输入与配置及其运行副本',
 'drilling_center_snapshot':'复制的执行输入/配置',
 'drilling_source_document':'元数据承载的大对象',
 'drilling_source_review':'提案/确认与元数据副本',
 'anti_collision_task':'当前汇总已剔除profile；旧历史载荷未逐行核对',
 'drilling_source_measurement':'必要MWD等测量数据与重复轨迹列',
 'drilling_source_extraction':'候选测点载荷',
 'drilling_document_section':'预览正文/表格/插图载荷',
}
for t in sorted(tables, key=lambda t:int(t['data_bytes']) + int(t['index_bytes']), reverse=True)[:12]:
    mb=(int(t['data_bytes'])+int(t['index_bytes']))/1024**2
    intro += f"| {code(t['table'])} | {mb:,.1f} | {int(t['estimated_rows']):,} | {size_notes[t['table']]} |\n"
intro += f'\n全库这两类分配值合计约**{size_gib:.2f} GiB**。容量问题主要集中在少数大对象表；仅删空闲小表不会解决主要占用。\n'
intro += '''
## 5. 哪些数据应保留多久

下表区分“已有机制”和“建议”，未实现的期限不能当成系统已经自动执行。

| 数据 | 当前已核对情况 | 建议边界 |
| --- | --- | --- |
| 正式工程实体、确认轨迹、设计修订、实钻入靶、采用的模型版本 | 有持久化表与关联；本轮未验证全部历史一致性 | 随业务保留；删除前检查防碰、预测、报告、修订和来源引用 |
| 防碰历史及规划防碰设计 | 持久化成果和分块正在使用；未见通用无引用块回收 | 保留用户要求的历史，不因程序重启或短期清理丢失；只回收无保留成果引用的块 |
| 接口运行对账日志 | ConnectorCenterController每日清理，保留天数取max(90,配置值) | 不少于90天；不要误删这些日志以满足“任务运行故障不保存” |
| 原始接入事件和去重身份 | 用于去重、冲突隔离与恢复；不等于connector_run的90天策略 | 制定来源重发/补拉窗口，归档正文仍保留必要身份；本轮未证实已有统一自动清理 |
| 待办、租约、合并事件与触发进度 | pending处理后删除；trigger_state/scope保留用于增量控制 | 待办处理完成退出队列，保留最近进度；不能清空后让系统只能手动全量扫描 |
| 未形成成果的中心任务失败 | CenterTaskSnapshots.fail及重启恢复删除部分无source的执行行 | 不保存为永久业务成果；其他自动任务表的失败字段并不自动同步删除，需统一处理 |
| 报警、确认、解除和通知 | 存在独立报警与通知/已读表 | 保留真实工程风险可追溯链，技术故障不得混入 |
| 过期会话撤销、临时文件 | DrillingMaintenance有过期会话与临时文件清理 | 依各自有效期清理，不能据此宣称所有大表都有保留策略 |
| 个人草稿、视图偏好、技术审计、训练文本日志 | 各表/文件机制不同，未见一套覆盖全部对象的期限 | 用户主动保存才持久化草稿；轻量偏好可本地保存；日志有明确期限和脱敏 |

## 6. 全部109张表的职责、关系与字段

每行包含实际全部字段、主键/唯一约束/外键、保留理由与调整建议；未列出的普通索引在证据TSV中完整保留。字段列表按数据库列序排列，不将JSON内的业务键虚构为物理列；JSON的内部对象仍需要接口契约、校验和版本约束，不能因为有JSON列就认为结构已经规范。

“必须持久化”说明当前业务需要这种信息，不表示现有字段、索引和历史数据全部没有问题；“遗留候选”不表示可以直接删表。源码列用于定位实现，不替代本行的用途解释。

| 表 / 中文用途 | 当前职责 | 实际主键、唯一约束与外键 | 是否需要持久化及设计意见 | 全部字段（列名、类型） | 实现依据 |
| --- | --- | --- | --- | --- | --- |
'''
rows=[]
for t in tables:
    name=t['table']; label,purpose=descriptions[name];decision,reason=review[name]
    fields='<br>'.join(code(c['column'])+' '+esc(c['type']) for c in by_col[name])
    rows.append('| '+ ' | '.join([code(name)+'<br>'+label, purpose, keys(name), '**'+decision+'**。'+reason, fields, runtime_sources(name)]) + ' |')

ending='''
## 7. 如果整改，应如何保持原功能

本轮没有执行下列整改。迁移顺序应以功能依赖为依据，不能先删表再发现页面或历史记录失效。

| 顺序 | 操作 | 必须验证的原功能 |
| --- | --- | --- |
| 1 | 备份并核对实际业务引用；指定每类主数据、参数、成果的权威来源 | 四级目录、共享邻井、多分支归属、原件下载、权限隔离 |
| 2 | 停止新增重复payload；保留旧数据读取兼容；执行表/成果表改为引用同一版本依据 | 手工计算、自动增量防碰、历史详情、预测、再规划、计时、报告生成 |
| 3 | 合并井归属与旧当前标志；退出井场算法默认副本 | 多井眼当前设计/实钻版本、全系统参数统一生效、历史参数可重现 |
| 4 | 解析与确认改为一份权威内容加来源/人工差异 | DOC/DOCX/PDF/表格及专业交换格式的完整字段、末尾靶点、人工修改、格式恢复 |
| 5 | 建立任务-明细块显式引用并核对保留成果 | 重启后防碰详情、增量块复用、图表/报告曲线、历史扫描不丢失 |
| 6 | 给调度、日志和临时对象分别定义保留机制 | 自动重连/补拉、幂等去重、失败恢复、接口日志不少于90天、工程报警可追溯 |
| 7 | 针对账号摘要与唯一性做兼容迁移；隔离可选开发工具 | 旧账号登录、改密、授权与撤销、工程数据范围、普通用户不能提权 |
| 8 | 最后清理无引用历史副本和退役列/表，验证后再评估空间回收 | 前后端回归、数据库约束、备份恢复、性能；不得通过减少业务字段或取消功能换性能 |

目标是减少重复内容和歧义，不是把所有表挤成一张大JSON，也不是为凑少量表取消用户要求的版本管理、持久化防碰、自动控制和可追溯报警。

## 8. 本轮验证与限制

本轮已完成：109表、1062列及全部约束/索引元数据覆盖核对；源码引用位置的文件存在和行号有效检查；逐表持久化判断覆盖检查；只读SQL范围检查；文档重复生成一致性和Git空白检查。核验记录见[verification.txt](evidence/database-design-review-20261207/verification.txt)。

本轮修改范围只有此说明、其生成/覆盖核验工具及结构审查证据，未修改前端、后端业务实现、配置、数据库结构、账号、实验数据或文件解析结果。没有启动服务、调用业务接口或执行数据库写操作。原有其他未提交修改未纳入本轮提交。

未验证：运行进程是否正使用当前工作区版本；历史数据是否已有双归属/双指针冲突；各大JSON的实际重复比例；是否存在孤立防碰块；动态SQL或仓库外消费者；全部页面、接口和计算的运行回归。本轮不应声称已修复上述设计问题，也不能以文档检查宣布整个系统其他功能已全部回归通过。

## 9. 关键源码依据

'''
sources=[
(D+'EngineeringConfigService.java','全局配置加载、版本保存与effective覆盖'),
(D+'DrillingFieldConfigController.java','旧井场接口与全局配置兼容路径'),
(D+'TrajectoryVersionSupport.java','井眼当前版本、来源校验及旧is_current兼容'),
(D+'SourceRegistryController.java','原件登记、解析建议、人工确认及正式轨迹发布'),
(D+'SourceContentService.java','结构版本、表格/段落分页与插图读取'),
(D+'EngineeringTableService.java','工程表格、测量值与单位持久化'),
(D+'AlgorithmResultStore.java','正式预测/规划结果及重复防碰子结果写入'),
(D+'CollisionProfileBlocks.java','防碰块存储、存在校验和展开读取'),
(D+'centers/CenterTaskSnapshots.java','执行输入/配置复制与部分失败清理'),
(D+'AutomationCoordinator.java','事件、待办、任务及增量控制调度'),
(D+'NativeEngineSupport.java','参数有效性校验与遗留手工确认接口'),
(D+'centers/ConnectorCenterController.java','接入日志与不少于90天保留机制'),
(D+'centers/ConnectorCredentialVault.java','接口凭据AES-GCM加密或环境变量引用'),
(F+'security/DrillingAccountPolicy.java','账号等级、模块交集和操作权限'),
(F+'security/DrillingDataScope.java','部门、井场成员及数据授权范围'),
(F+'shiro/service/SysPasswordService.java','现有密码摘要算法'),
(O+'DrillingOperationAuditAspect.java','请求审计内容与耗时'),
(O+'DrillingMaintenance.java','过期会话和临时文件清理'),
]
for file,label in sources:
    ending+='- '+src(file,label)+'\n'

content=intro+'\n'.join(rows)+'\n'+ending
assert content.count('| `') >= 109
assert content.count(' | 实现依据 |') == 1
for name in {t['table'] for t in tables}:
    assert sum(line.startswith('| `'+name+'`<br>') for line in content.splitlines()) == 1, name
for c in columns:
    row=next(row for row in rows if row.startswith('| `'+c['table']+'`<br>'))
    assert code(c['column'])+' '+esc(c['type']) in row, c
OUT.write_text(content)
print(f'写入 {OUT.relative_to(ROOT)}：109表、1062列；{len(content):,}字符。')
