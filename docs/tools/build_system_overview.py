"""Build the single-page system flow and sequence; export SVGs with draw.io."""
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, ElementTree
import hashlib, json, re, unicodedata

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
OUT = DOCS / 'diagrams/system-overview-20261205'
EVIDENCE = DOCS / 'evidence/20261205-system-overview'
OUT.mkdir(parents=True, exist_ok=True)
EVIDENCE.mkdir(parents=True, exist_ok=True)
original = DOCS / '实时数据自动处理与轨迹决策流程.md'
old_files = [original, DOCS / 'SYT5435与轨迹关键问题公式对照.md', *sorted((DOCS / 'diagrams/automation-20261205').glob('*'))]
manifest = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in old_files if p.is_file()}
manifest_path = EVIDENCE / 'original-files-before.json'
if not manifest_path.exists():
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')

class Diagram:
    def __init__(self, name, width):
        self.file = Element('mxfile', {'host': 'app.diagrams.net', 'type': 'device'})
        page = SubElement(self.file, 'diagram', {'name': name, 'id': name})
        model = SubElement(page, 'mxGraphModel', {'grid': '1', 'gridSize': '10', 'page': '0', 'pageScale': '1', 'pageWidth': str(width), 'pageHeight': '15000', 'math': '0', 'shadow': '0'})
        self.root = SubElement(model, 'root')
        SubElement(self.root, 'mxCell', {'id': '0'})
        SubElement(self.root, 'mxCell', {'id': '1', 'parent': '0'})
        self.nodes = {}; self.edges = []; self.serial = 0
    def node(self, key, text, x, y, w=1000, h=240, kind='process', size=24):
        shapes = {'process': 'rounded=0;', 'decision': 'shape=rhombus;', 'io': 'shape=parallelogram;perimeter=parallelogramPerimeter;', 'store': 'shape=cylinder3;boundedLbl=1;size=20;', 'sub': 'shape=process;', 'end': 'shape=ellipse;', 'note': 'rounded=0;dashed=1;', 'text': 'shape=label;strokeColor=none;fillColor=none;'}
        colors = {'decision': '#fff2cc', 'store': '#dae8fc', 'end': '#d5e8d4', 'note': '#fff4ed', 'sub': '#e8eef8'}
        style = shapes[kind] + f'whiteSpace=wrap;html=0;fontFamily=Arial;fontSize={size};fontColor=#142536;spacing=18;strokeColor=#415a70;fillColor={colors.get(kind,"#f7f9fb")};align=center;verticalAlign=middle;'
        c = SubElement(self.root, 'mxCell', {'id': key, 'value': text, 'style': style, 'vertex': '1', 'parent': '1'})
        SubElement(c, 'mxGeometry', {'x': str(x), 'y': str(y), 'width': str(w), 'height': str(h), 'as': 'geometry'})
        self.nodes[key] = {'text': text, 'x': x, 'y': y, 'w': w, 'h': h, 'kind': kind}
        return key
    def edge(self, source, target, label='', a=(.5,1), b=(.5,0), via=(), dashed=False):
        self.serial += 1
        style = f'edgeStyle=orthogonalEdgeStyle;rounded=0;curved=0;orthogonalLoop=1;jettySize=20;html=0;endArrow=block;endFill=1;strokeColor=#415a70;strokeWidth=2;fontSize=22;fontColor=#142536;labelBackgroundColor=#ffffff;exitX={a[0]};exitY={a[1]};entryX={b[0]};entryY={b[1]};' + ('dashed=1;' if dashed else '')
        c = SubElement(self.root, 'mxCell', {'id': f'e{self.serial}', 'value': label, 'style': style, 'edge': '1', 'parent': '1', 'source': source, 'target': target})
        g = SubElement(c, 'mxGeometry', {'relative': '1', 'as': 'geometry'})
        if via:
            points = SubElement(g, 'Array', {'as': 'points'})
            for x,y in via: SubElement(points, 'mxPoint', {'x': str(x), 'y': str(y)})
        if label: SubElement(g, 'mxPoint', {'x': '0', 'y': '-18', 'as': 'offset'})
        self.edges.append({'id': f'e{self.serial}', 'source': source, 'target': target})
    def line(self,key,x1,y1,x2,y2,text='',dashed=False,arrow=True):
        c=SubElement(self.root,'mxCell',{'id':key,'value':text,'style':'rounded=0;curved=0;html=0;strokeColor=#415a70;strokeWidth=2;fontSize=22;fontColor=#142536;labelBackgroundColor=#ffffff;endArrow='+('block' if arrow else 'none')+';'+('dashed=1;' if dashed else ''),'edge':'1','parent':'1'})
        g=SubElement(c,'mxGeometry',{'relative':'1','as':'geometry'});SubElement(g,'mxPoint',{'x':str(x1),'y':str(y1),'as':'sourcePoint'});SubElement(g,'mxPoint',{'x':str(x2),'y':str(y2),'as':'targetPoint'})
        if text:SubElement(g,'mxPoint',{'x':'0','y':str(-22-14*len(text.splitlines())),'as':'offset'})
    def frame(self,key,text,y,h,width):
        c=Element('mxCell',{'id':key,'value':text,'style':'shape=umlFrame;html=0;whiteSpace=wrap;fillColor=none;strokeColor=#6b8397;fontSize=23;fontStyle=1;align=left;verticalAlign=top;spacingLeft=16;spacingTop=10;','vertex':'1','parent':'1'})
        SubElement(c,'mxGeometry',{'x':'0','y':str(y),'width':str(width),'height':str(h),'as':'geometry'})
        self.root.insert(2,c)
    def save(self,name):
        ElementTree(self.file).write(OUT / (name+'.drawio'),encoding='utf-8',xml_declaration=True)
        return {'name':name,'nodes':len(self.nodes),'edges':len(self.edges),'pages':1}

