**七项要求的当前结论：尚不能认定全部达标。** 本轮交付预设、取证及隔离测试数据，短测不代替考核。

| 指标序号 | 对应操作与结果 | 当前能力 / 达标边界 |
| --- | --- | --- |
| 1 接口类型 | [IO01-4](#io01-4)→[IO01-R1](#io01-r1) | 七类本机源已有预设；SQL Server有独立配置入口但需要真实服务与驱动；PTY不能证明物理串口。全接口覆盖尚未证实。 |
| 2 连续运行 | [IO02-4](#io02-4)～[IO02-8](#io02-8)→[IO02-R5](#io02-r5) | 连续源和资源采样可执行；必须真实满72h、逐组件24h内存增长≤5%，本次未实跑72h。 |
| 3 数据完整性 | [IO03-1](#io03-1)～[IO03-6](#io03-6)→[IO03-R1](#io03-r1) | 下载本轮源事件及完整正式轨道逐行对账；完整率≥99.5%、合法到达报文解析率≥99.9%，不可把点数当报文数。 |
| 4 传输实时性 | [IO04-1](#io04-1)～[IO04-5](#io04-5)→[IO04-R2](#io04-r2) | 必须有系统到达、事务提交、计算触发时点；源端时间不能替代。现有逐事件证据不完整，不能判≤2s/P95≤5s达标。 |
| 5 断线重连 | [IO05-2](#io05-2)～[IO05-6](#io05-6)→[IO05-R3](#io05-r3) | TCP/PTY/SOAP/ETP可注入；每次实际重连≤10s，历史源须验证真实补拉。文件暂停发布不算接收端断链。 |
| 6 异常容错 | [IO06-2](#io06-2)～[IO06-7](#io06-7)→[IO06-R2](#io06-r2)、[IO06-R4](#io06-r4) | 程序内七条序列覆盖四类异常，提供四组时间边界；系统实际隔离及≤1s对齐仍按落库和异常日志判定。 |
| 7 安全与日志 | [IO07-1](#io07-1)～[IO07-7](#io07-7)→[IO07-R4](#io07-r4) | 有真实鉴权源，系统已有加密及至少90天清理下限；仍需安全链与留存证据，不能用密文前缀或短测证明整项通过。 |

同一轮的物理清理集中在[AC01-11](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#ac01-11)→[AC01-R4](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#ac01-r4)，无需另找管理员手工编写DELETE。只清理新建的本轮独立工程；原有正式工程中的零散上传不纳入此入口。

本指南采用“操作编号→本步接口与取证→结果编号”连续卡片；先完成当前卡片，再进入下一编号。WPS报告的图表标题沿用相同编号。共用Network详细操作见[AC01准备部分](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)。

# IO01 接口配置、真实接入与收发核对

## ① 测试数据

- 统一基线`test_data/network/W000.csv`，2001点、MD0～2000 m、井斜0～60°、网格方位359°跨0°至3°；`W000_initial.csv`仅含相同数据的MD0，用于接收端起点。
- 同源文件`test_data/exchange/W000.wits`、`W000.lis`、`W000_witsml141.xml`、`W000_witsml20.xml`分别为WITS Level 0、Level 1与两种WITSML；TXT/MWD与Excel批量解析已在AC01核对，不再重导到主井。
- 连续增量统一用`test_data/stream/increment26100.csv`，26100行、MD2001～28100 m、井斜60°、方位3°；四类异常用`quality7.csv`，各章节按范围引用，不另换一组测点。
- 各协议使用W000下的独立“接入-协议名”井眼隔离来源，全部属于同一测试工程、同一测点基线。主井眼留给AC11自动防碰；不能把多个源同时写入同一井眼后将去重当丢数。

## ② 测试环境

- realtime-drilling-engineering-system已交付实例、Chromium、WPS表格及WPS文字。
- 模拟钻头现有`.venv`与客户端；TCP、SOAP、ETP、CSV/XLSX、SQLite由预设直接发布，不再自建源脚本环境。
- 串口预设是PTY，SQLite需本章第5步的独立实例启动参数。真实SQL Server、物理串口不能由软件预设伪造，其未具备项按第9步明确留证。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="io01-1"></a>
### IO01-1　进入实时接入页面

**操作。** 先完成AC01的工程和W000建档。进入“基础功能→实时数据接入”，只有连接器配置、数据异常日志两个页签。以下源端和系统接收端都运行在本机，地址中的127.0.0.1不适用于跨机器部署。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** POST /api/drilling/centers/connectors?wellGroupId={G}（新增/修改）；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-1_ui.png`；涉及Network的同一请求另存`IO01-1_headers.png`、`IO01-1_payload.png`、`IO01-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io01-n1"></a>
**IO01-N1 Network查找：创建连接器与配置回读。**

- 在哪个动作后筛什么：新增保存前清空，筛`method:POST /api/drilling/centers/connectors`且选路径结尾connectors，不选state/poll；详情改`method:GET /connectors/C`。
- 如何认定本次请求：创建Payload name/type/config.wellboreId、实际endpoint与协议匹配；创建响应id即C。详情URL查询wellGroupId=G，排除/runs及/files。
- 响应从哪层找、保存什么：创建根code/id；详情根connector_id/connector_type/status/config/cursor/credentialConfigured；详情runs仅最近100条，不能当全量。请求体可能带测试凭据，先脱敏再归档。

<a id="io01-n2"></a>
**IO01-N2 Network查找：接收/解析/隔离/正式版本分页。**

- 在哪个动作后筛什么：点详情打开运行日志，过滤`method:GET /connectors/C/runs`；当前TCP等实际C分别替换，不输入C字母。
- 如何认定本次请求：Headers URL G/C与Payload pageNum/pageSize相符，逐页留存，查看本轮create_time/run_id范围。自动接入是后台工作，浏览器不会逐帧出现TCP/SQLite请求。
- 响应从哪层找、保存什么：根rows[k]按run_id定位，读received_count/parsed_count/duplicate_count/isolated_count/record_count/acknowledged_count/survey_version_id/outcome/message/timings_json；正式V再GET `/registry/versions/V`的stations。根total为运行记录数，不是测点数。

<a id="io01-2"></a>
### IO01-2　建立各协议独立井眼

**操作。** 在W000下新建“接入-TCP、接入-虚拟串口、接入-WITSML141、接入-WITSML20、接入-CSV、接入-EXCEL、接入-SQLITE”七个正钻井眼，各导入W000_initial.csv一次，m/deg、网格北、收敛角0、井口0/0/0、MSL。主井眼只供AC/PL，不混写。SQL Server和物理串口不作为本机预设的已覆盖项目。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/library/tree；POST /api/drilling/blocks；POST /api/drilling/well-groups；POST /api/drilling/well-groups/{G}/library/nodes；PUT /api/drilling/well-groups/{G}/library/nodes/{nodeId}；POST /api/drilling/well-groups/{G}/registry/sources（单文件）或POST /api/drilling/well-groups/{G}/registry/sources/batch（多文件）；GET /api/drilling/well-groups/{G}/registry/sources/{S}/cleaned-data；GET /api/drilling/well-groups/{G}/registry/sources/{S}/extractions；POST /api/drilling/well-groups/{G}/registry/extractions/{E}/commit；GET /api/drilling/well-groups/{G}/registry/versions/{V}

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-2_ui.png`；涉及Network的同一请求另存`IO01-2_headers.png`、`IO01-2_payload.png`、`IO01-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO01-N1](#io01-n1)、[IO01-N2](#io01-n2)、[IO01-N3](#io01-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io01-3"></a>
### IO01-3　启动模拟钻头并建立预设

**操作。** 在“模拟钻头”项目终端运行下面两行，使用程序已有虚拟环境，不新建source-venv、不安装ODBC、不要求填写数据库连接串。若原模拟器已运行，直接点客户端“接口接入预设”，不要重复启动管理端。

   ```bash
   cd '/Users/ermoon/study/bupt/项目/模拟钻头'
   .venv/bin/python launch.py
   ```

   客户端点“接口接入预设”，浏览器打开`http://127.0.0.1:18800/acceptance`。选择“IO01 基线”，点“建立/切换预设”。七行都应为STOPPED；只建立配置，不自动发送。再次选择IO01基线会重建独立IO源快照，先下载上轮证据；切IO02连续保留SQLite基线，不改系统正式轨迹。端口冲突会给出错误，保留错误截图，不停止其他井钻头抢占端口。预设源为`/Users/ermoon/study/bupt/项目/模拟钻头/data/acceptance/baseline.csv`，与W000.csv逐字段相同。

本轮编号必须沿用AC01-1已建轮次，不能为本章再次新建。当前页面分为五个功能页签，按编号1→2→3→4执行；配置只显示当前选择的源，先选择左侧类型再操作右侧按钮。

**页面/位置：** `本机终端/文件管理器`；`http://127.0.0.1:18800/acceptance`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件；GET /api/acceptance/presets；POST /api/acceptance/prepare；均在模拟器18800服务

**本步结果：** [IO01-R2](#io01-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-3_ui.png`；涉及Network的同一请求另存`IO01-3_headers.png`、`IO01-3_payload.png`、`IO01-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO01-N1](#io01-n1)、[IO01-N2](#io01-n2)、[IO01-N3](#io01-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io01-4"></a>
### IO01-4　配置七类连接器

**操作。** 在模拟器网页逐个选择左侧类型，再点击右侧“启动并暂停”，产生监听或源文件，但不推进测点；串口是PTY软件链路，不能替代物理串口证据。在系统“连接器配置→新增”逐个填写下表；每个对应第2步同名井眼，名称`IO01-类型`。共用项：轮询1秒、超时5秒、每次500条、乱序窗口0、长度m、角度deg、**方位基准真北**（模拟器发布前已归算）、WITS项码0708/0713/0715。凭据与凭据引用均留空，保存为停用。页面字段只填写所属类型显示的项目，其他字段不需要额外猜填。

   | 系统连接器类型 | 完整连接地址或文件URL | 其他必填项 |
   | --- | --- | --- |
   | WITS TCP | `tcp://127.0.0.1:19070` | WITS Level 0 |
   | 串口 | `/Users/ermoon/study/bupt/项目/模拟钻头/.local-runtime/published/serial/io-serial` | 9600、8N1、无流控、WITS Level 1；PTY虚拟串口 |
   | WITSML 1.4.1 | `http://127.0.0.1:19072/store` | Store SOAP（轮询）；井W000、井眼W000-MAIN、轨迹W000-TRACK |
   | WITSML 2.0 | `ws://127.0.0.1:19073/etp` | ETP 1.2 Store（轮询）；对象URI `eml:///witsml20.Trajectory(00000000-0000-4000-8000-000000000001)` |
   | CSV | `http://127.0.0.1:18800/published/io-csv.csv` | HTTP(S)文件列表，UTF-8 BOM，字段md/inclination/azimuth |
   | EXCEL | `http://127.0.0.1:18800/published/io-excel.xlsx` | HTTP(S)文件列表，工作表`Survey`（区分大小写） |
   | SQLite | `sqlite:///Users/ermoon/study/bupt/项目/模拟钻头/.local-runtime/published/io-sqlite.sqlite` | 表survey，测深md、井斜inclination、方位azimuth、时间timestamp，勾选按时间补拉 |

   上述HTTP端口是管理服务默认18800；若启动时改端口，以预设网页每行显示地址为准。配置及状态可用网页“下载本轮配置及状态”取得，不包含系统G/B/C，井眼仍由第2步选择，其业务ID按N4记录。

**页面/位置：** `http://127.0.0.1:18800/acceptance`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务；POST /api/drilling/centers/connectors?wellGroupId={G}（新增/修改）；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO01-R1](#io01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-4_ui.png`；涉及Network的同一请求另存`IO01-4_headers.png`、`IO01-4_payload.png`、`IO01-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO01-N1](#io01-n1)、[IO01-N2](#io01-n2)、[IO01-N3](#io01-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io01-5"></a>
### IO01-5　设置SQLite授权目录

**操作。** SQLite接收端需要明确的授权目录。在**独立验收实例**尚未启动时，用下列命令启动；密码提示处输入本机数据库既有密码。本步骤不修改正式实例的授权范围，不对运行中的正式实例执行restart。若当前5173/8080/8000已被正式实例占用，保留现用地址，SQLite项目登记“独立实例未具备”，不能为测试重启正式业务。所有非SQLite预设照常使用。

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   DRILLING_SQLITE_ROOT='/Users/ermoon/study/bupt/项目/模拟钻头/.local-runtime/published' ./deploy/local.sh start
   ```

   不需要人工建表，模拟器SQLite启动时自动建立survey。若系统报告“文件必须位于授权目录”，保存错误并核对本步骤是否在该接收实例生效，不通过放宽到整个磁盘解决。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-5_ui.png`；涉及Network的同一请求另存`IO01-5_headers.png`、`IO01-5_payload.png`、`IO01-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io01-6"></a>
### IO01-6　单步验证并发送基线

**操作。** 系统启用一个连接器后，回模拟器该行点“单步”，刷新状态，应cursor=1、末MD0。系统正式MD0原已存在，应识别重复。再点右侧“继续”，点击“刷新状态”查看游标，达到cursor=2001后点“暂停”，系统各独立井眼终态应2001点（1重复、2000新增）。源端发布计数不是正式接收计数；逐一完成七个类型，每个源与对应C/B单独核对。XLSX累计写入可能比设定0.02秒慢，基线完整性不据计划发送间隔判断性能。

**页面/位置：** `http://127.0.0.1:18800/acceptance`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务；POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable

**本步结果：** [IO01-R1](#io01-r1)、[IO01-R3](#io01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-6_ui.png`；涉及Network的同一请求另存`IO01-6_headers.png`、`IO01-6_payload.png`、`IO01-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io01-n3"></a>
**IO01-N3 Network查找：手动读取与源端区分。**

- 在哪个动作后筛什么：仅③节确实点“读取”才出现POST `/connectors/poll`，体ids包含C；启停为POST `/connectors/state`，体action/ids。
- 如何认定本次请求：不能为补日志反复点poll导致额外读取；源发送日志独立取得。
- 响应从哪层找、保存什么：poll响应results[k].id/outcome/count/timings，与runs持久记录按C和时间关联。源端真正报文/ACK不在该浏览器HAR中，按源账本与正式数据对账。

<a id="io01-7"></a>
### IO01-7　下载接收轨迹与运行日志

**操作。** 系统打开连接器详情→运行日志，按本步Network查找项读取全页并保存；从对应正式版本下载完整轨道。用WPS表格以MD对齐W000.csv与正式下载数据，分别比较MD/I/A和正式点数。读完后再读一次不应新增重复测点。LIS的float32角度量化差单列，SOAP与ETP必须按各自真实协议登记。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`/drilling/basic/catalog`；`WPS表格/文字（本地文件）`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}；GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）；无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO01-R1](#io01-r1)、[IO01-R3](#io01-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-7_ui.png`；涉及Network的同一请求另存`IO01-7_headers.png`、`IO01-7_payload.png`、`IO01-7_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO01-N1](#io01-n1)、[IO01-N2](#io01-n2)、[IO01-N3](#io01-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io01-8"></a>
### IO01-8　下载本轮源原件和账本

**操作。** 在模拟器“1 数据源与接口”左侧选择本协议源→“3 下载与对账”，分别点“下载源原件CSV”“下载本轮已发CSV”“下载本轮源账本JSONL”“下载本轮配置及状态”，移到本章证据目录，按协议命名。原件是完整输入，已发CSV只含当前run_id实际发布事件；没有发布记录会拒绝下载。字段run_id/event_id用于锁定轮次和唯一发布事件，sequence为源序号，mode为ONCE或CONTINUOUS，source_delivered_epoch_ms是源端发布完成时间，不是接收/入库/ACK。本轮切连续模式后仍保留同一run_id，按mode区分；新建轮次不删除旧账本，只在下载时筛当前轮次。

**页面/位置：** `http://127.0.0.1:18800/acceptance`→3 下载与对账

**对应接口：** GET /api/acceptance/source/{bit_id}（源原件）；GET /api/acceptance/ledger/{bit_id}?format=csv（本轮已发）；GET /api/acceptance/ledger/{bit_id}（JSONL）；GET /api/acceptance/presets（配置及轮次）；均为模拟器接口

**本步结果：** [IO01-R2](#io01-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-8_ui.png`；涉及Network的同一请求另存`IO01-8_headers.png`、`IO01-8_payload.png`、`IO01-8_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO01-N1](#io01-n1)、[IO01-N2](#io01-n2)、[IO01-N3](#io01-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io01-9"></a>
### IO01-9　核对SQL Server与物理串口覆盖

**操作。** SQL Server的真实接入依赖SQL Server服务及TDS/ODBC协议。修改普通模拟器不能把SQLite/HTTP变成SQL Server。当前本机没有可调用的SQL Server实例，预设明确标“未覆盖”；**本指南不再要求操作者安装Developer/Express、ODBC、pyodbc或猜填连接串**。SQL Server、物理串口这两项在主表记录“未执行—缺少真实环境”，附预设能力截图；不得登记全接口验收通过。已有SQL Server发布功能保留，未替换协议。

模拟器“1 数据源与接口”的SQL Server行现在给出环境变量/驱动检查和“建立SQL Server预设”入口（POST /api/acceptance/sqlserver）。缺环境时明确拒绝；已有独立测试库环境才建立独立io_survey_轮次后缀表，不能据建立配置声称TDS接入已通过。

**页面/位置：** `http://127.0.0.1:18800/acceptance`

**对应接口：** GET /api/acceptance/presets；POST /api/acceptance/prepare；均在模拟器18800服务

**本步结果：** [IO01-R1](#io01-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-9_ui.png`；涉及Network的同一请求另存`IO01-9_headers.png`、`IO01-9_payload.png`、`IO01-9_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO01-N1](#io01-n1)、[IO01-N2](#io01-n2)、[IO01-N3](#io01-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io01-10"></a>
### IO01-10　停止暂不用的数据源

**操作。** 保留本轮工程及连接器，供后续章节复用。暂不使用的源在模拟器点“停止”，系统连接器停用。停止不是删除；全部取证后按AC01本轮ID清单物理清理新增业务数据。正式工程数据不修改。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`http://127.0.0.1:18800/acceptance`

**对应接口：** POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable；POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务

**本步结果：** 本步为准备/配置，保存操作编号、实际业务ID和页面截图，供本章后续结果引用；不单独判业务通过。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-10_ui.png`；涉及Network的同一请求另存`IO01-10_headers.png`、`IO01-10_payload.png`、`IO01-10_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO01-N1](#io01-n1)、[IO01-N2](#io01-n2)、[IO01-N3](#io01-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="io01-r1"></a>
### IO01-R1　各协议接入汇总及字段对账

**对应操作：** [IO01-4](#io01-4)、[IO01-6](#io01-6)、[IO01-7](#io01-7)、[IO01-9](#io01-9)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO01主表及IO01对账表

**字段/画面说明：** 每协议：连接器/井眼ID、实际传输方式/端点或设备、源点数、received/parsed/duplicate/isolated/record_count、正式点数/版本、MD范围；逐MD为源/正式I/A及差。record_count解释为本记录新增数，不能等同当前总点数

**取得方法：** 连接器详情→运行日志逐页取计数；正式实钻版本下载后WPS表格按MD对齐W000.csv逐行相减。主表填每接口正式点数、最大字段差、重复/隔离/新增计数及实际设备；计数若后端字段含义不同，登记原字段映射，不直接套名。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO01-R1，对应操作IO01-4、IO01-6、IO01-7、IO01-9”。

<a id="io01-r2"></a>
### IO01-R2　各接口源账本及预设快照

**对应操作：** [IO01-3](#io01-3)、[IO01-8](#io01-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/io-wits-tcp.jsonl`（其余为io-serial、io-witsml-1-4-1、io-witsml-2-0、io-csv、io-excel、io-sqlite）、同目录`connector-presets.json`及`simulator.png`

**字段/画面说明：** run_id=本轮编号，event_id=唯一发布事件编号，sequence=源序号，mode=单次/连续，transport=协议，source_delivered_epoch_ms=源端发布时间，invalid_kind=注入类型，published=实际发布字段；TCP的raw_frame为实际原帧。快照含端点、映射、状态、计数及能力限制

**取得方法：** 第8步下载后移动到该目录，模拟器显示类型/端点/点数后截图。源账本时间不是业务ACK；先在左侧选择类型，再在“3 下载与对账”点“下载本轮已发CSV”将账本展开为sequence、mode、transport、source_delivered_epoch_ms、md、inclination、azimuth、invalid_kind，保存同名.csv后可由WPS直接打开。SQL Server和物理串口记录未执行。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO01-R2，对应操作IO01-3、IO01-8”。

<a id="io01-r3"></a>
### IO01-R3　系统正式轨道与分页日志

**对应操作：** [IO01-6](#io01-6)、[IO01-7](#io01-7)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP_formal.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP_runs_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP_config.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP.har`

**字段/画面说明：** 正式MD/I/A及版本；日志含接收/解析/新增/去重/隔离、时间、错误；配置图含协议及字段映射，凭据遮盖

**取得方法：** 逐连接器在详情查看全部运行页，Network复制每页响应并递增页码；正式井眼下载完整轨道；配置刷新回读截图，HAR脱敏保存。其他已执行预设把TCP替换为SERIAL、CSV、EXCEL、WITSML141、WITSML20、SQLITE；SQLSERVER未执行不生成虚假证据。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/IO01-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO01-R3，对应操作IO01-6、IO01-7”。

源端运行文件位于模拟钻头的`.local-runtime/published/`；它们会继续变化，报告使用本章冻结的下载原件及截图。

## ⑤ 结果分析
- 每种已执行类型真实进入正式轨迹、各2001点且字段一致，才通过该类型。PTY串口不代表物理串口；SQL Server和物理设备未具备时明确未执行，不能给全接口通过结论。
- 发送字节成功、HTTP可访问、SQL可连接只证明源或链路状态，必须同时有系统解析、入库及版本证据。只有文件导出不证明数据已送达另一个系统。
- 错井、漏点、重复写入、格式误映射或把某协议替代另一协议均不通过。

# IO02 连续72小时运行与每24小时内存增长

## ① 测试数据

- 复用IO01各接口2001点基线与`test_data/stream/increment26100.csv`，10 s一条，预热180条30 min，正式25920条72 h。各接口目标井眼独立；不混写、不在72 h内重导基线。
- 防碰AC14共用同一轮记录。主井W000若已执行AC11前60条，连续源从下一未使用MD开始，仍需完整180+25920条；不足部分按同一60°/3°规则继续生成并在源账本登记，不覆盖旧事件。

## ② 测试环境

- IO01同一验收实例及各实际源；模拟钻头预设；资源采样使用系统算法服务已有Python和psutil，系统活动监视器或任务管理器确认PID。
- 源端、业务端和浏览器时钟同步UTC；电脑接电、关闭自动睡眠。浏览器常开且声音许可已启用，50邻井、三项扫描和自动化保持生效。
- 本机受管服务PID从`.local-runtime/services.json`读取；浏览器页面渲染PID从Chromium任务管理器取得。记录进程创建时间，防止PID复用误当连续运行。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="io02-1"></a>
### IO02-1　登记长跑环境与参数

**操作。** 保存IO01连接器配置及主井当前MD。在IO02登记本轮运行号、每接口目标井眼、起始MD、50邻井版本、所有轮询/并发/刷新参数和机器配置。启动源前确认每种接口已具备IO01真实接入证据；未具备的接口单列未执行。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO02-R5](#io02-r5)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-1_ui.png`；涉及Network的同一请求另存`IO02-1_headers.png`、`IO02-1_payload.png`、`IO02-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io02-n1"></a>
**IO02-N1 Network查找：72 h运行全量分页。**

- 在哪个动作后筛什么：结束时从详情运行日志选100/页，筛GET `/connectors/C/runs`；每协议对应C。
- 如何认定本次请求：页码pageNum从1递增、pageSize=100；若运行中列表仍增长，记录首次/末次run_id和本轮UTC窗口，最后以run_id去重，只保留窗口内行但不修改原件。
- 响应从哪层找、保存什么：rows[].run_id/outcome/create_time/survey_version_id及各计数、timings_json；total是该连接器日志总数，需覆盖本轮边界而不是只看最近100。存各协议_runs_pageNNN.json。

<a id="io02-n2"></a>
**IO02-N2 Network查找：小时心跳与自动计算。**

- 在哪个动作后筛什么：配置回读GET `/connectors/C`取status/last_heartbeat/cursor/config；自动结果GET `/automation/latest?wellboreId=B`。
- 如何认定本次请求：同G/C/B与小时记录窗口；latest确认covered_survey_version_id为该新版本。
- 响应从哪层找、保存什么：latest.network.task_id/covered_through_md/timing及jobs；RSS与source JSONL由指南脚本产生，不通过Network下载。服务活着、HTTP200或详情success都不代表已经连续72 h。

<a id="io02-2"></a>
### IO02-2　切换连续发送模式

**操作。** 在模拟器左侧依次选择七种类型，每次点击右侧“停止”，确认均STOPPED；先下载IO01源账本冻结基线证据。模式选“IO02 连续”，点“建立/切换预设”。预设自动改为`increment.csv`的MD2001～28100、10秒/点、CONTINUOUS，不需填写TEST_INTERFACES或连接串。不点复位，不重新导入基线。**要求各独立接入井眼当前恰为MD2000**；超过2000的井眼不用于这轮预设，使用第IO01步已建且尚未推进的独立井眼，不向已推进井眼回灌旧点。AC11用主井眼，与此隔离。

**页面/位置：** `http://127.0.0.1:18800/acceptance`

**对应接口：** GET /api/acceptance/presets；POST /api/acceptance/prepare；均在模拟器18800服务

**本步结果：** [IO02-R1](#io02-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-2_ui.png`；涉及Network的同一请求另存`IO02-2_headers.png`、`IO02-2_payload.png`、`IO02-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO02-N1](#io02-n1)、[IO02-N2](#io02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io02-3"></a>
### IO02-3　启动各协议连续源

**操作。** 依次选择左侧类型并点击右侧“启动并暂停”，保留IO01系统连接器的相同端点、表名与井眼。系统启用后逐行点“继续”，每10秒发布一个新测点。CSV/XLSX本次快照从2001开始，正式基线仍在系统；SQLite保留原2001点再累积新点，SOAP/ETP保留本轮新增历史。各类均用网页“下载源账本”取证。未具备SQL Server和物理串口的行继续未执行，不伪造源名单。

**页面/位置：** `http://127.0.0.1:18800/acceptance`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务；POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable

**本步结果：** [IO02-R1](#io02-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-3_ui.png`；涉及Network的同一请求另存`IO02-3_headers.png`、`IO02-3_payload.png`、`IO02-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO02-N1](#io02-n1)、[IO02-N2](#io02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io02-4"></a>
### IO02-4　预热并记录正式起点

**操作。** 每接口预热180条，分别记其第181条源记录为正式起始事件，同时记接收侧实际时间t0；正式运行时间必须至少259200秒；事件数按本轮源账本实际统计，不预填25920。源账本mode=CONTINUOUS，按sequence与本轮时间筛选，预热不计入正式分母。电脑接电、系统设置关闭睡眠；手工停止或进程重启均记录中断，不拼接成72小时。预设不会自动判通过，也不会自动重启。

**页面/位置：** `http://127.0.0.1:18800/acceptance`

**对应接口：** GET /api/acceptance/ledger/{bit_id}（JSONL）或同路径?format=csv（WPS源表）；GET /api/acceptance/presets；下载源账本/配置，无系统业务写入

**本步结果：** [IO02-R1](#io02-r1)、[IO02-R5](#io02-r5)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-4_ui.png`；涉及Network的同一请求另存`IO02-4_headers.png`、`IO02-4_payload.png`、`IO02-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO02-N1](#io02-n1)、[IO02-N2](#io02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io02-5"></a>
### IO02-5　启动资源采样

**操作。** 浏览器按Shift+Esc打开任务管理器，右键列头勾选“进程ID”，找标题为本次钻井系统的页面行，抄该行进程ID（不是浏览器主进程或GPU行）。另开本项目终端，运行下方read时输入这个数字并回车，再执行分钟级资源采样。脚本只读取当前项目服务与指定页面，不检查其他工程：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   read TEST_BROWSER_PID
   export TEST_BROWSER_PID
   algorithm-server/.venv/bin/python - <<'PY'
   import csv,json,os,time,psutil
   from pathlib import Path
   state=json.loads(Path('.local-runtime/services.json').read_text());ids={k:v['pid'] for k,v in state.items()}
   ids['browser']=int(os.environ['TEST_BROWSER_PID']);birth={k:psutil.Process(v).create_time() for k,v in ids.items()}
   out=Path('test_root/test_data/results/IO/IO02');out.mkdir(parents=True,exist_ok=True)
   with (out/'resources.csv').open('x',newline='') as f:
       w=csv.writer(f);w.writerow(['utc_epoch_ms','elapsed_s','component','pid','birth','alive','rss_bytes','error']);start=time.monotonic()
       while time.monotonic()-start<=261060:
           for name,pid in ids.items():
               try:
                   p=psutil.Process(pid);assert p.create_time()==birth[name]
                   procs={x.pid:x for x in [p,*p.children(recursive=True)]};rss=sum(x.memory_info().rss for x in procs.values())
                   w.writerow([time.time_ns()//1000000,time.monotonic()-start,name,pid,birth[name],1,rss,''])
               except (psutil.Error,AssertionError) as e:w.writerow([time.time_ns()//1000000,time.monotonic()-start,name,pid,birth[name],0,'',type(e).__name__])
           f.flush();time.sleep(60)
   PY
   ```

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [IO02-R2](#io02-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-5_ui.png`；涉及Network的同一请求另存`IO02-5_headers.png`、`IO02-5_payload.png`、`IO02-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io02-6"></a>
### IO02-6　逐小时检查业务功能

**操作。** 资源采样覆盖预热加72 h。每小时操作连接器详情、数据异常日志、实时大屏、防碰详情和导出，记录最新源MD、正式MD、自动任务、页面/音频状态。每接口检查心跳与实际新点，源端计划10 s间隔不算断线，超出发送计划且没有新点或处理记录才登记中断。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`/drilling/basic/realtime-data?tab=quality`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}；GET /api/drilling/centers/quality?wellGroupId={G}；POST /api/drilling/centers/quality/resolve?wellGroupId={G}（确认已阅）；GET /api/drilling/well-groups/{G}/automation/collision-profile（新井对明细）；旋转/缩放/平移/图例通常在浏览器完成，不一定有新请求

**本步结果：** [IO02-R3](#io02-r3)、[IO02-R4](#io02-r4)、[IO02-R5](#io02-r5)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-6_ui.png`；涉及Network的同一请求另存`IO02-6_headers.png`、`IO02-6_payload.png`、`IO02-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO02-N1](#io02-n1)、[IO02-N2](#io02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io02-7"></a>
### IO02-7　计算24小时内存增长

**操作。** 用WPS表格按组件、PID和时间排序，正式t0后的各24 h窗口计算`增长率=末RSS/首RSS−1`，先核对0～24、24～48、48～72 h，再按分钟滑动窗口查最大增长；首末采样时间差必须达到24 h，跨组件总和先按同一时刻去重PID后求和，不能把重叠进程树重复累计。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO02-R2](#io02-r2)、[IO02-R5](#io02-r5)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-7_ui.png`；涉及Network的同一请求另存`IO02-7_headers.png`、`IO02-7_payload.png`、`IO02-7_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io02-8"></a>
### IO02-8　满72小时后冻结证据

**操作。** 正式满72 h后停用连接器和源端，保存所有源账本、正式轨道、运行日志分页及资源CSV。重启、中断、功能失效必须保留，不拼接短测；本章不在中途自动重启以掩盖内存增长。全部模块结束按AC01统一清理。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`http://127.0.0.1:18800/acceptance`

**对应接口：** POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable；POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务；GET /api/acceptance/ledger/{bit_id}（JSONL）或同路径?format=csv（WPS源表）；GET /api/acceptance/presets；下载源账本/配置，无系统业务写入

**本步结果：** [IO02-R1](#io02-r1)、[IO02-R2](#io02-r2)、[IO02-R3](#io02-r3)、[IO02-R4](#io02-r4)、[IO02-R5](#io02-r5)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-8_ui.png`；涉及Network的同一请求另存`IO02-8_headers.png`、`IO02-8_payload.png`、`IO02-8_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO02-N1](#io02-n1)、[IO02-N2](#io02-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="io02-r1"></a>
### IO02-R1　各源端连续JSONL账本

**对应操作：** [IO02-2](#io02-2)、[IO02-3](#io02-3)、[IO02-4](#io02-4)、[IO02-8](#io02-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/io-wits-tcp.jsonl`；其他类型沿用IO01对应bit_id文件名

**字段/画面说明：** sequence=本源序号；mode=CONTINUOUS；transport=协议；published=实际MD/I/A；source_delivered_epoch_ms=发布完成UTC毫秒；invalid_kind=注入类型。账本只记实际发布，不等同系统ACK；错误见源状态及事件

**取得方法：** 结束后在模拟器各行“下载源账本”，移动到该目录。按mode及本轮时间取本轮连续段，sequence1～180为预热，其后为正式样本；原件不删预热。源错误和未发送的计划点结合increment.csv与状态登记，不从完整率分母剔除。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO02-R1，对应操作IO02-2、IO02-3、IO02-4、IO02-8”。

<a id="io02-r2"></a>
### IO02-R2　自动资源采样CSV

**对应操作：** [IO02-5](#io02-5)、[IO02-7](#io02-7)、[IO02-8](#io02-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/resources.csv`

**字段/画面说明：** utc_epoch_ms=UTC采样时刻；elapsed_s=脚本运行秒；component=组件；pid/birth=进程号/出生epoch秒；alive=身份仍有效；rss_bytes=本进程树RSS；error=退出/身份异常。不同组件进程树重叠时不能直接求和

**取得方法：** 第5步自动每60 s追加；运行前核对浏览器PID，结束后用WPS表格打开。断PID/birth、alive=0、空RSS必须保留并标中断；总RSS仅在有独立PID去重依据时统计，否则总增长证据不足。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO02-R2，对应操作IO02-5、IO02-7、IO02-8”。

<a id="io02-r3"></a>
### IO02-R3　分页运行日志及正式下载

**对应操作：** [IO02-6](#io02-6)、[IO02-8](#io02-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_runs_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_final.csv`

**字段/画面说明：** 全量日志为接入/错误/版本/任务链；final为结束时正式MD/I/A

**取得方法：** 连接器详情每页100条，逐页Network复制响应至末页，文件页码递增；正式实钻下载完整版本。其他协议把TCP替换为实际协议名，与源日志protocol一致。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO02-R3，对应操作IO02-6、IO02-8”。

<a id="io02-r4"></a>
### IO02-R4　分段浏览器请求HAR

**对应操作：** [IO02-6](#io02-6)、[IO02-8](#io02-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_h00.har`至`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_h72.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_final_pages.har`

**字段/画面说明：** 每小时检查窗口内实际浏览器请求URL/方法/输入/响应/状态/时间；final_pages为结束后全量运行日志分页，不能声称覆盖72 h所有后台报文

**取得方法：** 按共用N2只在每小时检查窗口开录制，检查后暂停→按N9保存；h00～h72对应真实检查小时，其他协议替换TCP前缀，没执行的窗口不造空HAR。结束分页前新开一个捕获窗口，逐页读取后导出final_pages；原JSON仍逐页保存。AC14引用本轮同一原件。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO02-R4，对应操作IO02-6、IO02-8”。

<a id="io02-r5"></a>
### IO02-R5　运行、小时心跳及内存分析表

**对应操作：** [IO02-1](#io02-1)、[IO02-4](#io02-4)、[IO02-6](#io02-6)、[IO02-7](#io02-7)、[IO02-8](#io02-8)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO02主表、IO02小时表、IO02内存表

**字段/画面说明：** 主表每协议：运行号、正式t0/t1 UTC、时长(h)、源/正式数、断流/重连/崩溃/功能失败；小时表含h0～h72的MD/版本/任务及操作结果；内存表每组件/窗口含PID/birth、首末时刻/RSS、覆盖秒数、增长率及最大滑动值

**取得方法：** 每小时页面检查后填心跳；WPS表格筛资源到正式t0以后，按组件及同PID/birth匹配至少相隔86400 s的首末采样，算末RSS/首RSS−1，逐分钟滚动。正式时长=(t1−t0)/3600000；主表引用0～24/24～48/48～72 h及最大滑动24 h值，列缺采样/中断数。源/正式数由IO03对账回填。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/IO02-R5_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO02-R5，对应操作IO02-1、IO02-4、IO02-6、IO02-7、IO02-8”。

上述文件供AC14复用；源账本和资源数据不重跑、不重复复制。结果报告必须能从主表读取每协议实际持续小时数、每组件最大24 h增长百分比及功能失败数。

## ⑤ 结果分析
- 每个要求接口真实连续≥72 h无中断/崩溃/功能失效，各组件及总RSS每24 h增长≤5%，并有新数据业务落库和自动计算证据，才通过该接口稳定性。
- 单接口长跑、短测外推、进程重启、缺资源采样、源数据停止但进程存活均不能证明全部接口达标。

# IO03 收发对账完整率和解析成功率

## ① 测试数据

- 复用IO02同一轮源账本及增量数据，不为完整率再导入数据。每接口正式阶段25920条合法唯一事件；需要预先核对时取`increment26100.csv`前10000行，使用尚未接入的独立轮次与MD范围。
- 异常容错集quality7.csv单独统计，不混入合法报文解析率分母。已有MD0重复在IO01已解释，不算正式连续阶段漏数。

## ② 测试环境

- 源数据库/发送账本、Chromium连接器日志、正式轨道导出及WPS表格。
- 源端记录承诺发送/提交与接收端业务确认分离；没有业务ACK时用正式落库版本与MD全量对账，不把socket写出当ACK。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="io03-1"></a>
### IO03-1　确定源端正式统计窗口

**操作。** 从IO02按每接口正式t0～t1及mode=CONTINUOUS、sequence>180筛出合法唯一源事件，记录应到数N、源序号sequence、MD、三字段及source_delivered_epoch_ms，排除预热但保留发送失败事件。

**页面/位置：** `http://127.0.0.1:18800/acceptance`

**对应接口：** GET /api/acceptance/ledger/{bit_id}（JSONL）或同路径?format=csv（WPS源表）；GET /api/acceptance/presets；下载源账本/配置，无系统业务写入

**本步结果：** [IO03-R1](#io03-r1)、[IO03-R2](#io03-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-1_ui.png`；涉及Network的同一请求另存`IO03-1_headers.png`、`IO03-1_payload.png`、`IO03-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io03-n1"></a>
**IO03-N1 Network查找：同轮对账所需字段。**

- 在哪个动作后筛什么：复用IO02各页JSON，需补读仅GET `/connectors/C/runs`及GET `/registry/versions/V`；不再POST ingest/poll。
- 如何认定本次请求：run.create_time落本轮，正式V的wellbore_id为本协议B；按来源event_id或已记录MD范围关联。
- 响应从哪层找、保存什么：runs rows[].received_count/parsed_count/record_count/duplicate_count/isolated_count/acknowledged_count；版本stations[].md/inclination/azimuth/raw_json。raw_json为字符串时按N7读取实际保留的来源时间/ID，缺来源键如实记缺失。

<a id="io03-n2"></a>
**IO03-N2 Network查找：发送方向/远端ACK（确实执行才取）。**

- 在哪个动作后筛什么：连接器有真实发送业务时，点击发送对应POST `/api/drilling/centers/connectors/send`；不能用下载或received_count代替远端ACK。
- 如何认定本次请求：发送Payload需核对C、正式版本和目标；远端ACK由源/对端服务真实日志提供。
- 响应从哪层找、保存什么：系统运行记录sent_count/acknowledged_count及timings_json中的方向与发送/确认信息以实际返回为准。当前接收运行也可能填sent_count，必须核对direction，不能据列名直接判双向通过。

<a id="io03-2"></a>
### IO03-2　下载完整接收轨迹和日志

**操作。** 从该井眼下载完整正式轨道，以本轮MD范围筛选；连接器日志按页取全，汇总received_count、parsed_count、isolated_count、duplicate_count、record_count及业务版本。批次计数仅作核对，分母以源账本唯一事件为准。

**页面/位置：** `/drilling/basic/catalog`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）；GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO03-R1](#io03-r1)、[IO03-R2](#io03-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-2_ui.png`；涉及Network的同一请求另存`IO03-2_headers.png`、`IO03-2_payload.png`、`IO03-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO03-N1](#io03-n1)、[IO03-N2](#io03-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io03-3"></a>
### IO03-3　逐事件匹配与字段对账

**操作。** 在WPS表格以MD及来源类型匹配源和接收表，逐行检查MD/I/A及时间；对缺失、重复、值不一致分别标记。即使系统日志完整率100%，仍需独立逐行对账。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO03-R1](#io03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-3_ui.png`；涉及Network的同一请求另存`IO03-3_headers.png`、`IO03-3_payload.png`、`IO03-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io03-4"></a>
### IO03-4　计算完整率和解析率

**操作。** 计算`完整率=正式有效落库且字段一致的唯一事件数/N`。解析率按“合法源报文成功解析数/已到达的合法源报文数”计算；丢失未到达记录不能同时从完整率分母剔除。报文含多点时先登记报文—测点映射，不混用报文数与点数。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO03-R1](#io03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-4_ui.png`；涉及Network的同一请求另存`IO03-4_headers.png`、`IO03-4_payload.png`、`IO03-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io03-5"></a>
### IO03-5　核对实际业务确认

**操作。** 若接口有系统向源端发送和ACK功能，按同一事件核对发送、远端收到、远端提交/ACK三层计数；界面未提供发送功能时登记方向未具备，不用下载CSV当作远端接收。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** POST /api/drilling/centers/connectors?wellGroupId={G}（新增/修改）；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO03-R1](#io03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-5_ui.png`；涉及Network的同一请求另存`IO03-5_headers.png`、`IO03-5_payload.png`、`IO03-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO03-N1](#io03-n1)、[IO03-N2](#io03-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io03-6"></a>
### IO03-6　保存各协议独立判定

**操作。** 在IO03记录每接口独立分子、分母、失败原因和比例，再给总体。禁止以大流量接口的平均比例掩盖另一接口不达标。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO03-R1](#io03-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-6_ui.png`；涉及Network的同一请求另存`IO03-6_headers.png`、`IO03-6_payload.png`、`IO03-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="io03-r1"></a>
### IO03-R1　逐事件源—正式对账表

**对应操作：** [IO03-1](#io03-1)、[IO03-2](#io03-2)、[IO03-3](#io03-3)、[IO03-4](#io03-4)、[IO03-5](#io03-5)、[IO03-6](#io03-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO03主表、IO03事件表、IO03报文表

**字段/画面说明：** 事件表：协议/运行号/event_id/MD、源I/A/时间、正式I/A/时间/版本、来源关联、缺失/重复/错误值/一致标记；报文表：报文ID、关联测点数、到达合法、解析成功，区分报文和点两个口径

**取得方法：** 模拟器下载同一源的“源表CSV”，用WPS打开.csv（UTF-8、逗号、首行字段）；筛mode=CONTINUOUS和sequence>180，再按md列关联完整正式下载；源I/A直接取CSV的inclination/azimuth，也可按sequence核对increment26100.csv。没有phase/measured、event_id或TEST_START_MD字段，不要求操作者补造。逐行比值与来源，1/0标记；缺少event_id时用已登记MD及来源键，不编造ID。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO03-R1，对应操作IO03-1、IO03-2、IO03-3、IO03-4、IO03-5、IO03-6”。

<a id="io03-r2"></a>
### IO03-R2　原始证据引用

**对应操作：** [IO03-1](#io03-1)、[IO03-2](#io03-2)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/io-wits-tcp.jsonl`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_final.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_runs_page001.json`

**字段/画面说明：** 分别证明应到事件、正式落库值及合法报文接收/解析；运行号及协议替换为实际值，分页须取全

**取得方法：** 直接使用同一轮IO02原件，在事件/报文表写文件路径和行号或日志ID。需要双向ACK时另保存真实远端接收响应为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/TCP_remote_ack.json`；未提供发送/ACK功能则不生成该文件。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/IO03-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO03-R2，对应操作IO03-1、IO03-2”。

IO03主表逐接口列N源合法唯一事件、到达合法报文数、解析成功合法报文数、正式字段一致唯一事件数、缺失/重复/错误数。用COUNTIF汇总标记列；完整率=一致唯一事件/N，解析率=成功合法报文/到达合法报文，设置百分数至少3位小数。分子/分母同时保留；合法到达报文的独立证据缺失时不能只用点数推解析率，填证据不足。

## ⑤ 结果分析
- 每接口收发对账完整率≥99.5%、合法报文解析成功率≥99.9%，两项同时满足。以实际正式窗口的N条合法单点事件为分母，完整落库至少CEILING(0.995×N,1)条；解析按实际合法到达报文数M统计，至少CEILING(0.999×M,1)成功。只有N或M实际恰为25920时才使用对应示例阈值，不预填固定分母。
- 零分母、未知分母、只看接收计数、以重复条数充成功或将异常注入算合法解析失败均不作有效通过证据。

# IO04 到达至入库并触发计算的实时性

## ① 测试数据

- 复用IO02正式连续阶段同一批源事件及IO03对账，不另换格式或测点。各接口分别统计；主井W000事件关联AC11/AC14防碰任务。
- 记录低负载与实际并发负载标签，不删除失败、重试及高延迟样本。

## ② 测试环境

- Chromium连接器详情、Network与自动任务记录；源端UTC账本和系统接收/提交计时。
- WPS表格：逐事件耗时、nearest-rank P95与阈值计数。跨主机先记录时钟偏差，精度不足以判秒级时登记证据不足。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="io04-1"></a>
### IO04-1　确定系统三个计时时点

**操作。** 确定三个系统时点：t0为数据实际到达接收端，t1为正式版本事务提交完成，t2为关联计算已触发/入队。源端发送时间仅作传输段参考，不当到达时间。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO04-R1](#io04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/IO04-1_ui.png`；涉及Network的同一请求另存`IO04-1_headers.png`、`IO04-1_payload.png`、`IO04-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io04-n1"></a>
**IO04-N1 Network查找：实际持久计时能拿到什么。**

- 在哪个动作后筛什么：过滤GET `/connectors/C/runs`，先用Preview找本run_id，再Response搜timings_json里的`persisted_and_calculated_at_epoch_ms`等字段。
- 如何认定本次请求：同G/C/run_id/正式V；解析该行timings_json，勿把另一行的同名字段当本事件。
- 响应从哪层找、保存什么：`rows[k].timings_json`内`persisted_and_calculated_at_epoch_ms/record_latency_p50_ms/record_latency_p95_ms/latency_sample_count/acceptance_evidence_complete`，外层也有latency_p50_ms/latency_p95_ms。当前代码未把每条接收时刻和完整延迟数组逐条存出，**无法从这些汇总数还原每事件t0/t1/t2和最大值**；缺项必须记证据不足。

<a id="io04-n2"></a>
**IO04-N2 Network查找：计算确实触发及时间边界。**

- 在哪个动作后筛什么：自动计算按AC11 GET latest/jobs和task-history定位本版本/任务，保留timing与任务链。
- 如何认定本次请求：用survey_version_id→jobs.result_json的record_key→T，不只按同秒猜关联。
- 响应从哪层找、保存什么：task对应timing.scope/complete/started_at_epoch_ms/completed_at_epoch_ms为其实际定义的范围；不是数据库事务单独提交时间。若只得更长“持久化及计算完成”，单列范围，不能伪造两段≤2 s明细。

<a id="io04-2"></a>
### IO04-2　提取实际计时证据

**操作。** 从运行日志详情及脱敏响应获取逐记录计时、`持久化及计算完成时间戳`、版本和自动任务关联；记录字段代表的范围。日志只有批次P95时还需原始样本或明确样本分母，不据此假设每条都有完整证据。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO04-R1](#io04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/IO04-2_ui.png`；涉及Network的同一请求另存`IO04-2_headers.png`、`IO04-2_payload.png`、`IO04-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO04-N1](#io04-n1)、[IO04-N2](#io04-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io04-3"></a>
### IO04-3　逐记录计算入库和触发时延

**操作。** 对每条计算`入库秒=(t1−t0)/1000`、`触发秒=(t2−t0)/1000`，主指标取二者较大值。若系统给出包含实际计算完成的更长完整时间，单列其范围；计算完成时间不代替“已触发”状态证明。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO04-R2](#io04-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/IO04-3_ui.png`；涉及Network的同一请求另存`IO04-3_headers.png`、`IO04-3_payload.png`、`IO04-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io04-4"></a>
### IO04-4　核对计算确实触发

**操作。** 对照正式测点和任务清单检查“触发”确实存在，不只是写了消息文本。无t0/t1/t2的条目记计时缺失；负耗时先检查时钟，不改成0。

**页面/位置：** `/drilling/basic/catalog`；`/drilling/tasks/anticollision`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）；POST /api/algorithm/anti-collision/network-scan；GET /api/drilling/well-groups/{G}/automation/collision-profile；GET /api/drilling/well-groups/{G}/automation/latest

**本步结果：** [IO04-R1](#io04-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/IO04-4_ui.png`；涉及Network的同一请求另存`IO04-4_headers.png`、`IO04-4_payload.png`、`IO04-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO04-N1](#io04-n1)、[IO04-N2](#io04-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io04-5"></a>
### IO04-5　计算P95、最大值和缺失数

**操作。** 按接口排序有效样本，P95为第`CEILING(0.95×n,1)`个值，同时记录最大值、超2 s数、超5 s数和缺时点数。保留完整样本，再与页面统计核对。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO04-R2](#io04-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/IO04-5_ui.png`；涉及Network的同一请求另存`IO04-5_headers.png`、`IO04-5_payload.png`、`IO04-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="io04-r1"></a>
### IO04-R1　逐事件原始计时及任务关联

**对应操作：** [IO04-1](#io04-1)、[IO04-2](#io04-2)、[IO04-4](#io04-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/TCP_timing_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/TCP_tasks_page001.json`

**字段/画面说明：** 计时原字段及单位/范围；如persisted_and_calculated_at_epoch_ms、record_latency_p50_ms/p95、acceptance_evidence_complete均原样保留，不假设语义；任务响应为实际关联任务/入队时间

**取得方法：** 按③定位IO02同轮GET connectors/C/runs的timings_json；自动任务按版本→record_key→历史详情关联。当前仅有汇总计时的部分标记证据不足，不能当逐记录时点。协议名和页码按实际替换；没有逐记录计时输出记缺失，不据批次P95生成逐条样本。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/IO04-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO04-R1，对应操作IO04-1、IO04-2、IO04-4”。

<a id="io04-r2"></a>
### IO04-R2　入库/触发逐记录及统计表

**对应操作：** [IO04-3](#io04-3)、[IO04-5](#io04-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO04主表及IO04时序表

**字段/画面说明：** 协议/事件/MD、接入记录/版本/任务；t0接收、t1事务提交、t2触发或入队(UTC ms)、字段来源/计时范围/时钟偏差；入库秒、触发秒、主耗时=max两段、完整标记

**取得方法：** 从原JSON实际字段映射t0/t1/t2，WPS表格分别算(t1−t0)/1000、(t2−t0)/1000及MAX；时点缺失留空。原“持久化及计算完成”字段若不能区分提交与触发，单列更长范围，不擅自拆时点。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/IO04-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO04-R2，对应操作IO04-3、IO04-5”。

按协议汇总总事件数、有效计时数、缺时点数、最大主耗时、P95、超2 s/超5 s数；有效耗时升序后P95取第CEILING(0.95×n;1)项。报告中给出这些数值及缺失范围，源端发送UTC只引用IO02作传输参考，不替代t0。

## ⑤ 结果分析
- 按附件分别核对“到达至入库并触发≤2 s”与“P95≤5 s”。逐条主耗时≤2 s且P95≤5 s才同时满足；不能把≤2 s偷换为平均≤2 s。
- 缺时点、仅网络响应、只写库未触发、以发送时间混作到达或只给平均值均不能判本项通过。

# IO05 断线10秒重连与缺失时段补拉

## ① 测试数据

- 复用IO01已建连接器及同一increment26100.csv后续未用事件；每种接口安排3次故障，每次断30 s、源端按10 s继续提交3条。
- SQLite/SQLServer累计表和累计文件保留缺失时段；普通不保留历史的TCP/串口流不能宣称支持补拉。故障样本不计入无中断72 h运行窗口，在IO02正式运行前或之后执行。

## ② 测试环境

- Chromium连接器状态、日志、数据异常日志；源端管理员操作独立测试监听器/数据库/串口；系统UTC时间与录屏。
- 所有故障仅针对本次源，不停系统业务服务、不禁用整个电脑网络。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="io05-1"></a>
### IO05-1　登记故障前状态

**操作。** 记录正常CONNECTED/心跳、源游标、最后MD和时间字段配置。SQLite/SQLServer勾选“按时间字段补拉缺失时段”，源表保留全部行；先确认正常增量可用。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO05-R1](#io05-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-1_ui.png`；涉及Network的同一请求另存`IO05-1_headers.png`、`IO05-1_payload.png`、`IO05-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io05-n2"></a>
**IO05-N2 Network查找：补拉前后正式轨迹。**

- 在哪个动作后筛什么：故障前后下载及GET `/registry/versions/V`读取对应正式V。
- 如何认定本次请求：分别记录前V/后V、run_id、源端缺失event_id/MD；核对B无串井。
- 响应从哪层找、保存什么：stations完整MD/I/A及raw_json来源、runs backfill_count；3条缺失是否真正落库靠逐事件对账，不能凭cursor.backfill对象存在认定补拉成功。

<a id="io05-2"></a>
### IO05-2　注入TCP断链

**操作。** 在模拟器IO-WITS_TCP行点“断链一次”（POST /api/bits/io-wits-tcp/actions，action=disconnect）。保留源端事件时间、断链计数和接收端重连日志。默认断链1秒且TCP保持监听，恢复后保留游标；本测试是1秒主动断开连接，不声称断30秒或已有3条待补拉。源端暂停发点不算接收端数据库不可达。另一正常IO源继续运行。

**页面/位置：** `http://127.0.0.1:18800/acceptance`

**对应接口：** POST /api/bits/{bit_id}/actions（action见步骤）；GET /api/acceptance/presets；均在模拟器18800服务

**本步结果：** [IO05-R1](#io05-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-2_ui.png`；涉及Network的同一请求另存`IO05-2_headers.png`、`IO05-2_payload.png`、`IO05-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO05-N1](#io05-n1)、[IO05-N2](#io05-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io05-3"></a>
### IO05-3　核对各协议真实故障能力

**操作。** SOAP/XML的断链窗口由发布端返回503；ETP窗口拒绝会话，按实际日志记录。CSV/XLSX和SQLite的现有“断链一次”仅暂停发布或重连源端写连接，**不能证明接收端HTTP/数据库断链**。这三类真实故障、物理串口断线、SQL Server停服在本机预设未覆盖，主表逐项填未执行并截图能力限制，不要求操作者另外安装服务或改业务库权限。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO05-R1](#io05-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-3_ui.png`；涉及Network的同一请求另存`IO05-3_headers.png`、`IO05-3_payload.png`、`IO05-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO05-N1](#io05-n1)、[IO05-N2](#io05-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io05-4"></a>
### IO05-4　执行三轮并计算重连时长

**操作。** 每种接口做3次，记录从链路断开到重连成功，以及源恢复可达后到成功两种时长。自动重连若超过10 s按原指标登记不通过，不能只报告第二段来掩盖第一段。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO05-R1](#io05-r1)、[IO05-R3](#io05-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-4_ui.png`；涉及Network的同一请求另存`IO05-4_headers.png`、`IO05-4_payload.png`、`IO05-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO05-N1](#io05-n1)、[IO05-N2](#io05-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io05-5"></a>
### IO05-5　对账真实缺失与补拉

**操作。** 对本轮实际产生待补拉事件的源，核对缺失期间的真实条数最终均只写入一次、时间/MD正确、补拉计数与源账本一致；本机1秒TCP断链不构造30秒3条待补拉，无待补拉事件时本项未覆盖。普通无历史TCP/串口若未提供回放协议，补拉记不适用并说明协议能力，不判已实现补拉。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [IO05-R2](#io05-r2)、[IO05-R3](#io05-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-5_ui.png`；涉及Network的同一请求另存`IO05-5_headers.png`、`IO05-5_payload.png`、`IO05-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO05-N1](#io05-n1)、[IO05-N2](#io05-n2)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io05-6"></a>
### IO05-6　检查其他接口和异常日志

**操作。** 断线期间检查另一正常接口持续接入；连接器异常写入数据异常日志且有系统处理措施，恢复后状态与心跳继续，告警记录不混入连接器故障。

**页面/位置：** `/drilling/basic/realtime-data?tab=quality`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/quality?wellGroupId={G}；POST /api/drilling/centers/quality/resolve?wellGroupId={G}（确认已阅）；GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO05-R1](#io05-r1)、[IO05-R3](#io05-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-6_ui.png`；涉及Network的同一请求另存`IO05-6_headers.png`、`IO05-6_payload.png`、`IO05-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io05-n1"></a>
**IO05-N1 Network查找：断线/重连日志定位。**

- 在哪个动作后筛什么：故障前连续记录；轮询响应筛GET `/connectors/C`，持久记录筛GET `/connectors/C/runs`，质量页筛GET `/api/drilling/centers/quality`。
- 如何认定本次请求：状态详情C一致；质量行用connector_id=C、record_type=CONNECTOR与本轮时间匹配，不用防碰告警列表找连接器错误。
- 响应从哪层找、保存什么：详情status/last_error/last_heartbeat/cursor中的failures/nextAttemptAt/backfill（实际有才取）；运行rows.outcome/message/create_time/reconnect_count/backfill_count；质量行issue_detail/processing_action。浏览器轮询时间不是后台真实重连成功时间，缺精确系统时间要说明精度。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="io05-r1"></a>
### IO05-R1　故障源记录与重连原始证据

**对应操作：** [IO05-1](#io05-1)、[IO05-2](#io05-2)、[IO05-3](#io05-3)、[IO05-4](#io05-4)、[IO05-6](#io05-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_fault.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_runs.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_reconnect.mp4`

**字段/画面说明：** fault为源操作命令/对象、断开/恢复UTC ms、缺失事件ID/MD；runs为发现/尝试/连接成功及系统措施；视频含连接器状态与UTC时钟

**取得方法：** 源端停止/恢复实际链路时将操作终端输出和时间复制TXT；Network复制故障至恢复全部运行记录；录屏覆盖正常→故障→恢复后新点。每协议r1/r2/r3分别保存，协议用IO01实际名。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO05-R1，对应操作IO05-1、IO05-2、IO05-3、IO05-4、IO05-6”。

<a id="io05-r2"></a>
### IO05-R2　补拉前后正式数据

**对应操作：** [IO05-5](#io05-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_before.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_after.csv`

**字段/画面说明：** 同井眼故障前后MD/I/A、版本；只在支持历史回放时判补拉

**取得方法：** 故障前下载正式轨道，恢复且接入稳定后再次下载；对账源缺失区间3个事件，WPS表格按MD检查存在次数与值，TCP无历史能力时在表写不适用，不虚构补拉。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO05-R2，对应操作IO05-5”。

<a id="io05-r3"></a>
### IO05-R3　3轮重连/补拉对照表

**对应操作：** [IO05-4](#io05-4)、[IO05-5](#io05-5)、[IO05-6](#io05-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO05主表及IO05故障表

**字段/画面说明：** 每协议/轮次：断开对象、t断/t恢复/t发现/各重试/t连(UTC ms)、断开至连/恢复至连(s)、缺失ID、应补/实补数、重复/丢失数、其他接口新MD及时间

**取得方法：** 从TXT与系统JSON映射时间，统一时钟后算(t连−t断)/1000及(t连−t恢复)/1000；将恢复后首次正常点关联任务。主表汇总每协议3次最大重连秒、超10 s次数、缺失/重复数及其他接口中断数。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/IO05-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO05-R3，对应操作IO05-4、IO05-5、IO05-6”。

## ⑤ 结果分析
- 自动重连每次≤10 s，恢复后业务接入继续；源端支持历史读取时缺失时段完整补拉且不重复，分别判定。
- 手动启用代替重连、只恢复心跳而无数据、支持补拉却漏数、故障使其他接口中断均不通过。受源不可达限制的耗时仍如实列出，不伪称满足10 s。

# IO06 四类异常自动隔离与多源时间对齐

## ① 测试数据

- `test_data/stream/quality7.csv`为同一W000基线后的7次输入：正常2001、2002、2005；重复2002；乱序2001.5；缺方位2003；非法井斜181°的2004。预期3条正常、4条隔离，不能只检查乱序。
- 多源时间对齐复用同一合法增量子集，在两个本次独立接入井眼/源分别写同一事件的UTC时间与等价时区表达；偏差0、0.5、1、1.001 s分组。它是同一事件的时间表达变化，不另换轨迹数据。

## ② 测试环境

- IO01可控WITS TCP源、两个本次连接器、Chromium数据异常日志与正式轨道；WPS表格核对原始/归一时间。
- 源帧直接按异常字段发送，不能先通过会拒绝非法值的系统编码器，否则数据未到系统就丢失。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="io06-1"></a>
### IO06-1　确定异常用例的基准测深

**操作。** 为隔离用例使用IO01已建但尚未推进的接入井眼；若已有增量，复用同一异常序列的相对位置，令2000替换为该井眼当前MD，后续偏移+1、+2、+1.5、+3、+4、+5，记录基准，不重导旧基线。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [IO06-R1](#io06-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-1_ui.png`；涉及Network的同一请求另存`IO06-1_headers.png`、`IO06-1_payload.png`、`IO06-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io06-n3"></a>
**IO06-N3 Network查找：多源归一时间。**

- 在哪个动作后筛什么：筛GET `/connectors/C/runs`，分别定位A/B两个连接器运行记录；正式时间若保留在轨迹则再GET `/registry/versions/V`。
- 如何认定本次请求：用同源事件ID或MD关联；不能把run.create_time或HTTP startedDateTime当来源observed_at。
- 响应从哪层找、保存什么：timings_json.timestamp_alignment_samples是有效对齐样本数（整数），不是逐条时间列表；外层source_time_skew_ms为汇总偏差；stations[].raw_json内实际observed_at/timestamp。若未返回逐事件归一UTC，time_normalized.json保存含现有字段的原响应并标缺字段，不从汇总偏差倒造四组逐条归一结果。

<a id="io06-2"></a>
### IO06-2　在程序内发送七条异常序列

**操作。** 无需运行额外TCP源脚本。在模拟器“2 异常与断链”把“目标井眼当前末测深”填为IO06-1查得的值，点“建立七条异常序列”。默认2000适用于尚未推进的基线井眼；页面显示独立端点 `tcp://127.0.0.1:19077`、七条序列及预期分类。在系统新增本轮异常连接器，WITS TCP/Level 0、该端点、同一目标井眼、m/deg、真北、乱序窗口0、轮询1秒、超时5秒、每次500条，凭据留空，先停用保存。回模拟器点“启动并暂停”，系统启用后回模拟器点“继续”，等待游标7，再点停止。源按顺序每2秒发布：正常+1、正常+2、重复+2、乱序+1.5、缺井斜+3、非法井斜999°的+4、正常+5。选择左侧异常源后在“3 下载与对账”下载源原件、已发CSV及JSONL，JSONL的raw_frame为实际发送原帧；不再手写源程序。

**页面/位置：** 模拟器→2 异常与断链；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** POST /api/acceptance/quality（base_md=当前末测深）；POST /api/bits/io-quality/actions（start_paused/resume/stop）；POST /api/drilling/centers/connectors?wellGroupId={G}；POST /api/drilling/centers/connectors/state?wellGroupId={G}；GET /api/acceptance/source/io-quality；GET /api/acceptance/ledger/io-quality及?format=csv

**本步结果：** [IO06-R1](#io06-r1)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-2_ui.png`；涉及Network的同一请求另存`IO06-2_headers.png`、`IO06-2_payload.png`、`IO06-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO06-N1](#io06-n1)、[IO06-N2](#io06-n2)、[IO06-N3](#io06-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io06-3"></a>
### IO06-3　核对四类自动隔离记录

**操作。** 打开“实时数据接入→数据异常日志”，筛选本次连接器与井眼，分别查看重复、乱序、缺项、非法值记录。核对异常内容、井眼层级、类型、具体内容、系统处理措施、状态和时间；原始值及隔离标注应可查。

**页面/位置：** `/drilling/basic/realtime-data?tab=quality`

**对应接口：** GET /api/drilling/centers/quality?wellGroupId={G}；POST /api/drilling/centers/quality/resolve?wellGroupId={G}（确认已阅）

**本步结果：** [IO06-R2](#io06-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-3_ui.png`；涉及Network的同一请求另存`IO06-3_headers.png`、`IO06-3_payload.png`、`IO06-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io06-n1"></a>
**IO06-N1 Network查找：四类异常到底在哪条响应。**

- 在哪个动作后筛什么：打开数据异常日志先点页面查询，过滤`method:GET /api/drilling/centers/quality`；在Preview根rows中按connector_id、wellbore_id、md及created_at选行。
- 如何认定本次请求：页面可按工程/井/时间筛；后台列表并无独立GET /quality/issueId详情路由。点“详情”只是显示已有row，不一定发请求；没有新Network行属正常。
- 响应从哪层找、保存什么：rows[k].record_key/record_id/record_type/data_issue_type/issue_type/md/wellbore_path/issue_detail/processing_action/status/survey_version_id/connector_id。四类data_issue_type依次DUPLICATE/OUT_OF_ORDER/MISSING/INVALID；保存整页原响应为四类指定JSON，在索引写对应record_id和rows下标，不伪造单条详情接口。

<a id="io06-n2"></a>
**IO06-N2 Network查找：已阅与隔离前后。**

- 在哪个动作后筛什么：点已阅时筛POST `/api/drilling/centers/quality/resolve`，体ids为异常record_key，status=ACKNOWLEDGED；之后回GET quality。
- 如何认定本次请求：匹配同record_id，刷新后再次比对status和processing_action；此操作不释放异常。
- 响应从哪层找、保存什么：resolve根code/count，GET行status=ACKNOWLEDGED；原帧来自quality_source.jsonl，当前列表不返回raw_json或统一isolated布尔字段，隔离须结合ISOLATED状态/系统措施和正式轨迹缺失验证，不能假称响应带有这些字段。

<a id="io06-4"></a>
### IO06-4　核对正式轨迹及正常恢复

**操作。** 下载正式轨道，在本轮范围只应有3个合法新增点，4条异常不得进入轨迹、预测或防碰正式输入。发送最后正常点2005后检查接入和计算继续，不能因一条非法数据中断。

**页面/位置：** `/drilling/basic/catalog`

**对应接口：** GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）

**本步结果：** [IO06-R3](#io06-r3)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-4_ui.png`；涉及Network的同一请求另存`IO06-4_headers.png`、`IO06-4_payload.png`、`IO06-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO06-N1](#io06-n1)、[IO06-N2](#io06-n2)、[IO06-N3](#io06-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io06-5"></a>
### IO06-5　核对已阅不释放隔离数据

**操作。** 点击异常“确认已阅”并刷新，核对阅读状态更新但原始值、隔离原因和系统措施不变；操作不得要求人工填写系统处理措施，也不得把确认等同于释放异常入正式轨迹。再查告警记录，四条数据异常不应成为防碰告警。

**页面/位置：** `/drilling/basic/realtime-data?tab=quality`

**对应接口：** GET /api/drilling/centers/quality?wellGroupId={G}；POST /api/drilling/centers/quality/resolve?wellGroupId={G}（确认已阅）

**本步结果：** [IO06-R2](#io06-r2)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-5_ui.png`；涉及Network的同一请求另存`IO06-5_headers.png`、`IO06-5_payload.png`、`IO06-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO06-N1](#io06-n1)、[IO06-N2](#io06-n2)、[IO06-N3](#io06-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io06-6"></a>
### IO06-6　建立两源时间边界样本

**操作。** 时间对齐使用模拟器网页“建立时间对齐样本”按钮（POST `http://127.0.0.1:18800/api/acceptance/alignment`，空JSON体），不需要手工写SQL。页面“最新操作响应”给出两源地址及四行数据：`sqlite:///Users/ermoon/study/bupt/项目/模拟钻头/.local-runtime/published/io-alignment-a.sqlite`、同目录`io-alignment-b.sqlite`。A源UTC、B源+08:00；event_id依次ALIGN-1～4，MD2001～2004，井斜60、方位3，时间差0/500/1000/1001毫秒。按钮重复点会拒绝覆盖，沿用本轮原件。按IO01第2步另建“接入-对齐A、接入-对齐B”，各导入MD0基线；各新增SQLite连接器，地址分别为上述两源，表survey，字段md/inclination/azimuth，时间timestamp，真北、m/deg、轮询1秒、补拉勾选。需IO01第5步同一SQLite授权目录。两个连接器启用后保存运行日志和正式版本，核对归一UTC及处理动作；未提供逐事件归一字段时按定位表记录证据不足，不用HTTP时间代替。

**页面/位置：** `http://127.0.0.1:18800/acceptance`；`/drilling/basic/catalog`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** POST http://127.0.0.1:18800/api/acceptance/alignment；POST /api/drilling/centers/connectors?wellGroupId={G}； GET /api/drilling/well-groups/{G}/registry/wellbores/{B}/versions；GET /api/drilling/well-groups/{G}/registry/versions/{V}；GET /api/drilling/well-groups/{G}/registry/versions/{V}/source-export?format=CSV&schema=CANONICAL（完整接收轨迹下载）；GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO06-R4](#io06-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-6_ui.png`；涉及Network的同一请求另存`IO06-6_headers.png`、`IO06-6_payload.png`、`IO06-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO06-N1](#io06-n1)、[IO06-N2](#io06-n2)、[IO06-N3](#io06-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io06-7"></a>
### IO06-7　逐事件复核时间对齐

**操作。** 在WPS表格按同一event_id或已记录MD关联，计算`ABS(归一UTC_A−归一UTC_B)`。等价时区应归一至相同瞬间；1.001 s为超界样本，应被检测/标注而非显示对齐达标。源没有时间字段的协议单列，不用接收时间代替源时间证明对齐。

**页面/位置：** `WPS表格/文字（本地文件）`

**对应接口：** 无业务HTTP请求；本地核对、计算、截图与保存

**本步结果：** [IO06-R4](#io06-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-7_ui.png`；涉及Network的同一请求另存`IO06-7_headers.png`、`IO06-7_payload.png`、`IO06-7_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="io06-r1"></a>
### IO06-R1　源端原帧日志

**对应操作：** [IO06-1](#io06-1)、[IO06-2](#io06-2)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/quality_source.jsonl`

**字段/画面说明：** run_id、event_id、sequence、source_delivered_epoch_ms、published、invalid_kind及raw_frame；七条实际发送原帧，不是人工补造

**取得方法：** 按IO06-2选择io-quality并下载本轮JSONL，保存为quality_source.jsonl；下载已发CSV供WPS对账。未发送时不生成账本。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO06-R1，对应操作IO06-1、IO06-2”。

<a id="io06-r2"></a>
### IO06-R2　四类隔离及已阅原始证据

**对应操作：** [IO06-3](#io06-3)、[IO06-5](#io06-5)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/duplicate.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/out_of_order.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/missing_field.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/invalid_value.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/before_read.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/after_read.png`

**字段/画面说明：** JSON为原始值、异常类型、井眼层级、隔离标记、系统措施、状态/时间；PNG为确认前后阅读状态

**取得方法：** 按③筛GET centers/quality，在rows内匹配connector_id/record_id后保存整页原响应；详情只展示本地行，不会发单条详情请求；确认前后及刷新后截图（刷新图加_after_refresh）。异常只有列表无原值/措施时如实记录缺字段。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO06-R2，对应操作IO06-3、IO06-5”。

<a id="io06-r3"></a>
### IO06-R3　正式轨道及隔离对账表

**对应操作：** [IO06-4](#io06-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/formal_after_quality.csv`；`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`的IO06主表及IO06隔离表

**字段/画面说明：** 7行记录：源序号/字段、预期/实际分类、隔离ID/标记/措施、正式出现次数、后续计算任务、确认前后状态

**取得方法：** 井眼下载正式轨道，按本轮7个MD及来源与源日志对账；重复事件以基线已有记录和来源ID区分，不能要求原合法2002消失。汇总3条合法新增、4条隔离、异常误入正式数、后续正常计算是否继续。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO06-R3，对应操作IO06-4”。

<a id="io06-r4"></a>
### IO06-R4　多源时间原始响应与对齐表

**对应操作：** [IO06-6](#io06-6)、[IO06-7](#io06-7)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/time_source_A.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/time_source_B.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/time_normalized.json`；工作簿IO06时间表

**字段/画面说明：** 每同一事件：A/B原始时间及时区、归一UTC ms、系统时间偏差/措施、独立偏差(s)、预期边界、实际标注；0/0.5/1/1.001 s分组

**取得方法：** 在实际源端查询/日志复制两源查询文本、返回时间及其时区到TXT，系统详情Network取归一结果JSON；将毫秒epoch填WPS表格算ABS(A−B)/1000，与系统标注逐行比。仅有接收时间无法取得源时间时填证据不足，报告列错归一/漏标超界数。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/IO06-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO06-R4，对应操作IO06-6、IO06-7”。

## ⑤ 结果分析
- 4类全部自动标记并隔离、正式仅3条正常新增、后续接入/计算不中断、处理措施由系统生成且可追溯才通过容错项。
- 正常多源归一偏差≤1 s；1 s边界允许，1.001 s超界须如实识别。缺源时间、静默丢弃异常、人工填措施或已阅后异常进入正式轨迹均不通过。

# IO07 口令加密、运行日志和90天留存

## ① 测试数据

- 复用IO01专用SQLServer或WITSML连接器，使用独立测试账号口令，不把真实设备凭据写入验收表。日志复用IO02长测及IO05/IO06的成功、失败、重连、补拉、4类隔离记录。
- 至少125条本次运行记录用于100条分页。90天留存使用已有实际日期范围；历史不足时在独立空验收库以同一连接器产生89/90/91天边界记录，不能回填正式日志或把临时表规则检查当实际运行90天。

## ② 测试环境

- Chromium：保存凭据、列表/详情/日志/导出；MySQL Community客户端：只读查询本次连接器密文特征与日志日期。
- 验收库管理员：在独立副本安排日期边界与清理作业，记录固定UTC时钟及生效策略。不得更改用户电脑全局时钟或正式库日期。


## ③ 实操方法

按下面编号顺序执行。每一步把操作、页面接口、取证和结果编号放在一起；G/B/V等业务编号按AC01的N4取得。接口表述不含开发代理前缀/dev-api。

<a id="io07-1"></a>
### IO07-1　验证错误和正确凭据

**操作。** 使用模拟器自带的需要鉴权的XML源：`http://127.0.0.1:18800/credential/trajectory.xml`，测试凭据固定为`Bearer IO07-20261211`（含空格），只用于本地验收。在W000下新建“接入-凭据”正钻井眼，导入W000_initial.csv。新增WITSML 1.4.1连接器，协议HTTP/XML（轮询），URL为上述地址，轨迹W000-TRACK，真北、m/deg、轮询1秒、每次500条、超时5秒、乱序0。先填错误测试凭据`Bearer IO07-wrong`保存启用，运行日志应出现401；停用后修改为正确测试凭据保存，再启用，应实际接入2001点。详情只显示已配置，回读不得有明文或完整密文。保存POST含本地测试口令，不放进报告原件；归档去凭据回读及401→成功的运行日志。此源检查真实Authorization，不能用不鉴权的普通SOAP源“连得通”代替口令已正确使用。

**页面/位置：** `/drilling/basic/catalog`；`/drilling/basic/realtime-data?tab=connectors`

**对应接口：** 源端GET http://127.0.0.1:18800/credential/trajectory.xml（后台发出，不在业务浏览器Network出现）； POST /api/drilling/centers/connectors?wellGroupId={G}（新增/修改）；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}；POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable

**本步结果：** [IO07-R1](#io07-r1)、[IO07-R4](#io07-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-1_ui.png`；涉及Network的同一请求另存`IO07-1_headers.png`、`IO07-1_payload.png`、`IO07-1_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io07-n1"></a>
**IO07-N1 Network查找：凭据脱敏与连接可用。**

- 在哪个动作后筛什么：保存后只抓GET `/connectors/C`与GET connectors列表回读，读取过程筛GET `/connectors/C/runs`。
- 如何认定本次请求：URL G/C匹配。保存POST可能含测试明文，不能把该提交HAR当安全交付原件；只保存去凭据回读副本。
- 响应从哪层找、保存什么：详情credentialConfigured、列表credential_configured，以及outcome/status；回读不得有credential_ref明/密文。是否数据库密文由本章只读SQL证明，Network不提供库内加密证明。

<a id="io07-n2"></a>
**IO07-N2 Network查找：全量分页与源事件追溯。**

- 在哪个动作后筛什么：GET `/connectors/C/runs?pageNum=1&pageSize=100`再pageNum=2及后续；正式版本GET `/registry/versions/V`，任务按AC11链定位。
- 如何认定本次请求：每页G/C相同，按run_id去重并对应源事件/版本；详情自带runs只有最近100条，不能用于125条分页验收。
- 响应从哪层找、保存什么：rows/total及run_id/create_time/计数/survey_version_id/timings_json；源键若未保留则追溯缺环，不能靠计数相等补关联。

<a id="io07-2"></a>
### IO07-2　只读核对口令加密存储

**操作。** 在MySQL客户端用授权只读账号，仅查本次connector_id：

   ```sql
   SELECT connector_id,
          credential_ref LIKE 'enc:v1:%' AS encrypted_prefix,
          CHAR_LENGTH(credential_ref) AS stored_length
   FROM drilling_realtime_connector
   WHERE connector_id = 本次已登记的数值ID;
   ```

   执行前把最后的中文占位替换为IO01记录的实际数值。只把是否密文前缀和长度写入表，不导出完整字段、密钥或连接串。相同测试口令保存两次，由管理员在库内比较密文是否不同，只回报布尔结果。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [IO07-R1](#io07-r1)、[IO07-R4](#io07-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-2_ui.png`；涉及Network的同一请求另存`IO07-2_headers.png`、`IO07-2_payload.png`、`IO07-2_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io07-3"></a>
### IO07-3　检查回读与导出不泄露口令

**操作。** 检查本次列表、详情、导出报表与日志，搜索测试口令不得出现。对于直接录入口令与环境变量引用分别登记，不能用“只存变量名”证明直接录入口令加密。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO07-R1](#io07-r1)、[IO07-R4](#io07-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-3_ui.png`；涉及Network的同一请求另存`IO07-3_headers.png`、`IO07-3_payload.png`、`IO07-3_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO07-N1](#io07-n1)、[IO07-N2](#io07-n2)、[IO07-N3](#io07-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io07-4"></a>
### IO07-4　核对分页日志与追溯链

**操作。** 从连接器详情运行日志将每页调100条，读第1、2页至全部；对本次至少125条记录核对总数、首末时间、连接器/井眼、源事件、接收/解析/隔离/补拉计数、版本与计算任务。源账本随机选成功和失败各5条，逐条反查完整链。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}

**本步结果：** [IO07-R2](#io07-r2)、[IO07-R4](#io07-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-4_ui.png`；涉及Network的同一请求另存`IO07-4_headers.png`、`IO07-4_payload.png`、`IO07-4_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO07-N1](#io07-n1)、[IO07-N2](#io07-n2)、[IO07-N3](#io07-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

<a id="io07-5"></a>
### IO07-5　核对90天留存配置

**操作。** 到系统运行配置检查日志留存天数及回读值；若前端缺入口，登记配置管理缺失，由管理员提供实际生效策略。低于90天的配置应拒绝或按最低90天生效，不能悄悄接受短保留。

**页面/位置：** `/drilling/basic/config`

**对应接口：** GET /api/drilling/runtime-config；PUT /api/drilling/runtime-config；GET /api/drilling/runtime-config（回读）

**本步结果：** [IO07-R3](#io07-r3)、[IO07-R4](#io07-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-5_ui.png`；涉及Network的同一请求另存`IO07-5_headers.png`、`IO07-5_payload.png`、`IO07-5_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io07-n3"></a>
**IO07-N3 Network查找：留存配置/清理证据。**

- 在哪个动作后筛什么：系统运行配置筛GET `/api/drilling/runtime-config`，查schema标签和相同key的values；普通设置页若实际请求 `/system/config/list`则保留该GET。
- 如何认定本次请求：只把明确作用于运行日志的参数当日志留存；drilling.maintenance.retentionDays仅清临时导出文件，不能冒充日志90天策略。
- 响应从哪层找、保存什么：runs rows[].retention_until/create_time仅为每条记录字段，不证明清理作业已经执行。当前无可确认的浏览器“执行日志清理并输出结果”接口；retention_job.txt及前后查询由管理员实际作业提供，无则未执行，不杜撰URL/响应字段。

<a id="io07-6"></a>
### IO07-6　验证留存边界和清理作业

**操作。** 有真实90天记录时，只读查询本次工程最早时间、89/90/91天分组及清理前后记录；无历史时使用独立验收库副本、固定UTC基准t0，建立本次边界记录，然后启动与正式相同的日志清理作业。分别以配置90和配置1运行独立副本，记录有效天数及哪些记录保留。清理谓词须严格“创建时间<t0−有效天数”，精确90天应保留。管理员提供作业名、配置、时钟、记录ID、清理前后查询；没有实际同一清理作业证据则本项未执行，不以自编DELETE替代系统功能。

**页面/位置：** `本机终端/文件管理器`

**对应接口：** 无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [IO07-R3](#io07-r3)、[IO07-R4](#io07-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-6_ui.png`；涉及Network的同一请求另存`IO07-6_headers.png`、`IO07-6_payload.png`、`IO07-6_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

<a id="io07-7"></a>
### IO07-7　核对工程权限并结束本轮

**操作。** 查工程范围限制：以只授权本测试井组的账号查看连接器日志，不应返回其他工程。此处不修改现有用户授权，使用验收专用账号。结束后停用源和连接器，按AC01本次ID清单物理清理测试凭据、日志与副本，保留脱敏证据。

**页面/位置：** `/drilling/basic/realtime-data?tab=connectors`；`本机终端/文件管理器`

**对应接口：** GET /api/drilling/centers/connectors/{C}/runs?wellGroupId={G}&pageNum={页码}&pageSize=100；GET /api/drilling/centers/connectors/{C}?wellGroupId={G}；POST /api/drilling/centers/connectors/state?wellGroupId={G}，Payload ids=[C]及action=enable/disable；无业务HTTP请求；运行本步给出的本地命令或保存文件

**本步结果：** [IO07-R4](#io07-r4)。先保存本步原始响应/文件，再填写对应结果；结果卡片给出完整路径、字段和取得方法。

**本步截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-7_ui.png`；涉及Network的同一请求另存`IO07-7_headers.png`、`IO07-7_payload.png`、`IO07-7_response.png`，置于同目录；无HTTP请求时只保留文件或WPS实际画面。

**Network查找：** [IO07-N1](#io07-n1)、[IO07-N2](#io07-n2)、[IO07-N3](#io07-n3)；先按本步接口筛选，再按对应查找项核对ID和字段，不能拿另一操作响应代替。

## ④ 结果展示

每张结果卡片直接列出对应的上文操作编号。可编辑表格与实际截图同时进入WPS报告；原始文件作为附件保留。

**本章可插入DOCX的证据。** 本章表格在WPS表格填写后，选中本章主表和关键明细，调整列宽至不截断ID/数值，用系统区域截图保存为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/summary.png`；多屏按summary_02.png递增，截图须含工作表名、列头、用例ID与实测值。不是把表格重新画成图片。

<a id="io07-r1"></a>
### IO07-R1　密文特征只读查询及脱敏响应

**对应操作：** [IO07-1](#io07-1)、[IO07-2](#io07-2)、[IO07-3](#io07-3)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/credential_check.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/connector_redacted.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/credential_connection.png`

**字段/画面说明：** TXT仅connector_id、encrypted_prefix(1/0)、stored_length、两次密文是否不同(布尔)及查询时间；JSON为页面配置回读的脱敏副本；PNG为实际连接成功

**取得方法：** 第2步在授权MySQL客户端执行限定ID查询，复制SQL及这3列返回至TXT；管理员比较两次密文只回报布尔。Network回读去凭据后另存JSON，实际连接成功截图。不得保存完整密文/口令/连接串/密钥。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-R1_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO07-R1，对应操作IO07-1、IO07-2、IO07-3”。

<a id="io07-r2"></a>
### IO07-R2　125条以上分页日志及追溯链

**对应操作：** [IO07-4](#io07-4)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/runs_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/runs_page002.json`；工作簿IO07追溯表

**字段/画面说明：** JSON含真实页码/总数/记录；追溯表每源事件一行：源账本行、日志ID、连接器/井眼、计数、正式版本、计算任务/终态；成功/失败各5条

**取得方法：** 详情每页100条，Network复制第1、第2页，超过200继续递增；WPS表格合并并去重日志ID核对总数，随机源事件逐一反查填链，缺环留空登记。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-R2_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO07-R2，对应操作IO07-4”。

<a id="io07-r3"></a>
### IO07-R3　90天策略/清理作业原件

**对应操作：** [IO07-5](#io07-5)、[IO07-6](#io07-6)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_policy.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_before.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_job.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_after.txt`

**字段/画面说明：** policy为配置值/有效天数；before/after为限定本轮记录ID、created_time、距固定t0天数、是否存在；job为实际系统作业名/版本、执行时钟、起止/状态/删除数

**取得方法：** 配置保存并刷新后复制回读；验收库管理员按③节在独立副本运行同一清理作业，交付前后查询文本/返回及作业真实日志。配置90与1分两轮时文件名前加days90_、days1_。无实际作业输出则未执行，不能自编DELETE。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-R3_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO07-R3，对应操作IO07-5、IO07-6”。

<a id="io07-r4"></a>
### IO07-R4　加密、日志及留存核对表

**对应操作：** [IO07-1](#io07-1)、[IO07-2](#io07-2)、[IO07-3](#io07-3)、[IO07-4](#io07-4)、[IO07-5](#io07-5)、[IO07-6](#io07-6)、[IO07-7](#io07-7)。

**结果文件：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO07主表及IO07留存表

**字段/画面说明：** 凭据方式、特征/可用/泄露检查；分页总数/链完整数/越权数；每轮t0 UTC、配置/有效天数、89/精确90/91天记录ID、前后存在(1/0)、观察时长/副本模拟标记

**取得方法：** 从上面原件填表；主表给泄露命中数、追溯缺环数、边界保留不一致数及实际观察天数。实际保存90天与日期边界策略试验分别判定；未具备记录不写90天通过。

**同时保存的截图：** `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/IO07-R4_table.png`（有表格时，在WPS实际打开并截图）；另附对应操作编号的页面/Network/文件画面。按AC01中的WPS方法插入报告，图下注明“IO07-R4，对应操作IO07-1、IO07-2、IO07-3、IO07-4、IO07-5、IO07-6、IO07-7”。

## ⑤ 结果分析
- 直接口令加密存储且可用于连接、页面与日志不泄露、运行记录完整可追溯才通过对应安全项；掩码或enc前缀单独不能证明整个加密链路。
- 生效保留≥90天，精确89/90天保留、91天按策略清理，低配置不低于90天。日期副本只能证明留存/清理策略，实际连续保存90天须有真实日期记录，两者分别判定。
- 缺分页、源事件无法关联、跨工程可见、保留配置缺失或只用短测外推90天均不能判全部安全与日志要求通过。
