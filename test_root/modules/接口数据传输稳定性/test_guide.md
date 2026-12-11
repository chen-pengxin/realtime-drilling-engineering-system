# IO01 接口配置、真实接入与收发核对

## ① 测试数据

- 统一基线`test_data/network/W000.csv`，2001点、MD0～2000 m、井斜0～60°、网格方位359°跨0°至3°；`W000_initial.csv`仅含相同数据的MD0，用于接收端起点。
- 同源文件`test_data/exchange/W000.wits`、`W000.lis`、`W000_witsml141.xml`、`W000_witsml20.xml`分别为WITS Level 0、Level 1与两种WITSML；TXT/MWD与Excel批量解析已在AC01核对，不再重导到主井。
- 连续增量统一用`test_data/stream/increment26100.csv`，26100行、MD2001～28100 m、井斜60°、方位3°；四类异常用`quality7.csv`，各章节按范围引用，不另换一组测点。
- 各协议使用W000下的独立“接入-协议名”井眼隔离来源，全部属于同一测试工程、同一测点基线。主井眼留给AC11自动防碰；不能把多个源同时写入同一井眼后将去重当丢数。

## ② 测试环境

- `realtime-drilling-engineering-system`验收实例、Chromium可见页面与Network：正式配置连接器、读取、查看版本及日志。
- Python 3及标准库：建立本机TCP、HTTP文件源、SQLite和源账本；所有发送时刻取执行当前UTC，静态协议文件中的日期不作为实时到达时间。Excel连续源使用免费openpyxl；物理串口发送使用免费pyserial。它们只生成/发送源数据，不调用系统内部解析、计算或测试函数。
- LibreOffice Community Calc：CSV转Excel、字段对账；SQLite标准库：独立工作源。SQLite工作源目录须在独立验收实例允许的`DRILLING_SQLITE_ROOT`范围内，固定为本项目`test_root/test_data/results/IO/`；目录不获准时记环境未具备，不放宽正式实例访问权限。
- SQL Server Developer/Express测试实例、Microsoft免费ODBC Driver及pyodbc：数据库直连；使用专用测试库和测试账号。物理串口需两端设备或USB串口环回，9600 baud、8N1、无流控；伪串口不替代物理证据。

## ③ 实操方法

**IO01 Network定位表。** 执行本章页面动作前，先按[共用实操N1～N12](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)打开Network并准备相应过滤词。G/B/V/S/E/C/T/P等均替换为本轮实际ID；表中字段路径按原始响应读取，缺失项如实记录。④所列JSON/HAR的取得方式以下表为准。

| 要找的业务结果 | 在哪个动作后、输入什么过滤词 | 怎样确定是本次请求 | 响应从哪层找、保存什么 |
| --- | --- | --- | --- |
| 创建连接器与配置回读 | 新增保存前清空，筛`method:POST /api/drilling/centers/connectors`且选路径结尾connectors，不选state/poll；详情改`method:GET /connectors/C`。 | 创建Payload name/type/config.wellboreId、实际endpoint与协议匹配；创建响应id即C。详情URL查询wellGroupId=G，排除/runs及/files。 | 创建根code/id；详情根connector_id/connector_type/status/config/cursor/credentialConfigured；详情runs仅最近100条，不能当全量。请求体可能带测试凭据，先脱敏再归档。 |
| 接收/解析/隔离/正式版本分页 | 点详情打开运行日志，过滤`method:GET /connectors/C/runs`；当前TCP等实际C分别替换，不输入C字母。 | Headers URL G/C与Payload pageNum/pageSize相符，逐页留存，查看本轮create_time/run_id范围。自动接入是后台工作，浏览器不会逐帧出现TCP/SQLite请求。 | 根rows[k]按run_id定位，读received_count/parsed_count/duplicate_count/isolated_count/record_count/acknowledged_count/survey_version_id/outcome/message/timings_json；正式V再GET `/registry/versions/V`的stations。根total为运行记录数，不是测点数。 |
| 手动读取与源端区分 | 仅③节确实点“读取”才出现POST `/connectors/poll`，体ids包含C；启停为POST `/connectors/state`，体action/ids。 | 不能为补日志反复点poll导致额外读取；源发送日志独立取得。 | poll响应results[k].id/outcome/count/timings，与runs持久记录按C和时间关联。源端真正报文/ACK不在该浏览器HAR中，按源账本与正式数据对账。 |

1. 先完成AC01一次并沿用工程。若只执行接口模块，在同一工程建立W000及其基线即可，50邻井在需要防碰时再用已给井网建档。进入“基础功能→实时数据接入”，应只有“连接器配置”“数据异常日志”两个页签。
2. 在W000下为TCP、串口、WITSML141、WITSML20、CSV、Excel、SQLite、SQLServer分别新建一个独立接入井眼，状态正钻；各用W000_initial.csv导入一次MD0，来源单位m/deg、网格北、收敛角0、井口0/0/0、MSL。基线相同，井眼隔离仅用于分开统计协议，不在各章重建。
3. 在项目根目录建立独立源端工具环境，不安装到算法服务环境；以下为执行指南时的准备命令：

   ```bash
   python3 -m venv test_root/test_data/results/IO/source-venv
   test_root/test_data/results/IO/source-venv/bin/python -m pip install psutil openpyxl pyserial pyodbc
   ```

   连接器“新增”统一填：名称`本次工程-协议`、所属井W000、接入井眼对应协议、轮询间隔1 s、读取超时5 s、每次读取500条、乱序窗口0 m、单位m/deg、方位网格北。保存为停用，记录连接器ID、井眼ID和参数回读；先建源，再启用。
4. TCP基线源在项目根目录新终端运行以下命令，监听127.0.0.1:19070。脚本等待本次连接器后按每点0.02 s发送2001点，记录发送及时间，不解释为业务确认：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   test_root/test_data/results/IO/source-venv/bin/python - <<'PY'
   import csv,json,socket,time
   from pathlib import Path
   root=Path('test_root/test_data');out=root/'results/IO/IO01';out.mkdir(parents=True,exist_ok=True)
   rows=list(csv.DictReader((root/'network/W000.csv').open(encoding='utf-8-sig')))
   with socket.socket() as server,(out/'tcp_baseline.jsonl').open('x') as log:
       server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
       server.bind(('127.0.0.1',19070));server.listen(1);print('等待连接 19070',flush=True)
       conn,_=server.accept()
       with conn:
           for seq,r in enumerate(rows):
               frame=('&&\r\n0708'+r['md']+'\r\n0713'+r['inclination']+'\r\n0715'+r['azimuth']+'\r\n!!\r\n').encode('ascii')
               t=time.time_ns()//1000000;conn.sendall(frame)
               log.write(json.dumps(dict(sequence=seq,md=r['md'],send_epoch_ms=t,bytes=len(frame)))+'\n');log.flush();time.sleep(.02)
   PY
   ```

   页面类型WITS TCP，地址`tcp://127.0.0.1:19070`，项码0708/0713/0715、网格北。启用后看持续心跳及正式测点。MD0已有，2001帧应有1重复、2000新增，终态仍2001点；源端结束导致连接关闭应如实有连接状态记录。
5. 串口基线：连接两端物理设备，记录发送/接收设备路径，在发送端设置环境变量`TEST_SERIAL_PORT`为其实际路径后运行：

   ```bash
   test_root/test_data/results/IO/source-venv/bin/python - <<'PY'
   import os,serial,struct,time
   from datetime import datetime,timezone
   from pathlib import Path
   data=bytearray(Path('test_root/test_data/exchange/W000.lis').read_bytes());cursor=0;now=datetime.now(timezone.utc)
   while cursor<len(data):
       size,flags=struct.unpack_from('>HH',data,cursor)
       struct.pack_into('>ii',data,cursor+30,int(now.strftime('%y%m%d')),int(now.strftime('%H%M%S')))
       cursor+=size
   with serial.Serial(os.environ['TEST_SERIAL_PORT'],9600,bytesize=8,parity='N',stopbits=1,timeout=1) as port:
       for i in range(0,len(data),128):port.write(data[i:i+128]);port.flush();time.sleep(.02)
   print('源端已发送字节数',len(data),'不代表系统已入库')
   PY
   ```

   页面选串口、接收设备实际路径、9600、WITS Level 1、m/deg、网格北；先启用再发送。核对2001点及float32量化差，记录实际硬件与分包。无物理设备时登记未执行，不运行伪串口后填物理通过。
