# Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf 解析及系统匹配核查

> 修复前审计快照：本文保留当时的原始结果。2026-11-29的代码修复、逐文件对照及浏览器证据请看 [解析匹配修复与回归结果.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/解析匹配修复与回归结果.md>)；不要把下文旧结果当作最新解析输出。

<!-- source-path: /Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/WellWellbore/15_9-F-11/15_9-F-11 B/Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf -->
本次检查对象为 `realtime-drilling-engineering-system`。这里记录当前解析器真正返回的值及现有前后端接收关系；没有修改解析器、没有上传、没有确认发布、没有连接数据库。下文“已匹配”表示已有字段接收路径，不表示这份原件本次已经在系统页面或数据库中出现。

## 1 原件和本次结论

原件：[Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf](</Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/WellWellbore/15_9-F-11/15_9-F-11 B/Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf>)。

| 检查项 | 本次结果 |
|---|---|
| SHA-256 | cf528c0b9e34c5dcb442498b10cd5e9d8b036fcc15c12f4b4e41d58a144442f7 |
| 文件字节数 | 67226 |
| 真实格式 | pdf |
| 检查时间 | 2026-11-29T13:54:43.606472+08:00 |
| 解析器状态 | PARSED |
| 业务匹配结论 | 部分匹配，存在下列具体缺口 |
| 本次解析耗时（秒） | 0.090564 |
| 原文独立复核耗时（秒） | 0.085951 |
| 是否写入数据库 | 否 |
| 是否修改原件 | 否，前后SHA-256一致 |

### 1.1 本文件实际经过的方法

pdfplumber读取页面文字/字符位置；Compass报告再按版式识别表头和记录。另用PyMuPDF独立逐页读取原文，关键页已渲染截图。

读取之后，当前engineering_tables把基础、靶区、节点、详细点、实测和入靶分组；entity_basic另外产生实体资料候选；business_measurements按允许字段收集测量。核查工具随后直接调用现有clean_rows：校验MD/角度有限值与范围、按MD排序、区分重复和同深度冲突、标记狗腿度异常，不自行补值。

| 阶段统计字段 | 实测耗时（ms） |
|---|---|
| decode_and_structure_ms | 82.7356670052 |
| trajectory_extract_ms | 3.50308300403 |
| business_clean_and_identity_ms | 3.95087499055 |
| parse_total_ms | 90.2776250005 |

| 结构核对项 | 数量 |
|---|---|
| 未清洗原文块 | 16 |
| 业务过滤后原文块 | 15 |
| 原始表格 | 12 |
| 原图/图表对象 | 0 |
| 轨迹提取对象 | 1 |

解析状态 `PARSED` 只说明读取流程没有抛出异常，不能据此认定所有业务字段完整或匹配正确。未提供、未解析、已解析未匹配、主动排除在本报告中分别列出。

### 1.2 当前最需要核对的内容

| 序号 | 类别 | 具体问题 |
|---|---|---|
| 1 | 已解析但未匹配到专用字段 | 地磁记录尚未自动接入工程磁参数 |
| 2 | 已解析但正式靶区未承接全部字段 | 设计靶点附加属性丢在来源段 |
| 3 | 已解析但专用表未直接展示 | 靶区数据字段 remark |
| 4 | 已解析但专用表未直接展示 | 设计轨道详细数据字段 build_rate |
| 5 | 已解析但专用表未直接展示 | 设计轨道详细数据字段 offset_east |
| 6 | 已解析但专用表未直接展示 | 设计轨道详细数据字段 offset_north |
| 7 | 已解析但专用表未直接展示 | 设计轨道详细数据字段 turn_rate |
| 8 | 已解析但专用表未直接展示 | 设计轨道详细数据字段 vertical_section |

## 2 工程身份与版本如何对应系统

| 原始结构字段 | 中文含义 | 当前值 | 如何处理 |
|---|---|---|---|
| source_project | 源工程项目 | SLEIPNER | 保留源身份；确认工程层级后才能建立正式关系 |
| block_code | 源区块编码 | 15/9 | 保留源身份；确认工程层级后才能建立正式关系 |
| block | 区块名称 | 空值 | 空值须结合原文确认，不能猜值 |
| site | 井场 | Volve F | 保留源身份；确认工程层级后才能建立正式关系 |
| field | 井场字段 | 空值 | 空值须结合原文确认，不能猜值 |
| well | 井 | F-11 | 保留源身份；确认工程层级后才能建立正式关系 |
| wellbore | 井眼 | 15/9-F-11 B | 保留源身份；确认工程层级后才能建立正式关系 |
| well_group | 井组 | 空值 | 空值须结合原文确认，不能猜值 |
| parent_wellbore | 来源父井眼/起算说明 |  | 空值须结合原文确认，不能猜值 |
| outcome_name | 方案名称 | 15/9-F-11 B IOR DG3 rev0 | 保留源身份；确认工程层级后才能建立正式关系 |
| series_name | 方案系列 | 15/9-F-11 B IOR DG3 | 保留源身份；确认工程层级后才能建立正式关系 |
| business_revision | 源业务修订号 | rev0 | 保留源身份；确认工程层级后才能建立正式关系 |
| phase | 源方案阶段 | PLAN | 保留源身份；确认工程层级后才能建立正式关系 |
| trajectory_kind | 轨迹类别 | DESIGN | 保留源身份；确认工程层级后才能建立正式关系 |
| usage_state | 解析器内部资料标签 | HISTORICAL | 保留源身份；确认工程层级后才能建立正式关系 |
| multi_well | 是否多井 | 否 | 保留源身份；确认工程层级后才能建立正式关系 |

### 2.1 其他工程身份原始输出

| 字段 | 中文含义 | 当前解析值 |
|---|---|---|
| directory_well | directory_well | 15_9-F-11 |
| directory_wellbore | directory_wellbore | 15_9-F-11 B |
| document_role | document_role | TRAJECTORY_REPORT |
| entity_kind | entity_kind | WELL |
| kickoff_depth_raw | kickoff_depth_raw |  |
| survey_date | 测斜日期 | 空值 |
| extraction_date | extraction_date | 空值 |
| conflicts | conflicts | [] |
| source_namespace | source_namespace | {"COMPANY":"Norway Local Co-ordinate Reference: Site Volve F"} |
| source_well_heading | source_well_heading | F-11 |

### 2.2 参考参数与其他标量元数据

下表列出读取器额外返回的全部标量。它们不一定进入engineering_tables.basic；其中company是源文档Company，不自动当作系统施工单位。原报告Version也不等于本系统自动生成的文件版次。下游参数是否实际应用仍需在确认/发布流程验证。

