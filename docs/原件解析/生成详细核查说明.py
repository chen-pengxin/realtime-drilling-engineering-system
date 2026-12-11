"""根据逐份实测输出生成MD。只写 docs/原件解析，不修改解析器或数据库。"""
from __future__ import annotations
import json, re, hashlib
from pathlib import Path
from collections import Counter
from urllib.parse import quote
from 核查工具 import ROOT,DOCS,EVIDENCE,dump
from 基础层级版本核查 import enrich

SNAPSHOT_NOTICE=f'> 修复前审计快照：本文保留当时的原始结果。2026-11-29的代码修复、逐文件对照及浏览器证据请看 [解析匹配修复与回归结果.md](<{DOCS/"解析匹配修复与回归结果.md"}>)；不要把下文旧结果当作最新解析输出。'

LABEL_SOURCE=ROOT/'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/SourceParsedDataController.java'
APPENDIX=ROOT/'ruoyi-vue3/src/utils/appendixTables.js'
LABELS=dict(re.findall(r'\{"(\w+)","([^"]+)"\}',LABEL_SOURCE.read_text()))
LABELS.update({'offset_n':'源表南北偏移','offset_e':'源表东西偏移','source_row':'来源行','source_page':'原件页',
 'source_line':'原页文本行','northing':'绝对北坐标','easting':'绝对东坐标','dip_angle':'靶面倾角','dip_direction':'靶面方位',
 'geographic_coordinates':'经纬度原文','notes':'原文说明','model':'地磁模型','sample_date':'采样日期','declination':'磁偏角',
 'dip_angle':'靶面/磁倾角（依原表语义）','field_strength':'磁场强度','from_md':'起始井深','to_md':'终止井深',
 'survey':'测量记录/井眼','tool_name':'工具名称','description':'说明','type':'类型','from':'起点','to':'终点',
 'channels':'原通道名称与值','timestamp':'时间戳','flow':'排量/流量','formation':'目的层位','depth_datum_elevation_m':'深度基准高程',
 'latitude':'纬度','longitude':'经度','project':'源工程项目','company':'源公司名称','site_name':'源井场名','design_name':'源方案名',
 'coordinate_datum_name':'大地基准名称','projection_zone':'投影分带','survey_date':'测斜日期','survey_program_date':'测斜工具表日期'})
LABELS.update({'northing':'北坐标别名（坐标类型以原表为准）','easting':'东坐标别名（坐标类型以原表为准）','source_table':'来源表定位'})
GROUPS={'targets':'靶区数据','design_nodes':'设计轨道节点数据','design_details':'设计轨道详细数据','survey':'实际轨迹测斜数据','target_points':'实钻轨迹入靶数据'}
PROVENANCE={'raw_cells','raw_text','source_row','source_page','source_line','source_column','source_label','source_locator','is_key_node','locator','source','reference'}
PATH='工程项目管理 → 区块 → 井场 → 井 → 井眼 → '
PAGES={
 'basic':PATH+'基础数据；文件导入行 → 解析内容查看 → 基础数据',
 'targets':PATH+'靶区数据', 'design_nodes':PATH+'设计轨道节点数据',
 'design_details':PATH+'设计轨道详细数据','survey':PATH+'实际轨迹测斜数据',
 'target_points':PATH+'实钻轨迹入靶数据','mwd':'文件导入行 → 解析内容查看 → 随钻测量数据',
 'tools':'轨迹再规划 → 测斜报告 → 测斜工具分段（确认发布后从版本参考读取）'}
TABLES={'basic':'drilling_source_document.metadata_json → engineering_tables.basic；工程表查询接口读取。不是已更新井/井场基础表的证明。',
 'targets':'确认后 importTargets → drilling_target.geometry_json；必须具有 name。',
 'design_nodes':'确认后保存至轨迹版本 reference_json.design_nodes，与设计详细点共用业务版本。',
 'design_details':'确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。',
 'survey':'确认所选提取表并通过参考系/清洗校验后 → drilling_survey_version、drilling_trajectory_version 和测点表。',
 'target_points':'importActualTargets → drilling_trajectory_target_point（井眼和实钻版本必须已确定）。',
 'mwd':'importMeasurements → drilling_source_measurement.values_json/units_json。',
 'tools':'drilling_document_section，发布时将 TOOL_PROGRAM.records 复制至版本 reference_json.survey_tool_program。'}
CANONICAL=set(dict(re.findall(r'\{"(\w+)","([^"]+)"\}',LABEL_SOURCE.read_text())))
ui=APPENDIX.read_text()
def blockkeys(start,end):return set(re.findall(r"c\('([^']+)'",ui.split(start,1)[1].split(end,1)[0]))
BASIC_KEYS=blockkeys('export const basicColumns=','export const targetColumns=')
TRAJ_KEYS=blockkeys('export const trajectoryColumns=','export const targetPointColumns=')|{'horizontal_length','apparent_horizontal_length'}
TARGET_KEYS=blockkeys('export const targetColumns=','export const trajectoryColumns=')|{'name'}
HIT_KEYS={'target_no','md','inclination','azimuth','tvd','closure_distance','closure_azimuth','offset','longitudinal_offset','lateral_offset','remark'}

def cell(v):
    if v is None:return '空值'
    if isinstance(v,bool):return '是' if v else '否'
    if isinstance(v,(dict,list)):v=json.dumps(v,ensure_ascii=False,separators=(',',':'))
    elif isinstance(v,float):v=format(v,'.12g')
    return str(v).replace('|','\\|').replace('\n','<br>').replace('\r','')
def link(name,path):return f'[{name}](<{str(path).replace("#","%23")}>)'
def mdtable(headers,rows):
    return ['| '+' | '.join(map(cell,headers))+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(cell,r))+' |' for r in rows]+['']
def data_table(rows):
    if not rows:return ['本次输出为0条。','']
    keys=[]
    for row in rows:
        for k in row:
            if k not in PROVENANCE and k not in keys:keys.append(k)
    if any('source_row' in r for r in rows):keys.append('source_row')
    if any('source_page' in r for r in rows):keys.append('source_page')
    return mdtable(['序号']+[f'{LABELS.get(k,k)} `{k}`' for k in keys],[[i+1]+[r.get(k) for k in keys] for i,r in enumerate(rows)])

def equivalent_alias(key,rows):
    alias={'northing':'north','easting':'east'}.get(key)
    return bool(alias and rows and all(row.get(key)==row.get(alias) for row in rows))