f=Diagram('系统完整自动处理流程',4500)
N=lambda k,t,y,kind='process',h=240: f.node(k,t,1050,y,1000,h,kind)
L=lambda k,t,y,kind='end',h=240: f.node(k,t,80,y,730,h,kind)
R=lambda k,t,y,kind='process',h=240: f.node(k,t,2420,y,900,h,kind)
F=lambda k,t,y,kind='process',h=240: f.node(k,t,3600,y,800,h,kind)
f.node('title','realtime-drilling-engineering-system｜系统完整自动处理流程',0,0,4500,100,'text',38)
f.node('legend','矩形：处理　菱形：判断　平行四边形：输入/输出　圆柱：持久化　椭圆：本轮终止/等待\n实线：执行或数据方向；虚线：异常控制。参数为配置版本23；时间为2026-12-05既有实测，未计时处明确标记。',0,120,4500,110,'text',25)
N('start','已配置实时连接器／离线资料发布／正式输入变更\n自动处理从有效来源或正式事件开始',280,'end',140)
N('auth','ConnectorCenterController.pollEnabled\nENABLED / CONNECTED / RECONNECTING\n权限、模块及工程写权限有效？',520,'decision',270)
L('disabled','撤权 → DISABLED\n未启用/未授权不读取\n等待有效配置',535)
N('pending','pollSeconds与nextAttemptAt已到？\n是否存在cursor_json.pendingRecords？\n已有待提交批次优先重放，不再消费后续协议',900,'decision',280)
L('pendingwait','未到期：等待下一轮pollEnabled\n默认pollSeconds=1 s，范围1～3600 s\n启动20 s后，每1000 ms检查\n不同连接器8线程；队列128；同连接器防重入',920,'end',250)
N('read','/internal/connectors/read → WITS_TCP / WITS0\nWITS Level 0（TCP）ASCII\nbatchSize=500［1～2000］\n传输timeoutSeconds=5 s［1～5］；Java HTTP≤30 s',1300,'io',240)
L('reconnect','RECONNECTING\n退避1 / 2 / 4 / 8 s；保留原游标及批次\n撤权停止；恢复后先重放pendingRecords',1310,'end',220)
N('inbox','先持久化pendingRecords与nextCursor\n入库成功之前不提交正式消费游标\n重放已存批次与新读取在此汇合',1650,'store',220)
N('baseline','gridRecords\nfield_id / well_id / wellbore_id绑定匹配？\n同井眼ACTUAL基线存在且坐标基准明确？',1980,'decision',280)
L('nobaseline','接入井眼尚未建立实钻基线\n保留批次并记录失败\n不自动建基线，不自动修改井状态',2000,'end',240)
N('grid','gridRecords → grid_azimuth\n单位归一：m/ft、deg/rad；真北/磁北转网格北\n缺磁偏角/收敛角即停止；仅转换新增点\n已归算父版本坐标不重复旋转',2390,'sub',240)
N('clean','ingestConnectorBatch → RealtimeIngestor\n原始事件PENDING；数字有限；MD≥0；INC 0～180°；AZI 0～360°\nsource+well+sequence+MD去重；跨源同MD时间差≤1000 ms\n乱序窗口3 m［0～100 m］；flush=true；批内按MD排序',2740,'sub',280)
L('isolation','invalid / duplicates / out_of_order_events / missing\n非法点、重复点、已提交水位前迟到点分别隔离\n不消耗超时对账记录的有效去重键\n更正历史数据需生成修订版本',2760,'io',240)
N('valid','是否存在有效且改变正式资料的测点？\n来源/单位/基准与版本质量检查通过？',3140,'decision',250)
L('nochange','无有效变更：保存质量统计与原因\n不发布假版本，不触发无关计算\n等待下一批或历史修订',3150,'end',220)
N('version','persistRealtimeSurvey → reduce_trajectory\n最小曲率：TVD / N / E、水平位移、曲率、狗腿度\n不可变ACTUAL版本＋父版本关系＋当前head\n版本事务与AutomationOutbox同事务提交',3510,'store',260)
L('rollback','事务失败整体回滚\n不留新head或孤立正式事件\npendingRecords保留，恢复后幂等重放',3530,'end',220)
N('cursor','成功后提交nextCursor；保留原始版本\naccepted / flushed / invalid / duplicates等计量\n完整率≥0.995；解析成功率≥0.999；无样本不判达标\n到达至持久化计算：P50≤2 s，P95≤5 s',3880,'process',240)
N('event','drilling_automation_event / AutomationOutbox\nVERSION_CHANGED / CONFIG_CHANGED / SCOPE_CHANGED / STARTUP\nMODEL_CHANGED / NEIGHBORS_CHANGED按开关映射\n相同head不重复发布；邻井变化触发受影响参考井',4230,'store',260)
N('enabled','AutomationCoordinator\nenabled、阶段开关与triggerEvents允许？\n200 ms调度/合并；reconcile每1000 ms核对',4610,'decision',260)
L('off','不排自动计算任务\n保留正式版本与当前结果\n等待启用所需阶段',4620,'end',220)
N('prepare','PREPARE / AutomationInputs\n封存本井ACTUAL/DESIGN、邻井版本与选择关系\n坐标基准、误差模型、配置version、scope_hash/relations_hash\n质量READY且来源已确认；不兼容输入WAITING_*',5000,'sub',280)
N('state','DrillingTargetPolicy.current / 井状态\nABANDONED或ARCHIVED不处理\nCOMPLETED及仅DESIGN：可防碰，不排预测/自动再规划\nDRILLING且有效ACTUAL：并行分派防碰、预测与LEARNING',5410,'decision',320)
L('archived','ABANDONED / ARCHIVED\n不作为自动处理目标\n不新建预测或规划',5450,'end',240)
N('data','AutomationTriggers.data\n新样本≥1；进尺≥0 m；间隔≥0 s\nrecalculateOnRevision=true；输入未变复用\nCOLLISION_REPAIR绕过普通输入游标，只补防碰',5860,'decision',280)
L('triggerwait','WAITING_TRIGGER\n间隔未到则延后，未达条件则等待\n不能解释为评价成功或安全',5890,'end',220)
N('neighbors','network → neighborScreeningMethod=aabb2d\n分段100 m，margin500 m；手动候选搜索30000 m\n尊重人工已选/排除关系；封存各井有效版本\n统一坐标/深度基准与误差资料',6270,'sub',260)
L('noneighbors','NO_NEIGHBORS\n不生成有邻井的防碰安全结论\n正钻井仍可独立做预测偏离评价',6290,'end',220)
N('scan','scan_network\nscanStep=1 m；最小曲率；几何容差0.01 m\nISCWSA Rev0；k=1；major_axis_sum；closest；auto\n井对最多4线程，测深块最多8线程\n几何/协方差/邻井/配置依赖缓存；变更块重算',6660,'sub',280)
N('shared','branch_topology / shared_prefix\n同物理井＋明确拓扑或可证实相同原件前缀\n起点MD差<1e-7 m；坐标≤0.01 m；方向≤0.01°\n仅豁免公共段自身比较；分支连接与后续回靠继续扫描\n证据不足：UNCONFIRMED_SHARED_PREFIX，保守扫描',7070,'process',290)
N('risk','risk_level\n中心距≤5 m或SF≤1 → RED\n中心距>5 m且1<SF≤1.5 → ORANGE；1.5<SF≤2.5 → YELLOW\n有效指标均超过门槛 → BLUE；缺失/无效 → UNKNOWN\nfailed_pairs非空 → INCOMPLETE；公共段不另套经验颜色',7490,'sub',280)
N('fresh','CollisionEvaluationContext / CollisionProfileBlocks\n输入版本、选择关系、配置与规则仍兼容？\n所有profile_blocks存在且井对完整？\n旧追加≤5 s只允许升级风险，不作为当前安全',7900,'decision',300)
L('stale','SUPERSEDED / LAGGING / INCOMPLETE\n保存覆盖井深、原因及未完成范围\n合并处理最新输入；禁止用不完整结果解除风险',7930,'end',250)
N('actualresult','anti_collision_task / anti_collision_result\n实钻或设计评价、井对与压缩明细持久化\n本次9邻井：接收→入库2.869974 s\n算法1.113319 s包含于HTTP1.377001 s',8330,'store',260)
N('replantrigger','AutomationTriggers.replan / deviation\n仅正钻井且非COLLISION_REPAIR；replanningEnabled=true\nACTUAL/PREDICTED≥ORANGE或启用平面偏离超限\n连续1次；LEVEL；冷却30 s；当前法平面>5 m',8820,'decision',320)
L('skipplan','非正钻／未超限／冷却中\n不排REPLANNING\n已有评价、预测与任务状态继续发布',8860,'process',240)
N('inputs','AutomationInputs.planning\n起点=最新封存实钻MD / N / E / TVD / INC / AZI\n目标=同井已确认设计终点及姿态\n工程planning.target优先，场景target可覆盖相应轴/姿态',9280,'sub',280)
N('scene','scenarios.recognize / resolve\n确认碰撞或预测区间风险 → COLLISION优先\n否则偏离超限 → DEVIATION\nNO_ADJUSTMENT → NOT_REQUIRED；资料不足 → PENDING',9690,'decision',300)
N('segments','trajectory_mode=arc-straight；n_segments=3\n圆弧—直线—圆弧；无J/S井型自动识别器\nDEVIATION：弧10～1800 m，DLS 0.02～5.999°/30 m\nCOLLISION：弧10～1800 m，DLS 0.02～10°/30 m\n中段直线10～2200 m；COLLISION井斜/方位变化率各≤8°/30 m',10130,'sub',310)
N('constraints','standard_constraints / standard_geometry\nminimum_curvature；井斜0.1～95°；弯曲角≤150°；工具面变化≤180°\n默认COORDINATE_CLOSURE；两法均靶心距离严格<0.5 m\n已启用终端井斜/方位各±0.5°\nSEPARATION_FACTOR_AND_CENTER_DISTANCE：SF≥1.5且中心距≥5 m',10570,'sub',320)
N('solver','execution / solver=ALL\nSLSQP、trust-constr、COBYLA、COBYQA、SLSQP_ECI并行\n首个有轨迹且通过可行性审计者返回；取消其余计算\nmaxiter350；max_function_evaluations1200；共同预算30 s\n不把FEASIBLE_NOT_CONVERGED称为已收敛',11020,'sub',310)
N('audit','trajectory / segments / scene_audit\n最终1 m全程防碰、靶心、姿态及几何约束通过？\n记录SUCCESS / FEASIBLE_NOT_CONVERGED等算法状态\n与后台SUCCEEDED / NO_SOLUTION等任务状态分别保存',11460,'decision',300)
N('proposal','automatic_proposal=true / activation_state=PROPOSED\n自动保存再规划与防碰设计记录\n本次SLSQP_ECI：SUCCESS；靶心距离0.49<0.5 m\n没有自动启用DESIGN或下发钻机指令',11890,'store',270)
N('publish','AlgorithmResultStore\n当前兼容结果＋输入快照＋配置/规则快照＋覆盖井深\n评价、预测、方案和各阶段状态分别持久化\n正式当前指针保留，失败不覆盖为“安全”',12300,'store',280)
N('notify','AutomationPolicy.notify\n等级≥YELLOW且INITIAL / UPGRADE？\n按MEASURED / BIT / NC / NP所选最大前缀\nACTUAL报警；DESIGN / PREDICTED提示',12720,'decision',300)
L('quiet','不满足通知条件或同级重复\n保存结果，不重复开窗\n本次预测防碰BLUE，无危险报警',12750,'process',240)
N('alarm','drilling_alarm_notification\n同批多井500 ms合并为一窗；每用户未读/已阅持久化\n一次包含本批全部井对；仅实钻报警可响铃\n声音需浏览器已解锁',13150,'store',250)
N('sse','AutomationEventStream / subscribeAutomation\n每1000 ms推送变更snapshot与alarm，心跳不重算/重绘\n回调接受后才推进游标；取消并释放旧reader\n该1000 ms是配置周期，传输与绘图未独立实测',13540,'io',270)
N('views','snapshotChanges → latestUpdateQueue → useLiveDrilling\n仅输入/结果/配置修订变化才读；请求进行中合并更新；几何缓存64版本\n实时大屏／防碰评价／预测展示／轨迹再规划读取当前有效结果\n同模块3D/2D显隐、颜色、方位及聚焦一致；各模块视图独立',13950,'process',300)
N('end','本轮结果可用／失败原因可查询\n保留视图操作；等待下一来源批次或正式变更',14380,'end',170)
R('offline','离线原件上传\n不归入实时连接器轮询\n原件和来源资料保留',520,'io',230)
R('parse','source_inspection.inspect_in_worker\n格式识别、表格提取、字段映射、单位与质量检查\n默认2进程［1～4］；待执行最多4\n每进程20作业回收；进程间紧凑JSON字节',900,'sub',280)
R('confirm','来源、层级、单位与北向基准已确认？\n仅“解析成功”不等于已成为正式版本',1300,'decision',250)
F('unconfirmed','来源未确认／基准不明确\n停止正式发布；需要确认\n当前没有完全无人值守确认来源的实现',1300,'end',250)
R('offlinepublish','确认后的资料发布\nDESIGN / ACTUAL不可变版本＋head\n与AutomationOutbox同事务\n处理耗时未实测',1680,'store',260)
R('changes','CONFIG_CHANGED / SCOPE_CHANGED / STARTUP\nMODEL_CHANGED / NEIGHBORS_CHANGED\n按配置开关映射；模型变化仅重算相关阶段',3880,'io',240)
R('repair','ensureCollision → COLLISION_REPAIR\n缺失/不适用评价时页面自动补偿\n同井共享Promise；范围＋完整配置＋规则幂等\n仅排PREPARE/COLLISION；失败不无限创建任务',4610,'sub',280)
F('faults','AutomationCoordinator｜所有自动阶段的故障控制\n\n快速池2：PREPARE/COLLISION；慢速池2：预测/规划/学习\nCOLLISION优先，同阶段FIFO；同井同阶段串行\nFOR UPDATE SKIP LOCKED；RPC不持数据库行锁\n\n瞬时错误RETRY：maxRetries=8\n退避min(60,2^min(attempt,6)) s\n非法参数FAILED；等待条件WAITING_*\n租约60 s，10 s心跳；过期重放未完成阶段\n已提交版本和前序结果保留\n\n输入新修订/配置变化：旧任务SUPERSEDED\n失败或资料不足不生成替代预测与安全结论',4290,'note',790)
R('drilling','DRILLING且ACTUAL有效\n并行排PREDICTION / LEARNING\nCOLLISION_REPAIR不走该分派',5410,'process',280)
R('modelvalid','prediction.modelSource=ATTITUDE_V1\nCPU；至少4个有效实钻点；模型与适配器可用？\ntimeoutSeconds=1 s；allowFallback=false',5860,'decision',290)
F('predictionfail','FAILED / RETRY\n模型超时/缺失/非法结果保留原因\n不生成伪预测，不重复红色全局弹错',5880,'end',240)
R('prediction','BuiltinAttitudeService / predict\n输入历史实钻、末点姿态和同井设计\n杆长9 m；sensorOffsetM=10；Nc=1；Np=3\n钻头=末测点+10，Nc=+19，Np=+37 m\n本次04.005～04.333，0.328 s',6270,'sub',290)
R('predicted','PREDICTION结果校验与持久化\n未来MD有序，坐标与姿态有限，绑定模型版本\n模型HTTP超时生效，不代表远端进程已强制终止',6690,'store',260)
R('dependency','实钻防碰阶段已完成？\n尚在排队则延后250 ms再检查\n无邻井只做偏离，不造防碰安全结论',7070,'decision',290)
F('dependencywait','WAITING_*\n保留预测；等待实钻评价依赖\n依赖未完成不判无需调整',7100,'end',230)
R('assessment','REPLANNING_ASSESSMENT\nNp区间启用平面的最坏偏差；需同井有效DESIGN\n法平面开启且>5 m超限；水平/垂直关闭（各阈值5 m）\n设计对应点按法面/投影求解；覆盖不足WAITING_INPUT',7490,'sub',290)
R('predscan','预测区间scan_network\n同一邻井、基准、误差模型与公共段规则\n1 m精细扫描；同一risk_level及完整性判断\n本次预测评价接收→入库3.783570 s',7900,'sub',290)
R('predresult','预测偏离＋预测防碰评价持久化\n本次Np法平面约23.37 m>5 m，预测防碰BLUE\nDEVIATION；不要求先达到防碰ORANGE',8330,'store',260)
F('learning','LEARNING → IncrementalLearningService\n独立异步调度；默认enabled=false\n10 s调度；窗口256；epochs3；batch16；学习率0.0001\n留出0.2、回放0.25、验证损失≤1、相对退化≤1.05',7590,'sub',300)
F('builtintrain','BuiltinAttitudeService内置训练门槛\n新样本≥10或历史修订，间隔≥300 s，总点数≥10\n首次只建基线；留出0.2且成熟标签≥3\n同验证集命中率不得退化；原模型未被换掉才激活\n本次新增样本1/2：WAITING_FOR_DATA，未训练新模型',8030,'process',340)
F('modelchange','模型通过各自验证策略才发布MODEL_CHANGED\n内置命中率策略与增量学习损失策略分别执行\n下一事件按配置只重算模型相关路径',8510,'end',250)
R('targetwait','WAITING_TARGET / WAITING_PREDICTION\n缺目标、设计或评价覆盖时不虚构求解数据\n无可用轨迹不展示为新方案',9280,'end',250)
R('scenewait','NO_ADJUSTMENT → NOT_REQUIRED\nPENDING → 明确等待状态\n已钻井及纯设计井不进入后台自动规划',9700,'end',240)
R('surface','轨迹再规划页面的设计井分支（尚非后台自动）\n无实测点从井口；surfaceDefaults=straight-arc/3\n首直井段默认最小300 m，可改；仅约束该首段\n圆/球靶末段直线；盒体首靶末段圆弧',10060,'note',320)
R('targetoptions','可选TARGET_PLANE_DEVIATIONS\n纵/横/法向偏差≤[0.5,0.5,0.001] m；法线井斜/方位0°\n必须存在实际轨迹入靶交点；仍保持靶心<0.5 m及启用姿态约束\n绕障默认PREDICTED_INTERVAL_RISK\n可选SYT_5435_9_3_4：明确圆柱中心/正半径且水平靶位移非零',10570,'sub',340)
R('initialization','initial_search_attempts=6；optimization_starts=1\nfeasibility_max_nfev=200；random_seed=20261112\n内部靶球0.49 m；SF缓冲0.03；中心距缓冲0.1 m\n外层加密8格/段；嵌套同名24不覆盖外层\n优化扫描10 m；弧检查点5；最终扫描1 m；输出测斜≤30 m',11020,'sub',330)
R('nosolution','NO_SOLUTION / TIMEOUT / INFEASIBLE / FAILED / BEST_EFFORT\n保存算法状态、约束审计和失败原因\n未通过审计的轨迹不发布为可用PROPOSED',11490,'end',250)
R('transportfail','subscribeAutomation断线退避\n1 / 2 / 4 / 8 / 16 / 30 s；401/403/404停止\n回调失败不推进游标；恢复后读取当前变更\n页面保留原图与原因；silentError不重复全局弹错',13540,'note',290)

