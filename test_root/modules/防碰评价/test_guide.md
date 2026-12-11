本指南采用“操作编号→本步接口与取证→结果编号”连续卡片；先完成当前卡片，再进入下一编号。WPS报告的图表标题沿用相同编号。共用Network详细操作见[AC01准备部分](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)。

# AC01 邻井建档、批量导入与格式兼容

## ① 测试数据

- 全套共用`test_data/network/wellheads.csv`与`W000.csv`～`W100.csv`。W000为正钻井，W001～W100为邻井。W000及W002～W100各2001点，MD为0～2000 m、间隔1 m；W001为3001点、MD为0～3000 m的垂直障碍井。井口坐标逐井取井口表，不把相同测斜数值误认为空间重合。
- W000为渐增井斜轨迹，井斜0～60°、网格方位359°跨0°至3°；W002～W088为其平移邻井。W089、W100为异深正交水平井；W090～W099为垂直参考井及等级边界邻井。全部在首次建档时导入，后续按章节切换引用。
- `test_data/exchange/W000.txt`、`W000_mwd.csv`、`W000.wits`、`W000.lis`、`W000_witsml141.xml`、`W000_witsml20.xml`均表达W000同一组2001测点，只用于格式核对。Excel文件在第5步由W000.csv另存产生，不另造轨迹。
- `test_data/network/W000_design.csv`为W000相同基线延伸至MD2600的2601点设计轨迹；`W000_revision.csv`仅将MD1000井斜30°改为30.01°。这两份在后续指定步骤使用，不覆盖基线文件。

## ② 测试环境

- `realtime-drilling-engineering-system`已交付实例及授权测试账号：完成页面建档、导入、计算、下载。测试工程与Volve、鄂尔多斯等实验工程分离。
- 免费Chromium浏览器：操作页面，开发者工具Network保存业务请求、响应与错误，截图留证。
- WPS表格：查看输入CSV、另存Excel、建立验收记录。所有章节共用一份运行期记录文件，不为每章新建报告模板。
- 项目已有启动程序`deploy/local.sh`：只在需要启动独立验收实例时使用。本指南不以开发测试程序作为验收入口。


<a id="network-howto"></a>
**Network共用实操 N1～N12（先读，再执行下方本章操作）**

- **N1 打开与开始记录。** 在业务页面按Mac的⌥⌘I（Windows的F12），选“Network/网络”；若藏在“»”内，展开后选择。确认左上圆点为红色，灰色时点一下开始记录；勾选“Preserve log/保留日志”，防止页面跳转清空记录。先选“Fetch/XHR”；下载与SSE按后文改“All/全部”。不要为了取证改动缓存、限速或业务轮询配置。
- **N2 一次只定位一个动作。** 页面先选好本轮井眼和参数，在点“预览/确定导入/执行扫描/生成方案/查询/下一页”前点Network的清空按钮（斜线圆圈）。记下动作时间，再只点击一次业务按钮。AC11/AC12短时连续测量在本轮开始前清空一次，事件链完整保存；IO02/AC14的72 h运行按每小时检查窗口与结束分页读取分段取证，不连续积压72 h全部浏览器请求，以免抓包自身改变内存/稳定性结果。窗口结束暂停Network录制→保存本窗口HAR→下个窗口清空并开始，业务源、接入和计算不中断。列表中的js/css/png、OPTIONS预检、菜单/字典及其他井的轮询都不是本次计算结果。
- **N3 输入具体过滤词。** 用下方“Filter/筛选”输入框，而非浏览器地址栏或页面搜索框。各章操作卡片给出可直接输入的组合，例如`method:POST /anti-collision/network-scan`；空格表示同时满足方法和URL片段。清空旧过滤词再换下一行。URL可能以`/dev-api/api/`（开发）、`/prod-api/api/`（部署）或`/stage-api/api/`开头，表中只过滤稳定的后半段。G、B等字母是待替换编号，不能原样输入；例如表中`/connectors/C/runs`在C=123时输入`/connectors/123/runs`，123仅为格式示例。
- **N4 先取得业务编号。** G=井组ID，B=井眼ID，W=井ID，V=轨迹版本ID，S=文件来源source_id，E=候选表extraction_id，C=连接器connector_id，T=防碰task_id，P=规划plan_id，A=alarm_id，N=notification_id。进入防碰/规划页面选择本轮井眼，过滤`method:GET /registry/wellbores`，选URL路径以`/registry/wellbores`结尾的那条；Preview根数组中按`well_code=W000`和`wellbore_name`核对，抄该对象`well_id/wellbore_id/actual_version_id/design_version_id`，G从URL的`/well-groups/G/`读取。其余ID由各章卡片的上一条响应取得，禁止把同名井、well_id和wellbore_id当同一编号。
- **N5 多条同URL时这样排除。** 点候选行→“Headers/标头→General/常规”，核对完整Request URL、Request Method、Status Code；再到“Payload/载荷”看Query String Parameters（GET参数）、Request Payload（JSON体）或Form Data（上传表单）。只有井组/井眼/输入版本/页码/任务号和本次操作时间全部对应才选中。重复轮询看Start Time/Waterfall先后及结果ID；不依据行颜色、响应大小或“最后一条”猜测。名称显示不全时拉宽Name列或悬停查看完整URL。右键列头勾选Method、Status、Domain便于比较。
- **N6 在响应里定位字段。** “Preview/预览”可逐层展开对象与数组；`rows[k].run_id`表示展开根对象rows→第k个对象→run_id，k不是固定0，要先匹配该对象业务ID。点“Response/响应”后按⌘F/Ctrl+F，在响应内部搜索表中给出的字段名，如`survey_version_id`，再核对同一对象的ID与MD；不是在Network过滤框搜索响应值。多次出现的同名字段必须结合父对象路径。create_time/created_at若是不带时区的字符串，先确认实例实际时区再换成UTC；不直接与epoch毫秒/HAR的带时区时间相减，时区未知时记时间证据不足。字段缺失、null、空数组、NO_INTERSECTION分别记录，不填0。大响应先找任务/版本ID，再找目标邻井版本，再找MD与方法，不能把不同对象里的数拼成同一记录。
- **N7 区分JSON对象、JSON字符串与业务失败。** 部分接口根部直接是对象或数组，并无data层；仅实际看到data包装时才进入data。`timings_json`、`record.result_json`、`snapshot.input_json`、`algorithm_defaults_json`、`rule_snapshot_json`常为JSON字符串，Preview里未必能展开；在Response搜索不带引号的内部键名仍能找到。需要展开时，在Preview右键该字段“Copy value/复制值”，将其**带外层引号、完整转义**的JSON字符串作为参数放入Console的`JSON.parse(这里粘贴复制的JSON字符串)`，回车只解析本地文本，不发送请求；如果复制结果已是对象，就直接在Preview展开，不再JSON.parse。失败响应同时记录HTTP状态码与正文`code/msg/detail`；HTTP200且code=500仍是业务失败。
- **N8 保存单条输入、响应。** 请求行右键→Copy/复制→Copy response/复制响应，将**整份响应**粘贴到纯文本编辑器（Mac“文本编辑→格式→制作纯文本”），UTF-8另存为④规定的.json，确认没有变成.json.txt。保存输入时点Payload→Request Payload→View source/查看源代码，复制原始JSON为input.json；Form Data没有JSON体，应保留字段和原文件名于HAR并截图，不能手造input.json。不要选Copy as fetch/cURL后执行，它会重新发送业务请求。失败/超时原样保存，不用后一次成功覆盖。
- **N9 保存HAR。** 请求和需要的分页都读取后，把过滤框改为本章共同的URL片段（需要多个接口时清空过滤词），选All，确认记录仍在。点Network工具栏“Export HAR (sanitized)/导出HAR（已脱敏）”下载图标；若当前版本提供右键“Save all [listed] as HAR with content/将全部[已列出]请求保存为包含内容的HAR”，用该项。只有“Copy all listed as HAR”时，复制后用纯文本编辑器另存.har。保存到④完整路径；窗口内取证结束先点红圆点暂停Network录制，再保存，避免导出过程中记录继续增加；浏览器版本可能导出所有已记录条目，必须按N10核对，而不能假设过滤就删除了其他请求。未结束的流/取消请求可能没有完整响应体。
- **N10 核对HAR究竟保留了什么。** 用纯文本编辑器打开.har，先找`"entries"`，再找目标URL，确定它所在的同一`log.entries[i]`对象。该对象应有：`request.url`完整URL；`request.method`方法；`request.queryString[]`查询参数；JSON输入在`request.postData.text`，表单可能在`request.postData.params[]`；`response.status`为HTTP码；`response.content.mimeType`为类型，`response.content.text`为响应原文；`startedDateTime`为带时区的请求开始时间，`time`为该HTTP往返总毫秒数，`timings`为分段耗时（-1表示不可用）。`response.content.encoding=base64`表示内容编码，不能直接当JSON读。每种目标请求至少核对一条，分页则核对每页。**HTTP往返time不等于算法执行时间、后台数据接收时间或事务提交时间。** 响应text为空/被淘汰/二进制未保留时，改用N8保存现有响应或从历史只读GET重新读取；保留HAR缺体事实，不重新提交扫描/规划来补证。
- **N11 脱敏与复核。** 默认用脱敏HAR，不开启“允许包含敏感数据”。另存前在纯文本中查找Cookie、Set-Cookie、Authorization、token、password、credential、connectionString等；头部的敏感值替换为[REDACTED]，cookies数组清空，查询参数及postData中凭据值同样替换，保留有效JSON语法；不能删掉整个postData或content导致业务证据丢失。保留井/版本/任务ID、非敏感工程参数及计时字段。再将.har拖入一个空白页的Network（或用Import HAR）重新打开，核对目标URL/状态/输入/响应/时间还可查看。只导入查看，不使用Replay XHR/重新发送。若目标状态为failed/canceled、无HTTP码或无完整正文，按失败/缺失登记。
- **N12 写请求索引，让别人也能找到。** 在共用工作簿增加“Network请求索引”附表：章节/用例、操作名称及UTC时间、HAR/JSON相对路径、HAR的entries序号i、完整URL、方法、HTTP码、正文业务码、G/B/V/C/T/P/A/N等实际关联ID、请求分页参数、目标响应字段路径、startedDateTime、HTTP time(ms)、是否缺体/是否脱敏。例如先从POST响应取得T，再找同T的collision-profile，不能跨任务拼接。序号以保存后的HAR从0开始逐个entry计数，亦可记录同URL第几次及startedDateTime辅助定位。最终报告引用这张索引的行号。72 h原始日志分页在开始前写明覆盖范围；Network只观察浏览器访问的请求，无法看到连接器到设备、Java到计算服务的内部请求，不能凭浏览器HAR补造这些后台报文。

**分页及轮询特别说明。** 连接器/质量/告警/历史列表为`rows+total`，按实际请求中的pageNum/pageSize取到总数；清洗解析页还带dataset，须保持选中数据集一致。正式版本`stations`是完整测点，`plot_stations`是绘图抽样。三方法汇总在同一结果的`results[k].scan_methods`，其表格翻页可能只在前端切片、不发新请求；此时保存首次完整响应，不反复寻找“下一页接口”。`/automation/collision-rows`是风险/代表测点的分页，**不是全量轨迹或全量profile**；要全部曲线取每邻井`collision-profile`。`/automation/status`仅最近40作业，`latest.jobs`也不是全量72 h作业分页；全量证据改用本章指定task-history分页。`/automation/events`是SSE长连接，在All中找，Pending属于常态；点该行EventStream/事件流查看消息，不能把它当已结束的JSON响应保存。

**表内URL片段对应的完整业务路径。** 下方过滤词故意不含部署前缀；例如`/connectors/123/runs`只是过滤词，实际Request URL须在Headers确认。G/B/V等替换为本轮数值ID。


**WPS实操与HAR请求索引。** 用WPS表格“文件→打开”CSV，选择UTF-8、逗号分隔、首行为列头，ID列按文本，时间戳原样保留；不要把长ID变成科学计数法。另存XLSX时工作表名与指南一致。公式参数用英文逗号；若本机区域配置要求分号，WPS提示公式错误时仅改参数分隔符，不改数值及判据。原始JSON/HAR用系统纯文本编辑器保存，不用WPS文字另存为伪.json。

HAR很多条时，可以用项目自带的**只读提取命令**自动生成WPS索引；不会重发任何业务请求。以AC05为例：先按N9～N11把本轮实际HAR保存并脱敏为`test_root/test_data/results/AC/AC05/requests.har`；在本项目终端运行下列命令。`network_index`必须不存在，第二次取证改为network_index_02，避免覆盖。

```bash
cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
python3 scripts/verification/har_evidence.py --har test_root/test_data/results/AC/AC05/requests.har --out test_root/test_data/results/AC/AC05/network_index --url-contains /anti-collision/network-scan --method POST
```

用WPS表格打开生成的`network_index/index.csv`：每行同时保留序号、方法、完整URL、HTTP状态码、请求开始时间、HTTP总耗时ms、请求文件、响应文件、响应是否保留、查询参数、业务编号。先按G/B/V/T/P/C及动作时间找到行，再打开同一行指向的0001-request.json和0001-response.json（实际序号可能不同）；序号1对应原HAR的entries[0]。输入与输出必须同一行，不从别行拼字段。若无匹配，回Network检查URL及method，不重发POST补证；响应未保留时按N10如实标记。其他章节把--har和--out改为本章④已经规定的完整文件位置，--url-contains使用本章定位表中的过滤路径（不带method:），--method填写GET/POST/PUT中的实际方法。有分页时不加页码过滤，索引中按queryString逐页核对。索引与原始HAR配套，WPS截图保存本章summary或network_index.png，不能将提取文本当原始浏览器画面。

所有本章③下的“逐步页面路由与接口”表逐项对应编号步骤；G/B/V/S/E/C/T/P/A/N按N4取得。表中路径为前端api模块核对的业务路径，不含/dev-api代理。终端、WPS、截图、图内操作注明无业务HTTP请求，不能为本来没有请求的动作编造接口。

**第一次可照着做的例子：从50邻井扫描找到某井某MD的SF。** 先按N4记下W000的G/B/实钻V和W002邻井版本V2；N2清空后输入`method:POST /anti-collision/network-scan`，点一次执行。选中该POST，在Payload确认reference_survey_version_id=V、neighbors包含V2；Response根task_id抄为T，展开results，找到neighbor_survey_version_id=V2的对象，展开scan_methods即可看三项方法的状态及最小值。随后打开扫描曲线，把Filter换成`method:GET /automation/collision-profile`，从已记录请求中选Query的taskId=T且surveyVersionId=V2那条；展开profile，选md=1000且distance_method=closest那一行，读取center_distance、sf、reference_radius、neighbor_radius和neighbor_md。若无该MD或方法，记录缺行，不拿相邻行替代。保存该GET整份响应为AC05的profile_V2.json（V2替换实际数值），再按N9导出本次HAR。**task_id用于选任务，neighbor_survey_version_id用于选井对，md+distance_method用于选测点；不能只在全部响应里搜到一个sf就抄数。**

**本指南编号与WPS取证约定。** 每个操作使用AC01-1、IO01-6等唯一编号；结果使用AC01-R1、IO01-R2等编号，并逐一列出对应操作。每步先按其卡片完成操作和接口核对，再点“本步结果”查看保存路径；不需要在三张总表之间对照。Network截图同一请求按“步骤编号_headers.png、_payload.png、_response.png”保存；页面图为“步骤编号_ui.png”。GET只截查询参数，无请求体不伪造。多请求/多页用_002递增。结果表在WPS表格中调整列宽后实际截图为“结果编号_table.png”，保留工作表名、列头、井眼/任务编号及实测值。

在WPS文字新建或打开 `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收报告.docx`，按用例和结果编号新增段落，粘贴可编辑表格，再用“插入→图片→本地图片”插入对应编号截图。图片为嵌入型、保持比例、不超过页内宽度；每图写操作编号、结果编号、采集时间、业务ID及原文件路径。保存后重开检查可读性；原HAR/CSV/JSON保留，不预填通过结论。

## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac01-1"></a>
### AC01-1　准备本轮目录与模拟器

**操作。** 首次执行时进入项目根目录，准备运行期证据目录并检查实例状态：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   mkdir -p test_root/test_data/results/{AC,PL,IO}
   ./deploy/local.sh status
   ```

   三服务均为RUNNING时使用当前验收实例。独立验收实例全部停止时运行`./deploy/local.sh start`；缺少构建产物时由交付人员按交付安装步骤准备，不重新初始化已有业务库。

同时在模拟钻头项目运行 `.venv/bin/python launch.py`；客户端点击“接口接入预设”→“新建测试轮次”，抄页面完整本轮编号、井组编码及井组名称。已经建立本轮时直接复用，不再点新建。该编号贯穿三份指南。模拟钻头项目路径为 `/Users/ermoon/study/bupt/项目/模拟钻头`。

**页面/位置：** `本机终端/文件管理器`；`http://127.0.0.1:18800/acceptance`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件；POST /api/acceptance/round（模拟器）

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-1_ui.png`；涉及Network的同一请求另存`AC01-1_headers.png`、`AC01-1_payload.png`、`AC01-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac01-n2"></a>
**AC01-N2 Network查找：解析内容与分页。**

- 在哪个动作后筛什么：点本文件“解析内容”，过滤`method:GET /sources/S/cleaned-data`；将S换实际来源ID。
- 如何认定本次请求：Headers URL核对G/S；Payload查询参数`dataset/pageNum/pageSize`。若不知dataset，先看响应datasets的key/title，再在页面选相应轨道数据集。
- 响应从哪层找、保存什么：根`datasets/selected/columns/rows/total/pageNum/pageSize/diagnostics`；行中`md/inclination/azimuth`。分页每页保存，不把第一页100行当总数。E从GET `/sources/S/extractions`根数组匹配`extraction_id`取得。

<a id="ac01-n3"></a>
**AC01-N3 Network查找：差异预览及正式版本。**