def zero_reason(number,key,engineering):
    if number==15:
        return '原文有多井测斜/坐标表和误差表，但当前没有形成对应业务轨迹；属于漏解析，见第7节和第150页截图。' if key=='survey' else '当前组为0；不能据此断言163页原件无相关内容。已确认的原文漏项列在第7节，未确认内容保留原文待核查。'
    if number in (16,19):return '原件是提前完钻变更说明和井身结构/套管表，没有逐点MD、井斜、方位轨迹表或独立靶点表；本组不应虚构记录。3379m等本井深度候选的漏项另列第7节。'
    if number==10:return '井级汇总报告只有方案/测斜记录目录，没有逐测点轨迹或命中表；目录已抽取，不等于本组可以生成可计算数据。'
    if key=='targets':
        if number==18:return '原文设计列有6组靶点值，但当前targets为0；属于设计列未匹配，见第7节。'
        if number==17:return '完整工作表未见明确靶点名称、靶区或中靶专表。无标题辅助计算列尚未确认用途，不能当作靶区记录。'
        return '本文件提供测斜/设计轨迹点，没有独立Design Targets/靶区参数表；轨迹末点存在不等于原件提供了靶区半径或靶面姿态。'
    if key=='target_points':return '这是设计资料，没有本井实际命中表；不能把设计靶点或邻井资料当作实钻命中。' if engineering.get('trajectory_kind')=='DESIGN' else '原文没有可直接确认的本井实钻命中专表；不把最后一个测点自动改成命中靶点。'
    if key=='survey':return '这是设计资料，没有本井实钻逐测点表；当前设计数据不应生成实钻版本。'
    if key in ('design_nodes','design_details'):
        if number==18:return '井史设计靶点列有坐标/MD/TVD，但未提供完整设计节点逐点方向表；缺少井斜/方位时不能补零构造设计轨迹。'
        if engineering.get('trajectory_kind')=='ACTUAL':return '这是实钻资料，不是设计节点或设计详细表；实钻表与设计表分开管理。'
        return '原文是Planned Survey/SURVEY LIST轨迹表，没有独立标注的设计节点表；不能仅取首末点后声称原文节点已经识别。'
    return '本组没有业务记录，原因以第7节和原文处理清单为准。'

def add_gap(items,category,title,evidence,current,expected,reason,action):
    items.append({'类别':category,'问题':title,'原文位置和内容':evidence,'当前输出':current,'系统应对应位置':expected,'原因或边界':reason,'后续应处理':action})

