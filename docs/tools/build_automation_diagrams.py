"""Build editable mxGraph documents; SVGs are exported by the draw.io browser editor."""
from pathlib import Path
from xml.etree.ElementTree import Element,SubElement,ElementTree

OUT=Path(__file__).resolve().parents[1]/'diagrams/automation-20261205'
OUT.mkdir(parents=True,exist_ok=True)

class Diagram:
 def __init__(self,name):
  self.file=Element('mxfile',{'host':'app.diagrams.net','type':'device'});p=SubElement(self.file,'diagram',{'name':name,'id':name})
  model=SubElement(p,'mxGraphModel',{'dx':'1500','dy':'2400','grid':'1','gridSize':'10','page':'0','pageScale':'1','pageWidth':'1600','pageHeight':'3000','math':'0','shadow':'0'})
  self.root=SubElement(model,'root');SubElement(self.root,'mxCell',{'id':'0'});SubElement(self.root,'mxCell',{'id':'1','parent':'0'});self.n=0
 def node(self,key,text,x,y,w=420,h=110,kind='process'):
  shape={'process':'rounded=0;','decision':'rhombus;','io':'shape=parallelogram;perimeter=parallelogramPerimeter;','store':'shape=cylinder3;boundedLbl=1;size=15;','sub':'shape=process;','end':'ellipse;','note':'rounded=0;dashed=1;','text':'shape=label;strokeColor=none;fillColor=none;'}[kind]
  color={'decision':'#fff2cc','store':'#dae8fc','end':'#d5e8d4','note':'#f8cecc'}.get(kind,'#f5f5f5')
  c=SubElement(self.root,'mxCell',{'id':key,'value':text,'style':shape+f'whiteSpace=wrap;html=0;fontFamily=Arial;fontSize=15;fontColor=#111827;spacing=10;fillColor={color};strokeColor=#334155;align=center;verticalAlign=middle;','vertex':'1','parent':'1'})
  SubElement(c,'mxGeometry',{'x':str(x),'y':str(y),'width':str(w),'height':str(h),'as':'geometry'});return key
 def edge(self,a,b,text='',direction='down',dashed=False):
  self.n+=1
  anchor={'down':'exitX=0.5;exitY=1;entryX=0.5;entryY=0;','right':'exitX=1;exitY=0.5;entryX=0;entryY=0.5;','left':'exitX=0;exitY=0.5;entryX=1;entryY=0.5;','bottomRight':'exitX=0.5;exitY=1;entryX=0;entryY=0.5;'}[direction]
  c=SubElement(self.root,'mxCell',{'id':'edge'+str(self.n),'value':text,'style':f'edgeStyle=orthogonalEdgeStyle;rounded=0;curved=0;orthogonalLoop=1;jettySize=25;html=0;endArrow=block;endFill=1;strokeColor=#334155;fontSize=14;fontColor=#111827;labelBackgroundColor=#ffffff;'+anchor+('dashed=1;' if dashed else ''),'edge':'1','parent':'1','source':a,'target':b})
  SubElement(c,'mxGeometry',{'relative':'1','as':'geometry'})
 def line(self,key,x1,y1,x2,y2,text='',dashed=False,arrow=True):
  c=SubElement(self.root,'mxCell',{'id':key,'value':text,'style':'rounded=0;curved=0;html=0;strokeColor=#334155;fontSize=14;fontColor=#111827;labelBackgroundColor=#ffffff;endArrow='+('block' if arrow else 'none')+';'+('dashed=1;' if dashed else ''),'edge':'1','parent':'1'})
  g=SubElement(c,'mxGeometry',{'relative':'1','as':'geometry'});SubElement(g,'mxPoint',{'x':str(x1),'y':str(y1),'as':'sourcePoint'});SubElement(g,'mxPoint',{'x':str(x2),'y':str(y2),'as':'targetPoint'})
  if text:SubElement(g,'mxPoint',{'x':'0','y':'-20','as':'offset'})
 def save(self,name):
  if name=='01-realtime-ingest':
   self.root.find("mxCell[@id='b3_0']/mxGeometry").set('x','-180')
   for edge in self.root.findall("mxCell[@source='n3']"):
    if edge.get('target')=='b3_0':edge.set('style',edge.get('style').replace('exitX=1;exitY=0.5;entryX=0;entryY=0.5;','exitX=0;exitY=0.5;entryX=1;entryY=0.5;'))
   self.edge('b3_0','n6','持久批次','bottomRight')
  ElementTree(self.file).write(OUT/(name+'.drawio'),encoding='utf-8',xml_declaration=True)

