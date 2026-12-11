本指南采用“操作编号→本步接口与取证→结果编号”连续卡片；先完成当前卡片，再进入下一编号。WPS报告的图表标题沿用相同编号。共用Network详细操作见[AC01准备部分](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)。

# PL01 五类场景的页面规划操作

## ① 测试数据

- 统一使用AC01建好的W000主井眼、MD2000基线、原始设计和W001～W050全部邻井。50例首次提交应安排在AC11及IO模块推进主井实测之前；其他规划章节复用这50份结果，不重导井网、不重新求解代替首次结果。
- `test_data/planning/cases50.csv`固定50行，BUILD增斜、DROP降斜、TURN扭方位、HOLD稳斜微调、OBSTACLE绕障各10例。起点相同：MD2000、井斜60°、方位3°，N/E/TVD在每行给出，与`test_data/reference/W000_positions.csv`末点一致。
- BUILD终端井斜70～74.5°；DROP为50～45.5°；TURN终端方位13～17.5°；HOLD终端井斜60.10～60.19°；OBSTACLE目标连线经过W001垂直障碍井的水平位置。各例具体靶点、终端姿态及约束均在CSV，不要求操作者另行构造坐标。
- 共用约束：直线—圆弧交替、5段、各段3～600 m、狗腿≤6°/30m、井斜/方位变化率绝对值≤6°/30m、SF≥1.5、中心距≥5 m、点靶容差0.5 m。绕障靶点是输入，不是预存可行答案。

## ② 测试环境

- `realtime-drilling-engineering-system`验收实例、Chromium可见页面：完成正式提交、保存、历史查询与导出，不直接调用算法模块。
- WPS表格：打开50例输入与共用`test_data/results/验收记录.xlsx`；Network及Performance记录本次请求、计时与错误。
- AC01相同恒定协方差、k1、长半轴及三项扫描配置。运行配置从“工程参数管理→系统运行配置”回读并记录，不修改隐藏环境参数。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="pl01-1"></a>
### PL01-1　未建本次工程时只执行AC01一次

**操作。** 未建本次工程时只执行AC01一次。进入“任务中心→轨迹再规划”，井眼选W000主井眼，核对实钻版本为MD2000基线、原始设计至MD2600。展开“规划起点”，选“最新测点（正钻井）”，确认起点坐标、井斜、方位与CSV相同；不选择井口起算代替当前钻进再规划。

**页面/位置：** `/drilling/basic/catalog`；`/drilling/tasks/replanning`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码

