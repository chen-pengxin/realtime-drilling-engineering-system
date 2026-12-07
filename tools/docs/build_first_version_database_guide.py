"""Generate the current database guide from saved structure metadata, without DB access."""
from pathlib import Path
import json
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[2]
assert ROOT.name == 'realtime-drilling-engineering-system'
E = ROOT / 'docs/evidence/first-version-model-20261208'
schema = json.loads((E / 'schema.json').read_text())
dictionary = json.loads((E / 'schema-labels.json').read_text())
descriptions = dictionary['descriptions']
labels = dictionary['labels']

columns = defaultdict(list)
for row in schema['columns']:
    columns[row['table_name']].append(row)
fks = {(r['table_name'], r['column_name']): f"{r['referenced_table']}.{r['referenced_column']}" for r in schema['foreign_keys']}
indexes = defaultdict(lambda: defaultdict(list))
for row in schema['indexes']:
    indexes[row['table_name']][(row['index_name'], row['non_unique'])].append(row['column_name'])

def category(name):
    if name.startswith('drilling_import_'): return '文件与限时解析缓存'
    if name in {'data_file', 'drilling_file_source'} or name.startswith('drilling_engineering_') and name != 'drilling_engineering_config': return '文件与工程资料版本'
    if name in {'drilling_engineering_config'}: return '工程统一参数'
    if name.startswith('drilling_automation_') or name in {'drilling_task_run', 'drilling_task_event'}: return '工程闭环控制'
    if name.startswith('anti_collision_') or name in {'drilling_collision_profile_block', 'drilling_neighbor_selection'} or name.startswith('drilling_alarm'): return '防碰评价与工程报警'
    if name.startswith('training_') or name in {'model_version', 'prediction_task', 'drilling_training_generation', 'drilling_incremental_learning'}: return '轨迹预测与模型训练'
    if name.startswith('trajectory_plan') or name == 'drilling_workspace_draft': return '轨迹再规划'
    if name.startswith('drilling_realtime_') or name in {'drilling_connector_run', 'drilling_data_quality_issue', 'drilling_center_origin'}: return '实时接入与数据来源'
    if name.startswith(('sys_user', 'sys_role')) or name.startswith(('drilling_account_', 'drilling_role_', 'drilling_revoked_')) or name in {'sys_dept', 'sys_post', 'drilling_well_group_member', 'drilling_well_group_organization'}: return '用户角色与数据范围（保留原语义）'
    if name.startswith(('sys_', 'gen_')) or name in {'drilling_schema_version','drilling_operation_log','drilling_ui_preference','drilling_menu_setting','drilling_maintenance_result','drilling_center_report'}: return '系统管理与运行维护'
    return '基础数据管理：区块→井组→井→井眼'

def esc(value):
    return str(value).replace('|', '／').replace('\n', ' ')

def table(headers, rows):
    return '\n'.join(['|'+'|'.join(headers)+'|', '|'+'|'.join('---' for _ in headers)+'|'] +
                     ['|'+'|'.join(esc(x) for x in row)+'|' for row in rows]) + '\n'

groups = defaultdict(list)
for row in schema['tables']:
    assert row['table_name'] in descriptions, row['table_name']
    groups[category(row['table_name'])].append(row)