def gaps_for(number,r,raw):
    items=[];meta=r['metadata'];basic=meta['engineering_tables']['basic'];engineering=r['engineering'];blocks=r['document']['blocks']
    def gap(cat,title,src,current,dest,why,fix):add_gap(items,cat,title,src,current,dest,why,fix)
    text=next((b.get('text','') for b in raw['blocks'] if b['locator']=='text:original'),'')
    if text:
        native={a.strip():b.strip() for line in text.splitlines() if ':' in line for a,b in [line.split(':',1)]}
        for label,key,dest in [('Bottom Hole MD','actual_depth_m' if engineering.get('phase')=='ACTUAL' else 'design_depth_m','井眼基础数据的完井/设计井深'),
                               ('Bottom Hole TVD','design_tvd_m','井底/目标垂深（须区分设计与实钻）'),
                               ('Bottom Hole NS','well_bottom_north','井底纵坐标'),('Bottom Hole EW','well_bottom_east','井底横坐标')]:
            if native.get(label) and key not in basic:
                gap('原文有但未解析为业务字段',label,f'text:metadata：{label}: {native[label]}','仅文件参数原文；engineering_tables.basic 无 '+key,dest,
                    '本地文本头部读取了参数行，但工程基础字段构造未转换这些英文标签；不能以轨迹末点存在替代该字段匹配。','增加带设计/实钻类别的头部字段转换，保留m单位及原文证据。')
        if native.get('Surface NS') and r.get('trajectories'):
            ref=r['trajectories'][0]['reference']
            source_n=float(native['Surface NS'].removesuffix('m'));source_e=float(native['Surface EW'].removesuffix('m'))
            if abs(ref.get('wellhead_north',source_n)-source_n)>.01 or abs(ref.get('wellhead_east',source_e)-source_e)>.01:
                gap('已解析但语义/参考点不一致','Surface井口与相对偏移原点混用',f'Surface NS={source_n}；Surface EW={source_e}；首行offset_n/offset_e见完整轨迹表',
                    f"基础数据井口=({basic.get('north')},{basic.get('east')})，trajectory.reference.wellhead=({ref.get('wellhead_north')},{ref.get('wellhead_east')})",'轨迹误差参数 → 井口坐标、归算原点',
                    'parse_statoil以绝对坐标减源表偏移得到偏移原点，却把该点命名为wellhead；不一定等于Surface标注的井口。','区分井场偏移原点和本井井口；发布/归算前应保持同一参考点。')
        if engineering.get('parent_wellbore')=='Well Ref. Point':
            gap('已解析但不应匹配为工程节点','参考点被放进父井眼字段','Drilled From: Well Ref. Point','engineering.parent_wellbore=Well Ref. Point','工程层级中的父井眼',
                '此字符串是井参考点说明，不是井眼身份。','保留为起算说明，不能据此创建父井眼。')
        if not engineering.get('site'):
            gap('原文缺少明确层级标签','井场名称未明确','原文FIELD: SLEIPNER；WELL/WELLBORE有值；没有独立SITE标签；Volve F只出现在外部文件名',
                'engineering.site为空','导入表单的井场关联','源FIELD是源项目/坐标项目语义，不宜无条件当作中文井场或区块。','采用用户锁定的上级井场，或人工确认；不要补造字段。')
        program=next((b for b in blocks if b.get('semantic_type')=='TOOL_PROGRAM'),None)
        if program and program.get('records') and not any(v.get('tool_name') for v in program['records']):
            gap('已解析但匹配不完整','文本测斜工具记录缺工具名称和测量记录列','text:tools；原文H起止井深后包含测量记录名称与冒号后的工具说明',
                'records只有type、from_md、to_md、description；无survey/tool_name','轨迹再规划 → 测斜报告 → 测量记录/工具名称',
                '起止井深和整段说明已读取；页面有survey/tool_name独立列，文本解析器没有拆分。','拆分冒号两侧与工具名称，保留原文；不能声称这些列已填好。')
    for b in blocks:
        if b.get('semantic_type')=='MAGNETICS' and b.get('records'):
            record=b['records'][0]
            gap('已解析但未匹配到专用字段','地磁记录尚未自动接入工程磁参数',f"{b['locator']}：{record.get('raw_text',record)}",
                f"模型={record.get('model')}，磁偏角={record.get('declination')}，磁倾角={record.get('dip_angle')}，磁场强度={record.get('field_strength')}；基础数据magnetic_declination={basic.get('magnetic_declination')}",
                '基础数据磁偏角；轨迹误差参数的地磁参考','地磁数据保留在来源段records中；当前基础字段构造没有将declination等字段自动映射。','按采样日期及原模型证据接入；不把原始地磁记录冒充已启用的计算参数。')
        if b.get('semantic_type')=='TARGETS' and b.get('records'):
            fields=sorted(set().union(*(set(v) for v in b['records']))&{'dip_angle','dip_direction','geographic_coordinates','offset_north','offset_east'})
            if fields:gap('已解析但正式靶区未承接全部字段','设计靶点附加属性丢在来源段',b['locator']+'；完整原表和records见下方',
                         '来源段含'+', '.join(fields)+'；engineering_tables.targets主要保留名称、绝对坐标、TVD、形状和说明','靶区数据与靶面姿态',
                         '源表靶面倾角/方位与井斜/方位不是同一含义；当前靶区页面也没有对应姿态栏。','先确定靶区业务结构与页面字段，再带证据映射，不能把靶面倾角当成轨迹井斜。')
    if number==10:
        gap('已解析但未建立版本关联','8行Plans是方案目录，不是8条轨迹', 'compass:plans 原表8行；有方案名、主方案、起止井深、日期、版本',
            '目录保存在document.blocks；trajectories为空','文件版次/设计业务版本关联',
            '目录行没有逐测点MD/INC/AZI，不能创建8个可计算轨迹版本。','保留目录，并按方案身份关联另行提供的PLAN/PROTOTYPE原件；不创建8个井眼。')
    if number==14:
        gap('已解析但字段值错误','投影分带误读为工具说明','text:metadata：Map-Zone: Zone 31N (0 E to 6 E)；工具末行PROJECTION : BLIND DRILLING',
            'metadata.projection_zone=BLIND DRILLING；crs缺失，但轨迹reference.coordinate_system仍带Zone 31N','基础数据 → 大地坐标系/轨迹误差参数',
            '跨行正则将PROJECTION工具说明误作分带标签；存在两个互相矛盾的参考字段。','限定行首Map-Zone标签，区分投影点工具名称与地图投影。')
    if number==15:
        gap('原文有但未解析为业务轨迹','多井报告中的测斜表全部未形成轨迹','PDF第107–115、123–131、139–151页包含多井测斜/坐标表；第150页首点198,50/0,00/0,00/198,50，绝对北坐标6 478 566,69，东坐标435 046,49',
            'trajectories=[]；survey=[]；business_measurements.records=[]','各井眼 → 实际轨迹测斜数据',
            '同一PDF拼接多个报告，且采用小数逗号、空格千位分组；当前Compass单报告识别未产生这些业务表。不能把PARSED等同已导入测斜数据。',
            '按报告/井眼边界拆分，按原文区域设置读取小数，再匹配逐测点列；每个分支分别人工确认。')
        gap('原文有但未解析为误差数据','原文误差传播表没有进入不确定性数据','PDF第146–149页；第146页明确Output errors are at: 2.45 sigma，并列Highside Error/Bias、Lateral Error/Bias、Vertical Error/Bias、Semi-major/Semi-minor Error、Tool',
            '只保留逐页原文，未形成来源协方差或不确定性记录','轨迹误差参数/误差椭球来源数据',
            '既未解析多级误差表头，也未绑定每个MD的工具和误差值；原文2.45sigma尚未进入业务参数，不能将半轴直接当协方差。','按原文2.45sigma及轴方向识别表头、偏差与误差，再做有依据的转换；不虚构协方差。')
        gap('已解析但层级含混','多井标题没有拆为独立井眼','封面/正文同时涉及15/9-F-1、F-1 A、F-1 B；第150页明确Well=F-1，Wellbore=F-1 B',
            'engineering.well=15/9-F-1, F-1 A, F-1 B；wellbore为空；site=V olve F','区块/井场/井/井眼关系',
            '多个身份被拼在一个字段，且V olve F带异常空格。','按章节拆分子数据集；不要把拼接字符串或方案名建成井/井眼。')
    if number in (16,19):
        loc='PDF第6页 表3-1-1' if number==16 else 'table:1 表3-1-1'
        gap('原文有但未解析为基础字段','变更后3379m井段未进入深度字段',loc+'：三开井段3379m；变更原因为提前完钻',
            'basic无design_depth_m/actual_depth_m','井基础资料/井眼基础数据的深度信息',
            '数据处于井身结构表内；套管参数应排除，但不能因此把系统需要的井深候选一并漏掉。变更设计与实际完钻的语义需确认。','只抽取经上下文确认的本井深度，不导入套管明细；由人工确认它是变更设计深度还是实际完钻深度。')
        gap('原文有但业务字段覆盖不全','1.2.2设计依据没有完整合并','1.2.1为提前完钻申请；1.2.2为《长庆油田分公司2023年天然气产能建设部署方案及实施细则》、技术标准、规范',
            'basic.design_basis主要为1.2.1申请文本','基础数据中的设计依据','解析器取了一个依据段落，尚未保留两种依据的分类。','分别保留变更依据、原设计依据或带标签合并，避免覆盖。')
    if number==17:
        gap('已抽取原单元格但未匹配用途','主表未命名辅助列没有绑定井口/绝对坐标','sheet:单点数据 第1行N列19444208.738、O列4182015.245；末尾存在未命名的绝对坐标计算值',
            '原单元格保留；basic无north/east；轨迹仅匹配有表头的相对东/北坐标','井口坐标与坐标归算','这些列没有明确字段名，不能仅凭数值大小自动当井口或靶点。','让人工确认辅助列用途，并与有标签原件的同井井口证据交叉核验。')
        gap('已抽取但不足以形成轨迹','Sheet1只有设计MD/TVD曲线数据','sheet:Sheet1：表头测深/垂深，130个数据行，末点4240.69/2427.73',
            '原表保留，但没有INC/AZI，不进入独立轨迹','设计轨道详细数据','缺少最小曲率求解所需方向量；这不是可以直接补零的数据。','标为二维曲线辅助数据；可关联设计资料，但不虚构方位/井斜。')
        gap('原文没有明确的专用表','不能把无标题计算列当实钻靶点','本次完整11个原始块、所有工作表单元格未出现“靶”标签；末尾仍是测斜记录，不存在李20-24样例的带靶区名称尾表',
            'target_points=[]','实钻轨迹入靶数据','此原件与先前李20-24的XLSX格式不同，不能为了补条数而猜靶点。','实钻靶点使用本批井史中的明确表格；辅助列如需采用须人工指认。')
    if number==17:
        gap('已解析但用途/版本尚未分开','设计二维曲线也进入了测量记录集合','sheet:Sheet1 130行MD/TVD辅助曲线，末点4240.69m；实钻单点表末深3379m',
            'business_measurements共516条=单点249+25米137+Sheet1的130条','随钻测量数据及其绑定的设计/实钻版本',
            'measurements按MD/TVD可读就收集，没有仅凭表内数值区分设计辅助曲线和实钻测量；若不按来源locator筛选，可能关联到同一个实钻版本。','在确认界面区分每个来源表的用途，明确选择测量来源，避免把设计深度当作已钻进度。')
    if number==18:
        gap('原文有但未解析为设计靶区','井史中设计列的6组靶点没有进入targets','legacy:table:1；设计列有A/B/C/D/E/E六组，含设计MD、TVD、N/E和位移/方位',
            'targets=[]；只解析了实际列','靶区数据；设计与实钻必须分开','_completion_card_targets只处理实际列。设计列有明确数值，不能称原文未提供。','为设计列单独建来源映射；末两组原文都写E，应标记源数据重名，不能擅自改成F。')
        gap('原文有但未解析为偏差字段','横向/纵向偏差及方向说明遗漏','legacy:table:1 靶点A：横向偏差12.86（左偏）、纵向偏差5.34（推后）；B/C亦有相同字段',
            'target_points中无lateral_offset/longitudinal_offset','实钻轨迹入靶数据 → 横偏/纵偏',
            '当前别名只匹配左右偏差/横偏、前后偏差/纵偏，未覆盖横向偏差/纵向偏差；左右/前后方向也未保留。','补齐别名并保留方向；按明确约定转换正负，不能只取首个正数。')
        gap('已解析但语义错误','提前完钻说明被当作靶点D入靶','legacy:table:1 D组实际格：提前完钻；完钻井深3379m、垂深2434.90m、井底N4183170.135/E19443791.87；D设计MD3641m',
            'target_points第4条={target_no:靶点D,md:3379}；其他几何字段为空','完井信息/最后测点，而非已命中的D靶点',
            '判断条件仅为实际格能找到一个MD，没有识别“提前完钻”。这4条不等于4个有效命中。','把该格拆为完钻说明；前三个明确实际靶点与未到达D/E分开。')
        gap('已解析但方向语义丢失','上下偏差只保留数值','legacy:table:1 A为4.63上偏、B为4.13下偏、C为3.09下偏',
            'vertical_offset均为正数4.63/4.13/3.09','实钻入靶数据的垂向偏差与方向','数字提取未保留上/下方向，且正式入靶表当前没有垂偏专栏。','保留原文方向，并在确定正向约定后转换；不能把三个正数当同一偏差方向。')
    if number in (20,21):
        gap('已解析但业务字段名未对齐','补心海拔1145.527没有进入补心海拔字段','table:14 第2行井口（复测），海拔H=1145.527，备注=补心海拔；table:1地面海拔1135.927、补心距9.6m',
            'basic.depth_datum_elevation_m=1145.527；basic.kelly_bushing_elevation_m缺失','基础数据 → 补心海拔，不能填入地面海拔',
            '靶点表井口行提取了高程，但输出的是基准高程键，前端基本表读kelly_bushing_elevation_m。','将有原文明示的补心高程映射到对应键，同时保留地面海拔及补心距。')
        gap('已解析但数值不完整','磁偏角漏掉41角分','table:1 第9行：磁偏角（西偏）-3°41＇',
            'basic.magnetic_declination=-3.0','基础数据/轨迹误差参数 → 磁偏角',
            '角度解析未覆盖全角角分符号。按原意应约为-3.683333°；此值仅供人工核查，未替换系统输出。','覆盖全角角分及西偏符号，保留原串，再做范围/符号校验。')
        gap('已解析但设计/实钻语义错误','设计文件4241m进入actual_depth_m','table:1 第7行：目的层位8#煤；完钻井深4241m；文档明确为工程设计',
            'entity_basic.values.WELL.actual_depth_m=4241；basic无design_depth_m','设计井深，不应覆盖实际完井井深3379m',
            'entity_basic按“完钻井深”字面取actual_depth_m，没有结合设计文档角色。','在设计资料里标记计划完钻深度；确认后的实际井深仅来自实际资料。')
        gap('已解析但层间清洗不一致','水平井没有在实体基础信息路径规范化','table:1 第6行井型=水平井；解析器engineering已规范为定向井',
            'engineering_tables.basic.well_type=定向井；entity_basic.WELL.well_type=水平井','井基本资料 → 井型（直井/定向井）',
            'importEntityBasic只接受VERTICAL/DIRECTIONAL或直井/定向井；水平井支路值不被该入库方法采用。','共用同一规范化结果，避免基础展示成功而实体更新被跳过。')
        gap('原文有但未匹配到业务字段','钻井目的及目的层位未正确提取','table:1 第5行钻井目的为长段中文说明；第7行目的层位=8#煤',
            'basic无drilling_purpose；engineering.formation是一段“根据地震、地质综合论证…”文本','井基本资料 → 钻探目的/目的层',
            '“钻井目的”“目的层位”别名及同一行标签边界未完整覆盖。','采用表1-2-1标签和值，而不是从叙述段落截取半句。')
    for t in r.get('trajectories',[]):
        for key in sorted(set(t.get('mapping',{})) & {'offset_n','offset_e'}):
            gap('已解析但解析内容查看未匹配同名列','源轨迹偏移字段 '+key,t['locator']+'列映射'+str(t['mapping']),
                key+'='+cell(t['rows'][0].get(key)),'解析内容查看的南北/东西位移列',
                '源轨迹字段名为offset_n/offset_e，接口白名单采用offset_north/offset_east；来源JSON仍保留原值，专用轨迹表可能通过坐标归算另算偏移。',
                '明确别名转换及偏移原点，不把重新计算的值误称为源字段原样展示。')
    measurement_records=meta.get('business_measurements',{}).get('records',[])
    for key in sorted({k for row in measurement_records for k in row.get('values',{})}-CANONICAL-{'channels','timestamp'}):
        gap('已解析但解析内容查看没有对应列','测量字段 '+key,'metadata.business_measurements.records.values',
            key+'有值；原通道及单位见完整JSON','解析内容查看 → 随钻测量数据',
            '测量字段存在但解析内容接口白名单没有同名列；本次未写入drilling_source_measurement。','统一测量字典和页面字段，例如flow与flow_rate的别名；确认单位后再接收。')
    # 字段确实被提取但前端白名单/专用表没有采用：逐字段计数，不能只泛称“额外字段”。
    for group,title in [('basic','基础数据'),*GROUPS.items()]:
        rows=[basic] if group=='basic' else meta['engineering_tables'].get(group,[])
        allowed=BASIC_KEYS if group=='basic' else TARGET_KEYS if group=='targets' else HIT_KEYS if group=='target_points' else TRAJ_KEYS
        for key in sorted(set().union(*(set(v) for v in rows)) if rows else set()):
            if key in PROVENANCE or key in allowed or equivalent_alias(key,rows) or key in {'well','wellbore','block','field','site','well_group','name','target_name','coordinate_type','radius_operator'}:continue
            count=sum(v.get(key) is not None for v in rows)
            gap('已解析但专用表未直接展示',title+'字段 '+key,f'本次engineering_tables.{group}，{count}条记录有值',
                key+'='+cell(next(v[key] for v in rows if v.get(key) is not None)),PAGES.get(group,title),
                '该键不在当前专用页面的列定义中；可能仍保存在来源JSON中。'+('解析内容查看的列白名单也不含此键。' if key not in CANONICAL else '解析内容查看可显示此键，专用页仍无该列。'),
                '确认是否是现有业务所需字段，再统一数据键/页面列；不要把保存在JSON当成页面已展示。')
    return items