def flow(name,title,rows):
 d=Diagram(title);d.node('title',title,240,0,920,65,'text');prev=None
 for i,row in enumerate(rows):
  text,kind,*branches=row;y=110+i*210
  d.node('n'+str(i),text,380,y,h=150 if kind=='decision' else 125,kind=kind)
  if prev is not None:d.edge(prev,'n'+str(i), '是' if rows[i-1][1]=='decision' else '')
  for j,(label,content,bkind) in enumerate(branches):
   x=940 if j==0 else -180;bid=f'b{i}_{j}';d.node(bid,content,x,y,400,150 if kind=='decision' else 125,bkind)
   d.edge('n'+str(i),bid,label,'right' if j==0 else 'left')
  prev='n'+str(i)
 d.save(name)

flow('01-realtime-ingest','实时接入、自动清洗解析与轨迹归算',[
 ('pollEnabled\n启动后20 s；每1000 ms检查\n不同连接器8线程，队列128；同连接器防重入','end'),
 ('实时连接器与授权核验\n状态为ENABLED / CONNECTED / RECONNECTING\n权限、模块授权、工程写权限有效','process',('CSV / EXCEL','离线文件导入\n不进入实时轮询；解析可自动并行\n来源、层级和基准待确认时不自动发布','sub')),
 ('pollSeconds间隔及nextAttemptAt已到？\npollSeconds默认1 s，范围1～3600 s','decision',('否','跳过本轮读取\n等待下一次pollEnabled调度','end')),
 ('pendingRecords是否不存在？\n持久批次不存在时才读取协议\nWITS Level 0（TCP）→WITS0 ASCII','decision',('否','重放cursor_json.pendingRecords\n不再消费后续协议记录\n直接执行ACTUAL基线检查','process')),
 ('/internal/connectors/read\nbatchSize默认500，范围1～2000\n传输timeoutSeconds默认5 s，范围1～5 s\nJava HTTP等待上限30 s','io',('读取失败','RECONNECTING\n重连退避1 / 2 / 4 / 8 s\n保留pendingRecords及原游标\n撤销权限→DISABLED','end')),
 ('cursor_json.pendingRecords\n先持久化收到的原始记录及nextCursor\n成功发布之前不推进读取游标','store'),
 ('ACTUAL基线是否存在？\n非空接入批次必须绑定同井眼实钻基线','decision',('否','接入井眼尚未建立实钻基线\n本批保留，记录失败；不创建假测点\n不自动改变工程井状态','end')),
 ('gridRecords → grid_azimuth\n仅归算本批新增测点；不重复旋转父版本\nm / ft、deg / rad统一；真北/磁北→网格北\n缺少磁偏角/收敛角则停止','sub'),
 ('ingestConnectorBatch\n绑定field_id / well_id / wellbore_id\n原始收件箱PENDING持久化；批次回放幂等','store'),
 ('RealtimeIngestor\n有限数；MD≥0；INC∈[0,180]°；AZI∈[0,360]°\nsource+well+sequence+MD去重\n同井多源时间差>1000 ms→隔离','sub',('异常记录','invalid / duplicates / out_of_order_events\nreorder_window默认3 m，范围0～100 m\n已提交水位之前的点隔离；flush=true\n缺序号范围记入missing','io')),
 ('persistRealtimeSurvey → reduce_trajectory\n最小曲率归算；追加/修订保留父版本\n质量与来源核验；事务失败整体回滚','sub'),
 ('ACTUAL不可变新版本 + 当前指针\n同事务写drilling_automation_event\n旧版本保留；同一指针不重复发事件','store'),
 ('成功后提交nextCursor\n记录解析、去重、版本事务和总耗时\n完整率≥99.5%；解析成功率≥99.9%\nP50≤2 s；P95≤5 s；时间偏差≤1 s','process'),
 ('VERSION_CHANGED → AutomationCoordinator\n见“版本、井状态与自动防碰”','end')])