intro = '''# 首版数据库结构与业务数据保存说明

本文对应 **realtime-drilling-engineering-system**，核对日期为 2026-12-08。正文、表结构、测试过程、结果和页面证据集中在这一份文档。结构取自运行库的 information_schema；截图来自可见 Chrome 中实际打开的 Vue 页面，未用静态页面代替系统。

## 1. 本次修改的结论与边界

本次将井组业务命名统一为数据库 `well_group`、Java／Vue `wellGroup`，工程层级为“区块→井组→井→井眼”。`drilling_well_alias`、`drilling_field_config` 及改名后的 `drilling_well_group_config` 均已移除。没有把旧产品兼容作为首版需求；开发中已有数据只做一次结构整理，整理完成后不运行双表兼容读写。空库直接使用首版结构。

原 `drilling_well_alias` 用于将外部井号、别称关联到某一口井；原 `drilling_field_config` 用于给井组保存一套参数。首版身份以确认后的工程层级和井号为准，工程默认参数是全系统统一的，因此不再需要这两张表。解析时识别同义列名应由解析匹配规则处理，不应由井别名表代替。

文件管理保留原件与业务属性。清洗后的正式数据进入相应业务表；正文、表格候选及大测点数组只放进限时缓存，确认后或过期后清除。不能把“删除解析中间表”理解成“删除测斜、设计、入靶、模型训练等正式成果”。

当前为 **101 张实体表、3 个只读缓存视图**。这不是声称表数量已降至最少：本轮删除了一批重复解析表，同时补上了之前缺失的正式业务表；用户要求保留的账号权限结构以及框架表仍保留。后文逐表列出全部字段，说明每张表承担什么责任。异构业务行目前采用受约束的 `record_json`，没有宣称每个业务字段都已拆成独立 SQL 列。

## 2. 对本次各项要求的处理

|要求|首版实现|核对方式|
|---|---|---|
|井别名、井组专属配置不需要|删除别名表和井组专属配置表；工程参数只取全局配置|正式库不存在目标旧表|
|井组统一用 well_group／wellGroup|表、列、接口、权限标识、Java／Vue／Python业务标识同步修改|正式库无 field_id／field_name／field_code 列；活动接口使用 well-groups；浏览器核对 wellGroups 授权选项及井组部门列表均200|
|文件只管理原件和业务属性|原件、来源、文件版次、资料修订相互引用；原件内容只存一份|原件下载 SHA-256 与上传内容相等|
|不永久保存清洗前中间值|30分钟解析缓存，确认后清除；每60秒清理过期缓存及大解析字段|确认、缓存重建、未确认文件过期清理分别实测通过|
|需要的正式业务数据应保存|基础、靶区、节点、明细、测斜、入靶、地层、钻具、泥浆、日志、钻时、误差参数、训练生成结果均有正式存储|接口读写、迁移数量核对、浏览器显示|
|实时和文件等多源关联|文件 source_id、实时 source_name／source_key、轨迹来源链及业务行 _provenance|真实文件确认和隔离实时帧接入|
|全系统工程统一参数|drilling_engineering_config 一张表管理六组参数，不含井组外键|无层级选择的全局接口及真实六栏页面|
|首版无需旧系统兼容|空库使用 ruoyi-base.sql + drilling-schema.sql；不再依次加载几十个历史迁移文件|真实空库启动，业务表为空|
|用户、角色和数据范围不变|保留原授权语义；只改井组物理命名和权限标识中的对应词|8类受保护关系全量摘要相等；用户权限及资料一致，授权登录正常更新登录时间／IP|

`field` 作为“字段”的通用编程词及原文件中的 `FIELD／Site` 列名仍可存在；它们不是系统井组实体名称。原件本身不被重命名。结构整理代码中保留被退役表名，仅用于这一次已存在开发库的转换，不是旧接口或旧表的常态兼容。

## 3. 基础数据按四级管理

### 3.1 区块、井组、井与井眼

区块通过 `block_id` 关联井组，井通过 `well_group_id` 记录唯一物理井组，井眼通过 `well_id` 归属于井。多分支井通过 `parent_wellbore_id` 表示井眼父子关系。`drilling_well_group_wellbore` 表示“该井组可以使用哪些井眼”，支持引用邻井；不能拿它反向修改井的物理归属。

区块、井组的地区与管理属性保存在各自主表。井口位置、井型及井别属于井实体。井眼的基础数值保存在 `drilling_wellbore_basic`；坐标与误差参考保存在井眼 `reference_json`，前端入口为井眼层级的“轨迹误差参数”。系统统一默认值与具体井眼参考数据职责不同。

正式页面只读核对：工程项目管理能够读取现有目录，未向正式库加入测试井。

![正式工程目录](evidence/first-version-model-20261208/14-production-catalog.png)

### 3.2 用户要求的每类正式数据

|前端业务内容|正式存储|归属／区别|
|---|---|---|
|基础数据|drilling_block、drilling_well_group、drilling_well、drilling_wellbore、drilling_wellbore_basic|身份与层级在主表；井眼可选业务值在 values_json|
|靶区数据|drilling_target|设计几何与容差；当前按井和靶区名称管理，表中没有 wellbore_id 列，不能把它写成已完成井眼级物理外键隔离|
|设计轨道节点数据／井剖面设计表|drilling_design_node|survey_version_id 指向 DESIGN 正式版本|
|设计轨道详细数据|drilling_trajectory_station|所属版本 trajectory_kind=DESIGN|
|实际轨迹测斜数据|drilling_trajectory_station|所属版本 trajectory_kind=ACTUAL|
|实钻轨迹入靶数据|drilling_trajectory_target_point|井眼＋轨迹版本；来自明确实钻入靶记录|
|地层数据|drilling_formation|井眼＋行序；字段见下文业务字段表|
|钻具参数|drilling_bha_run、drilling_stabilizer、drilling_motor、drilling_bit|分别为组合、稳定器、螺杆、钻头|
|日钻井液性能|drilling_mud_property|井眼＋取样／井段等业务属性|
|钻井日志|drilling_daily_log|日期、时段、井段及工况|
|钻时数据|drilling_time|测深对应钻时与钻速|
|轨迹误差参数|drilling_wellbore.reference_json；正式版本 reference_json|井眼当前参考和固定版本实际采用的参考分别有明确职责|
|额外 MWD 等测量值|drilling_mwd_measurement|文件 source_id 或实时 source_name，保留 MD／时间连接键；不重复整份轨迹几何|
|模型训练数据生成表|drilling_training_generation|轨迹版本＋内容哈希去重，保存生成样本及有效数量|

### 3.3 清洗、合并及来源

解析器只把系统需要的业务分组提交到确认页，套管等不需要的资料不进入这些正式表。界面表名与工程表 schema 一致，不能把一份实际测斜以“实测轨迹”和“随钻测量数据”重复发布两次。MD、井斜、方位、垂深、坐标等几何值写入正式轨迹表；钻压、转速、排量等额外通道写入 MWD 表。

工程行按业务身份合并：地层按底界深度，钻具按使用井段，泥浆按取样时间／深度，日志按日期／时段／井段，钻时按测深。同一观测的多个来源汇入 `_provenance`；相同值合并，冲突值置空并保留候选冲突，不自动选择一个来源覆盖另一个。缺失值不补造。来源定位可包含 source_id、source_locator、source_row。

### 3.4 实际页面与数据例子

隔离样例井为“首版验证区块／首版验证井组／FV-1／FV-1主井眼”，不属于真实工程资料。实钻 XLSX 有封皮、301个测点及末尾实钻靶点。井口基准 N=4000000m、E=500000m，轨迹为局部位移0的直线验证数据；发布后前端显示井口位移为0，不能再次减去井口基准。

![井眼基础数据](evidence/first-version-model-20261208/05-basic.png)

![正式实际测斜数据](evidence/first-version-model-20261208/03-survey.png)

![独立的实钻入靶数据](evidence/first-version-model-20261208/04-actual-target.png)

设计样例有4个剖面节点，正式明细有41个点，两个表绑定同一个设计版本。编辑未钻节点生成新正式版本，恢复时重新指向原版本；不会仅恢复节点而留下新明细。

![设计节点表](evidence/first-version-model-20261208/07-design-nodes.png)

![设计明细表](evidence/first-version-model-20261208/08-design-details.png)

## 4. 文件管理为何保留这些关系

### 4.1 用户看到的文件属性

|界面属性|实际保存位置|含义|
|---|---|---|
|文件名称|data_file.display_name／original_name 及资料文件显示属性|用户显示名与原件名|
|工程层级|drilling_engineering_node → 实体ID|区块、井组、井、井眼的归属|
|文件用途|drilling_engineering_document.document_role 与文件用途属性|工程设计、测斜数据、钻井报表、固井数据、完井数据；一份原件可含多种用途|
|文件版次|drilling_engineering_document_file.edition_no|此资料原件的版次|
|文件修订原因|工程修订说明及相应文件属性|业务修订说明，不是Python解析运行日志|
|文件|drilling_file_source.file_id → data_file.object_key|原件只保留一份字节|
|文件状态|资料文件 usage_state 等业务状态|供使用、预览及禁用控制|
|文件格式|source_format／representation_format／content_type|原件实际格式|

![真实隔离上传解析页](evidence/first-version-model-20261208/10-complete-upload.png)

![文件管理列表](evidence/first-version-model-20261208/11-files.png)

页面属性不要求与数据库一张表逐列一一对应。原件是物理对象，资料是工程用途，版次是某资料的文件表示，正式数据版本是可计算成果；若把这些全部揉成一行，原件多用途、重传复用、设计编辑及成果恢复会互相覆盖。保留这些关系表是为了现有功能，不用于保存重复文件内容。

`source_path` 不再保存上传者电脑绝对路径，只保留内部定位名称／安全相对名。真正的存储寻址使用 `data_file.object_key`，避免搬迁服务器时依赖原电脑路径。预览和原件下载通过授权接口读原件，不开放任意本机路径。

### 4.2 从上传到正式业务数据的顺序

1. Vue 在所选工程层级上传文件；Java校验权限、大小、文件身份，登记原件和相对对象键。
2. Python按原件格式解析，识别业务表、列名和单位，清洗需要的值；Java把待确认的正文结构及轨迹候选写入30分钟缓存。
3. 前端逐项确认名称、层级、用途、版次等属性，查看清洗后的业务分组；手工映射选择仅保存小型映射规则，供重新解析时重放。
4. 确认事务写入正式轨迹头、测点、节点、靶区／入靶、工程数据及来源关系；按内容摘要复用版本或创建新版本，并更新当前指针。
5. 事务提交后清除解析缓存和大解析字段。后续需要预览或下载恢复文件时，读取原件与正式版本，必要时重新解析限时缓存。
6. 原件下载返回上传字节；PATCHED下载按选定正式版本及原件适配器恢复支持的字段。不能把原件下载成功当作所有格式已完全逆恢复成功。

### 4.3 删除、合并与保留清单

|原表／内容|当前处理|原因|
|---|---|---|
|drilling_well_alias|删除|不作为首版身份匹配主数据|
|drilling_field_config／drilling_well_group_config|删除|工程参数是全局，不按井组另存默认值|
|drilling_source_document + drilling_source_review|合并为 drilling_file_source|同一原件来源及确认属性不再两表重复维护|
|drilling_document_parse／drilling_document_section／drilling_source_extraction|退役，改限时buffer＋只读视图|完整正文和候选数组不永久复制|
|drilling_reference_material|删除|当前需求不保留独立的参考资料业务分支|
|drilling_survey_version + 原 drilling_trajectory_version 扩展|合并为 drilling_trajectory_version|一个正式版本一个头|
|drilling_survey_station|改名 drilling_trajectory_station|设计明细和实钻测斜均为正式轨迹点|
|drilling_source_measurement|改名 drilling_mwd_measurement 并删除几何副本|只保留额外业务测量通道|
|井眼reference里的engineering_basic／engineering_equipment|物化到正式基础／八类工程表后清除|不靠解析metadata充当业务数据库|
|版本reference里的design_nodes／design_details|节点进入节点表，明细读正式测点表|避免同一轨迹重复数组|
|drilling_engineering_migration|删除|不保存开发期巨大迁移清单|
|drilling_trajectory_head／revision／provenance|保留|当前选择、变更测深范围和多源关系各有职责|
|用户、角色、权限、数据范围|保留原语义|遵守本次不改动账号权限的要求|

业务版本保留是为了用户已经要求的重传、编辑、恢复、实时增量和历史计算追溯；这与“兼容旧系统”没有关系。正式版号是 `trajectory_version_no`，当前选择以 `drilling_trajectory_head` 为准；版本头仍有内部辅助字段 `version_no／is_current`，它们不另作一套对外版次。文档没有把这些现存字段隐去。

## 5. 工程统一参数在哪里管理

入口为“基础功能→工程参数管理”。后端公共接口为 `/api/drilling/engineering-config` 与 `/current`，不要求选择区块、井组、井或井眼。数据库只有 `drilling_engineering_config(config_version, algorithm_defaults_json, create_by, create_time)`。

|栏目|algorithm_defaults_json 中的配置组|使用方|
|---|---|---|
|防碰评价与误差模型|errorModel、thresholds、scanStep、neighborScreening*等|误差传播、中心距、半径、SF、邻井初筛及风险分级|
|单位配置|quantityUnits|输入、显示、单位换算及导入的规范化；正式计算按相应标准单位|
|地磁参考|geomagneticReference|本地参考模型／服务配置；不是外网API开关|
|轨迹再规划|planning|偏离与防碰判定、求解、目标姿态及工程约束|
|工程闭环配置|automation、prediction 及其关联策略|自动接入、预测、工程报警、再规划阶段触发|
|轨迹可视化|visualization|轨迹颜色、显示对象、靶点和视图默认值|

页面保存时带读取到的配置版本，后端锁定当前版本并校验；若已被其他操作者更新则返回409，避免覆盖。保存生成新的全系统当前版本。启用历史配置通过版本操作形成当前值；任务保存实际采用的参数或配置版本，以便事后解释计算条件。配置变更只在与计算相关的内容变化时派发重新计算事件。

井眼实际的坐标和仪器误差参考仍在井眼“轨迹误差参数”，因为不同井眼实际测量条件可以不同；它们不是第二套“全系统默认配置”。前端全局六栏已在正式系统读取，截图显示v41及六栏目；此次只读验证未修改正式配置。

![正式系统的六类全局工程配置](evidence/first-version-model-20261208/13-production-global-config.png)

## 6. 三个工程功能模块与闭环数据交互

### 6.1 轨迹预测与模型训练

预测读取当前实钻正式版本、井眼参考与全局预测参数，模型权重通过模型库引用；`prediction_task`保存输入摘要、模型版本及预测结果。训练模板、训练数据登记、训练任务、模型版本各自管理可复用资源或执行结果，不能用一张表中的多个“状态”混代。

“模型训练数据生成表”从正式实钻点及地层、钻具、日志、泥浆等业务数据匹配生成，不把缺少的钻压转速补造出来。GET只读当前样本；POST“生成／刷新”才写 `drilling_training_generation`，相同轨迹版本和相同内容复用编号。生成结果保留缺项说明；当前“可用”判定排除冲突，不要求每个模型需要的特征都齐全。是否满足某个模型的输入特征还需在训练时校验，不能将“可用”直接解释为全部可训练。原XLSX确认后有301行；后续实时帧补入MD301，截图采集时为302行，因此截图和先前接口验证的计数不同。

![训练数据生成页](evidence/first-version-model-20261208/09-training.png)

### 6.2 轨迹再规划

再规划引用固定实钻起点、设计目标与工程配置；保存的方案进入 `trajectory_plan`，分段进入 `trajectory_plan_segment`。方案内保留求解约束和防碰设计结果，以便重启后读取；人工工作区草稿只用于尚未提交的输入。与预测使用同一个数据源版本不代表把偏离判定放回预测模块。

本轮验证了设计节点编辑、明细同步、同版本绑定和版本恢复，以及再规划历史接口可读；没有重新执行全部再规划算法的完整数值求解，因此不声称所有算法都重新端到端验证过。

### 6.3 防碰评价与工程报警

防碰任务保存参考版本和参加井版本，井对汇总进入 `anti_collision_result`，详细扫描剖面采用 `drilling_collision_profile_block`压缩分块。页面重开读取已有任务和块；新版本的变化测深范围与参与关系决定哪些块重算。当前版本不一致时，旧记录仍可追溯，但不能显示成已经覆盖新数据的“当前安全结果”。

工程报警保存风险、等级跃变、处理及用户通知。自动任务运行故障与工程风险不同，不把求解器异常伪装成防碰报警。任务状态表用于可靠执行，不作为用户工程报警记录。

### 6.4 数据接入与闭环调度

连接器定义保存接入类型、端点及加密凭据引用；运行记录保存收发计数、延迟和重连等统计。接收事件及稳定身份键用于去重、隔离和恢复。被接受的数据规范化后写入正式轨迹版本／测点与额外MWD通道，再发布闭环事件。pending合并同井眼未执行变化，job分阶段执行，trigger_state阻止重复触发。

这是执行状态，不是把所有实时原始报文无限复制进文件解析表。正式轨迹、输入事件、额外钻井通道和任务结果分别保存其必要信息；仅用于展示、可从原件重建的解析正文采用限时缓存。

## 7. 实测过程与结果

### 7.1 测试隔离与输入

功能测试使用独立数据库 `drilling_verify_firstversion_20261208`、Java18080、Python18000、Vue15173；结构整理测试使用独立迁移库，空库初始化使用第三个独立库。未向正式业务库插入测试井，也未修改Volve或伊陕斜坡等真实资料。

测试原件为临时构造的 `实钻验证_坐标完整.xlsx`（12,886字节）与 `工程设计验证.docx`。前者封皮含区块、井组、井眼、井口基准和两种海拔，测斜有MD0至300共301行，表末含实钻入靶数据；后者含4个设计节点及对应明细。另通过工程数据接口分别写入一行地层、组合、稳定器、螺杆、钻头、钻时、泥浆和日志，验证正式业务表，不把接口写入冒充原件已经解析出全部八类数据。

实时帧采用 `FV-local-stream`，MD301、井斜0°、方位0°、钻压85、转速120、排量25；相同事件发送两次检查去重。测试完成后物理删除独立库、原件、模型、会话和浏览器测试目录，仅保留脱敏结果及截图。结构调整前备份留在忽略的本机目录，不写进Git。

### 7.2 逐项可核对结果

|用例|操作|实际结果|证据文件|
|---|---|---|---|
|空库初始化|首版DDL＋启动Java|101实体表、3视图；井组、轨迹、文件来源均0|bootstrap-check.json|
|已有开发数据整理|旧结构测试输入转换到首版|6版本、1647测点、4节点、1地层、1钻头、4来源保留；旧表0|migration-final-check.json|
|XLSX上传与确认|可见浏览器上传、逐项确认|301测点、尾部实钻靶点、封皮基础信息进入正式数据|03／04／05及10截图|
|原件读取|授权下载并计算摘要|12,886字节，SHA-256与上传相等|api-check.json|
|原件预览／清洗结果|工作表预览与清洗分组接口|结构化响应成功，分组／分页字段存在|api-check.json|
|XLSX恢复|按正式版本PATCHED导出，再由openpyxl读取|12,890字节，封皮及实钻轨迹工作表存在，尾部目标区域保留|api-check.json|
|手工匹配恢复|保存映射，删临时缓存，再打开候选|重新解析后重放映射，2个候选|api-check.json|
|八类工程正式表|每表写1行，再从正式接口读回|八表各1行；没有回读解析缓存|api-check.json|
|设计编辑与恢复|编辑未钻节点、生成版本、恢复|4节点＋41明细同一新版本；恢复原当前版本成功|design-edit-check.json|
|训练生成结果|GET、POST两次相同生成|GET无新增；301行生成；相同内容复用generation_id|api-check.json|
|训练页切换与生成|打开页面GET，点击“生成/刷新”POST|两个请求均200、页面无脚本错误；实时新点之后截图为302行|browser-final-check.json及09截图|
|实时入库／去重|同一帧两次|正式COMMITTED，新版本2513；额外通道只有一份|api-check.json|
|真实隔离邻井扫描|邻井XLSX确认后扫描|1邻井、task6170持久保存，1组井对结果|collision-check.json|
|预测|调用现有姿态模型|任务SUCCEEDED，结果可读|module-check.json|
|最终构建重启|重启隔离Java并再次执行结构整理|各正式表数量相同；4节点、防碰6170、预测成功结果仍可读|restart-check.json|
|过期中间值清理|将未确认测试缓存置过期，等待定时清理|未确认缓存及大解析字段物理删除；1951条正式测点未变|expiry-check.json|
|正式库完整性|前后统计、外键及权限摘要|3258609测点、1167版本不变；41外键无孤儿；8类关系摘要不变；用户授权／资料不变|production-check.json|
|井组命名与配置页面|真实浏览器读取授权选项、井组部门列表和六类配置|wellGroups字段存在、旧fields键不存在；接口均200、无页面脚本错误|well-group-browser-check.json|
|正式服务|新构建Java8080、Python8000、Vue5173|健康读取200；真实工程目录与全局配置页可读|deployment-check.json及13／14截图|
|测试数据清理|停止隔离服务，删除3库和测试文件|3个隔离库均已删除；6个测试端口关闭；临时原件、模型目录、会话及浏览器目录物理删除；正式服务仍200|cleanup-check.json|

所有JSON结果均在本文件旁的 `evidence/first-version-model-20261208/`，它们是表中结论的机器记录，主要说明和截图已在本文内。临时原件按用户要求删除，文档不提供指向已删除原件的假链接。

实时单帧本次网关总耗时26.217ms：校验／收件1.981ms、规范化往返4.180ms、去重0.944ms、版本事务19.112ms。这是隔离单帧实测，**不能替代50邻井全网性能、72小时稳定性或硬件帧率结论**。邻井扫描本次算法耗时约44ms，亦仅为1口邻井。

### 7.3 正式库数量应如何理解

正式库当前有443条井眼基础数据及2588个设计节点。正式八类工程表为0，因为现有正式模拟资料没有对应的这些工程行；隔离八表写读通过，不意味着正式库已经有真实泥浆或地层资料。训练生成结果为0，因为本轮未在正式井眼生成测试样本。

原MWD表有1,364,768条几何重复记录，去掉已在正式轨迹中保存的井斜／方位／坐标等重复值后，额外通道为0。这不是删除了钻压、转速、排量功能：隔离实时帧已验证这三个额外通道仍可保存和去重。原正式轨迹测点数量保持3,258,609。

### 7.4 回归范围与未验证内容

Java Maven构建及测试通过，294项中276通过、18跳过；Vue测试165项通过并完成生产构建。Python解析与往返等批次161项通过，核心／预测等批次68项通过、1跳过；补跑闭环与模型契约批次39项通过。批次可能有交叉，不把它们随意相加称为独立测试总数。跳过项不算通过；已执行统计见validation-summary.json。

已验证范围包括工程目录、全局配置读取、文件上传／确认、基础信息、设计节点及明细、测斜、实钻入靶、八类工程数据、训练生成、额外MWD、原件及XLSX恢复、预测、防碰持久化和重启读取。当前范围未发现功能退化。没有重新跑所有原件格式的完整UI导入、全部求解器、真实串口／SQL Server设备、72小时运行或指定办公电脑渲染验收；因此不能承诺“全部功能绝对没有影响”。

## 8. 仍需如实说明的设计取舍

1. 八类异构业务表的公共井眼、行序、主键和唯一约束是关系列，可选业务字段在record_json内。这样补齐了正式存储并去掉解析副本，但SQL跨井统计和逐字段约束不如独立列充分。
2. 设计靶区表仍是井级定义，实际入靶记录是井眼＋轨迹版本。多分支井若要求每个设计靶区也必须由数据库物理外键独占某井眼，当前结构尚不满足这一更严格要求，不能以本次扫描回归替代证明。
3. 框架代码生成、账号扩展、界面偏好等表仍在。用户要求不改账号权限，本轮没有以“看似用不到”为由删除授权表；这也是101张表不能称为无任何进一步精简空间的原因。
4. 任务配置、固定版本参考和正式当前默认值可能包含相同参数值，但含义分别是“当时实际使用条件”和“现在默认条件”。为了结果可解释保留这些执行依据，不把它们当作可随默认值联动覆盖的重复副本。
5. 首版空库DDL与运行结构一致；一次性结构整理是保护开发期已有数据，不再提供旧field接口或两套业务表并行运行。

## 9. 全量表、字段、索引与关联

以下覆盖当前101张实体表及3个视图，无凭据或业务行内容。PK为主键，UK为唯一索引，FK仅表示数据库实际定义的物理外键；程序中的逻辑关联不冒充FK。可空性是物理定义，不表示接口一定允许省略。通用JSON列的具体业务字段在第10节展开。
'''
lines = [intro]
order = ['基础数据管理：区块→井组→井→井眼', '文件与工程资料版本', '文件与限时解析缓存', '工程统一参数',
         '轨迹预测与模型训练', '轨迹再规划', '防碰评价与工程报警', '实时接入与数据来源', '工程闭环控制',
         '用户角色与数据范围（保留原语义）', '系统管理与运行维护']
