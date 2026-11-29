# Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf 解析及系统匹配核查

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

## 10 自检范围和实现依据

已完成：用实际原件重跑当前读取器、单独读取未清洗结构、逐列核对前端白名单、列出完整业务输出和清洗记录、列明漏项/语义冲突、确认原件SHA-256未改变。未执行：上传、确认关联、发布、数据库写入、修改解析规则。上述未执行项不能从本报告推断为已通过。

当前接收关系依据：[解析入口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/source_documents.py>)；[业务表匹配](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/algorithm-server/app/adapters/engineering_tables.py>)；[解析内容接口](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceParsedDataController.java>)；[前端真实列定义](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-vue3/src/utils/appendixTables.js>)；[正式业务接收方法](</Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringTableService.java>)。
