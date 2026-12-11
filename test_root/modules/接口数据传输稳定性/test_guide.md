# 接口类型、接收、发送与增量读取

## ① 测试数据

- `test_data/formats/survey_wits0.wits`：31点WITS Level 0；`test_data/formats/survey_level1.lis`：同31点Level 1二进制记录。MD0～300 m，井斜0～30°、方位10～25°，m/deg、网格北且收敛角0°。
- `test_data/formats/survey_witsml141.xml`、`survey_witsml20.xml`：同轨迹WITSML XML。轨迹UID为TEST-TRACK，井UID为TEST-WELL，井眼UID为TEST-BORE，2.0 UUID为00000000-0000-4000-8000-000000000001。
- `test_data/transport/{baseline,stage1,stage2,stage3}.{csv,xlsx}`：分别1、2、3、4点，逐步增加MD100、110、120 m；工作表名survey。`source.sqlite`含100条，MD100～199 m，字段`event_id,observed_at,md,inclination,azimuth`。
- `test_data/transport/valid10000.jsonl`含10000条互异事件，MD100～10099 m、井斜10°、方位20°；固定时间仅用于离线数据核对，实时回放必须改为发送时当前UTC，不能因旧时间触发质量隔离。
- 负例：错误端口、关闭的串口、错误WITSML UID、不存在的数据表及损坏XML，均只使用本次测试连接器。

## ② 测试环境

- 待测项目`realtime-drilling-engineering-system`三服务、MySQL Community、Chromium可见页面及Network。
- Python虚拟环境及现有pytest：TCP socket、POSIX伪串口、SOAP、ETP、SQLite、文件轮询读写；不另存测试脚本。
- 物理串口收发需一对串口或USB串口环回，8N1、9600 baud、无流控；伪串口通过不替代物理串口结果。
- SQL Server Developer Edition用于非生产测试，Express也可用于其许可范围；ODBC Driver 18及`pyodbc`用于直连。MySQL不是SQL Server替代品。
- WITSML现场验证使用已授权测试Store/ETP服务及测试账号；若没有该端点，本地SOAP/ETP协议测试单列，现场连接项记未验证。

## ③ 实操方法

1. 所有命令从本项目根目录执行，先运行`./deploy/local.sh status`；三服务未运行时按防碰模块首章启动，禁止重新初始化非空库。浏览器新建独立工程`TEST_GUIDE_IO_20261211`，创建本次接入井及主井眼，以baseline文件建立初始实钻版本，保存工程/井/井眼ID。
2. “基础功能→实时数据接入”应只有“连接器配置”“数据异常日志”两个页签。连接器新增时名称加本次前缀，所属井和井眼仅选本次对象；默认m/deg、网格北、轮询1 s、读取超时5 s、每批500条、乱序窗口0 m。记录初始DISABLED状态后启用。
3. 先执行本地协议与数据库读写回归，所有源为测试临时文件/表：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   mkdir -p test_root/test_data/results/transport
   (cd algorithm-server && .venv/bin/python -m pytest tests/test_connector_pull.py tests/test_connector_push.py tests/test_connector_stream.py tests/test_wits_lis.py tests/test_witsml_store.py tests/test_witsml_etp.py tests/test_connector_file_polling.py tests/test_connector_acceptance_synthetic.py -q -o junit_family=xunit1 --junitxml=../test_root/test_data/results/transport/protocol-junit.xml)
   ```

4. TCP可见页面验证：新终端运行以下源端，监听127.0.0.1:19070，等待本次连接器连接，再按1 s间隔发送31个WITS帧；不接收正式设备数据。

   ```bash
   PYTHONPATH=algorithm-server algorithm-server/.venv/bin/python - <<'PY'
   import csv,json,socket,time
   from datetime import datetime,timezone
   from pathlib import Path
   from app.adapters.wits_ascii import encode
   root=Path('test_root/test_data');rows=list(csv.DictReader((root/'formats/survey_csv.csv').open(encoding='utf-8-sig')))
   log=root/'results/transport/tcp_source.jsonl'
   with socket.socket() as server,log.open('w') as f:
       server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
       server.bind(('127.0.0.1',19070));server.listen(1);print('listening 19070',flush=True)
       conn,_=server.accept()
       with conn:
           for i,r in enumerate(rows):
               point={k:float(r[k]) for k in ['md','inclination','azimuth']}
               raw=encode([point],{})
               started=time.perf_counter();conn.sendall(raw)
               f.write(json.dumps(dict(seq=i,md=point['md'],sent_at=datetime.now(timezone.utc).isoformat(),bytes=len(raw),sendall_s=time.perf_counter()-started))+'\n');f.flush();time.sleep(1)
       print('source sent 31; this is not a business ACK')
   PY
   ```

   页面新增WITS TCP，地址`tcp://127.0.0.1:19070`，项码0708/0713/0715。因输出WITS校正方位需按源端定义配置，本样例收敛角为0°，设真北并在本次井元数据填收敛角0°。启用后检查真实心跳、每轮运行日志及正式测点；已有baseline的MD0应去重1条，本次新增30条，最终轨迹共31点。源端`sendall`成功只证明本机链路写出，不等于系统提交。