6. CSV/Excel批量文件：AC01的同一W000.xlsx与W000.csv已完成导入，在本章引用其文件ID和正式版本，不再导入。持续文件接入另建源：复制W000.csv到`test_data/results/IO/live/CSV/survey.csv`；用Calc将该CSV另存`live/EXCEL/survey.xlsx`，工作表survey。将两份WITSML复制到同目录下`live/`，保持原文件名。运行：

   ```bash
   test_root/test_data/results/IO/source-venv/bin/python -m http.server 19071 --bind 127.0.0.1 --directory test_root/test_data/results/IO/live
   ```

   CSV/Excel分别选HTTP(S)文件列表，URL填`http://127.0.0.1:19071/CSV/survey.csv`、`http://127.0.0.1:19071/EXCEL/survey.xlsx`，Excel工作表survey；启用对应接入井眼，确认各2001点。稳定源文件连续两次读取应无重复新增。
7. WITSML分别新增类型1.4.1与2.0，连接协议选HTTP/XML（轮询），地址对应第6步两份XML的实际URL；1.4.1井/井眼/轨迹标识为W000、W000-MAIN、W000-TRACK，2.0对象UUID为`00000000-0000-4000-8000-000000000001`。源声明网格北，保存并启用，检查2001点。若验收现场使用SOAP/ETP，选择实际Store/ETP协议，填源服务提供的endpoint、UID/URI和测试凭据，再执行同样对账；XML轮询结果不能登记为SOAP/ETP通过。
8. SQLite工作源在本项目内创建；命令只建独立源数据库，不写系统业务库：

   ```bash
   test_root/test_data/results/IO/source-venv/bin/python - <<'PY'
   import csv,sqlite3
   from pathlib import Path
   from datetime import datetime,timezone
   root=Path('test_root/test_data');p=root/'results/IO/source.sqlite';p.parent.mkdir(parents=True,exist_ok=True)
   assert not p.exists(),'本轮工作源已存在，禁止覆盖'
   now=datetime.now(timezone.utc).isoformat();rows=list(csv.DictReader((root/'network/W000.csv').open(encoding='utf-8-sig')))
   with sqlite3.connect(p) as db:
       db.execute('CREATE TABLE survey(event_id TEXT PRIMARY KEY,observed_at TEXT,md REAL UNIQUE,inclination REAL,azimuth REAL)')
       db.executemany('INSERT INTO survey VALUES(?,?,?,?,?)',[(f'BASE-{i}',now,float(r['md']),float(r['inclination']),float(r['azimuth'])) for i,r in enumerate(rows)])
   print(p.resolve())
   PY
   ```

   页面选SQLite，连接地址`sqlite://`加命令打印的绝对路径，表survey，字段md/inclination/azimuth，时间字段observed_at，启用按时间补拉。读取完应2001点；多次读取无重复新增。记录源端COUNT和系统点数，不以连接成功代替数据成功。
9. SQL Server用授权的专用空测试库，不能连接业务库。先设置`TEST_SQLSERVER_CONNECTION`为该源库实际ODBC连接串，包含驱动、主机、库名、账号、口令与加密参数，不将连接串写进证据文件。运行同源装载命令；目标表已存在则先中止，禁止覆盖：

   ```bash
   test_root/test_data/results/IO/source-venv/bin/python - <<'PY'
   import csv,os,pyodbc
   from pathlib import Path
   from datetime import datetime,timezone
   rows=list(csv.DictReader(Path('test_root/test_data/network/W000.csv').open(encoding='utf-8-sig')))
   db=pyodbc.connect(os.environ['TEST_SQLSERVER_CONNECTION'],autocommit=False)
   try:
       cur=db.cursor();assert cur.execute("SELECT OBJECT_ID('dbo.survey','U')").fetchone()[0] is None,'源表已存在，禁止覆盖'
       cur.execute('CREATE TABLE dbo.survey(event_id varchar(120) PRIMARY KEY,observed_at datetime2,md float UNIQUE,inclination float,azimuth float)')
       now=datetime.now(timezone.utc).replace(tzinfo=None)
       cur.executemany('INSERT INTO dbo.survey VALUES(?,?,?,?,?)',[(f'BASE-{i}',now,float(r['md']),float(r['inclination']),float(r['azimuth'])) for i,r in enumerate(rows)])
       db.commit();print(tuple(cur.execute('SELECT COUNT(*),MIN(md),MAX(md) FROM dbo.survey').fetchone()))
   except Exception:
       db.rollback();raise
   finally:db.close()
   PY
   ```

   应输出2001、0、2000。在页面SQLServer凭据栏填同一专用测试源连接串，数据表dbo.survey、字段md/inclination/azimuth、时间observed_at，勾选补拉，保存并启用后实际接入2001点。没有源实例时记未执行，不用SQLite代替。