- 在哪个动作后筛什么：点预览，过滤`method:POST /extractions/E/preview`；点确定后改`method:POST /extractions/E/commit`。
- 如何认定本次请求：Preview/commit同E；JSON体`wellboreId/kind/importMode/parentVersionId/reference`与本文件/井眼一致。上传后自动建立版本时，在回读版本请求查，不重复确认。
- 响应从哪层找、保存什么：预览根`stations/count/normalized_reference/has_error/issues`；commit根`survey_version_id/wellbore_id/stations/duplicate`。点正式版后GET `/registry/versions/V`核对`source_file_id`与`stations`，在请求索引关联S/E/V。

<a id="ac01-2"></a>
### AC01-2　建立独立验收工程

**操作。** 打开 `http://127.0.0.1:5173`，以授权账号登录并填写验证码。进入“基础功能→工程项目管理”，新建区块，名称填写“独立验收区块-”加步骤AC01-1的完整本轮编号，编码填写同一本轮编号；省份选陕西省、授权用户选本次操作者、启用选是。在区块下新建井组，**井组编码、井组名称逐字复制模拟器本轮面板给出的两个值**。三个模块沿用这一轮，已有本轮记录不重复建档；不能把正式工程更名为测试井组。

**页面/位置：** `/login`；`/drilling/basic/catalog`