def coverage(raw,r):
    result=[];trajectories=r.get('trajectories',[]);engineering=r['metadata']['engineering_tables']
    for b in raw['blocks']:
        locator=b['locator'];semantic=b.get('semantic_type','');count=len(b.get('records') or b.get('rows') or [])
        candidates=[t for t in trajectories if t['locator'].startswith(locator) or locator=='text:survey' and t['locator']=='SURVEY LIST']
        if candidates:state='已形成轨迹提取表：'+','.join(str(len(t['rows']))+'点' for t in candidates)
        elif semantic=='CASING':state='业务范围明确排除：套管；不计为解析失败'
        elif semantic=='TARGETS':state='已形成靶区结构' if engineering.get('targets') else '保留原表，未形成靶区结构'
        elif semantic=='TOOL_PROGRAM':state='工具分段records已提取，可由版本引用' if b.get('records') else '仅表头/原表，未形成工具分段records'
        elif semantic in ['MAGNETICS','VERTICAL_SECTION','PLANS','SURVEYS']:state='来源段已提取；专用业务映射见缺口表'
        elif b['type'] in ['FIGURE','CHART']:state='原图/原图表保留；未把像素反推为业务数值'
        elif b['type']=='TEXT':state='正文已抽取；不等于其中每个业务字段均已解析'
        else:state='原表已抽取；未证明整表已经匹配到业务表'
        result.append({'locator':locator,'title':b.get('title'),'type':b['type'],'semantic':semantic,'rows':count,'state':state})
    return result