10. 逐连接器“详情→运行日志”检查接收、解析、重复、隔离、新增及版本；将正式轨道导出，与W000.csv按MD逐行核对。重复1条是本次已有MD0，不算丢失；LIS单精度角度误差独立标注。再查数据异常日志，接口关闭/错误归连接器异常，数据问题归数据异常。
11. 保留上述连接器和井眼，供IO02～IO07复用。源端口、文件和数据库均只用于本次工程；结束全套验收后按AC01统一停用、清理，不每章重新导入基线。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 各协议接入汇总及字段对账 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO01主表及IO01对账表 | 每协议：连接器/井眼ID、实际传输方式/端点或设备、源点数、received/parsed/duplicate/isolated/record_count、正式点数/版本、MD范围；逐MD为源/正式I/A及差。record_count解释为本记录新增数，不能等同当前总点数 | 连接器详情→运行日志逐页取计数；正式实钻版本下载后Calc按MD对齐W000.csv逐行相减。主表填每接口正式点数、最大字段差、重复/隔离/新增计数及实际设备；计数若后端字段含义不同，登记原字段映射，不直接套名。 |
| TCP源账本及其他源确认 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/tcp_baseline.jsonl`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/serial_sender.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/sqlite_count.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/sqlserver_count.txt` | JSONL每帧sequence、md、send_epoch_ms、bytes；TXT为实际发送字节或源表COUNT/MIN/MAX及采集时刻，不是业务ACK | TCP由第4步脚本自动写入；串口发送终端完整输出复制为serial_sender；源库COUNT/MIN/MAX查询文本与返回复制成两个count文件，先确认只查本次源库。 |
| 系统正式轨道与分页日志 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP_formal.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP_runs_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP_config.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO01/TCP.har` | 正式MD/I/A及版本；日志含接收/解析/新增/去重/隔离、时间、错误；配置图含协议及字段映射，凭据遮盖 | 逐连接器在详情查看全部运行页，Network复制每页响应并递增页码；正式井眼下载完整轨道；配置刷新回读截图，HAR脱敏保存。其他协议把TCP替换为SERIAL、CSV、EXCEL、WITSML141、WITSML20、SQLITE、SQLSERVER。 |

`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/live/CSV/survey.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/live/EXCEL/survey.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/source.sqlite`是源端工作数据，可持续变化；报告应引用上表冻结的账本/下载/对账值，不把工作源当自动生成的验收结论。

## ⑤ 结果分析

- WITS TCP、物理Level 1串口、WITSML两版本、CSV/Excel批量、SQLServer/SQLite分别真实进入正式业务轨迹、各2001点且字段一致，才通过相应类型。
- 发送字节成功、HTTP可访问、SQL可连接只证明源或链路状态，必须同时有系统解析、入库及版本证据。只有文件导出不证明数据已送达另一个系统。
- 错井、漏点、重复写入、格式误映射或把某协议替代另一协议均不通过。

# IO02 连续72小时运行与每24小时内存增长

## ① 测试数据

- 复用IO01各接口2001点基线与`test_data/stream/increment26100.csv`，10 s一条，预热180条30 min，正式25920条72 h。各接口目标井眼独立；不混写、不在72 h内重导基线。
- 防碰AC14共用同一轮记录。主井W000若已执行AC11前60条，连续源从下一未使用MD开始，仍需完整180+25920条；不足部分按同一60°/3°规则继续生成并在源账本登记，不覆盖旧事件。

## ② 测试环境

- IO01同一验收实例及各实际源；免费Python、psutil、openpyxl/pyserial/pyodbc按接口用途使用，系统活动监视器或任务管理器确认PID。
- 源端、业务端和浏览器时钟同步UTC；电脑接电、关闭自动睡眠。浏览器常开且声音许可已启用，50邻井、三项扫描和自动化保持生效。
- 本机受管服务PID从`.local-runtime/services.json`读取；浏览器页面渲染PID从Chromium任务管理器取得。记录进程创建时间，防止PID复用误当连续运行。

## ③ 实操方法

**IO02 Network定位表。** 执行本章页面动作前，先按[共用实操N1～N12](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)打开Network并准备相应过滤词。G/B/V/S/E/C/T/P等均替换为本轮实际ID；表中字段路径按原始响应读取，缺失项如实记录。④所列JSON/HAR的取得方式以下表为准。

| 要找的业务结果 | 在哪个动作后、输入什么过滤词 | 怎样确定是本次请求 | 响应从哪层找、保存什么 |
| --- | --- | --- | --- |
| 72 h运行全量分页 | 结束时从详情运行日志选100/页，筛GET `/connectors/C/runs`；每协议对应C。 | 页码pageNum从1递增、pageSize=100；若运行中列表仍增长，记录首次/末次run_id和本轮UTC窗口，最后以run_id去重，只保留窗口内行但不修改原件。 | rows[].run_id/outcome/create_time/survey_version_id及各计数、timings_json；total是该连接器日志总数，需覆盖本轮边界而不是只看最近100。存各协议_runs_pageNNN.json。 |
| 小时心跳与自动计算 | 配置回读GET `/connectors/C`取status/last_heartbeat/cursor/config；自动结果GET `/automation/latest?wellboreId=B`。 | 同G/C/B与小时记录窗口；latest确认covered_survey_version_id为该新版本。 | latest.network.task_id/covered_through_md/timing及jobs；RSS与source JSONL由指南脚本产生，不通过Network下载。服务活着、HTTP200或详情success都不代表已经连续72 h。 |

1. 保存IO01连接器配置及主井当前MD。在IO02登记本轮运行号、每接口目标井眼、起始MD、50邻井版本、所有轮询/并发/刷新参数和机器配置。启动源前确认每种接口已具备IO01真实接入证据；未具备的接口单列未执行。
2. 停止IO01已经结束的源端进程，保留HTTP服务器和工作文件。各目标井眼应已到MD2000。将`TEST_INTERFACES`设置为本轮实际具备的协议，允许值为`TCP,SERIAL,CSV,EXCEL,WITSML141,WITSML20,SQLITE,SQLSERVER`，逗号分隔；缺任何协议的结果单列未执行。`TEST_START_MD`填所有目标井眼已用MD的最大值（未推进时2000），`TEST_RUN`填本轮唯一名称。串口另填`TEST_SERIAL_PORT`，SQLServer另填仅指向专用测试源库的`TEST_SQLSERVER_CONNECTION`。默认全接口命令如下，不具备设备时先修改协议名单，不能填虚构端点：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   export TEST_INTERFACES='TCP,SERIAL,CSV,EXCEL,WITSML141,WITSML20,SQLITE,SQLSERVER'
   export TEST_START_MD='2000'
   export TEST_RUN='SOAK_本次实际日期时间'
   ```

   在同一终端运行统一源端。它读取同一份增量CSV并向所选实际接口发布；不调用待测系统接口，不生成通过判定。TCP先监听19070，由系统连接；串口和SQLServer先按IO01配置。所有源保留累计数据，HTTP地址沿用IO01：

   ```bash
   test_root/test_data/results/IO/source-venv/bin/python - <<'PY'
   import copy,csv,json,math,os,socket,sqlite3,struct,time
   from datetime import datetime,timezone
   from pathlib import Path
   from xml.etree import ElementTree as ET
   root=Path('test_root/test_data');live=root/'results/IO/live';out=root/'results/IO/IO02';out.mkdir(parents=True,exist_ok=True)
   protocols=set(os.environ['TEST_INTERFACES'].split(','));allowed={'TCP','SERIAL','CSV','EXCEL','WITSML141','WITSML20','SQLITE','SQLSERVER'}
   assert protocols and protocols<=allowed
   start_md=float(os.environ['TEST_START_MD']);assert start_md>=2000
   run=os.environ['TEST_RUN'];assert run and '/' not in run and '\\' not in run
   baseline=list(csv.DictReader((root/'network/W000.csv').open(encoding='utf-8-sig')))
   increments=list(csv.DictReader((root/'stream/increment26100.csv').open(encoding='utf-8-sig')))
   reference=list(csv.DictReader((root/'reference/W000_positions.csv').open(encoding='utf-8-sig')))[-1]
   rows=[{'event_id':f'BASE-{i}','observed_at':'','md':float(r['md']),'inclination':float(r['inclination']),'azimuth':float(r['azimuth'])} for i,r in enumerate(baseline)]
   def atomic(path,write):
       path.parent.mkdir(parents=True,exist_ok=True);pending=path.with_name(path.name+'.pending');write(pending);os.replace(pending,path)
   def csv_write(path):
       with path.open('w',encoding='utf-8-sig',newline='') as f:
           w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
   if 'EXCEL' in protocols:import openpyxl
   def excel_write(path):
       book=openpyxl.Workbook();sheet=book.active;sheet.title='survey';sheet.append(list(rows[0]))
       for r in rows:sheet.append(list(r.values()))
       book.save(path);book.close()
   trees={}
   for protocol,name in [('WITSML141','W000_witsml141.xml'),('WITSML20','W000_witsml20.xml')]:
       if protocol in protocols:
           tree=ET.parse(root/'exchange'/name);first=next(e for e in tree.iter() if e.tag.split('}')[-1].lower()=='trajectorystation')
           parent=next(e for e in tree.iter() if first in list(e));trees[protocol]=(tree,parent,copy.deepcopy(first),name)
   server=client=serial_port=sqlserver=None
   if 'TCP' in protocols:
       server=socket.socket();server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);server.bind(('127.0.0.1',19070));server.listen(1);server.settimeout(.05);print('TCP源已监听19070，等待连接器',flush=True)
   if 'SERIAL' in protocols:
       import serial
       serial_port=serial.Serial(os.environ['TEST_SERIAL_PORT'],9600,bytesize=8,parity='N',stopbits=1,timeout=1)
   if 'SQLSERVER' in protocols:
       import pyodbc
       sqlserver=pyodbc.connect(os.environ['TEST_SQLSERVER_CONNECTION'],autocommit=True)
   lis_record=struct.Struct('>16shhiiihffhf8s14f')
   def lis_frame(r,sequence,now):
       m=-999.25;values=[b'W000'.ljust(16,b' '),0,157,sequence,int(now.strftime('%y%m%d')),int(now.strftime('%H%M%S')),0,r['md'],m,1,r['md'],b'MWD     ',r['inclination'],r['azimuth'],r['azimuth'],m,m,m,m,m,m,*([m]*5)]
       body=bytes([157,0])+lis_record.pack(*values);return struct.pack('>HH',len(body)+4,0)+body
   def append_xml(protocol,r):
       tree,parent,template,name=trees[protocol];station=copy.deepcopy(template);station.set('uid',r['event_id'])
       distance=r['md']-2000;i,a=map(math.radians,[60,3])
       values={'md':r['md'],'incl':60.,'azi':3.,'tvd':float(reference['tvd'])+distance*math.cos(i),'dispns':float(reference['north'])+distance*math.sin(i)*math.cos(a),'dispew':float(reference['east'])+distance*math.sin(i)*math.sin(a)}
       for e in station.iter():
           key=e.tag.split('}')[-1].lower()
           if key in values:e.text=format(values[key],'.15g')
       parent.append(station);atomic(live/name,lambda path:tree.write(path,encoding='utf-8',xml_declaration=True))
   try:
       with (out/f'{run}_source.jsonl').open('x') as log:
           origin=time.monotonic()
           for index,item in enumerate(increments):
               time.sleep(max(0,origin+index*10-time.monotonic()))
               now=datetime.now(timezone.utc);r={'event_id':f'{run}-{index:06d}','observed_at':now.isoformat(),'md':start_md+index+1,'inclination':float(item['inclination']),'azimuth':float(item['azimuth'])};rows.append(r)
               for protocol in sorted(protocols):
                   began=time.time_ns()//1000000;error='';delivered=False
                   try:
                       if protocol=='SQLITE':
                           with sqlite3.connect(root/'results/IO/source.sqlite') as db:db.execute('INSERT INTO survey VALUES(?,?,?,?,?)',tuple(r.values()))
                       elif protocol=='SQLSERVER':
                           sqlserver.execute('INSERT INTO dbo.survey(event_id,observed_at,md,inclination,azimuth) VALUES(?,?,?,?,?)',r['event_id'],now.replace(tzinfo=None),r['md'],r['inclination'],r['azimuth'])
                       elif protocol=='CSV':atomic(live/'CSV/survey.csv',csv_write)
                       elif protocol=='EXCEL':atomic(live/'EXCEL/survey.xlsx',excel_write)
                       elif protocol in trees:append_xml(protocol,r)
                       elif protocol=='SERIAL':serial_port.write(lis_frame(r,index+1,now));serial_port.flush()
                       elif protocol=='TCP':
                           if client is None:client,_=server.accept();client.settimeout(2)
                           frame=('&&\r\n0708'+str(r['md'])+'\r\n0713'+str(r['inclination'])+'\r\n0715'+str(r['azimuth'])+'\r\n!!\r\n').encode('ascii');client.sendall(frame)
                       delivered=True
                   except Exception as e:
                       error=type(e).__name__
                       if protocol=='TCP' and client is not None:client.close();client=None
                   log.write(json.dumps(dict(protocol=protocol,event_id=r['event_id'],md=r['md'],phase='warmup' if index<180 else 'measured',source_started_epoch_ms=began,source_finished_epoch_ms=time.time_ns()//1000000,source_delivered=delivered,error=error))+'\n');log.flush()
               print(index+1,r['md'],flush=True)
           time.sleep(10)
   finally:
       for resource in [client,server,serial_port,sqlserver]:
           if resource is not None:resource.close()
   PY
   ```

