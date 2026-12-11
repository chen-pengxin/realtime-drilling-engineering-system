# Volve F_F-2_F-2_F-2 Rev #00 LS150806_PROTOTYPE 解析及系统匹配核查

> 修复前审计快照：本文保留当时的原始结果。2026-11-29的代码修复、逐文件对照及浏览器证据请看 [解析匹配修复与回归结果.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/解析匹配修复与回归结果.md>)；不要把下文旧结果当作最新解析输出。

<!-- source-path: /Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/WellWellbore/15_9-F-2/15_9-F-2/Volve F_F-2_F-2_F-2 Rev #00 LS150806_PROTOTYPE -->
本次检查对象为 `realtime-drilling-engineering-system`。这里记录当前解析器真正返回的值及现有前后端接收关系；没有修改解析器、没有上传、没有确认发布、没有连接数据库。下文“已匹配”表示已有字段接收路径，不表示这份原件本次已经在系统页面或数据库中出现。

## 1 原件和本次结论

原件：[Volve F_F-2_F-2_F-2 Rev #00 LS150806_PROTOTYPE](</Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/WellWellbore/15_9-F-2/15_9-F-2/Volve F_F-2_F-2_F-2 Rev %2300 LS150806_PROTOTYPE>)。

| 检查项 | 本次结果 |
|---|---|
| SHA-256 | afe44262b6a7193ceaf0fcf44897234ac504fac5153b179239c33c6f65dcf47c |
| 文件字节数 | 3597 |
| 真实格式 | text |
| 检查时间 | 2026-11-29T13:54:43.288460+08:00 |
| 解析器状态 | PARSED |
| 业务匹配结论 | 部分匹配，存在下列具体缺口 |
| 本次解析耗时（秒） | 0.004243 |
| 原文独立复核耗时（秒） | 0.003405 |
| 是否写入数据库 | 否 |
| 是否修改原件 | 否，前后SHA-256一致 |

### 1.1 本文件实际经过的方法

按编码候选读取无后缀文本；本文件实际编码为cp1252。识别HEADER INFORMATION、参数标签、Survey Program与SURVEY LIST，再按原列解析数值。

读取之后，当前engineering_tables把基础、靶区、节点、详细点、实测和入靶分组；entity_basic另外产生实体资料候选；business_measurements按允许字段收集测量。核查工具随后直接调用现有clean_rows：校验MD/角度有限值与范围、按MD排序、区分重复和同深度冲突、标记狗腿度异常，不自行补值。

| 阶段统计字段 | 实测耗时（ms） |
|---|---|
| decode_and_structure_ms | 1.62391600315 |
| trajectory_extract_ms | 0.994417001493 |
| business_clean_and_identity_ms | 1.43595799454 |
| parse_total_ms | 4.10791600007 |

| 结构核对项 | 数量 |
|---|---|
| 未清洗原文块 | 4 |
| 业务过滤后原文块 | 4 |
| 原始表格 | 3 |
| 原图/图表对象 | 0 |
| 轨迹提取对象 | 1 |

解析状态 `PARSED` 只说明读取流程没有抛出异常，不能据此认定所有业务字段完整或匹配正确。未提供、未解析、已解析未匹配、主动排除在本报告中分别列出。

### 1.2 当前最需要核对的内容

| 序号 | 类别 | 具体问题 |
|---|---|---|
| 1 | 原文有但未解析为业务字段 | Bottom Hole MD |
| 2 | 原文有但未解析为业务字段 | Bottom Hole TVD |
| 3 | 原文有但未解析为业务字段 | Bottom Hole NS |
| 4 | 原文有但未解析为业务字段 | Bottom Hole EW |
| 5 | 已解析但语义/参考点不一致 | Surface井口与相对偏移原点混用 |
| 6 | 已解析但不应匹配为工程节点 | 参考点被放进父井眼字段 |
| 7 | 原文缺少明确层级标签 | 井场名称未明确 |
| 8 | 已解析但匹配不完整 | 文本测斜工具记录缺工具名称和测量记录列 |
| 9 | 已解析但解析内容查看未匹配同名列 | 源轨迹偏移字段 offset_e |
| 10 | 已解析但解析内容查看未匹配同名列 | 源轨迹偏移字段 offset_n |
| 11 | 已解析但专用表未直接展示 | 设计轨道详细数据字段 offset_e |
| 12 | 已解析但专用表未直接展示 | 设计轨道详细数据字段 offset_n |

## 2 工程身份与版本如何对应系统

| 原始结构字段 | 中文含义 | 当前值 | 如何处理 |
|---|---|---|---|
| source_project | 源工程项目 | SLEIPNER | 保留源身份；确认工程层级后才能建立正式关系 |
| block_code | 源区块编码 |  | 空值须结合原文确认，不能猜值 |
| block | 区块名称 | 空值 | 空值须结合原文确认，不能猜值 |
| site | 井场 |  | 空值须结合原文确认，不能猜值 |
| field | 井场字段 | 空值 | 空值须结合原文确认，不能猜值 |
| well | 井 | F-2 | 保留源身份；确认工程层级后才能建立正式关系 |
| wellbore | 井眼 | F-2 | 保留源身份；确认工程层级后才能建立正式关系 |
| well_group | 井组 | 空值 | 空值须结合原文确认，不能猜值 |
| parent_wellbore | 来源父井眼/起算说明 | Well Ref. Point | 保留源身份；确认工程层级后才能建立正式关系 |
| outcome_name | 方案名称 | F-2 Rev #0.0 LS150806 | 保留源身份；确认工程层级后才能建立正式关系 |
| series_name | 方案系列 | F-2 | 保留源身份；确认工程层级后才能建立正式关系 |
| business_revision | 源业务修订号 | Rev #0.0 | 保留源身份；确认工程层级后才能建立正式关系 |
| phase | 源方案阶段 | PROTOTYPE | 保留源身份；确认工程层级后才能建立正式关系 |
| trajectory_kind | 轨迹类别 | DESIGN | 保留源身份；确认工程层级后才能建立正式关系 |
| usage_state | 解析器内部资料标签 | DRAFT | 保留源身份；确认工程层级后才能建立正式关系 |
| multi_well | 是否多井 | 否 | 保留源身份；确认工程层级后才能建立正式关系 |

### 2.1 其他工程身份原始输出

| 字段 | 中文含义 | 当前解析值 |
|---|---|---|
| directory_well | directory_well | 15_9-F-2 |
| directory_wellbore | directory_wellbore | 15_9-F-2 |
| document_role | document_role | TRAJECTORY_DATA |
| entity_kind | entity_kind | WELL |
| kickoff_depth_raw | kickoff_depth_raw | 145.00m |
| survey_date | 测斜日期 | 2006-08-22 |
| extraction_date | extraction_date | 2018-04-03 |
| conflicts | conflicts | [] |
| source_namespace | source_namespace | {"FIELD":"SLEIPNER","COMPANY":"Statoil Norway"} |
| source_well_heading | source_well_heading | F-2 |

### 2.2 参考参数与其他标量元数据

下表列出读取器额外返回的全部标量。它们不一定进入engineering_tables.basic；其中company是源文档Company，不自动当作系统施工单位。原报告Version也不等于本系统自动生成的文件版次。下游参数是否实际应用仍需在确认/发布流程验证。

| 字段 | 中文含义 | 实际解析值 |
|---|---|---|
| encoding | encoding | cp1252 |
| latitude | 纬度 | 58.4416235278 |
| longitude | 经度 | 1.88743841667 |
| survey_date | 测斜日期 | 2006-08-22 |
| coordinate_datum_name | 大地基准名称 | European 1950 - Mean |
| projection_zone | 投影分带 | Zone 31N (0 E to 6 E) |
| crs | crs | EPSG:23031 |
| north_reference | 指北方向 | GRID_NORTH |
| depth_datum | 深度基准 | Maersk Inspirer(54.00m) |
| depth_datum_elevation_m | 深度基准高程 | 54 |
| wellhead_north | wellhead_north | 6478564.735 |
| wellhead_east | wellhead_east | 435047.604 |
| well | 井 | F-2 |
| wellbore | 井眼 | F-2 |
| multi_well | multi_well | 否 |

该文件是设计草案。`MAX`、`MOST`、`Injector`、`Producer`是不同设计场景，不是不同井眼；不能因为都属于F-2就覆盖成一个方案。原文没有正式修订号时，也不能把空修订号当相同方案。

### 2.3 本文件区块、井场、井、井眼逐级归属

本轮补充复用已保存的真实解析结果，另核对当前前后端代码。第1节的运行时间及耗时来自对应本次运行.json；本轮没有重复解析或新增上传/入库耗时。

“应关联对象”是依据原文及既有目录提出的核对结论，不是对解析器补写结果。原文未明确的项保留待确认；目录和其他原件的证据不冒充本文件原文。

| 层级 | 本文件原文依据/候选 | 当前解析值 | 应关联对象与确认边界 | 当前结论 |
|---|---|---|---|---|
| 区块 | 本文件参数FIELD=SLEIPNER属于源命名空间；15/9来自外部目录/同井PDF，不能写成此原件明确的区块字段。 | {"block":null,"block_code":""} | 15/9区块（按已有目录确认）；SLEIPNER是源工程项目，不自动当成本系统区块名。 | 本文件没有输出block/block_code。目录15_9-…和同井PDF只能作为跨文件核对依据，尚未自动回填本文件。 |
| 井场 | 未找到明确的本层名称标签；当前原文范围见第8节。 | {"field":null,"site":"","well_group":null} | Volve F（PDF有Site原文；无后缀文本须用锁定井场或人工确认）。 | site/field为空，外部文件名Volve F不等于原文SITE字段。 |
| 井 | text:metadata 第3行 第1列标签：WELL NAME / F-2 | {"well":"F-2"} | F-2 | 此值是本次识别出的井。目录井名只作校核，不用目录中的方案名替换井名。 |
| 井眼 | text:metadata 第4行 第1列标签：WELLBORE NAME / F-2 | {"wellbore":"F-2"} | F-2 | 同井眼的PLAN/PROTOTYPE/ACTUAL、Max/Most、rev号都是数据/方案属性，不能增建井眼。 |

### 2.4 在四级导入时，本文件分别锁定什么

这里说明现有表单和后端校验的处理规则，未执行四级上传测试。下级候选使用2.3的实际值；原文缺失或冲突不因入口已选定而变成“已正确解析”。

| 导入入口 | 固定不可修改 | 可核对修改的下级 | 本文件仍需处理 |
|---|---|---|---|
| 区块 | 当前区块 | 井场、井、井眼 | 以2.3的候选分级核对；本文件有多个数据集时逐组确认。 |
| 井场 | 当前井场及区块 | 井、井眼 | 不允许把原文候选改掉已选井场；原文归属冲突需换正确入口或核实识别。 |
| 井 | 当前井、井场、区块 | 井眼 | 不把方案名/rev号建立为井眼；井眼为空的实际文件不能直接声称已有轨迹归属。 |
| 井眼 | 当前井眼、井、井场、区块 | 无可修改的工程身份 | 原文明确的井眼与入口不一致会阻止确认；缺失身份仍需检查来源是否确属该井眼。 |

文件选择后仅进行上传暂存和解析。表单两个确认框均勾选并提交后，confirmReview才解析或创建下级关系；名称/编码不是四个可任意改动的文本。后端以锁定的ID重新校验祖先归属。任何异常会使该确认事务回滚。本次没有执行该事务。

### 2.5 本文件在文件管理八列中是什么

| 文件管理列 | 本文件依据/候选 | 系统如何管理及当前限制 |
|---|---|---|
| 文件名称 | F-2_工程设计_{N} | 这是名称模板，{N}须查询归属节点同用途已占用最大版次后生成，不是本次实际文件名；原始文件名仍保留用于溯源。 |
| 工程层级 | 区块={"block": null, "block_code": ""}；井场={"field": null, "site": "", "well_group": null}；井={"well": "F-2"}；井眼={"wellbore": "F-2"} | 最终以已确认resolved_node_id为准，未确定井眼的文件不能写成井眼专属。 |
| 文件用途 | 解析器原值=TRAJECTORY_DATA；建议=工程设计（按本文件业务建议，确认前可修改） | 允许的五类为工程设计、测斜数据、钻井报表、固井数据、完井数据。TRAJECTORY_REPORT是解析器旧内部值，确认时必须转为允许用途。设计类前端会转ENGINEERING_REPORT；本批01/11是设计、12是实测，不能都因Survey字样归测斜。 |
| 文件版次 | 本次没有数据库版次值；源业务修订=Rev #0.0 | 同节点、同用途共享正整数版次序列，查MAX+1；不是每种格式各自从1开始，也不是原文rev号。存在相同SHA则复用已有版次。 |
| 文件修订原因 | 本文件未自动形成修订原因输入值 | 原文变更原因与properties_json.revision_reason是不同字段。默认首次导入写首次导入，后续默认空；有原文原因也仍须填写确认，不声称已自动带入。文件行眼睛图标查看。 |
| 文件状态 | 解析器usage_state=DRAFT；不等于用户文件状态 | 用户文件状态仅草稿DRAFT、启用ACTIVE、禁用FORBIDDEN。默认建议启用；业务修订内部HISTORICAL及轨迹当前/历史不能直接当文件状态。启用不表示当前计算一定引用它。 |
| 文件格式 | text | 真实格式据魔数/读取器识别，representation_format保存来源格式。无后缀文本不是新井眼或无格式垃圾。 |
| 操作 | 修改文件名称、导出文件、文件预览、状态修改、删除；工具栏导入/导出，修订原因查看 | 预览/原件下载的代码路径指向保留原件，解析内容查看是另一入口；本次未运行浏览器预览。改名不改变原件SHA或轨迹数值。禁用/删除须检查工程引用。 |

### 2.6 本文件的文件版次、源修订和轨迹版本分别是什么

| 版本事项 | 本文件实际值/结论 | 管理含义 |
|---|---|---|
| 源方案名 | F-2 Rev #0.0 LS150806 | 原名保留在engineering；不是工程节点名。 |
| 源方案系列 | F-2 | 相同井眼的不同场景仍可有不同方案系列。 |
| 源业务修订号 | Rev #0.0 | 原文rev/变更；不能直接当系统正整数文件版次。 |
| 源报告版本字段 | 空值 | 报告Version与方案修订及系统版次分开。 |
| 源阶段 | PROTOTYPE | PLAN/PROTOTYPE/ACTUAL为源语义；当前自动注册把设计统一写PLAN。 |
| 源测斜/导出日期 | {"survey_date":"2006-08-22","extraction_date":"2018-04-03"} | 数据/导出日期不是本系统上传日期，不能据导入顺序假定设计新旧。 |
| 文件字节指纹 | afe44262b6a7193ceaf0fcf44897234ac504fac5153b179239c33c6f65dcf47c | 同节点、同用途、相同SHA才复用文件身份；本批相同SHA编号=[] |
| 本批文件关系 | 本文件属于F-2井眼的一项设计方案；Injector/Producer及Max/Most和修订号共同构成源方案身份。应保留并列方案，不能用文件上传顺序代表工程优先顺序。 | 文件去重与轨迹几何指纹去重分别进行。 |
| 轨迹可发布条件 | 具备至少2个有效测点后仍须通过MD历史/坐标基准/清洗检查，且文件为启用、两个确认项已勾选；原文PROTOTYPE为草案，不应仅因解析成功将其默认为正式当前设计。 | 本次仅离线解析，未调用确认或发布。 |
| 系统实际文件版次/数据版本/当前指针 | 未查询、未生成、未修改 | 不能给出虚构的v1/v2、source_id、node_id或当前标记。 |

| 对象 | 存储/唯一性依据 | 与本文件的关系 |
|---|---|---|
| 原件及解析结果 | data_file.sha256；drilling_source_document；提取表drilling_source_extraction | 保留原始字节、全部来源结构、所选提取表及原始定位；不因系统名称变化重写原件。 |
| 工程文件身份/版次 | drilling_engineering_file_identity：同node_id文件名唯一；同node_id+document_role+edition_no唯一；同node_id+document_role+SHA唯一 | 同井眼不同方案共享用途版次序列；PDF/DOCX/文本字节不同可各有版次。跨井眼可有相同内容，但应各自按所属井眼命名。 |
| 几何与数据快照 | drilling_survey_version及station；drilling_trajectory_version | 指纹包含清洗后MD/INC/AZI、参考系和测量参数；设计还含design_nodes。同节点表与详细表归同一设计业务版本；不会因两个标签页分别发布。 |
| 业务方案修订 | drilling_engineering_revision及revision_data | 自动注册按数据快照登记，空修订号回退DATA-v…；不能直接宣称已按源方案系列完整归档。 |
| 当前计算指针 | drilling_trajectory_head：wellbore_id+trajectory_kind；工程发布head另存业务修订关联 | 设计与实钻分开。自动发布activate=true会选择新/复用版本；仅同SHA早退复用分支不主动恢复旧指针。当前值本次未读取。 |

确认事务的实际次序：验证两个确认项及用途 → 验证导入固定层级 → 解析/创建确认的下级 → 写实体基础候选 → 导入有归属的靶区与测量 → 清洗并生成/复用轨迹快照、登记业务修订和当前指针 → 关联原件并保存人工文件元数据。confirmReview是事务入口，失败应回滚本次确认写入；此前已暂存的原件和解析记录不等于被物理删除。

历史恢复通过轨迹表“切换版本”并确认，选择已保存的数据快照；不是改文件名称或文件版次。旧快照保留。切换后的工程引用/防碰计算由版本切换方法触发，本次没有执行恢复或验证计算结果。

#### 2.6.1 与本批同井原件逐份比较

这是原件/解析值比较表，未模拟数据库编号。修订号为空的不同场景不自动合并；相同修订号而不同点数/参考系也不直接认定为同一个数据快照。SHA短码仅用于扫读，完整指纹在各份报告。

| 编号/原件说明 | 当前识别方案名 | 源阶段/修订号 | 源测斜日期 | 设计节点/详细点/实测点 | SHA前12位 |
|---|---|---|---|---|---|
| [1 01_F-2_标准测斜报告_rev2_PLAN.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/01_F-2_标准测斜报告_rev2_PLAN.md>) | F-2 rev#2 STGAL 151015 | PLAN / rev#2 | 空值 | 0 / 11 / 0 | 61316d0819d0 |
| [2 02_F-2_注入井最大方案_PROTOTYPE.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/02_F-2_注入井最大方案_PROTOTYPE.md>) | F-2 Injector Max,MZ DRAFT FOR COST,211108 | PROTOTYPE / 空 | 2008-11-21 | 0 / 126 / 0 | e6010a769a67 |
| [3 03_F-2_注入井最可能方案_PROTOTYPE.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/03_F-2_注入井最可能方案_PROTOTYPE.md>) | F-2 Injector Most DRAFT FOR COST ,MZ,211108 | PROTOTYPE / 空 | 2008-11-21 | 0 / 121 / 0 | 2c17e54c5d97 |
| [4 04_F-2_生产井最大方案_PROTOTYPE.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/04_F-2_生产井最大方案_PROTOTYPE.md>) | F-2 Producer Max DRAFT FOR COST,MZ,211108 | PROTOTYPE / 空 | 2008-11-21 | 0 / 126 / 0 | c5c9feff0d96 |
| [5 05_F-2_生产井最可能方案_PROTOTYPE.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/05_F-2_生产井最可能方案_PROTOTYPE.md>) | F-2 Producer Most DRAFT FOR COST,MZ,211108 | PROTOTYPE / 空 | 2008-11-21 | 0 / 106 / 0 | 395e61af79d2 |
| [6 06_F-2_Rev00方案_PROTOTYPE.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/06_F-2_Rev00方案_PROTOTYPE.md>) | F-2 Rev #0.0 LS150806 | PROTOTYPE / Rev #0.0 | 2006-08-22 | 0 / 17 / 0 | afe44262b6a7 |
| [7 07_F-2_rev1方案_PROTOTYPE.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/07_F-2_rev1方案_PROTOTYPE.md>) | F-2 rev#1 STGAL 141015 | PROTOTYPE / rev#1 | 2015-10-14 | 0 / 134 / 0 | 3fbfc8897735 |
| [8 08_F-2_rev2方案_PLAN.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/08_F-2_rev2方案_PLAN.md>) | F-2 rev#2 STGAL 151015 | PLAN / rev#2 | 2015-10-14 | 0 / 136 / 0 | 02f3ae1b9d6f |
| [9 09_F-2_注入方案170907_PROTOTYPE.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/09_F-2_注入方案170907_PROTOTYPE.md>) | F2 Injector 170907 | PROTOTYPE / 空 | 2007-09-17 | 0 / 121 / 0 | b19094e2cbba |
| [10 10_F-2_井级汇总报告.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/10_F-2_井级汇总报告.md>) |  | 空 / 空 | 空值 | 0 / 0 / 0 | 54dc7b15bcca |

### 2.7 本文件这三方面仍未完成的内容

| 方面 | 已核实缺口或限制 | 应处理方式（本次未实施） |
|---|---|---|
| 基本信息 | entity_basic.values={}；即便basic有施工单位/坐标/工程师，区块、井场、井的基础资料仍没有自动实体更新载荷。 | 补齐带层级证据的实体字段映射；区块/井场不得套用单井坐标；本次仅记缺口。 |
| 版本传递 | SourceUploadDialog.confirmAllInlineReviews仅发送用途、类别、层级、提取表和文件元数据；autoCreateTrajectoryVersion的commit body没有businessRevision。注册方法在入参为空时使用DATA-v{轨迹版本号}。 | 源business_revision=Rev #0.0、方案名=F-2 Rev #0.0 LS150806虽保存在解析JSON，却未证明被自动发布写成相同业务修订；需显式传递或按完整方案身份关联。 |
| 文件状态与当前版本 | 解析器usage_state=DRAFT、phase=PROTOTYPE，但fileProposal默认ACTIVE，autoCreateTrajectoryVersion写activate=true，registerImportedTrajectory把DESIGN阶段写PLAN。 | 草案需要用户明确启用/发布选择；默认启用可能让后上传的成本草案替换正式rev#2。这是当前静态逻辑风险，本次未执行。 |

以上状态、唯一性和事务说明的实现依据：[文件身份约束](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringFileIdentity.java>)；[文件版次和自动修订登记](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringLibraryService.java>)；[确认/层级/发布链](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceRegistryController.java>)；[导入弹窗实际提交字段](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/views/drilling/basic/survey/SourceUploadDialog.vue>)。

版本与入库顺序：选定文件 → 当前解析器输出 → 逐文件确认层级/用途/修订信息和解析正确 → 确定井眼及所选提取表 → 校验清洗和参考系 → 建立或复用数据版本 → 更新对应设计/实钻当前指针。表结构存在、能够保存JSON、能够读取原文，都不等于上述确认事务已完成。

## 3 已解析的基础字段及对应位置

当前 `engineering_tables.basic` 共7个字段。定位列是同值原文候选；没有直接来源证据的项明确注明，不能用同值碰巧出现代替来源关联。

| 字段 | 中文含义 | 实际解析值 | 同值原文定位 | 前端去向 |
|---|---|---|---|---|
| well | 井 | F-2 | text:metadata 第3行：WELL NAME / F-2 | 解析内容查看可显示；专用基础表无此列 |
| wellbore | 井眼 | F-2 | 当前结果没有足够来源标记反向确定唯一单元格；见完整原文，不用别的井/同值单元格冒充来源。 | 解析内容查看可显示；专用基础表无此列 |
| coordinate_system | 大地坐标系 | EPSG:23031 | 读取器保留的参数证据：Geo Datum: European 1950 - Mean; Map-Zone: Zone 31N (0 E to 6 E) | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| north_reference | 指北方向 | GRID_NORTH | 读取器保留的参数证据：North Reference: Grid | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| depth_datum | 深度基准 | Maersk Inspirer(54.00m) | 读取器保留的参数证据：Datum Name: Maersk Inspirer(54.00m) | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| north | 北坐标（m） | 6478564.735 | 读取器保留的参数证据：Surface NS: 6478564.735m | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| east | 东坐标（m） | 435047.604 | 读取器保留的参数证据：Surface EW: 435047.604m | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |

### 3.1 实体基础资料的另一条接收路径

井眼基础数据和区块/井场/井的实体基础资料不是同一份对象。后者实际读取 `metadata.entity_basic.values`。不能只看到井眼basic字段就说实体基础资料已更新。

本文件 `entity_basic.values` 为空：没有输出可直接交给实体基础资料更新方法的数据。工程身份确认仍可关联层级，但不能据此声称施工单位等实体字段已更新。

### 3.2 四级基本信息逐字段对应当前页面

下表按CatalogPage实际展示函数和井眼basicColumns列定义逐字段核对。“井实体基本信息”与“井眼基础数据”分开列出。区块/井场的授权用户和施工状态来自系统管理，不由文档随意覆盖；单井的坐标、海拔不得提升为区块/井场属性。空值仅表示本次解析输出为空，不能自动推断原件没有相关文字；已证实的原文漏项见第7节。

#### 区块基本信息

前端位置：工程项目管理 → 所选区块 → 基本信息标签页。

| 页面字段 | 字段键 | 本文件实际解析候选 | 实体/业务接收路径 | 当前匹配结论 |
|---|---|---|---|---|
| 名称 | name | {"block": null, "block_code": ""} | 经确认表单解析到resolved_block_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 编码 | code | {"block": null, "block_code": ""} | 经确认表单解析到resolved_block_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 省份 | province | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.BLOCK.province → drilling_block.province | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 授权用户 | authorized_user | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 施工单位 | operator_name | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.BLOCK.operator_name → drilling_block.operator_name | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 位置 | location | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.BLOCK.location → drilling_block.location | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 所属构造 | structural_position | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.BLOCK.structural_position → drilling_block.structural_position | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 施工状态 | construction_status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 是否启用 | enabled | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 说明 | description | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.BLOCK.description → drilling_block.description | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 资料状态 | status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |

#### 井场基本信息

前端位置：工程项目管理 → 所选井场 → 基本信息标签页。

| 页面字段 | 字段键 | 本文件实际解析候选 | 实体/业务接收路径 | 当前匹配结论 |
|---|---|---|---|---|
| 名称 | name | {"field": null, "site": "", "well_group": null} | 经确认表单解析到resolved_field_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 编码 | code | {"field": null, "site": "", "well_group": null} | 经确认表单解析到resolved_field_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 省份 | province | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.FIELD.province → drilling_field.province | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 授权用户 | authorized_user | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 施工单位 | operator_name | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.FIELD.operator_name → drilling_field.operator_name | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 位置 | location | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.FIELD.location → drilling_field.location | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 所属构造 | structural_position | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.FIELD.structural_position → drilling_field.structural_position | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 施工状态 | construction_status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 是否启用 | enabled | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 说明 | description | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.FIELD.description → drilling_field.description | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 资料状态 | status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |

#### 井基本信息

前端位置：工程项目管理 → 所选井 → 基本信息标签页。

| 页面字段 | 字段键 | 本文件实际解析候选 | 实体/业务接收路径 | 当前匹配结论 |
|---|---|---|---|---|
| 井名 | name | {"well": "F-2"} | 经确认表单解析到resolved_well_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 井号 | code | {"well": "F-2"} | 经确认表单解析到resolved_well_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 井型 | well_type | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.well_type → drilling_well.well_type | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 井位置 | location | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.location → drilling_well.location | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 省份 | province | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井位坐标系 | coordinate_system | 井眼basic.coordinate_system=EPSG:23031（不等于井实体入库载荷） | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井口纵坐标（m） | wellhead_n | 井眼basic.north=6478564.735（不等于井实体入库载荷） | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井口横坐标（m） | wellhead_e | 井眼basic.east=435047.604（不等于井实体入库载荷） | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井口垂深（m） | wellhead_tvd | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 磁偏角（°） | magnetic_declination | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 子午线收敛角（°） | meridian_convergence | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 作业单位 | operator_name | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.operator_name → drilling_well.operator_name | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 所属构造 | structural_position | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.structural_position → drilling_well.structural_position | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 施工状态 | well_status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 资料状态 | status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |

#### 井眼基本信息

前端位置：工程项目管理 → 所选井眼上方公共资料及“基础数据”标签页。

| 页面字段 | 字段键 | 本文件实际解析候选 | 实体/业务接收路径 | 当前匹配结论 |
|---|---|---|---|---|
| 井眼名称 | name | {"wellbore": "F-2"} | 经确认表单解析到resolved_wellbore_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 井眼编码 | code | {"wellbore": "F-2"} | 经确认表单解析到resolved_wellbore_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 施工状态 | engineering_status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 资料状态 | status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 项目名称 | project_name | 空值 | engineering_tables.basic.project_name；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 施工单位 | operator_name | 空值 | engineering_tables.basic.operator_name；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 工程师 | engineer | 空值 | engineering_tables.basic.engineer；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 井型 | well_type | 空值 | engineering_tables.basic.well_type；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 井别 | well_category | 空值 | engineering_tables.basic.well_category；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 地理位置 | location | 空值 | engineering_tables.basic.location；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 构造位置 | structural_position | 空值 | engineering_tables.basic.structural_position；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 设计井深 | design_depth_m | 空值 | engineering_tables.basic.design_depth_m；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 设计垂深 | design_tvd_m | 空值 | engineering_tables.basic.design_tvd_m；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 完井井深 | actual_depth_m | 空值 | engineering_tables.basic.actual_depth_m；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 大地坐标系 | coordinate_system | EPSG:23031 | engineering_tables.basic.coordinate_system；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 指北方向 | north_reference | GRID_NORTH | engineering_tables.basic.north_reference；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 深度基准 | depth_datum | Maersk Inspirer(54.00m) | engineering_tables.basic.depth_datum；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 地面海拔 | elevation | 空值 | engineering_tables.basic.elevation；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 补心海拔 | kelly_bushing_elevation_m | 空值 | engineering_tables.basic.kelly_bushing_elevation_m；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 井口纵坐标 X | north | 6478564.735 | engineering_tables.basic.north；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 井口横坐标 Y | east | 435047.604 | engineering_tables.basic.east；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 井底纵坐标 X | well_bottom_north | 空值 | engineering_tables.basic.well_bottom_north；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 井底横坐标 Y | well_bottom_east | 空值 | engineering_tables.basic.well_bottom_east；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 子午线收敛角 | meridian_convergence | 空值 | engineering_tables.basic.meridian_convergence；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 磁偏角 | magnetic_declination | 空值 | engineering_tables.basic.magnetic_declination；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 补心距 | kelly_height | 空值 | engineering_tables.basic.kelly_height；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 口袋长度 | pocket_length | 空值 | engineering_tables.basic.pocket_length；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |

### 3.3 基本信息的更新与版本恢复边界

entity_basic更新的是区块/井场/井的当前主资料字段，importEntityBasic没有为每个基本资料字段创建与轨迹快照一一对应的历史版本。轨迹切换也未显示会回滚这些主资料；因此不能把“轨迹可切换”说成“全部基础资料可按原文恢复”。井眼basic查询还会按source_id顺序合并可见来源，以所选/当前轨迹参考修订部分坐标基准，再合并井眼reference_json.engineering_basic的人工值；来源JSON中的值与实体表当前值可能不同。本文件哪些字段会有这种差别已在3.2列出。

地面海拔elevation、补心海拔kelly_bushing_elevation_m、补心距kelly_height与深度基准高程depth_datum_elevation_m分别核对，不能互相代填。工程师、项目名称、井别即使保留在井metadata或井眼basic，也不代表当前井实体页面有同名展示项；3.2按现有页面列出，3节开头保留本文件实际完整basic值。

本节页面清单依据：[四级页面与编辑表单](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/views/drilling/basic/CatalogPage.vue>)；[井眼基础列](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/utils/appendixTables.js>)；[实体基本资料接收和查询合并](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringTableService.java>)。

## 4 已解析的业务表和全部记录

| 数据组 | 记录数 | 对应前端位置 | 确认后接收位置（本次未执行） |
|---|---|---|---|
| 靶区数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 靶区数据 | 确认后 importTargets → drilling_target.geometry_json；必须具有 name。 |
| 设计轨道节点数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道节点数据 | 确认后保存至轨迹版本 reference_json.design_nodes，与设计详细点共用业务版本。 |
| 设计轨道详细数据 | 17 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 | 确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。 |
| 实际轨迹测斜数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 实际轨迹测斜数据 | 确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。 |
| 实钻轨迹入靶数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 实钻轨迹入靶数据 | importActualTargets → drilling_trajectory_target_point（井眼和实钻版本必须已确定）。 |

### 4.1 靶区数据

本文件提供测斜/设计轨迹点，没有独立Design Targets/靶区参数表；轨迹末点存在不等于原件提供了靶区半径或靶面姿态。

本次输出为0条。

### 4.2 设计轨道节点数据

原文是Planned Survey/SURVEY LIST轨迹表，没有独立标注的设计节点表；不能仅取首末点后声称原文节点已经识别。

本次输出为0条。

### 4.3 设计轨道详细数据

| 当前解析字段 | 中文含义 | 解析内容查看 | 业务专用表 |
|---|---|---|---|
| azimuth | 方位（°） | 已有同名显示字段 | 有对应列 |
| dogleg | 井眼曲率（°/30m） | 已有同名显示字段 | 有对应列 |
| east | 东坐标（m） | 已有同名显示字段 | 有对应列 |
| inclination | 井斜（°） | 已有同名显示字段 | 有对应列 |
| md | 井深（m） | 已有同名显示字段 | 有对应列 |
| north | 北坐标（m） | 已有同名显示字段 | 有对应列 |
| offset_e | 源表东西偏移 | 无同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| offset_n | 源表南北偏移 | 无同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| tvd | 垂深（m） | 已有同名显示字段 | 有对应列 |

| 序号 | 井深（m） `md` | 井斜（°） `inclination` | 方位（°） `azimuth` | 垂深（m） `tvd` | 源表东西偏移 `offset_e` | 源表南北偏移 `offset_n` | 东坐标（m） `east` | 北坐标（m） `north` | 井眼曲率（°/30m） `dogleg` | 来源行 `source_row` |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 145 | 0 | 0 | 145 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 42 |
| 2 | 150 | 0 | 0 | 150 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 43 |
| 3 | 180 | 0 | 0 | 180 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 44 |
| 4 | 210 | 0 | 0 | 210 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 45 |
| 5 | 240 | 0 | 0 | 240 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 46 |
| 6 | 254 | 0 | 0 | 254 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 47 |
| 7 | 270 | 0 | 0 | 270 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 48 |
| 8 | 284 | 0 | 0 | 284 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 49 |
| 9 | 300 | 0.53 | 255 | 300 | -2.49 | 1.193 | 435047.532 | 6478564.716 | 1 | 50 |
| 10 | 330 | 1.53 | 255 | 329.99 | -3.012 | 1.053 | 435047.009 | 6478564.576 | 1 | 51 |
| 11 | 360 | 2.53 | 255 | 359.98 | -4.041 | 0.778 | 435045.982 | 6478564.3 | 1 | 52 |
| 12 | 390 | 3.53 | 255 | 389.93 | -5.574 | 0.367 | 435044.449 | 6478563.89 | 1 | 53 |
| 13 | 420 | 4.53 | 255 | 419.86 | -7.612 | -0.179 | 435042.411 | 6478563.344 | 1 | 54 |
| 14 | 450 | 5.53 | 255 | 449.74 | -10.155 | -0.861 | 435039.87 | 6478562.663 | 1 | 55 |
| 15 | 480 | 6.53 | 255 | 479.58 | -13.2 | -1.677 | 435036.825 | 6478561.847 | 1 | 56 |
| 16 | 510 | 7.53 | 255 | 509.35 | -16.748 | -2.627 | 435033.278 | 6478560.896 | 1 | 57 |
| 17 | 524 | 8 | 255 | 523.22 | -18.576 | -3.117 | 435031.451 | 6478560.407 | 1 | 58 |

### 4.4 实际轨迹测斜数据

这是设计资料，没有本井实钻逐测点表；当前设计数据不应生成实钻版本。

本次输出为0条。

### 4.5 实钻轨迹入靶数据

这是设计资料，没有本井实际命中表；不能把设计靶点或邻井资料当作实钻命中。

本次输出为0条。

## 5 轨迹列如何解析和清洗

### 5.1 F-2 Rev #0.0 LS150806 `SURVEY LIST`

类别 DESIGN；提取17条，清洗后17条，问题0项。

| 原文表头/列 | 字段 | 中文含义 | 解析内容查看 | 井眼轨迹专用表 |
|---|---|---|---|---|
| 1 md | md | 井深（m） | 有对应列 | 有对应列 |
| 2 inclination | inclination | 井斜（°） | 有对应列 | 有对应列 |
| 3 azimuth | azimuth | 方位（°） | 有对应列 | 有对应列 |
| 4 tvd | tvd | 垂深（m） | 有对应列 | 有对应列 |
| 5 offset_e | offset_e | 源表东西偏移 | 无同名列 | 不直接展示（参考/来源字段） |
| 6 offset_n | offset_n | 源表南北偏移 | 无同名列 | 不直接展示（参考/来源字段） |
| 7 east | east | 东坐标（m） | 有对应列 | 有对应列 |
| 8 north | north | 北坐标（m） | 有对应列 | 有对应列 |
| 9 dogleg | dogleg | 井眼曲率（°/30m） | 有对应列 | 有对应列 |

| 参考项 | 本次值 |
|---|---|
| length_unit | m |
| angle_unit | deg |
| coordinate_system | European 1950 - Mean / Zone 31N (0 E to 6 E) |
| crs | EPSG:23031 |
| north_reference | GRID_NORTH |
| depth_datum | Maersk Inspirer(54.00m) |
| depth_datum_elevation_m | 54 |
| wellhead_north | 6478563.523 |
| wellhead_east | 435050.022 |
| origin_north | 6478564.735 |
| origin_east | 435047.604 |
| origin_md | 145 |
| origin_tvd | 145 |
| reference_status | NEEDS_MD0_HISTORY |

该提取表首点不是MD=0。必须补充或确认上部历史/接续参考；本报告没有在井口补造测点，也没有证明能够直接发布整井版本。

现有clean_rows未报告非法值、重复MD或狗腿度异常。这不覆盖版本归属、井口参考点、靶点语义等业务错误。

清洗后的全部测点（未省略中间行）：

| 序号 | 井深（m） `md` | 井斜（°） `inclination` | 方位（°） `azimuth` | 垂深（m） `tvd` | 源表东西偏移 `offset_e` | 源表南北偏移 `offset_n` | 东坐标（m） `east` | 北坐标（m） `north` | 井眼曲率（°/30m） `dogleg` | 来源行 `source_row` |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 145 | 0 | 0 | 145 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 42 |
| 2 | 150 | 0 | 0 | 150 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 43 |
| 3 | 180 | 0 | 0 | 180 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 44 |
| 4 | 210 | 0 | 0 | 210 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 45 |
| 5 | 240 | 0 | 0 | 240 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 46 |
| 6 | 254 | 0 | 0 | 254 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 47 |
| 7 | 270 | 0 | 0 | 270 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 48 |
| 8 | 284 | 0 | 0 | 284 | -2.418 | 1.212 | 435047.604 | 6478564.735 | 0 | 49 |
| 9 | 300 | 0.53 | 255 | 300 | -2.49 | 1.193 | 435047.532 | 6478564.716 | 1 | 50 |
| 10 | 330 | 1.53 | 255 | 329.99 | -3.012 | 1.053 | 435047.009 | 6478564.576 | 1 | 51 |
| 11 | 360 | 2.53 | 255 | 359.98 | -4.041 | 0.778 | 435045.982 | 6478564.3 | 1 | 52 |
| 12 | 390 | 3.53 | 255 | 389.93 | -5.574 | 0.367 | 435044.449 | 6478563.89 | 1 | 53 |
| 13 | 420 | 4.53 | 255 | 419.86 | -7.612 | -0.179 | 435042.411 | 6478563.344 | 1 | 54 |
| 14 | 450 | 5.53 | 255 | 449.74 | -10.155 | -0.861 | 435039.87 | 6478562.663 | 1 | 55 |
| 15 | 480 | 6.53 | 255 | 479.58 | -13.2 | -1.677 | 435036.825 | 6478561.847 | 1 | 56 |
| 16 | 510 | 7.53 | 255 | 509.35 | -16.748 | -2.627 | 435033.278 | 6478560.896 | 1 | 57 |
| 17 | 524 | 8 | 255 | 523.22 | -18.576 | -3.117 | 435031.451 | 6478560.407 | 1 | 58 |

## 6 其他已解析但需要区分用途的数据

### 测斜工具分段 / Survey Program `text:tools`

轨迹再规划 → 测斜报告 → 测斜工具分段（确认发布后从版本参考读取）。已有发布时复制records的代码路径；文本记录若没有survey/tool_name，页面相应列仍为空，见缺口。

| 序号 | 类型 `type` | 起始井深 `from_md` | 终止井深 `to_md` | 说明 `description` | 来源行 `source_row` |
|---|---|---|---|---|---|
| 1 | H | 145 | 254 | F-2 REV #0.0 LS150806 : WELLBORE SURVEYOR, STAT | 26 |
| 2 | H | 254 | 524 | F-2 REV #0.0 LS150806 : GYRO, STAT | 27 |

### 随钻/工程测量数据

本次读取器另输出17条business_measurements，问题6项。这些记录可能含已有轨迹/二维曲线的重复投影，条数不等于新的实钻测点数；不是仅因存在MD/TVD就声称有真正MWD传感器通道。

| 序号 | 来源表定位 `source_table` | 井深（m） `md` | 井斜（°） `inclination` | 方位（°） `azimuth` | 垂深（m） `tvd` | 东西位移（m） `offset_east` | 南北位移（m） `offset_north` | 原通道名称与值 `channels` | 来源行 `source_row` |
|---|---|---|---|---|---|---|---|---|---|
| 1 | text:survey | 145 | 0 | 0 | 145 | -2.418 | 1.212 | {"测深":145.0,"井斜":0.0,"方位":0.0,"垂深":145.0,"东西位移":-2.418,"南北位移":1.212} | 3 |
| 2 | text:survey | 150 | 0 | 0 | 150 | -2.418 | 1.212 | {"测深":150.0,"井斜":0.0,"方位":0.0,"垂深":150.0,"东西位移":-2.418,"南北位移":1.212} | 4 |
| 3 | text:survey | 180 | 0 | 0 | 180 | -2.418 | 1.212 | {"测深":180.0,"井斜":0.0,"方位":0.0,"垂深":180.0,"东西位移":-2.418,"南北位移":1.212} | 5 |
| 4 | text:survey | 210 | 0 | 0 | 210 | -2.418 | 1.212 | {"测深":210.0,"井斜":0.0,"方位":0.0,"垂深":210.0,"东西位移":-2.418,"南北位移":1.212} | 6 |
| 5 | text:survey | 240 | 0 | 0 | 240 | -2.418 | 1.212 | {"测深":240.0,"井斜":0.0,"方位":0.0,"垂深":240.0,"东西位移":-2.418,"南北位移":1.212} | 7 |
| 6 | text:survey | 254 | 0 | 0 | 254 | -2.418 | 1.212 | {"测深":254.0,"井斜":0.0,"方位":0.0,"垂深":254.0,"东西位移":-2.418,"南北位移":1.212} | 8 |
| 7 | text:survey | 270 | 0 | 0 | 270 | -2.418 | 1.212 | {"测深":270.0,"井斜":0.0,"方位":0.0,"垂深":270.0,"东西位移":-2.418,"南北位移":1.212} | 9 |
| 8 | text:survey | 284 | 0 | 0 | 284 | -2.418 | 1.212 | {"测深":284.0,"井斜":0.0,"方位":0.0,"垂深":284.0,"东西位移":-2.418,"南北位移":1.212} | 10 |
| 9 | text:survey | 300 | 0.53 | 255 | 300 | -2.49 | 1.193 | {"测深":300.0,"井斜":0.53,"方位":255.0,"垂深":300.0,"东西位移":-2.49,"南北位移":1.193} | 11 |
| 10 | text:survey | 330 | 1.53 | 255 | 329.99 | -3.012 | 1.053 | {"测深":330.0,"井斜":1.53,"方位":255.0,"垂深":329.99,"东西位移":-3.012,"南北位移":1.053} | 12 |
| 11 | text:survey | 360 | 2.53 | 255 | 359.98 | -4.041 | 0.778 | {"测深":360.0,"井斜":2.53,"方位":255.0,"垂深":359.98,"东西位移":-4.041,"南北位移":0.778} | 13 |
| 12 | text:survey | 390 | 3.53 | 255 | 389.93 | -5.574 | 0.367 | {"测深":390.0,"井斜":3.53,"方位":255.0,"垂深":389.93,"东西位移":-5.574,"南北位移":0.367} | 14 |
| 13 | text:survey | 420 | 4.53 | 255 | 419.86 | -7.612 | -0.179 | {"测深":420.0,"井斜":4.53,"方位":255.0,"垂深":419.86,"东西位移":-7.612,"南北位移":-0.179} | 15 |
| 14 | text:survey | 450 | 5.53 | 255 | 449.74 | -10.155 | -0.861 | {"测深":450.0,"井斜":5.53,"方位":255.0,"垂深":449.74,"东西位移":-10.155,"南北位移":-0.861} | 16 |
| 15 | text:survey | 480 | 6.53 | 255 | 479.58 | -13.2 | -1.677 | {"测深":480.0,"井斜":6.53,"方位":255.0,"垂深":479.58,"东西位移":-13.2,"南北位移":-1.677} | 17 |
| 16 | text:survey | 510 | 7.53 | 255 | 509.35 | -16.748 | -2.627 | {"测深":510.0,"井斜":7.53,"方位":255.0,"垂深":509.35,"东西位移":-16.748,"南北位移":-2.627} | 18 |
| 17 | text:survey | 524 | 8 | 255 | 523.22 | -18.576 | -3.117 | {"测深":524.0,"井斜":8.0,"方位":255.0,"垂深":523.22,"东西位移":-18.576,"南北位移":-3.117} | 19 |

测量清洗问题全表：

| 序号 | 井场 `field` | reason `reason` | 来源行 `source_row` |
|---|---|---|---|
| 1 | md | 非法数值已排除 | 2 |
| 2 | inclination | 非法数值已排除 | 2 |
| 3 | azimuth | 非法数值已排除 | 2 |
| 4 | tvd | 非法数值已排除 | 2 |
| 5 | offset_east | 非法数值已排除 | 2 |
| 6 | offset_north | 非法数值已排除 | 2 |

## 7 原文未解析和已解析未匹配的逐项缺口

以下“后续应处理”仅描述修复方向，没有冒充当前已实现。字段空白但原文没给明确值的情况单列，不计作已发现的漏解析。

### 7.1 Bottom Hole MD

| 核对项 | 结论 |
|---|---|
| 类别 | 原文有但未解析为业务字段 |
| 原文位置和内容 | text:metadata：Bottom Hole MD: 524.00m |
| 当前输出 | 仅文件参数原文；engineering_tables.basic 无 design_depth_m |
| 系统应对应位置 | 井眼基础数据的完井/设计井深 |
| 原因或边界 | 本地文本头部读取了参数行，但工程基础字段构造未转换这些英文标签；不能以轨迹末点存在替代该字段匹配。 |
| 后续应处理 | 增加带设计/实钻类别的头部字段转换，保留m单位及原文证据。 |

### 7.2 Bottom Hole TVD

| 核对项 | 结论 |
|---|---|
| 类别 | 原文有但未解析为业务字段 |
| 原文位置和内容 | text:metadata：Bottom Hole TVD: 523.22m |
| 当前输出 | 仅文件参数原文；engineering_tables.basic 无 design_tvd_m |
| 系统应对应位置 | 井底/目标垂深（须区分设计与实钻） |
| 原因或边界 | 本地文本头部读取了参数行，但工程基础字段构造未转换这些英文标签；不能以轨迹末点存在替代该字段匹配。 |
| 后续应处理 | 增加带设计/实钻类别的头部字段转换，保留m单位及原文证据。 |

### 7.3 Bottom Hole NS

| 核对项 | 结论 |
|---|---|
| 类别 | 原文有但未解析为业务字段 |
| 原文位置和内容 | text:metadata：Bottom Hole NS: 6478560.407m |
| 当前输出 | 仅文件参数原文；engineering_tables.basic 无 well_bottom_north |
| 系统应对应位置 | 井底纵坐标 |
| 原因或边界 | 本地文本头部读取了参数行，但工程基础字段构造未转换这些英文标签；不能以轨迹末点存在替代该字段匹配。 |
| 后续应处理 | 增加带设计/实钻类别的头部字段转换，保留m单位及原文证据。 |

### 7.4 Bottom Hole EW

| 核对项 | 结论 |
|---|---|
| 类别 | 原文有但未解析为业务字段 |
| 原文位置和内容 | text:metadata：Bottom Hole EW: 435031.451m |
| 当前输出 | 仅文件参数原文；engineering_tables.basic 无 well_bottom_east |
| 系统应对应位置 | 井底横坐标 |
| 原因或边界 | 本地文本头部读取了参数行，但工程基础字段构造未转换这些英文标签；不能以轨迹末点存在替代该字段匹配。 |
| 后续应处理 | 增加带设计/实钻类别的头部字段转换，保留m单位及原文证据。 |

### 7.5 Surface井口与相对偏移原点混用

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但语义/参考点不一致 |
| 原文位置和内容 | Surface NS=6478564.735；Surface EW=435047.604；首行offset_n/offset_e见完整轨迹表 |
| 当前输出 | 基础数据井口=(6478564.735,435047.604)，trajectory.reference.wellhead=(6478563.523,435050.022) |
| 系统应对应位置 | 轨迹误差参数 → 井口坐标、归算原点 |
| 原因或边界 | parse_statoil以绝对坐标减源表偏移得到偏移原点，却把该点命名为wellhead；不一定等于Surface标注的井口。 |
| 后续应处理 | 区分井场偏移原点和本井井口；发布/归算前应保持同一参考点。 |

### 7.6 参考点被放进父井眼字段

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但不应匹配为工程节点 |
| 原文位置和内容 | Drilled From: Well Ref. Point |
| 当前输出 | engineering.parent_wellbore=Well Ref. Point |
| 系统应对应位置 | 工程层级中的父井眼 |
| 原因或边界 | 此字符串是井参考点说明，不是井眼身份。 |
| 后续应处理 | 保留为起算说明，不能据此创建父井眼。 |

### 7.7 井场名称未明确

| 核对项 | 结论 |
|---|---|
| 类别 | 原文缺少明确层级标签 |
| 原文位置和内容 | 原文FIELD: SLEIPNER；WELL/WELLBORE有值；没有独立SITE标签；Volve F只出现在外部文件名 |
| 当前输出 | engineering.site为空 |
| 系统应对应位置 | 导入表单的井场关联 |
| 原因或边界 | 源FIELD是源项目/坐标项目语义，不宜无条件当作中文井场或区块。 |
| 后续应处理 | 采用用户锁定的上级井场，或人工确认；不要补造字段。 |

### 7.8 文本测斜工具记录缺工具名称和测量记录列

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但匹配不完整 |
| 原文位置和内容 | text:tools；原文H起止井深后包含测量记录名称与冒号后的工具说明 |
| 当前输出 | records只有type、from_md、to_md、description；无survey/tool_name |
| 系统应对应位置 | 轨迹再规划 → 测斜报告 → 测量记录/工具名称 |
| 原因或边界 | 起止井深和整段说明已读取；页面有survey/tool_name独立列，文本解析器没有拆分。 |
| 后续应处理 | 拆分冒号两侧与工具名称，保留原文；不能声称这些列已填好。 |

### 7.9 源轨迹偏移字段 offset_e

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但解析内容查看未匹配同名列 |
| 原文位置和内容 | SURVEY LIST列映射{'md': 0, 'inclination': 1, 'azimuth': 2, 'tvd': 3, 'offset_e': 4, 'offset_n': 5, 'east': 6, 'north': 7, 'dogleg': 8} |
| 当前输出 | offset_e=-2.418 |
| 系统应对应位置 | 解析内容查看的南北/东西位移列 |
| 原因或边界 | 源轨迹字段名为offset_n/offset_e，接口白名单采用offset_north/offset_east；来源JSON仍保留原值，专用轨迹表可能通过坐标归算另算偏移。 |
| 后续应处理 | 明确别名转换及偏移原点，不把重新计算的值误称为源字段原样展示。 |

### 7.10 源轨迹偏移字段 offset_n

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但解析内容查看未匹配同名列 |
| 原文位置和内容 | SURVEY LIST列映射{'md': 0, 'inclination': 1, 'azimuth': 2, 'tvd': 3, 'offset_e': 4, 'offset_n': 5, 'east': 6, 'north': 7, 'dogleg': 8} |
| 当前输出 | offset_n=1.212 |
| 系统应对应位置 | 解析内容查看的南北/东西位移列 |
| 原因或边界 | 源轨迹字段名为offset_n/offset_e，接口白名单采用offset_north/offset_east；来源JSON仍保留原值，专用轨迹表可能通过坐标归算另算偏移。 |
| 后续应处理 | 明确别名转换及偏移原点，不把重新计算的值误称为源字段原样展示。 |

### 7.11 设计轨道详细数据字段 offset_e

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.design_details，17条记录有值 |
| 当前输出 | offset_e=-2.418 |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看的列白名单也不含此键。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

### 7.12 设计轨道详细数据字段 offset_n

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.design_details，17条记录有值 |
| 当前输出 | offset_n=1.212 |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看的列白名单也不含此键。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

## 8 原文所有块的处理清单

每个原始表格、正文块、图像都列出处理状态。保留原文但没有对应业务表的内容，不能写成“已全部解析匹配”。套管等明确不纳入本系统的内容也不算漏解析。

| 定位 | 原文标题 | 形式/语义 | 原始行或记录数 | 本次处理状态 |
|---|---|---|---|---|
| text:metadata | 文件参数 | TABLE/TABLE | 27 | 原表已抽取；未证明整表已经匹配到业务表 |
| text:original | 原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| text:survey | 测斜数据 / SURVEY LIST | TABLE/SURVEY_STATIONS | 17 | 已形成轨迹提取表：17点 |
| text:tools | 测斜工具分段 / Survey Program | TABLE/TOOL_PROGRAM | 2 | 工具分段records已提取，可由版本引用 |

完整原文已逐块保留：[查看所有原文和表格](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/06/逐块原文.md>)。原图保持在源文件中，不向正文数值表虚构图像读数。

## 9 本份文件的可复核证据

| 证据 | 链接 |
|---|---|
| 原件 | [Volve F_F-2_F-2_F-2 Rev #00 LS150806_PROTOTYPE](</Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/WellWellbore/15_9-F-2/15_9-F-2/Volve F_F-2_F-2_F-2 Rev %2300 LS150806_PROTOTYPE>) |
| 未清洗结构（全部块/单元格） | [未清洗原文结构.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/06/未清洗原文结构.json>) |
| 当前解析器原始返回（未经本报告补值） | [当前解析器完整输出.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/06/当前解析器完整输出.json>) |
| 现有清洗函数输出及全部问题 | [轨迹清洗结果.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/06/轨迹清洗结果.json>) |
| 逐项缺口 | [逐项缺口.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/06/逐项缺口.json>) |
| 运行时间及前后原件指纹 | [本次运行.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/06/本次运行.json>) |
| 基本信息/四级归属/文件版本专项核查 | [基本信息层级版本核查.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/06/基本信息层级版本核查.json>) |

## 10 自检范围和实现依据

已完成：用实际原件重跑当前读取器、单独读取未清洗结构、逐列核对前端白名单、列出完整业务输出和清洗记录、列明漏项/语义冲突、确认原件SHA-256未改变。未执行：上传、确认关联、发布、数据库写入、修改解析规则。上述未执行项不能从本报告推断为已通过。

当前接收关系依据：[解析入口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/source_documents.py>)；[业务表匹配](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/engineering_tables.py>)；[解析内容接口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceParsedDataController.java>)；[前端真实列定义](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/utils/appendixTables.js>)；[正式业务接收方法](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringTableService.java>)。