def basic_source(raw,key,value,metadata):
    evidence=metadata.get('subject_basic_form',{}).get('evidence',[])
    matches=[e for e in evidence if e.get('field')==key]
    if matches:return '; '.join(f"{e['locator']} 第{e['source_row']}行 第{e['source_column']}列：{e['raw_value']}" for e in matches)
    evidence_key={'coordinate_system':'crs','north':'wellhead_north','east':'wellhead_east'}.get(key,key)
    supplied=[e for e in metadata.get('survey_metadata_evidence',[]) if e.get('field')==evidence_key]
    if supplied:return '；'.join('读取器保留的参数证据：'+str(e.get('text')) for e in supplied)
    patterns={'well':r'井号|井名|WellName|^Well$', 'well_type':r'井型|WellType','well_category':r'井别',
      'operator_name':r'施工单位|钻井单位|钻井作业单位|承钻单位','engineer':r'工程师|编写|编制',
      'project_name':r'项目名称|项目组','project_group':r'项目组','risk_level':r'风险级别',
      'design_basis':r'设计依据|变更依据','change_reason':r'变更原因','location':r'地理位置|行政位置',
      'structural_position':r'构造位置|^构造','elevation':r'地面海拔|地面高程',
      'kelly_bushing_elevation_m':r'转盘面海拔|补心海拔','kelly_height':r'补心距|补心高度',
      'depth_datum_elevation_m':r'补心海拔|基准高程','magnetic_declination':r'磁偏角|MagneticDeclination',
      'north':r'纵坐标|北坐标|SurfaceNS|Northing','east':r'横坐标|东坐标|SurfaceEW|Easting',
      'design_depth_m':r'设计井深|设计完钻井深','actual_depth_m':r'完钻井深|完井井深|实际井深',
      'block':r'地区|区块','field':r'井组|井场','well_group':r'井组|井场'}
    pattern=patterns.get(key);found=[]
    ordered=sorted(raw['blocks'],key=lambda b:0 if b.get('semantic_type')=='BASE_DATA' or b['locator']=='text:metadata' else 1)
    for b in ordered:
        for ri,row in enumerate(b.get('rows',[]),1):
            compact=' '.join(re.sub(r'\s+','',str(c)) for c in row)
            if pattern and re.search(pattern,compact,re.I):
                found.append(f"{b['locator']} 第{ri}行："+' / '.join(str(c).replace('\n',' ') for c in row if c!=''))
        for line in b.get('text','').splitlines():
            if pattern and re.search(pattern,re.sub(r'\s+','',line),re.I):found.append(b['locator']+'：'+line)
        if found:break
    return '；'.join(found[:2]) if found else '当前结果没有足够来源标记反向确定唯一单元格；见完整原文，不用别的井/同值单元格冒充来源。'