# One connected graph. Explicit ports and waypoints keep all paths orthogonal.
f.edge('start','auth'); f.edge('auth','disabled','否',(0,.5),(1,.5));f.edge('auth','pending','是')
f.edge('pending','pendingwait','未到期',(0,.5),(1,.5));f.edge('pending','read','到期且无待提交批次')
f.edge('pending','inbox','重放pendingRecords',(1,.5),(1,.5),[(2190,1040),(2190,1760)])
f.edge('read','reconnect','读取失败',(0,.5),(1,.5));f.edge('read','inbox','成功');f.edge('inbox','baseline')
f.edge('baseline','nobaseline','否',(0,.5),(1,.5));f.edge('baseline','grid','是');f.edge('grid','clean','基准有效')
f.edge('grid','nobaseline','缺基准',(0,.5),(1,.85),[(900,2510),(900,2204)])
f.edge('clean','isolation','异常记录',(0,.5),(1,.5));f.edge('clean','valid','有效记录');f.edge('valid','nochange','否',(0,.5),(1,.5));f.edge('valid','version','是')
f.edge('version','rollback','失败',(0,.5),(1,.5));f.edge('version','cursor','提交成功');f.edge('cursor','event')
f.edge('start','offline','离线入口',(1,.5),(.5,0),[(2870,350)])
f.edge('offline','parse');f.edge('parse','confirm');f.edge('confirm','unconfirmed','否',(1,.5),(0,.5));f.edge('confirm','offlinepublish','是')
f.edge('offlinepublish','event','正式发布产生事件',(.5,1),(1,.5),[(2870,2150),(2280,2150),(2280,4360)])
f.edge('changes','event','有效变更',(0,.5),(1,.3),[(2190,4000),(2190,4308)])
f.edge('event','enabled');f.edge('enabled','off','否',(0,.5),(1,.5));f.edge('enabled','prepare','是')
f.edge('repair','prepare','独立补评',(0,.5),(1,.25),[(2200,4750),(2200,5070)])
f.edge('prepare','faults','阶段异常控制',(1,.85),(0,.65),[(2220,5238),(3480,5238),(3480,4803.5)],True)
f.edge('prepare','state');f.edge('state','archived','废弃/归档',(0,.5),(1,.5));f.edge('state','data','可评价输入')
f.edge('state','drilling','仅正钻',(1,.5),(0,.5));f.edge('data','triggerwait','未达条件',(0,.5),(1,.5));f.edge('data','neighbors','触发')
f.edge('neighbors','noneighbors','无邻井',(0,.5),(1,.5));f.edge('neighbors','scan','有邻井');f.edge('scan','shared');f.edge('shared','risk');f.edge('risk','fresh')
f.edge('actualresult','dependency','实钻结果就绪',(1,.25),(0,.35),[(2140,8395),(2140,7171)])
f.edge('fresh','stale','否',(0,.5),(1,.5));f.edge('fresh','actualresult','是');f.edge('actualresult','replantrigger','ACTUAL / DESIGN评价')
f.edge('drilling','modelvalid');f.edge('modelvalid','predictionfail','否',(1,.5),(0,.5));f.edge('modelvalid','prediction','是');f.edge('prediction','predicted');f.edge('predicted','dependency')
f.edge('dependency','dependencywait','否，延后250 ms',(1,.5),(0,.5));f.edge('dependency','assessment','是');f.edge('assessment','predscan');f.edge('predscan','predresult')
f.edge('predresult','replantrigger','PREDICTED / 偏离',(.5,1),(1,.5),[(2870,8720),(2200,8720),(2200,8980)])
f.edge('drilling','learning','独立LEARNING',(.8,0),(.5,0),[(3140,5290),(4480,5290),(4480,7470),(4000,7470)])
f.edge('prediction','builtintrain','模型内置训练策略',(1,.2),(0,.25),[(3440,6328),(3440,8115)])
f.edge('learning','modelchange','启用且验证通过',(1,.5),(1,.5),[(4460,7740),(4460,8635)])
f.edge('builtintrain','modelchange','样本与验证达标')
f.edge('replantrigger','skipplan','否',(0,.5),(1,.5));f.edge('replantrigger','inputs','是');f.edge('inputs','targetwait','资料不足',(1,.5),(0,.5));f.edge('inputs','scene','输入完备')
f.edge('scene','scenewait','无需调整/等待',(1,.5),(0,.5));f.edge('scene','segments','COLLISION / DEVIATION')
f.edge('segments','surface','设计井边界说明',(1,.3),(0,.5),[(2200,10223),(2200,10220)],True)
f.edge('segments','constraints');f.edge('constraints','targetoptions','配置二选一',(1,.5),(0,.5));f.edge('constraints','solver');f.edge('solver','initialization','初值/采样设置',(1,.5),(0,.5));f.edge('solver','audit')
f.edge('audit','nosolution','否',(1,.5),(0,.5));f.edge('audit','proposal','是');f.edge('proposal','publish')
f.edge('skipplan','publish','已有结果继续发布',(.5,1),(0,.5),[(445,12100),(900,12100),(900,12440)])
f.edge('publish','notify');f.edge('notify','quiet','否',(0,.5),(1,.5));f.edge('notify','alarm','是');f.edge('alarm','sse');f.edge('quiet','sse','仅结果变更',(.5,1),(0,.5),[(445,13675)])
f.edge('sse','transportfail','断线/鉴权失败',(1,.5),(0,.5));f.edge('sse','views','有效变更');f.edge('views','end')
flow_stats=f.save('system-complete-flow')