| 字段 | 中文含义 | 实际解析值 |
|---|---|---|
| company | 源公司名称 | Norway |
| project | 源工程项目 | SLEIPNER |
| well_name | well_name | F-11 |
| wellbore_name | wellbore_name | 15/9-F-11 B |
| design_name | 源方案名 | 15/9-F-11 B IOR DG3 rev0 |
| site_name | 源井场名 | Volve F |
| north_reference_text | north_reference_text | Grid |
| coordinate_datum_name | 大地基准名称 | European 1950 - Mean Using Well Reference Point |
| projection_zone | 投影分带 | Zone 31N (0 E to 6 E) Using geodetic scale factor |
| depth_datum | 深度基准 | MI @ 54.90m (MI) |
| report_version | report_version |  |
| phase | phase | PLAN |
| site_north | site_north | 6478563.53 |
| site_east | site_east | 435050.02 |
| meridian_convergence | 子午线收敛角（°） | -0.95 |
| tie_on_md | tie_on_md | 2570 |
| depth_datum_elevation_m | 深度基准高程 | 54.9 |
| north_reference | 指北方向 | GRID_NORTH |
| crs | crs | EPSG:23031 |
| wellhead_north | wellhead_north | 6478568.18 |
| wellhead_east | wellhead_east | 435049.09 |
| latitude | 纬度 | 58.4416546111 |
| longitude | 经度 | 1.88746297222 |
| well | 井 | F-11 |
| wellbore | 井眼 | 15/9-F-11 B |
| site | 井场 | Volve F |
| multi_well | multi_well | 否 |

本文件与11/13号对应同一F-11 B IOR DG3 rev0设计。PDF有23个点，文本有340个点；业务修订身份应相同，但数据密度/精度不同，不代表两个井眼。

### 2.3 本文件区块、井场、井、井眼逐级归属

本轮补充复用已保存的真实解析结果，另核对当前前后端代码。第1节的运行时间及耗时来自对应本次运行.json；本轮没有重复解析或新增上传/入库耗时。

“应关联对象”是依据原文及既有目录提出的核对结论，不是对解析器补写结果。原文未明确的项保留待确认；目录和其他原件的证据不冒充本文件原文。

| 层级 | 本文件原文依据/候选 | 当前解析值 | 应关联对象与确认边界 | 当前结论 |
|---|---|---|---|---|
| 区块 | pdf:page:2:text 文本第13行：Site Volve F, 15/9 | {"block":null,"block_code":"15/9"} | 15/9区块（按已有目录确认）；SLEIPNER是源工程项目，不自动当成本系统区块名。 | block_code已提取15/9，但block名称仍为空；编码不能冒充已完成区块名称匹配。 |
| 井场 | compass:base:header 第6行 第1列标签：Site / Volve F | {"field":null,"site":"Volve F","well_group":null} | Volve F（PDF有Site原文；无后缀文本须用锁定井场或人工确认）。 | site已输出Volve F，field为空；确认表单需要把site候选送到井场field。 |
| 井 | compass:base:header 第8行 第1列标签：Well / F-11 | {"well":"F-11"} | F-11 | 此值是本次识别出的井。目录井名只作校核，不用目录中的方案名替换井名。 |
| 井眼 | compass:base:header 第10行 第1列标签：Wellbore / 15/9-F-11 B | {"wellbore":"15/9-F-11 B"} | 15/9-F-11 B | 同井眼的PLAN/PROTOTYPE/ACTUAL、Max/Most、rev号都是数据/方案属性，不能增建井眼。 |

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
| 文件名称 | F-11_15_9-F-11 B_工程设计_{N} | 这是名称模板，{N}须查询归属节点同用途已占用最大版次后生成，不是本次实际文件名；原始文件名仍保留用于溯源。 |
| 工程层级 | 区块={"block": null, "block_code": "15/9"}；井场={"field": null, "site": "Volve F", "well_group": null}；井={"well": "F-11"}；井眼={"wellbore": "15/9-F-11 B"} | 最终以已确认resolved_node_id为准，未确定井眼的文件不能写成井眼专属。 |
| 文件用途 | 解析器原值=TRAJECTORY_REPORT；建议=工程设计（按本文件业务建议，确认前可修改） | 允许的五类为工程设计、测斜数据、钻井报表、固井数据、完井数据。TRAJECTORY_REPORT是解析器旧内部值，确认时必须转为允许用途。设计类前端会转ENGINEERING_REPORT；本批01/11是设计、12是实测，不能都因Survey字样归测斜。 |
| 文件版次 | 本次没有数据库版次值；源业务修订=rev0 | 同节点、同用途共享正整数版次序列，查MAX+1；不是每种格式各自从1开始，也不是原文rev号。存在相同SHA则复用已有版次。 |
| 文件修订原因 | 本文件未自动形成修订原因输入值 | 原文变更原因与properties_json.revision_reason是不同字段。默认首次导入写首次导入，后续默认空；有原文原因也仍须填写确认，不声称已自动带入。文件行眼睛图标查看。 |
| 文件状态 | 解析器usage_state=HISTORICAL；不等于用户文件状态 | 用户文件状态仅草稿DRAFT、启用ACTIVE、禁用FORBIDDEN。默认建议启用；业务修订内部HISTORICAL及轨迹当前/历史不能直接当文件状态。启用不表示当前计算一定引用它。 |
| 文件格式 | pdf | 真实格式据魔数/读取器识别，representation_format保存来源格式。无后缀文本不是新井眼或无格式垃圾。 |
| 操作 | 修改文件名称、导出文件、文件预览、状态修改、删除；工具栏导入/导出，修订原因查看 | 预览/原件下载的代码路径指向保留原件，解析内容查看是另一入口；本次未运行浏览器预览。改名不改变原件SHA或轨迹数值。禁用/删除须检查工程引用。 |

### 2.6 本文件的文件版次、源修订和轨迹版本分别是什么