5. 串口：源端连接对应发送串口，以9600/8N1发送`formats/survey_level1.lis`；页面新增“串口”，填算法服务可访问的接收设备路径，线格式WITS1。检查31点、单位、井眼映射及分包读取。没有物理设备时保留第3步伪串口结果，物理项记未验证。
6. 文件轮询：在本项目`test_root/test_data/results/transport/live_files/`复制stage1文件。终端执行`algorithm-server/.venv/bin/python -m http.server 19071 --bind 127.0.0.1 --directory test_root/test_data/results/transport/live_files`。页面CSV/Excel选择HTTP文件列表，分别填写`http://127.0.0.1:19071/survey.csv`、`http://127.0.0.1:19071/survey.xlsx`，每个连接器绑定不同测试井眼。先读取stage1，再用stage2、stage3的内容原子替换live文件，每次等待版本更新，不能同时启用两个源写同井眼后将去重误判漏数。静态批量文件另在工程项目管理多选导入，不能把目录轮询与批量上传混为一项。
7. WITSML XML轮询：同一HTTP源目录放两份XML，页面分别新增1.4.1/2.0、协议XML_HTTP、填对应URL及UID；检查31点。现场Store 1.4.1选择SOAP并填测试井/井眼/轨迹UID；2.0选择ETP12并填测试对象完整URI。保存源方提供的endpoint、UID、URI及版本于脱敏参数表，再启用并核对源端/系统测点。XML_HTTP成功不等于SOAP或ETP成功。
8. SQLite：把`source.sqlite`复制为本次可变工作源，不修改静态原件。源必须位于算法服务授权的`DRILLING_SQLITE_ROOT`或其当前配置允许目录；若该根不含本项目测试目录，先在独立测试启动配置将根设为本项目`test_root/test_data/results/transport/`，不放宽正式实例目录权限。页面地址填`sqlite://`加绝对工作源路径、表survey、MD字段md、井斜inclination、方位azimuth、时间observed_at；分批读取100条后再次读取，检查无新增重复点。
9. SQL Server：在已授权的免费测试实例建立专用数据库，使用环境变量提供完整ODBC连接串。执行现有验证工具，该工具随机建表并在finally删除：

   ```bash
   (cd algorithm-server && .venv/bin/python tools/verification/verify_sql_server_connector.py)
   ```

   命令启动前在当前终端设置`DRILLING_SQLSERVER_TEST_CONNECTION`，包含`DRIVER={ODBC Driver 18 for SQL Server};SERVER=已核验测试主机;DATABASE=独立测试库;UID=测试账号;PWD=测试口令;Encrypt=yes;`；主机、证书和凭据从测试实例连接信息复制，不填写占位符执行。浏览器新增SQL Server，填同一测试连接、字段映射，确认真实接入。无实例记未验证。
10. 双向核对：本地`test_connector_push.py`验证各受支持方向的源端接收与写回；SQLite/SQL Server要求COMMITTED且源表读回一致；TCP/串口要求对端抓到字节并解码一致，有业务ACK时另计ACK；CSV/Excel反向为生成交换文件，不能算远端送达。页面当前若无发送入口，记录界面发送功能未提供，不编造“点击发送”步骤。
11. 每种负例使用本次独立连接器，触发一次读取后核对异常内容及恢复；停止源端、停用本次连接器。先删除本次任务、异常、运行日志与文件关联，再按本次ID删除井眼/井/井组/区块；核对关联记录为0。SQL Server临时表、工作SQLite文件及源端进程也必须清理，保留本地结果文件。

## ④ 结果展示