# A single UML sequence with conditional paths and measured success timestamps.
participants=[('WITS_TCP / WITS0','WITS_TCP / WITS0'),('ConnectorCenterController','ConnectorCenter\nController'),('source_inspection','source_inspection'),('AlgorithmGatewayController','AlgorithmGateway\nController'),('drilling_survey_version','drilling_survey_version\ndrilling_automation_event\n结果与快照表'),('AutomationCoordinator','AutomationCoordinator'),('AutomationInputs','AutomationInputs'),('NativeEngineSupport','NativeEngineSupport'),('BuiltinAttitudeService','BuiltinAttitudeService'),('IncrementalLearningService','IncrementalLearning\nService'),('AutomationEventStream','AutomationEventStream'),('useLiveDrilling','useLiveDrilling')]
spacing=465; W=len(participants)*spacing
s=Diagram('系统完整自动处理时序',W)
s.node('title','realtime-drilling-engineering-system｜系统完整自动处理时序',0,0,W,100,'text',38)
s.node('legend','时间向下；实线调用/消息，虚线返回/生命线；alt/opt/par为条件/可选/并行。\n带时间戳的主路径来自2026-12-05 11:17实测；其他分支仅表示已实现逻辑，未实测处不填耗时。',0,110,W,100,'text',25)
xs=[spacing/2+i*spacing for i in range(len(participants))]
for i,(key,label) in enumerate(participants):s.node('p'+str(i),label,xs[i]-215,250,430,140,'process',23)
rows=[]; frames=[]; y=520