| 版本事项 | 本文件实际值/结论 | 管理含义 |
|---|---|---|
| 源方案名 | 15/9-F-11 B IOR DG3 rev0 | 原名保留在engineering；不是工程节点名。 |
| 源方案系列 | 15/9-F-11 B IOR DG3 | 相同井眼的不同场景仍可有不同方案系列。 |
| 源业务修订号 | rev0 | 原文rev/变更；不能直接当系统正整数文件版次。 |
| 源报告版本字段 |  | 报告Version与方案修订及系统版次分开。 |
| 源阶段 | PLAN | PLAN/PROTOTYPE/ACTUAL为源语义；当前自动注册把设计统一写PLAN。 |
| 源测斜/导出日期 | {"survey_date":null,"extraction_date":null} | 数据/导出日期不是本系统上传日期，不能据导入顺序假定设计新旧。 |
| 文件字节指纹 | cf528c0b9e34c5dcb442498b10cd5e9d8b036fcc15c12f4b4e41d58a144442f7 | 同节点、同用途、相同SHA才复用文件身份；本批相同SHA编号=[] |
| 本批文件关系 | 11/13同名F-11 B IOR DG3 rev0，PDF23点/文本340点。SHA不同；业务修订身份相近，但采样密度和精度不同，不保证复用数据版本。 | 文件去重与轨迹几何指纹去重分别进行。 |
| 轨迹可发布条件 | 具备至少2个有效测点后仍须通过MD历史/坐标基准/清洗检查，且文件为启用、两个确认项已勾选。 | 本次仅离线解析，未调用确认或发布。 |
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
| [11 11_F-11B_标准测斜报告_rev0_PLAN.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/11_F-11B_标准测斜报告_rev0_PLAN.md>) | 15/9-F-11 B IOR DG3 rev0 | PLAN / rev0 | 空值 | 0 / 23 / 0 | cf528c0b9e34 |
| [12 12_F-11B_标准测斜报告_ACTUAL.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/12_F-11B_标准测斜报告_ACTUAL.md>) | 15/9-F-11 B | ACTUAL / 空 | 空值 | 0 / 0 / 299 | c0f012c6293a |
| [13 13_F-11B_rev0方案_PLAN.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/13_F-11B_rev0方案_PLAN.md>) | 15/9-F-11 B IOR DG3 rev0 | PLAN / rev0 | 2013-07-01 | 0 / 340 / 0 | 6c7f7ff26869 |
| [14 14_F-11B_ACTUAL文本.md](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/14_F-11B_ACTUAL文本.md>) | 15/9-F-11 B | ACTUAL / 空 | 2013-07-01 | 0 / 0 / 299 | 8d225055a457 |

### 2.7 本文件这三方面仍未完成的内容

| 方面 | 已核实缺口或限制 | 应处理方式（本次未实施） |
|---|---|---|
| 基本信息 | entity_basic.values={}；即便basic有施工单位/坐标/工程师，区块、井场、井的基础资料仍没有自动实体更新载荷。 | 补齐带层级证据的实体字段映射；区块/井场不得套用单井坐标；本次仅记缺口。 |
| 版本传递 | SourceUploadDialog.confirmAllInlineReviews仅发送用途、类别、层级、提取表和文件元数据；autoCreateTrajectoryVersion的commit body没有businessRevision。注册方法在入参为空时使用DATA-v{轨迹版本号}。 | 源business_revision=rev0、方案名=15/9-F-11 B IOR DG3 rev0虽保存在解析JSON，却未证明被自动发布写成相同业务修订；需显式传递或按完整方案身份关联。 |

以上状态、唯一性和事务说明的实现依据：[文件身份约束](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringFileIdentity.java>)；[文件版次和自动修订登记](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringLibraryService.java>)；[确认/层级/发布链](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceRegistryController.java>)；[导入弹窗实际提交字段](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/views/drilling/basic/survey/SourceUploadDialog.vue>)。

版本与入库顺序：选定文件 → 当前解析器输出 → 逐文件确认层级/用途/修订信息和解析正确 → 确定井眼及所选提取表 → 校验清洗和参考系 → 建立或复用数据版本 → 更新对应设计/实钻当前指针。表结构存在、能够保存JSON、能够读取原文，都不等于上述确认事务已完成。

## 3 已解析的基础字段及对应位置

当前 `engineering_tables.basic` 共8个字段。定位列是同值原文候选；没有直接来源证据的项明确注明，不能用同值碰巧出现代替来源关联。

| 字段 | 中文含义 | 实际解析值 | 同值原文定位 | 前端去向 |
|---|---|---|---|---|
| well | 井 | F-11 | 当前结果没有足够来源标记反向确定唯一单元格；见完整原文，不用别的井/同值单元格冒充来源。 | 解析内容查看可显示；专用基础表无此列 |
| wellbore | 井眼 | 15/9-F-11 B | 当前结果没有足够来源标记反向确定唯一单元格；见完整原文，不用别的井/同值单元格冒充来源。 | 解析内容查看可显示；专用基础表无此列 |
| coordinate_system | 大地坐标系 | EPSG:23031 | 读取器保留的参数证据：Geo Datum \| European 1950 - Mean Using Well Reference Point; Map Zone \| Zone 31N (0 E to 6 E) Using geodetic scale factor | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| north_reference | 指北方向 | GRID_NORTH | 读取器保留的参数证据：North Reference \| Grid | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| depth_datum | 深度基准 | MI @ 54.90m (MI) | 当前结果没有足够来源标记反向确定唯一单元格；见完整原文，不用别的井/同值单元格冒充来源。 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| north | 北坐标（m） | 6478568.18 | compass:base:site 第4行：Northing / 6,478,563.53 m | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| east | 东坐标（m） | 435049.09 | compass:base:site 第7行：Easting / 435,050.02 m | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| meridian_convergence | 子午线收敛角（°） | -0.95 | 读取器保留的参数证据：Grid Convergence \| -0.95 ° | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |

### 3.1 实体基础资料的另一条接收路径

井眼基础数据和区块/井场/井的实体基础资料不是同一份对象。后者实际读取 `metadata.entity_basic.values`。不能只看到井眼basic字段就说实体基础资料已更新。

本文件 `entity_basic.values` 为空：没有输出可直接交给实体基础资料更新方法的数据。工程身份确认仍可关联层级，但不能据此声称施工单位等实体字段已更新。

### 3.2 四级基本信息逐字段对应当前页面

下表按CatalogPage实际展示函数和井眼basicColumns列定义逐字段核对。“井实体基本信息”与“井眼基础数据”分开列出。区块/井场的授权用户和施工状态来自系统管理，不由文档随意覆盖；单井的坐标、海拔不得提升为区块/井场属性。空值仅表示本次解析输出为空，不能自动推断原件没有相关文字；已证实的原文漏项见第7节。

#### 区块基本信息

前端位置：工程项目管理 → 所选区块 → 基本信息标签页。