- `test_data/results/transport/protocol-junit.xml`：协议测试逐项PASS/FAIL/SKIP和实测属性；不把SKIP计通过。
- `interfaces.csv`：`type,protocol,endpoint_without_secret,connector_id,wellbore_id,source_records,received,parsed,committed,sent,remote_received,acknowledged,delivery,version_id,physical_device,pass`。
- `tcp_source.jsonl`、源端读回记录、系统下载CSV、脱敏HAR及连接器详情截图放入同目录`interfaces/`；SQL Server日志包含`cleanup=PASS`才结束该次验证。

## ⑤ 结果分析

- WITS Level 0 TCP、Level 1串口、WITSML 1.4.1/2.0、CSV/Excel、SQL Server/SQLite逐类真实读写成功，记录数及全部字段一致。不得以协议单元测试替代现场连接或物理设备验证。
- 重放不新增重复测点；每连接器只能向指定井眼写入，不串井、不混合文件轨迹。无效地址或格式明确失败，其他源继续运行。
- GENERATED、TRANSPORT_SENT、远端COMMITTED、业务ACK分别记录；不能把生成文件或TCP发送成功算收发对账完成。任一未验证类型使“全部接口类型完成”不成立。

# 连续72小时运行与内存增长

## ① 测试数据

- `test_data/transport/valid10000.jsonl`作为字段模板，不原样重复事件。用当前UTC、新事件ID和严格递增MD生成72 h连续流，10 s一条，共25920条；额外30 min预热180条不计正式时长。
- 防碰模块共用`test_data/network/W000.csv`及W001～W050，51口井、各2001点；持续输入MD从2001开始，井斜60°、方位3°，不得把MD100的模板直接追加在MD2000之后。
- 各接口分别连续运行72 h；用多口独立测试井承载，不能共用同井眼造成来源冲突。数据库/文件源各自保留完整源账本。

## ② 测试环境

- 当前本项目三服务、MySQL、Chromium、Python`psutil`；免费SQLite作可持久回放源，其他接口使用首章已验证的测试源。
- 电脑接电、关闭系统自动睡眠，禁止定时重启服务；所有时间戳UTC记录，报告展示Asia/Shanghai。
- 资源采样覆盖算法/Java/前端进程树及当前浏览器渲染进程；从`.local-runtime/services.json`读取受管进程PID，不采集其他项目进程。

## ③ 实操方法

1. 新建本次SQLite源并装入W000的2001点，命令拒绝覆盖已有工作源：

   ```bash
   algorithm-server/.venv/bin/python - <<'PYINIT'
   import csv,hashlib,sqlite3
   from pathlib import Path
   from datetime import datetime,timezone
   root=Path('test_root/test_data');out=root/'results/transport';out.mkdir(parents=True,exist_ok=True)
   source=out/'soak.sqlite';assert not source.exists(),'工作源已存在，使用独立轮次，禁止覆盖'
   baseline=root/'network/W000.csv'
   rows=list(csv.DictReader(baseline.open(encoding='utf-8-sig')));assert len(rows)==2001
   now=datetime.now(timezone.utc).isoformat()
   with sqlite3.connect(source) as db:
       db.execute('CREATE TABLE survey(event_id TEXT PRIMARY KEY,observed_at TEXT,md REAL UNIQUE,inclination REAL,azimuth REAL)')
       db.executemany('INSERT INTO survey VALUES(?,?,?,?,?)',[(f'BASE-{i:04d}',now,*[float(r[k]) for k in ['md','inclination','azimuth']]) for i,r in enumerate(rows)])
   print('source',source.resolve(),'baseline_sha256',hashlib.sha256(baseline.read_bytes()).hexdigest())
   PYINIT
   ```

   将`TEST_SOURCE_SQLITE`设置为命令输出的绝对路径；其目录须满足首章SQLite授权要求。在可见页面绑定本次独立井眼，首次读取2001点，确认正式轨迹末点MD2000，再开始追加。记录来源哈希、起点版本及连接器ID。自动防碰、弹窗、声音、50邻井与三项扫描保持开启。
