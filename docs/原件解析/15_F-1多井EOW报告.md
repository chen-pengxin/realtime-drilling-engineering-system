# MUD_LOG_REPORT_15-9-F-1_15-9-F-1 A_15-9-F-1 B.pdf 解析及系统匹配核查

<!-- source-path: /Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/Well_logs_pr_WELL/15_9-F-1/14.DIV.REPORTS/MUD_LOG_REPORT_15-9-F-1_15-9-F-1 A_15-9-F-1 B.pdf -->
本次检查对象为 `realtime-drilling-engineering-system`。这里记录当前解析器真正返回的值及现有前后端接收关系；没有修改解析器、没有上传、没有确认发布、没有连接数据库。下文“已匹配”表示已有字段接收路径，不表示这份原件本次已经在系统页面或数据库中出现。

## 1 原件和本次结论

原件：[MUD_LOG_REPORT_15-9-F-1_15-9-F-1 A_15-9-F-1 B.pdf](</Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/Well_logs_pr_WELL/15_9-F-1/14.DIV.REPORTS/MUD_LOG_REPORT_15-9-F-1_15-9-F-1 A_15-9-F-1 B.pdf>)。

| 检查项 | 本次结果 |
|---|---|
| SHA-256 | 3702ac9c4ae9cb50cb43abe83498b55c03288cc64b1bc6f6cc518c3648db0dd1 |
| 文件字节数 | 6374129 |
| 真实格式 | pdf |
| 检查时间 | 2026-11-29T13:55:07.814350+08:00 |
| 解析器状态 | PARSED |
| 业务匹配结论 | 部分匹配，存在下列具体缺口 |
| 本次解析耗时（秒） | 11.004555 |
| 原文独立复核耗时（秒） | 12.322174 |
| 是否写入数据库 | 否 |
| 是否修改原件 | 否，前后SHA-256一致 |

### 1.1 本文件实际经过的方法

pdfplumber读取页面文字/字符位置；Compass报告再按版式识别表头和记录。另用PyMuPDF独立逐页读取原文，关键页已渲染截图。

读取之后，当前engineering_tables把基础、靶区、节点、详细点、实测和入靶分组；entity_basic另外产生实体资料候选；business_measurements按允许字段收集测量。核查工具随后直接调用现有clean_rows：校验MD/角度有限值与范围、按MD排序、区分重复和同深度冲突、标记狗腿度异常，不自行补值。

| 阶段统计字段 | 实测耗时（ms） |
|---|---|
| decode_and_structure_ms | 10884.584459 |
| trajectory_extract_ms | 107.676832995 |
| business_clean_and_identity_ms | 8.96975000796 |
| parse_total_ms | 11001.242625 |

| 结构核对项 | 数量 |
|---|---|
| 未清洗原文块 | 174 |
| 业务过滤后原文块 | 173 |
| 原始表格 | 11 |
| 原图/图表对象 | 0 |
| 轨迹提取对象 | 0 |

解析状态 `PARSED` 只说明读取流程没有抛出异常，不能据此认定所有业务字段完整或匹配正确。未提供、未解析、已解析未匹配、主动排除在本报告中分别列出。

### 1.2 当前最需要核对的内容

| 序号 | 类别 | 具体问题 |
|---|---|---|
| 1 | 原文有但未解析为业务轨迹 | 多井报告中的测斜表全部未形成轨迹 |
| 2 | 原文有但未解析为误差数据 | 原文误差传播表没有进入不确定性数据 |
| 3 | 已解析但层级含混 | 多井标题没有拆为独立井眼 |

## 2 工程身份与版本如何对应系统