3. 先启动统一源直至19070监听就绪，再启用对应本次连接器，确认源名单、地址及各自井眼一致。运行源后核对每协议每10 s收到新点，SQLServer/SQLite源表、文件及XML持续累计，TCP/串口为实际字节传输。源账本的`source_delivered`只表示源端发送或提交完成，系统落库与任务须另外取证。出现源构造/设备错误保留error，不能把没有真正发布的协议判连续接入成功。
4. 每种接口完成源端预热180条后标记自己的正式t0；正式计时≥259200 s。前后源文件/表保持累计记录以支持断线补拉，不只保留最后一条。每个原生源的发送/提交计数、MD和时间写入同一运行号账本。
5. 设置`TEST_BROWSER_PID`为本次页面渲染PID，另开终端执行分钟级资源采样。脚本只读取当前项目服务与指定页面，不检查其他工程：

   ```bash
   test_root/test_data/results/IO/source-venv/bin/python - <<'PY'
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

6. 资源采样覆盖预热加72 h。每小时操作连接器详情、数据异常日志、实时大屏、防碰详情和导出，记录最新源MD、正式MD、自动任务、页面/音频状态。每接口检查心跳与实际新点，源端计划10 s间隔不算断线，超出发送计划且没有新点或处理记录才登记中断。
7. 用Calc按组件、PID和时间排序，正式t0后的各24 h窗口计算`增长率=末RSS/首RSS−1`，先核对0～24、24～48、48～72 h，再按分钟滑动窗口查最大增长；首末采样时间差必须达到24 h，跨组件总和先按同一时刻去重PID后求和，不能把重叠进程树重复累计。
8. 正式满72 h后停用连接器和源端，保存所有源账本、正式轨道、运行日志分页及资源CSV。重启、中断、功能失效必须保留，不拼接短测；本章不在中途自动重启以掩盖内存增长。全部模块结束按AC01统一清理。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 自动源端JSONL日志 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/SOAK_本次实际日期时间_source.jsonl` | 每协议/事件一行：protocol；event_id；md；phase=warmup/measured；source_started/finished_epoch_ms=源端尝试起止UTC ms；source_delivered=源端完成布尔；error=源错误类，不等于系统ACK | 第2步统一源脚本自动写；将文件名中的SOAK_本次实际日期时间替换为TEST_RUN实际值，例如SOAK_20261211_090000。源停止后在文本编辑器或Calc打开，筛phase=measured，按协议计数；原始失败行也保留。 |
| 自动资源采样CSV | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/resources.csv` | utc_epoch_ms=UTC采样时刻；elapsed_s=脚本运行秒；component=组件；pid/birth=进程号/出生epoch秒；alive=身份仍有效；rss_bytes=本进程树RSS；error=退出/身份异常。不同组件进程树重叠时不能直接求和 | 第5步自动每60 s追加；运行前核对浏览器PID，结束后用Calc打开。断PID/birth、alive=0、空RSS必须保留并标中断；总RSS仅在有独立PID去重依据时统计，否则总增长证据不足。 |
| 分页运行日志及正式下载 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_runs_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_final.csv` | 全量日志为接入/错误/版本/任务链；final为结束时正式MD/I/A | 连接器详情每页100条，逐页Network复制响应至末页，文件页码递增；正式实钻下载完整版本。其他协议把TCP替换为实际协议名，与源日志protocol一致。 |
| 分段浏览器请求HAR | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_h00.har`至`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_h72.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_final_pages.har` | 每小时检查窗口内实际浏览器请求URL/方法/输入/响应/状态/时间；final_pages为结束后全量运行日志分页，不能声称覆盖72 h所有后台报文 | 按共用N2只在每小时检查窗口开录制，检查后暂停→按N9保存；h00～h72对应真实检查小时，其他协议替换TCP前缀，没执行的窗口不造空HAR。结束分页前新开一个捕获窗口，逐页读取后导出final_pages；原JSON仍逐页保存。AC14引用本轮同一原件。 |
| 运行、小时心跳及内存分析表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO02主表、IO02小时表、IO02内存表 | 主表每协议：运行号、正式t0/t1 UTC、时长(h)、源/正式数、断流/重连/崩溃/功能失败；小时表含h0～h72的MD/版本/任务及操作结果；内存表每组件/窗口含PID/birth、首末时刻/RSS、覆盖秒数、增长率及最大滑动值 | 每小时页面检查后填心跳；Calc筛资源到正式t0以后，按组件及同PID/birth匹配至少相隔86400 s的首末采样，算末RSS/首RSS−1，逐分钟滚动。正式时长=(t1−t0)/3600000；主表引用0～24/24～48/48～72 h及最大滑动24 h值，列缺采样/中断数。源/正式数由IO03对账回填。 |

上述文件供AC14复用；源账本和资源数据不重跑、不重复复制。结果报告必须能从主表读取每协议实际持续小时数、每组件最大24 h增长百分比及功能失败数。

## ⑤ 结果分析

- 每个要求接口真实连续≥72 h无中断/崩溃/功能失效，各组件及总RSS每24 h增长≤5%，并有新数据业务落库和自动计算证据，才通过该接口稳定性。
- 单接口长跑、短测外推、进程重启、缺资源采样、源数据停止但进程存活均不能证明全部接口达标。

# IO03 收发对账完整率和解析成功率

## ① 测试数据

- 复用IO02同一轮源账本及增量数据，不为完整率再导入数据。每接口正式阶段25920条合法唯一事件；需要预先核对时取`increment26100.csv`前10000行，使用尚未接入的独立轮次与MD范围。
- 异常容错集quality7.csv单独统计，不混入合法报文解析率分母。已有MD0重复在IO01已解释，不算正式连续阶段漏数。

## ② 测试环境

- 源数据库/发送账本、Chromium连接器日志、正式轨道导出及Calc。
- 源端记录承诺发送/提交与接收端业务确认分离；没有业务ACK时用正式落库版本与MD全量对账，不把socket写出当ACK。

## ③ 实操方法

**IO03 Network定位表。** 执行本章页面动作前，先按[共用实操N1～N12](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)打开Network并准备相应过滤词。G/B/V/S/E/C/T/P等均替换为本轮实际ID；表中字段路径按原始响应读取，缺失项如实记录。④所列JSON/HAR的取得方式以下表为准。

| 要找的业务结果 | 在哪个动作后、输入什么过滤词 | 怎样确定是本次请求 | 响应从哪层找、保存什么 |
| --- | --- | --- | --- |
| 同轮对账所需字段 | 复用IO02各页JSON，需补读仅GET `/connectors/C/runs`及GET `/registry/versions/V`；不再POST ingest/poll。 | run.create_time落本轮，正式V的wellbore_id为本协议B；按来源event_id或已记录MD范围关联。 | runs rows[].received_count/parsed_count/record_count/duplicate_count/isolated_count/acknowledged_count；版本stations[].md/inclination/azimuth/raw_json。raw_json为字符串时按N7读取实际保留的来源时间/ID，缺来源键如实记缺失。 |
| 发送方向/远端ACK（确实执行才取） | 连接器有真实发送业务时，点击发送对应POST `/api/drilling/centers/connectors/send`；不能用下载或received_count代替远端ACK。 | 发送Payload需核对C、正式版本和目标；远端ACK由源/对端服务真实日志提供。 | 系统运行记录sent_count/acknowledged_count及timings_json中的方向与发送/确认信息以实际返回为准。当前接收运行也可能填sent_count，必须核对direction，不能据列名直接判双向通过。 |

1. 从IO02按每接口正式t0～t1筛出合法唯一源事件，记录应到数N、event_id、MD、三字段及发送/提交时间，排除预热但保留发送失败事件。
2. 从该井眼下载完整正式轨道，以本轮MD范围筛选；连接器日志按页取全，汇总received_count、parsed_count、isolated_count、duplicate_count、record_count及业务版本。批次计数仅作核对，分母以源账本唯一事件为准。
3. 在Calc以MD及来源关联键匹配源和接收表，逐行检查MD/I/A及时间；对缺失、重复、值不一致分别标记。即使系统日志完整率100%，仍需独立逐行对账。
4. 计算`完整率=正式有效落库且字段一致的唯一事件数/N`。解析率按“合法源报文成功解析数/已到达的合法源报文数”计算；丢失未到达记录不能同时从完整率分母剔除。报文含多点时先登记报文—测点映射，不混用报文数与点数。
5. 若接口有系统向源端发送和ACK功能，按同一事件核对发送、远端收到、远端提交/ACK三层计数；界面未提供发送功能时登记方向未具备，不用下载CSV当作远端接收。
6. 在IO03记录每接口独立分子、分母、失败原因和比例，再给总体。禁止以大流量接口的平均比例掩盖另一接口不达标。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 逐事件源—正式对账表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO03主表、IO03事件表、IO03报文表 | 事件表：协议/运行号/event_id/MD、源I/A/时间、正式I/A/时间/版本、来源关联、缺失/重复/错误值/一致标记；报文表：报文ID、关联测点数、到达合法、解析成功，区分报文和点两个口径 | Calc导入IO02账本筛measured，按源ID+MD关联完整正式下载；源账本未存I/A时按序号关联increment26100.csv，并用实际TEST_START_MD恢复MD。逐行比值与来源，1/0标记；缺少event_id时用已登记MD及来源键，不编造ID。 |
| 原始证据引用 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/SOAK_本次实际日期时间_source.jsonl`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_final.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/TCP_runs_page001.json` | 分别证明应到事件、正式落库值及合法报文接收/解析；运行号及协议替换为实际值，分页须取全 | 直接使用同一轮IO02原件，在事件/报文表写文件路径和行号或日志ID。需要双向ACK时另保存真实远端接收响应为`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO03/TCP_remote_ack.json`；未提供发送/ACK功能则不生成该文件。 |

IO03主表逐接口列N源合法唯一事件、到达合法报文数、解析成功合法报文数、正式字段一致唯一事件数、缺失/重复/错误数。用COUNTIF汇总标记列；完整率=一致唯一事件/N，解析率=成功合法报文/到达合法报文，设置百分数至少3位小数。分子/分母同时保留；合法到达报文的独立证据缺失时不能只用点数推解析率，填证据不足。

## ⑤ 结果分析

- 每接口收发对账完整率≥99.5%、合法报文解析成功率≥99.9%，两项同时满足。25920合法单点事件中，完整落库至少25791条、解析成功至少25895条；解析分母不同则按实际合法到达报文重新计算。
- 零分母、未知分母、只看接收计数、以重复条数充成功或将异常注入算合法解析失败均不作有效通过证据。

# IO04 到达至入库并触发计算的实时性

## ① 测试数据

- 复用IO02正式连续阶段同一批源事件及IO03对账，不另换格式或测点。各接口分别统计；主井W000事件关联AC11/AC14防碰任务。
- 记录低负载与实际并发负载标签，不删除失败、重试及高延迟样本。

## ② 测试环境

- Chromium连接器详情、Network与自动任务记录；源端UTC账本和系统接收/提交计时。
- Calc：逐事件耗时、nearest-rank P95与阈值计数。跨主机先记录时钟偏差，精度不足以判秒级时登记证据不足。

## ③ 实操方法

**IO04 Network定位表。** 执行本章页面动作前，先按[共用实操N1～N12](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)打开Network并准备相应过滤词。G/B/V/S/E/C/T/P等均替换为本轮实际ID；表中字段路径按原始响应读取，缺失项如实记录。④所列JSON/HAR的取得方式以下表为准。

| 要找的业务结果 | 在哪个动作后、输入什么过滤词 | 怎样确定是本次请求 | 响应从哪层找、保存什么 |
| --- | --- | --- | --- |
| 实际持久计时能拿到什么 | 过滤GET `/connectors/C/runs`，先用Preview找本run_id，再Response搜timings_json里的`persisted_and_calculated_at_epoch_ms`等字段。 | 同G/C/run_id/正式V；解析该行timings_json，勿把另一行的同名字段当本事件。 | `rows[k].timings_json`内`persisted_and_calculated_at_epoch_ms/record_latency_p50_ms/record_latency_p95_ms/latency_sample_count/acceptance_evidence_complete`，外层也有latency_p50_ms/latency_p95_ms。当前代码未把每条接收时刻和完整延迟数组逐条存出，**无法从这些汇总数还原每事件t0/t1/t2和最大值**；缺项必须记证据不足。 |
| 计算确实触发及时间边界 | 自动计算按AC11 GET latest/jobs和task-history定位本版本/任务，保留timing与任务链。 | 用survey_version_id→jobs.result_json的record_key→T，不只按同秒猜关联。 | task对应timing.scope/complete/started_at_epoch_ms/completed_at_epoch_ms为其实际定义的范围；不是数据库事务单独提交时间。若只得更长“持久化及计算完成”，单列范围，不能伪造两段≤2 s明细。 |

1. 确定三个系统时点：t0为数据实际到达接收端，t1为正式版本事务提交完成，t2为关联计算已触发/入队。源端发送时间仅作传输段参考，不当到达时间。
2. 从运行日志详情及脱敏响应获取逐记录计时、`持久化及计算完成时间戳`、版本和自动任务关联；记录字段代表的范围。日志只有批次P95时还需原始样本或明确样本分母，不据此假设每条都有完整证据。
3. 对每条计算`入库秒=(t1−t0)/1000`、`触发秒=(t2−t0)/1000`，主指标取二者较大值。若系统给出包含实际计算完成的更长完整时间，单列其范围；计算完成时间不代替“已触发”状态证明。
4. 对照正式测点和任务清单检查“触发”确实存在，不只是写了消息文本。无t0/t1/t2的条目记计时缺失；负耗时先检查时钟，不改成0。
5. 按接口排序有效样本，P95为第`CEILING(0.95×n;1)`个值，同时记录最大值、超2 s数、超5 s数和缺时点数。保留完整样本，再与页面统计核对。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 逐事件原始计时及任务关联 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/TCP_timing_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO04/TCP_tasks_page001.json` | 计时原字段及单位/范围；如persisted_and_calculated_at_epoch_ms、record_latency_p50_ms/p95、acceptance_evidence_complete均原样保留，不假设语义；任务响应为实际关联任务/入队时间 | 按③定位IO02同轮GET connectors/C/runs的timings_json；自动任务按版本→record_key→历史详情关联。当前仅有汇总计时的部分标记证据不足，不能当逐记录时点。协议名和页码按实际替换；没有逐记录计时输出记缺失，不据批次P95生成逐条样本。 |
| 入库/触发逐记录及统计表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO04主表及IO04时序表 | 协议/事件/MD、接入记录/版本/任务；t0接收、t1事务提交、t2触发或入队(UTC ms)、字段来源/计时范围/时钟偏差；入库秒、触发秒、主耗时=max两段、完整标记 | 从原JSON实际字段映射t0/t1/t2，Calc分别算(t1−t0)/1000、(t2−t0)/1000及MAX；时点缺失留空。原“持久化及计算完成”字段若不能区分提交与触发，单列更长范围，不擅自拆时点。 |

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