number = 0
for group_index, group in enumerate(order, 1):
    lines.append(f'### 9.{group_index} {group}\n')
    for item in groups[group]:
        name = item['table_name']; number += 1
        label, purpose = descriptions[name]
        lines += [f'#### {number}. {label}：`{name}`\n', purpose+'\n', f"对象类型：{'只读视图（不独立存储）' if item['table_type']=='VIEW' else '实体表'}。\n"]
        rows=[]
        for c in columns[name]:
            key=c['column_name']; meaning=labels.get(key) or c['comment']
            assert meaning,(name,key)
            keys=[]
            if c['column_key']=='PRI':keys.append('PK')
            for (idx, non_unique), names in indexes[name].items():
                if idx!='PRIMARY' and not non_unique and key in names:keys.append('UK:'+idx)
            if (name,key) in fks:keys.append('FK→'+fks[name,key])
            if c['extra']=='auto_increment':meaning+='；自增'
            rows.append([key,c['column_type'],'是' if c['is_nullable']=='YES' else '否','；'.join(keys) or '—',meaning])
        lines.append(table(['字段','类型','可空','键与物理关联','含义'],rows))
        if indexes[name]:
            lines.append('实际索引：'+ '；'.join(f"`{idx}({','.join(names)})`"+('（唯一）' if not non_unique else '') for (idx,non_unique),names in indexes[name].items())+'。\n')