flow('02-automation-collision','版本、井状态与自动防碰',[
 ('drilling_automation_event\nVERSION_CHANGED / CONFIG_CHANGED\nSCOPE_CHANGED / STARTUP\nMODEL_CHANGED、NEIGHBORS_CHANGED按配置开关映射','store'),
 ('enabled及阶段开关、triggerEvents允许？\n200 ms调度；200 ms合并窗口\nreconcile每1000 ms核对指针及关系','decision',('否','不自动排计算任务\n保留正式输入；需启用对应自动处理开关','end')),
 ('PREPARE\n封存本井head、设计版本、邻井、坐标基准\n工程配置version、scope_hash / relations_hash\n质量READY且来源确认；不兼容输入等待处理','sub',('并行分派','仅正钻井→PREDICTION / LEARNING\n预测与实钻扫描分池执行，见图03\nCOLLISION_REPAIR仅补防碰','sub')),
 ('井状态与轨迹版本选择\nACTUAL优先；仅有DESIGN则用DESIGN\nABANDONED、ARCHIVED不进入自动处理\nCOMPLETED可参与防碰及邻井，不预测/再规划','process'),
 ('AutomationTriggers.data\n新样本≥1、进尺≥0 m、间隔≥0 s\n历史修订recalculateOnRevision=true\n输入未变复用；COLLISION_REPAIR独立补评','decision',('未达门槛','WAITING_TRIGGER\n间隔未到则延后；历史修订开关关闭则停止\n不是成功安全评价','end')),
 ('network → 邻井筛选\naabb2d；分段100 m；margin500 m\n手动搜索半径30000 m；尊重已选/排除关系\n各井坐标、深度基准与误差模型统一','sub',('无邻井','NO_NEIGHBORS\n不生成有邻井的安全结论\n预测仍可单独进行偏离评价','end')),
 ('scan_network\nscanStep=1 m；最小曲率；ISCWSA Rev0\n几何+协方差+邻井+配置依赖缓存\n候选井对最多4线程；测深块最多8线程','sub'),
 ('branch_topology\n明确分支关系且验证共用前缀→排除共用段\n分支后的井段继续扫描\n未确认重叠→topology_warnings，保留风险','process'),
 ('risk_level\n中心距≤5 m或SF≤1→RED\n1<SF≤1.5→ORANGE；1.5<SF≤2.5→YELLOW\n其余BLUE；无有效指标UNKNOWN\n失败井对→INCOMPLETE，不判安全','sub'),
 ('结果输入仍为当前版本/关系/配置？\n明细块全部存在后才发布\n旧追加输入≤5 s只允许升级风险\n旧结果不能解除报警或显示当前安全','decision',('否','LAGGING / SUPERSEDED / INCOMPLETE\n保留覆盖井深与原因；合并处理最新输入\n不替代当前有效评价','end')),
 ('anti_collision_task / anti_collision_result\n明细块压缩存储；冻结输入和配置快照\nSUCCEEDED；本轮9邻井端到端4.512 s\n算法0.334 s，HTTP往返0.436 s','store'),
 ('DrillingTargetPolicy.current为正钻井？\nDRILLING且井/井眼未完成、未废弃、未归档','decision',('否','设计井/已钻井仅自动防碰\n设计井可在轨迹再规划栏目调整设计\n当前后台不自动排设计井再规划','end')),
 ('实钻风险达到触发条件→REPLANNING\n见“预测、判断与自动再规划”\n预测/训练已在PREPARE后独立分派','end')])