| 页面字段 | 字段键 | 本文件实际解析候选 | 实体/业务接收路径 | 当前匹配结论 |
|---|---|---|---|---|
| 名称 | name | {"block": null, "block_code": "15/9"} | 经确认表单解析到resolved_block_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 编码 | code | {"block": null, "block_code": "15/9"} | 经确认表单解析到resolved_block_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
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
| 名称 | name | {"field": null, "site": "Volve F", "well_group": null} | 经确认表单解析到resolved_field_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 编码 | code | {"field": null, "site": "Volve F", "well_group": null} | 经确认表单解析到resolved_field_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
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
| 井名 | name | {"well": "F-11"} | 经确认表单解析到resolved_well_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 井号 | code | {"well": "F-11"} | 经确认表单解析到resolved_well_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 井型 | well_type | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.well_type → drilling_well.well_type | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 井位置 | location | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.location → drilling_well.location | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 省份 | province | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井位坐标系 | coordinate_system | 井眼basic.coordinate_system=EPSG:23031（不等于井实体入库载荷） | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井口纵坐标（m） | wellhead_n | 井眼basic.north=6478568.18（不等于井实体入库载荷） | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井口横坐标（m） | wellhead_e | 井眼basic.east=435049.09（不等于井实体入库载荷） | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 井口垂深（m） | wellhead_tvd | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 磁偏角（°） | magnetic_declination | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 子午线收敛角（°） | meridian_convergence | 井眼basic.meridian_convergence=-0.95（不等于井实体入库载荷） | 井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。 | 当前自动实体更新未覆盖此显示字段 |
| 作业单位 | operator_name | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.operator_name → drilling_well.operator_name | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 所属构造 | structural_position | 本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性 | importEntityBasic读取entity_basic.values.WELL.structural_position → drilling_well.structural_position | 导入方法有此字段，但本文件未输出对应实体载荷 |
| 施工状态 | well_status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |
| 资料状态 | status | 不由文档解析替代操作者/工程状态决定 | 本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。 | 系统管理值，不能用PARSED代替启用或已钻状态 |

#### 井眼基本信息

前端位置：工程项目管理 → 所选井眼上方公共资料及“基础数据”标签页。

| 页面字段 | 字段键 | 本文件实际解析候选 | 实体/业务接收路径 | 当前匹配结论 |
|---|---|---|---|---|
| 井眼名称 | name | {"wellbore": "15/9-F-11 B"} | 经确认表单解析到resolved_wellbore_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
| 井眼编码 | code | {"wellbore": "15/9-F-11 B"} | 经确认表单解析到resolved_wellbore_id；名称/编码归属详见2.3，不属于entity_basic更新。 | 工程身份候选；本次未建立实体 |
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
| 深度基准 | depth_datum | MI @ 54.90m (MI) | engineering_tables.basic.depth_datum；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 地面海拔 | elevation | 空值 | engineering_tables.basic.elevation；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 补心海拔 | kelly_bushing_elevation_m | 空值 | engineering_tables.basic.kelly_bushing_elevation_m；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 井口纵坐标 X | north | 6478568.18 | engineering_tables.basic.north；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 井口横坐标 Y | east | 435049.09 | engineering_tables.basic.east；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
| 井底纵坐标 X | well_bottom_north | 空值 | engineering_tables.basic.well_bottom_north；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 井底横坐标 Y | well_bottom_east | 空值 | engineering_tables.basic.well_bottom_east；正式关联后工程表接口从来源JSON/版本reference读取。 | 前端有列，本次解析未供值 |
| 子午线收敛角 | meridian_convergence | -0.95 | engineering_tables.basic.meridian_convergence；正式关联后工程表接口从来源JSON/版本reference读取。 | 有同名基础表列；未实测前端/落库 |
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
| 靶区数据 | 7 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 靶区数据 | 确认后 importTargets → drilling_target.geometry_json；必须具有 name。 |
| 设计轨道节点数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道节点数据 | 确认后保存至轨迹版本 reference_json.design_nodes，与设计详细点共用业务版本。 |
| 设计轨道详细数据 | 23 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 | 确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。 |
| 实际轨迹测斜数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 实际轨迹测斜数据 | 确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。 |
| 实钻轨迹入靶数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 实钻轨迹入靶数据 | importActualTargets → drilling_trajectory_target_point（井眼和实钻版本必须已确定）。 |

### 4.1 靶区数据

| 当前解析字段 | 中文含义 | 解析内容查看 | 业务专用表 |
|---|---|---|---|
| closure_azimuth | 闭合方位（°） | 已有同名显示字段 | 有对应列 |
| closure_distance | 闭合距（m） | 已有同名显示字段 | 有对应列 |
| coordinate_type | 坐标类型 | 已有同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| east | 东坐标（m） | 已有同名显示字段 | 有对应列 |
| name | 名称 | 已有同名显示字段 | name经正式靶区接口转换为target_name |
| north | 北坐标（m） | 已有同名显示字段 | 有对应列 |
| remark | 说明 | 已有同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| shape | shape | 无同名显示字段 | 有对应列 |
| tvd | 垂深（m） | 已有同名显示字段 | 有对应列 |

| 序号 | 名称 `name` | 北坐标（m） `north` | 东坐标（m） `east` | 垂深（m） `tvd` | shape `shape` | 说明 `remark` | 坐标类型 `coordinate_type` | 闭合距（m） `closure_distance` | 闭合方位（°） `closure_azimuth` |
|---|---|---|---|---|---|---|---|---|---|
| 1 | F-11 BCU Guide Target | 6478594 | 435369 | 2859 | Point | ["- plan hits target center","- Point"] | ABSOLUTE | 320.950277302 | 85.3856483505 |
| 2 | F-11 IUH Guide 1 Target | 6478361.3 | 435726 | 2927.6 | Point | ["- plan hits target center","- Point"] | ABSOLUTE | 707.818113995 | 106.994414433 |
| 3 | F-11 IUH Guide 2 Target | 6478274.62 | 436018.3 | 2953 | Point | ["- plan hits target center","- Point"] | ABSOLUTE | 1012.69220284 | 106.850818296 |
| 4 | F-11 IUH Guide 3 Target | 6478273.62 | 436178.2 | 3004.7 | Point | ["- plan hits target center","- Point"] | ABSOLUTE | 1166.8997325 | 104.62132844 |
| 5 | F-11 IUH Guide 4 Target | 6478322.6 | 436355.9 | 3079.5 | Point | ["- plan hits target center","- Point"] | ABSOLUTE | 1329.68489218 | 100.643081066 |
| 6 | F-11 IUH Guide 5 Target | 6478405.97 | 436479.1 | 3132 | Point | ["- plan hits target center","- Point"] | ABSOLUTE | 1439.18055997 | 96.4715572679 |
| 7 | F-11 Top Hugin Target | 6478542.5 | 435439.4 | 2887.7 | Point | ["- plan misses target center by 0.06m at 3485.04m MD (2887.76 TVD, -21.00 N, 389.51 E)","- Point"] | ABSOLUTE | 391.153880845 | 93.7642848803 |

### 4.2 设计轨道节点数据