| 原始结构字段 | 中文含义 | 当前值 | 如何处理 |
|---|---|---|---|
| source_project | 源工程项目 | S L E IP NE R 1 5 | 保留源身份；确认工程层级后才能建立正式关系 |
| block_code | 源区块编码 | 15/9 | 保留源身份；确认工程层级后才能建立正式关系 |
| block | 区块名称 | 空值 | 空值须结合原文确认，不能猜值 |
| site | 井场 | V olve F | 保留源身份；确认工程层级后才能建立正式关系 |
| field | 井场字段 | 空值 | 空值须结合原文确认，不能猜值 |
| well | 井 | 15/9-F-1, F-1 A, F-1 B | 保留源身份；确认工程层级后才能建立正式关系 |
| wellbore | 井眼 |  | 空值须结合原文确认，不能猜值 |
| well_group | 井组 | 空值 | 空值须结合原文确认，不能猜值 |
| parent_wellbore | 来源父井眼/起算说明 |  | 空值须结合原文确认，不能猜值 |
| outcome_name | 方案名称 | 15/9-F-1 1 | 保留源身份；确认工程层级后才能建立正式关系 |
| series_name | 方案系列 | 15/9-F-1 1 | 保留源身份；确认工程层级后才能建立正式关系 |
| business_revision | 源业务修订号 |  | 空值须结合原文确认，不能猜值 |
| phase | 源方案阶段 | ACTUAL | 保留源身份；确认工程层级后才能建立正式关系 |
| trajectory_kind | 轨迹类别 | ACTUAL | 保留源身份；确认工程层级后才能建立正式关系 |
| usage_state | 解析器内部资料标签 | HISTORICAL | 保留源身份；确认工程层级后才能建立正式关系 |
| multi_well | 是否多井 | 是 | 保留源身份；确认工程层级后才能建立正式关系 |

### 2.1 其他工程身份原始输出

| 字段 | 中文含义 | 当前解析值 |
|---|---|---|
| directory_well | directory_well |  |
| directory_wellbore | directory_wellbore |  |
| document_role | document_role | TRAJECTORY_REPORT |
| entity_kind | entity_kind | WELL |
| kickoff_depth_raw | kickoff_depth_raw |  |
| survey_date | 测斜日期 | 空值 |
| extraction_date | extraction_date | 空值 |
| conflicts | conflicts | [] |
| source_namespace | source_namespace | {"FIELD":"Volve","COMPANY":"Norway Local Co-ordinate Reference: Site Volve F"} |
| source_well_heading | source_well_heading | 15/9-F-1, F-1 A, F-1 B |

### 2.2 参考参数与其他标量元数据

下表列出读取器额外返回的全部标量。它们不一定进入engineering_tables.basic；其中company是源文档Company，不自动当作系统施工单位。原报告Version也不等于本系统自动生成的文件版次。下游参数是否实际应用仍需在确认/发布流程验证。

| 字段 | 中文含义 | 实际解析值 |
|---|---|---|
| company | 源公司名称 | Norway |
| project | 源工程项目 | SLEIPNER |
| well_name | well_name | F-1 |
| wellbore_name | wellbore_name | F-1 |
| design_name | 源方案名 | F-1 |
| site_name | 源井场名 | Volve F |
| north_reference_text | north_reference_text | Grid |
| coordinate_datum_name | 大地基准名称 | European 1950 - Mean Using Well Reference Point |
| projection_zone | 投影分带 | Zone 31N (0 E to 6 E) Using geodetic scale factor |
| depth_datum | 深度基准 | Rotary Table @ 54,90m (Rotary Table) |
| report_version | report_version | 1.0 |
| phase | phase | ACTUAL |
| survey_program_date | 测斜工具表日期 | 17.09.2013 |
| north_reference | 指北方向 | GRID_NORTH |
| crs | crs | EPSG:23031 |
| latitude | 纬度 | 58.4413888889 |
| longitude | 经度 | 1.88722222222 |
| meridian_convergence | 子午线收敛角（°） | -0 |
| well | 井 | 15/9-F-1, F-1 A, F-1 B |
| site | 井场 | V olve F |
| multi_well | multi_well | 是 |

版本与入库顺序：选定文件 → 当前解析器输出 → 逐文件确认层级/用途/修订信息和解析正确 → 确定井眼及所选提取表 → 校验清洗和参考系 → 建立或复用数据版本 → 更新对应设计/实钻当前指针。表结构存在、能够保存JSON、能够读取原文，都不等于上述确认事务已完成。

## 3 已解析的基础字段及对应位置