def width_units(t): return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in t)
def wrap(t,max_units):
    out=[]
    for raw in t.split('\n'):
        line=''
        for ch in re.findall(r'[A-Za-z0-9_./:+\-]+|[^A-Za-z0-9_./:+\-]',raw):
            if width_units(line+ch)>max_units and line:out.append(line.rstrip());line=''
            line+=ch.lstrip() if not line else ch
        out.append(line)
    return '\n'.join(out)
def msg(a,b,label,response=False):
    global y
    distance=abs(xs[b]-xs[a]) if a!=b else 450
    text=wrap(label,max(30,int((distance-65)/11)))
    height=max(150, len(text.splitlines())*28+70)+(40 if a==b else 0)
    y+=height
    if a==b:
        k='m'+str(len(rows));s.line(k+'a',xs[a],y-35,xs[a]+130,y-35,text,response);s.line(k+'b',xs[a]+130,y-35,xs[a]+130,y+15,'',response,False);s.line(k+'c',xs[a]+130,y+15,xs[a],y+15,'',response)
    else:s.line('m'+str(len(rows)),xs[a],y,xs[b],y,text,response)
    rows.append({'source':participants[a][0],'target':participants[b][0],'text':label,'y':y})
def start_frame(text):
    global y
    y+=100;return (y,text)
def end_frame(start):
    global y
    y+=80;frames.append((start[0],y-start[0],start[1]))