2. 新终端运行以下源端追加器；先将`TEST_SOURCE_SQLITE`设置为首章授权的工作源绝对路径，指向本项目`test_root/test_data/results/transport/`下新建副本。脚本拒绝项目外路径，按10 s持续新增26100条，前180条为预热：

   ```bash
   algorithm-server/.venv/bin/python - <<'PY'
   import json,os,sqlite3,time
   from pathlib import Path
   from datetime import datetime,timezone
   root=Path('test_root/test_data/results/transport').resolve()
   source=Path(os.environ['TEST_SOURCE_SQLITE']).resolve();assert source.is_relative_to(root)
   with sqlite3.connect(source) as db:
       db.execute('CREATE TABLE IF NOT EXISTS survey(event_id TEXT PRIMARY KEY,observed_at TEXT,md REAL UNIQUE,inclination REAL,azimuth REAL)')
       last=db.execute('SELECT MAX(md) FROM survey').fetchone()[0];start=max(2000,float(last or 0))
   with (root/'soak_source.jsonl').open('x') as log:
       origin=time.monotonic()
       for i in range(26100):
           due=origin+i*10;time.sleep(max(0,due-time.monotonic()))
           now=datetime.now(timezone.utc).isoformat();eid=f'SOAK-{i:06d}';md=start+i+1
           with sqlite3.connect(source) as db:db.execute('INSERT INTO survey VALUES(?,?,?,?,?)',(eid,now,md,60.,3.))
           log.write(json.dumps(dict(event_id=eid,source_committed_at=now,md=md,phase='warmup' if i<180 else 'measured'))+'\n');log.flush()
       # Last input also receives a complete ten-second observation window.
       time.sleep(10)
   PY
   ```

3. 另开终端执行72.5 h资源采集。浏览器PID在Chromium任务管理器显示的本次页面进程号中读取，设置`TEST_BROWSER_PID`后运行；不以整个桌面浏览器所有标签的合计内存代替本页：

   ```bash
   algorithm-server/.venv/bin/python - <<'PY'
   import csv,json,os,time,psutil
   from pathlib import Path
   from datetime import datetime,timezone
   root=Path('test_root/test_data/results/transport');state=json.loads(Path('.local-runtime/services.json').read_text())
   ids={k:v['pid'] for k,v in state.items()};ids['browser']=int(os.environ['TEST_BROWSER_PID'])
   identities={k:psutil.Process(pid).create_time() for k,pid in ids.items()}
   with (root/'soak_resources.csv').open('x',newline='') as f:
       w=csv.writer(f);w.writerow(['utc','elapsed_s','component','pid','alive','rss_tree_bytes','child_count','error'])
       start=time.monotonic()
       while time.monotonic()-start<=261060:
           now=datetime.now(timezone.utc).isoformat()
           for name,pid in ids.items():
               try:
                   p=psutil.Process(pid);assert p.create_time()==identities[name],'PID reused'
                   processes=[p,*p.children(recursive=True)];rss=sum(x.memory_info().rss for x in processes if x.is_running())
                   w.writerow([now,time.monotonic()-start,name,pid,True,rss,len(processes)-1,''])
               except (psutil.Error,AssertionError) as e:w.writerow([now,time.monotonic()-start,name,pid,False,'','',type(e).__name__])
           f.flush();time.sleep(60)
   PY
   ```

4. 首1800 s预热后记录正式开始时刻，持续≥259200 s。每小时页面执行连接器详情→数据异常日志→实时大屏→防碰井对→导出，检查最新事件确实入库且触发计算。记录功能心跳，不能只用进程存活代替功能正常。
5. 每次事件通过连接器日志、源账本、正式测点和防碰任务对账，按本次ID导出全部运行日志分页，单页100条直到最后一页。不要用现有5 min临时Console观察器承担72 h留存。
6. 计算24 h增长：对各组件从正式起点起的每个滑动24 h窗口取首尾RSS，`growth=(end/start−1)×100%`；也检查0～24、24～48、48～72 h三个完整区间，分别报告主进程树、浏览器页和组件总和。
7. 达72 h后停用测试连接器、停止源追加与采样，导出所有结果，再删除本次业务对象、源副本及运行期临时文件。记录每种接口实际时长；未实际长跑的协议单列未完成。

## ④ 结果展示

- `test_data/results/transport/soak_source.jsonl`：源端逐条事件、MD、提交时间及预热/正式阶段。
- `soak_resources.csv`：每分钟进程身份、存活、进程树RSS和子进程数；`soak_events.csv`：`event_id,connector_id,received_at,version_id,computation_task_id,status`。
- `soak_checks.csv`：每小时功能操作及实际结果；`soak_summary.csv`：每接口运行时长、断流、崩溃、功能失败、各24 h内存增长、完整率和解析率。

## ⑤ 结果分析

- 每个要求接口实际连续≥72 h、无中断/崩溃/功能失效，进程身份未替换；每组件及总和每个24 h窗口RSS增长≤5%。浏览器JS堆与系统RSS分别记录，不混算。
- 源空闲10 s是预定发送间隔，超出发送计划而无数据/处理记录才记断流；漏采样或事件缺对账记证据不足，不能默认通过。
- 重启后重新计时，不能拼接多次短测；短测外推、仅一类接口长跑、只检查主进程内存均不能证明全部接口稳定性达标。