当前 `engineering_tables.basic` 共5个字段。定位列是同值原文候选；没有直接来源证据的项明确注明，不能用同值碰巧出现代替来源关联。

| 字段 | 中文含义 | 实际解析值 | 同值原文定位 | 前端去向 |
|---|---|---|---|---|
| well | 井 | 15/9-F-1, F-1 A, F-1 B | pdf:page:4:text：Well Name: 15/9-F-1, F-1 A, F-1 B | 解析内容查看可显示；专用基础表无此列 |
| coordinate_system | 大地坐标系 | EPSG:23031 | 读取器保留的参数证据：Geo Datum \| European 1950 - Mean Using Well Reference Point; Map Zone \| Zone 31N (0 E to 6 E) Using geodetic scale factor | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| north_reference | 指北方向 | GRID_NORTH | 读取器保留的参数证据：North Reference \| Grid | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| depth_datum | 深度基准 | Rotary Table @ 54,90m (Rotary Table) | 当前结果没有足够来源标记反向确定唯一单元格；见完整原文，不用别的井/同值单元格冒充来源。 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |
| meridian_convergence | 子午线收敛角（°） | -0 | 读取器保留的参数证据：Grid Convergence \| -0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 基础数据；文件导入行 → 解析内容查看 → 基础数据 |

### 3.1 实体基础资料的另一条接收路径

井眼基础数据和区块/井场/井的实体基础资料不是同一份对象。后者实际读取 `metadata.entity_basic.values`。不能只看到井眼basic字段就说实体基础资料已更新。

本文件 `entity_basic.values` 为空：没有输出可直接交给实体基础资料更新方法的数据。工程身份确认仍可关联层级，但不能据此声称施工单位等实体字段已更新。

## 4 已解析的业务表和全部记录

| 数据组 | 记录数 | 对应前端位置 | 确认后接收位置（本次未执行） |
|---|---|---|---|
| 靶区数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 靶区数据 | 确认后 importTargets → drilling_target.geometry_json；必须具有 name。 |
| 设计轨道节点数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道节点数据 | 确认后保存至轨迹版本 reference_json.design_nodes，与设计详细点共用业务版本。 |
| 设计轨道详细数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 设计轨道详细数据 | 确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。 |
| 实际轨迹测斜数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 实际轨迹测斜数据 | 确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。 |
| 实钻轨迹入靶数据 | 0 | 工程项目管理 → 区块 → 井场 → 井 → 井眼 → 实钻轨迹入靶数据 | importActualTargets → drilling_trajectory_target_point（井眼和实钻版本必须已确定）。 |

### 4.1 靶区数据

当前组为0；不能据此断言163页原件无相关内容。已确认的原文漏项列在第7节，未确认内容保留原文待核查。

本次输出为0条。

### 4.2 设计轨道节点数据

当前组为0；不能据此断言163页原件无相关内容。已确认的原文漏项列在第7节，未确认内容保留原文待核查。

本次输出为0条。

### 4.3 设计轨道详细数据

当前组为0；不能据此断言163页原件无相关内容。已确认的原文漏项列在第7节，未确认内容保留原文待核查。

本次输出为0条。

### 4.4 实际轨迹测斜数据

原文有多井测斜/坐标表和误差表，但当前没有形成对应业务轨迹；属于漏解析，见第7节和第150页截图。

本次输出为0条。

### 4.5 实钻轨迹入靶数据

当前组为0；不能据此断言163页原件无相关内容。已确认的原文漏项列在第7节，未确认内容保留原文待核查。

本次输出为0条。

## 5 轨迹列如何解析和清洗

本文件没有形成轨迹提取表。原因须按第7节逐项判断；0条不自动意味着原文没有轨迹。

## 6 其他已解析但需要区分用途的数据

