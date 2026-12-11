"""把21份既有真实核查证据汇成一个可独立阅读的Markdown文档。

只生成docs/原件解析内的说明和派生索引，不运行解析器、不访问服务或数据库。
每条来源记录保留编号、原文证据、当前结果、原因、修复建议和验收条件。
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from 核查工具 import ROOT, DOCS, EVIDENCE, dump
from 生成详细核查说明 import GROUPS, basic_source, cell, link, mdtable, SNAPSHOT_NOTICE

OUTPUT = DOCS/'21份原件解析与系统匹配问题汇总.md'
MISSING = 'A 原文有，但没有形成完整业务数据'
UNMATCHED = 'B 已解析，但没有正确匹配或展示'
WRONG = 'C 已解析，但数值、语义或归属错误'
BOUNDARY = 'D 原文缺项或用途待确认，不能直接判漏解析'
CATEGORIES = (MISSING, UNMATCHED, WRONG, BOUNDARY)
BOUNDARY_TYPES = {'原文缺少明确层级标签', '已抽取但不足以形成轨迹', '原文没有明确的专用表'}
WRONG_TYPES = {'已解析但语义/参考点不一致', '已解析但不应匹配为工程节点', '已解析但字段值错误',
               '已解析但层级含混', '已解析但用途/版本尚未分开', '已解析但语义错误',
               '已解析但方向语义丢失', '已解析但数值不完整', '已解析但设计/实钻语义错误',
               '已解析但层间清洗不一致'}


def classification(gap):
    category=gap['类别']
    if category in BOUNDARY_TYPES:return BOUNDARY
    if category in WRONG_TYPES:return WRONG
    if category.startswith('原文有'):return MISSING
    return UNMATCHED


def repair_detail(gap):
    """建议与验收条件，不冒充已实施的修复。"""
    title=gap['问题']
    if title.startswith('Bottom Hole '):
        mapping={'MD':'design_depth_m（设计）/actual_depth_m（实钻）',
                 'TVD':'设计垂深或明确区分的实际井底垂深候选',
                 'NS':'well_bottom_north','EW':'well_bottom_east'}
        return ('文本头部参数转换处增加Bottom Hole '+title.rsplit(' ',1)[-1]+' → '+mapping[title.rsplit(' ',1)[-1]]+
                '的带角色映射；统一长度单位并保留标签、原值及定位。',
                '重解析后基础业务结构出现相同来源值；ACTUAL的TVD不能写进design_tvd_m；不依靠轨迹末点补造“原文已匹配”。')
    rules={
        'Surface井口与相对偏移原点混用':(
            '文本轨迹适配器分别保存Surface井口与源偏移原点；归算使用明确的origin，wellhead只采用Surface NS/EW。别把绝对坐标减源偏移得到的井场参考点命名为井口。',
            'Surface坐标与reference.wellhead一致，offset原点单独保存；用原绝对N/E回算误差不超源文精度，导入前提示原点冲突。'),
        '参考点被放进父井眼字段':(
            '父井眼识别排除Well Ref. Point等参考点说明；仅将明确井眼身份与现有井眼登记表匹配。',
            '这8份F-2文本不创建名为Well Ref. Point的父井眼；原起算说明仍可追溯。'),
        '井场名称未明确':(
            '保留本文件没有SITE标签的事实；使用导入入口锁定的井场，或提交人工确认。外部文件名Volve F及同井PDF只能作候选证据。',
            'FIELD=SLEIPNER不自动创建中文井场；确认后唯一归属既有/人工确认的Volve F。'),
        '文本测斜工具记录缺工具名称和测量记录列':(
            '在Survey Program行解析中按H起止MD、冒号前测量记录名、冒号后工具描述拆分，映射survey、tool_name、description；多种工具描述保留分段及原串。',
            '测斜报告中的起止井深、测量记录、工具三部分均有来源；不把整个描述塞到一个工具字段后宣称已拆分。'),
        '地磁记录尚未自动接入工程磁参数':(
            '将MAGNETICS.records的模型、日期、declination/dip_angle/field_strength分别转换为地磁参考候选，确认后绑定轨迹版本；磁偏角写入同义业务键。',
            '原模型、日期、角度、场强和单位均可核对；不覆盖当前参数而不提示；保持内网工作，不调用外部API。'),
        '设计靶点附加属性丢在来源段':(
            '在TARGETS来源记录到正式靶区对象的映射保留靶面dip_angle/dip_direction、地理坐标及偏移参考信息；由现有靶区编辑/解析详情承接。',
            '正式对象与来源10个靶点逐项对照；靶面倾角不替换轨迹井斜，360°等原始表示保留证据并按约定规范化。'),
        '8行Plans是方案目录，不是8条轨迹':(
            '按井眼+完整方案名+源修订身份将Plans目录与02—09等实际原件建立关联；主方案标记仅作为候选，不按目录行创建轨迹。',
            '8行目录仍为8行，可定位对应原件；没有逐点数据就不生成计算快照、不创建8个井眼。'),
        '投影分带误读为工具说明':(
            '只在元数据行首匹配Map-Zone及地理投影上下文，限制跨行正则；将Survey Program的PROJECTION : BLIND DRILLING留在工具说明。',
            '14号projection_zone为原文Zone 31N (0 E to 6 E)，不能是BLIND DRILLING；与EPSG:23031及reference无矛盾。'),
        '多井报告中的测斜表全部未形成轨迹':(
            '多井PDF先按报告标题、Well/Wellbore及页段划分数据集，处理重复表头、跨页表、小数逗号和空格千位分组，再解析MD/井斜/方位/TVD/N/E。',
            '至少将已核对的第107页与150页各分支表形成独立提取对象；150页198,50读为198.50，6 478 566,69读为6478566.69；逐表行数与原件对账。'),
        '原文误差传播表没有进入不确定性数据':(
            '解析146—149页多级表头，按MD记录Highside/Lateral/Vertical Error及Bias、长短半轴、Tool，保存2.45sigma及轴方向；有充分定义才转换协方差。',
            '能按MD找到原工具和误差来源；2.45sigma未丢失；缺少轴定义时保留原半轴并提示，不能把半轴平方直接冒充已验证协方差。'),
        '多井标题没有拆为独立井眼':(
            '将封面多名列表保留为覆盖范围，逐分报告以明确Well/Wellbore为身份；清理V olve F空格需保留原串，不能按封面逗号串建井。',
            '原件可归井级，多分支数据分开归属；F-1/F-1 A/F-1 B不被合成一个井名或一个主井眼。'),
        '变更后3379m井段未进入深度字段':(
            '在井身结构类段落业务过滤前提取“提前完钻”“三开井段3379m”的本井深度候选，联同变更语境确认是计划调整还是实钻完深。',
            '3379的来源、角色与单位可见；仅需深度信息进入基础资料，套管明细仍排除；未确认不覆盖现有实际深度。'),
        '1.2.2设计依据没有完整合并':(
            '按章节边界读取1.2.1和1.2.2，将变更申请依据与原工程设计依据分别保留，或用带标签列表承接。',
            '两段均能在解析详情核对，重新解析不再只保留提前完钻申请；不同依据不互相覆盖。'),
        '主表未命名辅助列没有绑定井口/绝对坐标':(
            '无标题N/O列先作为未定用途候选显示，提供列用途确认；与同井有标签的井史/设计坐标交叉核对并记录选定依据。',
            '只有人工确定后才绑定井口/坐标转换；原件19444208.738/4182015.245仍保留，不能凭数值量级判为井口或靶点。'),
        'Sheet1只有设计MD/TVD曲线数据':(
            '保留为二维设计辅助曲线并关联其来源；缺少井斜、方位时拒绝生成完整三维轨迹。',
            '130行辅助点可查看，不进入实钻当前指针；未补零、未伪造INC/AZI。'),
        '不能把无标题计算列当实钻靶点':(
            '显示该文件没有明确靶点专表的核查结论；需要时改用18号井史的明确靶点表，或由人工指认并确认辅助列。',
            '不把本文件尾行自动命名靶点，不把其他XLSX模板中的靶点移植为此XLS的解析结果。'),
        '设计二维曲线也进入了测量记录集合':(
            '按工作表locator和业务角色拆分249点实测主表、137点25米表和130点设计二维曲线；measurements只采用确认的来源。',
            '不会把516条全部算作实钻测点；3379m实际进度不因4240.69m辅助设计曲线增长。'),
        '井史中设计列的6组靶点没有进入targets':(
            '完井卡片先继承纵向合并的靶名，再分别读取设计列与实际列；设计的MD/TVD/E/N及位移方位映射到靶区候选，实际列独立处理。',
            'A/B/C/D/E/E六组都有来源记录；两个E作为原文重名冲突等待确认，不能自动改名F；不声称已有完整靶区半径。'),
        '横向/纵向偏差及方向说明遗漏':(
            '增加横向偏差/纵向偏差等同义表头，分开保存数值与左/右、提前/推后原文；确定坐标/靶平面正向后再转换符号。',
            'A的12.86左偏、5.34推后，B/C各项数值和方向完整；不能将所有偏差都取绝对正数。'),
        '提前完钻说明被当作靶点D入靶':(
            '检测提前完钻等状态语义，将合并说明拆到完井/井底数据，实际靶点只接收有明确命中或有效测量的条目。',
            '实际有效靶点为当前可确认的A/B/C；D设计3641m不因完钻3379m变成已命中；井底坐标与深度仍保留。'),
        '上下偏差只保留数值':(
            '按上下偏差的原文分别保存幅值和方向，转换符号前确认正向定义；在现有入靶详情承接，避免只有一个无方向正数。',
            'A上偏4.63与B/C下偏4.13/3.09可区分；原文方向可以追溯。'),
        '补心海拔1145.527没有进入补心海拔字段':(
            '依据井口复测行备注“补心海拔”，将1145.527映射kelly_bushing_elevation_m；基准高程和地面高程分别保存，不相互覆盖。',
            '基础数据同时显示地面1135.927、补心1145.527、补心距9.6，满足一致性校验，且各自保留原文来源。'),
        '磁偏角漏掉41角分':(
            '角度读取支持全角角分符、度分秒、方向与负号；西偏和负号表示同一方向，不能乘两次负号。',
            '按原文-3°41＇得到-3.683333…°，原串保留；此为修复期望值，本次解析结果仍为-3.0。'),
        '设计文件4241m进入actual_depth_m':(
            '结合文件用途和章节角色解释“完钻井深”：设计文件中的4241m写计划/设计井深，实钻完深仅由实际资料确认；不要只凭标签含完钻二字映射。',
            '设计4241与实际3379分别保存；先导入或后导入设计文件都不能覆盖实际进度。'),
        '水平井没有在实体基础信息路径规范化':(
            'engineering_tables与entity_basic共用井型清洗规则；按系统现有两类将水平井规范为定向井/DIRECTIONAL，并保留源井型“水平井”。',
            '井基本资料与井眼基础数据一致，importEntityBasic不会静默跳过井型。'),
        '钻井目的及目的层位未正确提取':(
            '为钻井目的/钻探目的及目的层位/目的层建立别名，在表1-2-1同一行按标签边界取值；叙述段不能优先覆盖明确表格值。',
            'drilling_purpose为第5行完整说明，formation为第7行8#煤；当前错误叙述不能继续作为目的层。'),
    }
    if title in rules:return rules[title]
    if title.startswith('源轨迹偏移字段 '):
        key=title.rsplit(' ',1)[-1];target={'offset_n':'offset_north','offset_e':'offset_east'}[key]
        return (f'在来源轨迹到解析详情的适配处，将{key}显式对应{target}；保留偏移参考点并和正式轨迹N/E坐标区分。',
                '解析详情显示源数值和单位；不会把源偏移重复加井口，正式轨迹图和表使用相同参考系。')
    if '字段 ' in title:
        key=title.rsplit(' ',1)[-1]
        if key in ('offset_n','offset_e','offset_north','offset_east'):
            return ('统一源偏移字段别名，在解析详情展示；正式表使用既有N/E列时注明坐标基准，不能不加区分地用偏移覆盖绝对坐标。',
                    '原偏移能核对，坐标归算保持一致；已有等价展示时不额外增加重复列。')
        if key in ('build_rate','turn_rate'):
            return ('造斜率/转向率作为来源扩展量在解析详情保留；是否进入标准表以现有业务要求为准，不能混同狗腿度或曲率。',
                    '可核对源字段且不替换dogleg；标准表本就不要求该列时不判作业务漏解析，也不擅自增栏。')
        if key=='vertical_section':
            return ('将源垂直剖面值与对应剖面方位一起保留，在现有二维垂直投影/解析详情中核对；不能仅因为专用表没同名列就推断原值丢失。',
                    '能比较源剖面值与投影计算值及参考方向；不重复新建无用途数据列。')
        if key=='remark':
            return ('保留来源remark及其文本/数组形式，在现有靶区解析详情或编辑详情承接；不要把靶区备注强塞成轨迹站点备注。',
                    '源说明可查且不丢条目；标准靶区表无备注列属于展示边界，不等于读取失败。')
        if key=='depth_datum_elevation_m':
            return rules['补心海拔1145.527没有进入补心海拔字段']
        if key=='project_group':
            return ('保留项目组名称；与已有project_name检查是否同义，避免同值复制为两个界面字段，更不能作施工单位。',
                    '解析详情保留完整原名；项目名称与施工单位各自对应正确来源。')
        if key in ('change_reason','design_basis','risk_level'):
            return ('复用当前解析详情接收已有字段；只有现有基本资料业务确实要求时才补对应展示/实体映射。change_reason不得未确认就覆盖用户的文件修订说明。',
                    '可从原件核对完整文本；文件修订原因与工程变更原因、设计依据和风险级别各自独立。')
        if key in ('east','north'):
            return ('将实钻入靶的原坐标保留到绑定实钻版本的记录/详情，并注明绝对或相对坐标；如用既有轨迹坐标列展示，需显式关联同一MD。',
                    '三条明确实际靶点的源N/E均可追溯，不把设计靶点坐标覆盖实际命中。')
        if key=='target_azimuth':
            return ('分清靶方位、闭合方位和轨迹测量方位，在入靶记录详情保存target_azimuth；不能无条件映射为azimuth。',
                    '原A/B/C靶方位321.9/2.03/358.9可核对，闭合方位仍独立。')
        if key=='vertical_offset':return rules['上下偏差只保留数值']
    return (gap['后续应处理'],'用该文件对应原表逐字段比较，确认来源、数值、单位和工程角色均一致后再发布。')


def explicit_evidence(gap,result,raw):
    original=gap['原文位置和内容']
    original=original.replace('；完整原表和records见下方','（来源段）')
    additions=[]; title=gap['问题']
    if title=='设计靶点附加属性丢在来源段':
        keys=('name','dip_angle','dip_direction','geographic_coordinates','offset_north','offset_east')
        for block in raw['blocks']:
            if block.get('semantic_type')=='TARGETS':
                for record in block.get('records',[]):
                    additions.append(json.dumps({key:record[key] for key in keys if key in record},ensure_ascii=False))
    if title=='钻井目的及目的层位未正确提取':
        block=next((b for b in raw['blocks'] if b['locator']=='table:1'),None)
        if block:
            additions.extend('table:1 第'+str(i)+'行：'+' / '.join(str(v) for v in block['rows'][i-1] if v!='') for i in (5,7))
    match=re.match(r'(.+)字段 (\w+)$',title)
    if match and match[1] in ('基础数据','靶区数据','设计轨道详细数据','实际轨迹测斜数据','实钻轨迹入靶数据'):
        key=match[2];group={'基础数据':'basic','靶区数据':'targets','设计轨道详细数据':'design_details','实际轨迹测斜数据':'survey','实钻轨迹入靶数据':'target_points'}[match[1]]
        tables=result['metadata']['engineering_tables']; rows=[tables['basic']] if group=='basic' else tables.get(group,[])
        actual=[(index+1,row) for index,row in enumerate(rows) if row.get(key) is not None]
        if group=='basic' and key in tables['basic']:
            additions.append('原文标签定位候选：'+basic_source(raw,key,tables['basic'][key],result['metadata']))
        elif actual:
            # 大轨迹表给首末示例并明示数量；完整值已留在各份详细MD。
            selected=actual if len(actual)<=3 else [actual[0],actual[-1]]
            for index,row in selected:
                additions.append(f'已解析第{index}条：'+json.dumps({k:row[k] for k in ('name','target_no','md',key,'source_page','source_row') if k in row},ensure_ascii=False))
            if len(actual)>3:additions.append(f'该字段共有{len(actual)}条非空，以上为首末示例，未声称只有两条。')
    return original+('\n'+'\n'.join(additions) if additions else '')


def management_detail(category):
    rules={
        '基本信息':(
            '井眼engineering_tables.basic与实体entity_basic.values走不同路径；importEntityBasic只读取后者，且没有处理所有井实体页面字段。',
            '对有明确层级证据的字段统一映射至BLOCK/FIELD/WELL候选，共用井型/深度清洗规则；坐标和海拔归本井/井眼，不能填到区块/井场。',
            '18号已识别地区/井组及施工单位不再只停留basic；20/21的水平井规范化、计划深度分流；实体更新只能在人工确认后发生。'),
        '版本传递':(
            '上传确认载荷没有提交源方案系列/修订；自动发布body又未传businessRevision，登记方法回退DATA-v…，源JSON存在不等于正式版本关系完整。',
            '携带带来源证据的完整方案身份、源修订号、源阶段、所选提取表；原件版次按节点/用途独立分配，几何指纹独立去重，写入在同一确认事务完成。',
            '01/08及11/13保留同名源修订关系；Max/Most等并列场景不被覆盖；20/21同SHA同节点同用途复用，不凭文件名“20”升版。'),
        '文件状态与当前版本':(
            'PROTOTYPE/DRAFT只存在于解析身份中；文件建议默认ACTIVE，自动发布activate=true，设计登记阶段统一PLAN。',
            '在现有确认页明确是否将草案启用为当前方案；源PROTOTYPE与用户文件状态分别保存，未经明确选择不替换正式设计当前指针。',
            '后上传02—07/09成本草案不自动挤掉01/08正式rev#2；选择启用/切换时显示当前指针变化和确认。'),
        '层级与确认':(
            '井眼为空的井级资料路径仍会查询井下井眼；若载荷带邻井候选又要求全部匹配，但当前上传页面没有把候选/编辑状态一起提交。',
            '按用途区分井级原件登记与轨迹发布：井级资料可确认归井，不强制伪造井眼；有轨迹时必须选真实井眼。候选邻井只在确认后按真实身份关联。',
            '新井级原件不因没有井眼无故失败；错误候选不会静默丢弃或建错节点；固定导入层及祖先保持不变。'),
        '用途与轨迹':(
            '井史用途是WELL_SUMMARY，工程trajectory_kind为空；前端可从提取表得到ACTUAL，但这是后续推断，不是原始工程身份已识别。',
            '完井原件保持完井用途，实际测斜提取表独立选择、清洗并绑定真实井眼的实钻版本；设计和实钻靶点分开。',
            '18号原件用途不被误改为工程设计；249点实际数据有明确来源，提前完钻说明不产生靶点D命中。'),
        '多井眼归属':(
            '多井报告没有形成带独立身份的提取对象，表单的多数据集关联只能处理已有对象，不能弥补解析阶段缺失。',
            '先按每个报告Well/Wellbore拆分原文及表格，再逐组人工确认；原件按井级保存，数据分别挂到各真实井眼。',
            'F-1/F-1 A/F-1 B各有独立身份和可核对表，拼接封面字符串不再作为单井名。'),
    }
    return rules[category]


def build():
    records=json.loads((EVIDENCE/'输入清单.json').read_text())
    bundle=[]; all_gaps=[]; all_management=[]
    for item in records:
        number=item['number'];folder=EVIDENCE/f'{number:02d}'
        result=json.loads((folder/'当前解析器完整输出.json').read_text())
        raw=json.loads((folder/'未清洗原文结构.json').read_text())
        run=json.loads((folder/'本次运行.json').read_text())
        audit=json.loads((folder/'基本信息层级版本核查.json').read_text())
        original_gaps=json.loads((folder/'逐项缺口.json').read_text()); gaps=[]
        for index,gap in enumerate(original_gaps,1):
            fix,acceptance=repair_detail(gap)
            row={'id':f'F{number:02d}-G{index:02d}','file_number':number,'group':classification(gap),
                 'original':gap,'source_evidence':explicit_evidence(gap,result,raw),
                 'repair_plan':fix,'acceptance':acceptance}
            gaps.append(row);all_gaps.append(row)
        management=[]
        for index,(category,actual,proposal) in enumerate(audit['gaps'],1):
            cause,fix,acceptance=management_detail(category)
            row={'id':f'F{number:02d}-M{index:02d}','file_number':number,'category':category,'actual':actual,
                 'source_proposal':proposal,'cause':cause,'repair_plan':fix,'acceptance':acceptance}
            management.append(row);all_management.append(row)
        bundle.append({'item':item,'result':result,'raw':raw,'run':run,'audit':audit,'gaps':gaps,'management':management})

    counts=Counter(row['group'] for row in all_gaps)
    out=['# 21份原件解析、匹配、基本信息、层级归属和版本管理问题汇总','',SNAPSHOT_NOTICE,'',
         '项目：`realtime-drilling-engineering-system`。本文件集中列出15份Volve原件和米41-37YH3的6份原件中已经证实的漏解析、未匹配、错误匹配及管理问题。逐项原因、修复步骤和验收要求直接写在表格中。','',
         '> 用户要求：你的汇总的MD文档呢？给出原文有没解析出来的内容和解析出来没匹配上的内容？以及出现原因和如何修复？用MD文档中的表格给出','',
         '## 1 核查结论与阅读方式','',
         '当前不能认定这21份原件已全部解析并正确匹配到系统。基础字段读取、业务表匹配、实体资料更新、工程归属和文件/轨迹版本是不同步骤；读取状态PARSED不能替代后面几步成功的证明。本汇总复用此前对21份实际原件的真实解析输出，结合已保存的前后端代码核对。没有重新运行解析器、上传、连接数据库或实施修复。','']
    out+=mdtable(['类别','本汇总如何判定','记录数'],[
        [MISSING,'原文业务字段/表格有明确证据，但没有形成完整的目标业务字段；仅抽出整页文字仍算未形成业务数据。',counts[MISSING]],
        [UNMATCHED,'数值或来源记录已经读出，但字段别名、业务对象、正式资料或页面没有正确承接；专用表不要求的扩展列另标展示边界。',counts[UNMATCHED]],
        [WRONG,'读取有结果，但参考点、角度、设计/实际语义、井眼身份或命中状态错误。',counts[WRONG]],
        [BOUNDARY,'原文没有明确名称/专表，或只有MD/TVD而缺少方向量；不能靠补零、猜值制造解析成功。',counts[BOUNDARY]],
        ['基本信息、层级和版本管理','从另一路实体接收/上传确认/版本代码核对取得的管理限制；部分与解析问题有交集，不能直接相加成独立故障数。',len(all_management)]])
    out+=['表中“如何修复”与“验收”均为尚待实施的修复方案，不是本次已修复结果。186条是逐文件核查记录，包含相同问题在多个文件中的实例及原文缺项边界；59条是管理核查记录，也有重复。未核实的原文内容不在此表冒充已确认缺陷，原始全部块仍保存在各文件证据中。','',
          '### 1.1 21份文件的覆盖情况','']
    overview=[]
    for entry in bundle:
        item=entry['item'];number=item['number'];tables=entry['result']['metadata']['engineering_tables'];by_group=Counter(g['group'] for g in entry['gaps'])
        overview.append([number,Path(item['source']).name,
                         f"基础{len(tables['basic'])}字段；靶区/节点/详细点/实测/入靶="+'/'.join(str(len(tables.get(key,[]))) for key in GROUPS),
                         ' / '.join(str(by_group[group]) for group in CATEGORIES),len(entry['management'])])
    out+=mdtable(['编号','原始文件名（完整）','当前实际输出规模','A / B / C / D记录数','管理限制数'],overview)
    out+=['### 1.2 优先修复什么','']
    out+=mdtable(['顺序','问题','影响文件','为什么优先','修复后必须证明'],[
        [1,'设计/实钻深度误用、井口与偏移原点混用、地面与补心高程键混用、磁偏角角分丢失','02—09、13—14、20—21','会改变轨迹归算、井深状态或误差评价，不能当普通页面缺列处理。','原文参考点/角度/高程及计划和实际深度逐项一致。'],
        [2,'多井PDF零轨迹、多个井眼身份被拼成一口井','15','原文有真实表格但不可供各井眼计算。','逐分支表格和身份独立，行数/数值与原件对账。'],
        [3,'提前完钻被当作D靶点命中、设计靶点未读取、横纵偏差与方向漏读','18','会错误表示实际入靶状态，并遗漏原文设计靶区。','A/B/C有效实际靶点、D/E未达到及六组源设计值分别成立。'],
        [4,'实体基本资料缺候选、井级原件确认路径依赖井眼、源方案修订未传递、草案默认启用','详见各文件管理表','影响四级资料更新、确认事务与当前方案选择。','现有确认流程中实体更新、归属、文件去重与轨迹版本分别可核验。'],
        [5,'扩展字段只在来源JSON/解析详情，标准专用表无同名列','01、11—12、16—21等','其中有展示边界，不能为补表格擅自增加系统不需要的功能。','现有业务所需字段补映射；源扩展量可追溯且不与现有列混淆。']])
    out+=['## 2 相同问题涉及哪些原件','',
          '相同问题在此合并列出受影响文件；具体原文值及修复方案在下一章相应文件的表格内完整展开，不需要跳转其他MD才能读到原因。文件编号与1.1一致。','']
    repeated=defaultdict(list)
    for row in all_gaps:repeated[(row['group'],row['original']['问题'])].append(row)
    out+=mdtable(['问题','类别','文件编号','实例数'],[
        [title,group,'、'.join(f"{r['file_number']:02d}" for r in rows),len(rows)] for (group,title),rows in repeated.items()])

    out+=['## 3 逐份原件的问题、原因和修复表','',
          '每份均保留原始文件名、实际识别的四级身份、文件/业务修订关系，以及A/B/C/D四类问题和管理问题。没有对应已证实问题的类别明确写“本次没有新增已证实项”，不将原文缺项当作完成解析。','']
    for entry in bundle:
        item=entry['item'];n=item['number'];result=entry['result'];raw=entry['raw'];audit=entry['audit'];run=entry['run'];eng=result['engineering'];folder=EVIDENCE/f'{n:02d}'
        out+=[f"### 3.{n:02d} {Path(item['source']).name}",'',
              '原件：'+link('打开原始文件',Path(item['source']))+'；'+link('逐块原文',folder/'逐块原文.md')+'；'+link('未补值的真实解析输出',folder/'当前解析器完整输出.json')+'。','']
        out+=mdtable(['基本信息/归属/版本','本文件实际结果','尚未完成或应如何处理'],[
            ['基本信息',result['metadata']['engineering_tables']['basic'],'这些是已解析值，是否进入实体主资料与页面须看下方管理表；不是已入库证明。'],
            ['区块',audit['hierarchy'][0]['实际解析对象'],audit['hierarchy'][0]['当前结论']],
            ['井场',audit['hierarchy'][1]['实际解析对象'],audit['hierarchy'][1]['当前结论']],
            ['井',audit['hierarchy'][2]['实际解析对象'],audit['hierarchy'][2]['当前结论']],
            ['井眼',audit['hierarchy'][3]['实际解析对象'],audit['hierarchy'][3]['当前结论']],
            ['实体基础资料更新候选',result['metadata'].get('entity_basic',{}).get('values',{}),'实体更新读取这一对象，不自动用井眼basic替代；19份为空，20/21的4个字段仍有语义问题。'],
            ['源方案/阶段/修订',{'outcome_name':eng.get('outcome_name'),'series_name':eng.get('series_name'),'phase':eng.get('phase'),'business_revision':eng.get('business_revision')},'源修订不是文件正整数版次；自动发布没有传递源修订，存在DATA-v…回退。'],
            ['文件用途与名称',{'parser_role':eng.get('document_role'),'suggested_role':audit['file_version']['role'],'name_template':audit['file_version']['name_template']},'建议和名称模板尚未写库；实际版次需查询目标节点同用途已有版次，不能在汇总中虚构。'],
            ['不同文件/版本的关系',next(row[1] for row in audit['file_version']['rows'] if row[0]=='本批文件关系'),'文件字节去重与轨迹指纹去重分开；当前指针本次未读取或切换。'],
            ['原件指纹与证据日期',{'sha256':run['sha256'],'parse_executed_at':run['executed_at']},'本轮汇总复用该次输出，没有重新测量上传/入库耗时。']])
        for group in CATEGORIES:
            out+=[f'#### {group}','']
            selected=[row for row in entry['gaps'] if row['group']==group]
            if not selected:
                out+=['本次没有该类新增已证实项；不据此推断原件的所有其他内容均已处理。','']
                continue
            out+=mdtable(['编号与内容','原文依据或源字段（含具体值）','当前解析/匹配结果','出现原因','如何修复；如何验收','系统对应位置'],[
                [row['id']+' · '+row['original']['问题'],row['source_evidence'],row['original']['当前输出'],row['original']['原因或边界'],
                 '修复：'+row['repair_plan']+'\n验收：'+row['acceptance'],row['original']['系统应对应位置']] for row in selected])
        out+=['#### 基本信息、层级归属、文件及轨迹版本管理','']
        out+=mdtable(['编号/方面','当前实际情况','出现原因','如何修复','如何验收'],[
            [row['id']+' · '+row['category'],row['actual'],row['cause'],row['repair_plan']+'\n已有逐份建议：'+row['source_proposal'],row['acceptance']] for row in entry['management']])
        if n==18:
            # 此表来自原文单元格，明确其并非解析器生成的targets。
            out+=['#### 井史原文设计靶点漏项：直接核对六组原值','',
                  '下表直接转列原始legacy:table:1设计列，仅用于证明原文确有这些值；当前解析器targets仍为空。不是已修复后的业务输出。原件末两组都写“靶点E”，照录并保留冲突。','']
            block=next(b for b in raw['blocks'] if b['locator']=='legacy:table:1')
            starts=[i for i,row in enumerate(block['rows']) if row and str(row[0]).startswith('靶点')]
            source_targets=[]
            for index,start in enumerate(starts):
                end=starts[index+1] if index+1<len(starts) else len(block['rows'])
                vals={row[1]:row[2] for row in block['rows'][start:end] if len(row)>2}
                source_targets.append([block['rows'][start][0],start+1,vals.get('井深（m）'),vals.get('垂深（m）'),vals.get('坐标'),vals.get('靶点水平位移（m）'),vals.get('闭 合 方 位(º)'),vals.get('靶方位(º)')])
            out+=mdtable(['原靶名','源表起始行','设计MD（m）','设计TVD（m）','原设计E/N','水平位移（m）','闭合方位（°）','靶方位（°）'],source_targets)
        out+=['本文件全部解析业务数据、清洗记录和页面逐字段清单仍可在'+link(item['report'],DOCS/item['report'])+'复核；本汇总已完整保留所核实的问题、原因及修复方法。','']

    out+=['## 4 修复应在哪个环节进行','',
          '以下为修复位置和验证顺序，便于把上文建议落到现有系统；本次没有修改这些应用实现。应先修数据语义与身份，再修版本事务和页面显示，避免把错误数值展示出来就当完成。','']
    java=ROOT/'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling'
    out+=mdtable(['环节','现有实现依据','需要处理什么','验证方法'],[
        ['读取原文及拆报告',link('原文结构读取',ROOT/'algorithm-server/app/adapters/document_structure.py')+'；'+link('原件/轨迹适配',ROOT/'algorithm-server/app/adapters/source_documents.py'),'15号多分支PDF、数字区域格式、文本Survey Program与Bottom Hole参数。','用真实原件逐页/逐表对账，记录source locator；不得只核对PARSED。'],
        ['中文标签、清洗与业务映射',link('中文工程识别',ROOT/'algorithm-server/app/domain/chinese_engineering.py')+'；'+link('业务表转换',ROOT/'algorithm-server/app/adapters/engineering_tables.py')+'；'+link('实体/测量字段',ROOT/'algorithm-server/app/adapters/business_fields.py'),'18号设计/实际靶点、偏差方向；20/21角度、补心高程、目的层、计划/实际井深及井型统一。','比较修复前后JSON，同一个原文值在engineering、basic、entity_basic中语义一致，不能人工补值冒充解析。'],
        ['确认层级及发布事务',link('确认/目录/自动发布',java/'SourceRegistryController.java')+'；'+link('实体基本信息和靶点接收',java/'EngineeringTableService.java'),'井级无井眼资料、固定上级、各数据集独立归属、候选邻井、源方案修订、草案启用。','在授权的隔离测试中验证确认成功/失败回滚；检查实体、原件、数据快照、head及审计日志，不能仅静态阅读就宣称通过。'],
        ['文件与轨迹版本分别管理',link('文件身份与唯一约束',java/'EngineeringFileIdentity.java')+'；'+link('文件/业务版本登记',java/'EngineeringLibraryService.java'),'同层文件名/用途版次唯一、同SHA复用、PDF/文本保留不同表示、设计节点和详细表同版本。','20/21重复确认不增文件身份；不同方案不覆盖原件；并发冲突/失败回滚、切换历史与当前指针分别验证。'],
        ['前端解析详情与正式页面',link('导入确认弹窗',ROOT/'ruoyi-vue3/src/views/drilling/basic/survey/SourceUploadDialog.vue')+'；'+link('工程四级页面',ROOT/'ruoyi-vue3/src/views/drilling/basic/CatalogPage.vue')+'；'+link('标准表列',ROOT/'ruoyi-vue3/src/utils/appendixTables.js'),'源偏移别名、实体资料更新状态、原文扩展字段保留、源草案与当前计算状态区别。','浏览器逐项核对来源值、确认载荷、正式页面和下载原件；业务不需要的扩展列不擅自增设。']])
    out+=['## 5 本汇总的自检和证据边界','',
          '已对照逐项缺口.json和基本信息层级版本核查.json，确保21份均有独立小节、每条记录只展开一次、原文证据/当前结果/原因/修复/验收列非空、原始记录文本未被改成修复后数值。下表可定位复核依据。','']
    out+=mdtable(['证据','用途','链接'],[
        ['本批输入清单','核定21个原始路径与完整文件名',link('输入清单',EVIDENCE/'输入清单.json')],
        ['本汇总逐项覆盖清单','对应186条解析/匹配记录和59条管理记录，不当作245个独立故障',link('汇总逐项覆盖清单',EVIDENCE/'问题汇总逐项覆盖.json')],
        ['汇总自检结果','记录分类计数、原文/结果覆盖、引用链接及应用修改范围',link('问题汇总自检结果',EVIDENCE/'问题汇总自检结果.json')],
        ['现有应用代码指纹','核查时读取的实现版本，避免把说明当运行结果',link('代码指纹',EVIDENCE/'核查所依据代码指纹.json')]])
    out+=['本次只生成汇总MD、核查工具和派生证据。修复计划未执行；没有新增解析、数据库事务、浏览器或端到端性能测试结果。需要实际修复时，必须按上表用原件重跑并验证前后端和数据库，不能把本汇总的文档自检通过写成系统修复通过。','']
    OUTPUT.write_text('\n'.join(out),encoding='utf-8')
    manifest={'report':str(OUTPUT),'source_files':len(records),'category_counts':dict(counts),'parse_records':all_gaps,'management_records':all_management}
    dump(EVIDENCE/'问题汇总逐项覆盖.json',manifest)
    validate(bundle,manifest)


def validate(bundle,manifest):
    text=OUTPUT.read_text();errors=[];checks=[];links=set()
    def check(name,success):
        checks.append({'检查':name,'通过':bool(success)})
        if not success:errors.append(name)
    check('21份原件都有独立章节',len(bundle)==21 and all(f"### 3.{entry['item']['number']:02d} " in text for entry in bundle))
    for entry in bundle:
        n=entry['item']['number'];section=text.split(f'### 3.{n:02d} ',1)[1].split('\n### 3.',1)[0].split('\n## 4 ',1)[0]
        check(f'{n:02d}原文件名未截短',Path(entry['item']['source']).name in section)
        check(f'{n:02d}四类问题和管理均分栏',all('#### '+group in section for group in CATEGORIES) and '#### 基本信息、层级归属、文件及轨迹版本管理' in section)
        for row in entry['gaps']:
            gap=row['original']
            check(row['id']+'仅展开一次',text.count('| '+row['id']+' · ')==1)
            check(row['id']+'原问题/当前结果/原因逐字保留',all(cell(gap[key]) in section for key in ('问题','当前输出','原因或边界')))
            check(row['id']+'证据/修复/验收完整',all(row[key] for key in ('source_evidence','repair_plan','acceptance')))
        for row in entry['management']:
            check(row['id']+'仅展开一次',text.count('| '+row['id']+' · ')==1)
            check(row['id']+'现状/原因/修复/验收完整',all(row[key] and cell(row[key]) in section for key in ('actual','cause','repair_plan','acceptance')))
    check('全部186条原解析记录收录',len(manifest['parse_records'])==sum(len(entry['gaps']) for entry in bundle)==186)
    check('全部59条管理记录收录',len(manifest['management_records'])==sum(len(entry['management']) for entry in bundle)==59)
    check('原文有未解析与已解析未匹配明确区分',MISSING in text and UNMATCHED in text)
    check('明确所有修复均为计划','修复计划未执行' in text and '没有重新运行解析器' in text)
    check('没有乱码替换符','\ufffd' not in text)
    check('原文六组设计靶点展示',len(re.findall(r'^\| 靶点[ABCDE] \|',text,re.M))==6)
    # 先生成自检文件占位，检查自己的引用链接时目标也存在。
    target=EVIDENCE/'问题汇总自检结果.json'
    if not target.exists():dump(target,{'结论':'检查中'})
    for match in re.finditer(r'\]\(<([^>]+)>\)',text):
        path=unquote(match.group(1));links.add(path)
    check('全部引用目标存在',all(Path(path).exists() for path in links))
    for path,expected in json.loads((EVIDENCE/'核查所依据代码指纹.json').read_text()).items():
        check('应用代码未改 '+path,hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==expected)
    status={'结论':'未通过' if errors else '通过','检查时间':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
            '汇总文件':str(OUTPUT),'原件数':len(bundle),'解析匹配记录数':len(manifest['parse_records']),
            '管理记录数':len(manifest['management_records']),'分类计数':manifest['category_counts'],
            '同题合并条目数':len({row['original']['问题'] for row in manifest['parse_records']}),
            '核对链接数':len(links),'检查数':len(checks),'错误':errors,'检查明细':checks,
            '说明':'仅为汇总覆盖与证据一致性自检，不是应用修复、数据库写入或浏览器验收。'}
    dump(target,status)
    print(json.dumps({k:v for k,v in status.items() if k!='检查明细'},ensure_ascii=False,indent=2))
    if errors:raise SystemExit(1)


if __name__=='__main__':build()