flow('03-prediction-planning','预测、判断与自动再规划',[
 ('PREPARE封存的正钻井输入\nPREDICTION与COLLISION分池执行\nLEARNING独立调度','end'),
 ('预测输入与模型可用？\nATTITUDE_V1，CPU，至少4个有效测点\n模型仓库模式须READY模型+有效推理适配器','decision',('否','FAILED / RETRY\n模型错误不生成替代预测线\nallowFallback=false','end')),
 ('predict\n传入实钻历史、末测点姿态、同井设计\n内置模型HTTP超时按timeoutSeconds=1 s\nNc=1杆，Np=3杆，杆长9 m，sensorOffset=10 m\n钻头MD=末测点+10；Np终点=末测点+37 m','sub',('内置模型自动训练','新样本≥10且间隔≥300 s；总点数≥10\n首次只建基线；留出比例0.2且标签≥3\n同验证集命中率不退化且未换模才可激活\nLEARNING另通知增量训练调度器，默认关闭','sub')),
 ('预测结果校验与PREDICTION持久化\n未来MD、有限坐标及姿态；绑定模型版本\n实钻扫描未结束则预测防碰延后250 ms','process'),
 ('REPLANNING_ASSESSMENT\nNp评价位置的最坏偏差\n法平面开启，阈值5 m；水平/垂直关闭\n同井已确认设计，同一坐标基准\n预测区间也执行完整邻井防碰','sub',('设计/覆盖不足','WAITING_DESIGN / WAITING_INPUT\n无邻井仅记偏离；不虚构防碰安全\n不完整预测评价禁止判定无需调整','end')),
 ('AutomationTriggers.replan / deviation\nACTUAL / PREDICTED；等级≥ORANGE或偏离超限\n连续1次；LEVEL模式；冷却30 s\n仅正钻井且replanningEnabled=true','decision',('否','不排REPLANNING\n正常预测与风险结果仍持久化、推送','end')),
 ('AutomationInputs.planning\n起点=最新实际测点MD/N/E/TVD/INC/AZI\n靶心与姿态=同井当前已确认设计终点\n显式target及场景target覆盖默认值\n无目标→WAITING_TARGET','sub'),
 ('scenarios.resolve / recognize\n已确认或预测井段碰撞→COLLISION优先\n否则偏离超限→DEVIATION\n未超限→NO_ADJUSTMENT / NOT_REQUIRED\n缺评价→PENDING，不编造方案','decision',('不需调整/缺输入','NOT_REQUIRED / WAITING_PREDICTION\n保留scene_audit与原因','end')),
 ('加载所选场景完整约束快照\ntrajectory_mode=arc-straight；n_segments=3\n圆弧—直线—圆弧，最小曲率法\n不是自动识别J/S井型','process',('分段约束','DEVIATION：弧10～1800 m，DLS0.02～5.999°/30m\nCOLLISION：弧10～1800 m，DLS0.02～10°/30m\n两场景直线10～2200 m、DLS0\nCOLLISION井斜/方位变化率≤8°/30m','sub')),
 ('target_position_method=COORDINATE_CLOSURE\n终点靶心距离严格<0.5 m；姿态误差±0.5°\n分离系数≥1.5且中心距≥5 m\n井斜0.1～95°；弯曲角≤150°；工具面变化≤180°\n可选TARGET_PLANE_DEVIATIONS及绕障必要性判别','sub',('可选靶面约束','TARGET_PLANE_DEVIATIONS\n纵/横/法向偏差≤[0.5,0.5,0.001] m\n靶面法线井斜/方位默认0°，必须存在真实交点\n仍保持靶心<0.5 m与已启用姿态±0.5°','sub')),
 ('solver=ALL\nSLSQP / trust-constr / COBYLA / COBYQA / SLSQP_ECI\n同输入并行；首个通过约束审计的可行结果返回\nmaxiter350；函数评价1200；1起点\n共同求解预算30 s；取消其他求解进程','sub',('初始化与复核','feasibility_max_nfev=200；initial_search_attempts=6\nrandom_seed=20261112；内部靶球0.49 m\nSF缓冲0.03；中心距缓冲0.1 m；加密8格/段\n优化扫描10 m；最终复核1 m；输出测斜≤30 m','sub')),
 ('trajectory / segments / scene_audit\n终点、姿态、全程防碰再次审计\nSUCCESS / FEASIBLE_NOT_CONVERGED / TIMEOUT\nINFEASIBLE / FAILED分别保存，不混为收敛','store'),
 ('automatic_proposal=true\nactivation_state=PROPOSED\n自动保存再规划及防碰设计记录\n不自动切换DESIGN当前指针，不下发钻机指令','end')])

flow('04-publication-faults','结果发布、通知、显示与容错',[
 ('自动阶段执行\nPREPARE / COLLISION快速池2线程\nPREDICTION / REPLANNING / LEARNING慢速池2线程\n同井同阶段串行；数据库SKIP LOCKED领取\nCOLLISION优先、同阶段FIFO','end'),
 ('阶段失败类型？\nWaiting保留WAITING_*；非法参数直接FAILED\n瞬时故障→RETRY，maxRetries=8\n退避min(60,2^min(attempt,6)) s','process',('进程中断','租约60 s；10 s心跳续租\n租约过期恢复未完成阶段\n已提交的版本和前序结果不丢失','sub')),
 ('发布前核验\n输入版本、关系、配置仍兼容？\n共享段规则版本匹配？\n所有防碰profile_blocks存在？','decision',('否','SUPERSEDED / LAGGING / INCOMPLETE\n缺明细块拒绝发布\n不把部分失败当作全井网安全','end')),
 ('AlgorithmResultStore\n结果、输入快照、规则快照、覆盖井深\n任务状态和原因同事务保存','store'),
 ('AutomationPolicy.notify\n等级≥YELLOW；INITIAL / UPGRADE\nMEASURED / BIT / NC / NP按选择范围\nACTUAL报警；DESIGN / PREDICTED提示','decision',('无需通知','同级不反复弹窗\n仍保存评价和可查询任务结果','end')),
 ('drilling_alarm_notification\n每用户未读通知与已阅回执持久化\n同批多井合并为一窗；500 ms汇总\n仅实钻报警播放声音，需浏览器解锁','store'),
 ('AutomationEventStream\n每1000 ms发送变更snapshot与alarm\n认证SSE游标接续；心跳不触发重算/重绘','io'),
 ('subscribeAutomation\n断线1 / 2 / 4 / 8 / 16 / 30 s退避\n401 / 403 / 404停止重连\n回调完成才提交alarm游标；释放旧reader','sub'),
 ('snapshotChanges → latestUpdateQueue\n只有输入/结果/配置修订变化才读取\n请求进行中合并后续更新；64版本几何缓存\n同模块3D/2D显隐、颜色、相机方位联动','process'),
 ('ensureCollision\n多视图共享同井未完成请求；服务端幂等\n补评独立事件COLLISION_REPAIR\n重复提交比较params，并保留silentError','sub'),
 ('实时大屏 / 防碰评价 / 预测展示 / 轨迹再规划\n保留视图操作；模块间视图独立\n错误显示原因，恢复后读取当前有效结果','end')])