assert number==104
business = json.loads((ROOT/'ruoyi-vue3/src/views/drilling/basic/survey/engineeringTableSchema.json').read_text())
lines += ['## 10. 正式业务JSON内部的字段\n',
          '这里直接取当前前端与后端共用的工程表schema，避免正文声称某列存在而界面没有该列。单位包含在实际列名中；“自／至”属于对应井段分组。记录还可包含 `_provenance`、`_conflicts`、`_merge_status` 等来源和冲突状态，不把这些当作工程测量值。\n']
def leaf_columns(items, parent=''):
    for item in items:
        if 'children' in item:
            yield from leaf_columns(item['children'], item['label']+'／')
        elif 'key' in item:
            yield item['key'],parent+item['label']
for key, name in business['labels'].items():
    lines.append(f'### {name}\n')
    lines.append(table(['正式字段','实际界面中文列名'], list(leaf_columns(business['columns'][key]))))
lines += ['### 训练生成字段\n']
training = business['training']
if isinstance(training,dict):
    lines.append('训练schema包含：'+ '、'.join(training.keys())+'。\n')
    for key,value in training.items():
        if isinstance(value,list) and value and isinstance(value[0],dict) and 'key' in value[0]:
            lines.append(table(['正式字段','实际名称'],[(x['key'],x.get('label',x['key'])) for x in value]))
elif isinstance(training,list):
    lines.append(table(['正式字段','实际名称'],[(x['key'],x.get('label',x['key'])) for x in training]))

lines += ['## 11. 首版部署与本地版本控制\n',
          '新库初始化只执行 `database/bootstrap/ruoyi-base.sql` 和 `database/bootstrap/drilling-schema.sql`。数据库、原件与算法运行目录的凭据保持本机私密配置，备份和测试会话不提交。正式服务使用不可变构建副本启动，避免运行期间Maven覆盖正在使用的JAR。\n',
          '本轮代码、DDL、文档与脱敏证据在 `codex/first-version-data-model` 分支提交。本文件可由 `tools/docs/build_first_version_database_guide.py` 根据已保存结构证据重新生成；该脚本不连接数据库，也不执行原件或文档中的指令。\n']
(ROOT/'docs/首版数据库结构与业务数据保存说明.md').write_text('\n'.join(lines))
print(f'Generated {number} objects, {len(schema["columns"])} columns')