### 报告信息 `compass:base:header`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Company | Norway | 107 |
| 2 | Local Co-ordinate Reference | Site Volve F | 107 |
| 3 | Project | SLEIPNER | 107 |
| 4 | TVD Reference | Rotary Table @ 54,90m (Rotary Table) | 107 |
| 5 | Site | Volve F | 107 |
| 6 | MD Reference | Rotary Table @ 54,90m (Rotary Table) | 107 |
| 7 | Well | F-1 | 107 |
| 8 | North Reference | Grid | 107 |
| 9 | Wellbore | F-1 | 107 |
| 10 | Survey Calculation Method | Minimum Curvature | 107 |
| 11 | Design | F-1 | 107 |
| 12 | Database | Production EDM P246N | 107 |

### 坐标体系 `compass:base:project`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Map System | Universal Transverse Mercator | 107 |
| 2 | System Datum | Mean Sea Level | 107 |
| 3 | Geo Datum | European 1950 - Mean Using Well Reference Point | 107 |
| 4 | Map Zone | Zone 31N (0 E to 6 E) Using geodetic scale factor | 107 |

### 井场信息 `compass:base:site`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Site Position |  | 107 |
| 2 | Northing | 6 478 563,53 m | 107 |
| 3 | Latitude | 58° 26' 29,807 N | 107 |
| 4 | From | Map | 107 |
| 5 | Easting | 435 050,02 m | 107 |
| 6 | Longitude | 1° 53' 14,929 E | 107 |
| 7 | Position Uncertainty | 0,00 m | 107 |
| 8 | Slot Radius | 13,200 in | 107 |
| 9 | Grid Convergence | -0,95 ° | 107 |

### 井信息 `compass:base:well`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Northing | 6 478 566,69 m | 107 |
| 2 | Latitude | 58° 26' 29,907 N | 107 |
| 3 | Easting | 435 046,49 m | 107 |
| 4 | Longitude | 1° 53' 14,707 E | 107 |
| 5 | Wellhead Depth | 91,00 m | 107 |
| 6 | Water Depth | 91,00 m | 107 |

### 方案信息 `compass:base:design`

此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。

| 序号 | 名称 `name` | value `value` | 原件页 `source_page` |
|---|---|---|---|
| 1 | Audit Notes |  | 107 |
| 2 | Version | 1.0 | 107 |
| 3 | Phase | ACTUAL | 107 |
| 4 | Tie On Depth | 145,90 | 107 |

### 随钻/工程测量数据

本次读取器另输出0条business_measurements，问题0项。这些记录可能含已有轨迹/二维曲线的重复投影，条数不等于新的实钻测点数；不是仅因存在MD/TVD就声称有真正MWD传感器通道。

## 7 原文未解析和已解析未匹配的逐项缺口

以下“后续应处理”仅描述修复方向，没有冒充当前已实现。字段空白但原文没给明确值的情况单列，不计作已发现的漏解析。

### 7.1 多井报告中的测斜表全部未形成轨迹

| 核对项 | 结论 |
|---|---|
| 类别 | 原文有但未解析为业务轨迹 |
| 原文位置和内容 | PDF第107–115、123–131、139–151页包含多井测斜/坐标表；第150页首点198,50/0,00/0,00/198,50，绝对北坐标6 478 566,69，东坐标435 046,49 |
| 当前输出 | trajectories=[]；survey=[]；business_measurements.records=[] |
| 系统应对应位置 | 各井眼 → 实际轨迹测斜数据 |
| 原因或边界 | 同一PDF拼接多个报告，且采用小数逗号、空格千位分组；当前Compass单报告识别未产生这些业务表。不能把PARSED等同已导入测斜数据。 |
| 后续应处理 | 按报告/井眼边界拆分，按原文区域设置读取小数，再匹配逐测点列；每个分支分别人工确认。 |

### 7.2 原文误差传播表没有进入不确定性数据

| 核对项 | 结论 |
|---|---|
| 类别 | 原文有但未解析为误差数据 |
| 原文位置和内容 | PDF第146–149页；第146页明确Output errors are at: 2.45 sigma，并列Highside Error/Bias、Lateral Error/Bias、Vertical Error/Bias、Semi-major/Semi-minor Error、Tool |
| 当前输出 | 只保留逐页原文，未形成来源协方差或不确定性记录 |
| 系统应对应位置 | 轨迹误差参数/误差椭球来源数据 |
| 原因或边界 | 既未解析多级误差表头，也未绑定每个MD的工具和误差值；原文2.45sigma尚未进入业务参数，不能将半轴直接当协方差。 |
| 后续应处理 | 按原文2.45sigma及轴方向识别表头、偏差与误差，再做有依据的转换；不虚构协方差。 |