原文是Planned Survey/SURVEY LIST轨迹表，没有独立标注的设计节点表；不能仅取首末点后声称原文节点已经识别。

本次输出为0条。

### 4.3 设计轨道详细数据

| 当前解析字段 | 中文含义 | 解析内容查看 | 业务专用表 |
|---|---|---|---|
| apparent_horizontal_length | 视平长（m） | 已有同名显示字段 | 有对应列 |
| azimuth | 方位（°） | 已有同名显示字段 | 有对应列 |
| build_rate | 造斜率（°/30m） | 已有同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| dogleg | 井眼曲率（°/30m） | 已有同名显示字段 | 有对应列 |
| east | 东坐标（m） | 已有同名显示字段 | 有对应列 |
| inclination | 井斜（°） | 已有同名显示字段 | 有对应列 |
| md | 井深（m） | 已有同名显示字段 | 有对应列 |
| north | 北坐标（m） | 已有同名显示字段 | 有对应列 |
| offset_east | 东西位移（m） | 已有同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| offset_north | 南北位移（m） | 已有同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| turn_rate | 转向率（°/30m） | 已有同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |
| tvd | 垂深（m） | 已有同名显示字段 | 有对应列 |
| vertical_section | 垂直剖面位移（m） | 已有同名显示字段 | 未直接显示，或仅保留在JSON；见第7节 |

| 序号 | 井深（m） `md` | 井斜（°） `inclination` | 方位（°） `azimuth` | 垂深（m） `tvd` | 南北位移（m） `offset_north` | 东西位移（m） `offset_east` | 垂直剖面位移（m） `vertical_section` | 井眼曲率（°/30m） `dogleg` | 造斜率（°/30m） `build_rate` | 转向率（°/30m） `turn_rate` | 北坐标（m） `north` | 东坐标（m） `east` | 视平长（m） `apparent_horizontal_length` | 原件页 `source_page` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2570 | 36.93 | 68.78 | 2440.31 | 39.36 | -348.15 | -347.91 | 0 | 0 | 0 | 39.36 | -348.15 | -347.91 | 2 |
| 2 | 2570.68 | 36.98 | 68.81 | 2440.85 | 39.5 | -347.77 | -347.53 | 2.32 | 2.159 | 1.41 | 39.5 | -347.77 | -347.53 | 2 |
| 3 | 2580.68 | 36.98 | 68.81 | 2448.84 | 41.68 | -342.16 | -341.97 | 0 | 0 | 0 | 41.68 | -342.16 | -341.97 | 2 |
| 4 | 2841.21 | 62.35 | 76.79 | 2616.25 | 97.34 | -153.5 | -154.61 | 3 | 2.922 | 0.918 | 97.34 | -153.5 | -154.61 | 2 |
| 5 | 2927.32 | 62.35 | 76.79 | 2656.2 | 114.77 | -79.24 | -80.76 | 0 | 0 | 0 | 114.77 | -79.24 | -80.76 | 2 |
| 6 | 3069.05 | 62 | 92.82 | 2722.7 | 126.1 | 45 | 43.2 | 3 | -0.074 | 3.394 | 126.1 | 45 | 43.2 | 2 |
| 7 | 3196.53 | 63.96 | 106.97 | 2780.84 | 106.54 | 156.45 | 155.06 | 3 | 0.462 | 3.329 | 106.54 | 156.45 | 155.06 | 2 |
| 8 | 3200 | 63.96 | 106.97 | 2782.36 | 105.63 | 159.43 | 158.06 | 0 | 0 | 0 | 105.63 | 159.43 | 158.06 | 2 |
| 9 | 3210 | 63.96 | 106.97 | 2786.75 | 103.01 | 168.02 | 166.71 | 0 | 0 | 0 | 103.01 | 168.02 | 166.71 | 2 |
| 10 | 3302.88 | 65.55 | 117.09 | 2826.44 | 71.51 | 245.74 | 245.11 | 3 | 0.512 | 3.269 | 71.51 | 245.74 | 245.11 | 3 |
| 11 | 3310.12 | 65.55 | 117.09 | 2829.44 | 68.51 | 251.61 | 251.04 | 0 | 0 | 0 | 68.51 | 251.61 | 251.04 | 3 |
| 12 | 3393.1 | 72.7 | 121.6 | 2859 | 30.49 | 319.09 | 319.36 | 3 | 2.585 | 1.631 | 30.49 | 319.09 | 319.36 | 3 |
| 13 | 3485.04 | 70.92 | 130.79 | 2887.7 | -21.03 | 389.52 | 390.92 | 2.906 | -0.58 | 2.998 | -21.03 | 389.52 | 390.92 | 3 |
| 14 | 3702.68 | 89.09 | 118.56 | 2925.45 | -141.68 | 565.06 | 569.12 | 3 | 2.504 | -1.686 | -141.68 | 565.06 | 569.12 | 3 |
| 15 | 3815.55 | 89.09 | 118.56 | 2927.25 | -195.63 | 664.19 | 669.42 | 0 | 0 | 0 | -195.63 | 664.19 | 669.42 | 3 |
| 16 | 3829.3 | 88 | 119.4 | 2927.6 | -202.29 | 676.21 | 681.59 | 3 | -2.373 | 1.836 | -202.29 | 676.21 | 681.59 | 3 |
| 17 | 3967.85 | 86.54 | 105.61 | 2934.24 | -255.14 | 803.75 | 810.27 | 3 | -0.317 | -2.987 | -255.14 | 803.75 | 810.27 | 3 |
| 18 | 4008.31 | 86.54 | 105.61 | 2936.68 | -266 | 842.65 | 849.41 | 0 | 0 | 0 | -266 | 842.65 | 849.41 | 3 |
| 19 | 4137.67 | 79 | 95 | 2953 | -289 | 968.62 | 975.86 | 3 | -1.748 | -2.46 | -289 | 968.62 | 975.86 | 3 |
| 20 | 4306.36 | 65.3 | 85.34 | 3004.7 | -290 | 1128.57 | 1135.8 | 2.932 | -2.437 | -1.718 | -290 | 1128.57 | 1135.8 | 3 |
| 21 | 4506.4 | 71.22 | 64.28 | 3079.5 | -241.01 | 1306.33 | 1312.42 | 3.062 | 0.888 | -3.159 | -241.01 | 1306.33 | 1312.42 | 3 |
| 22 | 4664.71 | 70.3 | 47.5 | 3132 | -157.61 | 1429.58 | 1433.77 | 3.005 | -0.173 | -3.179 | -157.61 | 1429.58 | 1433.77 | 3 |
| 23 | 4864.71 | 70.3 | 47.5 | 3199.41 | -30.4 | 1568.41 | 1569.73 | 0 | 0 | 0 | -30.4 | 1568.41 | 1569.73 | 3 |