# 收发对账完整率与解析成功率

## ① 测试数据

- `test_data/transport/valid10000.jsonl`10000条唯一合法源事件；正常集全部合法，异常集使用`quality7.json`并单列，不能把主动注入非法记录混入正常解析率分母。
- `test_data/transport/source.sqlite`前100条用于小批量预核对；边界包括每批1、500、2000条和两批之间重复回放。
- 数据重复以本次源事件ID/源主键和MD、字段摘要识别；不同有效来源同MD冲突必须单列，不当作成功去重。

## ② 测试环境

- 首章已验证各接口源、Chromium运行日志和正式测点下载；Python标准库CSV/JSON与SQLite。
- 本项目Java日志分页接口、接入提交记录和源端接收确认；只读MySQL查询核对版本ID和测点数量。

## ③ 实操方法

1. 为每种接口固定一口独立测试井眼，发送10000条当前时间有效事件；源端保存`source_event_id,source_md,payload_sha256,sent_at`。记录服务接收报文数及合法记录数，不将“报文数”和“测点数”互换。
2. 分别用批量1、500、2000读取配置；每批都记录源端条数、系统接收、解析、提交及业务ACK。再次发送100条已提交事件，检查重复统计增加、正式轨迹不增加重复点。
3. 下载最终正式轨迹，按事件ID或源端主键映射的MD集合对账；检查每条井斜、方位、单位转换和井眼归属。保存缺失、额外、字段不一致的完整列表，不只比较总数。
4. 逐页导出本次连接器运行日志，`pageNum`由1递增、`pageSize=100`直至获取`total`全部记录；请求地址从浏览器Network当前运行日志GET复制，保留`wellGroupId`。日志分页失败必须记录，不能把第一页当全部。
5. 计算正常集：`完整率=正确提交的唯一合法源事件数/源端应送达唯一合法事件数×100%`；`报文解析成功率=可成功完整解析的合法报文数/收到的合法报文数×100%`。多测点报文同时保存记录级解析率，不能只报更高的一项。
6. 对反向传输，对端读回并匹配源端payload；无业务ACK时通过对端持久化记录证明送达，只有TRANSPORT_SENT时完整率项记未验证。异常集另列隔离正确率，不纳入正常解析率稀释失败。
7. 保存收发差异，停用本次源并物理删除新增业务关联。

## ④ 结果展示

- `test_data/results/transport/reconciliation.csv`：`protocol,source_event_id,md,sent,received,parsed,committed,remote_committed,values_match,duplicate,missing,extra`。
- `completeness.csv`：`protocol,unique_expected,unique_correct,completeness_pct,valid_frames_received,valid_frames_parsed,parse_success_pct,duplicates,isolated,unknown_delivery,pass`。
- `reconciliation/`保存源账本、系统导出、对端读回及脱敏日志分页响应。

## ⑤ 结果分析

- 完整率≥99.5%、合法报文解析率≥99.9%；10000个唯一应送事件至少正确提交9950条。解析率分母按实际合法报文数计算，不强行按10000测点计算。
- 同时要求记录字段、单位及归属正确；数量相同但值错、串井或多一条少一条抵消均不合格。
- 未知送达、日志不全、异常未分组或没有源端账本时不得判通过。达到容许损失率仍须逐项列出所有丢失记录。

# 数据到达到入库并触发计算的传输实时性

## ① 测试数据

- `test_data/transport/valid10000.jsonl`正常回放集，发送时更新当前时间、事件ID，单井MD递增；测试井眼基线MD不得大于待回放起点，使用新井眼避免全部被判乱序。
- 稳态测试至少1000个合法事件，1 s间隔；批量压力500/2000条另列。与防碰全网5 s指标分别计时。

## ② 测试环境

- 本项目连接器、业务事务及自动化事件/作业；Chromium运行日志、Network；Python统计分位数。
- 系统UTC时钟同步；进程内时间用单调时钟，跨主机记录实际时钟误差。

## ③ 实操方法