# UML-style lifelines; chronological ordering is vertical, messages are horizontal.
def sequence(name,title,participants,messages,notes):
 d=Diagram(title);width=len(participants)*285;d.node('title',title,0,0,width,70,'text');xs=[]
 end=max(m[0] for m in messages)+140
 for i,p in enumerate(participants):
  x=150+i*285;xs.append(x);d.node('p'+str(i),p,x-130,95,260,80)
  d.line('life'+str(i),x,175,x,end,dashed=True,arrow=False)
 for i,(y,source,target,text,response) in enumerate(messages):d.line('message'+str(i),xs[source],y,xs[target],y,text,response)
 for i,(y,text) in enumerate(notes):d.node('note'+str(i),text,20,y,width-40,60,'note')
 d.save(name)
sequence('05-sequence-realtime','TCP实测：实时接入到自动方案（2026-12-05）',[
 'ConnectorCenterController','AlgorithmGatewayController','AutomationCoordinator','NativeEngineSupport','AutomationEventStream','useLiveDrilling'],[
 (245,0,1,'ingestConnectorBatch：解码/收件箱155.717 ms；输入MD1234.257111',False),
 (345,1,0,'ACTUAL1247/outbox；版本事务233.557 ms；连接器总计444.263 ms',True),
 (445,1,2,'11:17:02.884 VERSION_CHANGED；PREPARE 03.356～03.988（0.632 s）',False),
 (555,2,3,'04.004 COLLISION：9邻井；算法1.113319 s（包含在HTTP1.377001 s内）',False),
 (655,2,3,'04.005 PREDICTION，与防碰并行；04.333完成（0.328 s）',False),
 (755,3,2,'实钻05.507入库：接收至入库2.869974 s；预测评价06.421入库',True),
 (855,2,3,'法平面23.37>5 m→DEVIATION；06.775 REPLANNING，3段圆弧—直线—圆弧',False),
 (955,3,2,'16.048任务完成（9.273 s）；SLSQP_ECI SUCCESS；终端误差0.49<0.5 m',True),
 (1055,2,4,'PROPOSED持久化；接收02.637→任务结束16.048共13.411 s',False),
 (1155,4,5,'SSE每1000 ms投递变更；该周期不是实测传输/绘图延迟',False),
 (1255,5,1,'大屏自动显示MD1234.26/预测MD1271.26/9邻井；绘图完成未独立计时',False)
 ],[(1340,'并行分支按其时间戳理解；执行时间不重复累加。9邻井实测，不证明50邻井全流程≤5 s。')])
sequence('06-sequence-repair','本轮实测：自动防碰补评时序',[
 'useLiveDrilling','AutomationCoordinator','AutomationInputs','NativeEngineSupport','AlgorithmResultStore'],[
 (245,0,1,'ensureCollision：2026-12-05 10:52:02.410 创建COLLISION_REPAIR',False),
 (345,1,2,'10:52:06.134 PREPARE开始；排队+上游共3.951 s',False),
 (445,2,1,'PREPARE执行0.043 s；只排COLLISION',True),
 (545,1,2,'10:52:06.361 COLLISION；本阶段输入准备0.070343 s',False),
 (645,1,3,'network-scan：9口邻井；HTTP往返0.435748 s',False),
 (745,3,1,'算法0.334108 s（包含在HTTP往返内，不重复相加）',True),
 (845,1,4,'持久化0.055274 s；10:52:06.922完成',False),
 (945,4,1,'CURRENT / SUCCEEDED；完整端到端4.512365 s',True),
 (1045,1,0,'SSE变更后读取与显示；本轮未单独记录绘图完成时间',True)
 ],[(1130,'本时序为9邻井补评；未覆盖TCP传输、模型推理、自动再规划，不用于证明50口邻井全流程≤5 s。')])
print('Wrote 6 editable draw.io diagrams')