def build():
    records=json.loads((EVIDENCE/'输入清单.json').read_text());summary=[]
    java=ROOT/'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling'
    parser_hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'algorithm-server/app/adapters/source_documents.py',ROOT/'algorithm-server/app/adapters/document_structure.py',ROOT/'algorithm-server/app/adapters/engineering_tables.py',LABEL_SOURCE,APPENDIX,
        java/'EngineeringFileIdentity.java',java/'EngineeringLibraryService.java',java/'SourceRegistryController.java',java/'EngineeringTableService.java',
        ROOT/'ruoyi-vue3/src/views/drilling/basic/CatalogPage.vue',ROOT/'ruoyi-vue3/src/views/drilling/basic/survey/SourceUploadDialog.vue']}
    dump(EVIDENCE/'核查所依据代码指纹.json',parser_hashes)
    for item in records:
        n=item['number'];folder=EVIDENCE/f'{n:02d}'
        r=json.loads((folder/'当前解析器完整输出.json').read_text());raw=json.loads((folder/'未清洗原文结构.json').read_text());run=json.loads((folder/'本次运行.json').read_text())
        clean=json.loads((folder/'轨迹清洗结果.json').read_text());meta=r['metadata'];tables=meta['engineering_tables'];eng=r['engineering']
        hierarchy_md,basic_md,identity_audit=enrich(n,r,raw,run,records,EVIDENCE,ROOT,mdtable,link,
            list(dict.fromkeys(re.findall(r"c\('([^']+)'",ui.split('export const basicColumns=',1)[1].split('export const targetColumns=',1)[0]))),
            {**LABELS,**dict(re.findall(r"c\('([^']+)','([^']+)'",ui.split('export const basicColumns=',1)[1].split('export const targetColumns=',1)[0]))})
        dump(folder/'基本信息层级版本核查.json',identity_audit)
        gaps=gaps_for(n,r,raw);inventory=coverage(raw,r);dump(folder/'逐项缺口.json',gaps);dump(folder/'原文处理清单.json',inventory)
        source=Path(item['source']);title=source.name
        out=[f'# {title} 解析及系统匹配核查','',SNAPSHOT_NOTICE,'',f'<!-- source-path: {source} -->','本次检查对象为 `realtime-drilling-engineering-system`。这里记录当前解析器真正返回的值及现有前后端接收关系；没有修改解析器、没有上传、没有确认发布、没有连接数据库。下文“已匹配”表示已有字段接收路径，不表示这份原件本次已经在系统页面或数据库中出现。','',
             '## 1 原件和本次结论','',f'原件：{link(title,source)}。', '']
        out+=mdtable(['检查项','本次结果'],[['SHA-256',run['sha256']],['文件字节数',run['source_bytes']],['真实格式',run['format']],['检查时间',run['executed_at']],
             ['解析器状态',run['status']],['业务匹配结论','部分匹配，存在下列具体缺口' if gaps else '未发现已核对范围内的缺口'],['本次解析耗时（秒）',round(run['parse_seconds'],6)],
             ['原文独立复核耗时（秒）',round(run['independent_structure_seconds'],6)],['是否写入数据库','否'],['是否修改原件','否，前后SHA-256一致']])
        method={'pdf':'pdfplumber读取页面文字/字符位置；Compass报告再按版式识别表头和记录。另用PyMuPDF独立逐页读取原文，关键页已渲染截图。',
                'doc':'通过现有legacy-office-reader.jar调用Apache POI HWPF读取Word 97–2003正文、表格、原图定位；原件以临时副本交给Java，不改原件。',
                'docx':'python-docx/OOXML逐段读取正文、表格、合并单元格和内嵌表；图像仅保留来源位置，不当成业务数值。',
                'xls':'xlrd读取工作表、原始单元格和合并区域；原图/图表借助Office转换副本提取；按工作表表头识别业务列。',
                'text':'按编码候选读取无后缀文本；本文件实际编码为'+str(meta.get('encoding'))+'。识别HEADER INFORMATION、参数标签、Survey Program与SURVEY LIST，再按原列解析数值。'}.get(run['format'],'按文件魔数识别实际类型，方法见当前解析器完整输出。')
        out+=['### 1.1 本文件实际经过的方法','',method,'',
              '读取之后，当前engineering_tables把基础、靶区、节点、详细点、实测和入靶分组；entity_basic另外产生实体资料候选；business_measurements按允许字段收集测量。核查工具随后直接调用现有clean_rows：校验MD/角度有限值与范围、按MD排序、区分重复和同深度冲突、标记狗腿度异常，不自行补值。','']
        out+=mdtable(['阶段统计字段','实测耗时（ms）'],[[k,v] for k,v in r.get('timings',{}).items()])
        out+=mdtable(['结构核对项','数量'],[['未清洗原文块',len(raw['blocks'])],['业务过滤后原文块',len(r['document']['blocks'])],['原始表格',sum(b['type']=='TABLE' for b in raw['blocks'])],['原图/图表对象',sum(b['type'] in ('FIGURE','CHART') for b in raw['blocks'])],['轨迹提取对象',len(r.get('trajectories',[]))]])
        out+=['解析状态 `PARSED` 只说明读取流程没有抛出异常，不能据此认定所有业务字段完整或匹配正确。未提供、未解析、已解析未匹配、主动排除在本报告中分别列出。','',
              '### 1.2 当前最需要核对的内容','']
        out+=mdtable(['序号','类别','具体问题'],[[i+1,g['类别'],g['问题']] for i,g in enumerate(gaps)]) if gaps else ['本次未发现缺口。','']
        out+=['## 2 工程身份与版本如何对应系统','']
        fields=[('source_project','源工程项目'),('block_code','源区块编码'),('block','区块名称'),('site','井场'),('field','井场字段'),('well','井'),('wellbore','井眼'),('well_group','井组'),
                ('parent_wellbore','来源父井眼/起算说明'),('outcome_name','方案名称'),('series_name','方案系列'),('business_revision','源业务修订号'),('phase','源方案阶段'),('trajectory_kind','轨迹类别'),('usage_state','解析器内部资料标签'),('multi_well','是否多井')]
        out+=mdtable(['原始结构字段','中文含义','当前值','如何处理'],[[k,l,eng.get(k),'空值须结合原文确认，不能猜值' if eng.get(k) in ('',None) else '保留源身份；确认工程层级后才能建立正式关系'] for k,l in fields])
        extra_identity=[{'field':k,'meaning':LABELS.get(k,k),'value':v} for k,v in eng.items() if k not in {field for field,label in fields}]
        out+=['### 2.1 其他工程身份原始输出','']+mdtable(['字段','中文含义','当前解析值'],[[v['field'],v['meaning'],v['value']] for v in extra_identity])
        out+=['### 2.2 参考参数与其他标量元数据','',
              '下表列出读取器额外返回的全部标量。它们不一定进入engineering_tables.basic；其中company是源文档Company，不自动当作系统施工单位。原报告Version也不等于本系统自动生成的文件版次。下游参数是否实际应用仍需在确认/发布流程验证。','']
        out+=mdtable(['字段','中文含义','实际解析值'],[[k,LABELS.get(k,k),v] for k,v in meta.items() if not isinstance(v,(dict,list))])
        if eng.get('phase')=='PROTOTYPE':out+=['该文件是设计草案。`MAX`、`MOST`、`Injector`、`Producer`是不同设计场景，不是不同井眼；不能因为都属于F-2就覆盖成一个方案。原文没有正式修订号时，也不能把空修订号当相同方案。','']
        if n in (1,8):out+=['本文件与本批01/08号是同一F-2 rev#2方案的PDF/文本表示。PDF有11个计划站点，文本有136个点，原件字节和点数不同；不能仅按文件名判断内容重复，也不能自动当两个井眼。是否选择同一业务版本下的表示须确认。','']
        if n in (11,13):out+=['本文件与11/13号对应同一F-11 B IOR DG3 rev0设计。PDF有23个点，文本有340个点；业务修订身份应相同，但数据密度/精度不同，不代表两个井眼。','']
        if n in (12,14):out+=['本文件与12/14号均对应F-11 B实钻资料，均有299个测点。设计rev0与实钻必须分别维护当前指针；相同井眼不意味着相同轨迹类别或相同文件版次。','']
        if n in (20,21):out+=['20/21号原件SHA-256完全相同。文件名的“20”不能单独作为修订20的证据。按现有内容去重规则应复用同一内容，不因别名重复创建版本。本次没有执行该入库事务。','']
        if n in (16,19):out+=['变更设计PDF与DOCX是同一变更主题的不同表示。原文主要改变井身结构，没有MD/INC/AZI轨迹表；不能凭“变更设计”标题制造一条新轨迹。修订原因可登记，轨迹发布仍需真实轨迹。','']
        out+=hierarchy_md
        out+=['版本与入库顺序：选定文件 → 当前解析器输出 → 逐文件确认层级/用途/修订信息和解析正确 → 确定井眼及所选提取表 → 校验清洗和参考系 → 建立或复用数据版本 → 更新对应设计/实钻当前指针。表结构存在、能够保存JSON、能够读取原文，都不等于上述确认事务已完成。','',
              '## 3 已解析的基础字段及对应位置','',f"当前 `engineering_tables.basic` 共{len(tables.get('basic',{}))}个字段。定位列是同值原文候选；没有直接来源证据的项明确注明，不能用同值碰巧出现代替来源关联。",'']
        out+=mdtable(['字段','中文含义','实际解析值','同值原文定位','前端去向'],[[k,LABELS.get(k,k),v,basic_source(raw,k,v,meta),
                PAGES['basic'] if k in BASIC_KEYS else '解析内容查看可显示；专用基础表无此列' if k in CANONICAL else '来源JSON保留，当前显示白名单没有该键'] for k,v in tables.get('basic',{}).items()])
        entity=meta.get('entity_basic',{})
        out+=['### 3.1 实体基础资料的另一条接收路径','',
              '井眼基础数据和区块/井场/井的实体基础资料不是同一份对象。后者实际读取 `metadata.entity_basic.values`。不能只看到井眼basic字段就说实体基础资料已更新。','']
        entity_rows=[[scope,key,LABELS.get(key,key),value] for scope,values in entity.get('values',{}).items() for key,value in values.items()]
        out+=mdtable(['层级','字段','中文含义','实际输出'],entity_rows) if entity_rows else ['本文件 `entity_basic.values` 为空：没有输出可直接交给实体基础资料更新方法的数据。工程身份确认仍可关联层级，但不能据此声称施工单位等实体字段已更新。','']
        out+=basic_md
        out+=['## 4 已解析的业务表和全部记录','']
        out+=mdtable(['数据组','记录数','对应前端位置','确认后接收位置（本次未执行）'],[[label,len(tables.get(k,[])),PAGES[k],TABLES[k]] for k,label in GROUPS.items()])
        for key,title in GROUPS.items():
            rows=tables.get(key,[])
            out += [f'### 4.{list(GROUPS).index(key)+1} {title}','']
            if not rows:out += [zero_reason(n,key,eng),'']
            else:
                allowed=TARGET_KEYS if key=='targets' else HIT_KEYS if key=='target_points' else TRAJ_KEYS
                keys=sorted(set().union(*(set(v) for v in rows))-PROVENANCE)
                out+=mdtable(['当前解析字段','中文含义','解析内容查看','业务专用表'],[[k,LABELS.get(k,k),'已有同名显示字段' if k in CANONICAL else '无同名显示字段',
                        '别名值与north/east相同，由相应坐标列展示' if equivalent_alias(k,rows) else 'name经正式靶区接口转换为target_name' if key=='targets' and k=='name' else '有对应列' if k in allowed else '未直接显示，或仅保留在JSON；见第7节'] for k in keys])
            out+=data_table(rows)
        out+=['## 5 轨迹列如何解析和清洗','']
        if not clean:out+=['本文件没有形成轨迹提取表。原因须按第7节逐项判断；0条不自动意味着原文没有轨迹。','']
        for ti,t in enumerate(clean,1):
            out += [f"### 5.{ti} {t['label']} `{t['locator']}`",'',f"类别 {t['kind']}；提取{t['before_count']}条，清洗后{t['after_count']}条，问题{len(t['issues'])}项。",'']
            out+=mdtable(['原文表头/列','字段','中文含义','解析内容查看','井眼轨迹专用表'],[[str(ix+1)+' '+str(t['headers'][ix] if ix<len(t['headers']) else ''),k,LABELS.get(k,k),'有对应列' if k in CANONICAL else '无同名列', '有对应列' if k in TRAJ_KEYS else '不直接展示（参考/来源字段）'] for k,ix in t['mapping'].items()])
            ref=t.get('reference',{})
            out+=mdtable(['参考项','本次值'],[[k,ref.get(k)] for k in ['length_unit','angle_unit','coordinate_system','crs','north_reference','depth_datum','depth_datum_elevation_m','wellhead_north','wellhead_east','origin_north','origin_east','origin_md','origin_tvd','reference_status'] if k in ref])
            if ref.get('reference_status')=='NEEDS_MD0_HISTORY':out+=['该提取表首点不是MD=0。必须补充或确认上部历史/接续参考；本报告没有在井口补造测点，也没有证明能够直接发布整井版本。','']
            if t['issues']:out+=data_table(t['issues'])
            else:out+=['现有clean_rows未报告非法值、重复MD或狗腿度异常。这不覆盖版本归属、井口参考点、靶点语义等业务错误。','']
            # 附全量清洗后逐点表，避免只给首末点。
            out+=['清洗后的全部测点（未省略中间行）：','']+data_table(t['rows'])
        out+=['## 6 其他已解析但需要区分用途的数据','']
        extras=[b for b in r['document']['blocks'] if b.get('records') and b.get('semantic_type') not in ['DESIGN_STATIONS','SURVEY_STATIONS','TARGETS']]
        if not extras:out+=['本文件没有其他带records的来源段。原表/正文仍列在第8节。','']
        for b in extras:
            out += [f"### {b['title']} `{b['locator']}`",'']
            if b.get('semantic_type')=='TOOL_PROGRAM':out += [PAGES['tools']+'。已有发布时复制records的代码路径；文本记录若没有survey/tool_name，页面相应列仍为空，见缺口。','']
            else:out+=['此段的records已被源文档读取器解析，但不能因此认定已进入专用工程参数或业务表。','']
            out+=data_table(b['records'])
        measurements=meta.get('business_measurements',{})
        out+=['### 随钻/工程测量数据','',f"本次读取器另输出{len(measurements.get('records',[]))}条business_measurements，问题{len(measurements.get('issues',[]))}项。这些记录可能含已有轨迹/二维曲线的重复投影，条数不等于新的实钻测点数；不是仅因存在MD/TVD就声称有真正MWD传感器通道。",'']
        if measurements.get('records'):
            flattened=[{'source_table':rec.get('locator'),'source_row':rec.get('source_row'),**rec.get('values',{})} for rec in measurements['records']]
            out+=data_table(flattened)
        if measurements.get('issues'):out+=['测量清洗问题全表：','']+data_table(measurements['issues'])
        out+=['## 7 原文未解析和已解析未匹配的逐项缺口','',
              '以下“后续应处理”仅描述修复方向，没有冒充当前已实现。字段空白但原文没给明确值的情况单列，不计作已发现的漏解析。','']
        for gi,g in enumerate(gaps,1):
            out += [f"### 7.{gi} {g['问题']}",'']+mdtable(['核对项','结论'],[[k,v] for k,v in g.items() if k!='问题'])
        out+=['## 8 原文所有块的处理清单','',
              '每个原始表格、正文块、图像都列出处理状态。保留原文但没有对应业务表的内容，不能写成“已全部解析匹配”。套管等明确不纳入本系统的内容也不算漏解析。','']
        out+=mdtable(['定位','原文标题','形式/语义','原始行或记录数','本次处理状态'],[[b['locator'],b['title'],b['type']+'/'+b['semantic'],b['rows'],b['state']] for b in inventory])
        out+=['完整原文已逐块保留：'+link('查看所有原文和表格',folder/'逐块原文.md')+'。原图保持在源文件中，不向正文数值表虚构图像读数。','']
        for img in sorted(folder.glob('原文第*页.png')):
            out += [f'![{img.stem}](<{img}>)','']
        out+=['## 9 本份文件的可复核证据','']+mdtable(['证据','链接'],[
            ['原件',link(source.name,source)],['未清洗结构（全部块/单元格）',link('未清洗原文结构.json',folder/'未清洗原文结构.json')],
            ['当前解析器原始返回（未经本报告补值）',link('当前解析器完整输出.json',folder/'当前解析器完整输出.json')],
            ['现有清洗函数输出及全部问题',link('轨迹清洗结果.json',folder/'轨迹清洗结果.json')],['逐项缺口',link('逐项缺口.json',folder/'逐项缺口.json')],
            ['运行时间及前后原件指纹',link('本次运行.json',folder/'本次运行.json')],
            ['基本信息/四级归属/文件版本专项核查',link('基本信息层级版本核查.json',folder/'基本信息层级版本核查.json')]])
        out += ['## 10 自检范围和实现依据','',
                '已完成：用实际原件重跑当前读取器、单独读取未清洗结构、逐列核对前端白名单、列出完整业务输出和清洗记录、列明漏项/语义冲突、确认原件SHA-256未改变。未执行：上传、确认关联、发布、数据库写入、修改解析规则。上述未执行项不能从本报告推断为已通过。','',
                '当前接收关系依据：'+link('解析入口',ROOT/'algorithm-server/app/adapters/source_documents.py')+'；'+link('业务表匹配',ROOT/'algorithm-server/app/adapters/engineering_tables.py')+'；'+link('解析内容接口',LABEL_SOURCE)+'；'+link('前端真实列定义',APPENDIX)+'；'+link('正式业务接收方法',ROOT/'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling/EngineeringTableService.java')+'。','']
        report=DOCS/item['report'];report.write_text('\n'.join(out),encoding='utf-8')
        summary.append({'number':n,'report':item['report'],'source':source.name,'sha256':run['sha256'],'gaps':len(gaps),'gap_categories':dict(Counter(g['类别'] for g in gaps)),
                        'parse_seconds':run['parse_seconds'],'counts':{k:len(tables.get(k,[])) for k in GROUPS},'trajectory_counts':[len(t['rows']) for t in r.get('trajectories',[])],
                        'document_blocks':len(raw['blocks']),
                        'entity_basic_count':sum(len(values) for values in meta.get('entity_basic',{}).get('values',{}).values()),
                        'hierarchy':{key:eng.get(key) for key in ('block','block_code','field','site','well','wellbore')},
                        'source_revision':eng.get('business_revision'),'same_sha_files':identity_audit['file_version']['same_sha_files'],
                        'management_gap_count':len(identity_audit['gaps'])})
        print(n,item['report'],'缺口',len(gaps),flush=True)
    dump(EVIDENCE/'逐文件汇总.json',summary)
    for index,title,selected in [('README.md','21份原件逐文件核查索引',summary),('米41-37YH3解析说明索引.md','米41-37YH3六份原件逐文件核查索引',[s for s in summary if s['number']>=16])]:
        lines=['# '+title,'',SNAPSHOT_NOTICE,'','项目：`realtime-drilling-engineering-system`。每份MD独立包含实际输出、字段/页面对应、漏解析、已解析未匹配、清洗记录和原文证据。不要只看PARSED或条数判断完成。','',
               '本次只改文档与核查工具，没有修改应用解析器，没有向系统上传、确认或入库。','',
               '集中阅读全部问题、原文依据、原因和修复表：'+link('21份原件解析与系统匹配问题汇总.md',DOCS/'21份原件解析与系统匹配问题汇总.md')+'。该文件包含完整汇总正文，不只是本索引的链接清单。','']
        lines+=mdtable(['编号','逐份说明','靶区','设计节点','设计详细点','实测主表','实钻入靶（含问题记录）','缺口项数'],[[s['number'],link(s['report'],DOCS/s['report']),s['counts']['targets'],s['counts']['design_nodes'],s['counts']['design_details'],s['counts']['survey'],s['counts']['target_points'],s['gaps']] for s in selected])
        lines+=['## 基本信息、层级归属和文件版本管理','',
            '针对“（1）还有基本信息、层级归属和文件版本管理呢？”，已在每一份原MD内补写：2.3逐级归属及原文依据，2.4四级导入锁定范围，2.5文件管理八列，2.6文件/数据/业务版本与当前指针，2.7未完成项，3.2四级全部现有页面基本字段，3.3基本资料更新及恢复边界。所有原有数据全表和缺口说明保留。','',
            '下表只显示解析结果，空值与未执行的系统版次不补造；点击各份报告查看原文证据与逐字段对应。没有查询数据库，不能据此填写实际版次/当前标记。','']
        lines+=mdtable(['编号','实体基础候选字段数','区块名 / 编码','井场field / site','井','井眼','源业务修订号','相同SHA文件编号','管理专项限制数'],[
            [s['number'],s['entity_basic_count'],str(s['hierarchy'].get('block') or '空')+' / '+str(s['hierarchy'].get('block_code') or '空'),
             str(s['hierarchy'].get('field') or '空')+' / '+str(s['hierarchy'].get('site') or '空'),s['hierarchy'].get('well'),s['hierarchy'].get('wellbore'),s['source_revision'],s['same_sha_files'],s['management_gap_count']] for s in selected])
        lines+=['目前21份中19份entity_basic.values为空，只有20/21输出WELL的4个候选字段，而且存在井型/设计深度语义问题；不能声称四级基本信息均已自动更新。自动发布没有透传源方案修订号，回退DATA-v…；PROTOTYPE的源草案状态也没有自动阻止默认启用发布。这些是当前实现缺口，已在每份报告说明，未在本次擅自改动应用。','']
        lines+=['## 已明确发现的问题','',
            '- 第15份多井PDF确有测斜/坐标及误差表，但当前轨迹提取为0。报告中提供第150页原文截图及页号，不再写“没有可读表格”。',
            '- 第18份井史的第4条“靶点D”来自提前完钻说明，不应当作第4个有效命中；横向/纵向偏差和方向也有遗漏。',
            '- 第20/21份设计的补心高程键、磁偏角角分、设计井深与实际井深、井型规范化、钻井目的和目的层位存在具体缺口。',
            '- 文本轨迹还存在井口坐标与相对偏移原点命名不一致；第14份投影分带被误读成BLIND DRILLING。',
            '', '这些问题已在相应文件MD第7节逐项说明原因与修复方向，本次没有替用户修改系统或写入修正值。','',
            '## 复现与证据','',link('核查工具.py',DOCS/'核查工具.py')+' 执行extract；'+link('生成详细核查说明.py',DOCS/'生成详细核查说明.py')+' 根据保存的原始输出重建本批MD；'+link('自检说明文档.py',DOCS/'自检说明文档.py')+' 核对完整数据保留、当前页面字段、归属值、源修订号、SHA、链接及修改范围。运行时设置PYTHONDONTWRITEBYTECODE=1，使用项目algorithm-server/.venv/bin/python。',
            '',link('逐文件汇总JSON',EVIDENCE/'逐文件汇总.json')+'；'+link('完整输入清单',EVIDENCE/'输入清单.json')+'；'+link('核查依据代码指纹',EVIDENCE/'核查所依据代码指纹.json')+'；'+link('说明文档自检结果',EVIDENCE/'说明文档自检结果.json')+'。','']
        (DOCS/index).write_text('\n'.join(lines),encoding='utf-8')

if __name__=='__main__':build()