### 7.3 多井标题没有拆为独立井眼

| 核对项 | 结论 |
|---|---|
| 类别 | 已解析但层级含混 |
| 原文位置和内容 | 封面/正文同时涉及15/9-F-1、F-1 A、F-1 B；第150页明确Well=F-1，Wellbore=F-1 B |
| 当前输出 | engineering.well=15/9-F-1, F-1 A, F-1 B；wellbore为空；site=V olve F |
| 系统应对应位置 | 区块/井场/井/井眼关系 |
| 原因或边界 | 多个身份被拼在一个字段，且V olve F带异常空格。 |
| 后续应处理 | 按章节拆分子数据集；不要把拼接字符串或方案名建成井/井眼。 |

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
| compass:magnetics | 磁场参数 / Magnetics | TABLE/MAGNETICS | 2 | 来源段已提取；专用业务映射见缺口表 |
| compass:vertical_section | 垂直剖面基准 / Vertical Section | TABLE/VERTICAL_SECTION | 2 | 来源段已提取；专用业务映射见缺口表 |
| compass:tools | 测斜工具分段 / Survey Program | TABLE/TOOL_PROGRAM | 2 | 仅表头/原表，未形成工具分段records |
| compass:survey | 实钻测斜数据 / Survey | TABLE/SURVEY_STATIONS | 2 | 原表已抽取；未证明整表已经匹配到业务表 |
| compass:casing | 套管点 / Casing Points | TABLE/CASING | 2 | 业务范围明确排除：套管；不计为解析失败 |
| pdf:page:1:text | 第1页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:2:text | 第2页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:3:text | 第3页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:4:text | 第4页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:5:text | 第5页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:6:text | 第6页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:7:text | 第7页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:8:text | 第8页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:9:text | 第9页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:10:text | 第10页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:11:text | 第11页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:12:text | 第12页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:13:text | 第13页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:14:text | 第14页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:15:text | 第15页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:16:text | 第16页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:17:text | 第17页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:18:text | 第18页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:19:text | 第19页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:20:text | 第20页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:21:text | 第21页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:22:text | 第22页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:23:text | 第23页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:24:text | 第24页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:25:text | 第25页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:26:text | 第26页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:27:text | 第27页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:28:text | 第28页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:29:text | 第29页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:30:text | 第30页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:31:text | 第31页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:32:text | 第32页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:33:text | 第33页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:34:text | 第34页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:35:text | 第35页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:36:text | 第36页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:37:text | 第37页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:38:text | 第38页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:39:text | 第39页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:40:text | 第40页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:41:text | 第41页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:42:text | 第42页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:43:text | 第43页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:44:text | 第44页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:45:text | 第45页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:46:text | 第46页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:47:text | 第47页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:48:text | 第48页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:49:text | 第49页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:50:text | 第50页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:51:text | 第51页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:52:text | 第52页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:53:text | 第53页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:54:text | 第54页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:55:text | 第55页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:56:text | 第56页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:57:text | 第57页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:58:text | 第58页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:59:text | 第59页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:60:text | 第60页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:61:text | 第61页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:62:text | 第62页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:63:text | 第63页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:64:text | 第64页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:65:text | 第65页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:66:text | 第66页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:67:text | 第67页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:68:text | 第68页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:69:text | 第69页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:70:text | 第70页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:71:text | 第71页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:72:text | 第72页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:73:text | 第73页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:74:text | 第74页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:75:text | 第75页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:76:text | 第76页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:77:text | 第77页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:78:text | 第78页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:79:text | 第79页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:80:text | 第80页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:81:text | 第81页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:82:text | 第82页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:83:text | 第83页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:84:text | 第84页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:85:text | 第85页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:86:text | 第86页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:87:text | 第87页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:88:text | 第88页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:89:text | 第89页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:90:text | 第90页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:91:text | 第91页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:92:text | 第92页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:93:text | 第93页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:94:text | 第94页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:95:text | 第95页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:96:text | 第96页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:97:text | 第97页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:98:text | 第98页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:99:text | 第99页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:100:text | 第100页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:101:text | 第101页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:102:text | 第102页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:103:text | 第103页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:104:text | 第104页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:105:text | 第105页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:106:text | 第106页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:107:text | 第107页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:108:text | 第108页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:109:text | 第109页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:110:text | 第110页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:111:text | 第111页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:112:text | 第112页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:113:text | 第113页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:114:text | 第114页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:115:text | 第115页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:116:text | 第116页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:117:text | 第117页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:118:text | 第118页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:119:text | 第119页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:120:text | 第120页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:121:text | 第121页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:122:text | 第122页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:123:text | 第123页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:124:text | 第124页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:125:text | 第125页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:126:text | 第126页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:127:text | 第127页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:128:text | 第128页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:129:text | 第129页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:130:text | 第130页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:131:text | 第131页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:132:text | 第132页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:133:text | 第133页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:134:text | 第134页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:135:text | 第135页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:136:text | 第136页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:137:text | 第137页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:138:text | 第138页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:139:text | 第139页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:140:text | 第140页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:141:text | 第141页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:142:text | 第142页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:143:text | 第143页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:144:text | 第144页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:145:text | 第145页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:146:text | 第146页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:147:text | 第147页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:148:text | 第148页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:149:text | 第149页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:150:text | 第150页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:151:text | 第151页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:152:text | 第152页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:153:text | 第153页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:154:text | 第154页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:155:text | 第155页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:156:text | 第156页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:157:text | 第157页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:158:text | 第158页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:159:text | 第159页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:160:text | 第160页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:161:text | 第161页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:162:text | 第162页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |
| pdf:page:163:text | 第163页原文 | TEXT/TEXT | 0 | 正文已抽取；不等于其中每个业务字段均已解析 |