**本步结果：** [PL01-R1](#pl01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-1_ui.png`；涉及Network的同一请求另存`PL01-1_headers.png`、`PL01-1_payload.png`、`PL01-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl01-n2"></a>
**PL01-N2 Network查找：历史保存/刷新后的结果。**

- 在哪个动作后筛什么：打开历史，过滤`method:GET /registry/wellbores/B/task-history/REPLANNING`；先列表再点本P详情，路径末尾REPLANNING%3AP或REPLANNING:P。
- 如何认定本次请求：列表rows按record_key=REPLANNING:P及created_at匹配首次；详情Headers必须同B、P。
- 响应从哪层找、保存什么：列表根rows/total；详情根`summary/record/snapshot/segments/collisionDesign`，规划输出在JSON字符串`record.result_json`，输入/配置在`snapshot.input_json/config_snapshot_json`。新增保存history_detail.json，不用包装层的根status当规划status。

<a id="pl01-2"></a>
### PL01-2　在WPS表格打开cases50.csv

**操作。** 在WPS表格打开cases50.csv，以case_id升序执行。每行开始前在PL01表登记用例编号、输入行、实钻/设计版本、邻井版本及“首次提交”标志，实际结果留空。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL01-R1](#pl01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-2_ui.png`；涉及Network的同一请求另存`PL01-2_headers.png`、`PL01-2_payload.png`、`PL01-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl01-3"></a>
### PL01-3　BUILD、DROP、TURN、HOLD选择页面“再规划

**操作。** BUILD、DROP、TURN、HOLD选择页面“再规划场景→偏离”，OBSTACLE选“防碰”。这两个是系统运行原因；五类验收场景由目标与生成轨迹的增斜、降斜、扭方位、微调及绕障行为判定，不要求页面存在五个同名下拉选项。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码

**本步结果：** [PL01-R1](#pl01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-3_ui.png`；涉及Network的同一请求另存`PL01-3_headers.png`、`PL01-3_payload.png`、`PL01-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL01-N1](#pl01-n1)、[PL01-N2](#pl01-n2)、[PL01-N3](#pl01-n3)、[PL01-N4](#pl01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl01-4"></a>
### PL01-4　展开“算法配置”

**操作。** 展开“算法配置”：求解器全部并行、轨迹段组合直线起始交替、轨迹段数5、圆弧段计算模型最小曲率平面圆弧、最大迭代500。到“工程参数管理→轨迹再规划”分别核对偏离/防碰场景最长等待时间和全部求解参数，记录当前值；等待上限即使30 s也不放宽PL02的10 s要求。

**页面/位置：** `/drilling/basic/config`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）

**本步结果：** [PL01-R1](#pl01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-4_ui.png`；涉及Network的同一请求另存`PL01-4_headers.png`、`PL01-4_payload.png`、`PL01-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL01-N1](#pl01-n1)、[PL01-N2](#pl01-n2)、[PL01-N3](#pl01-n3)、[PL01-N4](#pl01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl01-5"></a>
### PL01-5　“目标点约束”输入本行target_north/east

**操作。** “目标点约束”输入本行target_north/east/tvd，目标容差0.5 m，勾选约束终端井斜角与方位角，填写本行终端姿态。“其他工程约束”选择全局段约束，段长3～600 m，狗腿上限6；启用最大井斜角及方位角变化率，各6°/30m。“滑动/复合钻进”固定K滑动10、K复合1°/30m，并在记录中保留。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码

**本步结果：** [PL01-R1](#pl01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-5_ui.png`；涉及Network的同一请求另存`PL01-5_headers.png`、`PL01-5_payload.png`、`PL01-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL01-N1](#pl01-n1)、[PL01-N2](#pl01-n2)、[PL01-N3](#pl01-n3)、[PL01-N4](#pl01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl01-6"></a>
### PL01-6　“防碰约束”选三项扫描、场景SF下限1.5、最小中心距5

**操作。** “防碰约束”选三项扫描、场景SF下限1.5、最小中心距5 m，选择W001～W050并保存邻井关系及任务配置。核对50口井实际入请求，不以“全部已选”文字代替ID对账。绕障用例同时检查起点—靶点直达路径与W001障碍关系，记录原路径需要避让的依据。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision

**本步结果：** [PL01-R1](#pl01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-6_ui.png`；涉及Network的同一请求另存`PL01-6_headers.png`、`PL01-6_payload.png`、`PL01-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL01-N1](#pl01-n1)、[PL01-N2](#pl01-n2)、[PL01-N3](#pl01-n3)、[PL01-N4](#pl01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl01-7"></a>
### PL01-7　在Network开启保留日志

**操作。** 在Network开启保留日志，在Performance开始记录后，只点一次“生成规划方案”。等待作业进入终态，记录排队、运行、成功、失败、超时、无可行解及全部错误。内部多算法并行属于一次提交；不手动重试覆盖本例首次结果。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** POST /api/algorithm/trajectory-plan/solve；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING

**本步结果：** [PL01-R1](#pl01-r1)、[PL01-R3](#pl01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-7_ui.png`；涉及Network的同一请求另存`PL01-7_headers.png`、`PL01-7_payload.png`、`PL01-7_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl01-n1"></a>
**PL01-N1 Network查找：首次规划输入与终态。**

- 在哪个动作后筛什么：生成前清空，过滤`method:POST /trajectory-plan/solve`，路径POST `/api/algorithm/trajectory-plan/solve`。不要选同页面自动发出的`/trajectory-plan/assess`（场景评估）。
- 如何认定本次请求：Payload核对G、current_survey_version_id、start_md=2000、target坐标、solver、obstacle_versions[].survey_version_id、native_options/segment_bounds。case_id是本地用例编号，系统不一定发送，须按首次动作时间+输入靶点关联。
- 响应从哪层找、保存什么：根`plan_id/status/feasible_solution/solver_converged/stop_reason/trajectory/segments/target_error/constraint_violations/constraint_audit/solver_metadata/timing/collision_evaluation`。保存实际Payload为input.json，整份POST响应为result.json及requests.har；手动solve为长HTTP请求直接返回结果，不找不存在的提交/轮询job接口。

<a id="pl01-8"></a>
### PL01-8　有结果时点左侧“结果方案”

**操作。** 有结果时点左侧“结果方案”，记录状态、终端误差、最小SF/中心距、实际算法、耗时和约束审计；展开各段参数，切“轨道表”和“防碰设计”。用顶部“保存”保存当前任务，点“历史”确认存在并在刷新后可重新打开。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码；PUT /api/drilling/well-groups/{G}/registry/workspace/replanning；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING

**本步结果：** [PL01-R1](#pl01-r1)、[PL01-R3](#pl01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-8_ui.png`；涉及Network的同一请求另存`PL01-8_headers.png`、`PL01-8_payload.png`、`PL01-8_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL01-N1](#pl01-n1)、[PL01-N2](#pl01-n2)、[PL01-N3](#pl01-n3)、[PL01-N4](#pl01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl01-9"></a>
### PL01-9　用“导出→轨道表CSV”“轨道WITSML”“工程设计报

**操作。** 用“导出→轨道表CSV”“轨道WITSML”“工程设计报告Excel”保存本例文件至`test_data/results/PL/PL01/用例编号/`。失败例也保存响应、停止原因及历史状态，不创建伪轨道文件。完成前一例后再填下一行目标，不替换实钻基线、不导入新原始数据。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** POST /api/algorithm/survey/export（CSV/WITSML）；POST /api/algorithm/report/export（XLSX/PDF）

**本步结果：** [PL01-R2](#pl01-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-9_ui.png`；涉及Network的同一请求另存`PL01-9_headers.png`、`PL01-9_payload.png`、`PL01-9_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl01-n4"></a>
**PL01-N4 Network查找：导出对应本方案。**

- 在哪个动作后筛什么：选All，CSV/WITSML筛POST `/api/algorithm/survey/export`，工程报告筛POST `/api/algorithm/report/export`。
- 如何认定本次请求：Payload stations与本例trajectory首末一致，format对应；有历史选择时以选中P为准。
- 响应从哪层找、保存什么：响应为二进制/文件，Headers+实际下载文件；没有独立文件GET不代表失败，浏览器blob下载可能只显示前一POST。

<a id="pl01-10"></a>
### PL01-10　在第一份尚未结束的作业上检查同井眼重复提交

**操作。** 在第一份尚未结束的作业上检查同井眼重复提交：排队与运行期间按钮禁用；刷新或从告警“去处理”进入也应阻止。原作业终态后允许再提交下一例。另一个本次独立测试井眼可以提交，不能被W000的锁阻塞；此项附加作业单列，不计入50例首轮统计。

**页面/位置：** `/drilling/realtime?tab=alerts → /drilling/tasks/replanning`

**对应接口：** GET /api/drilling/centers/alerts/processing?wellGroupId={G}&wellboreId={B}；排队运行阻止生成时无新增solve请求

**本步结果：** [PL01-R4](#pl01-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-10_ui.png`；涉及Network的同一请求另存`PL01-10_headers.png`、`PL01-10_payload.png`、`PL01-10_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl01-n3"></a>
**PL01-N3 Network查找：自动场景/禁止重复。**

- 在哪个动作后筛什么：自动入口筛GET `/alerts/processing`；同井排队运行时读取processing状态，已阻止的按钮可能不产生solve请求。
- 如何认定本次请求：Query G/B/A；processing_record_key对应P，job_id是自动作业号，不是plan_id。异井动作B不同。
- 响应从哪层找、保存什么：根scene_audit、job_status、can_generate、processing_state；保存automatic_scene.json即该实际响应。按钮禁用/点击无新solve用录屏/截图证实，不为抓包绕过禁用或重发POST。

<a id="pl01-11"></a>
### PL01-11　自动触发入口使用AC12已有事件

**操作。** 自动触发入口使用AC12已有事件，核对该事件的场景结果、条件值和关联任务直接复用；等待阶段不能重新进行无必要的场景识别。人工五类规划与自动触发验证分别记录，不能把手动选原因当自动识别通过。

**页面/位置：** `/drilling/realtime?tab=alerts → /drilling/tasks/replanning`

**对应接口：** GET /api/drilling/centers/alerts/processing?wellGroupId={G}&wellboreId={B}；排队运行阻止生成时无新增solve请求

**本步结果：** [PL01-R4](#pl01-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-11_ui.png`；涉及Network的同一请求另存`PL01-11_headers.png`、`PL01-11_payload.png`、`PL01-11_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL01-N1](#pl01-n1)、[PL01-N2](#pl01-n2)、[PL01-N3](#pl01-n3)、[PL01-N4](#pl01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="pl01-r1"></a>
### PL01-R1　50例首次提交明细与汇总

**对应操作：** [PL01-1](#pl01-1)、[PL01-2](#pl01-2)、[PL01-3](#pl01-3)、[PL01-4](#pl01-4)、[PL01-5](#pl01-5)、[PL01-6](#pl01-6)、[PL01-7](#pl01-7)、[PL01-8](#pl01-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，PL01主表及PL01用例表

**字段/画面说明：** case_id、五类标签、起点/设计版本、目标N/E/TVD(m)/终端I/A(°)、邻井版本、约束及配置、作业ID、首次提交UTC、终态、可行标记、停止原因、刷新后历史可读；首次标记区分附加作业

**取得方法：** 提交前从cases50.csv与页面回读登记输入；结束后从结果和历史页填实际状态/ID，不把“成功HTTP”填为规划成功；汇总50例状态计数及每类10例覆盖数。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL01-R1，对应操作PL01-1、PL01-2、PL01-3、PL01-4、PL01-5、PL01-6、PL01-7、PL01-8”。

<a id="pl01-r2"></a>
### PL01-R2　每例系统导出文件

**对应操作：** [PL01-9](#pl01-9)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/trajectory.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/trajectory.witsml`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/design.xlsx`

**字段/画面说明：** CSV/WITSML含MD/I/A及坐标、单位/北向；Excel为该任务工程设计报告及实际段参数/约束；缺字段另记

**取得方法：** 结果页依次点“导出→轨道表CSV/轨道WITSML/工程设计报告Excel”，移入本例目录。其余49例将BUILD-01替换为cases50.csv实际case_id，例如DROP-01；不按中文显示名猜ID。失败例不生成轨道文件。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL01-R2，对应操作PL01-9”。

<a id="pl01-r3"></a>
### PL01-R3　输入/结果响应、请求及历史截图

**对应操作：** [PL01-7](#pl01-7)、[PL01-8](#pl01-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/input.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/result.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/requests.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/trace.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/history.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/history_detail.json`

**字段/画面说明：** input为实际提交请求体；result为终态响应含失败原因；HAR保留作业状态变化；trace为提交至可见；历史截图含ID/时间/版本

**取得方法：** 按③精确选POST trajectory-plan/solve，复制原始Payload保存input，完整POST返回保存result；翻历史刷新后截图，保存脱敏HAR；Performance停止后保存性能分析为trace。每例更换目录，不覆盖首次结果。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL01-R3，对应操作PL01-7、PL01-8”。

<a id="pl01-r4"></a>
### PL01-R4　防重复及自动场景复用截图

**对应操作：** [PL01-10](#pl01-10)、[PL01-11](#pl01-11)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/queued_blocked.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/running_blocked.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/finished_allowed.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/other_well_allowed.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/automatic_scene.json`

**字段/画面说明：** 同井排队/运行禁止、终态允许、异井可提交；自动场景响应关联触发事件和任务

**取得方法：** 第10步逐状态截图；第11步从自动任务输入/场景响应复制JSON，引用AC12对应事件。附加作业写PL01附加检查表，不并入50例。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/PL01-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL01-R4，对应操作PL01-10、PL01-11”。

## ⑤ 结果分析
- 五类各10例均由页面实际提交并取得终态，才算覆盖完成。增/降斜、扭方位及微调按终端实际姿态核对；绕障须存在真实W001障碍且生成轨迹满足防碰约束，不能只看“防碰”标签。
- 输入错位、未保存、未走业务接口、只得到内部算法输出或缺某类样本均不能判覆盖通过。
- 排队或运行的同井眼不能再提交，终态后可提交、不同井眼独立处理；通知状态和处理状态按AC12分离核对。

# PL02 单次规划10秒时效

## ① 测试数据

- 复用PL01全部50例的同一次首次提交、相同版本、全部邻井和工程约束，不额外导入性能数据。
- 第1例标记冷启动，其余记录当时进程、其他作业及资源负载。失败与超时保留，不从统计中剔除。

## ② 测试环境

- ChromiumNetwork/Performance：记录点击至页面结果、HTTP请求与排队信息。
- 系统结果中的算法执行耗时、网关总耗时及任务时间；WPS表格计算各层时差、最大值与P95。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="pl02-1"></a>
### PL02-1　PL01每例提交前记下最长等待时间、数值并发进程数、求解

**操作。** PL01每例提交前记下最长等待时间、数值并发进程数、求解器和约束配置版本。数值进程限制从前端系统运行配置取得，不依据名称“全部并行”推定无限并发。

**页面/位置：** `当前业务页面→开发者工具Network/Performance`

**对应接口：** 不额外发送请求；筛选本章定位表中的既有请求，截图/保存HAR或性能记录

**本步结果：** [PL02-R1](#pl02-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/PL02-1_ui.png`；涉及Network的同一请求另存`PL02-1_headers.png`、`PL02-1_payload.png`、`PL02-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl02-n1"></a>
**PL02-N1 Network查找：同例计时字段。**

- 在哪个动作后筛什么：不再生成规划，打开PL01已保存result.json或将requests.har导入Network；选原POST `/trajectory-plan/solve`且Payload靶点/版本匹配。
- 如何认定本次请求：以plan_id=P与首次动作时间定位；assess不是solve，Network的Duration不是数值求解器时间。
- 响应从哪层找、保存什么：根`timing.execution_total_seconds/algorithm_http_seconds/gateway_total_seconds/result_persistence_seconds/parallel_worker_limit/algorithm_parallel_total_seconds`及`elapsed_seconds`。字段可能只在并行场景存在；execution_total范围需按输出说明，缺开始/终审时点不可伪造排队/完整核算时长。

<a id="pl02-n2"></a>
**PL02-N2 Network查找：并发/等待配置及自动时点。**

- 在哪个动作后筛什么：配置页筛GET `/api/drilling/runtime-config`，工程参数筛GET `/engineering-config/current`；自动job时间来自GET `/automation/latest`的jobs。
- 如何认定本次请求：runtime的schema按key=planning.raceWorkers定位全部并行算法数值进程上限，planning.workers是同时运行规划作业数；再在values中用同名带点号的键核对（不是多层对象）并看services实际生效值；不假定schema数组行号。工程planning场景配置需匹配本轮。
- 响应从哪层找、保存什么：runtime根revision/schema/values/backendValues/services；工程algorithm_defaults_json.planning及场景配置。jobs按job_id和stage=REPLANNING取started_at/finished_at；不把手动plan_id误当自动job_id。原时序不足填缺失。

<a id="pl02-2"></a>
### PL02-2　从同一作业记录五个时点

**操作。** 从同一作业记录五个时点：点击提交、服务器接收、数值开始、最终工程核算结束、页面结果可见。页面有“算法执行耗时”“网关总耗时”“点击到结果返回”时原样登记，同时保留响应中的计时范围。

**页面/位置：** `当前业务页面→开发者工具Network/Performance`

**对应接口：** 不额外发送请求；筛选本章定位表中的既有请求，截图/保存HAR或性能记录

**本步结果：** [PL02-R1](#pl02-r1)、[PL02-R2](#pl02-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/PL02-2_ui.png`；涉及Network的同一请求另存`PL02-2_headers.png`、`PL02-2_payload.png`、`PL02-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl02-3"></a>
### PL02-3　规划计算耗时采用数值启动至最终约束复核结束；排队时间单列

**操作。** 规划计算耗时采用数值启动至最终约束复核结束；排队时间单列。若只有算法优化内核耗时，无法证明最终核算包含其中，则标记计算耗时证据不足，不当成完整耗时。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL02-R1](#pl02-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/PL02-3_ui.png`；涉及Network的同一请求另存`PL02-3_headers.png`、`PL02-3_payload.png`、`PL02-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl02-4"></a>
### PL02-4　从Performance核对点击至可见耗时

**操作。** 从Performance核对点击至可见耗时，从Network核对请求及响应时刻；与系统时点对齐。后台自动作业使用事件关联任务的同样口径，单列触发至开始等待，不把通知点击时间当计算起点。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL02-R1](#pl02-r1)、[PL02-R2](#pl02-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/PL02-4_ui.png`；涉及Network的同一请求另存`PL02-4_headers.png`、`PL02-4_payload.png`、`PL02-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl02-5"></a>
### PL02-5　PL02表对50例分别计算计算秒数、排队秒数、网关秒数、

**操作。** PL02表对50例分别计算`计算秒数、排队秒数、网关秒数、用户等待秒数`。按计算耗时排序，P95取第`CEILING(0.95×50,1)=48`个值；同时保留最大值和超10 s个数。超时但缺完整结束核算的例仍记录时效失败，不能记0。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL02-R1](#pl02-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/PL02-5_ui.png`；涉及Network的同一请求另存`PL02-5_headers.png`、`PL02-5_payload.png`、`PL02-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="pl02-r1"></a>
### PL02-R1　逐例耗时及统计表

**对应操作：** [PL02-1](#pl02-1)、[PL02-2](#pl02-2)、[PL02-3](#pl02-3)、[PL02-4](#pl02-4)、[PL02-5](#pl02-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，PL02主表及PL02计时表

**字段/画面说明：** 用例/任务、负载/冷热、并发进程/等待上限；点击、接收、数值开始、最终核算结束、可见时点(ms)；计算/排队/网关/可见秒；终态、完整性、超10 s标志

**取得方法：** 引用PL01同一例响应的实际计时字段，另列原字段名/单位/范围；时间戳同基准后相减除1000。计算秒=最终核算结束−数值开始；排队=数值开始−服务器接收。点到可见从trace读取，不用算法内核耗时替代。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/PL02-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL02-R1，对应操作PL02-1、PL02-2、PL02-3、PL02-4、PL02-5”。

<a id="pl02-r2"></a>
### PL02-R2　原始时序证据引用

**对应操作：** [PL02-2](#pl02-2)、[PL02-4](#pl02-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/result.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/requests.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/trace.json`

**字段/画面说明：** 终态及计时范围、请求往返、浏览器点击/绘制；按实际case_id替换BUILD-01，50例各有索引

**取得方法：** 打开既有JSON/HAR，Performance“加载性能分析”打开trace，找到首次提交与结果可见，登记字段路径或时间线区间；不再提交任务。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL02/PL02-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL02-R2，对应操作PL02-2、PL02-4”。

在PL02统计表按计算秒升序，完整50例时P50取第25/26项均值、P95取第48项，MAX求最大，COUNTIF(计算秒列;">10")计超限；同时列总样本50、有效计时数、超时数与缺计时数。缺失不补0、不从50例删除；不足50份完整计时不能宣称全样本时效达标。

## ⑤ 结果分析
- 单次规划计算含最终约束核算≤10 s，且产生可验证结果，才满足本项。每例单判，平均或P95≤10 s不抵消单次超限。
- 快速失败、仅返回中间曲线、隐藏排队或用30 s系统等待上限替代10 s门槛均不通过；时间链缺失记证据不足。

# PL03 狗腿、造斜率及全部邻井防碰约束

## ① 测试数据

- 复用PL01每例实际导出轨迹和分段表、W001～W050已有轨迹版本；SF下限1.5、中心距5 m、狗腿及变化率6°/30m、各段3～600 m。
- `test_data/planning/extra_cases.csv`中的NO-SOLUTION为附加负例：目标N/E/TVD均10000 m、仅1段、最长10 m，不计入50例成功率。另在页面输入最小段长601、最大600作为非法配置边界，不新增文件。

## ② 测试环境

- Chromium：轨道表、结果审计、防碰设计、历史及无解说明。
- WPS表格：独立复核测点区间狗腿、角变化率及段长；使用系统导出全部精度值和单位。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="pl03-1"></a>
### PL03-1　打开PL01保存的每个可行结果

**操作。** 打开PL01保存的每个可行结果，确认本次输入版本与50邻井未变。下载完整轨道和分段表；若轨迹没有覆盖各段端点或缺分段参数，先记录缺失，不能凭屏幕平滑曲线判约束满足。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** POST /api/algorithm/survey/export（CSV/WITSML）；POST /api/algorithm/report/export（XLSX/PDF）

**本步结果：** [PL03-R1](#pl03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-1_ui.png`；涉及Network的同一请求另存`PL03-1_headers.png`、`PL03-1_payload.png`、`PL03-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl03-n1"></a>
**PL03-N1 Network查找：完整轨迹/分段及邻井审计。**

- 在哪个动作后筛什么：复用PL01 POST结果；历史取GET `/task-history/REPLANNING/REPLANNING:P`；防碰补核若页面确实请求则POST `/api/algorithm/trajectory-plan/P/collision-review`。
- 如何认定本次请求：P匹配原首次结果，collision-review查询wellGroupId=G；这是补核，会产生重新核算，不能为提取既有字段无故点击。
- 响应从哪层找、保存什么：直接结果`trajectory[].md/inclination/azimuth`、`segments[]`、`constraint_audit/constraint_violations`、`collision_evaluation.results[].neighbor_survey_version_id/scan_methods`。历史先解析record.result_json；collisionDesign[].result_json同样可能为字符串。

<a id="pl03-2"></a>
### PL03-2　WPS表格中按MD排序

**操作。** WPS表格中按MD排序，逐相邻点计算`L=MD2−MD1`；井斜/方位转弧度后计算`β=acos(MAX(−1,MIN(1,cosI1 cosI2+sinI1 sinI2 cos(A2−A1))))`，`DLS=DEGREES(β)×30/L`；接近共线时用方向向量的叉积/点积atan2等价计算避免舍入失真。L≤0直接记失败。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL03-R1](#pl03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-2_ui.png`；涉及Network的同一请求另存`PL03-2_headers.png`、`PL03-2_payload.png`、`PL03-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl03-3"></a>
### PL03-3　同区间计算Build=(I2−I1)×30/L、Turn

**操作。** 同区间计算`Build=(I2−I1)×30/L`、`Turn=(MOD(A2−A1+180,360)−180)×30/L`，检查绝对值，不把降斜的负号放过。逐段累计进尺与导出段长相符，段长处于3～600 m。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL03-R1](#pl03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-3_ui.png`；涉及Network的同一请求另存`PL03-3_headers.png`、`PL03-3_payload.png`、`PL03-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl03-4"></a>
### PL03-4　打开本例“防碰设计”

**操作。** 打开本例“防碰设计”，对全部50邻井检查三项扫描、版本、最小SF与最小中心距及对应MD，核对规划起点以后的有效井段。用AC06公式按同位置D和半径复核最不利值；任何未完成/缺井不得当安全。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码

**本步结果：** [PL03-R2](#pl03-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-4_ui.png`；涉及Network的同一请求另存`PL03-4_headers.png`、`PL03-4_payload.png`、`PL03-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL03-N1](#pl03-n1)、[PL03-N2](#pl03-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl03-5"></a>
### PL03-5　对狗腿、Build、Turn、段长、50邻井SF及中心距

**操作。** 对狗腿、Build、Turn、段长、50邻井SF及中心距分别填写通过/不通过。工具面约束若启用，核对其实际变化上限；最小曲率圆弧中的工具面可变化，不能要求整圆弧恒定。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL03-R1](#pl03-r1)、[PL03-R2](#pl03-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-5_ui.png`；涉及Network的同一请求另存`PL03-5_headers.png`、`PL03-5_payload.png`、`PL03-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl03-6"></a>
### PL03-6　在同一W000页面输入NO-SOLUTION负例

**操作。** 在同一W000页面输入NO-SOLUTION负例，保留所有防碰约束，只改目标、段数和最大段长，提交一次。记录无解原因、违反项、最接近可行备选及未满足量；备选不能显示为满足约束。再尝试601/600段长倒置，确认提交前拒绝。附加任务另列。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** POST /api/algorithm/trajectory-plan/solve；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING

**本步结果：** [PL03-R3](#pl03-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-6_ui.png`；涉及Network的同一请求另存`PL03-6_headers.png`、`PL03-6_payload.png`、`PL03-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl03-n2"></a>
**PL03-N2 Network查找：无解与输入拒绝。**

- 在哪个动作后筛什么：NO-SOLUTION单独清空后筛POST `/trajectory-plan/solve`，核对目标10000/10000/10000及本负例约束；倒置输入查看是否根本未发送。
- 如何认定本次请求：保留首次负例Payload及HTTP错误/业务终态，不以其他成功P代替；401/403/网络失败不当无解。
- 响应从哪层找、保存什么：`status/feasible_solution/stop_reason/constraint_violations/constraint_audit`；备选轨迹只按实际输出保存。reversed_length截图显示前端拒绝时索引写“无请求”，不杜撰校验接口。

<a id="pl03-7"></a>
### PL03-7　结束后恢复PL01共用参数

**操作。** 结束后恢复PL01共用参数，历史保存50例首次输入与结果。无需重新导入邻井或修改已有任务结果。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** PUT /api/drilling/well-groups/{G}/registry/workspace/replanning；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING

**本步结果：** [PL03-R3](#pl03-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-7_ui.png`；涉及Network的同一请求另存`PL03-7_headers.png`、`PL03-7_payload.png`、`PL03-7_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL03-N1](#pl03-n1)、[PL03-N2](#pl03-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="pl03-r1"></a>
### PL03-R1　区间及分段约束审计表

**对应操作：** [PL03-1](#pl03-1)、[PL03-2](#pl03-2)、[PL03-3](#pl03-3)、[PL03-5](#pl03-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，PL03主表、PL03区间表、PL03段表

**字段/画面说明：** 区间表每case相邻测点一行：起止MD、L(m)、起止I/A(°)、β(rad)、DLS/Build/Turn(°/30m)、各限值及超限标记；段表为段号/段型/累计长度(m)、长度上下限、是否通过

**取得方法：** 用WPS表格从PL01各例trajectory.csv取相邻点，按③节第2～3步公式下拉；段端点从design.xlsx/结果响应取。分别MAX/COUNTIF求各项最大/超限数，不以画面曲线判断。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL03-R1，对应操作PL03-1、PL03-2、PL03-3、PL03-5”。

<a id="pl03-r2"></a>
### PL03-R2　全邻井约束对照表及响应

**对应操作：** [PL03-4](#pl03-4)、[PL03-5](#pl03-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`的PL03邻井表；`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/BUILD-01_collision.json`

**字段/画面说明：** 每case每邻井每方法一行：版本、方法状态、最小SF/双MD、最小D(m)/双MD、限值1.5/5 m、是否缺算/超限；D和SF位置分列

**取得方法：** 按③打开同P历史详情并读取record.result_json中的collision_evaluation；它包含全井汇总，本地分页不另发扫描请求，文件前缀按实际case_id替换；展开50井三方法录入表。用AC06同位置数据复算最不利SF，主表汇总每例所有约束是否全部通过。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL03-R2，对应操作PL03-4、PL03-5”。

<a id="pl03-r3"></a>
### PL03-R3　无解/倒置负例原始输出

**对应操作：** [PL03-6](#pl03-6)、[PL03-7](#pl03-7)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/NO-SOLUTION_input.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/NO-SOLUTION_result.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/NO-SOLUTION_candidate.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/reversed_length.png`

**字段/画面说明：** 输入保留全部约束；输出含真实停止原因、违反项及残余量/单位；candidate仅表示有导出的备选轨迹，不代表可行

**取得方法：** 第6步复制实际请求及终态响应；系统确实给出备选且可下载时才保存candidate，否则在主表写无备选输出；段长601/600被拒时截图。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL03/PL03-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL03-R3，对应操作PL03-6、PL03-7”。

## ⑤ 结果分析
- 所有标为可行的结果必须100%满足全部启用约束及全部50邻井SF≥1.5、中心距≥5 m；只容许10⁻⁶浮点比较误差，不放宽工程限值。
- 无解原因与最接近可行备选两项分别核对，缺一项登记对应功能失败。正确拒绝负例不计50例成功。
- 缺轨迹、漏井、把历史井段混入规划段最小SF、只用求解器“成功”状态代替工程审计均不能判通过。

# PL04 点靶0.5米精度和靶盒概率

## ① 测试数据

- 点靶复用cases50.csv和PL01的50份实际轨迹，目标容差0.5 m；无地层干扰，坐标与深度基准统一。
- BOX-01取`test_data/planning/extra_cases.csv`，靶心同BUILD-01，纵向/横向容差5 m、上下3 m、纵轴方位3°。作为附加例，不计首轮50分母。
- 0.4999、0.5、0.5001 m仅用于复核判定公式的边界输入，不作为系统实际中靶结果。

## ② 测试环境

- Chromium：结果终端误差、靶区配置及概率输出。
- WPS表格：独立最小曲率累计、欧氏距离及边界核验。概率复核使用系统本次误差模型给出的终点协方差和模型说明，不自行假设误差分布。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="pl04-1"></a>
### PL04-1　从PL01逐例导出终点坐标与目标坐标

**操作。** 从PL01逐例导出终点坐标与目标坐标，计算`e=SQRT((N末−N靶)^2+(E末−E靶)^2+(TVD末−TVD靶)^2)`，与页面终端误差及0.5 m门槛核对。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** POST /api/algorithm/survey/export（CSV/WITSML）；POST /api/algorithm/report/export（XLSX/PDF）

**本步结果：** [PL04-R1](#pl04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-1_ui.png`；涉及Network的同一请求另存`PL04-1_headers.png`、`PL04-1_payload.png`、`PL04-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL04-N1](#pl04-n1)、[PL04-N2](#pl04-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl04-2"></a>
### PL04-2　以W000 MD2000独立参考坐标起算

**操作。** 以W000 MD2000独立参考坐标起算，对每个返回区间按AC03最小曲率公式累计N/E/TVD，得到独立复算终点。分别计算复算终点到靶点距离、复算与系统终点差；不能只用求解器内置target_error证明精度。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL04-R1](#pl04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-2_ui.png`；涉及Network的同一请求另存`PL04-2_headers.png`、`PL04-2_payload.png`、`PL04-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl04-3"></a>
### PL04-3　在PL04表临时输入三个边界距离

**操作。** 在PL04表临时输入三个边界距离，确认0.4999和0.5通过、0.5001不通过；单独标为判定公式核对，实际结果仍取第1～2步。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL04-R1](#pl04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-3_ui.png`；涉及Network的同一请求另存`PL04-3_headers.png`、`PL04-3_payload.png`、`PL04-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl04-4"></a>
### PL04-4　在工程项目管理W000的靶区新增BOX-01

**操作。** 在工程项目管理W000的靶区新增BOX-01，形状盒体，按extra_cases填写靶心、三轴容差和纵轴方位。回再规划选择该目标或保存的关联目标，确认任务输入快照实际带有盒体类型、方向和容差；只有坐标没有靶盒信息时登记传递缺失，不当点靶测试继续。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/library/wellbores/{B}/targets；GET /api/drilling/well-groups/{G}/library/wellbores/{B}/targets

**本步结果：** [PL04-R2](#pl04-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-4_ui.png`；涉及Network的同一请求另存`PL04-4_headers.png`、`PL04-4_payload.png`、`PL04-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl04-n2"></a>
**PL04-N2 Network查找：靶区档案与规划输入区分。**

- 在哪个动作后筛什么：靶区保存可能POST `/library/wellbores/B/targets`，读取GET同路径；过滤`/targets`仅用于核对档案。
- 如何认定本次请求：同G/B和靶区ID，档案中盒体参数不代表solve Payload已携带。
- 响应从哪层找、保存什么：档案实际返回与solve Payload分别保存；概率报告实际导出POST report/export按PL01，缺原生概率字段时人工CDF结果只能作独立参考。

<a id="pl04-5"></a>
### PL04-5　提交BOX-01一次

**操作。** 提交BOX-01一次，查看结果/报告是否输出中靶概率、概率方法、终点协方差、误差分布和置信参数。记录数值范围与适用目标区域。没有概率输出时记功能缺失，不用“终点在盒内”代替概率。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** POST /api/algorithm/trajectory-plan/solve；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING

**本步结果：** [PL04-R2](#pl04-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-5_ui.png`；涉及Network的同一请求另存`PL04-5_headers.png`、`PL04-5_payload.png`、`PL04-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl04-n1"></a>
**PL04-N1 Network查找：点靶与靶盒数据实际传递。**

- 在哪个动作后筛什么：点靶用PL01 input/result；BOX执行前清空并筛POST `/trajectory-plan/solve`，在Payload展开target及native_options。
- 如何认定本次请求：核对target.kind、north/east/tvd、tolerance_north/east/tvd与盒体方向。当前页面planningPayload把target.kind写为POINT，若实际仍POINT或缺方位，必须登记靶盒传递缺失，不能自行将抓到的请求改写BOX后继续。
- 响应从哪层找、保存什么：实际输出`trajectory`末点、`target_error/solver_metadata/constraint_audit`。本版本没有可确认的通用probability响应字段：在Response搜probability、covariance并检查父对象，只有真实返回且有方法/区域才记录；未返回记功能/证据缺失，不声称在某固定路径能拿到。

<a id="pl04-6"></a>
### PL04-6　按系统声明的概率方法

**操作。** 按系统声明的概率方法，用独立表格复核一个简单可解析情形：若盒体主轴协方差对角且各轴独立，先将名义终点偏移转到盒体坐标，用每轴`NORM.DIST(上界,均值,σ,TRUE)−NORM.DIST(下界,均值,σ,TRUE)`相乘。存在相关项时不能套独立乘积，应保存模型说明并要求提供可复算的联合分布数值；参考缺失时概率准确性记证据不足。附件未给概率误差阈值，不自造百分比门槛。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL04-R3](#pl04-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-6_ui.png`；涉及Network的同一请求另存`PL04-6_headers.png`、`PL04-6_payload.png`、`PL04-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="pl04-r1"></a>
### PL04-R1　点靶逐例误差及独立积分表

**对应操作：** [PL04-1](#pl04-1)、[PL04-2](#pl04-2)、[PL04-3](#pl04-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，PL04主表、PL04点靶表、PL04积分表

**字段/画面说明：** 点靶表每case：靶N/E/TVD、系统终点、独立终点(m)、系统终点到靶误差、独立终点到靶误差、独立对系统终点差(m)、系统报告误差及≤0.5 m判定；积分表保留每区间β/RF/ΔN/E/TVD

**取得方法：** 取PL01 input.json靶点及trajectory.csv末行；从独立MD2000坐标按第2步逐区间累加，分别用SQRT三坐标差平方和计算。主表列最大实际误差及超0.5 m数；公式边界0.4999/0.5/0.5001另列“判定公式核对”，不计入50例结果。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL04-R1，对应操作PL04-1、PL04-2、PL04-3”。

<a id="pl04-r2"></a>
### PL04-R2　靶盒实际输入/输出及报告

**对应操作：** [PL04-4](#pl04-4)、[PL04-5](#pl04-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/BOX-01_input.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/BOX-01_result.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/BOX-01_design.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/BOX-01_probability.png`

**字段/画面说明：** 输入为盒体类型、中心、三轴容差/方位；输出应有终点协方差(m²)、分布、概率方法/置信参数、中靶概率及适用区域

**取得方法：** 第4～5步Network复制实际请求/终态响应；结果导出工程设计Excel，概率详情截图。字段未提供时在主表逐项标缺失，不新增一个人工概率字段冒充系统输出。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL04-R2，对应操作PL04-4、PL04-5”。

<a id="pl04-r3"></a>
### PL04-R3　靶盒概率独立复核表

**对应操作：** [PL04-6](#pl04-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`的PL04概率表

**字段/画面说明：** 盒体局部轴均值/上下界/σ(m)、协方差相关项、各轴区间概率、联合概率、系统概率、绝对差；概率取0～1无量纲，显示百分数须标明

**取得方法：** 满足对角独立条件时按第6步在WPS表格计算三轴CDF差并相乘；有相关项则保存提供方联合分布复算依据至同目录BOX-01_probability_reference.txt。概率原始字段或独立依据缺失时不填0差。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL04/PL04-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL04-R3，对应操作PL04-6”。

## ⑤ 结果分析
- 所有可行点靶结果的独立复算终点与设计靶点距离≤0.5 m，且与系统坐标/误差一致，才通过点靶精度项。
- 给定靶盒须实际输出0～1或0～100%的概率并明确单位、模型和输入；只输出命中布尔值、任意固定概率或缺靶盒参数均不通过输出项。缺联合参考不能判概率准确性通过。

# PL05 不少于50例的一次规划成功率

## ① 测试数据

- 只用PL01固定50例首轮终态与PL03/PL04审计；五类各10例，不另换更易成功的数据。
- BOX、NO-SOLUTION、同井重复与异井并发附加作业不计分母。内部并行算法仍为一次提交。

## ② 测试环境

- WPS表格：连接PL01任务记录、PL03约束核验、PL04中靶结果。
- Chromium历史：复核每例首次作业及输入快照，防止以重试结果覆盖首次。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="pl05-1"></a>
### PL05-1　从PL01按case_id建立恰50行清单

**操作。** 从PL01按case_id建立恰50行清单，核对每类10行、ID唯一、各有首次作业ID和终态。缺例先补记录与证据，不从分母删除。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL05-R1](#pl05-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-1_ui.png`；涉及Network的同一请求另存`PL05-1_headers.png`、`PL05-1_payload.png`、`PL05-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl05-2"></a>
### PL05-2　逐例新增首次返回可行、全部约束通过、中靶通过、成功四列

**操作。** 逐例新增`首次返回可行、全部约束通过、中靶通过、成功`四列。仅在首次有实际轨迹、可行标记为真、PL03全部通过、PL04点靶通过时，成功填1，否则0。未收敛但可行须同样通过工程审计并单列其状态。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL05-R1](#pl05-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-2_ui.png`；涉及Network的同一请求另存`PL05-2_headers.png`、`PL05-2_payload.png`、`PL05-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl05-3"></a>
### PL05-3　按④的列布局

**操作。** 按④的列布局，成功列为Q2:Q51，整体成功率`=SUM(Q2:Q51)/50`；按场景用`COUNTIFS`统计。另列失败、超时、无解、证据缺失及非法输入个数，不把快速失败当已完成成功。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL05-R2](#pl05-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-3_ui.png`；涉及Network的同一请求另存`PL05-3_headers.png`、`PL05-3_payload.png`、`PL05-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl05-4"></a>
### PL05-4　在页面历史抽查五类首例及所有失败例

**操作。** 在页面历史抽查五类首例及所有失败例，核对首次提交时间、目标、版本与证据文件；如需修复字段错误，冻结修订后的整套50例作为新轮次，保留原轮次，不挑选替换个例。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码

**本步结果：** [PL05-R3](#pl05-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-4_ui.png`；涉及Network的同一请求另存`PL05-4_headers.png`、`PL05-4_payload.png`、`PL05-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl05-n1"></a>
**PL05-N1 Network查找：首轮50例成功率证据复核。**

- 在哪个动作后筛什么：只打开PL01已有HAR/JSON；若需页面历史只读复核，筛GET `/task-history/REPLANNING`再按REPLANNING:P点详情。
- 如何认定本次请求：每个case用首次plan_id+创建时间+输入靶点定位，不能取最近一次成功。
- 响应从哪层找、保存什么：解析record.result_json取feasible_solution/status/trajectory/constraint_violations，工程审计与终点复算分别引用PL03/PL04；Network不存在“50例成功率”自动接口，成功率是工作簿公式结果。

<a id="pl05-5"></a>
### PL05-5　保存每类及整体分子/分母、比例与判定

**操作。** 保存每类及整体分子/分母、比例与判定。PL02时效另列，不以成功率掩盖10 s超时，也不把求解器内部多个候选当多个用例。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL05-R2](#pl05-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-5_ui.png`；涉及Network的同一请求另存`PL05-5_headers.png`、`PL05-5_payload.png`、`PL05-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="pl05-r1"></a>
### PL05-R1　50例成功判定表

**对应操作：** [PL05-1](#pl05-1)、[PL05-2](#pl05-2)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`的PL05表

**字段/画面说明：** A～J为共用字段；K=case_id；L=类型；M=首次任务ID；N=首次返回可行(1/0)；O=全部约束通过(1/0)；P=点靶通过(1/0)；Q=成功(1/0)；R=未成功原因。可行必须有实际轨迹

**取得方法：** 从PL01用例表按case_id复制恰50例至第2～51行，按任务ID关联PL03约束和PL04误差判定，证据不全填0并说明原因；Q2输入=IF(AND(N2=1;O2=1;P2=1);1;0)，填充至Q51。原证据相对路径写入I列。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL05-R1，对应操作PL05-1、PL05-2”。

<a id="pl05-r2"></a>
### PL05-R2　分类型及整体数值汇总

**对应操作：** [PL05-3](#pl05-3)、[PL05-5](#pl05-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`的PL05统计表

**字段/画面说明：** 每类/总计：样本数、成功数、非成功数、成功率、失败/超时/无解/证据缺失数；同例多原因需标记可重叠，原因计数不作样本数

**取得方法：** 在PL05表下方或统计附表用COUNTIF(L2:L51;"BUILD")取类别数，COUNTIFS(L2:L51;"BUILD";Q2:Q51;1)取类别成功数，其余类型替换标签；整体=SUM(Q2:Q51)/50，单元格设百分数。报告从这里取得实际x/50及百分比，≥48/50才满足96%。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL05-R2，对应操作PL05-3、PL05-5”。

<a id="pl05-r3"></a>
### PL05-R3　首轮证据索引

**对应操作：** [PL05-4](#pl05-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/history.png`及同例input.json/result.json/trajectory.csv；工作簿PL03、PL04相应case行

**字段/画面说明：** 索引须同时定位首次任务、工程审计、中靶复算；失败例无trajectory时保留终态原因

**取得方法：** 复核五类首例和全部失败例的历史时间/任务与输入一致，在I列写路径和附表行号；不新增一轮测试，也不拿后续成功替换首次失败。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL05/PL05-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL05-R3，对应操作PL05-4”。

## ⑤ 结果分析
- 有效固定测试集≥50，五类覆盖，成功率≥95%才通过。本集恰50例，至少48成功；47/50=94%不通过。
- 缺例、删除失败、手工重试后覆盖、缺约束/中靶审计或把场景识别调用算规划成功，均不能判通过。

# PL06 分段参数、比例和设计软件交换文件

## ① 测试数据

- 复用PL01五类首例的实际成功结果及全部失败例的错误报告，不额外提交用例。某类没有成功结果时记录该类输出未具备。
- 同一任务的分段表、轨道CSV、WITSML及工程设计Excel/PDF，固定K滑动10、K复合1°/30m。

## ② 测试环境

- Chromium：正式导出与重新读取历史；WPS表格和PDF查看器：核对文件内容。
- 接收侧使用本系统独立核对井眼完成公开CSV/WITSML导入。外部设计软件互操作通过参考数据提供方的实际导入回执核对，不要求执行人员购买软件。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="pl06-1"></a>
### PL06-1　从PL01成功例打开“结果方案”及“轨道表”

**操作。** 从PL01成功例打开“结果方案”及“轨道表”，逐段登记段号、段型、起止MD、段长、端点井斜/方位、狗腿、起始工具面、滑动/复合比例与进尺；展开圆弧段检查工具面是起始参数还是随段变化值。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码

**本步结果：** [PL06-R1](#pl06-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-1_ui.png`；涉及Network的同一请求另存`PL06-1_headers.png`、`PL06-1_payload.png`、`PL06-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl06-n2"></a>
**PL06-N2 Network查找：回读正式版本与外部回执。**

- 在哪个动作后筛什么：回读commit后筛GET `/registry/versions/V`并核对该设计V；外部软件回执由提供方交付，不从本系统Network获取。
- 如何认定本次请求：新V与本P来源关联，非主井实钻V。
- 响应从哪层找、保存什么：root trajectory_kind/stations/reference，按MD比较完整轨迹。保存BUILD-01_readback.json为本轮预览或正式版本原响应，在索引注明来源；外部回执不伪造接口/HTTP成功证明。

<a id="pl06-2"></a>
### PL06-2　核对滑动比例+复合比例=1

**操作。** 核对滑动比例+复合比例=1，进尺之和=段长；在两响应系数线性混合适用时用`f滑=(本段曲率−1)/(10−1)`复核，f复=1−f滑，越界必须标明响应不可达，不能强制截断后当满足。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL06-R1](#pl06-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-2_ui.png`；涉及Network的同一请求另存`PL06-2_headers.png`、`PL06-2_payload.png`、`PL06-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl06-3"></a>
### PL06-3　用“导出”保存同一例CSV、WITSML、工程设计Exc

**操作。** 用“导出”保存同一例CSV、WITSML、工程设计Excel/PDF，核对轨迹、约束、来源、分段参数齐全，单位和工具面含义明确。逐段与页面核对，不使用屏幕四舍五入值取代原始导出。

**页面/位置：** `/drilling/tasks/replanning`

**对应接口：** POST /api/algorithm/survey/export（CSV/WITSML）；POST /api/algorithm/report/export（XLSX/PDF）

**本步结果：** [PL06-R2](#pl06-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-3_ui.png`；涉及Network的同一请求另存`PL06-3_headers.png`、`PL06-3_payload.png`、`PL06-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl06-n1"></a>
**PL06-N1 Network查找：分段/导出/自回读。**

- 在哪个动作后筛什么：分段用PL01 result.segments；下载按PL01 POST survey/export或report/export；回读预览按AC01 POST `/extractions/E/preview`。
- 如何认定本次请求：核对P及同例导出首末MD；回读B必须交换核对井眼，kind=DESIGN，E来自此导出文件S。
- 响应从哪层找、保存什么：直接结果segments、drilling_response_audit/solver_metadata；回读根stations/count/normalized_reference。起始工具面和段内工具面按实际字段含义记录，不仅搜到toolface就认为同一量；具体导出列以系统文件为准。

<a id="pl06-4"></a>
### PL06-4　在W000下新建一个“交换核对”井眼

**操作。** 在W000下新建一个“交换核对”井眼，用同一成功例导出CSV建立设计轨迹，再以WITSML解析预览核对；源版本和用途选择正确，记录点数、末点、单位与北向一致性。之后各成功例复用该核对井眼的独立设计版本，不改主井实钻。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/library/tree；POST /api/drilling/blocks；POST /api/drilling/well-groups；POST /api/drilling/well-groups/{G}/library/nodes；PUT /api/drilling/well-groups/{G}/library/nodes/{nodeId}；POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/commit；GET /api/drilling/well-groups/{G}/registry/versions/{V}

**本步结果：** [PL06-R3](#pl06-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-4_ui.png`；涉及Network的同一请求另存`PL06-4_headers.png`、`PL06-4_payload.png`、`PL06-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [PL06-N1](#pl06-n1)、[PL06-N2](#pl06-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="pl06-5"></a>
### PL06-5　将交换文件及字段、单位、北向、插值方法交给数据提供方在其

**操作。** 将交换文件及字段、单位、北向、插值方法交给数据提供方在其现有主流设计软件执行导入，取得含软件/版本、文件校验和、行数、末点与错误信息的回执。只有本系统回读时，只判公开交换格式自回读，不填写外部软件互操作通过。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [PL06-R4](#pl06-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-5_ui.png`；涉及Network的同一请求另存`PL06-5_headers.png`、`PL06-5_payload.png`、`PL06-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="pl06-6"></a>
### PL06-6　完成本模块后保留证据和历史记录

**操作。** 完成本模块后保留证据和历史记录，待全部模块结束按AC01统一清理新增业务数据；不在每例结束时删除再导入主井。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [PL06-R4](#pl06-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-6_ui.png`；涉及Network的同一请求另存`PL06-6_headers.png`、`PL06-6_payload.png`、`PL06-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="pl06-r1"></a>
### PL06-R1　分段参数及比例复核表

**对应操作：** [PL06-1](#pl06-1)、[PL06-2](#pl06-2)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，PL06主表及PL06分段表

**字段/画面说明：** 每case/段一行：段型、MD起止/长度(m)、端点I/A(°)、DLS(°/30m)、工具面定义/值(°)、滑动/复合比例(0～1)、两类进尺(m)、比例和/长度差、回读差

**取得方法：** 从五类首个成功例的结果方案与design.xlsx取值，WPS表格计算比例和、两进尺之和减段长，并按第2步独立复核混合比例；起始工具面与沿段变化角分列。主表给出缺字段数、最大长度/比例差、回读点数及末点差。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL06-R1，对应操作PL06-1、PL06-2”。

<a id="pl06-r2"></a>
### PL06-R2　系统交换原件及PDF报告

**对应操作：** [PL06-3](#pl06-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/trajectory.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/trajectory.witsml`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL01/BUILD-01/design.xlsx`；`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/BUILD-01_design.pdf`

**字段/画面说明：** 轨迹含单位/北向、版本与分段参数；每类用其实际首个成功case_id替换BUILD-01

**取得方法：** 已有三种文件引用PL01原件，不重复导出；若页面提供工程设计PDF，下载命名如左；无入口则记录PDF导出缺失，不把打印网页称原生设计报告。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL06-R2，对应操作PL06-3”。

<a id="pl06-r3"></a>
### PL06-R3　本系统回读证据

**对应操作：** [PL06-4](#pl06-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/BUILD-01_readback.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/BUILD-01_readback.png`

**字段/画面说明：** 交换核对井眼的设计版本、完整点数、末点、单位/北向及映射

**取得方法：** 在交换核对井眼导入CSV、预览WITSML，从Network保存返回并截图；WPS表格按MD将回读值与原CSV相减，最大差填PL06分段表/主表。每类例使用自己的文件名前缀。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL06-R3，对应操作PL06-4”。

<a id="pl06-r4"></a>
### PL06-R4　外部设计软件导入回执

**对应操作：** [PL06-5](#pl06-5)、[PL06-6](#pl06-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/BUILD-01_external_receipt.pdf`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/BUILD-01_external_import.png`

**字段/画面说明：** 软件名/版本、执行人/时间、导入文件名/SHA-256、单位/北向、点数、末点N/E/TVD、错误全文/警告

**取得方法：** 由提供方在现有软件真实导入后交回其签认回执及结果截图，实际为TXT/XLSX时保留原格式并在主表登记路径；本系统导出/回读不能生成这份回执，未收到即外部互操作证据不足。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/PL/PL06/PL06-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“PL06-R4，对应操作PL06-5、PL06-6”。

## ⑤ 结果分析
- 要求字段全部具备、数值与页面/原结果一致、比例和进尺自洽、异常比例明确标记、文件能按公开格式完整回读才通过对应输出项。
- 外部设计软件可导入须有实际接收端回执；列名为某软件名称或仅本系统回读不能证明该项。缺工具面、比例、单位、来源或导出失败均不通过。