**对应接口：** GET /captchaImage；POST /login；GET /getInfo；GET /getRouters；口令及验证码不保存到报告；GET /api/drilling/library/tree；POST /api/drilling/blocks；POST /api/drilling/well-groups；POST /api/drilling/well-groups/{G}/library/nodes；PUT /api/drilling/well-groups/{G}/library/nodes/{nodeId}

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-2_ui.png`；涉及Network的同一请求另存`AC01-2_headers.png`、`AC01-2_payload.png`、`AC01-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC01-N1](#ac01-n1)、[AC01-N2](#ac01-n2)、[AC01-N3](#ac01-n3)、[AC01-N4](#ac01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac01-3"></a>
### AC01-3　建立井与井眼

**操作。** 用WPS表格打开井口表，逐行在井组下新增W000～W100及对应主井眼。W000选“正钻井”，邻井选已完成钻井状态。编辑各井基础资料，坐标系用局部东—北—垂向，井口纵坐标、横坐标、垂深按表填写，磁偏角和收敛角均0°。记录实际区块、井组、井、井眼ID。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/library/tree；POST /api/drilling/blocks；POST /api/drilling/well-groups；POST /api/drilling/well-groups/{G}/library/nodes；PUT /api/drilling/well-groups/{G}/library/nodes/{nodeId}；GET /api/drilling/well-groups/{G}/library/wellbores/{B}/engineering-data；PUT /api/drilling/well-groups/{G}/library/wellbores/{B}/basic-data

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-3_ui.png`；涉及Network的同一请求另存`AC01-3_headers.png`、`AC01-3_payload.png`、`AC01-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC01-N1](#ac01-n1)、[AC01-N2](#ac01-n2)、[AC01-N3](#ac01-n3)、[AC01-N4](#ac01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac01-4"></a>
### AC01-4　保存工程配置

**操作。** 进入“工程参数管理→防碰评价与误差模型”，先保存现用配置到证据目录。仅在独立验收实例设：简化类别、恒定协方差模型、协方差矩阵`diag(9,9,9) m²`、误差椭球长半轴、半径直接求和、k=1、两井井径及附加余量0、三项扫描、步长1 m、手动初筛范围5000 m。保存后回读。工程默认配置影响同实例的新任务，执行期间不得让该实例同时承载正式实验作业。

**页面/位置：** `/drilling/basic/config`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-4_ui.png`；涉及Network的同一请求另存`AC01-4_headers.png`、`AC01-4_payload.png`、`AC01-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC01-N1](#ac01-n1)、[AC01-N2](#ac01-n2)、[AC01-N3](#ac01-n3)、[AC01-N4](#ac01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac01-5"></a>
### AC01-5　准备WPS记录工作簿

**操作。** 用WPS表格打开W000.csv，字符集UTF-8、分隔符逗号、首行列名，核对2001数据行，另存为`test_data/results/AC/W000.xlsx`，工作表名`survey`。不添加标题行或合并单元格。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-5_ui.png`；涉及Network的同一请求另存`AC01-5_headers.png`、`AC01-5_payload.png`、`AC01-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac01-6"></a>
### AC01-6　上传批量轨迹文件

**操作。** 在测试井组点击“导入文件→选择文件”，一次多选W000.csv～W100.csv，不选井口表、设计表、复测表或初始点子集。逐文件核对工程层级与同名井眼，文件用途选实钻测斜。通过“解析内容”查看MD、井斜、方位映射，确认总数。自动层级匹配缺失时在该行确认页面选择已建的对应井眼，不能默认全部落到W000。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions

**本步结果：** [AC01-R1](#ac01-r1)、[AC01-R3](#ac01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-6_ui.png`；涉及Network的同一请求另存`AC01-6_headers.png`、`AC01-6_payload.png`、`AC01-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac01-n1"></a>
**AC01-N1 Network查找：批量/单文件导入。**

- 在哪个动作后筛什么：在点导入前清空，过滤`method:POST /registry/sources`。批量选路径结尾`/sources/batch`，单文件选结尾`/sources`。
- 如何认定本次请求：Payload→Form Data核对files/file原名、sourcePaths、wellboreId/nodeId及用途。批量返回根rows按source_id与文件对应，不选review或cleaned-data读请求。
- 响应从哪层找、保存什么：批量根`total/succeeded/failed/rows[k]`；成功行的`source_id/file_id`用于后续，失败行`name/status/message`。保存import.har；不能以succeeded数量证明正式测点入库。

<a id="ac01-7"></a>
### AC01-7　核对解析并确认导入

**操作。** 确认每份文件时核对来源：m、deg、网格北、CRS为本实例局部坐标标识、深度基准MSL、高程0、首测点坐标等于井口表，测斜工具填`验收模拟测斜工具`，本版本误差参数沿用第4步。点击“预览差异→确定导入”，记录正式版本号、点数和质量状态；预览前500行不等于只导入500行。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/commit；GET /api/drilling/well-groups/{G}/registry/versions/{V}

**本步结果：** [AC01-R1](#ac01-r1)、[AC01-R2](#ac01-r2)、[AC01-R3](#ac01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-7_ui.png`；涉及Network的同一请求另存`AC01-7_headers.png`、`AC01-7_payload.png`、`AC01-7_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac01-n4"></a>
**AC01-N4 Network查找：原始方案分页与下载。**

- 在哪个动作后筛什么：先过滤`method:GET /registry/versions/`找所选设计V；文件下载可过滤`/source-export`或`/reduction-export`。
- 如何认定本次请求：选URL `/versions/V`精确匹配，别选compare。若翻页无新请求，查看首次响应stations完整数组；若页面实际发scoped-surveys分页，改筛`method:GET /api/drilling/scoped-surveys/B/versions/V`，Query page从1递增，响应在data.rows并有data.more；more=false才到末页。
- 响应从哪层找、保存什么：版本根`trajectory_kind/survey_version_id/stations/plot_stations`。完整数取stations；下载在All中选GET源导出，Headers Content-Type/Content-Disposition及浏览器实际下载文件核对，二进制不要求Response显示JSON。

<a id="ac01-8"></a>
### AC01-8　核对其他交换格式

**操作。** 选择W000，在同一个导入窗口多选第5步Excel及`exchange`的TXT、MWD列名CSV、两种WITSML、WITS、LIS，逐一查看2001点及映射。只需确认一份同源数据以检查去重，其余核对解析预览后取消业务确认，保留原基线版本；重复上传不能产生重复测点。WITS/LIS方位按网格北解释，本文件收敛角为0°。没有某格式入口、解析拒绝或字段错位时登记对应格式失败，不改用内部解析函数。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit

**本步结果：** [AC01-R1](#ac01-r1)、[AC01-R3](#ac01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-8_ui.png`；涉及Network的同一请求另存`AC01-8_headers.png`、`AC01-8_payload.png`、`AC01-8_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC01-N1](#ac01-n1)、[AC01-N2](#ac01-n2)、[AC01-N3](#ac01-n3)、[AC01-N4](#ac01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac01-9"></a>
### AC01-9　核对原始方案分页

**操作。** 在W000导入W000_design.csv，用途选设计轨迹，确认2601点，记录设计版本。进入再规划“原始方案”，检查分页前后MD连续，页码切换确实改变行。完成规划模块首次50例提交后，再执行会增长实测轨迹的接入章节。

**页面/位置：** `/drilling/basic/catalog`；`/drilling/tasks/replanning`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/commit；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码

**本步结果：** [AC01-R3](#ac01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-9_ui.png`；涉及Network的同一请求另存`AC01-9_headers.png`、`AC01-9_payload.png`、`AC01-9_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC01-N1](#ac01-n1)、[AC01-N2](#ac01-n2)、[AC01-N3](#ac01-n3)、[AC01-N4](#ac01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac01-10"></a>
### AC01-10　保存业务编号与原始证据

**操作。** 在WPS表格新建`test_data/results/验收记录.xlsx`。每章主表使用其编号命名，逐点/逐帧等明细另用④指定的附表名；仅主表前10列固定为：`需求编号、用例编号、工程路径、输入文件及版本、配置版本、预期结果、实际结果、判定、证据相对路径、缺陷编号`，后续追加本章测量字段。实际结果只在执行后填写；判定用通过、不通过、未执行、证据不足。Network按本次请求筛选，保存脱敏HAR，删除Cookie、令牌和口令。

**页面/位置：** `WPS表格/文字（本地文件）`；`当前业务页面→开发者工具Network/Performance`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存；不额外发送请求；筛选本章定位表中的既有请求，截图/保存HAR或性能记录

**本步结果：** [AC01-R2](#ac01-r2)、[AC01-R3](#ac01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-10_ui.png`；涉及Network的同一请求另存`AC01-10_headers.png`、`AC01-10_payload.png`、`AC01-10_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac01-11"></a>
### AC01-11　预检并物理清理本轮数据

**操作。** 全部模块完成取证后，先下载各源本轮账本与系统正式轨迹，停止模拟器全部IO源，在系统停用本轮全部连接器，等待本轮作业终态。打开模拟器“4 本轮物理清理”→“预检本轮系统数据”，核对run_id、well_group_id、before_counts、physical_file_count和fingerprint确为本轮，保存预检响应及截图。确认已保存证据后，在输入框粘贴完整本轮编号，点“物理清除本轮系统数据”。操作会删除本轮独立井组、井/井眼、文件、轨迹、接入日志和关联任务等实际记录及上传文件；不会把归档当删除。成功后下载清理结果，检查status=DELETED、executed=true、after_counts全0、protected_inputs_unchanged=true、cleanup_failures为空，再刷新系统目录确认本轮消失。PARTIAL或REFUSED都不能判清理完成，保留返回原因。跨工程共享、运行中任务及预检后范围变化会拒绝，不绕过保护。

**页面/位置：** 系统连接器页；`http://127.0.0.1:18800/acceptance`→4 本轮物理清理

**对应接口：** POST /api/drilling/centers/connectors/state?wellGroupId={G}（action=disable）；POST /api/bits/{bit_id}/actions（action=stop）；POST /api/acceptance/system-cleanup（模拟器：预检空JSON；执行execute=true、fingerprint及confirmation=本轮编号）

**本步结果：** [AC01-R4](#ac01-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-11_ui.png`；涉及Network的同一请求另存`AC01-11_headers.png`、`AC01-11_payload.png`、`AC01-11_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC01-N1](#ac01-n1)、[AC01-N2](#ac01-n2)、[AC01-N3](#ac01-n3)、[AC01-N4](#ac01-n4)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

执行完成后交付一份汇总工作簿、逐井正式轨道文件及导入原始证据。以下及后续各章的路径均为执行时实际保存位置；指南编写不生成测试结果。开始取证前在文件管理器创建表内父目录；同一轮沿用本目录，不同轮次须先保存旧轮次目录，禁止覆盖原件。

共用工作簿用WPS表格打开或新建后“另存为→Excel工作簿（.xlsx）”，保存到下表路径。各编号主表A～J列统一为：需求编号（本章ID）、用例编号（单次操作或事件ID）、工程路径（区块/井组/井/井眼及ID）、输入文件及版本（本次实际输入）、配置版本（生效参数记录）、预期结果（判据）、实际结果（实测值或错误）、判定（通过/不通过/未执行/证据不足）、证据相对路径（相对results的文件名及工作表/行号）、缺陷编号（失败项追踪号，无则留空）。数值明细使用下表指定的附表，不占用主表A～J列。

<a id="ac01-r1"></a>
### AC01-R1　文件导入汇总表

**对应操作：** [AC01-6](#ac01-6)、[AC01-7](#ac01-7)、[AC01-8](#ac01-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC01主表及AC01文件明细表

**字段/画面说明：** 明细每文件一行：格式=实际编码格式；井眼ID=正式归属；文件ID/版本ID=确认导入后的业务编号；输入/正式点数=源行数/正式测点数；最小/最大MD(m)=覆盖范围；MD/I/A最大差(m/°/°)=逐点比较最大绝对差；重复后新增数=第二次确认后增量；状态=已确认或仅预览

**取得方法：** 在“工程项目管理→文件→解析内容”取得预览行数；确认后在对应井眼实钻测斜版本页读取ID、点数、范围。WPS表格按MD对齐源表与正式下载表，逐列相减取MAX(ABS(差值))，填入明细并在AC01汇总各格式判定。仅预览的格式不填写正式版本ID。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC01-R1，对应操作AC01-6、AC01-7、AC01-8”。

<a id="ac01-r2"></a>
### AC01-R2　正式测点CSV

**对应操作：** [AC01-7](#ac01-7)、[AC01-10](#ac01-10)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W000_formal.csv`至`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W100_formal.csv`

**字段/画面说明：** MD(m)、井斜(°)、方位(°)为实际落库值；文件对应的版本ID在明细表登记

**取得方法：** 逐井打开本轮正式实钻版本，下载完整轨道表并按井名改为本结果列出的文件名。下载为Excel时保留原件，将数据页在WPS表格另存同名CSV，标注为格式转换件。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC01-R2，对应操作AC01-7、AC01-10”。

<a id="ac01-r3"></a>
### AC01-R3　截图及请求日志

**对应操作：** [AC01-6](#ac01-6)、[AC01-7](#ac01-7)、[AC01-8](#ac01-8)、[AC01-9](#ac01-9)、[AC01-10](#ac01-10)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/batch_mapping.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W000_parse.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W000_versions.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/design_page_01.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/design_page_02.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/import.har`

**字段/画面说明：** 依次证明批量归属、字段映射、正式版本、两页原始方案；HAR保留URL、状态码、请求及响应、时间

**取得方法：** 对第6～9步相应页面用系统截图保存PNG；Network勾选保留日志，操作后“保存全部为HAR”，移除Cookie、Authorization、口令再保存。其他格式截图将W000_parse中的parse改为实际格式名，例如W000_witsml20。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC01-R3，对应操作AC01-6、AC01-7、AC01-8、AC01-9、AC01-10”。

<a id="ac01-r4"></a>
### AC01-R4　本轮物理清理响应与截图

**对应操作：** [AC01-11](#ac01-11)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/runs/{本轮编号}/cleanup-preview.json`、同目录`cleanup-result.json`；`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-11_ui.png`

**字段/画面说明：** run_id、well_group_id、before_counts、after_counts、physical_file_count、deleted_upload_files、fingerprint、protected_inputs_unchanged、cleanup_failures、status；数量为实际表记录，不是隐藏数

**取得方法：** 按AC01-11在模拟器预检、输入完整编号执行并下载结果。服务器同时在本结果列出的目录保存JSON；result中status=DELETED且残留全0才完成。执行后在系统刷新目录，截图与JSON同时归档。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/AC01-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC01-R4，对应操作AC01-11”。

主表应给出已确认文件数、归属正确数、各格式最大字段差、重复新增数与清理残留数，不以“上传成功”代替这些数值。后续各章统一采用上述工作簿保存方式；Network取证逐步按③的N1～N12及各章定位表执行；JSON正文不自带URL/HTTP码，这两项及HAR条目号另记“Network请求索引”，不得向原响应添加伪造字段。分页响应须逐页保存；分析表另外注明原字段到表头的映射。没有下载入口或响应缺字段时记录缺失，不把人工整理表写成系统自动导出。

## ⑤ 结果分析
- 101份轨迹逐井正确归属，W001有3001点，其余各2001点；MD、井斜、方位逐列一致，质量可用，才通过批量导入项。仅上传成功、只看预览或行数一致不构成通过。
- Excel、CSV、TXT、WITSML两版本、MWD列名CSV及WITS/LIS分别判定；列名样例只证明该公开字段布局，不代表所有厂商专有文件均通过。
- 同源重复不新增测点、不错误建立新当前版本；设计和实钻用途分离。任一串井、单位错位、漏行或把实验井改为测试井均不通过。

# AC02 井口、方位基准和单位的坐标归一

## ① 测试数据

- 沿用AC01的W000、原基线版本及`test_data/reference/W000_positions.csv`，不重导井网。
- `test_data/exchange/W000_true.csv`为同2001点，源方位=网格方位+2°；`W000_magnetic.csv`为网格方位−3°；`W000_feet_rad.csv`为同一网格轨迹的ft/rad表达。磁偏角5°、收敛角2°，四份归一后应完全一致。
- 负例复用真北文件，在预览中清空收敛角及可归算投影信息，不新增负例文件。

## ② 测试环境

- 同一验收实例、Chromium：核对来源配置、归算预览及业务导出。
- WPS表格：按MD对齐坐标，计算三维差和方位环绕差，不调用系统坐标归算程序制作参考答案。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac02-1"></a>
### AC02-1　在AC01同一W000井眼打开测斜导入

**操作。** 在AC01同一W000井眼打开测斜导入，选择真北文件，导入方式完整导入，来源指北方向真北、单位m/deg、收敛角2°、井口0/0/0、MSL和高程0。点击“预览差异”，保存归一测点响应后取消确认，保持基线不变。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit

**本步结果：** [AC02-R2](#ac02-r2)、[AC02-R3](#ac02-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-1_ui.png`；涉及Network的同一请求另存`AC02-1_headers.png`、`AC02-1_payload.png`、`AC02-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac02-n1"></a>
**AC02-N1 Network查找：真北/磁北/英尺弧度三次预览。**

- 在哪个动作后筛什么：每次选择文件后先从GET `/sources/S/extractions`取得该文件E；输入`method:POST /extractions/E/preview`再点预览。
- 如何认定本次请求：Payload核对B、kind=ACTUAL、importMode=FULL，以及reference中`north_reference/length_unit/angle_unit/meridian_convergence/magnetic_declination`；按实际表单字段保存，不把其他文件E响应拿来比。
- 响应从哪层找、保存什么：根`normalized_reference`及其`source_reference`保留原单位/北向；`stations[k].md/inclination/azimuth/north/east/tvd`为归一值，`count/has_error/issues`为总数/质量。三次按各自文件名保存true/magnetic/feet_rad_preview.json。

<a id="ac02-n2"></a>
**AC02-N2 Network查找：缺收敛角拒绝/恢复与辅助版本。**

- 在哪个动作后筛什么：保持同一E，清空条件后再预览，过滤词不变，按两次Start Time区分；若使用专用核对井眼确认，另找`method:POST /extractions/E/commit`。
- 如何认定本次请求：核对缺失条件确实未传入，恢复时明确传2°；若前端阻止而无请求，截图说明“前端拒绝、无Network响应”。
- 响应从哪层找、保存什么：失败读HTTP码及`code/msg/detail`，恢复读stations/count；辅助版本取commit响应V再GET `/versions/V`的reference/stations。保存错误截图/响应并登记该E、B、V。

<a id="ac02-2"></a>
### AC02-2　在同一井眼预览磁北文件

**操作。** 在同一井眼预览磁北文件，填磁北、磁偏角5°、收敛角2°；再预览英尺/弧度文件，填网格北、ft/rad。三次都只预览，不反复切换正式版本。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit

**本步结果：** [AC02-R2](#ac02-r2)、[AC02-R3](#ac02-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-2_ui.png`；涉及Network的同一请求另存`AC02-2_headers.png`、`AC02-2_payload.png`、`AC02-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC02-N1](#ac02-n1)、[AC02-N2](#ac02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac02-3"></a>
### AC02-3　从Network保存三份预览返回的归算数值

**操作。** 从Network保存三份预览返回的归算数值，按响应中的MD、井斜、方位、N/E/TVD列复制到AC02逐点表，与独立坐标参考按MD匹配。若预览不提供完整坐标，使用本次W000下专用核对井眼确认这三份数据，各建一次；完成后保留至统一清理，不覆盖主井眼。

**页面/位置：** `当前业务页面→开发者工具Network/Performance`；`/drilling/basic/catalog`

**对应接口：** 不额外发送请求；筛选本章定位表中的既有请求，截图/保存HAR或性能记录；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [AC02-R1](#ac02-r1)、[AC02-R2](#ac02-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-3_ui.png`；涉及Network的同一请求另存`AC02-3_headers.png`、`AC02-3_payload.png`、`AC02-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC02-N1](#ac02-n1)、[AC02-N2](#ac02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac02-4"></a>
### AC02-4　在表中计算

**操作。** 在表中计算：位置差`SQRT((N实−N参)^2+(E实−E参)^2+(TVD实−TVD参)^2)`；角差`ABS(MOD(A实−A参+180,360)−180)`。换算后MD须覆盖0～2000 m且仍有2001点。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [AC02-R1](#ac02-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-4_ui.png`；涉及Network的同一请求另存`AC02-4_headers.png`、`AC02-4_payload.png`、`AC02-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac02-5"></a>
### AC02-5　预览真北负例

**操作。** 预览真北负例，清空收敛角且不提供投影坐标。记录拒绝信息与确认按钮状态；恢复2°后同一文件应可正常预览。禁止手填0°把缺失条件变成合法输入。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit

**本步结果：** [AC02-R3](#ac02-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-5_ui.png`；涉及Network的同一请求另存`AC02-5_headers.png`、`AC02-5_payload.png`、`AC02-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC02-N1](#ac02-n1)、[AC02-N2](#ac02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac02-r1"></a>
### AC02-R1　逐点归一对照表及数值汇总

**对应操作：** [AC02-3](#ac02-3)、[AC02-4](#ac02-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC02主表及AC02逐点表

**字段/画面说明：** 逐点表每种来源每MD一行：来源=true/magnetic/feet_rad；原MD/角度单位=输入声明；归一MD/I/A=m/°/网格方位°；系统N/E/TVD与参考N/E/TVD(m)=同基准坐标；位置差(m)、环绕角差(°)=第4步公式；辅助版本ID=仅在实际确认时填

**取得方法：** 将三份预览响应的完整测点数组分别复制至WPS表格，与reference/W000_positions.csv按归一MD匹配，按第4步填公式并下拉全部2001点。按来源筛选，用MAX求位置差及角差，在AC02填匹配点数、最大差和拒绝/恢复结果。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC02-R1，对应操作AC02-3、AC02-4”。

<a id="ac02-r2"></a>
### AC02-R2　归算原始响应

**对应操作：** [AC02-1](#ac02-1)、[AC02-2](#ac02-2)、[AC02-3](#ac02-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/true_preview.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/magnetic_preview.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/feet_rad_preview.json`

**字段/画面说明：** 原始测点、归一值、坐标及来源参数；没有的坐标字段标缺失

**取得方法：** 每次点预览后从Network复制本次响应保存；若改用专用核对井眼正式下载，再保存为同目录true_formal.csv、magnetic_formal.csv、feet_rad_formal.csv，并在表中指明替代证据和版本。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC02-R2，对应操作AC02-1、AC02-2、AC02-3”。

<a id="ac02-r3"></a>
### AC02-R3　来源及拒绝证据PNG

**对应操作：** [AC02-1](#ac02-1)、[AC02-2](#ac02-2)、[AC02-5](#ac02-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/true_source.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/magnetic_source.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/feet_rad_source.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/missing_convergence.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/restored_convergence.png`

**字段/画面说明：** 来源截图包含单位/北向/收敛角；负例截图包含错误全文、按钮状态；恢复截图含2°及成功预览

**取得方法：** 依次在来源表单、清空收敛角后的预览、恢复后的预览截图保存；表中登记与哪份JSON同一次操作。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/AC02-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC02-R3，对应操作AC02-1、AC02-2、AC02-5”。

## ⑤ 结果分析
- 三种来源表达与网格北基线2001点一一匹配、位置差≤0.01 m、方位环绕差≤10⁻⁶°，且源单位保留可追溯，才通过。
- 磁北采用`A网格=A磁+5−2`，真北采用`A网格=A真−2`。重复加角、英尺坐标当米、缺归算条件仍保存为有效数据均不通过。

# AC03 最小曲率轨迹计算精度

## ① 测试数据

- 使用AC01已保存的W000基线2001点及`test_data/reference/W000_positions.csv`；该参考以独立双精度三角公式积分，包含跨0°方位和近垂直段。
- `test_data/reference/commercial_positions.csv`仅有表头，等待同一W000数据、同插值和同坐标基准的外部参考，不能用系统自身导出回填。

## ② 测试环境

- Chromium：从系统取得正式轨迹坐标及版本信息。
- WPS表格：逐点对齐和差值统计。商业对标使用由参考数据提供方交付的CSV，执行人员不需要购置软件。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac03-1"></a>
### AC03-1　在“工程项目管理”选W000主井眼

**操作。** 在“工程项目管理”选W000主井眼，打开AC01记录的基线版本，确认最小曲率、网格北、m/deg、原点0/0/0及MSL。下载该版本完整轨道表，存为`test_data/results/AC/AC03/W000_system.csv`。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [AC03-R1](#ac03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-1_ui.png`；涉及Network的同一请求另存`AC03-1_headers.png`、`AC03-1_payload.png`、`AC03-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac03-n1"></a>
**AC03-N1 Network查找：确认正式坐标与完整精度。**

- 在哪个动作后筛什么：打开W000基线，过滤`method:GET /registry/versions/V`（V替换基线ID）；仅选路径结尾V而非stations、compare、source-export。
- 如何认定本次请求：G和V对应AC01记录；响应wellbore_id=B，trajectory_kind=ACTUAL。
- 响应从哪层找、保存什么：根`survey_version_id/reference/calculation_method`（若无该字段则记录缺失）、`stations[k].md/north/east/tvd`；不要取plot_stations。CSV下载来自本版本导出；公式/商业参考在本地比较，不需要再抓算法请求。

<a id="ac03-n2"></a>
**AC03-N2 Network查找：下载CSV/归算表对应关系。**

- 在哪个动作后筛什么：点下载时选All，过滤`/registry/versions/V/`；按实际按钮找到GET `/source-export`或`/reduction-export`，轨道CSV按钮也可能POST `/api/algorithm/survey/export`。
- 如何认定本次请求：GET核对V；POST核对Payload stations首末MD与基线、format=csv。
- 响应从哪层找、保存什么：Headers保留URL、状态、Content-Type、Content-Disposition，结果为实际下载文件W000_system.csv；HAR缺二进制text不当导出失败，需看实际文件能否打开及2001点。

<a id="ac03-2"></a>
### AC03-2　用WPS表格打开系统表和独立参考

**操作。** 用WPS表格打开系统表和独立参考，按MD升序；各应2001行、无重复键。在AC03逐点表中将系统N/E/TVD置于B～D列，参考置于E～G列，A列为共同MD，H2输入`=SQRT((B2-E2)^2+(C2-F2)^2+(D2-G2)^2)`并填充至H2002。用`=MAX(H2:H2002)`取得最大误差，筛选H>0.01取得超限点。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [AC03-R2](#ac03-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-2_ui.png`；涉及Network的同一请求另存`AC03-2_headers.png`、`AC03-2_payload.png`、`AC03-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac03-3"></a>
### AC03-3　抽核MD0、1、1000、2000及网格方位跨0°前后点

**操作。** 抽核MD0、1、1000、2000及网格方位跨0°前后点，确认没有方向跳变。按独立公式复算一个区间：`β=acos(cosI1 cosI2+sinI1 sinI2 cos(A2−A1))`，输入三角函数前转弧度；`RF=2 tan(β/2)/β`，β趋0时RF=1；三个增量分别为`ΔMD/2×RF×(sinI1 cosA1+sinI2 cosA2)`、对应sinA项、对应cosI项。比较的是完整精度导出值。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [AC03-R2](#ac03-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-3_ui.png`；涉及Network的同一请求另存`AC03-3_headers.png`、`AC03-3_payload.png`、`AC03-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac03-4"></a>
### AC03-4　从参考提供方取得W000逐点商业参考

**操作。** 从参考提供方取得W000逐点商业参考，同时取得软件版本、插值方法、单位、井口、深度基准、北向及源输入校验和；写入AC03表的参考信息区。导入商业参考CSV，重复第2步，以0.1 m作限值。参考为空或基准不一致时登记证据不足，不填0误差。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [AC03-R3](#ac03-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-4_ui.png`；涉及Network的同一请求另存`AC03-4_headers.png`、`AC03-4_payload.png`、`AC03-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac03-5"></a>
### AC03-5　将逐点比较表和最大误差保存到AC03

**操作。** 将逐点比较表和最大误差保存到AC03，引用下载文件及两个参考来源。无需再次导入原始测斜。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [AC03-R3](#ac03-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-5_ui.png`；涉及Network的同一请求另存`AC03-5_headers.png`、`AC03-5_payload.png`、`AC03-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac03-r1"></a>
### AC03-R1　正式轨迹原件及参数截图

**对应操作：** [AC03-1](#ac03-1)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/W000_system.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/W000_parameters.png`

**字段/画面说明：** CSV为MD(m)、N/E/TVD(m)完整精度坐标；截图为井眼、版本、最小曲率、单位、北向及原点

**取得方法：** 第1步在基线版本页下载完整轨道，保留原件；同页来源/计算参数截图。若原生格式非CSV，先保留下载原名，再在WPS表格转换CSV，不四舍五入。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC03-R1，对应操作AC03-1”。

<a id="ac03-r2"></a>
### AC03-R2　独立逐点误差表

**对应操作：** [AC03-2](#ac03-2)、[AC03-3](#ac03-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC03主表、AC03逐点表

**字段/画面说明：** 附表A=MD；B～D=系统N/E/TVD；E～G=独立参考N/E/TVD；H=三维位置差(m)；I=限值0.01 m；J=H>I；主表记录最大误差、对应MD、超限点数、匹配点数

**取得方法：** 按第2步在AC03逐点表写H列公式，下拉至2002行；MAX(H2:H2002)取最大值，筛选H等于最大值取MD，COUNTIF(H2:H2002;">0.01")取超限数。保存工作簿即可拿到可复算数值。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC03-R2，对应操作AC03-2、AC03-3”。

<a id="ac03-r3"></a>
### AC03-R3　商业参考及独立对标表

**对应操作：** [AC03-4](#ac03-4)、[AC03-5](#ac03-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/commercial_positions.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/commercial_source.txt`；工作簿AC03商业对照表

**字段/画面说明：** CSV为提供方同MD坐标；TXT为软件/版本、插值、单位、原点、北向、输入校验和及提供方；对照列与逐点表相同，限值0.1 m

**取得方法：** 由参考提供方交付原件，保存原始来源说明；WPS表格按MD对齐后复用位置差公式，在主表单列商业最大差及超限数。没有参考时不生成填零CSV，主表记证据不足。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/AC03-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC03-R3，对应操作AC03-4、AC03-5”。

## ⑤ 结果分析
- 独立双精度参考全部点位置差≤0.01 m；商业同插值参考全部点≤0.1 m，分别判定。平均误差不能抵消单点超限。
- 缺点、重复MD、对齐错误或参考来自同一待测实现时，比较证据无效；没有商业参考不能判商业对标通过。

# AC04 复测替换与多版本轨迹

## ① 测试数据

- 沿用W000基线；`test_data/network/W000_revision.csv`仍为2001点，仅MD1000井斜30°改30.01°，不改变其他源测点。
- 后续规划及连续接入仍以AC01基线为起始版本；本章复测在W000专用“复测核对”井眼进行一次，避免改动主井眼的固定输入。

## ② 测试环境

- Chromium：建立核对井眼、复测预览、版本比较、切换与下载。
- WPS表格：比较两版源测点和归算坐标；使用AC01相同字段与误差配置。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac04-1"></a>
### AC04-1　在W000下仅新建一次“复测核对”井眼

**操作。** 在W000下仅新建一次“复测核对”井眼，用W000.csv建立基线；这是隔离版本替换的副本，其他章节不新增同用途井眼。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/library/tree；POST /api/drilling/blocks；POST /api/drilling/well-groups；POST /api/drilling/well-groups/{G}/library/nodes；PUT /api/drilling/well-groups/{G}/library/nodes/{nodeId}；POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/commit；GET /api/drilling/well-groups/{G}/registry/versions/{V}

**本步结果：** [AC04-R1](#ac04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-1_ui.png`；涉及Network的同一请求另存`AC04-1_headers.png`、`AC04-1_payload.png`、`AC04-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac04-n1"></a>
**AC04-N1 Network查找：复测差异。**

- 在哪个动作后筛什么：在复测核对井眼选择文件，先取E，再过滤`method:POST /extractions/E/preview`。
- 如何认定本次请求：体内B必须为复测核对井眼，importMode=RESURVEY，parentVersionId=父V，replaceFromMd/replaceToMd均1000；kind=ACTUAL。
- 响应从哪层找、保存什么：预览根`change_summary/replacement_range/downstream_recalculation/stations`，保存revision_preview.json；在stations按md=1000找测量，变化清单与重算区间分开记录。

<a id="ac04-n2"></a>
**AC04-N2 Network查找：父子版/无变化/刷新读取。**

- 在哪个动作后筛什么：确定时筛`method:POST /extractions/E/commit`取得新V；刷新后筛`method:GET /registry/versions/`按父/新V各选一条。
- 如何认定本次请求：同B；父V与新V不混；再次相同文件只预览时不会产生新commit，请不要为补证额外确认。
- 响应从哪层找、保存什么：版本根`survey_version_id/parent_version_id/revision_summary/reference/stations/duplicate`。若页面版本比较发GET `/versions/父V/compare?otherId=新V`，读`changes[].md/change/before/after`及`affected_from_md/affected_to_md`。原件仍以两CSV为准。

<a id="ac04-2"></a>
### AC04-2　在该井眼导入W000_revision.csv

**操作。** 在该井眼导入W000_revision.csv，方式选“复测修订”，父版本选刚建的基线，起止测深均1000 m，修订说明填“MD1000模拟复测，井斜增加0.01°”。点“预览差异”，应仅列一处源测量修订，并列明下游重算范围。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit

**本步结果：** [AC04-R1](#ac04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-2_ui.png`；涉及Network的同一请求另存`AC04-2_headers.png`、`AC04-2_payload.png`、`AC04-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC04-N1](#ac04-n1)、[AC04-N2](#ac04-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac04-3"></a>
### AC04-3　点“确定导入”

**操作。** 点“确定导入”，记录新版本和父版本。下载两版轨道表，确认MD≤999的坐标与源测量不变，MD1000及之后按新测量重新归算；新版本仍2001点。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/extractions/{E}/commit；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [AC04-R1](#ac04-r1)、[AC04-R2](#ac04-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-3_ui.png`；涉及Network的同一请求另存`AC04-3_headers.png`、`AC04-3_payload.png`、`AC04-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC04-N1](#ac04-n1)、[AC04-N2](#ac04-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac04-4"></a>
### AC04-4　在版本列表分别打开父版和新版

**操作。** 在版本列表分别打开父版和新版，核对测斜工具、来源文件、修订说明、版本关系及表格值。刷新页面再次读取，不以未保存预览代替持久版本。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [AC04-R2](#ac04-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-4_ui.png`；涉及Network的同一请求另存`AC04-4_headers.png`、`AC04-4_payload.png`、`AC04-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC04-N1](#ac04-n1)、[AC04-N2](#ac04-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac04-5"></a>
### AC04-5　在新版再次预览相同复测文件

**操作。** 在新版再次预览相同复测文件，记录无变化复用行为；取消后回到主井眼核对基线版本号和末点MD2000未变。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/preview；只预览时不发commit；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [AC04-R3](#ac04-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-5_ui.png`；涉及Network的同一请求另存`AC04-5_headers.png`、`AC04-5_payload.png`、`AC04-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC04-N1](#ac04-n1)、[AC04-N2](#ac04-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac04-r1"></a>
### AC04-R1　两版轨迹及差异响应

**对应操作：** [AC04-1](#ac04-1)、[AC04-2](#ac04-2)、[AC04-3](#ac04-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/parent.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/revised.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/revision_preview.json`

**字段/画面说明：** CSV含MD/I/A及N/E/TVD；JSON为修订点、父版本和重算范围的原始返回

**取得方法：** 在复测核对井眼分别打开父版/新版下载，重命名parent/revised；确定导入前从Network复制预览响应。版本ID在AC04表关联，不用主井眼版本替代。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC04-R1，对应操作AC04-1、AC04-2、AC04-3”。

<a id="ac04-r2"></a>
### AC04-R2　源测量及坐标差异表

**对应操作：** [AC04-3](#ac04-3)、[AC04-4](#ac04-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC04主表及AC04差异表

**字段/画面说明：** 每MD一行：父/新版ID、父/新I/A、ΔI/ΔA(°)、父/新N/E/TVD(m)、三维差(m)、源测量是否变化；摘要记录总点数、首个/末个坐标变化MD、旧版可读/刷新一致/主井未变

**取得方法：** WPS表格按MD合并两CSV，相减并筛选非零；独立列出MD999、1000、1001、2000四行。源测量变化数用COUNTIF统计，应只有一处；重算范围同时对照预览响应，不能仅凭非零差推断重算执行范围。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC04-R2，对应操作AC04-3、AC04-4”。

<a id="ac04-r3"></a>
### AC04-R3　版本持久化截图

**对应操作：** [AC04-5](#ac04-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/version_sources.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/revised_after_refresh.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/main_baseline.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/no_change_preview.png`

**字段/画面说明：** 含父子关系、来源及修订原因、刷新后值、主井基线版本/MD、再次预览无变化结果

**取得方法：** 第4～5步分别截图；在主表填写各截图对应版本和检查结果。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/AC04-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC04-R3，对应操作AC04-5”。

## ⑤ 结果分析
- 仅指定测量被替换、下游归算更新、父版本可读、修订来源完整、主井眼固定输入未变才通过。
- 覆盖原文件、改写旧版、漏重算下游、无变化重复增版或数据串到主井眼均不通过。

# AC05 三项防碰扫描、绕行圆柱和最近距离精度

## ① 测试数据

- 常规使用W000与W001～W050的已有版本；几何对照使用同一井网中W089与W100：异深3 m、正交水平轨迹，最近距离3 m，本井MD37 m、邻井MD42 m；水平面无交点。
- W090与W099为平行垂直井，距离30 m，最近点不唯一。两组均已在AC01导入，不新增文件。
- `test_data/reference/commercial_distances.csv`为外部同插值、同扫描方法与步长的参考输入，当前只有表头。

## ② 测试环境

- Chromium：任务中心防碰评价、三方法明细、图例、图形导出和Network。
- WPS表格：距离及MD对照，独立几何计算和参考数据差值。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac05-1"></a>
### AC05-1　进入“任务中心→防碰评价”

**操作。** 进入“任务中心→防碰评价”，选W000主井眼，在“参与扫描的邻井”选择W001～W050，点“保存邻井关系”。“扫描设置”选三项扫描、最大扫描点间距1 m，保存任务配置，点“执行防碰扫描”。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC05-R1](#ac05-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-1_ui.png`；涉及Network的同一请求另存`AC05-1_headers.png`、`AC05-1_payload.png`、`AC05-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac05-n1"></a>
**AC05-N1 Network查找：三扫描主结果及不同步长。**

- 在哪个动作后筛什么：点击执行前输入`method:POST /anti-collision/network-scan`，主请求为POST `/api/algorithm/anti-collision/network-scan`。
- 如何认定本次请求：Payload `well_group_id/reference_survey_version_id/neighbors[].survey_version_id/step/error_model.distance_method`：50邻井、步长1/0.5/2、方法all；单项为closest/normal_plane/horizontal_plane。
- 响应从哪层找、保存什么：根`task_id/status/results/neighbor_count/min_distance/minimum_sf/timing`；展开results[k]按`neighbor_survey_version_id`找井，读`scan_methods[j].method/status/min_distance/reference_md/neighbor_md/sf/sf_reference_md/sf_neighbor_md`。同一响应有全部方法，不找3条POST。存各工况主JSON。

<a id="ac05-n2"></a>
**AC05-N2 Network查找：完整曲线/同位置半径/圆柱数据。**

- 在哪个动作后筛什么：主响应取得T；打开扫描曲线后输入`method:GET /automation/collision-profile`，路径 `/api/drilling/well-groups/G/automation/collision-profile`。
- 如何认定本次请求：Payload查询`taskId=T/surveyVersionId=邻井V`两者都匹配；每个邻井请求分别保存，不能只拿最危险井。
- 响应从哪层找、保存什么：根即单井对：`neighbor_survey_version_id/profile[k]`；行按`md/neighbor_md/distance_method`定位，读取`center_distance/sf/reference_radius/neighbor_radius/risk_level/reference_point/neighbor_point`。主响应只有profile_blocks时必须取此GET；每井追加保存`profile_邻井V.json`于AC05目录。

<a id="ac05-n3"></a>
**AC05-N3 Network查找：风险代表点分页与历史。**

- 在哪个动作后筛什么：扫表翻页如有GET `/automation/collision-rows`，看Payload `taskId/page/limit`；历史过滤`method:GET /task-history/COLLISION`。
- 如何认定本次请求：collision-rows总数是风险/代表点，不是150条方法记录；历史列表按`rows[k].record_key=COLLISION:T`再点详情。
- 响应从哪层找、保存什么：collision-rows根`rows/total/page/limit`；历史详情根`record.result_summary_json`为字符串需按N7读，`riskResults[].result_json`为井对结果。任务/版本/方法一致才可与主结果对应。

<a id="ac05-2"></a>
### AC05-2　打开“防碰详情”

**操作。** 打开“防碰详情”，检查50井各三方法的状态，共150条方法记录。分页查看全部，不只看最危险井。分别记录各方法最近距离、本井MD、邻井MD及最小SF；距离最小与SF最小的位置分别保存。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC05-R1](#ac05-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-2_ui.png`；涉及Network的同一请求另存`AC05-2_headers.png`、`AC05-2_payload.png`、`AC05-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC05-N1](#ac05-n1)、[AC05-N2](#ac05-n2)、[AC05-N3](#ac05-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac05-3"></a>
### AC05-3　在同一页面依次选最近距离、法面、水平面各执行一次

**操作。** 在同一页面依次选最近距离、法面、水平面各执行一次，再恢复三项扫描，核对同一井对结果对应；步长改0.5、2 m各保存并执行，刷新确认值生效，最终恢复1 m。每次结果以任务号区分，沿用相同输入版本。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision；GET /api/drilling/well-groups/{G}/registry/workspace/anticollision；实际相机状态是否包含在Payload须按AC13检查

**本步结果：** [AC05-R2](#ac05-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-3_ui.png`；涉及Network的同一请求另存`AC05-3_headers.png`、`AC05-3_payload.png`、`AC05-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC05-N1](#ac05-n1)、[AC05-N2](#ac05-n2)、[AC05-N3](#ac05-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac05-4"></a>
### AC05-4　打开绕行圆柱图

**操作。** 打开绕行圆柱图，核对50邻井同图、角度与径向刻度、测深标记、风险标识；逐个点W001和W002图例隐藏及恢复，其他井保留。点击一个扫描位置，记录两井MD后在3D查看对应连线；不把包络外壳当绕行圆柱图。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC05-R2](#ac05-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-4_ui.png`；涉及Network的同一请求另存`AC05-4_headers.png`、`AC05-4_payload.png`、`AC05-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC05-N1](#ac05-n1)、[AC05-N2](#ac05-n2)、[AC05-N3](#ac05-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac05-5"></a>
### AC05-5　切W089为参考井

**操作。** 切W089为参考井，仅选W100，按相同设置扫描。最近距离及法面应3 m、MD37/42；水平面应明确无交点。再切W090与W099，距离应30 m；最近点非唯一时不要求固定MD，但两点距离及平行几何须成立。结束后切回W000及50邻井。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC05-R3](#ac05-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-5_ui.png`；涉及Network的同一请求另存`AC05-5_headers.png`、`AC05-5_payload.png`、`AC05-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC05-N1](#ac05-n1)、[AC05-N2](#ac05-n2)、[AC05-N3](#ac05-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac05-6"></a>
### AC05-6　在第5步几何井对上取得外部参考

**操作。** 在第5步几何井对上取得外部参考，填入商业距离CSV：方法用`closest/normal_plane/horizontal_plane`，步长1 m，附两井版本和插值信息。无交点不填0。按井对+方法+步长一一对应，在AC05计算`ABS(系统距离−参考距离)`。缺参考或有效方法缺行时保留证据不足。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [AC05-R3](#ac05-r3)、[AC05-R4](#ac05-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-6_ui.png`；涉及Network的同一请求另存`AC05-6_headers.png`、`AC05-6_payload.png`、`AC05-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac05-r1"></a>
### AC05-R1　扫描原始响应

**对应操作：** [AC05-1](#ac05-1)、[AC05-2](#ac05-2)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W000_50_step1.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W000_50_step0p5.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W000_50_step2.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W089_W100.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W090_W099.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/profile_邻井V.json`（邻井V换实际版本ID）

**字段/画面说明：** 含任务号、输入版本、扫描配置、逐井逐方法状态与距离/SF/双井MD；无交点保留原状态而非0

**取得方法：** 按③定位POST network-scan的完整结果响应，50井三方法均在results中；全量profile另取每井collision-profile。只有实际服务端分页接口才在扩展名前加_page001、_page002，不为本地分页伪造请求；单方法任务另存W000_50_closest.json、_normal_plane.json、_horizontal_plane.json。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC05-R1，对应操作AC05-1、AC05-2”。

<a id="ac05-r2"></a>
### AC05-R2　方法及几何对照表

**对应操作：** [AC05-3](#ac05-3)、[AC05-4](#ac05-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC05主表、AC05方法明细、AC05几何对照

**字段/画面说明：** 关联键=任务+参考井版本+邻井版本+方法+步长；状态=完成/无交点/失败；D(m)=该方法最近距；MD本/邻(m)=D对应位置；SF最小及其双MD=另一独立极小位置；参考D/误差(m)=几何或商业参考对照

**取得方法：** 将响应逐井数组展开，再把每井三方法展开成3行，用WPS表格录入原字段映射。1 m主任务应150行；按井对取有效D的MIN与综合D核对。几何表填理论3 m、30 m及双MD37/42，商业参考仅在提供方交付后填，误差用ABS(系统D−参考D)。摘要给出方法总数、缺行数、最大几何/商业误差。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC05-R2，对应操作AC05-3、AC05-4”。

<a id="ac05-r3"></a>
### AC05-R3　绕行圆柱原图及联动证据

**对应操作：** [AC05-5](#ac05-5)、[AC05-6](#ac05-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/cylinder.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/cylinder_W001_hidden.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/cylinder_selected_3d.png`

**字段/画面说明：** 圆柱图含50井图例、角度/径向/MD刻度；后两图对应隐藏及同一双井MD连线

**取得方法：** 在图内下载或“导出当前图形PNG”保存第一图；操作图例和选点后分别截图。无导出入口时第一图也截图，并在主表写明缺失。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC05-R3，对应操作AC05-5、AC05-6”。

<a id="ac05-r4"></a>
### AC05-R4　商业距离参考原件

**对应操作：** [AC05-6](#ac05-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/commercial_distances.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/commercial_source.txt`

**字段/画面说明：** 同井对/方法/步长/版本的D与双MD；说明插值和软件版本

**取得方法：** 从外部参考提供方取得并原样保存，按关联键加入AC05几何对照；无交点留空且保留状态，不生成伪参考数值。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/AC05-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC05-R4，对应操作AC05-6”。

## ⑤ 结果分析
- 三项均实际执行，综合最近距取有效方法的最小值；方法平面约束不同，不要求三种距离相等。无交点应单列，不能伪造距离或安全结论。
- 几何算例偏差≤0.01 m；外部同插值参考每有效方法偏差≤0.1 m。三个步长实际生效且默认1 m。
- 圆柱图同图图例可控制全部邻井；缺井、静默漏算、双井MD颠倒或用最小SF位置冒充最近距位置均不通过。

# AC06 分离系数公式和不确定性模型配置

## ① 测试数据

- 沿用W090与W099，平行距离30 m；各版本恒定协方差`diag(9,9,9)`，长半轴半径各3 m，k=1时SF=5，k=2时SF=2.5。
- 同一W000与W002用于切换ISCWSA及简化模型。负例为k=0、负误差幅值、非有限值，只在配置输入中尝试，不另造轨迹文件。

## ② 测试环境

- Chromium：工程参数管理、测斜版本误差参数、任务输入与结果。
- WPS表格：核对同位置D、r1、r2、k及公式；独立计算不调用算法服务。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac06-1"></a>
### AC06-1　打开AC01保存的基线配置

**操作。** 打开AC01保存的基线配置，确认半径方法为误差椭球长半轴、SF组合为半径直接相加、k1、井径和余量0；打开W090/W099正式版本，确认协方差参数一致。

**页面/位置：** `/drilling/basic/config`；`/drilling/basic/catalog`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [AC06-R1](#ac06-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-1_ui.png`；涉及Network的同一请求另存`AC06-1_headers.png`、`AC06-1_payload.png`、`AC06-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac06-n1"></a>
**AC06-N1 Network查找：全局k和模型配置回读。**

- 在哪个动作后筛什么：参数保存前过滤`method:POST /api/drilling/engineering-config`，保存后刷新改`method:GET /api/drilling/engineering-config/current`。
- 如何认定本次请求：POST体`engineeringConfigVersion/algorithmDefaults.errorModel`；GET响应`config_version`对应本轮；k、半径算法及模型设置在errorModel中核对。
- 响应从哪层找、保存什么：GET根`algorithm_defaults_json`按N7解析→`errorModel`；保存model_k1/model_k2。不要找不存在的model_k1接口，文件名由操作者命名。

<a id="ac06-n2"></a>
**AC06-N2 Network查找：版本误差参数和ISCWSA切换。**

- 在哪个动作后筛什么：版本参数页保存时过滤`method:POST /versions/V/measurement-parameters`；若页面保存井眼误差，实际是PUT `/wellbores/B/trajectory-uncertainty`，以点击后Headers为准。
- 如何认定本次请求：先核对V或B；保存返回版本时记录新的survey_version_id。回读GET `/versions/新V`或GET `/wellbores/B/trajectory-uncertainty`，不能仍引用旧版本。
- 响应从哪层找、保存什么：版本根`reference.uncertainty/effective_uncertainty`；井眼根`configured/uncertainty`。保留model_version/settings与逐项误差及单位；ISCWSA/简化两次分别存模型原件。

<a id="ac06-2"></a>
### AC06-2　在防碰评价选择这两井

**操作。** 在防碰评价选择这两井，三项扫描1 m，保存并执行。Network响应按同一profile位置取得D、两井半径和SF；AC06公式表列B～E依次填D、r1、r2、k，F2输入`=B2/(E2*(C2+D2))`，G列填系统SF，H2输入`=ABS(F2-G2)`。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC06-R1](#ac06-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-2_ui.png`；涉及Network的同一请求另存`AC06-2_headers.png`、`AC06-2_payload.png`、`AC06-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac06-n3"></a>
**AC06-N3 Network查找：同一profile行复算SF。**

- 在哪个动作后筛什么：按AC05三扫描定位POST，再按T与邻井V过滤`method:GET /automation/collision-profile`。
- 如何认定本次请求：k1/k2两次用各自T；在同一md+neighbor_md+distance_method上比较。
- 响应从哪层找、保存什么：`profile[k].center_distance/reference_radius/neighbor_radius/sf`，不是全局min_distance与minimum_sf拼成一组。profile_k1/k2及iscwsa/simplified_profile各存对应GET整份响应。负参数若前端拦截无POST，保留校验截图，不捏造拒绝响应。

<a id="ac06-3"></a>
### AC06-3　将k改2保存

**操作。** 将k改2保存，回读配置、重新扫描同一井对，检查D与半径未变、SF减半。不能拿上一次缓存结果当本次结果。恢复k1。

**页面/位置：** `/drilling/basic/config`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC06-R2](#ac06-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-3_ui.png`；涉及Network的同一请求另存`AC06-3_headers.png`、`AC06-3_payload.png`、`AC06-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC06-N1](#ac06-n1)、[AC06-N2](#ac06-n2)、[AC06-N3](#ac06-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac06-4"></a>
### AC06-4　保存W000与W002当前版本参数

**操作。** 保存W000与W002当前版本参数。在工具参数核对页面选择ISCWSA工具误差模型，使用界面提供的完整默认误差项，记录每项幅值和单位；形成独立参数版本后重新扫描。再用简化模型相同轨迹扫描。比较两次实际模型标识、半径和SF，不预设两种模型结果应相等。页面不能形成或选择不同参数版本时登记配置链路缺失，不改数据库绕过。

**页面/位置：** `/drilling/basic/config`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC06-R3](#ac06-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-4_ui.png`；涉及Network的同一请求另存`AC06-4_headers.png`、`AC06-4_payload.png`、`AC06-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC06-N1](#ac06-n1)、[AC06-N2](#ac06-n2)、[AC06-N3](#ac06-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac06-5"></a>
### AC06-5　在输入框尝试k0、负误差幅值及NaN

**操作。** 在输入框尝试k0、负误差幅值及NaN，记录输入阻止或保存拒绝；刷新确认原有效参数未被覆盖。恢复AC01验收配置，记录恢复后的配置版本；不向界面备注写测试过程。

**页面/位置：** `/drilling/basic/config`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）

**本步结果：** [AC06-R4](#ac06-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-5_ui.png`；涉及Network的同一请求另存`AC06-5_headers.png`、`AC06-5_payload.png`、`AC06-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC06-N1](#ac06-n1)、[AC06-N2](#ac06-n2)、[AC06-N3](#ac06-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac06-r1"></a>
### AC06-R1　模型配置及同位置剖面响应

**对应操作：** [AC06-1](#ac06-1)、[AC06-2](#ac06-2)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/model_k1.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/model_k2.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/profile_k1.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/profile_k2.json`

**字段/画面说明：** 模型ID/版本、协方差(m²)、半径定义、k；剖面为同一双井位置的D/r1/r2(m)、SF与双MD

**取得方法：** 参数保存后刷新，从Network复制回读响应；每个k完成扫描后复制剖面响应。必须有同位置半径，只有全局最小D和最小SF时标证据不齐。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC06-R1，对应操作AC06-1、AC06-2”。

<a id="ac06-r2"></a>
### AC06-R2　SF公式复核表

**对应操作：** [AC06-3](#ac06-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC06主表及AC06公式表

**字段/画面说明：** A=本井MD，B=D(m)，C=r1(m)，D=r2(m)，E=k，F=复算SF，G=系统SF，H=绝对差；附模型版本和邻井MD

**取得方法：** 用WPS表格录入同位置数据，F2输入=B2/(E2*(C2+D2))，H2输入=ABS(F2-G2)，逐行下拉。主表列k=1/k=2系统SF、复算SF、最大差、配置回读是否一致，不将示例5/2.5填为实测值。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC06-R2，对应操作AC06-3”。

<a id="ac06-r3"></a>
### AC06-R3　ISCWSA/简化模型切换原件及对照

**对应操作：** [AC06-4](#ac06-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/iscwsa_model.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/iscwsa_profile.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/simplified_model.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/simplified_profile.json`；工作簿AC06模型表

**字段/画面说明：** 模型ID/版本、逐误差项幅值/单位、半径定义、输入轨迹版本、同MD半径/SF；两模型结果不要求相同

**取得方法：** 第4步每次保存参数版本并回读，Network复制模型与扫描剖面响应；WPS表格按同井对/同MD列两版模型ID、半径和SF，检查实际切换链路和来源。入口缺失或模型ID未变时登记失败，不造参数版本。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC06-R3，对应操作AC06-4”。

<a id="ac06-r4"></a>
### AC06-R4　参数拒绝与恢复PNG

**对应操作：** [AC06-5](#ac06-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/negative_error.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/nonfinite_error.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/invalid_k.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/model_restored.png`

**字段/画面说明：** 参数值、校验全文、保存按钮状态以及最终恢复k=1的配置

**取得方法：** 对第③节所列非法配置逐次截图；恢复后刷新截图并核对回读。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/AC06-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC06-R4，对应操作AC06-5”。

## ⑤ 结果分析
- 基准公式`SF=D/[k×(r1+r2)]`在同位置数值差≤10⁻⁹，30 m算例SF分别5和2.5；配置修改持久生效才通过。
- ISCWSA或经验模型实际参与不确定半径计算，模型、参数、单位及版本可追溯；只更换页面名称不通过。
- 非法配置未覆盖旧配置。缺半径、缺测量历史或分子分母取自不同MD时不判公式通过。

# AC07 四级风险边界与自定义阈值

## ① 测试数据

- 沿用W090作参考、W091～W099作邻井；距离依次5、5.001、6、6.000006、9、9.000006、15、15.000006、30 m，均为已导入的平行垂直井。
- `test_data/reference/sf_boundaries.csv`列明r1=r2=3、k1的SF和预期等级，覆盖等号及阈值上方10⁻⁶。

## ② 测试环境

- Chromium：参数保存、逐井评价及颜色核对。
- WPS表格：按SF边界表逐行比对；使用导出完整值，避免页面三位小数掩盖边界。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac07-1"></a>
### AC07-1　确认AC06已恢复基准模型和k1；风险阈值红1、橙1.5

**操作。** 确认AC06已恢复基准模型和k1；风险阈值红1、橙1.5、黄2.5、中心距红线5 m。保存并刷新回读。

**页面/位置：** `/drilling/basic/config`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）

**本步结果：** [AC07-R1](#ac07-r1)、[AC07-R2](#ac07-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-1_ui.png`；涉及Network的同一请求另存`AC07-1_headers.png`、`AC07-1_payload.png`、`AC07-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac07-n2"></a>
**AC07-N2 Network查找：负例与恢复。**

- 在哪个动作后筛什么：倒置输入先截图；确实发出请求时仍筛POST engineering-config，恢复后筛GET `/engineering-config/current`。
- 如何认定本次请求：Start Time区分被拒与恢复；确认工程配置版本仅成功保存才变更。
- 响应从哪层找、保存什么：拒绝读HTTP+code/msg/detail；恢复读config_version与thresholds。default/custom/distance5/distance4p9各JSON对应不同T，写入索引。

<a id="ac07-2"></a>
### AC07-2　W090选择W091～W099全部9邻井

**操作。** W090选择W091～W099全部9邻井，三项扫描1 m，执行并记录每井方法明细、D、SF、最终等级和两指标等级。与边界表逐行对应。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC07-R1](#ac07-r1)、[AC07-R2](#ac07-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-2_ui.png`；涉及Network的同一请求另存`AC07-2_headers.png`、`AC07-2_payload.png`、`AC07-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac07-n1"></a>
**AC07-N1 Network查找：默认/自定义/中心距独立门槛。**

- 在哪个动作后筛什么：配置POST/回读GET同AC06；扫描筛`method:POST /anti-collision/network-scan`，每次只提交本工况一次。
- 如何认定本次请求：先核对reference_survey_version_id属于W090；默认/自定义9井，独立门槛为W091；Payload thresholds与本工况一致，邻井版本正确。
- 响应从哪层找、保存什么：配置`algorithm_defaults_json.thresholds`中`redSf/orangeSf/yellowSf/redDistance`；扫描根results[k]按邻井V取`sf/min_distance/operating_risk_level`及profile中的`spacing_risk_level/separation_factor_risk_level/risk_level`，完整精度用于边界，不读页面四舍五入。

<a id="ac07-3"></a>
### AC07-3　中心距独立门槛

**操作。** 中心距独立门槛：保持W090/W091，先保留k1和协方差，记录D5直接红；再将红色SF阈值降低到0.1、橙0.2、黄0.3，D5仍应红。将中心距门槛改4.9重新扫描，该井对按SF划分应蓝；恢复中心距5。

**页面/位置：** `/drilling/basic/config`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC07-R1](#ac07-r1)、[AC07-R2](#ac07-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-3_ui.png`；涉及Network的同一请求另存`AC07-3_headers.png`、`AC07-3_payload.png`、`AC07-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC07-N1](#ac07-n1)、[AC07-N2](#ac07-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac07-4"></a>
### AC07-4　自定义SF门槛设红0.8、橙1.2、黄2.0

**操作。** 自定义SF门槛设红0.8、橙1.2、黄2.0，重新扫描9井，按新值逐行复算等级并刷新回读；再尝试红2、橙1的倒置输入，记录拒绝。恢复默认1/1.5/2.5及中心距5。

**页面/位置：** `/drilling/basic/config`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC07-R3](#ac07-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-4_ui.png`；涉及Network的同一请求另存`AC07-4_headers.png`、`AC07-4_payload.png`、`AC07-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC07-N1](#ac07-n1)、[AC07-N2](#ac07-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac07-5"></a>
### AC07-5　切回W000和50邻井

**操作。** 切回W000和50邻井，确认后续任务采用恢复配置；本章不重新上传边界井。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-5_ui.png`；涉及Network的同一请求另存`AC07-5_headers.png`、`AC07-5_payload.png`、`AC07-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC07-N1](#ac07-n1)、[AC07-N2](#ac07-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac07-r1"></a>
### AC07-R1　边界分级对照表

**对应操作：** [AC07-1](#ac07-1)、[AC07-2](#ac07-2)、[AC07-3](#ac07-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC07主表及AC07边界表

**字段/画面说明：** 每井对/配置一行：邻井、D(m)、SF、SF各门槛、中心距门槛(m)、预期等级、实际等级、触发指标、是否一致；触发指标区分SF、D或两者

**取得方法：** 从W090与各边界邻井详情复制实际D/SF/级别；将参数回读门槛填入表，按③节边界含等号规则写WPS表格 IF判定预期等级，与系统等级逐行比较；主表给出默认/自定义/中心距单独触发的样本数及不一致数。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC07-R1，对应操作AC07-1、AC07-2、AC07-3”。

<a id="ac07-r2"></a>
### AC07-R2　分级及配置响应

**对应操作：** [AC07-1](#ac07-1)、[AC07-2](#ac07-2)、[AC07-3](#ac07-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/default_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/custom_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/distance5_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/distance4p9_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/thresholds.json`

**字段/画面说明：** 原始每井D/SF/等级/触发原因及生效阈值版本；分页命名加_page001起

**取得方法：** 在默认/自定义及中心距5 m、4.9 m各工况完成后，Network分别复制逐井分级响应；保存前后参数回读响应分别在thresholds文件名前加before_、after_，主表指明与结果任务对应关系。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC07-R2，对应操作AC07-1、AC07-2、AC07-3”。

<a id="ac07-r3"></a>
### AC07-R3　非法门槛及恢复截图

**对应操作：** [AC07-4](#ac07-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/invalid_thresholds.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/default_restored.png`

**字段/画面说明：** 倒置门槛拒绝全文及最终恢复配置

**取得方法：** 在参数表单执行③节负例后截图；恢复默认、刷新再截图。不以人工配色代替实际分级响应。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/AC07-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC07-R3，对应操作AC07-4”。

## ⑤ 结果分析
- 默认SF≤1红，(1,1.5]橙，(1.5,2.5]黄，>2.5蓝；D≤5直接红，两指标取更危险等级，全部9井正确才通过。
- 自定义门槛实际改变结果、刷新后持久有效、非法顺序拒绝；边界值显示四舍五入但后台判定正确不算缺陷，须依据完整导出值核查。

# AC08 三维风险呈现与栏目内二维联动

## ① 测试数据

- 复用W000及50邻井、AC05已完成结果，包含轨迹、最近井对、SF曲线；使用AC07边界井结果补充红橙黄蓝显示，不新增图形专用数据。
- 规划栏目引用PL01保存的结果；预测与实时大屏引用同一W000接入后的结果。缺少结果时先完成对应业务步骤，不填写模拟通过记录。

## ② 测试环境

- Chromium可见窗口、鼠标、屏幕截图/系统录屏：检查操作响应及文字布局。
- 同一实例的防碰、再规划、预测、实时大屏页面；不跨栏目共享相机状态作为合格要求。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac08-1"></a>
### AC08-1　防碰页打开3D轨迹

**操作。** 防碰页打开3D轨迹，核对主井及邻井数量、风险井段着色、最近距离连线与详情值；在SF随井深曲线上点选一处，记录井对及MD，切3D检查标记、聚焦和连线是否落在相应两点。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC08-R1](#ac08-r1)、[AC08-R2](#ac08-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-1_ui.png`；涉及Network的同一请求另存`AC08-1_headers.png`、`AC08-1_payload.png`、`AC08-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac08-n1"></a>
**AC08-N1 Network查找：联动只用浏览器交互证据。**

- 在哪个动作后筛什么：旋转/平移/缩放/隐藏/聚焦通常是本地绘图动作，不要求它们产生新Network请求。
- 如何认定本次请求：引用AC05同T结果及各栏目已有任务；视频中的任务/井眼/MD要一致。
- 响应从哪层找、保存什么：若需核对选点原值，用AC05的collision-profile按邻井V、md、方法找行；规划用PL01的result.trajectory，预测/大屏已有结果按AC11 latest对应版本查。本章不能用HTTP成功证明联动、声音或无遮挡。

<a id="ac08-2"></a>
### AC08-2　在3D拖动水平旋转90°

**操作。** 在3D拖动水平旋转90°，滚轮放大两档，选择平移工具将轨迹移至视窗右侧；切2D投影，检查中心、尺度及剖面方向对应。二维只检查其投影可表达的平移、缩放与剖面方位，不要求产生空间俯仰角。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC08-R1](#ac08-r1)、[AC08-R2](#ac08-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-2_ui.png`；涉及Network的同一请求另存`AC08-2_headers.png`、`AC08-2_payload.png`、`AC08-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC08-N1](#ac08-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac08-3"></a>
### AC08-3　在2D平移、缩放并选一个测点

**操作。** 在2D平移、缩放并选一个测点，切回3D核对选择位置与局部聚焦。点W001图例隐藏，再切2D，确认同一轨迹隐藏；恢复图例后两视图恢复。点“聚焦局部”“复位视图”，检查选中井段和全井网范围。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC08-R1](#ac08-r1)、[AC08-R2](#ac08-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-3_ui.png`；涉及Network的同一请求另存`AC08-3_headers.png`、`AC08-3_payload.png`、`AC08-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC08-N1](#ac08-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac08-4"></a>
### AC08-4　在防碰详情的SF图、水平投影图与绕行圆柱图重复选点和图例

**操作。** 在防碰详情的SF图、水平投影图与绕行圆柱图重复选点和图例操作，核对同一栏目下的井对、MD和可见性。图中全部邻井可通过图例操作，不使用额外单井抽屉替代全井网。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC08-R1](#ac08-r1)、[AC08-R2](#ac08-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-4_ui.png`；涉及Network的同一请求另存`AC08-4_headers.png`、`AC08-4_payload.png`、`AC08-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC08-N1](#ac08-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac08-5"></a>
### AC08-5　对再规划、预测、实时大屏各重复第2～3步

**操作。** 对再规划、预测、实时大屏各重复第2～3步，分别记录。再返回防碰页，确认其他栏目操作未覆盖防碰自己的视角、选择和显示状态。

**页面/位置：** `/drilling/tasks/replanning`；`/drilling/tasks/prediction/overview`；`/drilling/realtime`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/task-history/REPLANNING/{recordKey}；recordKey为REPLANNING:{P}且URL编码；GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC08-R2](#ac08-r2)、[AC08-R3](#ac08-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-5_ui.png`；涉及Network的同一请求另存`AC08-5_headers.png`、`AC08-5_payload.png`、`AC08-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC08-N1](#ac08-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac08-6"></a>
### AC08-6　在1366×768与1920×1080、浏览器100%缩

**操作。** 在1366×768与1920×1080、浏览器100%缩放下检查标题、轴标、图例、悬浮信息，滚动图例查看全部井名。导出当前图再检查文字边界，不能只看屏幕缩略图。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-6_ui.png`；涉及Network的同一请求另存`AC08-6_headers.png`、`AC08-6_payload.png`、`AC08-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC08-N1](#ac08-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac08-r1"></a>
### AC08-R1　各栏目联动操作录屏

**对应操作：** [AC08-1](#ac08-1)、[AC08-2](#ac08-2)、[AC08-3](#ac08-3)、[AC08-4](#ac08-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/anticollision_link.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/planning_link.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/prediction_link.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/dashboard_link.mp4`

**字段/画面说明：** 录屏同时包含操作动作与同栏目2D/3D响应；需能辨认井名、图例、选点MD、相机变化及其他栏目保持独立

**取得方法：** 用操作系统录屏框住本栏目全部图，依次执行旋转、缩放、平移、显示/隐藏、聚焦和选点后停止保存；系统输出MOV/WebM时保留实际扩展名并在表登记，不仅修改扩展名。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC08-R1，对应操作AC08-1、AC08-2、AC08-3、AC08-4”。

<a id="ac08-r2"></a>
### AC08-R2　联动及重叠检查表

**对应操作：** [AC08-1](#ac08-1)、[AC08-2](#ac08-2)、[AC08-3](#ac08-3)、[AC08-4](#ac08-4)、[AC08-5](#ac08-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC08主表及AC08交互表

**字段/画面说明：** 栏目、分辨率(px)、动作、操作起止视频秒、源图/目标图、选择井/双MD、前后可见性、预期/实际响应、文字重叠位置；未支持动作单列

**取得方法：** 播放四份录屏逐动作登记时间区间，对照2D/3D同一MD与井对；两分辨率逐图检查，汇总动作总数、联动失败数、重叠处数。导图不能替代交互证据。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC08-R2，对应操作AC08-1、AC08-2、AC08-3、AC08-4、AC08-5”。

<a id="ac08-r3"></a>
### AC08-R3　两分辨率静态图

**对应操作：** [AC08-5](#ac08-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/anticollision_1920x1080.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/anticollision_1366x768.png`

**字段/画面说明：** 全图文字、图例、刻度及选点标记；规划/预测/大屏同样取图

**取得方法：** 用浏览器窗口设定③节分辨率截图；其他栏目将文件名前缀替换为planning、prediction、dashboard。图内PNG下载另存前缀_export.png，不能代替完整界面截图。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/AC08-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC08-R3，对应操作AC08-5”。

## ⑤ 结果分析
- 各栏目内部旋转/投影方向、缩放、平移、隐藏、聚焦和扫描选点保持一致，风险颜色、最近连线及SF位置一致；栏目间状态独立。
- 文字被轴线、图例或其他文字遮挡，选错井对、MD跳错、隐藏失步、图例遗漏或导出布局损坏均不通过。截图存在不能代替操作联动证据。

# AC09 防碰状态报表、日报与图形导出

## ① 测试数据

- 复用AC05 W000的50邻井结果及AC07风险边界结果。日期取实际执行日，时区Asia/Shanghai，不伪造历史任务日期。
- 状态报表取单次任务；日报取当天本测试工程全部有效评价，任务ID从已有历史取得。

## ② 测试环境

- Chromium：业务导出与PDF查看；WPS表格：Excel逐表检查；系统图片查看器：PNG检查。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac09-1"></a>
### AC09-1　在W000已完成防碰结果记录任务号、版本、最小距离、最小

**操作。** 在W000已完成防碰结果记录任务号、版本、最小距离、最小SF、对应两井MD及50邻井。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC09-R1](#ac09-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-1_ui.png`；涉及Network的同一请求另存`AC09-1_headers.png`、`AC09-1_payload.png`、`AC09-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac09-n2"></a>
**AC09-N2 Network查找：导出原始数值。**

- 在哪个动作后筛什么：引用AC05 POST结果或同T历史详情，筛`/task-history/COLLISION/`并匹配COLLISION:T。
- 如何认定本次请求：用T+输入版本+邻井V匹配页面及文件；日报多任务按日期与历史分页对账。
- 响应从哪层找、保存什么：主结果results[].scan_methods与min_distance/minimum_sf，历史record.result_summary_json；报告差异写AC09字段表，不能改JSON或报表修正系统输出。

<a id="ac09-2"></a>
### AC09-2　点“导出→防碰状态报表Excel”

**操作。** 点“导出→防碰状态报表Excel”，再导出同任务PDF。分别打开，核对工程路径、时间、单位、方法、阈值、各邻井数值与页面相同，分页末尾没有漏井。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/report/export；GET /api/drilling/centers/alerts/daily-report-range（日报范围）；图像PNG由浏览器生成时无独立接口

**本步结果：** [AC09-R2](#ac09-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-2_ui.png`；涉及Network的同一请求另存`AC09-2_headers.png`、`AC09-2_payload.png`、`AC09-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac09-n1"></a>
**AC09-N1 Network查找：状态/日报Excel和PDF。**

- 在哪个动作后筛什么：选All，点击导出后过滤`method:POST /api/algorithm/report/export`；日报范围回读另筛`method:GET /alerts/daily-report-range`。
- 如何认定本次请求：报表POST Payload核对format=xlsx/pdf与本次报告数据/任务，不能拿上一任务导出请求。范围GET Query `wellGroupId/wellboreId/surveyVersionId/date`一致。
- 响应从哪层找、保存什么：报表为二进制，Headers Content-Type/Content-Disposition及状态，结果看status/daily实际文件；范围JSON根`date/wellboreId/surveyVersionId/fromMd/toMd/pointCount`。PNG可能浏览器本地生成、没有下载请求，不寻找虚构PNG接口。

<a id="ac09-3"></a>
### AC09-3　点“当日防碰日报Excel/PDF”

**操作。** 点“当日防碰日报Excel/PDF”，记录报告实际覆盖范围。将其中本测试工程任务与历史列表按当天时间范围逐一对账；若报告包含其他工程，停止分发并登记范围缺陷。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/report/export；GET /api/drilling/centers/alerts/daily-report-range（日报范围）；图像PNG由浏览器生成时无独立接口

**本步结果：** [AC09-R2](#ac09-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-3_ui.png`；涉及Network的同一请求另存`AC09-3_headers.png`、`AC09-3_payload.png`、`AC09-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC09-N1](#ac09-n1)、[AC09-N2](#ac09-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac09-4"></a>
### AC09-4　切3D、SF曲线、二维扫描及绕行圆柱

**操作。** 切3D、SF曲线、二维扫描及绕行圆柱，逐图用页面或图内下载入口导出PNG。核对井名、坐标单位、风险图例、文字完整及当前可见性。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC09-R3](#ac09-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-4_ui.png`；涉及Network的同一请求另存`AC09-4_headers.png`、`AC09-4_payload.png`、`AC09-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC09-N1](#ac09-n1)、[AC09-N2](#ac09-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac09-5"></a>
### AC09-5　将AC07边界风险结果导出一次

**操作。** 将AC07边界风险结果导出一次，检查不同颜色与报警级别没有在报告中全部变为安全。将下载原件保存，不通过人工改表修复系统输出。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/report/export；GET /api/drilling/centers/alerts/daily-report-range（日报范围）；图像PNG由浏览器生成时无独立接口

**本步结果：** [AC09-R4](#ac09-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-5_ui.png`；涉及Network的同一请求另存`AC09-5_headers.png`、`AC09-5_payload.png`、`AC09-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC09-N1](#ac09-n1)、[AC09-N2](#ac09-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac09-r1"></a>
### AC09-R1　系统防碰状态报表

**对应操作：** [AC09-1](#ac09-1)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/status.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/status.pdf`

**字段/画面说明：** 工程/井眼、任务/版本、报告时间、方法/步长/阈值；各邻井D(m)、SF、对应双MD(m)、等级。以文件实际字段为准，缺列记缺失

**取得方法：** 在同一已完成任务点“导出→防碰状态报表Excel/PDF”，浏览器下载完成后移至此路径；保留系统内容，不人工补列冒充原生字段。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC09-R1，对应操作AC09-1”。

<a id="ac09-r2"></a>
### AC09-R2　系统当日日报及边界报表

**对应操作：** [AC09-2](#ac09-2)、[AC09-3](#ac09-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/daily.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/daily.pdf`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/boundary_status.xlsx`

**字段/画面说明：** 日报须有日期范围/工程范围/任务记录；边界报表须保留各等级原色与数值

**取得方法：** “导出→当日防碰日报Excel/PDF”；再打开AC07边界任务导出状态Excel，命名boundary_status。日期范围和任务号在AC09表登记。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC09-R2，对应操作AC09-2、AC09-3”。

<a id="ac09-r3"></a>
### AC09-R3　四种图形PNG

**对应操作：** [AC09-4](#ac09-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/trajectory_3d.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/sf_curve.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/scan_2d.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/cylinder.png`

**字段/画面说明：** 轨迹/风险井段及连线；SF—MD；扫描双井MD/距离；绕行圆柱图例/刻度。须保留井名、单位及当前可见性

**取得方法：** 在对应图中用图内下载或“导出当前图形PNG”；没入口只另存同名_screenshot.png并记录导出缺失，不能将截图当原生图形导出。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC09-R3，对应操作AC09-4”。

<a id="ac09-r4"></a>
### AC09-R4　导出字段核对表

**对应操作：** [AC09-5](#ac09-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC09主表及AC09字段表

**字段/画面说明：** 每文件/任务/邻井/字段一行：文件页或单元格、页面值、导出值、数值差、缺失/重叠；摘要为总邻井数、漏行数、最大D/SF差、打不开文件数

**取得方法：** 分别用WPS表格和PDF阅读器打开原件；从页面详情抄同一任务值，WPS表格对数值相减并按井ID核对数量；日报按实际日期对历史任务逐一勾稽。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/AC09-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC09-R4，对应操作AC09-5”。

## ⑤ 结果分析
- 两种报表各支持Excel/PDF，数值与对应任务/日期范围一致，50邻井完整、版本与来源可追溯、图形可辨读才通过。
- 缺导出入口、空文件、报错、漏井、日期错、跨工程泄露或只有截图没有要求的原生报表均不通过。

# AC10 50邻井评价与100邻井压力规模

## ① 测试数据

- 沿用首次导入的W000及W001～W100，每井≥2000测点。基础工况50邻井，压力工况100邻井，分别对应总井数51和101。
- AC13三维性能用总井数100，即W000加W001～W099；不把100口总井数误称100邻井。

## ② 测试环境

- Chromium及Network：选择完整井网并记录请求/返回；操作系统任务管理器或活动监视器：记录CPU、内存和进程身份。
- WPS表格：按邻井ID和版本对账。两工况使用同一电脑、三项扫描1 m、相同误差配置。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac10-1"></a>
### AC10-1　在AC01记录中确认101井版本及点数；防碰页参考W00

**操作。** 在AC01记录中确认101井版本及点数；防碰页参考W000，手动范围5000 m，选择W001～W050并保存邻井关系。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision

**本步结果：** [AC10-R1](#ac10-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/AC10-1_ui.png`；涉及Network的同一请求另存`AC10-1_headers.png`、`AC10-1_payload.png`、`AC10-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac10-n2"></a>
**AC10-N2 Network查找：时间与历史终态。**

- 在哪个动作后筛什么：取得T后开历史，过滤`method:GET /task-history/COLLISION`；选record_key=COLLISION:T的详情。
- 如何认定本次请求：列表pageNum/pageSize/井眼B及详情T匹配；HAR请求时间只覆盖本次HTTP。
- 响应从哪层找、保存什么：历史summary.created_at/finished_at/status，主结果timing字段分口径；资源由系统监视器取，不在Network寻找服务RSS“响应字段”。

<a id="ac10-2"></a>
### AC10-2　点执行防碰扫描

**操作。** 点执行防碰扫描，保持其他约束。记录任务起止、请求中的50邻井ID、方法完成/无交点/失败状态及页面可操作性；检查50井是否均有三方法记录。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC10-R1](#ac10-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/AC10-2_ui.png`；涉及Network的同一请求另存`AC10-2_headers.png`、`AC10-2_payload.png`、`AC10-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac10-n1"></a>
**AC10-N1 Network查找：50/100邻井实际请求与结果。**

- 在哪个动作后筛什么：两次分别从清空开始，过滤`method:POST /anti-collision/network-scan`。
- 如何认定本次请求：Payload neighbors数组逐项survey_version_id与本次50/100清单相等，reference_survey_version_id不变；不能把总井数51/101填为邻井数。
- 响应从哪层找、保存什么：响应task_id与results[].neighbor_survey_version_id/scan_methods/status；如有过滤项保留原诊断。不把collision-rows代表行total当邻井数。分别保存50_neighbors.har、100_neighbors.har，并按T抓全collision-profile。

<a id="ac10-3"></a>
### AC10-3　只扩展邻井选择至W001～W100

**操作。** 只扩展邻井选择至W001～W100，保存并执行。记录100井、每井点数及300条方法状态；自动初筛可减少数值候选段，但必须保留每口井的处理依据，不将过滤井记为扫描完成。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC10-R1](#ac10-r1)、[AC10-R2](#ac10-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/AC10-3_ui.png`；涉及Network的同一请求另存`AC10-3_headers.png`、`AC10-3_payload.png`、`AC10-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC10-N1](#ac10-n1)、[AC10-N2](#ac10-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac10-4"></a>
### AC10-4　压力计算期间操作表格分页、查看详情及切换2D/3D；记录

**操作。** 压力计算期间操作表格分页、查看详情及切换2D/3D；记录卡死、请求错误、缺井、内存与恢复情况。完成后回到50邻井设置，核对已有结果仍可读取。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC10-R2](#ac10-r2)、[AC10-R3](#ac10-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/AC10-4_ui.png`；涉及Network的同一请求另存`AC10-4_headers.png`、`AC10-4_payload.png`、`AC10-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC10-N1](#ac10-n1)、[AC10-N2](#ac10-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac10-r1"></a>
### AC10-R1　两规模请求/结果日志

**对应操作：** [AC10-1](#ac10-1)、[AC10-2](#ac10-2)、[AC10-3](#ac10-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/50_neighbors.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/100_neighbors.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/50_history.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/100_history.png`

**字段/画面说明：** HAR含提交的井ID、输入版本、任务及所有分页结果；历史截图含起止/终态。过滤井保留过滤依据

**取得方法：** 每种规模单独清空Network并保留日志，提交至终态后翻全部结果分页再保存脱敏HAR；历史页截图保存，不仅保留请求成功码。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/AC10-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC10-R1，对应操作AC10-1、AC10-2、AC10-3”。

<a id="ac10-r2"></a>
### AC10-R2　逐井规模对账与统计

**对应操作：** [AC10-3](#ac10-3)、[AC10-4](#ac10-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC10主表及AC10井表

**字段/画面说明：** 每规模每邻井一行：输入ID/点数/版本、返回ID、三方法状态、过滤依据；主表给邻井50/100、总井51/101、方法150/300、缺井/失败数、端到端秒和资源峰值

**取得方法：** 从HAR请求展开ID列表，与返回逐井方法按ID匹配；点数取AC01正式版本。任务结束减开始得到耗时，按方法状态COUNTIF计数，缺井不得算完成。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/AC10-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC10-R2，对应操作AC10-3、AC10-4”。

<a id="ac10-r3"></a>
### AC10-R3　压力期间操作与资源证据

**对应操作：** [AC10-4](#ac10-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/scale_interaction.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/resources.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/resource_monitor.png`

**字段/画面说明：** 录屏含分页、详情、2D/3D切换及资源监视；CSV列采样UTC、组件/PID、RSS(bytes)、CPU(%)、来源截图/视频秒

**取得方法：** 打开操作系统资源监视器定位本项目服务和页面进程，录屏覆盖两次任务；固定1 s刷新并逐秒将读数录入WPS表格，另存resources.csv。RSS单位MiB时乘1048576，峰值取MAX并注明是1 s采样峰值；缺采样时填未测，不猜峰值。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/AC10-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC10-R3，对应操作AC10-4”。

## ⑤ 结果分析
- 50邻井全部纳入评价且每井≥2000点满足基础规模；100邻井压力结果、失败及资源情况单列，不用50井结果替代。
- 静默截断井数或测点、关闭某扫描/约束后才完成、界面失效均不通过。明确无交点是方法结果，服务失败不是。

# AC11 新数据至防碰状态刷新的时效

## ① 测试数据

- 沿用W000与50邻井，数据源为`test_data/stream/increment26100.csv`前60条，MD2001～2060、井斜60°、方位3°，通过IO01连接器接入。
- 50邻井取前30事件，单邻井取后30事件。只在PL01固定基线首次50例完成后推进主井实测；不重导主井来重置时钟。

## ② 测试环境

- 同一实例、ChromiumNetwork/Performance与操作系统含音频录屏；IO01可控源提供接收事件序号和时间。
- WPS表格：对齐事件与结果版本。所有跨进程时间用同步UTC毫秒；同一浏览器间隔用Performance，不相减不同进程的单调时钟。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac11-1"></a>
### AC11-1　按IO01建立W000主井眼专用的CSV增量连接器

**操作。** 按IO01建立W000主井眼专用的CSV增量连接器，文件URL复用`http://127.0.0.1:18800/published/io-csv.csv`，勿写入IO独立井眼；模拟器切IO02后先暂停CSV源。防碰页选择50邻井、三项扫描1 m，保存；启用工程自动化总控及防碰阶段，记录轮询、刷新和运行并发配置，不降低业务约束。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`/drilling/tasks/anticollision`

**对应接口：** POST /api/drilling/centers/connectors?wellGroupId={G}（新增/修改）；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision；GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/well-groups/{G}/automation/latest；GET /api/drilling/well-groups/{G}/automation/status

**本步结果：** [AC11-R1](#ac11-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/AC11-1_ui.png`；涉及Network的同一请求另存`AC11-1_headers.png`、`AC11-1_payload.png`、`AC11-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac11-n1"></a>
**AC11-N1 Network查找：接入至自动结果提交链。**

- 在哪个动作后筛什么：启源前连续保留；筛`method:GET /connectors/C/runs`取得本轮run与正式V，再改`method:GET /automation/latest`。
- 如何认定本次请求：runs查询G/C/pageNum；latest查询wellboreId=B，按新survey_version_id、network.covered_survey_version_id及network.task_id逐事件对应。输入knownTaskId的刷新响应可能results_unchanged=true，仅表示复用。
- 响应从哪层找、保存什么：latest根`survey_version_id/network/jobs[]`；network的`timing.scope/started_at_epoch_ms/completed_at_epoch_ms/end_to_end_seconds/complete`。scope必须DATA_RECEIVED_TO_RESULT_COMMIT且complete=true才用于接收至提交指标；不是该scope则原样单列。保存events.har。

<a id="ac11-n2"></a>
**AC11-N2 Network查找：自动任务及历史补读。**

- 在哪个动作后筛什么：过滤`method:GET /automation/status`或latest看最近job；完整清单改`method:GET /registry/wellbores/B/task-history/COLLISION`按页读取。
- 如何认定本次请求：latest.jobs按stage=COLLISION+result_json中record_key=COLLISION:T找本任务；同一井眼可能有PREDICTION/REPLANNING，不能只按最新job猜。
- 响应从哪层找、保存什么：jobs中job_id/event_id/stage/status/created_at/started_at/finished_at/result_json；历史summary/record.result_summary_json可读timing。t2来自录屏/Performance，没有Network字段能证明画面首次可见；runs不提供逐事件t0时不可倒推出所有时点。

<a id="ac11-2"></a>
### AC11-2　先在独立终端显示UTC毫秒时钟

**操作。** 先在独立终端显示UTC毫秒时钟，录屏范围同时包含这个小终端和业务页面。以下命令只供执行验收时运行，结束按Ctrl+C：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   python3 -u -c 'import time; exec("while True:\n print(\"\\rUTC epoch ms=\"+str(time.time_ns()//1000000),end=\"\",flush=True)\n time.sleep(0.05)")'
   ```

   录屏至少60 fps并记录实际帧率；时钟约50 ms刷新误差加一帧间隔必须计入判定不确定度。开始Performance记录与屏幕录制，源每10 s发送一条，发前30条。每次从连接器运行记录取得实际到达时间t0；从自动防碰结果取得提交时间t1，画面首次显示该版本/MD的时刻t2。两者分别计算，不能用按钮点击时间代替到达时间。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [AC11-R1](#ac11-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/AC11-2_ui.png`；涉及Network的同一请求另存`AC11-2_headers.png`、`AC11-2_payload.png`、`AC11-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac11-3"></a>
### AC11-3　若系统提供DATA_RECEIVED_TO_RESULT

**操作。** 若系统提供`DATA_RECEIVED_TO_RESULT_COMMIT`计时，核对其起点、终点、完整标志及关联事件；无起点或只有算法耗时时记录缺失，不自行填全网刷新耗时。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC11-R1](#ac11-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/AC11-3_ui.png`；涉及Network的同一请求另存`AC11-3_headers.png`、`AC11-3_payload.png`、`AC11-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC11-N1](#ac11-n1)、[AC11-N2](#ac11-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac11-4"></a>
### AC11-4　停源

**操作。** 停源，只将邻井选择改为W002并保存，继续后30条。保持配置，按同一口径记录。源事件间隔10 s保证前一轮能够单独对应，不把未完成事件覆盖当成功。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC11-R1](#ac11-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/AC11-4_ui.png`；涉及Network的同一请求另存`AC11-4_headers.png`、`AC11-4_payload.png`、`AC11-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC11-N1](#ac11-n1)、[AC11-N2](#ac11-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac11-5"></a>
### AC11-5　分别统计每组30次从数据到达到结果提交、到页面可见的最大

**操作。** 分别统计每组30次从数据到达到结果提交、到页面可见的最大值、P50/P95、超限数及无对应结果数。结束后停源，恢复50邻井；保存此时主井MD2060，后续接入从下一有效MD继续。

**页面/位置：** `WPS表格/文字（本地文件）`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存；POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable

**本步结果：** [AC11-R2](#ac11-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/AC11-5_ui.png`；涉及Network的同一请求另存`AC11-5_headers.png`、`AC11-5_payload.png`、`AC11-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC11-N1](#ac11-n1)、[AC11-N2](#ac11-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac11-r1"></a>
### AC11-R1　原始任务计时及页面时序

**对应操作：** [AC11-1](#ac11-1)、[AC11-2](#ac11-2)、[AC11-3](#ac11-3)、[AC11-4](#ac11-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/events.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/refresh_trace.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/refresh.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/source.jsonl`

**字段/画面说明：** HAR含接入与自动结果完整计时；trace含页面时间线；录屏含MD/版本首次可见；源账本为源端发送时间，只作事件关联

**取得方法：** 第2步Network保留日志，Performance开始→发送60事件→停止→保存性能分析为trace；录屏前显示UTC毫秒时钟并与性能记录对齐，记录偏差。源账本复制本次发送程序实际输出至source.jsonl，注明原路径；未产生日志则如实缺失。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/AC11-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC11-R1，对应操作AC11-1、AC11-2、AC11-3、AC11-4”。

<a id="ac11-r2"></a>
### AC11-R2　逐事件刷新表及统计

**对应操作：** [AC11-5](#ac11-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC11主表及AC11时序表

**字段/画面说明：** 序号/MD/源ID、接入记录/版本/任务ID、邻井数；t0=接收UTC ms、t1=结果提交UTC ms、t2=画面可见UTC ms；提交秒/可见秒；时间基准偏差、精度、完整标志；原始计时域=DATA_RECEIVED_TO_RESULT_COMMIT

**取得方法：** 从响应取t0/t1及关联ID；逐帧回放录屏找该MD/版本首次可见，以UTC时钟及trace换算t2，并登记视频秒/trace区间。WPS表格计算(t1−t0)/1000及(t2−t0)/1000；两组各30行分别用MAX、MEDIAN、排序第29项取P95，COUNTIF计超限，并列缺失/无结果数。缺时点留空，不能填0。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/AC11-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC11-R2，对应操作AC11-5”。

报告从AC11主表取得两组最大值、P50/P95、超限数与完整样本数；t2精度或时钟偏差无法支持限值判断时，页面可见指标判证据不足。

## ⑤ 结果分析
- 新点到50邻井全井网状态刷新≤5 s，单邻井≤1 s，逐事件核对；最终以实际状态可见为界，同时单列后台提交耗时。
- 平均值达标不能抵消单次超限。缺事件、缺时点、显示旧版本或只计算算法耗时均不能判本项通过。

# AC12 等级跃变报警、声音与多井追溯

## ① 测试数据

- 使用已建W090与9边界邻井，默认等级见`test_data/reference/sf_boundaries.csv`；使用W000主井和IO01的独立接入井眼验证多井事件。
- 通过本测试实例阈值副本、正常新测点或复用已有边界井产生蓝→黄→橙→红及恢复事件，不修改现有实验工程，不新增人工告警冒充系统触发。

## ② 测试环境

- Chromium、系统扬声器和含系统音频的录屏：验证弹窗与声音。
- “工程参数管理→实时自动化”、实时大屏、告警记录和再规划页面；WPS表格用于时差及状态核对。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac12-1"></a>
### AC12-1　在独立验收配置开启自动报警

**操作。** 在独立验收配置开启自动报警，实钻/预测防碰位置对应等级启用弹窗、声音；偏离再规划按其触发条件配置。点大屏“启用声音报警”及参数“试听”，确认系统音量及浏览器音频许可。

**页面/位置：** `/drilling/basic/config`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）；GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/well-groups/{G}/automation/latest；GET /api/drilling/well-groups/{G}/automation/status

**本步结果：** [AC12-R1](#ac12-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-1_ui.png`；涉及Network的同一请求另存`AC12-1_headers.png`、`AC12-1_payload.png`、`AC12-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC12-N1](#ac12-n1)、[AC12-N2](#ac12-n2)、[AC12-N3](#ac12-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac12-2"></a>
### AC12-2　对W090的指定边界邻井保存蓝级结果

**操作。** 对W090的指定边界邻井保存蓝级结果。逐步改变本次阈值使同一实际SF跨至黄、橙、红，每次保存并产生新的有效评价；从评价提交或等级事件取得t级变，录屏取得首次弹窗t窗与首次发声t声，记录事件ID和配置版本。不能以点击保存时刻代表等级判定完成。

**页面/位置：** `/drilling/realtime?tab=alerts`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/notifications；GET /api/drilling/well-groups/{G}/automation/events（SSE）；GET /api/drilling/centers/alerts?wellGroupId={G}

**本步结果：** [AC12-R1](#ac12-r1)、[AC12-R2](#ac12-r2)、[AC12-R3](#ac12-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-2_ui.png`；涉及Network的同一请求另存`AC12-2_headers.png`、`AC12-2_payload.png`、`AC12-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac12-n1"></a>
**AC12-N1 Network查找：多井通知及长连接。**

- 在哪个动作后筛什么：选All，过滤`/automation/events`点EventStream；可另筛`method:GET /automation/notifications`看可读JSON。
- 如何认定本次请求：events query allFields=true时可包含所有授权井组；notifications query G/afterId/limit/throughEventId需记录。按N=notification_id、A=alarm_id、reference_wellbore_id及well_group_id确认本井。
- 响应从哪层找、保存什么：notifications根`items[]`，单项`notification_id/alarm_id/reference_wellbore_id/previous_level/current_level/popup_requested/sound_requested/rule_snapshot_json/create_time`；`risk_batch_event_id/pending_risk_evaluations`是批次界限，不是每个告警ID。保存events.json为实际通知JSON，SSE消息另存events_stream.txt（同AC12目录）或截图，不能指望未结束HAR保存完整SSE。

<a id="ac12-3"></a>
### AC12-3　使用IO01已建的两个独立接入井眼

**操作。** 使用IO01已建的两个独立接入井眼，各配置一条读取同一工作SQLite源的连接器，绑定各自井眼；先停用这些井眼原有的其他来源，避免混写。两井都启用自动防碰、相同风险阈值与报警动作，点击批量启用。按IO02源发布下一条共同测点，记录两井是否在同一秒形成风险事件；不是同秒的轮次仍保留，另以同一源下一事件取证。轮流切换当前选井，检查两井均弹窗、发声、入记录。扩至3、5井时复用IO01其他独立井眼，各连接器读同一源；每井分别对账。结束后停用临时连接器、恢复各井原协议配置，不重新导入测点。

**页面/位置：** `http://127.0.0.1:18800/acceptance`；`/drilling/realtime?tab=alerts`

**对应接口：** POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务；GET /api/drilling/well-groups/{G}/automation/notifications；GET /api/drilling/well-groups/{G}/automation/events（SSE）；GET /api/drilling/centers/alerts?wellGroupId={G}

**本步结果：** [AC12-R1](#ac12-r1)、[AC12-R2](#ac12-r2)、[AC12-R3](#ac12-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-3_ui.png`；涉及Network的同一请求另存`AC12-3_headers.png`、`AC12-3_payload.png`、`AC12-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC12-N1](#ac12-n1)、[AC12-N2](#ac12-n2)、[AC12-N3](#ac12-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac12-4"></a>
### AC12-4　点击弹窗“已阅”

**操作。** 点击弹窗“已阅”，在告警记录检查“通知状态”变为确认，刷新后保持；自动化“处理状态”应独立保留。类型分别核对预测轨迹防碰、实钻轨迹防碰、偏离再规划；不把乱序等数据异常放入告警记录。

**页面/位置：** `/drilling/realtime?tab=alerts`

**对应接口：** POST /api/drilling/centers/alerts/ack；GET /api/drilling/centers/alerts?wellGroupId={G}；弹窗通知已阅为POST /api/drilling/well-groups/{G}/automation/notifications/{N}/read，记录列表ack与通知read分别留证

**本步结果：** [AC12-R2](#ac12-r2)、[AC12-R3](#ac12-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-4_ui.png`；涉及Network的同一请求另存`AC12-4_headers.png`、`AC12-4_payload.png`、`AC12-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac12-n2"></a>
**AC12-N2 Network查找：已阅与告警状态。**

- 在哪个动作后筛什么：弹窗已阅后筛`method:POST /automation/notifications/`，查看路径`/N/read`或`/notifications/read-batch`；告警列表批量已阅是POST `/api/drilling/centers/alerts/ack`。
- 如何认定本次请求：read-batch体ids为通知N；alerts/ack体ids为告警record_key=A，二者不可混用。随后筛`method:GET /api/drilling/centers/alerts`并核对Query井组/井/时间/页码。
- 响应从哪层找、保存什么：read响应`read=true`或ack响应code/count，只证操作；列表rows[k]按record_id=A取status/acknowledged_at、record_type、severity、popup_requested/sound_requested、data_source、rule_snapshot_json。是否真实发声仍看含系统音频录屏。

<a id="ac12-5"></a>
### AC12-5　对已启用自动再规划的触发检查

**操作。** 对已启用自动再规划的触发检查：待处理“去处理”进入再规划；排队/运行中显示等待且不能重复生成；完成后“去查看”进入左侧结果方案，并有处理结果与解决完成时间。场景依据应来自触发事件，记录其ID与条件值。

**页面/位置：** `/drilling/realtime?tab=alerts → /drilling/tasks/replanning`

**对应接口：** GET /api/drilling/centers/alerts/processing?wellGroupId={G}&wellboreId={B}；排队运行阻止生成时无新增solve请求

**本步结果：** [AC12-R2](#ac12-r2)、[AC12-R3](#ac12-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-5_ui.png`；涉及Network的同一请求另存`AC12-5_headers.png`、`AC12-5_payload.png`、`AC12-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac12-n3"></a>
**AC12-N3 Network查找：自动处理与场景来源。**

- 在哪个动作后筛什么：点去处理/去查看后筛`method:GET /alerts/processing`，实际路径 `/api/drilling/centers/alerts/processing`。
- 如何认定本次请求：Query `wellGroupId=G/wellboreId=B/alarmId=A`；按响应processing_record_key=REPLANNING:P再看PL01历史详情。
- 响应从哪层找、保存什么：根`processing_state/job_id/job_status/can_generate/scene_audit/trigger_survey_version_id/processing_record_key/processing_finished_at/processing_message`。保存processing.json；场景来自scene_audit，不要把页面自动POST /trajectory-plan/assess当本次规划结果。t级变按对应评价timing或通知时间实际语义登记，create_time不自动等于评价提交时刻。

<a id="ac12-6"></a>
### AC12-6　将风险降级和恢复

**操作。** 将风险降级和恢复，检查记录更新规则及是否重复轰炸。保存后恢复本测试配置，停用触发源。

**页面/位置：** `/drilling/basic/config`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/engineering-config/current；POST /api/drilling/engineering-config；PUT /api/drilling/engineering-config/{version}/activate；GET /api/drilling/engineering-config/current（回读）；POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable

**本步结果：** [AC12-R2](#ac12-r2)、[AC12-R3](#ac12-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-6_ui.png`；涉及Network的同一请求另存`AC12-6_headers.png`、`AC12-6_payload.png`、`AC12-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC12-N1](#ac12-n1)、[AC12-N2](#ac12-n2)、[AC12-N3](#ac12-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac12-r1"></a>
### AC12-R1　含系统音频录屏

**对应操作：** [AC12-1](#ac12-1)、[AC12-2](#ac12-2)、[AC12-3](#ac12-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/alarm_single.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/alarm_multi.mp4`

**字段/画面说明：** 包含UTC毫秒时钟、等级变化、弹窗全文、井眼、首次报警声及多井切换；单井/多井分别取证

**取得方法：** 先按AC11第2步显示UTC毫秒时钟；在允许录制系统输出音频的录屏工具选择系统音频并先试录试听；执行③节后保存，记录实际格式。只有麦克风或无音轨时登记声音证据不足，不能由“声音已开启”文字判发声。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC12-R1，对应操作AC12-1、AC12-2、AC12-3”。

<a id="ac12-r2"></a>
### AC12-R2　事件及自动处理原始响应/截图

**对应操作：** [AC12-2](#ac12-2)、[AC12-3](#ac12-3)、[AC12-4](#ac12-4)、[AC12-5](#ac12-5)、[AC12-6](#ac12-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/events.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/events_stream.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/processing.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/before_read.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/after_read.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/queued.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/completed_result.png`

**字段/画面说明：** 事件ID、三类告警、实际条件/阈值、动作、来源、通知状态；处理任务/状态/结果/完成时间独立于已阅

**取得方法：** 告警记录按本次井眼过滤，按③定位notifications的items及alerts列表rows，分别按实际游标/页码取全，分页文件加_page001起；点已阅前后及刷新后截图（刷新图加_after_refresh）；按③定位GET alerts/processing取处理响应及排队/结果方案截图。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC12-R2，对应操作AC12-2、AC12-3、AC12-4、AC12-5、AC12-6”。

<a id="ac12-r3"></a>
### AC12-R3　告警延迟及多井对账表

**对应操作：** [AC12-2](#ac12-2)、[AC12-3](#ac12-3)、[AC12-4](#ac12-4)、[AC12-5](#ac12-5)、[AC12-6](#ac12-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC12主表及AC12事件表

**字段/画面说明：** 每事件一行：井眼、来源、类型、前后等级、实际值/门槛、动作、t级变/t窗/t声(UTC ms)、弹窗/声音延迟(s)、通知/处理状态、任务/场景来源事件ID、解决时间；增加视频文件/秒、时钟误差

**取得方法：** t级变从评价提交/事件响应取得；回放视频取t窗及音轨首次发声t声，统一UTC后以(t窗−t级变)/1000和(t声−t级变)/1000计算。按2/3/5井分别核对预期井ID与事件数，主表列最大延迟、>1 s数、漏井数、三类型覆盖与重复提交阻止结果。延迟加上时钟刷新/录屏取帧/跨机时钟误差仍≤1 s才可判达标，误差跨过1 s界限时记证据不足。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/AC12-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC12-R3，对应操作AC12-2、AC12-3、AC12-4、AC12-5、AC12-6”。

## ⑤ 结果分析
- 每次防碰等级跃变到弹窗、声音均≤1 s，记录可追溯，所有本次并发井事件无丢失才通过；新数据到等级计算的耗时按AC11另判。
- 实际触发条件与处理措施由系统生成；通知确认不等于工程处理完成。只对当前选井提示、已阅无持久变化、数据异常混入报警或重复提交同井未结束任务均不通过。

# AC13 100口井三维帧率、剖视与视图保存

## ① 测试数据

- 复用W000与W001～W099，总计100口井、每井≥2000点；沿用完整轨迹、风险段、最近连线与图例。
- 本章只改变邻井选择、视角及剖面方位，不再次导入数据。

## ② 测试环境

- i5级CPU、16 GB内存、核显办公电脑；记录CPU完整型号、GPU、系统、浏览器版本及硬件加速状态。其他硬件结果单列，不能冒充指定平台。
- Chromium Performance帧轨、屏幕录制；WPS表格统计帧耗时。窗口1920×1080、缩放100%，关闭无关标签与其他压测。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac13-1"></a>
### AC13-1　W000选择99邻井并完成扫描

**操作。** W000选择99邻井并完成扫描，3D等待首次渲染结束。记录实际可见井数、点数及显示简化配置；保留交互所需完整业务数据与风险标记。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/wellbores/{B}/neighbors；PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC13-R1](#ac13-r1)、[AC13-R3](#ac13-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-1_ui.png`；涉及Network的同一请求另存`AC13-1_headers.png`、`AC13-1_payload.png`、`AC13-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac13-n1"></a>
**AC13-N1 Network查找：帧率/剖视/视图保存。**

- 在哪个动作后筛什么：帧率用Performance，取Frames轨而非Network Time；保存视图若发送请求，用`method:PUT /registry/workspace/anticollision`筛查实际任务页面。
- 如何认定本次请求：实际workspace任务名以点击保存后URL为准；Payload只在确实包含视角/可见性时才可作为存储证据。
- 响应从哪层找、保存什么：HTTP200只能证明workspace保存请求完成，刷新重开仍需截图核对；若请求未带相机/剖面字段，记录视图保存缺失，不能据响应推断已持久化。

<a id="ac13-2"></a>
### AC13-2　打开Performance开始记录

**操作。** 打开Performance开始记录，依次连续旋转20 s、滚轮往返缩放20 s、平移20 s；每种操作独立保存轨迹，重复3轮。记录掉帧和空白，不把静止时帧率纳入平均。

**页面/位置：** `当前业务页面→开发者工具Network/Performance`

**对应接口：** 不额外发送请求；筛选本章定位表中的既有请求，截图/保存HAR或性能记录

**本步结果：** [AC13-R1](#ac13-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-2_ui.png`；涉及Network的同一请求另存`AC13-2_headers.png`、`AC13-2_payload.png`、`AC13-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac13-3"></a>
### AC13-3　在Performance帧轨选择各20 s活动区间

**操作。** 在Performance帧轨选择各20 s活动区间，导出或抄录逐帧时长，计算`fps=1000/帧耗时ms`，统计均值、P95帧耗时、最长连续卡顿及低于20 fps的持续段；50 ms是20 fps的帧预算。操作系统录屏只辅助确认操作区间，不能用视频文件标称帧率代替渲染帧率。

**页面/位置：** `当前业务页面→开发者工具Network/Performance`

**对应接口：** 不额外发送请求；筛选本章定位表中的既有请求，截图/保存HAR或性能记录

**本步结果：** [AC13-R2](#ac13-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-3_ui.png`；涉及Network的同一请求另存`AC13-3_headers.png`、`AC13-3_payload.png`、`AC13-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac13-4"></a>
### AC13-4　在“视图设置”将垂直剖面方位依次设0°、45°、90°

**操作。** 在“视图设置”将垂直剖面方位依次设0°、45°、90°，核对剖面轨迹；再查空间剖切入口。需求中的空间剖视若没有实现，单独登记缺失，不以投影图替代。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC13-R3](#ac13-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-4_ui.png`；涉及Network的同一请求另存`AC13-4_headers.png`、`AC13-4_payload.png`、`AC13-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC13-N1](#ac13-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac13-5"></a>
### AC13-5　设置一个特定视角、缩放和隐藏W001

**操作。** 设置一个特定视角、缩放和隐藏W001，点“保存”，退出再打开同一任务并刷新，检查视角、显示和剖面设置是否恢复。若保存只保存任务参数，记录视图保存未实现，不凭按钮名称判通过。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** PUT /api/drilling/well-groups/{G}/registry/workspace/anticollision；GET /api/drilling/well-groups/{G}/registry/workspace/anticollision；实际相机状态是否包含在Payload须按AC13检查

**本步结果：** [AC13-R3](#ac13-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-5_ui.png`；涉及Network的同一请求另存`AC13-5_headers.png`、`AC13-5_payload.png`、`AC13-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC13-N1](#ac13-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac13-r1"></a>
### AC13-R1　原始浏览器性能文件

**对应操作：** [AC13-1](#ac13-1)、[AC13-2](#ac13-2)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/rotate_r1_trace.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/zoom_r1_trace.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/pan_r1_trace.json`

**字段/画面说明：** 每份包含20 s活动区间的逐帧事件；r1为第1轮，r2/r3同命名，共9份；实际导出.json.gz时保留压缩扩展名

**取得方法：** Performance点开始，连续执行对应动作20 s后停止，点“保存性能分析”下载，逐操作逐轮命名。登记选中活动区间的起止时间，排除静止与加载段。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC13-R1，对应操作AC13-1、AC13-2”。

<a id="ac13-r2"></a>
### AC13-R2　逐帧明细及帧率统计

**对应操作：** [AC13-3](#ac13-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC13主表、AC13帧表、AC13统计表

**字段/画面说明：** 帧表：操作、轮次、trace路径、帧序号、帧起止(ms)、耗时(ms)、fps=1000/耗时；统计：活动秒、帧数、平均fps=1000×帧数/总帧耗时、P95帧耗时、连续>50 ms区间

**取得方法：** 用Performance加载每份trace，在Frames轨读取各帧duration录入WPS表格；工具能导出帧事件时使用实际导出值并注明字段。按动作/轮次排序耗时，取第CEILING(0.95×帧数;1)项为P95，连续>50 ms帧累加求卡顿时长。主表记录9组及最差组，不用视频帧率。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC13-R2，对应操作AC13-3”。

<a id="ac13-r3"></a>
### AC13-R3　硬件/剖视/保存截图

**对应操作：** [AC13-1](#ac13-1)、[AC13-4](#ac13-4)、[AC13-5](#ac13-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/hardware.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/view_saved.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/view_reopened.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/section_0.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/section_45.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/section_90.png`

**字段/画面说明：** 硬件型号/内存/显卡；保存前后同任务、视角、隐藏井与剖面参数；三方位剖视

**取得方法：** 系统信息页截图；第4～5步操作后截图，在主表逐项写视角/缩放/隐藏/剖面恢复结果。空间剖切入口缺失单列，不补造图片。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/AC13-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC13-R3，对应操作AC13-1、AC13-4、AC13-5”。

## ⑤ 结果分析
- 指定硬件100口井旋转、缩放、平移各有效区间帧率≥20 fps；持续低于20 fps或操作失效不通过，平均值不能掩盖连续卡顿。
- 剖视与视图持久保存分别判定；缺入口、刷新丢视角或通过隐藏大部分井才达帧率不能判通过。

# AC14 连续72小时运行与内存增长

## ① 测试数据

- 复用W000与50邻井、`test_data/stream/increment26100.csv`；10 s一个新点，180点预热30 min，余25920点覆盖正式72 h。
- 与接口模块IO02共用同一次连续运行、源账本和资源采样；防碰额外核对全井网结果、报警及导出功能，不另起一轮72 h测试。

## ② 测试环境

- 同一验收实例、浏览器常开防碰/实时大屏、系统供电并关闭自动睡眠；IO02规定的资源监测工具与时钟同步。
- 记录算法、Java、前端及本页面渲染进程身份与RSS；72 h期间不部署、重启或改约束。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac14-1"></a>
### AC14-1　复用IO02同一轮CSV连续源和资源记录

**操作。** 复用IO02同一轮CSV连续源和资源记录，并沿用AC11主井专用CSV连接器；本章与IO02同时开始，不能先跑完IO02再回灌主井旧MD。主井若已到MD2060，在连接器增量过滤下只接收2060之后的新点，起算前确认当前正式末点；开始时记录50邻井版本、三项扫描1 m和所有生效配置。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [AC14-R1](#ac14-r1)、[AC14-R3](#ac14-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-1_ui.png`；涉及Network的同一请求另存`AC14-1_headers.png`、`AC14-1_payload.png`、`AC14-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC14-N1](#ac14-n1)、[AC14-N2](#ac14-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac14-2"></a>
### AC14-2　预热30 min后在同一记录内标记正式t0

**操作。** 预热30 min后在同一记录内标记正式t0。每小时查防碰最新任务，确认源端新点、正式版本、50井结果及页面MD持续推进；记录无交点、失败和计时，不只看进程存活。

**页面/位置：** `http://127.0.0.1:18800/acceptance`；`/drilling/tasks/anticollision`

**对应接口：** POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [AC14-R1](#ac14-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-2_ui.png`；涉及Network的同一请求另存`AC14-2_headers.png`、`AC14-2_payload.png`、`AC14-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac14-n1"></a>
**AC14-N1 Network查找：每小时最新状态与全量72 h历史。**

- 在哪个动作后筛什么：同AC11筛`method:GET /automation/latest`核对小时MD/版本；结束时历史筛`method:GET /registry/wellbores/B/task-history/COLLISION`。
- 如何认定本次请求：历史Query pageNum/pageSize逐页，时间窗按本轮起止，可用页面筛选beginTime/endTime；若页面未提供时间筛选，按返回created_at人工限定。
- 响应从哪层找、保存什么：列表rows[].record_key/created_at/finished_at/status及total；每个详情record.result_summary_json含输入版本/结果和timing。status/latest有最近条数限制，不能冒充完整72 h清单；tasks_page001.json实际保存分页列表，关键缺失/失败任务另存detail_T.json。

<a id="ac14-3"></a>
### AC14-3　每6 h在不停止接入的条件下操作3D旋转、2D选点、图例

**操作。** 每6 h在不停止接入的条件下操作3D旋转、2D选点、图例、历史和报表下载各一次。每个24 h边界记录RSS及资源身份，按IO02的同一规则计算滑动24 h和三个整段增长率。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}；GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [AC14-R1](#ac14-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-3_ui.png`；涉及Network的同一请求另存`AC14-3_headers.png`、`AC14-3_payload.png`、`AC14-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC14-N1](#ac14-n1)、[AC14-N2](#ac14-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="ac14-4"></a>
### AC14-4　正式满72 h后

**操作。** 正式满72 h后，导出全部自动任务清单和测试工程当日日报，按源事件、版本、任务完成对账；检查掉线、异常隔离和报警是否造成防碰调度停滞。

**页面/位置：** `/drilling/tasks/anticollision`

**对应接口：** POST /api/algorithm/report/export；GET /api/drilling/centers/alerts/daily-report-range（日报范围）；图像PNG由浏览器生成时无独立接口

**本步结果：** [AC14-R2](#ac14-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-4_ui.png`；涉及Network的同一请求另存`AC14-4_headers.png`、`AC14-4_payload.png`、`AC14-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac14-n2"></a>
**AC14-N2 Network查找：日报/接入证据。**

- 在哪个动作后筛什么：日报按AC09选All筛POST `/report/export`；接入按IO02定位C/runs分页。
- 如何认定本次请求：工程G/B/日期、源运行号一致；资源CSV仅引用IO02。
- 响应从哪层找、保存什么：导出实际final_daily.xlsx；浏览器响应无资源采样原件，也无后台源发送报文，均引用已有源账本和资源CSV。

<a id="ac14-5"></a>
### AC14-5　停用源并导出证据

**操作。** 停用源并导出证据，按AC01本次ID清单统一物理清理测试记录，恢复验收实例配置。中途重启则本轮中断，重新开始时使用新运行编号，不能拼接时长。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`WPS表格/文字（本地文件）`

**对应接口：** POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable；无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [AC14-R3](#ac14-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-5_ui.png`；涉及Network的同一请求另存`AC14-5_headers.png`、`AC14-5_payload.png`、`AC14-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC14-N1](#ac14-n1)、[AC14-N2](#ac14-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac14-r1"></a>
### AC14-R1　每小时业务心跳及72 h汇总

**对应操作：** [AC14-1](#ac14-1)、[AC14-2](#ac14-2)、[AC14-3](#ac14-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC14主表及AC14小时表

**字段/画面说明：** 每小时一行含h0/h72边界：UTC、源最新MD、正式MD/版本、任务号、50井完成/无交点/失败数、页面MD、交互/导出结果、异常与证据路径；摘要为正式持续小时、心跳缺次、任务缺失/失败、内存增长

**取得方法：** 按③节每小时打开对应页面，填实际值，不能事后默认全部正常；每6 h操作项写成功/错误。h72时按事件/版本与任务列表连接，统计源事件数、有正式版本数、有有效结果数及缺失数。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC14-R1，对应操作AC14-1、AC14-2、AC14-3”。

<a id="ac14-r2"></a>
### AC14-R2　自动任务分页及最后日报

**对应操作：** [AC14-4](#ac14-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/tasks_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/detail_T.json`（T换任务号）、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/final_daily.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/h00.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/h72.png`

**字段/画面说明：** JSON为本轮自动任务历史原始记录；Excel为结束当日日报；截图为起终版本/MD/任务状态

**取得方法：** 历史页筛本轮工程与时间，逐页Network复制响应，文件序号递增至末页；结束时用日报导出入口下载；每小时截图按h00～h72命名，6 h导出按report_h06.xlsx等保存。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC14-R2，对应操作AC14-4”。

<a id="ac14-r3"></a>
### AC14-R3　共用资源与源日志原件引用

**对应操作：** [AC14-1](#ac14-1)、[AC14-5](#ac14-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/resources.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/io-csv.jsonl`；工作簿IO02内存表

**字段/画面说明：** 同一轮RSS(bytes)、PID/出生时刻及源sequence/MD/mode；按IO02本轮时间段与mode=CONTINUOUS引用，不混用其他轮次

**取得方法：** 不再启动72 h运行；直接在AC14证据列引用IO02原路径与行号/时间区间。24 h及滑动增长取IO02内存表已计算值，在AC14列明引用窗口与组件。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/AC14-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC14-R3，对应操作AC14-1、AC14-5”。

## ⑤ 结果分析
- 实际连续≥72 h、无崩溃与功能失效、各组件及总RSS每24 h增长≤5%，且50邻井自动计算和交互持续有效才通过。
- 短测外推、进程重启、仅RSS达标但任务停滞、缺资源或功能采样均不能判通过。

# AC15 浏览器软件形态与交付物完整性

## ① 测试数据

- 复用本次W000任务和已导出报表；交付方提供的源码、可执行程序、安装包、用户手册作为审查对象，原件只读。
- 安装验证使用独立空验收实例及同一W000数据子集，不对现有实验库执行初始化。

## ② 测试环境

- Chromium、免费OpenJDK/Node.js/Python运行时、MySQL Community，版本按交付手册；系统文件管理器和命令行核对文件与校验和。
- 不要求执行人员运行源码单元测试来证明交付可用。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="ac15-1"></a>
### AC15-1　在AC15登记四类交付物的实际文件名、路径、版本、文件大

**操作。** 在AC15登记四类交付物的实际文件名、路径、版本、文件大小、提供者和校验和；缺任何一类先记录缺失，不用现有开发目录代替安装包。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [AC15-R1](#ac15-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-1_ui.png`；涉及Network的同一请求另存`AC15-1_headers.png`、`AC15-1_payload.png`、`AC15-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac15-2"></a>
### AC15-2　在独立验收环境按手册逐步安装

**操作。** 在独立验收环境按手册逐步安装，记录依赖版本、配置入口、启动/停止命令和浏览器地址。手册要求的数据库初始化只对该空库执行。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [AC15-R2](#ac15-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-2_ui.png`；涉及Network的同一请求另存`AC15-2_headers.png`、`AC15-2_payload.png`、`AC15-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac15-3"></a>
### AC15-3　用浏览器登录

**操作。** 用浏览器登录，按AC01操作导入W000及W002，执行一次三项防碰，打开结果并导出Excel/PDF；记录手册步骤是否能完成、报错位置及安装产物版本。

**页面/位置：** `/login`；`/drilling/basic/catalog`；`/drilling/tasks/anticollision`

**对应接口：** GET /captchaImage；POST /login；GET /getInfo；GET /getRouters；口令及验证码不保存到报告；POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/commit；GET /api/drilling/well-groups/{G}/registry/versions/{V}；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest；POST /api/algorithm/report/export；GET /api/drilling/centers/alerts/daily-report-range（日报范围）；图像PNG由浏览器生成时无独立接口

**本步结果：** [AC15-R3](#ac15-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-3_ui.png`；涉及Network的同一请求另存`AC15-3_headers.png`、`AC15-3_payload.png`、`AC15-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac15-n1"></a>
**AC15-N1 Network查找：独立安装后的浏览器证据。**

- 在哪个动作后筛什么：登录及安装按本节原步骤；W000/W002扫描按AC05的POST network-scan定位，报表按AC09的POST report/export定位。
- 如何认定本次请求：记录本次独立实例地址，别拿原开发实例G/B/T；只保留业务请求，不保存含口令的登录表单/登录HAR。
- 响应从哪层找、保存什么：扫描task_id/results[].scan_methods与状态；下载Content-Type/文件；安装终端日志、进程状态及重启可读不由Network替代。仅需截图/下载时不额外要求抓包。

<a id="ac15-4"></a>
### AC15-4　验证浏览器与业务/计算服务的部署关系

**操作。** 验证浏览器与业务/计算服务的部署关系，登记实际访问地址和端口、是否需要额外桌面客户端。附件“浏览器系统（C/S）”按实际浏览器访问形态记录，不自行将未交付的桌面客户端写为已具备。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [AC15-R3](#ac15-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-4_ui.png`；涉及Network的同一请求另存`AC15-4_headers.png`、`AC15-4_payload.png`、`AC15-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="ac15-5"></a>
### AC15-5　按手册停止并再次启动该独立实例

**操作。** 按手册停止并再次启动该独立实例，检查保存的任务和数据可读；结束后销毁本次独立验收实例及空库中的测试记录，不影响原服务。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [AC15-R2](#ac15-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-5_ui.png`；涉及Network的同一请求另存`AC15-5_headers.png`、`AC15-5_payload.png`、`AC15-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [AC15-N1](#ac15-n1)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="ac15-r1"></a>
### AC15-R1　交付物及安装核对表

**对应操作：** [AC15-1](#ac15-1)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC15主表及AC15交付表

**字段/画面说明：** 类别=源码/可执行/安装包/手册；实际绝对路径、文件名、版本、大小(bytes)、SHA-256、提供者；安装步骤/预期/实际、失败位置、服务地址/端口、重启后可读

**取得方法：** 对提供方实际文件在文件管理器查看属性；终端在本项目目录对单个文件运行shasum -a 256 '实际项目内路径'，将返回值复制表中；目录用提供方包件或文件清单校验，不编造单个目录哈希。按手册逐项登记。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC15-R1，对应操作AC15-1”。

<a id="ac15-r2"></a>
### AC15-R2　安装及启动日志TXT

**对应操作：** [AC15-2](#ac15-2)、[AC15-5](#ac15-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/install_terminal.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/restart_terminal.txt`

**字段/画面说明：** 原始命令、开始/结束时间、退出码、错误及服务启动状态；排除口令和密钥

**取得方法：** 独立验收环境执行手册命令后，终端选择本次完整输出→复制→文本编辑器保存UTF-8 TXT；每条另记退出码。安装含凭据时只保存脱敏副本。重启过程同法保存，不运行开发测试替代安装。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC15-R2，对应操作AC15-2、AC15-5”。

<a id="ac15-r3"></a>
### AC15-R3　浏览器业务及原生报表

**对应操作：** [AC15-3](#ac15-3)、[AC15-4](#ac15-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/login.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/scan_result.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/after_restart.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/installed_status.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/installed_status.pdf`

**字段/画面说明：** 登录工程、W000/W002三扫描结果、重启后同一持久任务，以及同任务报表

**取得方法：** 第3～5步截图；在安装实例已完成任务用状态报表Excel/PDF入口下载，主表登记安装包版本、任务ID与3种方法状态。报告给出交付缺项数、手册失败步骤数、业务/重启核对结果。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/AC15-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“AC15-R3，对应操作AC15-3、AC15-4”。

## ⑤ 结果分析
- 四类交付物完整，手册在独立环境可完成安装、启动、登录、导入、扫描、导出与重启读取，才通过交付审查。
- 仅开发机能运行、缺安装包或手册步骤不可复现均不通过；未进行独立安装时记未执行。