def operand(text):
    global y
    y+=95
    s.line('operand'+str(y),0,y,W,y,'',True,False)
    key='operandlabel'+str(y)
    s.node(key,text,30,y+10,W-60,75,'text',23)
    cell=s.root.find("mxCell[@id='"+key+"']")
    cell.set('style',cell.get('style')+'align=left;fillColor=none;strokeColor=none;')
    y+=105
def note(text):
    global y
    y+=90;s.node('note'+str(len(rows))+str(y),text,40,y,W-80,110,'note',23);y+=140

z=start_frame('alt [实时连接器：已绑定、授权有效、存在ACTUAL基线]')
msg(0,1,'11:17:02.637 接收WITS0测点；输入MD1234.257111 m')
msg(1,1,'pollEnabled：1000 ms检查；pollSeconds=1 s；8线程/队列128；同连接器防重入')
msg(1,7,'/internal/connectors/read：batchSize500；传输超时5 s；已有pendingRecords时不重复读取')
msg(7,1,'协议记录、下一游标；解码与持久收件箱合计155.717125 ms',True)
msg(1,4,'先存pendingRecords / nextCursor；成功前不推进正式游标')
msg(1,3,'ingestConnectorBatch：绑定field/well/wellbore；事务接入')
msg(3,7,'gridRecords：仅新增点单位/北向归一；缺收敛角/磁偏角拒绝；本地2.729375 ms')
msg(7,3,'同基准新增点；归一往返12.845458 ms，包含本地归一',True)
msg(3,3,'RealtimeIngestor：有限数/MD/INC/AZI；去重3.633250 ms；同MD跨源≤1000 ms；乱序窗口3 m')
msg(3,4,'persistRealtimeSurvey / reduce_trajectory：最小曲率；ACTUAL1247＋parent/head＋VERSION_CHANGED同事务；233.556875 ms')
msg(4,3,'提交成功；11:17:02.884正式事件。网关总262.509792 ms（含版本事务）',True)
msg(3,1,'成功后提交消费游标；连接器总444.263208 ms；无有效变更不发假版本',True)
operand('else [离线资料入口：不属于连接器轮询；处理耗时未实测]')
msg(2,2,'inspect_in_worker：识别/表格提取/映射/单位/质检；默认2进程［1～4］；最多4待执行；20作业回收')
note('来源、层级或基准不明确 → 等待确认并停止正式发布。以下发布以资料已确认作为前置条件，不表示系统会自动代替确认。')
msg(2,3,'已确认DESIGN / ACTUAL资料请求正式发布；仅解析成功不足以发布')
msg(3,4,'不可变正式版本＋head＋AutomationOutbox，同事务提交；后续与实时入口共用自动处理')
end_frame(z)
z=start_frame('opt [正式变更／页面自动补评事件；按各自条件发生，非本次成功路径的累计耗时]')
msg(5,5,'CONFIG_CHANGED / SCOPE_CHANGED / STARTUP；MODEL_CHANGED / NEIGHBORS_CHANGED按配置映射')
msg(11,5,'ensureCollision → COLLISION_REPAIR：同井Promise复用，范围/完整配置/规则幂等；仅PREPARE/COLLISION')
note('补评独立历史样本：10:52:02.410事件 → 06.922结果，4.512365 s；9邻井。不是与11:17 TCP样本相连的时间，不累加。')
end_frame(z)
z=start_frame('loop [正式事件处理；新输入合并至最新版本，未改变输入复用；COLLISION_REPAIR单独补评]')
msg(4,5,'VERSION_CHANGED：200 ms调度/合并；reconcile1000 ms；启用及触发开关校验')
msg(5,6,'11:17:03.356 PREPARE：封存本井/设计/邻井/基准/误差模型/配置/关系摘要')
msg(6,4,'读取质量READY、已确认来源、有效head、邻井选择；缺资料WAITING_*')
msg(4,6,'输入与版本快照',True)
msg(6,5,'03.988 PREPARE完成0.632 s；DRILLING且有ACTUAL；COMPLETED/纯DESIGN仅防碰',True)
note('快速池2（PREPARE/COLLISION），慢速池2（PREDICTION/REPLANNING/LEARNING）；同阶段FIFO、COLLISION优先，同井同阶段不并行。')
p=start_frame('par [DRILLING且非COLLISION_REPAIR：以下各operand并发；按分支内时间戳读取]')
msg(5,7,'04.004 COLLISION：aabb2d 100 m分段＋500 m外扩；选定9邻井；scanStep1 m；ISCWSA Rev0')
msg(7,5,'05.507实钻结果入库：数值1.113319 s包含于HTTP1.377001 s；接收至入库2.869974 s',True)
msg(5,4,'保存完整井对/profile_blocks、共享段证据与risk_level；缺块/失败井对为INCOMPLETE')
operand('[PREDICTION：与上方实钻防碰并发]')
msg(5,8,'04.005 PREDICTION：ATTITUDE_V1 / CPU；≥4点；timeoutSeconds1 s；allowFallback=false')
msg(8,7,'predict：历史＋设计＋末点姿态；杆长9 m，offset10，Nc1，Np3；对应MD+10/+19/+37')
msg(7,8,'04.333模型预测完成；PREDICTION任务0.328 s，验证有限坐标/姿态和未来MD',True)
msg(8,4,'PREDICTION绑定模型与输入版本后持久化')
msg(8,8,'内置训练：新增≥10或历史修订，间隔≥300 s，总点≥10；本次新增1/2 → WAITING_FOR_DATA，未训练')
msg(5,6,'04.435 REPLANNING_ASSESSMENT启动；实钻扫描未完成则延后250 ms检查')
msg(6,5,'实钻评价尚未完成时保留预测并等待；不判定无需调整',True)
operand('[LEARNING：与防碰、预测独立调度]')
msg(5,9,'LEARNING通知；任务0.006 s仅为调度通知；增量学习策略默认关闭')
end_frame(p)
msg(5,6,'实钻依赖完成后恢复REPLANNING_ASSESSMENT；等待与有效执行分别计量')
msg(6,7,'Np最坏偏离和预测区间防碰：法平面>5 m；水平/垂直关闭；同一邻井/基准/误差规则')
msg(7,5,'06.421预测评价入库；接收→入库3.783570 s；法平面约23.37 m，预测防碰BLUE',True)
z2=start_frame('alt [正钻且风险≥ORANGE或启用偏离超限；连续1次、LEVEL、冷却30 s]')
msg(5,6,'AutomationTriggers.replan / deviation → AutomationInputs.planning；本次DEVIATION')
msg(6,4,'起点取最新ACTUAL末点；靶心/姿态取同井DESIGN272终点；显式工程target及场景target按优先级覆盖')
msg(4,6,'MD1234.257111 / N−69.235 / E87.141828 / TVD1222.935633 / INC20.336740 / AZI138.783644',True)
msg(6,5,'arc-straight / 3；圆弧—直线—圆弧；无J/S自动识别；缺目标WAITING_TARGET',True)
msg(5,7,'06.775 REPLANNING：minimum_curvature；靶心<0.5 m；启用姿态±0.5°；SF≥1.5且中心距≥5 m')
msg(7,7,'solver=ALL并行5算法；maxiter350；函数评价1200；预算30 s；内部靶球0.49 m；首个可行结果返回')
msg(7,7,'初始搜索6/优化起点1；seed20261112；可行性评价200；外层加密8；优化10 m/终审1 m；全部约束审计')
msg(7,5,'SLSQP_ECI返回SUCCESS，feasible/converged=true，靶心0.4899999999997795 m；16.048任务结束9.273 s',True)
msg(5,4,'当前输入兼容后保存PROPOSED＋segments/scene_audit；不自动启用DESIGN或下发钻机指令')
note('本次接收11:17:02.637 → 再规划任务结束11:17:16.048，共13.411 s。算法进程6.841732 s包含所选数值算法4.865023 s，不与父阶段重复相加。')
operand('else [未达到触发条件／冷却中／非正钻／输入不足]')
msg(5,4,'未触发再规划：仅保存评价/预测；NO_ADJUSTMENT→NOT_REQUIRED；资料不足WAITING_*；失败不得覆盖为安全')
end_frame(z2)
note('纯DESIGN/COMPLETED不排后台预测/再规划；纯设计仍可防碰。设计井页面井口设计调整尚需人工，首直井段默认300 m；未实现无人值守后台设计调整。')
end_frame(z)
z=start_frame('opt [结果发布与通知：只处理当前兼容版本；ACTUAL报警，DESIGN/PREDICTED提示]')
msg(5,4,'AlgorithmResultStore保存输入/配置/规则快照与覆盖井深；旧输入SUPERSEDED/LAGGING，明细不完整INCOMPLETE')
msg(5,4,'AutomationPolicy.notify：最低YELLOW且INITIAL/UPGRADE；MEASURED/BIT/NC/NP范围；500 ms合并多井一窗；同级不重复')
msg(4,10,'结果修订与未读通知；通知/已阅持久化；本次BLUE无危险报警；通知执行耗时未实测')
msg(10,11,'每1000 ms发送snapshot/alarm；认证SSE游标接续；周期不是实测延迟')
msg(11,3,'snapshotChanges/latestUpdateQueue仅在修订变化读取；请求中合并更新；缓存64版本')
msg(3,11,'大屏MD1234.26、预测MD1271.26、9邻井及当前方案；浏览器读取/绘图完成未独立计时',True)
msg(11,11,'同模块3D/2D显隐、颜色、方位、聚焦一致；模块间独立；心跳不重绘，保留视图操作')
end_frame(z)
z=start_frame('alt [TCP接入故障；条件分支不计入成功样本耗时]')
msg(1,1,'TCP断线→RECONNECTING，1/2/4/8 s；保留批次/游标；缺ACTUAL或基准时明确失败，不造版本')
operand('else [自动阶段故障：模型／评价／规划／工作进程]')
msg(5,5,'瞬时错误RETRY，maxRetries8，退避min(60,2^min(attempt,6)) s；非法参数FAILED；依赖WAITING_*')
msg(5,4,'租约60 s、心跳10 s；过期恢复未完成阶段；正式输入、前序结果与幂等键保留')
msg(7,5,'模型超时/非法结果、无可行规划、失败井对或明细缺块分别保留原因；不发布替代预测或安全结果',True)
operand('else [前端事件流断开或鉴权失败]')
msg(11,10,'SSE其他断线1/2/4/8/16/30 s重连；401/403/404停止；回调接受后推进游标；释放旧reader')
msg(11,11,'保留图形及错误原因；静默后台请求不反复全局弹错；恢复后读取最新有效结果')
end_frame(z)
note('验收边界：本次9邻井；未证明50邻井全流程≤5 s；未独立测绘图完成；72 h稳定性与24 h内存观察未完成。完整配置405项见文档附录。')
for i in range(len(participants)):s.line('life'+str(i),xs[i],390,xs[i],y+60,'',True,False)
for i,(fy,fh,ft) in enumerate(frames):s.frame('frame'+str(i),ft,fy,fh,W)
# Put lifelines behind message labels and frames behind all content.
for cell in list(s.root):
    if cell.get('id','').startswith('life'):
        s.root.remove(cell);s.root.insert(2+len(frames),cell)