1. 本次连接器开启1 s轮询、500条批次，后台自动防碰开启；记录系统实际接收时间字段，不把源端生成时间当“到达系统”。
2. 发送1000个合法新事件，对每条捕获`received_at`、正式版本事务提交时间、自动化事件提交时间、计算作业创建/唤醒时间及算法开始时间。关联键为事件/版本/任务ID，禁止靠最接近时间猜配。
3. `传输链路耗时=max(正式提交时刻,计算触发提交时刻)−received_at`；另报接收到算法开始、接收到最终状态可见耗时。事务回滚及未触发任务标失败，不填0。
4. 保存原始日志后用Python排序合法有效耗时，P95采用nearest-rank，索引`ceil(0.95*n)−1`；同时计算最大值、超过2 s数、超过5 s数及计时缺失数。批量压力和后台规划并发各重复，单独分组。
5. 页面打开本次连接器详情，核对显示的平均、P50/P95与同一统计口径；若页面只有批次聚合，报告保留逐事件外部账本，不能由平均值恢复不存在的尾延迟。
6. 导出结果，停用源及连接器并清理新增事件与作业关联。

## ④ 结果展示

- `test_data/results/transport/latency.csv`：`protocol,event_id,run_id,received_at,survey_committed_at,trigger_committed_at,algorithm_started_at,latency_ms,queue_ms,timing_valid,status`。
- `latency_summary.csv`：`protocol,load,count,max_ms,p50_ms,p95_ms,over_2000,over_5000,missing_timing,pass`；原始日志放入`latency/`。

## ⑤ 结果分析

- 附件要求“到达至入库并触发计算≤2 s（P95≤5 s）”两条件分别报告：逐事件上限≤2000 ms且P95≤5000 ms。前者更严格，不能只满足P95就判整项通过。
- 如验收方将2 s定义为其他统计量，必须先取得明确口径再按该口径重算；本指南不自行放宽。
- 缺起点、跨主机未授时、只计解析耗时、仅入库而没有触发计算或计算失败均不满足完整链路验收。

# 断线10秒内重连与缺失时段补拉

## ① 测试数据

- `test_data/transport/valid10000.jsonl`按顺序分为0～99、100～119、120～199三段；中间20条在链路断开期间生成。
- 可补拉源：本次SQLite/SQL Server时间字段`observed_at`、WITSML保留历史快照；不可补拉对照：不提供重放的TCP源。两者分别判定。
- 故障包括对端主动关闭、临时拒绝连接、数据停发而TCP未关、源进程重新启动；各10次。

## ② 测试环境

- 本项目连接器、Python源端socket/SQLite、Chromium详情和日志；现场测试源端管理员控制其独立测试端口。
- 断线注入限定测试源，不停止正式数据库、不修改主机全局防火墙，不干扰其他工程。

## ③ 实操方法

1. 在可见页面启用本次连接器，接收前100条并核对正式版本；保存当前游标、心跳、源端最后提交时间和系统最后接收时间。
2. TCP对端调用关闭已建立连接，立即记录实际close时刻；其他协议停止本次源服务或测试端口。保持源数据生成，中断3 s后恢复同地址源服务。另测源服务连续可用而旧socket不再发数据的情形。
3. 记录系统探测断链、开始重连、连接成功、收到首条新数据和再次正式提交的时刻；分离`断链到重连`与`源恢复可用到重连`，不能把源端恢复后耗时代替完整断链耗时。
4. 对SQLite/SQL Server配置时间字段、开启断线补拉；WITSML保留轨迹对象历史/滚动快照。源恢复后保留中间20条，核对系统补回全部，重复回放不重复提交。
5. 不提供重放的TCP源明确记录断线期间未到达20条不可补回；若需要该能力，源端实现重放/持久化确认后再验收，不能声称本机收件箱补回从未接收的帧。
6. 各故障10次，记录最大值、重连次数与缺口；长离线超过10 s样例也保留，区分源不可用和系统未重试，但按附件全时限记录未达标。
7. 导出源端账本及日志，恢复测试连接器有效配置，结束后停用并清理。

## ④ 结果展示

- `test_data/results/transport/reconnect.csv`：`protocol,fault,run,disconnected_at,detected_at,source_available_at,reconnected_at,first_received_at,first_committed_at,total_reconnect_s,after_available_s,missing_expected,backfilled,duplicates,pass`。
- `reconnect/`保存源端关闭/恢复日志、游标前后、补拉范围及缺口列表。

## ⑤ 结果分析

- 每次链路断开到自动重连≤10 s，逐次检查而非只看平均。未检测静默失联或重连后仍不能接收属于失败。
- 源端支持历史查询/重放时缺失区间全部补回且去重正确；不支持时如实记能力限制，不把不可恢复数据算通过。
- 主动close通过不能代替静默黑洞网络结果；各故障类型独立判定，未做现场网络故障记未验证。

# 四类数据异常自动隔离与多源时间戳对齐

## ① 测试数据