### 4.4 实际轨迹测斜数据

这是设计资料，没有本井实钻逐测点表；当前设计数据不应生成实钻版本。

本次输出为0条。

### 4.5 实钻轨迹入靶数据

这是设计资料，没有本井实际命中表；不能把设计靶点或邻井资料当作实钻命中。

本次输出为0条。

## 5 轨迹列如何解析和清洗

### 5.1 15/9-F-11 B IOR DG3 rev0 `compass:planned_survey`

类别 DESIGN；提取23条，清洗后23条，问题0项。

| 原文表头/列 | 字段 | 中文含义 | 解析内容查看 | 井眼轨迹专用表 |
|---|---|---|---|---|
| 1 测深 / Measured Depth | md | 井深（m） | 有对应列 | 有对应列 |
| 2 井斜 / Inclination | inclination | 井斜（°） | 有对应列 | 有对应列 |
| 3 方位 / Azimuth | azimuth | 方位（°） | 有对应列 | 有对应列 |
| 4 垂深 / Vertical Depth | tvd | 垂深（m） | 有对应列 | 有对应列 |
| 5 南北位移 / +N/-S | offset_north | 南北位移（m） | 有对应列 | 不直接展示（参考/来源字段） |
| 6 东西位移 / +E/-W | offset_east | 东西位移（m） | 有对应列 | 不直接展示（参考/来源字段） |
| 7 垂直剖面位移 / Vertical Section | vertical_section | 垂直剖面位移（m） | 有对应列 | 不直接展示（参考/来源字段） |
| 8 狗腿度 / Dogleg Rate | dogleg | 井眼曲率（°/30m） | 有对应列 | 有对应列 |
| 9 增斜率 / Build Rate | build_rate | 造斜率（°/30m） | 有对应列 | 不直接展示（参考/来源字段） |
| 10 转向率 / Turn Rate | turn_rate | 转向率（°/30m） | 有对应列 | 不直接展示（参考/来源字段） |

| 参考项 | 本次值 |
|---|---|
| length_unit | m |
| angle_unit | deg |
| crs | EPSG:23031 |
| north_reference | GRID_NORTH |
| depth_datum | MI @ 54.90m (MI) |
| depth_datum_elevation_m | 54.9 |
| wellhead_north | 6478568.18 |
| wellhead_east | 435049.09 |
| origin_north | 6478602.89 |
| origin_east | 434701.87 |
| origin_md | 2570 |
| origin_tvd | 2440.31 |
| reference_status | NEEDS_MD0_HISTORY |

该提取表首点不是MD=0。必须补充或确认上部历史/接续参考；本报告没有在井口补造测点，也没有证明能够直接发布整井版本。

现有clean_rows未报告非法值、重复MD或狗腿度异常。这不覆盖版本归属、井口参考点、靶点语义等业务错误。

清洗后的全部测点（未省略中间行）：

| 序号 | 井深（m） `md` | 井斜（°） `inclination` | 方位（°） `azimuth` | 垂深（m） `tvd` | 南北位移（m） `offset_north` | 东西位移（m） `offset_east` | 垂直剖面位移（m） `vertical_section` | 井眼曲率（°/30m） `dogleg` | 造斜率（°/30m） `build_rate` | 转向率（°/30m） `turn_rate` | 北坐标（m） `north` | 东坐标（m） `east` | 来源行 `source_row` | 原件页 `source_page` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2570 | 36.93 | 68.78 | 2440.31 | 39.36 | -348.15 | -347.91 | 0 | 0 | 0 | 6478602.89 | 434701.87 | 41 | 2 |
| 2 | 2570.68 | 36.98 | 68.81 | 2440.85 | 39.5 | -347.77 | -347.53 | 2.32 | 2.159 | 1.41 | 6478603.03 | 434702.25 | 42 | 2 |
| 3 | 2580.68 | 36.98 | 68.81 | 2448.84 | 41.68 | -342.16 | -341.97 | 0 | 0 | 0 | 6478605.21 | 434707.86 | 43 | 2 |
| 4 | 2841.21 | 62.35 | 76.79 | 2616.25 | 97.34 | -153.5 | -154.61 | 3 | 2.922 | 0.918 | 6478660.87 | 434896.52 | 44 | 2 |
| 5 | 2927.32 | 62.35 | 76.79 | 2656.2 | 114.77 | -79.24 | -80.76 | 0 | 0 | 0 | 6478678.3 | 434970.78 | 45 | 2 |
| 6 | 3069.05 | 62 | 92.82 | 2722.7 | 126.1 | 45 | 43.2 | 3 | -0.074 | 3.394 | 6478689.63 | 435095.02 | 46 | 2 |
| 7 | 3196.53 | 63.96 | 106.97 | 2780.84 | 106.54 | 156.45 | 155.06 | 3 | 0.462 | 3.329 | 6478670.07 | 435206.47 | 47 | 2 |
| 8 | 3200 | 63.96 | 106.97 | 2782.36 | 105.63 | 159.43 | 158.06 | 0 | 0 | 0 | 6478669.16 | 435209.45 | 48 | 2 |
| 9 | 3210 | 63.96 | 106.97 | 2786.75 | 103.01 | 168.02 | 166.71 | 0 | 0 | 0 | 6478666.54 | 435218.04 | 49 | 2 |
| 10 | 3302.88 | 65.55 | 117.09 | 2826.44 | 71.51 | 245.74 | 245.11 | 3 | 0.512 | 3.269 | 6478635.04 | 435295.76 | 13 | 3 |
| 11 | 3310.12 | 65.55 | 117.09 | 2829.44 | 68.51 | 251.61 | 251.04 | 0 | 0 | 0 | 6478632.04 | 435301.63 | 14 | 3 |
| 12 | 3393.1 | 72.7 | 121.6 | 2859 | 30.49 | 319.09 | 319.36 | 3 | 2.585 | 1.631 | 6478594.02 | 435369.11 | 15 | 3 |
| 13 | 3485.04 | 70.92 | 130.79 | 2887.7 | -21.03 | 389.52 | 390.92 | 2.906 | -0.58 | 2.998 | 6478542.5 | 435439.54 | 16 | 3 |
| 14 | 3702.68 | 89.09 | 118.56 | 2925.45 | -141.68 | 565.06 | 569.12 | 3 | 2.504 | -1.686 | 6478421.85 | 435615.08 | 17 | 3 |
| 15 | 3815.55 | 89.09 | 118.56 | 2927.25 | -195.63 | 664.19 | 669.42 | 0 | 0 | 0 | 6478367.9 | 435714.21 | 18 | 3 |
| 16 | 3829.3 | 88 | 119.4 | 2927.6 | -202.29 | 676.21 | 681.59 | 3 | -2.373 | 1.836 | 6478361.24 | 435726.23 | 19 | 3 |
| 17 | 3967.85 | 86.54 | 105.61 | 2934.24 | -255.14 | 803.75 | 810.27 | 3 | -0.317 | -2.987 | 6478308.39 | 435853.77 | 20 | 3 |
| 18 | 4008.31 | 86.54 | 105.61 | 2936.68 | -266 | 842.65 | 849.41 | 0 | 0 | 0 | 6478297.53 | 435892.67 | 21 | 3 |
| 19 | 4137.67 | 79 | 95 | 2953 | -289 | 968.62 | 975.86 | 3 | -1.748 | -2.46 | 6478274.53 | 436018.64 | 22 | 3 |
| 20 | 4306.36 | 65.3 | 85.34 | 3004.7 | -290 | 1128.57 | 1135.8 | 2.932 | -2.437 | -1.718 | 6478273.53 | 436178.59 | 23 | 3 |
| 21 | 4506.4 | 71.22 | 64.28 | 3079.5 | -241.01 | 1306.33 | 1312.42 | 3.062 | 0.888 | -3.159 | 6478322.52 | 436356.35 | 24 | 3 |
| 22 | 4664.71 | 70.3 | 47.5 | 3132 | -157.61 | 1429.58 | 1433.77 | 3.005 | -0.173 | -3.179 | 6478405.92 | 436479.6 | 25 | 3 |
| 23 | 4864.71 | 70.3 | 47.5 | 3199.41 | -30.4 | 1568.41 | 1569.73 | 0 | 0 | 0 | 6478533.13 | 436618.43 | 26 | 3 |

