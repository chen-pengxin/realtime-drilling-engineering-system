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

- IO01表按接口列`连接器/井眼ID、协议、源文件、源点数、接收、解析、重复、隔离、新增、正式点数、MD范围、字段差、版本、心跳、物理设备/实际端点、判定`。
- `test_data/results/IO/IO01/`保存配置回读、源账本/源表COUNT、正式轨道下载、运行日志及脱敏HAR；文件源工作副本位于`results/IO/live/`，SQLite位于`results/IO/source.sqlite`。
- 无现场端点、无硬件或无对应入口逐项填未执行/不通过；不产生“全接口通过”占位结论。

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

- IO02表按接口记录`运行号、起止UTC、预热、正式时长、源条数、正式条数、断流、重连、崩溃、功能失败、24h增长率、最大滑动增长、判定`。
- `test_data/results/IO/IO02/`保存`本轮运行号_source.jsonl`、`resources.csv`及其他协议原始源账本；每小时功能检查在IO02工作表中逐项登记，AC14引用同一原件。
- 日志从各连接器详情按100条一页读取至末页，记录分页总数、首末时间和连续事件范围，不只保存最后一屏。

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

1. 从IO02按每接口正式t0～t1筛出合法唯一源事件，记录应到数N、event_id、MD、三字段及发送/提交时间，排除预热但保留发送失败事件。
2. 从该井眼下载完整正式轨道，以本轮MD范围筛选；连接器日志按页取全，汇总received_count、parsed_count、isolated_count、duplicate_count、record_count及业务版本。批次计数仅作核对，分母以源账本唯一事件为准。
3. 在Calc以MD及来源关联键匹配源和接收表，逐行检查MD/I/A及时间；对缺失、重复、值不一致分别标记。即使系统日志完整率100%，仍需独立逐行对账。
4. 计算`完整率=正式有效落库且字段一致的唯一事件数/N`。解析率按“合法源报文成功解析数/已到达的合法源报文数”计算；丢失未到达记录不能同时从完整率分母剔除。报文含多点时先登记报文—测点映射，不混用报文数与点数。
5. 若接口有系统向源端发送和ACK功能，按同一事件核对发送、远端收到、远端提交/ACK三层计数；界面未提供发送功能时登记方向未具备，不用下载CSV当作远端接收。
6. 在IO03记录每接口独立分子、分母、失败原因和比例，再给总体。禁止以大流量接口的平均比例掩盖另一接口不达标。

## ④ 结果展示

- IO03表列`协议、运行号、源合法报文数、源唯一点数、到达合法报文、解析成功报文、正式一致事件、缺失、重复、错误值、完整率、解析率、判定`；异常行记录event_id/MD及证据位置。
- `test_data/results/IO/IO03/`保存源—正式数据对账表和接收原始下载；连续运行原账本引用IO02，不重跑数据替代。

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

1. 确定三个系统时点：t0为数据实际到达接收端，t1为正式版本事务提交完成，t2为关联计算已触发/入队。源端发送时间仅作传输段参考，不当到达时间。
2. 从运行日志详情及脱敏响应获取逐记录计时、`持久化及计算完成时间戳`、版本和自动任务关联；记录字段代表的范围。日志只有批次P95时还需原始样本或明确样本分母，不据此假设每条都有完整证据。
3. 对每条计算`入库秒=(t1−t0)/1000`、`触发秒=(t2−t0)/1000`，主指标取二者较大值。若系统给出包含实际计算完成的更长完整时间，单列其范围；计算完成时间不代替“已触发”状态证明。
4. 对照正式测点和任务清单检查“触发”确实存在，不只是写了消息文本。无t0/t1/t2的条目记计时缺失；负耗时先检查时钟，不改成0。
5. 按接口排序有效样本，P95为第`CEILING(0.95×n;1)`个值，同时记录最大值、超2 s数、超5 s数和缺时点数。保留完整样本，再与页面统计核对。

## ④ 结果展示

- IO04表列`协议、event_id/MD、接入记录、版本、任务、t0/t1/t2、到入库秒、到触发秒、主耗时、时钟偏差、计时范围、是否完整`；统计区列N、最大、P95、超2/5秒与缺失数。
- `test_data/results/IO/IO04/`保存逐事件原始计时与自动任务关联证据；源账本引用IO02。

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

1. 记录正常CONNECTED/心跳、源游标、最后MD和时间字段配置。SQLite/SQLServer勾选“按时间字段补拉缺失时段”，源表保留全部行；先确认正常增量可用。
2. TCP源仅断开本次已连接socket但继续监听，记录t断，源账本继续记录后续点；30 s内保留监听可接受新连接。记录系统发现断链、每次重连尝试及成功时刻t连。若关闭监听30 s，另记恢复可达时刻t恢复，不能把不可达时间隐藏到重连指标之外。
3. 串口断开本次测试接收链路后恢复，数据库停止本次源服务/撤销测试连接再恢复，HTTP关闭本次源端19071监听后恢复。每种故障记录实际断开/恢复的对象和时间；不得用点击连接器停用/启用冒充自动重连。
4. 每种接口做3次，记录从链路断开到重连成功，以及源恢复可达后到成功两种时长。自动重连若超过10 s按原指标登记不通过，不能只报告第二段来掩盖第一段。
5. 对支持补拉的源，核对30 s缺失的3条事件最终均只写入一次、时间/MD正确、补拉计数与源账本一致。普通无历史TCP/串口若未提供回放协议，补拉记不适用并说明协议能力，不判已实现补拉。
6. 断线期间检查另一正常接口持续接入；连接器异常写入数据异常日志且有系统处理措施，恢复后状态与心跳继续，告警记录不混入连接器故障。

## ④ 结果展示

- IO05表列`协议、故障轮次、断开对象、t断、t恢复、t发现、重试时点、t连、断开至重连秒、恢复至重连秒、缺失事件、补拉条数、重复/丢失、其他接口状态、判定`。
- `test_data/results/IO/IO05/`保存源端故障日志、状态录屏、系统重连记录和补拉前后轨道对账。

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

- IO06表每条记录`序号、原字段、预期类型、实际类型、隔离标记、系统措施、正式是否存在、后续正常点、确认前后状态、证据路径`；时间表列`事件、两源原时间、归一时间、偏差秒、边界、处理动作`。
- `test_data/results/IO/IO06/`保存源原帧、4类隔离详情、正式轨道和时间对齐响应；归一前的源时间必须保留。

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

- IO07表记录`连接器、凭据方式、密文特征、两次密文是否不同、功能连接成功、页面/日志泄露、分页总数、追溯链、配置/有效留存天数、89/90/91天保留结果、实际观察时长、判定`。
- `test_data/results/IO/IO07/`保存脱敏请求/响应、只读查询布尔结果、分页与清理作业证据，不保存真实口令、密钥、完整密文或包含凭据的HAR。

## ⑤ 结果分析

- 直接口令加密存储且可用于连接、页面与日志不泄露、运行记录完整可追溯才通过对应安全项；掩码或enc前缀单独不能证明整个加密链路。
- 生效保留≥90天，精确89/90天保留、91天按策略清理，低配置不低于90天。日期副本只能证明留存/清理策略，实际连续保存90天须有真实日期记录，两者分别判定。
- 缺分页、源事件无法关联、跨工程可见、保留配置缺失或只用短测外推90天均不能判全部安全与日志要求通过。