- `test_data/transport/quality7.json`7条：合法MD100、110、140共3条；重复110、乱序105、缺方位120、非法井斜181°的130共4条异常。预期见`quality_expected.json`，异常数各1。
- 时间边界500、1000、1001 ms，两个源同一井眼同一测点；1000 ms应允许，1001 ms应标记并隔离。真实发送使用同一采集事件基准时间，不把传输排队延迟混为授时误差。
- 连接器异常另设关闭端口；与数据异常、三类工程告警分开，不混入防碰告警记录。

## ② 测试环境

- 本项目Python质量服务、Java持久隔离及Chromium“数据异常日志”；现有`test_connector_acceptance_synthetic.py`、`RealtimeQuarantineTest`、`RealtimeTimestampAlignmentTest`。
- 多源源端使用同一免费NTP/chrony或操作系统授时服务；测试机读取授时偏移，真实设备另取其授时日志。缺时间戳格式不能证明多源1 s对齐。

## ③ 实操方法

1. 准备本次独立井眼并设乱序窗口0 m；逐条发送quality7，不在发送前排序或删除异常。异常后继续发送MD140，观察程序持续运行。
2. 运行质量和时间边界本地回归：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   (cd algorithm-server && .venv/bin/python -m pytest tests/test_connector_acceptance_synthetic.py tests/test_connector_quality_metrics.py tests/test_database_invalid_row_cursor.py -q -o junit_family=xunit1 --junitxml=../test_root/test_data/results/transport/quality-junit.xml)
   (cd ruoyi-java && mvn -pl ruoyi-admin -am test -Dtest=RealtimeQuarantineTest,RealtimeTimestampAlignmentTest -Dsurefire.failIfNoSpecifiedTests=false)
   ```

3. 页面检查“数据异常日志”4条异常，逐条核对类型、井眼层级、原始内容、原因、自动处理措施、状态、时间。预期措施是隔离并阻止进入正式轨迹，重复注明去重；不能要求操作者手工补写处理措施。
4. 下载正式轨迹核对仅MD100/110/140新点，缺项和非法值不能被自动补0，乱序不能被静默覆盖。原始异常保留在隔离记录；MD140已正常提交且能触发后续计算。
5. 在两个本次时间源发送同一测点事件，分别设置源B相对源A偏移500/1000/1001 ms；每次新事件和独立流标识，确认前两次接受、第三次隔离并保留实测偏差。读取源端授时日志，比较相同事件，不比较不同采样时刻。
6. 关闭测试端口产生连接器异常，确认其类型CONNECTOR，与数据异常DATA及工程告警记录分离。点击异常“确认已阅”，只改阅读状态，自动处理措施及隔离原件仍在。
7. 保存质量响应、正式测点和隔离记录，清理新增测试数据及关联。

## ④ 结果展示

- `test_data/results/transport/quality.csv`：`source_row,md,expected_type,actual_type,raw_payload_present,processing_action,status,committed,wellbore_path`。
- `alignment.csv`：`event_id,source_a_time,source_b_time,measured_skew_ms,expected_isolated,actual_isolated,clock_offset_ms,pass`。
- `quality-junit.xml`及JavaSurefire报告副本、页面截图、正式轨迹下载放入`quality/`。

## ⑤ 结果分析

- 四类各1条自动标记与隔离、正式新增3条、异常后继续处理；任何异常污染正式轨迹、静默丢失原件、手工填写措施或导致进程中断均不合格。
- 实测同事件多源对齐误差≤1 s；1001 ms的故障样例必须隔离并说明原因。合成时间边界通过只证明软件规则，真实设备授时仍须实测。
- 连接器异常、数据异常与防碰/预测/偏离再规划告警分离，已阅不等于数据已修复或告警已解决。

# 接口凭据加密与90天日志追溯

## ① 测试数据

- 本次独立连接器的测试口令`test-only-credential-20261211`，不使用真实设备凭据作为输出样例；同一口令保存两次用于随机nonce检查。
- `test_data/transport/retention.csv`3个日期边界：89、90、91天；运行日志至少125条用于跨100条分页。
- 日志事件覆盖成功接收、发送失败、断线重连、补拉、重复、乱序、缺项、非法值；不对现有日志改时间。

## ② 测试环境

- 本项目Java凭据仓库、MySQL会话临时表、Chromium详情和运行日志、Maven/JUnit；免费MySQL客户端只读检查密文。
- 现有`ConnectorCredentialVaultTest`、`ConnectorCredentialPersistenceTest`、`ConnectorSendLedgerTest`；实际MySQL测试通过环境变量显式启用，临时表随会话关闭删除。

## ③ 实操方法

1. 页面给本次测试连接器填写测试口令并保存，详情只显示已配置，响应不得返回明文或密文；浏览器Network另核对列表和详情。
2. 运行现有Java验证。需要真实MySQL临时表验收时先在终端设置`RDES_CREDENTIAL_TEST_JDBC`为本机授权库JDBC地址、`MYSQL_USER`与`MYSQL_PASSWORD`；凭据交互输入且不写文档或日志：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   (cd ruoyi-java && mvn -pl ruoyi-admin -am test -Dtest=ConnectorCredentialVaultTest,ConnectorCredentialPersistenceTest,ConnectorSendLedgerTest -Dsurefire.failIfNoSpecifiedTests=false)
   ```