## 6 其他已解析但需要区分用途的数据

### 报告信息 `compass:base:header`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Company | Norway | 2 |
| 2 | Local Co-ordinate Reference | Site Volve F | 2 |
| 3 | Project | SLEIPNER | 2 |
| 4 | TVD Reference | MI @ 54.90m (MI) | 2 |
| 5 | Site | Volve F | 2 |
| 6 | MD Reference | MI @ 54.90m (MI) | 2 |
| 7 | Well | F-11 | 2 |
| 8 | North Reference | Grid | 2 |
| 9 | Wellbore | 15/9-F-11 B | 2 |
| 10 | Survey Calculation Method | Minimum Curvature | 2 |
| 11 | Design | 15/9-F-11 B IOR DG3 rev0 | 2 |
| 12 | Database | Production EDM P246N | 2 |

### 坐标体系 `compass:base:project`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Map System | Universal Transverse Mercator | 2 |
| 2 | System Datum | Mean Sea Level | 2 |
| 3 | Geo Datum | European 1950 - Mean Using Well Reference Point | 2 |
| 4 | Map Zone | Zone 31N (0 E to 6 E) Using geodetic scale factor | 2 |

### 井场信息 `compass:base:site`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Site Position |  | 2 |
| 2 | Northing | 6,478,563.53 m | 2 |
| 3 | Latitude | 58° 26' 29.8068 N | 2 |
| 4 | From | Map | 2 |
| 5 | Easting | 435,050.02 m | 2 |
| 6 | Longitude | 1° 53' 14.9285 E | 2 |
| 7 | Position Uncertainty | 0.00 m | 2 |
| 8 | Slot Radius | 13.200 in | 2 |
| 9 | Grid Convergence | -0.95 ° | 2 |

### 井信息 `compass:base:well`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Northing | 6,478,568.18 m | 2 |
| 2 | Latitude | 58° 26' 29.9566 N | 2 |
| 3 | Easting | 435,049.09 m | 2 |
| 4 | Longitude | 1° 53' 14.8667 E | 2 |
| 5 | Wellhead Depth | 91.00 m | 2 |
| 6 | Water Depth | 91.00 m | 2 |

### 方案信息 `compass:base:design`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Audit Notes |  | 2 |
| 2 | Version |  | 2 |
| 3 | Phase | PLAN | 2 |
| 4 | Tie On Depth | 2,570.00 | 2 |

### 磁场参数 / Magnetics `compass:magnetics`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 地磁模型 `model` | 采样日期 `sample_date` | 磁偏角 `declination` | 靶面/磁倾角（依原表语义） `dip_angle` | 磁场强度 `field_strength` | 原件页 `source_page` |
|---|---|---|---|---|---|---|
| 1 | GEOMAGNETICREFERENCE | 27.09.2012 | -1.29 | 71.67 | 50475 | 2 |

### 垂直剖面基准 / Vertical Section `compass:vertical_section`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 垂深（m） `tvd` | 南北位移（m） `offset_north` | 东西位移（m） `offset_east` | direction `direction` | 原件页 `source_page` |
|---|---|---|---|---|---|
| 1 | 145.9 | 4.65 | -0.93 | 91.28 | 2 |

### 测斜工具分段 / Survey Program `compass:tools`

轨迹再规划 → 测斜报告 → 测斜工具分段（确认发布后从版本参考读取）。已有发布时复制records的代码路径；文本记录若没有survey/tool_name，页面相应列仍为空，见缺口。

| 序号 | 起始井深 `from_md` | 终止井深 `to_md` | 测量记录/井眼 `survey` | 工具名称 `tool_name` | 说明 `description` | 原件页 `source_page` |
|---|---|---|---|---|---|---|
| 1 | 150 | 2570 | F-11 T2 SDI Keeper Gyro (15/9-F-11 T2) | Keeper, cont | Gyro Tool from SDC | 2 |
| 2 | 2570 | 3200 | 15/9-F-11 B IOR DG3 rev0 (15/9-F-11 B) | Magn, IFR, mag-corr, dual incl | Magnetic Tools (MWD, EMS) | 2 |
| 3 | 3200 | 4864.71 | 15/9-F-11 B IOR DG3 rev0 (15/9-F-11 B) | Magn, IFR, non-mag, dual incl | Magnetic Tools (MWD, EMS) | 2 |

### 随钻/工程测量数据

本次读取器另输出0条business_measurements，问题0项。这些记录可能含已有轨迹/二维曲线的重复投影，条数不等于新的实钻测点数；不是仅因存在MD/TVD就声称有真正MWD传感器通道。

## 7 原文未解析和已解析未匹配的逐项缺口

以下“后续应处理”仅描述修复方向，没有冒充当前已实现。字段空白但原文没给明确值的情况单列，不计作已发现的漏解析。

