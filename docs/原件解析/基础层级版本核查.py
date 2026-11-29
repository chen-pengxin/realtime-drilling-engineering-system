"""为21份只读解析报告补充实体基本资料、工程归属和版本管理审计。

仅使用已保存的解析输出和源文结构；不调用服务，不连接数据库，不修正解析值。
本模块输出中的建议、静态代码路径和实际解析结果分别标明。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SCOPES = {'BLOCK': '区块', 'FIELD': '井场', 'WELL': '井', 'WELLBORE': '井眼'}
ROLES = {'ENGINEERING_REPORT': '工程设计', 'TRAJECTORY_DATA': '测斜数据',
         'PRODUCTION_DATA': '钻井报表', 'CEMENTING_DATA': '固井数据', 'WELL_SUMMARY': '完井数据'}
CATALOG_FIELDS = [
    ('name', '名称'), ('code', '编码'), ('province', '省份'), ('authorized_user', '授权用户'),
    ('operator_name', '施工单位'), ('location', '位置'), ('structural_position', '所属构造'),
    ('construction_status', '施工状态'), ('enabled', '是否启用'), ('description', '说明'), ('status', '资料状态')]
WELL_FIELDS = [
    ('name', '井名'), ('code', '井号'), ('well_type', '井型'), ('location', '井位置'),
    ('province', '省份'), ('coordinate_system', '井位坐标系'), ('wellhead_n', '井口纵坐标（m）'),
    ('wellhead_e', '井口横坐标（m）'), ('wellhead_tvd', '井口垂深（m）'),
    ('magnetic_declination', '磁偏角（°）'), ('meridian_convergence', '子午线收敛角（°）'),
    ('operator_name', '作业单位'), ('structural_position', '所属构造'), ('well_status', '施工状态'), ('status', '资料状态')]
ALIASES = {'wellhead_n': 'north', 'wellhead_e': 'east'}
MANAGED_FIELDS = {'authorized_user', 'construction_status', 'enabled', 'status', 'well_status', 'engineering_status'}
IDENTITY_PATTERNS = {
    'BLOCK': r'\bSite\b.*15/9|米脂地区|区块',
    'FIELD': r'^Site$|米41-37井组|井场|井组',
    'WELL': r'^Well$|WELL NAME|井号|井名|米41-37YH3',
    'WELLBORE': r'^Wellbore$|WELLBORE NAME|井眼名称|井眼名',
}


def shown(value):
    if value in (None, ''):
        return '空值'
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def raw_evidence(raw, pattern, limit=2):
    """保留原串摘录及locator；标签候选不冒充自动匹配证据。"""
    result = []
    for block in raw['blocks']:
        # 原文全文块与已分行参数表重复，优先使用可定位参数/表格。
        if block['locator'] == 'text:original':
            continue
        for i, row in enumerate(block.get('rows', []), 1):
            for j, value in enumerate(row):
                text = str(value)
                if re.search(pattern, re.sub(r'\s+', '', text), re.I) or re.search(pattern, text, re.I):
                    snippet = ' / '.join(str(v).replace('\n', ' ') for v in row if v != '')
                    if len(snippet) > 350:
                        snippet = snippet[:350] + '…（原行其余内容见完整原文）'
                    result.append(f"{block['locator']} 第{i}行 第{j+1}列标签：{snippet}")
                    break
            if len(result) >= limit:
                return result
        for i, text in enumerate(block.get('text', '').splitlines(), 1):
            if re.search(pattern, re.sub(r'\s+', '', text), re.I) or re.search(pattern, text, re.I):
                result.append(f"{block['locator']} 文本第{i}行：{text[:550]}" + ('…（摘录）' if len(text)>550 else ''))
            if len(result) >= limit:
                return result
    return result


def hierarchy(number, result, raw):
    eng = result['engineering']
    rows = []
    parsed = {'BLOCK': {'block': eng.get('block'), 'block_code': eng.get('block_code')},
              'FIELD': {key: eng.get(key) for key in ('field', 'site', 'well_group')},
              'WELL': {'well': eng.get('well')}, 'WELLBORE': {'wellbore': eng.get('wellbore')}}
    for scope, label in SCOPES.items():
        evidence = raw_evidence(raw, IDENTITY_PATTERNS[scope])
        explanation = '原文定位候选见左；必须保留当前导入层级和祖先层级，只有未锁定的下级可修改。'
        if scope == 'BLOCK':
            if number <= 15:
                target = '15/9区块（按已有目录确认）；SLEIPNER是源工程项目，不自动当成本系统区块名。'
                explanation = ('block_code已提取15/9，但block名称仍为空；编码不能冒充已完成区块名称匹配。'
                               if eng.get('block_code') else
                               '本文件没有输出block/block_code。目录15_9-…和同井PDF只能作为跨文件核对依据，尚未自动回填本文件。')
                if not evidence:
                    evidence = ['本文件参数FIELD=SLEIPNER属于源命名空间；15/9来自外部目录/同井PDF，不能写成此原件明确的区块字段。']
            elif number == 18:
                target = '米脂地区；这是地区/区块，不能当井场。'
                explanation = 'engineering.block已输出米脂地区；区块实体基础资料候选BLOCK仍为空。'
            else:
                target = '本文件区块待确认；可用已锁定区块，或参考18号井史“米脂地区”后人工确认。'
                explanation = '本文件block为空；鄂尔多斯盆地是构造/盆地，米脂气田是气田名，均不能无条件替代区块。'
        elif scope == 'FIELD':
            if number <= 15:
                target = 'Volve F（PDF有Site原文；无后缀文本须用锁定井场或人工确认）。'
                explanation = ('site已输出Volve F，field为空；确认表单需要把site候选送到井场field。'
                               if eng.get('site') == 'Volve F' else
                               'site/field为空，外部文件名Volve F不等于原文SITE字段。')
                if number == 15:
                    explanation = 'site当前为“V olve F”，有异常空格；原始compass参数Site=Volve F。当前值未自动修正。'
            elif number == 18:
                target = '米41-37井组；系统井场名称候选米41-37。'
                explanation = '原文明确井组共4口、该井第3口；engineering.field/site/well_group均已提取米41-37。不是从井名截断猜测。'
            else:
                target = '本文件井场待确认；可用已锁定井场，或参考18号井史的米41-37井组后人工确认。'
                explanation = '本文件field/site/well_group为空；同井其他原件的识别结果没有自动成为本文件结果。'
        elif scope == 'WELL':
            target = shown(eng.get('well'))
            if number == 15:
                target = '报告内明确的Well=F-1；F-1、F-1 A、F-1 B须按各分报告井眼标题分别核定。'
                explanation = '当前将多个身份拼成“15/9-F-1, F-1 A, F-1 B”；不能按此字符串创建一口井。'
            else:
                explanation = '此值是本次识别出的井。目录井名只作校核，不用目录中的方案名替换井名。'
        else:
            target = shown(eng.get('wellbore'))
            if number == 10:
                target = '井级汇总文件可归F-2井；目录中F-2是被汇总井眼，不强制把整份文件变为井眼专属。'
                explanation = 'wellbore为空符合井级汇总用途；8个Plans是设计目录，不是8个井眼。'
            elif number == 15:
                target = '分报告识别F-1、F-1 A、F-1 B；第150页明确Well=F-1、Wellbore=F-1 B。'
                explanation = '当前wellbore为空且无轨迹提取对象，尚不能逐分支自动关联。不得用一个主井眼收容所有表。'
            elif number >= 16:
                target = '原文未识别独立井眼名；可归井级资料。若要发布轨迹，必须人工选定真实井眼。'
                explanation = 'wellbore为空；不能默认创建“主井眼”，也不能把“变更设计”“设计20”当成分支井眼。'
            else:
                explanation = '同井眼的PLAN/PROTOTYPE/ACTUAL、Max/Most、rev号都是数据/方案属性，不能增建井眼。'
        rows.append({'scope': scope, '层级': label, '原文依据': evidence or ['未找到明确的本层名称标签；当前原文范围见第8节。'],
                     '实际解析对象': parsed[scope], '应关联对象与确认边界': target, '当前结论': explanation})
    return rows


def expected_role(number):
    if number == 10 or number == 18:
        return 'WELL_SUMMARY'
    if number in (12, 14, 17):
        return 'TRAJECTORY_DATA'
    if number == 15:
        return None
    return 'ENGINEERING_REPORT'


def artifact_relation(number):
    if number in (1, 8):
        return '01/08同名F-2 rev#2方案，PDF11点/文本136点。SHA不同，应保留两份原件；不能凭方案同名合并为字节重复，数据快照是否相同须另比较。'
    if number in (11, 13):
        return '11/13同名F-11 B IOR DG3 rev0，PDF23点/文本340点。SHA不同；业务修订身份相近，但采样密度和精度不同，不保证复用数据版本。'
    if number in (12, 14):
        return '12/14均为F-11 B ACTUAL且均299点，PDF/文本SHA不同。点数相同不代表点值、参考系及不确定性指纹相同，未执行发布不能保证数据版本复用。'
    if number in (16, 19):
        return '16/19是同一提前完钻变更主题的PDF/DOCX，SHA不同；保留两种原件表示。两者均无可发布的逐点轨迹，不因文件版次增加而虚构轨迹。'
    if number in (20, 21):
        return '20/21原件SHA完全相同；在相同工程节点、相同用途下应复用文件身份。文件名后缀“20”不是原文第20版证据；换节点或换用途不适用同一去重键。'
    if number == 10:
        return '8个Plans目录行关联02—09等原件的方案身份，目录不包含逐点方向数据，不生成8个井眼或8个计算快照。Principal=Yes只说明源报告主方案，不等于系统当前指针已切换。'
    if number == 15:
        return '一份多井眼完井报告可保留一个井级原件，同时拆出各井眼数据关联；当前解析器尚未形成这些轨迹提取对象。不能把多分支资料强塞一个轨迹版本。'
    if number == 17:
        return '与18号井史含相同井的实钻表，但格式和SHA不同。249点主表、137点25米表、130行Sheet1二维辅助曲线必须区分；不能因属于同一文件而全部发布成同一实钻内容。'
    if number == 18:
        return '与17号XLS的实钻测斜可能是同一测量系列的不同表示；SHA不同。设计4241m、实际3379m和提前完钻说明不得合成一个不分用途的数据版本。'
    return '本文件属于F-2井眼的一项设计方案；Injector/Producer及Max/Most和修订号共同构成源方案身份。应保留并列方案，不能用文件上传顺序代表工程优先顺序。'


def publication_condition(number, result):
    if number == 10:
        return '无轨迹表，仅登记井级完井资料；Plans目录不触发轨迹发布。'
    if number == 15:
        return '原文有轨迹但当前提取0个；必须先解决多分支/区域数字格式解析并确定各井眼，当前不能声称可自动发布。'
    if number in (16, 19):
        return '无有效逐点轨迹，登记工程设计变更原件及修订原因即可；自动发布方法返回空，不应伪造轨迹版本。'
    notes = []
    if not result['engineering'].get('wellbore'):
        notes.append('未识别井眼，必须明确关联真实井眼')
    if number == 18:
        notes.append('工程身份trajectory_kind为空；前端可据唯一ACTUAL提取类别补出实钻，但这属于后续界面逻辑，不是解析输出')
    if number == 17:
        notes.append('必须确认选择249点主表或137点辅助测斜表，并排除Sheet1二维设计曲线')
    notes.append('具备至少2个有效测点后仍须通过MD历史/坐标基准/清洗检查，且文件为启用、两个确认项已勾选')
    if number in (2, 3, 4, 5, 6, 7, 9):
        notes.append('原文PROTOTYPE为草案，不应仅因解析成功将其默认为正式当前设计')
    return '；'.join(notes) + '。'


def version_audit(number, result, run, records, evidence_root):
    eng = result['engineering']; role = expected_role(number)
    peers = []
    for item in records:
        if item['number'] == number:
            continue
        other = json.loads((evidence_root/f"{item['number']:02d}"/'本次运行.json').read_text())
        if other['sha256'] == run['sha256']:
            peers.append(item['number'])
    owner = eng.get('wellbore') or eng.get('well')
    if number == 15:
        name = '归属尚未拆分，不能按拼接井名生成有效名称'
    elif owner and role:
        well = eng.get('well', '')
        if eng.get('wellbore') and well and not owner.lower().startswith(well.lower()):
            owner = well + '_' + owner
        owner = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', owner)
        name = owner+'_'+ROLES[role]+'_{N}'
    else:
        name = '待明确用途/归属后生成'
    rows = [
        ['源方案名', eng.get('outcome_name'), '原名保留在engineering；不是工程节点名。'],
        ['源方案系列', eng.get('series_name'), '相同井眼的不同场景仍可有不同方案系列。'],
        ['源业务修订号', eng.get('business_revision'), '原文rev/变更；不能直接当系统正整数文件版次。'],
        ['源报告版本字段', result['metadata'].get('report_version'), '报告Version与方案修订及系统版次分开。'],
        ['源阶段', eng.get('phase'), 'PLAN/PROTOTYPE/ACTUAL为源语义；当前自动注册把设计统一写PLAN。'],
        ['源测斜/导出日期', {'survey_date': eng.get('survey_date'), 'extraction_date': eng.get('extraction_date')}, '数据/导出日期不是本系统上传日期，不能据导入顺序假定设计新旧。'],
        ['文件字节指纹', run['sha256'], '同节点、同用途、相同SHA才复用文件身份；本批相同SHA编号='+shown(peers)],
        ['本批文件关系', artifact_relation(number), '文件去重与轨迹几何指纹去重分别进行。'],
        ['轨迹可发布条件', publication_condition(number, result), '本次仅离线解析，未调用确认或发布。'],
        ['系统实际文件版次/数据版本/当前指针', '未查询、未生成、未修改', '不能给出虚构的v1/v2、source_id、node_id或当前标记。'],
    ]
    return {'role': role, 'name_template': name, 'same_sha_files': peers, 'rows': rows}


def imported_entity_value(scope, key, result):
    return result['metadata'].get('entity_basic', {}).get('values', {}).get(scope, {}).get(key)


def basic_inventory(result, hierarchy_rows, basic_columns, labels):
    eng=result['engineering']; basic=result['metadata']['engineering_tables']['basic']; rows=[]
    hierarchy_by_scope={r['scope']:r for r in hierarchy_rows}
    for scope in SCOPES:
        fields=CATALOG_FIELDS if scope in ('BLOCK','FIELD') else WELL_FIELDS if scope=='WELL' else [
            ('name','井眼名称'),('code','井眼编码'),('engineering_status','施工状态'),('status','资料状态'),
            *[(k,labels.get(k,k)) for k in basic_columns]]
        for key,label in fields:
            candidate='本次该字段无解析值'; incoming=imported_entity_value(scope,key,result)
            if key in ('name','code'):
                candidate=shown(hierarchy_by_scope[scope]['实际解析对象'])
                payload='经确认表单解析到resolved_'+scope.lower()+'_id；名称/编码归属详见2.3，不属于entity_basic更新。'
                status='工程身份候选；本次未建立实体'
            elif key in MANAGED_FIELDS:
                candidate='不由文档解析替代操作者/工程状态决定'
                payload='本次未确认状态；新建节点的UNPLANNED/启用等是程序默认值，不是原文解析值。'
                status='系统管理值，不能用PARSED代替启用或已钻状态'
            elif scope=='WELLBORE':
                candidate=shown(basic.get(key))
                payload='engineering_tables.basic.'+key+'；正式关联后工程表接口从来源JSON/版本reference读取。'
                status='有同名基础表列；未实测前端/落库' if key in basic else '前端有列，本次解析未供值'
            else:
                values=result['metadata'].get('entity_basic',{}).get('values',{}).get(scope,{})
                candidates=[]
                if key in values:
                    candidates.append('entity_basic.values.'+scope+'.'+key+'='+shown(values[key]))
                if scope=='WELL':
                    source_key=ALIASES.get(key,key)
                    if source_key in basic:
                        candidates.append('井眼basic.'+source_key+'='+shown(basic[source_key])+'（不等于井实体入库载荷）')
                candidate='；'.join(candidates) or '本次entity_basic该层该字段为空；不拿本井字段冒充区块/井场属性'
                columns={'operator_name','structural_position','location'}|({'description','province'} if scope in ('BLOCK','FIELD') else {'well_type'})
                if key in columns:
                    payload='importEntityBasic读取entity_basic.values.'+scope+'.'+key+' → drilling_'+scope.lower()+'.'+key
                    if incoming is not None:
                        status='实体更新代码可接收；本次未写库'
                        if key=='well_type' and incoming not in ('直井','定向井','VERTICAL','DIRECTIONAL'):
                            status='当前值不被导入方法接受：仅直井/定向井或对应枚举'
                    else:
                        status='导入方法有此字段，但本文件未输出对应实体载荷'
                else:
                    payload='井实体页面有该字段；此importEntityBasic方法没有同名写入分支，不能以井眼basic有值推定已更新。'
                    status='当前自动实体更新未覆盖此显示字段'
            rows.append({'scope':scope,'层级':SCOPES[scope],'字段':key,'页面字段':label,'本文件实际候选':candidate,'接收路径':payload,'结论':status})
    return rows


def specific_gaps(number,result):
    gaps=[]; eng=result['engineering']; values=result['metadata'].get('entity_basic',{}).get('values',{})
    if not values:
        gaps.append(['基本信息', 'entity_basic.values={}；即便basic有施工单位/坐标/工程师，区块、井场、井的基础资料仍没有自动实体更新载荷。',
                     '补齐带层级证据的实体字段映射；区块/井场不得套用单井坐标；本次仅记缺口。'])
    else:
        gaps.append(['基本信息','仅WELL输出4个实体候选；没有BLOCK/FIELD候选，其中水平井、实际井深4241存在已列的规范化/设计语义错误。',
                     '对井型、计划井深统一清洗并区分原文角色；不要把4个候选等同于四级基本资料都齐全。'])
    if not eng.get('wellbore') and number not in (10,15):
        gaps.append(['层级与确认','本文件wellbore为空。ensureConfirmedDirectory可先归井级，但confirmReview随后查询归属井下的井眼；若新井尚无井眼，reference为空会抛错回滚。',
                     '资料可否仅归井、何时必须选择井眼须按用途区分；当前代码不能证明“新井级文件不选井眼也一定确认成功”。'])
    if eng.get('neighbor_candidates'):
        gaps.append(['层级与确认','解析结果neighbor_candidates='+shown(eng['neighbor_candidates'])+'；后端在确认载荷包含候选时逐一校验并拒绝未映射项，但当前上传确认载荷未传neighbor_candidates/engineering/neighbors_edited。',
                     '当前页面流程可能直接遗漏这些候选及其确认，不能声称已自动创建邻井关系；若由其他入口传入候选又可能被误识别项阻止。需明确两条路径，不能把“候选被丢弃”写成“已正确匹配”。'])
    if eng.get('trajectory_kind') in ('DESIGN','ACTUAL') or result.get('trajectories'):
        gaps.append(['版本传递','SourceUploadDialog.confirmAllInlineReviews仅发送用途、类别、层级、提取表和文件元数据；autoCreateTrajectoryVersion的commit body没有businessRevision。注册方法在入参为空时使用DATA-v{轨迹版本号}。',
                     '源business_revision='+shown(eng.get('business_revision'))+'、方案名='+shown(eng.get('outcome_name'))+'虽保存在解析JSON，却未证明被自动发布写成相同业务修订；需显式传递或按完整方案身份关联。'])
    if eng.get('phase')=='PROTOTYPE':
        gaps.append(['文件状态与当前版本','解析器usage_state=DRAFT、phase=PROTOTYPE，但fileProposal默认ACTIVE，autoCreateTrajectoryVersion写activate=true，registerImportedTrajectory把DESIGN阶段写PLAN。',
                     '草案需要用户明确启用/发布选择；默认启用可能让后上传的成本草案替换正式rev#2。这是当前静态逻辑风险，本次未执行。'])
    if number==18:
        gaps.append(['用途与轨迹','井史原用途WELL_SUMMARY，但前端若从唯一ACTUAL提取类别补得row.kind=ACTUAL，且原名以.doc结尾，不在CSV/XLS等强制改用途列表中。',
                     '应明确采用完井资料原件＋实钻数据关联，不能把前端类别推断写成解析器已经输出ACTUAL，亦不能随意改为工程设计。'])
    if number==15:
        gaps.append(['多井眼归属','拼接well、空wellbore和0个提取对象，不能让现有“多数据集分别关联”自动产生F-1/F-1A/F-1B的真实分支载荷。',
                     '先按分报告建立数据/身份边界；原件可归井级，多井眼数据分开关联。本次未构造补值。'])
    return gaps


def enrich(number,result,raw,run,records,evidence_root,root,mdtable,link,basic_columns,labels):
    """返回2.3起的内容、3.2起的内容和可机读审计对象。"""
    hier=hierarchy(number,result,raw)
    ver=version_audit(number,result,run,records,evidence_root)
    inventory=basic_inventory(result,hier,basic_columns,labels)
    gaps=specific_gaps(number,result)
    h=['### 2.3 本文件区块、井场、井、井眼逐级归属','',
       '本轮补充复用已保存的真实解析结果，另核对当前前后端代码。第1节的运行时间及耗时来自对应本次运行.json；本轮没有重复解析或新增上传/入库耗时。','',
       '“应关联对象”是依据原文及既有目录提出的核对结论，不是对解析器补写结果。原文未明确的项保留待确认；目录和其他原件的证据不冒充本文件原文。','']
    h+=mdtable(['层级','本文件原文依据/候选','当前解析值','应关联对象与确认边界','当前结论'],[
        [r['层级'],'；'.join(r['原文依据']),r['实际解析对象'],r['应关联对象与确认边界'],r['当前结论']] for r in hier])
    h+=['### 2.4 在四级导入时，本文件分别锁定什么','',
        '这里说明现有表单和后端校验的处理规则，未执行四级上传测试。下级候选使用2.3的实际值；原文缺失或冲突不因入口已选定而变成“已正确解析”。','']
    h+=mdtable(['导入入口','固定不可修改','可核对修改的下级','本文件仍需处理'],[
        ['区块','当前区块','井场、井、井眼','以2.3的候选分级核对；本文件有多个数据集时逐组确认。'],
        ['井场','当前井场及区块','井、井眼','不允许把原文候选改掉已选井场；原文归属冲突需换正确入口或核实识别。'],
        ['井','当前井、井场、区块','井眼','不把方案名/rev号建立为井眼；井眼为空的实际文件不能直接声称已有轨迹归属。'],
        ['井眼','当前井眼、井、井场、区块','无可修改的工程身份','原文明确的井眼与入口不一致会阻止确认；缺失身份仍需检查来源是否确属该井眼。']])
    h+=['文件选择后仅进行上传暂存和解析。表单两个确认框均勾选并提交后，confirmReview才解析或创建下级关系；名称/编码不是四个可任意改动的文本。后端以锁定的ID重新校验祖先归属。任何异常会使该确认事务回滚。本次没有执行该事务。','',
        '### 2.5 本文件在文件管理八列中是什么','']
    current_role=result['engineering'].get('document_role')
    role=ver['role']
    role_text=ROLES[role]+'（按本文件业务建议，确认前可修改）' if role else '多分支完井报告原件建议完井数据；拆出的测斜数据建议测斜数据，不能混为一个用途载荷'
    h+=mdtable(['文件管理列','本文件依据/候选','系统如何管理及当前限制'],[
        ['文件名称',ver['name_template'],'这是名称模板，{N}须查询归属节点同用途已占用最大版次后生成，不是本次实际文件名；原始文件名仍保留用于溯源。'],
        ['工程层级','；'.join(r['层级']+'='+shown(r['实际解析对象']) for r in hier),'最终以已确认resolved_node_id为准，未确定井眼的文件不能写成井眼专属。'],
        ['文件用途','解析器原值='+shown(current_role)+'；建议='+role_text,'允许的五类为工程设计、测斜数据、钻井报表、固井数据、完井数据。TRAJECTORY_REPORT是解析器旧内部值，确认时必须转为允许用途。设计类前端会转ENGINEERING_REPORT；本批01/11是设计、12是实测，不能都因Survey字样归测斜。'],
        ['文件版次','本次没有数据库版次值；源业务修订='+shown(result['engineering'].get('business_revision')),'同节点、同用途共享正整数版次序列，查MAX+1；不是每种格式各自从1开始，也不是原文rev号。存在相同SHA则复用已有版次。'],
        ['文件修订原因',result['engineering'].get('change_reason') or '本文件未自动形成修订原因输入值','原文变更原因与properties_json.revision_reason是不同字段。默认首次导入写首次导入，后续默认空；有原文原因也仍须填写确认，不声称已自动带入。文件行眼睛图标查看。'],
        ['文件状态','解析器usage_state='+shown(result['engineering'].get('usage_state'))+'；不等于用户文件状态','用户文件状态仅草稿DRAFT、启用ACTIVE、禁用FORBIDDEN。默认建议启用；业务修订内部HISTORICAL及轨迹当前/历史不能直接当文件状态。启用不表示当前计算一定引用它。'],
        ['文件格式',run['format'],'真实格式据魔数/读取器识别，representation_format保存来源格式。无后缀文本不是新井眼或无格式垃圾。'],
        ['操作','修改文件名称、导出文件、文件预览、状态修改、删除；工具栏导入/导出，修订原因查看','预览/原件下载的代码路径指向保留原件，解析内容查看是另一入口；本次未运行浏览器预览。改名不改变原件SHA或轨迹数值。禁用/删除须检查工程引用。']])
    h+=['### 2.6 本文件的文件版次、源修订和轨迹版本分别是什么','']
    h+=mdtable(['版本事项','本文件实际值/结论','管理含义'],ver['rows'])
    h+=mdtable(['对象','存储/唯一性依据','与本文件的关系'],[
        ['原件及解析结果','data_file.sha256；drilling_source_document；提取表drilling_source_extraction','保留原始字节、全部来源结构、所选提取表及原始定位；不因系统名称变化重写原件。'],
        ['工程文件身份/版次','drilling_engineering_file_identity：同node_id文件名唯一；同node_id+document_role+edition_no唯一；同node_id+document_role+SHA唯一','同井眼不同方案共享用途版次序列；PDF/DOCX/文本字节不同可各有版次。跨井眼可有相同内容，但应各自按所属井眼命名。'],
        ['几何与数据快照','drilling_survey_version及station；drilling_trajectory_version','指纹包含清洗后MD/INC/AZI、参考系和测量参数；设计还含design_nodes。同节点表与详细表归同一设计业务版本；不会因两个标签页分别发布。'],
        ['业务方案修订','drilling_engineering_revision及revision_data','自动注册按数据快照登记，空修订号回退DATA-v…；不能直接宣称已按源方案系列完整归档。'],
        ['当前计算指针','drilling_trajectory_head：wellbore_id+trajectory_kind；工程发布head另存业务修订关联','设计与实钻分开。自动发布activate=true会选择新/复用版本；仅同SHA早退复用分支不主动恢复旧指针。当前值本次未读取。']])
    h+=['确认事务的实际次序：验证两个确认项及用途 → 验证导入固定层级 → 解析/创建确认的下级 → 写实体基础候选 → 导入有归属的靶区与测量 → 清洗并生成/复用轨迹快照、登记业务修订和当前指针 → 关联原件并保存人工文件元数据。confirmReview是事务入口，失败应回滚本次确认写入；此前已暂存的原件和解析记录不等于被物理删除。','',
        '历史恢复通过轨迹表“切换版本”并确认，选择已保存的数据快照；不是改文件名称或文件版次。旧快照保留。切换后的工程引用/防碰计算由版本切换方法触发，本次没有执行恢复或验证计算结果。','',
        '#### 2.6.1 与本批同井原件逐份比较','',
        '这是原件/解析值比较表，未模拟数据库编号。修订号为空的不同场景不自动合并；相同修订号而不同点数/参考系也不直接认定为同一个数据快照。SHA短码仅用于扫读，完整指纹在各份报告。','']
    related=[]
    for item in records:
        peer_number=item['number']
        if not (number<=10 and peer_number<=10 or 11<=number<=14 and 11<=peer_number<=14 or number==15 and peer_number==15 or number>=16 and peer_number>=16):
            continue
        peer=json.loads((evidence_root/f'{peer_number:02d}'/'当前解析器完整输出.json').read_text())
        peer_run=json.loads((evidence_root/f'{peer_number:02d}'/'本次运行.json').read_text())
        identity=peer['engineering'];tables=peer['metadata']['engineering_tables']
        related.append({'number':peer_number,'outcome_name':identity.get('outcome_name'),'business_revision':identity.get('business_revision'),
                        'phase':identity.get('phase'),'survey_date':identity.get('survey_date'),
                        'nodes':len(tables.get('design_nodes',[])),'details':len(tables.get('design_details',[])),
                        'survey':len(tables.get('survey',[])),'sha256':peer_run['sha256'],'report':item['report']})
    h+=mdtable(['编号/原件说明','当前识别方案名','源阶段/修订号','源测斜日期','设计节点/详细点/实测点','SHA前12位'],[
        [link(str(p['number'])+' '+p['report'],root/'docs/原件解析'/p['report']),p['outcome_name'],str(p['phase'] or '空')+' / '+str(p['business_revision'] or '空'),p['survey_date'],
         f"{p['nodes']} / {p['details']} / {p['survey']}",p['sha256'][:12]] for p in related])
    h+=[
        '### 2.7 本文件这三方面仍未完成的内容','']
    h+=mdtable(['方面','已核实缺口或限制','应处理方式（本次未实施）'],gaps)
    java=root/'ruoyi-java/ruoyi-admin/src/main/java/com/ruoyi/web/controller/drilling'
    h+=['以上状态、唯一性和事务说明的实现依据：'+link('文件身份约束',java/'EngineeringFileIdentity.java')+'；'+link('文件版次和自动修订登记',java/'EngineeringLibraryService.java')+'；'+link('确认/层级/发布链',java/'SourceRegistryController.java')+'；'+link('导入弹窗实际提交字段',root/'ruoyi-vue3/src/views/drilling/basic/survey/SourceUploadDialog.vue')+'。','']
    b=['### 3.2 四级基本信息逐字段对应当前页面','',
       '下表按CatalogPage实际展示函数和井眼basicColumns列定义逐字段核对。“井实体基本信息”与“井眼基础数据”分开列出。区块/井场的授权用户和施工状态来自系统管理，不由文档随意覆盖；单井的坐标、海拔不得提升为区块/井场属性。空值仅表示本次解析输出为空，不能自动推断原件没有相关文字；已证实的原文漏项见第7节。','']
    for scope,label in SCOPES.items():
        b+=['#### '+label+'基本信息','', '前端位置：工程项目管理 → '+('所选井眼上方公共资料及“基础数据”标签页' if scope=='WELLBORE' else '所选'+label+' → 基本信息标签页')+'。','']
        b+=mdtable(['页面字段','字段键','本文件实际解析候选','实体/业务接收路径','当前匹配结论'],[
            [r['页面字段'],r['字段'],r['本文件实际候选'],r['接收路径'],r['结论']] for r in inventory if r['scope']==scope])
    b+=['### 3.3 基本信息的更新与版本恢复边界','',
        'entity_basic更新的是区块/井场/井的当前主资料字段，importEntityBasic没有为每个基本资料字段创建与轨迹快照一一对应的历史版本。轨迹切换也未显示会回滚这些主资料；因此不能把“轨迹可切换”说成“全部基础资料可按原文恢复”。井眼basic查询还会按source_id顺序合并可见来源，以所选/当前轨迹参考修订部分坐标基准，再合并井眼reference_json.engineering_basic的人工值；来源JSON中的值与实体表当前值可能不同。本文件哪些字段会有这种差别已在3.2列出。','',
        '地面海拔elevation、补心海拔kelly_bushing_elevation_m、补心距kelly_height与深度基准高程depth_datum_elevation_m分别核对，不能互相代填。工程师、项目名称、井别即使保留在井metadata或井眼basic，也不代表当前井实体页面有同名展示项；3.2按现有页面列出，3节开头保留本文件实际完整basic值。','',
        '本节页面清单依据：'+link('四级页面与编辑表单',root/'ruoyi-vue3/src/views/drilling/basic/CatalogPage.vue')+'；'+link('井眼基础列',root/'ruoyi-vue3/src/utils/appendixTables.js')+'；'+link('实体基本资料接收和查询合并',java/'EngineeringTableService.java')+'。','']
    return h,b,{'number':number,'hierarchy':hier,'file_version':ver,'related_files':related,'basic_fields':inventory,'gaps':gaps,
                'scope':'离线解析输出与静态前后端代码核对，未上传、未连接数据库、未运行确认发布或浏览器'}