完整原文已逐块保留：[查看所有原文和表格](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/逐块原文.md>)。原图保持在源文件中，不向正文数值表虚构图像读数。

![原文第107页](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/原文第107页.png>)

![原文第146页](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/原文第146页.png>)

![原文第150页](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/原文第150页.png>)

## 9 本份文件的可复核证据

| 证据 | 链接 |
|---|---|
| 原件 | [MUD_LOG_REPORT_15-9-F-1_15-9-F-1 A_15-9-F-1 B.pdf](</Users/ermoon/study/bupt/项目/石油数据/提供资料/Volve/Well_logs_pr_WELL/15_9-F-1/14.DIV.REPORTS/MUD_LOG_REPORT_15-9-F-1_15-9-F-1 A_15-9-F-1 B.pdf>) |
| 未清洗结构（全部块/单元格） | [未清洗原文结构.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/未清洗原文结构.json>) |
| 当前解析器原始返回（未经本报告补值） | [当前解析器完整输出.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/当前解析器完整输出.json>) |
| 现有清洗函数输出及全部问题 | [轨迹清洗结果.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/轨迹清洗结果.json>) |
| 逐项缺口 | [逐项缺口.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/逐项缺口.json>) |
| 运行时间及前后原件指纹 | [本次运行.json](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/docs/原件解析/逐文件核查证据/15/本次运行.json>) |

## 10 自检范围和实现依据

已完成：用实际原件重跑当前读取器、单独读取未清洗结构、逐列核对前端白名单、列出完整业务输出和清洗记录、列明漏项/语义冲突、确认原件SHA-256未改变。未执行：上传、确认关联、发布、数据库写入、修改解析规则。上述未执行项不能从本报告推断为已通过。

当前接收关系依据：[解析入口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/source_documents.py>)；[业务表匹配](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/engineering_tables.py>)；[解析内容接口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceParsedDataController.java>)；[前端真实列定义](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/utils/appendixTables.js>)；[正式业务接收方法](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringTableService.java>)。