### 7.1 地磁记录尚未自动接入工程磁参数

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但未匹配到专用字段 |
| 原文位置和内容 | compass:magnetics：GEOMAGNETICREFERENCE 27.09.2012 -1.29 71.67 50,475 |
| 当前输出 | 模型=GEOMAGNETICREFERENCE，磁偏角=-1.29，磁倾角=71.67，磁场强度=50475.0；基础数据magnetic_declination=None |
| 系统应对应位置 | 基础数据磁偏角；轨迹误差参数的地磁参考 |
| 原因或边界 | 地磁数据保留在来源段records中；当前基础字段构造没有将declination等字段自动映射。 |
| 后续应处理 | 按采样日期及原模型证据接入；不把原始地磁记录冒充已启用的计算参数。 |

### 7.2 设计靶点附加属性丢在来源段

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但正式靶区未承接全部字段 |
| 原文位置和内容 | compass:targets；完整原表和records见下方 |
| 当前输出 | 来源段含dip_angle, dip_direction, geographic_coordinates, offset_east, offset_north；engineering_tables.targets主要保留名称、绝对坐标、TVD、形状和说明 |
| 系统应对应位置 | 靶区数据与靶面姿态 |
| 原因或边界 | 源表靶面倾角/方位与井斜/方位不是同一含义；当前靶区页面也没有对应姿态栏。 |
| 后续应处理 | 先确定靶区业务结构与页面字段，再带证据映射，不能把靶面倾角当成轨迹井斜。 |

### 7.3 靶区数据字段 remark

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.targets，7条记录有值 |
| 当前输出 | remark=["- plan hits target center","- Point"] |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 靶区数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看可显示此键，专用页仍无该列。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

### 7.4 设计轨道详细数据字段 build_rate

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.design_details，23条记录有值 |
| 当前输出 | build_rate=0 |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看可显示此键，专用页仍无该列。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

### 7.5 设计轨道详细数据字段 offset_east

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.design_details，23条记录有值 |
| 当前输出 | offset_east=-348.15 |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看可显示此键，专用页仍无该列。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

### 7.6 设计轨道详细数据字段 offset_north

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.design_details，23条记录有值 |
| 当前输出 | offset_north=39.36 |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看可显示此键，专用页仍无该列。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

### 7.7 设计轨道详细数据字段 turn_rate

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.design_details，23条记录有值 |
| 当前输出 | turn_rate=0 |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看可显示此键，专用页仍无该列。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

### 7.8 设计轨道详细数据字段 vertical_section

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但专用表未直接展示 |
| 原文位置和内容 | 本次engineering_tables.design_details，23条记录有值 |
| 当前输出 | vertical_section=-347.91 |
| 系统应对应位置 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 |
| 原因或边界 | 该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。解析内容查看可显示此键，专用页仍无该列。 |
| 后续应处理 | 确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。 |

## 8 原文所有块的处理清单

每个原始表格、正文块、图像都列出处理状态。保留原文但没有对应业务表的内容，不能写成“已全部解析匹配”。套管等明确不纳入本系统的内容也不算漏解析。

| 定位 | 原文标题 | 形式/语义 | 原始行或记录数 | 本次处理状态 |
|---|---|---|---|---|
| compass:base:header | 报告信息 | TABLE/BASE_DATA | 12 | 原表已抽取；未证明整表已经匹配到业务表 |
| compass:base:project | 坐标体系 | TABLE/BASE_DATA | 4 | 原表已抽取；未证明整表已经匹配到业务表 |
| compass:base:site | 井场信息 | TABLE/BASE_DATA | 9 | 原表已抽取；未证明整表已经匹配到业务表 |
| compass:base:well | 井信息 | TABLE/BASE_DATA | 6 | 原表已抽取；未证明整表已经匹配到业务表 |
| compass:base:wellbore | 井眼信息 | TABLE/BASE_DATA | 2 | 原表已抽取；未证明整表已经匹配到业务表 |
| compass:base:design | 方案信息 | TABLE/BASE_DATA | 4 | 原表已抽取；未证明整表已经匹配到业务表 |
| compass:magnetics | 磁场参数 / Magnetics | TABLE/MAGNETICS | 1 | 来源段已提取；专用业务映射见缺口表 |
| compass:vertical_section | 垂直剖面基准 / Vertical Section | TABLE/VERTICAL_SECTION | 1 | 来源段已提取；专用业务映射见缺口表 |
| compass:tools | 测斜工具分段 / Survey Program | TABLE/TOOL_PROGRAM | 3 | 工具分段records已提取，可由版本引用 |
| compass:planned_survey | 设计轨道数据 / Planned Survey | TABLE/DESIGN_STATIONS | 23 | 已形成轨迹提取表：23点 |
| compass:targets | 设计靶点 / Design Targets | TABLE/TARGETS | 7 | 已形成靶区结构 |
| compass:casing | 套管点 / Casing Points | TABLE/CASING | 5 | 业务范围明确排除：套管；不计为解析失败 |
| pdf:page:1:text | 第1页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:2:text | 第2页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:3:text | 第3页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:4:text | 第4页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |

完整原文已逐块保留：[查看所有原文和表格](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/逐块原文.md>)。原图保持在源文件中，不向正文数值表虚构图像读数。

![原文第3页](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/原文第3页.png>)

## 9 本份文件的可复核证据

| 证据 | 链接 |
|---|---|
| 原件 | [Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf](</Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/WellWellbore/15_9-F-11/15_9-F-11 B/Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf>) |
| 未清洗结构（全部块/单元格） | [未清洗原文结构.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/未清洗原文结构.json>) |
| 当前解析器原始返回（未经本报告补值） | [当前解析器完整输出.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/当前解析器完整输出.json>) |
| 现有清洗函数输出及全部问题 | [轨迹清洗结果.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/轨迹清洗结果.json>) |
| 逐项缺口 | [逐项缺口.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/逐项缺口.json>) |
| 运行时间及前后原件指纹 | [本次运行.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/本次运行.json>) |
| 基本信息/四级归属/文件版本专项核查 | [基本信息层级版本核查.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/11/基本信息层级版本核查.json>) |

## 10 自检范围和实现依据

已完成：用实际原件重跑当前读取器、单独读取未清洗结构、逐列核对前端白名单、列出完整业务输出和清洗记录、列明漏项/语义冲突、确认原件SHA-256未改变。未执行：上传、确认关联、发布、数据库写入、修改解析规则。上述未执行项不能从本报告推断为已通过。

当前接收关系依据：[解析入口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/source_documents.py>)；[业务表匹配](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/engineering_tables.py>)；[解析内容接口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceParsedDataController.java>)；[前端真实列定义](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/utils/appendixTables.js>)；[正式业务接收方法](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringTableService.java>)。