sequence_stats=s.save('system-complete-sequence')

old=original.read_text()
def no_figures(text):
    text=re.sub(r'^!\[[^\]]*\]\([^\n]*\)\n?', '', text, flags=re.M)
    text=re.sub(r'^\[可编辑 draw.io 文件\]\([^\n]*\)\n?', '', text, flags=re.M)
    return re.sub(r'\n{3,}', '\n\n', text).strip()
logic=old[old.index('## 1. 实时接入'):old.index('## 5. 时序图')]
logic=no_figures(logic)
logic=re.sub(r'^(#{2,3}) ',lambda m:'#'+m.group(1)+' ',logic,flags=re.M)
logic=re.sub(r'^(###) [1-4]\. ',r'\1 ',logic,flags=re.M)
logic=re.sub(r'^(####) [1-4]\.([1-3]) ',r'\1 ',logic,flags=re.M)
timing=old[old.index('| 时序环节 | 本轮实测'):old.index('第一次TCP计时中')].strip()
bounds=no_figures(old[old.index('| 步骤 | 当前实现的边界'):old.index('## 7. 本轮错误修复')])
bounds=bounds.split('下图为浏览器显示')[0].strip()
appendix=old[old.index('完整合并配置见 '):].strip()
text='''# 系统完整自动处理流程与时序

项目：`realtime-drilling-engineering-system`。实现基线：`61476d5`。核对日期：2026-12-05。参数采用已核验的工程配置版本 **23**；实测时间沿用同日已保存的TCP与补评证据，本次没有新增业务测试数据。

本文用**一张连续的系统流程图和一张完整时序图**描述从实时接入、离线正式资料发布、版本及配置事件，到清洗、轨迹归算、井状态分流、自动防碰、预测、再规划、结果保存、通知和前端更新的完整路径。所有阶段位于各自同一页图内，连接器重试、等待、失败、过时输入、公共井段及尚未自动化的边界同时列出。

图中方法、状态、参数和业务名称取自实现与配置快照。当前自动化终点是保存评价、预测及`PROPOSED`再规划建议；来源确认、纯设计井后台自动规划、正式设计启用和钻机指令下发未被画为自动成功步骤。配置周期、超时预算、单阶段实测及端到端时间分别标注；没有埋点的环节记为“未实测”。

## 1. 系统完整流程图

![系统完整自动处理流程：接入、清洗、版本、井状态、防碰、预测、再规划、发布与显示](diagrams/system-overview-20261205/system-complete-flow.svg)

[打开完整流程图SVG](diagrams/system-overview-20261205/system-complete-flow.svg) · [可编辑draw.io源文件（单页）](diagrams/system-overview-20261205/system-complete-flow.drawio)

矩形表示处理，菱形表示判断，平行四边形表示输入输出，圆柱表示持久化，椭圆表示本轮终止或等待。实线为执行/数据方向，虚线为异常控制或边界说明。方向线采用正交折线；从上至下阅读，左右分支按边上的条件进入。实钻防碰、预测和学习分别调度，预测评价在需要时等待实钻评价。

## 2. 系统完整时序图与时间表

![系统完整自动处理时序：来源、接入网关、数据库、调度、输入、算法、模型、推送与前端](diagrams/system-overview-20261205/system-complete-sequence.svg)

[打开完整时序图SVG](diagrams/system-overview-20261205/system-complete-sequence.svg) · [可编辑draw.io源文件（单页）](diagrams/system-overview-20261205/system-complete-sequence.drawio)

时间从上向下，实线消息表示调用/传递，虚线消息表示返回，竖向虚线表示生命线；`alt/opt/par/loop`分别表示条件、可选、并行和循环。11:17带时间戳的路径属于同一TCP样本；离线资料、历史10:52补评以及故障条件分支没有与该样本串成累计耗时。同一`par`内各操作数（operand）并发执行，应分别按分支内时间戳读取；跨分支的上下位置不表示先后。时序布局不按像素比例表示秒数，应以标注和下表为准。

### 2.1 TCP主路径实测（2026-12-05，北京时间）

'''+timing+'''

原始时序与运行结果：[tcp-full-path.json](evidence/20261205-automation/tcp-full-path.json)。[大屏自动更新截图](evidence/20261205-automation/tcp-fifo-current.png)与[自动再规划截图](evidence/20261205-automation/replanning-after-tcp.png)为原测试物理清理前的保存证据，不代表数据库仍保留这些测试记录。

### 2.2 其他分支的时间口径

| 分支/阶段 | 时间 | 性质与适用范围 |
| --- | --- | --- |
| 自动补评事件至结果入库 | 4.512365 s | 10:52独立样本；9邻井；排队上游3.951 s，COLLISION执行0.561365 s；不与11:17样本相加 |
| 离线识别、映射及确认后发布 | 未实测 | 默认2个解析进程，可配1～4；确认操作不计为已自动化 |
| 设计井/已钻井防碰分流 | 未单独计时 | 使用有效DESIGN/ACTUAL；不生成正钻预测任务 |
| 数据事件调度/合并 | 200 ms / 200 ms | 配置周期，不等于总排队时间 |
| 状态关系核对/推送 | 1000 ms / 1000 ms | 配置周期，不等于浏览器可见延迟 |
| 通知合并 | 500 ms | 配置窗口；本次BLUE无危险报警，通知执行未实测 |
| 预测调用超时 | 1 s | 配置上限；不表示远端进程已强杀 |
| 在线数值求解共同预算 | 30 s | 不含全部排队、Java封存、保存与绘图 |
| 接入重连 | 1/2/4/8 s | 条件退避，不与正常成功路径累加 |
| 自动任务重试 | min(60,2^min(attempt,6)) s，maxRetries=8 | 条件退避；首轮加最多8次重试 |
| SSE重连 | 1/2/4/8/16/30 s | 条件退避；401/403/404停止 |
| 浏览器读取/绘图完成 | 未独立计时 | 不填0 ms；50邻井全流程指标仍待独立验收 |

## 3. 完整路径的输入、判断、阈值与结果

'''+logic+'''

## 4. 当前自动化边界与证据

'''+bounds+'''

[未自动实现分支的源码核验截图](evidence/20261205-automation/automation-boundaries.png) · [北向基准不完整时的拒绝截图](evidence/20261205-automation/tcp-reference-required.png)。前者为源码证据展示，后者为真实接入拒绝；不混作同一类业务运行截图。

本次仅新增整图及文档，不修改业务代码或数据库。原测试已物理清理的记录不为绘图重新生成。[既有测试与构建结果](evidence/20261205-automation/verification.json)、[物理清理结果](evidence/20261205-automation/cleanup.json)保留原有证据含义。

## 5. 实现定位

| 系统路径 | 实现名称 |
| --- | --- |
| 连接器与持久批次 | `ConnectorCenterController`、`AlgorithmGatewayController`、`adapters/realtime.py` |
| 离线解析 | `adapters/source_inspection.py`、`adapters/source_documents.py` |
| 版本/归算 | `AutomationOutbox`、`shared/trajectory/reduction.py`、`revisions.py`、`standard_geometry.py` |
| 调度/快照/触发/通知 | `AutomationCoordinator`、`AutomationInputs`、`AutomationTriggers`、`AutomationPolicy` |
| 井状态/模型/评价 | `DrillingTargetPolicy`、`BuiltinAttitudeService`、`PredictionAssessmentSupport`、`PredictionAssessmentPolicy`、`prediction_assessment.py` |
| 防碰/公共段/明细 | `tasks/anticollision/evaluation.py`、`branch_topology.py`、`CollisionProfileBlocks`、`CollisionEvaluationContext` |
| 场景/求解/约束 | `tasks/replanning/scenarios.py`、`trajectory_planning.py`、`execution.py`、`standard_constraints.py`、`surface_start.py` |
| 推送/图形更新 | `AutomationEventStream`、`automationStream.js`、`drillingUpdates.js`、`drillingAutomation.js`、`useLiveDrilling.js` |

## 6. 生效配置逐项快照

'''+appendix+'''

## 7. 图形文件与核验

两张图各为一个draw.io页面，SVG从浏览器内draw.io编辑器原生导出。图形与文档在可见浏览器核对；检查连线方向、节点遮挡、分支连通、内嵌图、相对链接和参数覆盖。原文档及原六张图的哈希校验见[原文件保护清单](evidence/20261205-system-overview/original-files-before.json)，本轮结果见[整图核验记录](evidence/20261205-system-overview/validation.json)。
'''
(DOCS/'系统完整自动处理流程与时序.md').write_text(text)
(EVIDENCE/'diagram-structure.json').write_text(json.dumps({'flow':flow_stats,'sequence':sequence_stats,'sequenceMessages':len(rows),'frames':len(frames),'sourceBaseline':'61476d5','configurationVersion':23},ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'flow':flow_stats,'sequence':sequence_stats,'messages':len(rows),'sequenceHeight':y,'document':'docs/系统完整自动处理流程与时序.md','originalFilesProtected':len(manifest)},ensure_ascii=False))