**IO05 Network定位表。** 执行本章页面动作前，先按[共用实操N1～N12](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)打开Network并准备相应过滤词。G/B/V/S/E/C/T/P等均替换为本轮实际ID；表中字段路径按原始响应读取，缺失项如实记录。④所列JSON/HAR的取得方式以下表为准。

| 要找的业务结果 | 在哪个动作后、输入什么过滤词 | 怎样确定是本次请求 | 响应从哪层找、保存什么 |
| --- | --- | --- | --- |
| 断线/重连日志定位 | 故障前连续记录；轮询响应筛GET `/connectors/C`，持久记录筛GET `/connectors/C/runs`，质量页筛GET `/api/drilling/centers/quality`。 | 状态详情C一致；质量行用connector_id=C、record_type=CONNECTOR与本轮时间匹配，不用防碰告警列表找连接器错误。 | 详情status/last_error/last_heartbeat/cursor中的failures/nextAttemptAt/backfill（实际有才取）；运行rows.outcome/message/create_time/reconnect_count/backfill_count；质量行issue_detail/processing_action。浏览器轮询时间不是后台真实重连成功时间，缺精确系统时间要说明精度。 |
| 补拉前后正式轨迹 | 故障前后下载及GET `/registry/versions/V`读取对应正式V。 | 分别记录前V/后V、run_id、源端缺失event_id/MD；核对B无串井。 | stations完整MD/I/A及raw_json来源、runs backfill_count；3条缺失是否真正落库靠逐事件对账，不能凭cursor.backfill对象存在认定补拉成功。 |