3. 只读查看本次连接器`credential_ref`，只登记是否以`enc:v1:`开头、是否等于口令、长度，不把完整密文或密钥导出。两次保存密文不同、正确密钥可解密；篡改密文应拒绝，缺密钥不得写明文回退。测试类提供随机nonce及篡改校验，不把页面掩码当加密证明。
4. 在本次配置副本设置日志保留90天。用MySQL客户端连接授权的测试库，在同一会话执行以下SQL；仅创建`test_guide_retention`临时表，不更新业务表。固定时钟核对与服务相同的`create_time < TIMESTAMPADD(DAY,-days,now)`谓词：

   ```sql
   SET time_zone = '+00:00';
   SET @test_now = TIMESTAMP('2026-12-11 00:00:00');
   SET @configured_days = 90;
   SET @effective_days = GREATEST(90, @configured_days);
   CREATE TEMPORARY TABLE test_guide_retention(age_days INT PRIMARY KEY, create_time DATETIME);
   INSERT INTO test_guide_retention VALUES
     (89, TIMESTAMPADD(DAY,-89,@test_now)),
     (90, TIMESTAMPADD(DAY,-90,@test_now)),
     (91, TIMESTAMPADD(DAY,-91,@test_now));
   DELETE FROM test_guide_retention
     WHERE create_time < TIMESTAMPADD(DAY,-@effective_days,@test_now);
   SELECT age_days, create_time FROM test_guide_retention ORDER BY age_days;
   SELECT COUNT(*)=2 AND SUM(age_days=89)=1 AND SUM(age_days=90)=1 AS boundary_pass
     FROM test_guide_retention;
   DROP TEMPORARY TABLE test_guide_retention;
   ```

   查询应仅有89、90天，`boundary_pass=1`。将`@configured_days`改为1，在新会话重跑，应仍保留89、90天。第2步真实MySQL测试还调用生产清理方法验证89/91天及最低90天策略；其被SKIP时不能用上述谓词实验代替生产方法验收。保存SQL输出，不修改正式日志日期。
5. 生成125条本次运行记录并在页面翻到第二页，逐页核对总数、收发方向、源事件、连接器、井眼、状态、异常、处理、时间及版本/任务关联。跨井组查询不能返回其他工程日志。
6. 对一次失败，从源账本→连接器运行→隔离→正式版本/任务或失败原因反查完整链；搜索本次服务日志和导出结果，测试明文口令不得出现。复制Surefire XML和已脱敏页面证据。
7. 删除本次凭据、连接器、测试日志、事件及临时表/文件，核对零残留；不删除正式90天日志来完成测试。

## ④ 结果展示

- `test_data/results/transport/security.csv`：`connector_id,encrypted_prefix,equals_plaintext,nonce_distinct,detail_secret_present,tamper_rejected,missing_key_rejected,plaintext_found,pass`。
- `retention.csv`：`age_days,configured_days,effective_days,expected_retained,actual_retained,cleanup_run_id`；`log_trace.csv`记录125条分页序号及完整追溯关联。
- `security/`保存脱敏响应、Maven报告、日志边界核验，不保存真实口令、密钥或完整连接串。

## ⑤ 结果分析

- 数据库存为加密密文，列表/详情/报告/日志不泄露口令，随机nonce与认证校验有效；环境变量引用只证明引用管理，须与直接录入口令加密分别检查。
- 日志保留不少于90天：89/90天保留、91天按清理策略删除；日期边界采用UTC固定基准和大于90天条件，不能因测试执行跨秒误删恰90天记录。
- 125条完整可翻页、工程范围隔离、失败可追溯才通过。临时表模拟日期只能证明清理规则，不能冒充实际持续保存90天观测。