1. 记录正常CONNECTED/心跳、源游标、最后MD和时间字段配置。SQLite/SQLServer勾选“按时间字段补拉缺失时段”，源表保留全部行；先确认正常增量可用。
2. TCP源仅断开本次已连接socket但继续监听，记录t断，源账本继续记录后续点；30 s内保留监听可接受新连接。记录系统发现断链、每次重连尝试及成功时刻t连。若关闭监听30 s，另记恢复可达时刻t恢复，不能把不可达时间隐藏到重连指标之外。
3. 串口断开本次测试接收链路后恢复，数据库停止本次源服务/撤销测试连接再恢复，HTTP关闭本次源端19071监听后恢复。每种故障记录实际断开/恢复的对象和时间；不得用点击连接器停用/启用冒充自动重连。
4. 每种接口做3次，记录从链路断开到重连成功，以及源恢复可达后到成功两种时长。自动重连若超过10 s按原指标登记不通过，不能只报告第二段来掩盖第一段。
5. 对支持补拉的源，核对30 s缺失的3条事件最终均只写入一次、时间/MD正确、补拉计数与源账本一致。普通无历史TCP/串口若未提供回放协议，补拉记不适用并说明协议能力，不判已实现补拉。
6. 断线期间检查另一正常接口持续接入；连接器异常写入数据异常日志且有系统处理措施，恢复后状态与心跳继续，告警记录不混入连接器故障。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 故障源记录与重连原始证据 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_fault.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_runs.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_reconnect.mp4` | fault为源操作命令/对象、断开/恢复UTC ms、缺失事件ID/MD；runs为发现/尝试/连接成功及系统措施；视频含连接器状态与UTC时钟 | 源端停止/恢复实际链路时将操作终端输出和时间复制TXT；Network复制故障至恢复全部运行记录；录屏覆盖正常→故障→恢复后新点。每协议r1/r2/r3分别保存，协议用IO01实际名。 |
| 补拉前后正式数据 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_before.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO05/TCP_r1_after.csv` | 同井眼故障前后MD/I/A、版本；只在支持历史回放时判补拉 | 故障前下载正式轨道，恢复且接入稳定后再次下载；对账源缺失区间3个事件，Calc按MD检查存在次数与值，TCP无历史能力时在表写不适用，不虚构补拉。 |
| 3轮重连/补拉对照表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO05主表及IO05故障表 | 每协议/轮次：断开对象、t断/t恢复/t发现/各重试/t连(UTC ms)、断开至连/恢复至连(s)、缺失ID、应补/实补数、重复/丢失数、其他接口新MD及时间 | 从TXT与系统JSON映射时间，统一时钟后算(t连−t断)/1000及(t连−t恢复)/1000；将恢复后首次正常点关联任务。主表汇总每协议3次最大重连秒、超10 s次数、缺失/重复数及其他接口中断数。 |

## ⑤ 结果分析

- 自动重连每次≤10 s，恢复后业务接入继续；源端支持历史读取时缺失时段完整补拉且不重复，分别判定。
- 手动启用代替重连、只恢复心跳而无数据、支持补拉却漏数、故障使其他接口中断均不通过。受源不可达限制的耗时仍如实列出，不伪称满足10 s。

# IO06 四类异常自动隔离与多源时间对齐

## ① 测试数据

- `test_data/stream/quality7.csv`为同一W000基线后的7次输入：正常2001、2002、2005；重复2002；乱序2001.5；缺方位2003；非法井斜181°的2004。预期3条正常、4条隔离，不能只检查乱序。
- 多源时间对齐复用同一合法增量子集，在两个本次独立接入井眼/源分别写同一事件的UTC时间与等价时区表达；偏差0、0.5、1、1.001 s分组。它是同一事件的时间表达变化，不另换轨迹数据。

## ② 测试环境

- IO01可控WITS TCP源、两个本次连接器、Chromium数据异常日志与正式轨道；Calc核对原始/归一时间。
- 源帧直接按异常字段发送，不能先通过会拒绝非法值的系统编码器，否则数据未到系统就丢失。

## ③ 实操方法

**IO06 Network定位表。** 执行本章页面动作前，先按[共用实操N1～N12](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)打开Network并准备相应过滤词。G/B/V/S/E/C/T/P等均替换为本轮实际ID；表中字段路径按原始响应读取，缺失项如实记录。④所列JSON/HAR的取得方式以下表为准。

| 要找的业务结果 | 在哪个动作后、输入什么过滤词 | 怎样确定是本次请求 | 响应从哪层找、保存什么 |
| --- | --- | --- | --- |
| 四类异常到底在哪条响应 | 打开数据异常日志先点页面查询，过滤`method:GET /api/drilling/centers/quality`；在Preview根rows中按connector_id、wellbore_id、md及created_at选行。 | 页面可按工程/井/时间筛；后台列表并无独立GET /quality/issueId详情路由。点“详情”只是显示已有row，不一定发请求；没有新Network行属正常。 | rows[k].record_key/record_id/record_type/data_issue_type/issue_type/md/wellbore_path/issue_detail/processing_action/status/survey_version_id/connector_id。四类data_issue_type依次DUPLICATE/OUT_OF_ORDER/MISSING/INVALID；保存整页原响应为四类指定JSON，在索引写对应record_id和rows下标，不伪造单条详情接口。 |
| 已阅与隔离前后 | 点已阅时筛POST `/api/drilling/centers/quality/resolve`，体ids为异常record_key，status=ACKNOWLEDGED；之后回GET quality。 | 匹配同record_id，刷新后再次比对status和processing_action；此操作不释放异常。 | resolve根code/count，GET行status=ACKNOWLEDGED；原帧来自quality_source.jsonl，当前列表不返回raw_json或统一isolated布尔字段，隔离须结合ISOLATED状态/系统措施和正式轨迹缺失验证，不能假称响应带有这些字段。 |
| 多源归一时间 | 筛GET `/connectors/C/runs`，分别定位A/B两个连接器运行记录；正式时间若保留在轨迹则再GET `/registry/versions/V`。 | 用同源事件ID或MD关联；不能把run.create_time或HTTP startedDateTime当来源observed_at。 | timings_json.timestamp_alignment_samples是有效对齐样本数（整数），不是逐条时间列表；外层source_time_skew_ms为汇总偏差；stations[].raw_json内实际observed_at/timestamp。若未返回逐事件归一UTC，time_normalized.json保存含现有字段的原响应并标缺字段，不从汇总偏差倒造四组逐条归一结果。 |

1. 为隔离用例使用IO01已建但尚未推进的接入井眼；若已有增量，复用同一异常序列的相对位置，令2000替换为该井眼当前MD，后续偏移+1、+2、+1.5、+3、+4、+5，记录基准，不重导旧基线。
2. 停止IO02连续源，保留系统服务；将本次异常连接器暂时停用。设置`TEST_QUALITY_BASE_MD`为接收井眼当前MD，运行以下源端，再在页面启用该连接器。源端按文件顺序每2 s发送原始字段，缺项时直接省略项码，不经待测编码器：

   ```bash
   test_root/test_data/results/IO/source-venv/bin/python - <<'PY'
   import csv,json,os,socket,time
   from pathlib import Path
   root=Path('test_root/test_data');rows=list(csv.DictReader((root/'stream/quality7.csv').open(encoding='utf-8-sig')))
   base=float(os.environ['TEST_QUALITY_BASE_MD']);out=root/'results/IO/IO06';out.mkdir(parents=True,exist_ok=True)
   with socket.socket() as server,(out/'quality_source.jsonl').open('x') as log:
       server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);server.bind(('127.0.0.1',19070));server.listen(1)
       print('等待异常接入连接器',flush=True);conn,_=server.accept()
       with conn:
           for r in rows:
               md=base+float(r['md'])-2000;lines=['&&','0708'+str(md),'0713'+r['inclination']]
               if r['azimuth']!='':lines.append('0715'+r['azimuth'])
               frame=('\r\n'.join(lines+['!!',''])).encode('ascii');sent=time.time_ns()//1000000;conn.sendall(frame)
               log.write(json.dumps(dict(sequence=r['sequence'],md=md,expected=r['expected'],send_epoch_ms=sent,raw=frame.decode('ascii')))+'\n');log.flush();time.sleep(2)
   PY
   ```

   连接关闭后停用该异常源，保留后续正常点已入库证据。脚本运行编号目录已存在时另建本轮证据目录，不覆盖旧记录。
3. 打开“实时数据接入→数据异常日志”，筛选本次连接器与井眼，分别查看重复、乱序、缺项、非法值记录。核对异常内容、井眼层级、类型、具体内容、系统处理措施、状态和时间；原始值及隔离标注应可查。
4. 下载正式轨道，在本轮范围只应有3个合法新增点，4条异常不得进入轨迹、预测或防碰正式输入。发送最后正常点2005后检查接入和计算继续，不能因一条非法数据中断。
5. 点击异常“确认已阅”并刷新，核对阅读状态更新但原始值、隔离原因和系统措施不变；操作不得要求人工填写系统处理措施，也不得把确认等同于释放异常入正式轨迹。再查告警记录，四条数据异常不应成为防碰告警。
6. 时间对齐在支持时间字段的SQLite/SQLServer源中执行：两源用同一事件MD/I/A，一源写UTC，一源写等价的+08:00时间；先差0，再注入0.5、1、1.001 s的可核验差值。记录系统归一UTC、来源时间偏差与处理动作，不能只比服务器接收时刻。
7. 在Calc按同一event_id或已记录MD关联，计算`ABS(归一UTC_A−归一UTC_B)`。等价时区应归一至相同瞬间；1.001 s为超界样本，应被检测/标注而非显示对齐达标。源没有时间字段的协议单列，不用接收时间代替源时间证明对齐。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 源端原帧日志 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/quality_source.jsonl` | sequence=输入顺序；md=相对实际基准换算MD；expected=预期正常/异常类型；send_epoch_ms=发送UTC ms；raw=实际发送原文，包括缺项 | 第2步脚本自动写入，停止后直接打开原件；在IO06主表登记实际基准MD，不把文件预设2000当所有轮次当前值。 |
| 四类隔离及已阅原始证据 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/duplicate.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/out_of_order.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/missing_field.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/invalid_value.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/before_read.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/after_read.png` | JSON为原始值、异常类型、井眼层级、隔离标记、系统措施、状态/时间；PNG为确认前后阅读状态 | 按③筛GET centers/quality，在rows内匹配connector_id/record_id后保存整页原响应；详情只展示本地行，不会发单条详情请求；确认前后及刷新后截图（刷新图加_after_refresh）。异常只有列表无原值/措施时如实记录缺字段。 |
| 正式轨道及隔离对账表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/formal_after_quality.csv`；`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`的IO06主表及IO06隔离表 | 7行记录：源序号/字段、预期/实际分类、隔离ID/标记/措施、正式出现次数、后续计算任务、确认前后状态 | 井眼下载正式轨道，按本轮7个MD及来源与源日志对账；重复事件以基线已有记录和来源ID区分，不能要求原合法2002消失。汇总3条合法新增、4条隔离、异常误入正式数、后续正常计算是否继续。 |
| 多源时间原始响应与对齐表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/time_source_A.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/time_source_B.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO06/time_normalized.json`；工作簿IO06时间表 | 每同一事件：A/B原始时间及时区、归一UTC ms、系统时间偏差/措施、独立偏差(s)、预期边界、实际标注；0/0.5/1/1.001 s分组 | 在实际源端查询/日志复制两源查询文本、返回时间及其时区到TXT，系统详情Network取归一结果JSON；将毫秒epoch填Calc算ABS(A−B)/1000，与系统标注逐行比。仅有接收时间无法取得源时间时填证据不足，报告列错归一/漏标超界数。 |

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

**IO07 Network定位表。** 执行本章页面动作前，先按[共用实操N1～N12](/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/modules/防碰评价/test_guide.md#network-howto)打开Network并准备相应过滤词。G/B/V/S/E/C/T/P等均替换为本轮实际ID；表中字段路径按原始响应读取，缺失项如实记录。④所列JSON/HAR的取得方式以下表为准。

| 要找的业务结果 | 在哪个动作后、输入什么过滤词 | 怎样确定是本次请求 | 响应从哪层找、保存什么 |
| --- | --- | --- | --- |
| 凭据脱敏与连接可用 | 保存后只抓GET `/connectors/C`与GET connectors列表回读，读取过程筛GET `/connectors/C/runs`。 | URL G/C匹配。保存POST可能含测试明文，不能把该提交HAR当安全交付原件；只保存去凭据回读副本。 | 详情credentialConfigured、列表credential_configured，以及outcome/status；回读不得有credential_ref明/密文。是否数据库密文由本章只读SQL证明，Network不提供库内加密证明。 |
| 全量分页与源事件追溯 | GET `/connectors/C/runs?pageNum=1&pageSize=100`再pageNum=2及后续；正式版本GET `/registry/versions/V`，任务按AC11链定位。 | 每页G/C相同，按run_id去重并对应源事件/版本；详情自带runs只有最近100条，不能用于125条分页验收。 | rows/total及run_id/create_time/计数/survey_version_id/timings_json；源键若未保留则追溯缺环，不能靠计数相等补关联。 |
| 留存配置/清理证据 | 系统运行配置筛GET `/api/drilling/runtime-config`，查schema标签和相同key的values；普通设置页若实际请求 `/system/config/list`则保留该GET。 | 只把明确作用于运行日志的参数当日志留存；drilling.maintenance.retentionDays仅清临时导出文件，不能冒充日志90天策略。 | runs rows[].retention_until/create_time仅为每条记录字段，不证明清理作业已经执行。当前无可确认的浏览器“执行日志清理并输出结果”接口；retention_job.txt及前后查询由管理员实际作业提供，无则未执行，不杜撰URL/响应字段。 |

1. 在停用的本次连接器“修改”输入测试口令并保存。详情应只显示已配置，Network列表和详情响应不返回明文或完整密文。实际启用连接成功后停用，证明配置可使用，不只看掩码。
2. 在MySQL客户端用授权只读账号，仅查本次connector_id：

   ```sql
   SELECT connector_id,
          credential_ref LIKE 'enc:v1:%' AS encrypted_prefix,
          CHAR_LENGTH(credential_ref) AS stored_length
   FROM drilling_realtime_connector
   WHERE connector_id = 本次已登记的数值ID;
   ```

   执行前把最后的中文占位替换为IO01记录的实际数值。只把是否密文前缀和长度写入表，不导出完整字段、密钥或连接串。相同测试口令保存两次，由管理员在库内比较密文是否不同，只回报布尔结果。
3. 检查本次列表、详情、导出报表与日志，搜索测试口令不得出现。对于直接录入口令与环境变量引用分别登记，不能用“只存变量名”证明直接录入口令加密。
4. 从连接器详情运行日志将每页调100条，读第1、2页至全部；对本次至少125条记录核对总数、首末时间、连接器/井眼、源事件、接收/解析/隔离/补拉计数、版本与计算任务。源账本随机选成功和失败各5条，逐条反查完整链。
5. 到系统运行配置检查日志留存天数及回读值；若前端缺入口，登记配置管理缺失，由管理员提供实际生效策略。低于90天的配置应拒绝或按最低90天生效，不能悄悄接受短保留。
6. 有真实90天记录时，只读查询本次工程最早时间、89/90/91天分组及清理前后记录；无历史时使用独立验收库副本、固定UTC基准t0，建立本次边界记录，然后启动与正式相同的日志清理作业。分别以配置90和配置1运行独立副本，记录有效天数及哪些记录保留。清理谓词须严格“创建时间<t0−有效天数”，精确90天应保留。管理员提供作业名、配置、时钟、记录ID、清理前后查询；没有实际同一清理作业证据则本项未执行，不以自编DELETE替代系统功能。
7. 查工程范围限制：以只授权本测试井组的账号查看连接器日志，不应返回其他工程。此处不修改现有用户授权，使用验收专用账号。结束后停用源和连接器，按AC01本次ID清单物理清理测试凭据、日志与副本，保留脱敏证据。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 密文特征只读查询及脱敏响应 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/credential_check.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/connector_redacted.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/credential_connection.png` | TXT仅connector_id、encrypted_prefix(1/0)、stored_length、两次密文是否不同(布尔)及查询时间；JSON为页面配置回读的脱敏副本；PNG为实际连接成功 | 第2步在授权MySQL客户端执行限定ID查询，复制SQL及这3列返回至TXT；管理员比较两次密文只回报布尔。Network回读去凭据后另存JSON，实际连接成功截图。不得保存完整密文/口令/连接串/密钥。 |
| 125条以上分页日志及追溯链 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/runs_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/runs_page002.json`；工作簿IO07追溯表 | JSON含真实页码/总数/记录；追溯表每源事件一行：源账本行、日志ID、连接器/井眼、计数、正式版本、计算任务/终态；成功/失败各5条 | 详情每页100条，Network复制第1、第2页，超过200继续递增；Calc合并并去重日志ID核对总数，随机源事件逐一反查填链，缺环留空登记。 |
| 90天策略/清理作业原件 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_policy.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_before.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_job.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO07/retention_after.txt` | policy为配置值/有效天数；before/after为限定本轮记录ID、created_time、距固定t0天数、是否存在；job为实际系统作业名/版本、执行时钟、起止/状态/删除数 | 配置保存并刷新后复制回读；验收库管理员按③节在独立副本运行同一清理作业，交付前后查询文本/返回及作业真实日志。配置90与1分两轮时文件名前加days90_、days1_。无实际作业输出则未执行，不能自编DELETE。 |
| 加密、日志及留存核对表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，IO07主表及IO07留存表 | 凭据方式、特征/可用/泄露检查；分页总数/链完整数/越权数；每轮t0 UTC、配置/有效天数、89/精确90/91天记录ID、前后存在(1/0)、观察时长/副本模拟标记 | 从上面原件填表；主表给泄露命中数、追溯缺环数、边界保留不一致数及实际观察天数。实际保存90天与日期边界策略试验分别判定；未具备记录不写90天通过。 |

## ⑤ 结果分析

- 直接口令加密存储且可用于连接、页面与日志不泄露、运行记录完整可追溯才通过对应安全项；掩码或enc前缀单独不能证明整个加密链路。
- 生效保留≥90天，精确89/90天保留、91天按策略清理，低配置不低于90天。日期副本只能证明留存/清理策略，实际连续保存90天须有真实日期记录，两者分别判定。
- 缺分页、源事件无法关联、跨工程可见、保留配置缺失或只用短测外推90天均不能判全部安全与日志要求通过。
