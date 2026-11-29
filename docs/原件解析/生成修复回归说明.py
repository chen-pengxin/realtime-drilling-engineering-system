"""从修复前审计、真实重解析输出及已保存测试日志生成修复对照说明。"""
import json
import re
from pathlib import Path

DOCS=Path(__file__).resolve().parent
ROOT=DOCS.parents[1]
OLD=DOCS/'逐文件核查证据'
NEW=DOCS/'修复回归证据'


def read(path):return json.loads(path.read_text())
def value(item):
    if item is None or item=='':return '空值（不补造）'
    return json.dumps(item,ensure_ascii=False) if isinstance(item,(dict,list)) else str(item)
def cell(item):return value(item).replace('|','\\|').replace('\n','<br>')
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |',*['| '+' | '.join(cell(x) for x in row)+' |' for row in rows]])
def link(path,label=None):return f'[{label or path.name}](<{path}>)'


def response(gap,result):
    title=gap['问题'];t=result['metadata']['engineering_tables'];basic=t['basic'];eng=result['engineering']
    if title.startswith('Bottom Hole '):
        key={'MD':'actual_depth_m' if eng.get('phase')=='ACTUAL' else 'design_depth_m','TVD':'actual_tvd_m' if eng.get('phase')=='ACTUAL' else 'design_tvd_m','NS':'well_bottom_north','EW':'well_bottom_east'}[title.rsplit(' ',1)[-1]]
        return '已补映射',f'{key}={value(basic.get(key))}；按设计/实钻角色分开。'
    if title=='Surface井口与相对偏移原点混用':
        ref=result['trajectories'][0]['reference']
        return '已修复',value({k:ref.get(k) for k in ('wellhead_north','wellhead_east','source_offset_origin_north','source_offset_origin_east')})+'；回写仍采用源偏移原点。'
    if title=='参考点被放进父井眼字段':return '已修复',f'parent_wellbore={eng.get("parent_wellbore")!r}；起算说明独立保留，不创建参考点井眼。'
    if title=='井场名称未明确':return '需人工确认的原文边界','不凭FIELD=SLEIPNER等项目标签创建井场；当前导入层与祖先固定，缺失的下级通过关联表单选择或修改。中文原件没有分支名称时，井眼也不自动命名为主井眼。'
    if title=='文本测斜工具记录缺工具名称和测量记录列':
        records=[r for b in result['document']['blocks'] if b.get('semantic_type')=='TOOL_PROGRAM' for r in b.get('records',[])]
        return '已拆分并接入解析详情',value(records[0] if records else [])
    if title=='投影分带误读为工具说明':return '已修复','projection_zone='+value(result['metadata'].get('projection_zone'))+'；工具PROJECTION说明不再覆盖地图投影。'
    if title=='地磁记录尚未自动接入工程磁参数':return '版本参考已保留；通用参数仍需人工确认',value({k:v for k,v in result['trajectories'][0]['reference'].items() if k.startswith('magnetic_')})+'；地磁来源分组可查，不自动覆盖系统通用参数，不调用外部API。'
    if title=='设计靶点附加属性丢在来源段':return '已保留业务靶区属性',value({k:v for k,v in t['targets'][0].items() if k in ('name','dip_angle','dip_direction','geographic_coordinates','offset_north','offset_east','geometry','vertices')})+'；解析详情展示，未为标准靶区表增加不对应的列。'
    if title=='8行Plans是方案目录，不是8条轨迹':return '目录与轨迹分开','源设计方案目录按原记录保留；无逐点数据的目录行不创建计算轨迹或井眼。不同原件的方案名、系列、修订与阶段进入业务版本身份。'
    if title=='多井报告中的测斜表全部未形成轨迹':return '已修复','F-1/F-1 A/F-1 B分别100/103/97点；每井眼普通与地理表示各一份，共6个提取对象，不把两种表示相加为新增测点。'
    if title=='多井标题没有拆为独立井眼':return '已修复','well='+value(eng.get('well'))+'；每个提取对象绑定真实wellbore_name，上传修改中分别选定。'
    if title=='原文误差传播表没有进入不确定性数据':return '已提取来源误差；不虚构协方差','各分支100/103/97条源误差记录绑定MD及2.45 sigma，保存工具、半轴及偏差。解析详情有测点位置误差分组；原文不足以唯一确定完整协方差时，不伪装成可直接计算的协方差。'
    if title=='变更后3379m井段未进入深度字段':return '已修复','design_depth_m='+value(basic.get('design_depth_m'))+'；变更设计不当作实钻进度。'
    if title=='1.2.2设计依据没有完整合并':return '已修复',value(basic.get('design_basis'))
    if title in ('主表未命名辅助列没有绑定井口/绝对坐标','Sheet1只有设计MD/TVD曲线数据','不能把无标题计算列当实钻靶点'):
        return '保留原文边界',gap['后续应处理']+' 原单元格仍在原件/结构证据；不自动将无标题数字冒充业务字段。'
    if title=='设计二维曲线也进入了测量记录集合':return '已修复',f'测量集合{len(result["metadata"]["business_measurements"]["records"])}条＝主表249＋派生表137；130条设计MD/TVD曲线已排除。'
    if title=='井史中设计列的6组靶点没有进入targets':return '已修复',value([{'name':r['name'],'md':r['md']} for r in t['targets']])+'；源两处E均保留，必须核对修名，不能静默丢一组或猜成F。'
    if title in ('横向/纵向偏差及方向说明遗漏','上下偏差只保留数值'):
        return '已修复',value({k:v for k,v in t['target_points'][0].items() if 'offset' in k or 'direction' in k or k=='remark'})+'；数值幅值和原文方向分开，不擅自约定正负。'
    if title=='提前完钻说明被当作靶点D入靶':return '已修复',f'实际入靶仅{len(t["target_points"])}条A/B/C；完钻MD/TVD/N/E='+value({k:basic.get(k) for k in ('actual_depth_m','actual_tvd_m','well_bottom_north','well_bottom_east')})
    if title in ('补心海拔1145.527没有进入补心海拔字段','基础数据字段 depth_datum_elevation_m'):return '已修复',value({k:basic.get(k) for k in ('elevation','kelly_bushing_elevation_m','kelly_height','depth_datum_elevation_m')})+'；地面、补心海拔和补心距分开。'
    if title=='磁偏角漏掉41角分':return '已修复','magnetic_declination='+value(basic.get('magnetic_declination'))+'°；角分不丢失，西偏与负号不重复取反。'
    if title=='设计文件4241m进入actual_depth_m':return '已修复','design_depth_m='+value(basic.get('design_depth_m'))+'；该设计文件没有actual_depth_m。'
    if title=='水平井没有在实体基础信息路径规范化':return '已修复','basic与entity_basic的井型均为定向井，原井型文字保留在原文证据。'
    if title=='钻井目的及目的层位未正确提取':return '已修复',value({k:basic.get(k) for k in ('drilling_purpose','formation')})
    if title.startswith('源轨迹偏移字段 ') or title.startswith(('设计轨道详细数据字段 ','实际轨迹测斜数据字段 ')):
        key=title.rsplit(' ',1)[-1];group='survey' if title.startswith('实际') else 'design_details'
        points=t.get(group,[]) or (result['trajectories'][0]['rows'] if result['trajectories'] else [])
        present=[p.get(key) for p in points if p.get(key) is not None]
        return '来源量已保留；统一别名接入解析详情',f'{key}有值{len(present)}条，首例={value(present[0] if present else None)}；offset_e/n同时提供offset_east/north别名。标准附录表按已有列，不把扩展列误当漏解析。'
    if title.startswith('实钻轨迹入靶数据字段 '):
        key=title.rsplit(' ',1)[-1]
        return '已接入解析详情及正式记录几何/指标',f'{key}首例={value(t["target_points"][0].get(key))}；N/E保存到几何，靶向/偏差保存到指标及说明。原靶向不冒充实测方位。正式标准表无同名列的部分不宣称新增显示。'
    if title.startswith(('基础数据字段 ','靶区数据字段 ')):
        key=title.rsplit(' ',1)[-1];items=t.get('targets',[]) if title.startswith('靶区') else [basic]
        present=[x[key] for x in items if x.get(key) not in (None,'')]
        return '来源保留与现有页面承接',f'{key}首例={value(present[0] if present else None)}；已有解析详情接收。项目组保留原名，工程变更原因不覆盖人工文件修订说明。专用标准表无同名列仍按原表展示。'
    return '需单独核对',gap['后续应处理']


def main():
    summary=read(NEW/'21份原件回归结果.json')
    out=['# 解析匹配修复与回归结果','',
      '项目：`realtime-drilling-engineering-system`。本轮按21份原件的修复前审计修正解析器、关联确认、文件/轨迹版本及页面接收路径。修复前报告和原始证据完整保留；下文每份文件独立列出基本信息、归属、源方案身份、原问题、原因和修复结果。','',
      '## 1 实际验证范围','',
      f'真实原件重解析：{summary["executed_at"]}，21份、{summary["checks"]}项检查，结果{summary["result"]}。每份输出JSON均保存，原件SHA-256没有改变。解析耗时是本机这一轮的单次观测，不代表并发性能承诺。','',
      table(['验证层','实际执行与结果','不能据此代替的验证'],[
        ['真实原件离线','21份；183项检查通过；另用HTTP临时文件上下文复现井史井名问题并验证修复。','没有将21份全部确认发布到现有业务库。'],
        ['Python','相关组合139 passed、3 skipped；补充井底观测修复后相关22项通过。跳过项为既有测试的原件目录缺失。','3项跳过不是通过；可读文字和有标签表格不等于任意扫描图片都能无误识别。'],
        ['Java','Maven package含测试：87项，0失败、0错误、1跳过。','未重新执行四级全部组合的真实数据库正式发布/切换/回滚。'],
        ['前端','19项Node测试通过，生产构建成功；浏览器真实登录、井资料编辑、井级原件上传、解析查看、暂存靶名修改及恢复。','本次使用Codex内置浏览器1280×720；原生Edge控制不可用，不冒充Edge验收。'],
        ['数据库','井史上传保存原件、暂存解析和待确认记录；只读SQL核对身份、清洗结果及计时。暂存靶名修改后已恢复原名。','没有点击整体确认发布，不生成本轮正式业务版本，不更新本轮业务井当前轨迹。'],
        ['启动','三个服务运行；启动器改为仅显式--seed-test-cases时检查/导入测试案例。','首次使用旧启动器重启时确实执行了既有测试案例A/B/C的检查，不能说本轮数据库完全没有写入。']]),'',
      '## 2 已修改的数据处理与版本控制','',
      table(['环节','修复后的行为'],[
        ['身份','正文井名、井组/井场分开；来源目录仅采用原始路径。HTTP临时目录不参与身份匹配。井眼没有明确来源名时，保留空值，提供当前井下已有井眼下拉框，也可填写原文新名称。'],
        ['基础资料','共用清洗结果生成本井实体更新载荷；区块/井场不接收单井坐标。井资料页面补接项目名称、工程师、井别、目的层位及设计/实际深度，井别下拉，表单自适应分列。'],
        ['源数据','井口与源偏移原点分开；设计/实际井深分开；地面海拔、补心海拔、补心距分开；角度兼容全角角分符号。提前完钻数据保存为井底观测，不伪装命中靶点。'],
        ['来源误差','三井眼PDF分别解析普通、地理和2.45sigma误差报告。误差半轴和偏差按原文保留，缺少完整方向信息时不生成虚假协方差。'],
        ['确认','本级与祖先固定，每份文件可调整下级与邻井。两个确认框仍在主导入表单底部。重名源靶点先在解析内容中人工修名，保留原始结构与审计日志。'],
        ['文件版次','文件名称/版次与源方案修订号分别传递。SHA重复与业务轨迹指纹分别处理；新版解析器或新导入范围使用新的暂存解析，不覆盖已发布来源。'],
        ['轨迹版本','正式版本保存源方案名、系列、修订、阶段及解析器版本。Max/Most等并列方案不因几何相同就合并为同一方案；设计节点与详细点只在所选来源集合中合并。'],
        ['启用与恢复','PROTOTYPE新导入默认草稿；草稿/禁用不导入正式工程数据、不更新当前指针；启用确认才进入现有发布事务。切换/恢复按版本快照恢复源方案身份和来源基础资料。'],
        ['重新解析','当前业务解析器标识source-business-2026.11.29.3。旧解析快照重新上传不会因同SHA直接沿用旧读取结果；原件仍可复用。'],
        ['测量集合','有同一locator/表头来源及相同条数的轨迹与测量表只审一次；独立MWD来源仍单独列出，不丢独立测量。']]),'',
      '## 3 浏览器操作与截图','',
      '登录本地5173 → 基础功能 → 工程项目管理 → 米41-37YH3井 → 文件管理 → 导入文件 → 选择井史DOC原件 → 自动解析 → 查看解析内容 → 展开设计靶区及实际入靶 → 修改末行靶名为“靶点E（暂存验证）” → 确定成功 → 改回“靶点E” → 取消本次整体导入。修复临时目录问题后重新上传核对井名；修复重复数据集后重新打开修改表单核对文件版次及井眼选项。','',
      '以下截图由浏览器工具直接保存，未拼接、未用构造页面替代。截图01—06为核查过程中发现问题时的状态，07—11为相应修复后复查；08仍为定位重复来源时的中间状态，最终单表入口以10、11为准。','']
    for name,description in [('02-原件上传自动解析.jpg','实际原件上传完成，解析在原表单内进行'),('03-实际入靶解析.jpg','井史实际入靶为A/B/C三条'),('04-设计靶点及修名入口.jpg','设计靶区六条，源文两个E靶名保留'),('05-暂存靶名修改成功.jpg','暂存靶名修改成功，后续已恢复原名'),('07-井资料布局修复后.jpg','井资料表单修复后分列，长标签不再挤压'),('09-上传井名修复后.jpg','重传后井名为米41-37YH3，井组为米41-37'),('10-单表关联最终结果.jpg','同一测斜来源只审一次，文件信息可编辑，上级固定'),('11-井眼候选下拉框.jpg','原文缺井眼名时选择本井已登记井眼')]:
        out.extend([description+'：','',f'![{description}]({NEW/"浏览器"/name})',''])
    out.extend(['浏览器末次控制台错误/警告：'+link(NEW/'浏览器/console-final.json')+'。暂存数据库值及首次上传的服务端分阶段计时见 '+link(NEW/'浏览器/暂存数据库最终核对.json')+'。其中import_timings是新暂存来源继承的首次上传记录，不作为最后一次缓存重解析的耗时；最终离线原件逐份计时见各文件小节。','',
       '## 4 逐文件修复对照','',
       '表中数量依次为靶区、设计节点、设计详细点、实测主表、实际入靶。多提取对象的总量另列，不把普通/地理重复表示相加冒充新的测点。以下“管理修复”属于代码与单元测试核对，未对每份原件实际确认发布；不填造数据库版次和当前指针。',''])
    for f in summary['files']:
        n=f['number'];result=read(NEW/f'{n:02d}/修复后解析输出.json');eng=result['engineering'];t=result['metadata']['engineering_tables'];gaps=read(OLD/f'{n:02d}/逐项缺口.json');management=read(OLD/f'{n:02d}/基本信息层级版本核查.json')
        out.extend([f'### 4.{n} {Path(f["source"]).name}','',
          '输入：'+link(Path(f['source']))+'；完整修复后输出：'+link(NEW/f'{n:02d}/修复后解析输出.json')+'。','',
          table(['项目','本文件实际结果'],[
            ['SHA-256',f['sha256']],['解析状态 / 单次耗时',f'{f["status"]} / {f["seconds"]:.3f} s'],
            ['五类表修复前',' / '.join(map(str,f['before'].values()))],['五类表修复后',' / '.join(map(str,f['after'].values()))],
            ['轨迹提取对象',f['trajectory_extractions']],['清洗逐表行数',f['cleaning']],
            ['原文区块 / 井场 / 井 / 井眼',{k:eng.get(k) for k in ('block','field','site','well','wellbore')}],
            ['源方案身份',{k:eng.get(k) for k in ('outcome_name','series_name','business_revision','phase')}],
            ['文件版次与当前指针','未执行本文件正式发布；数据库已有版次由确认时提案/唯一约束决定，不用源rev替代文件版次。'],
            ['实体更新候选',result['metadata']['entity_basic']['values']]]),'',
          '**本文件解析后的全部基础业务字段**','',table(['字段','真实解析值'],t['basic'].items()),'',
          '**原问题、原因与本次处理**','',table(['原问题','原文与修复前原因','当前处理结论','修复后实际证据 / 边界'],[[g['问题'],g['原文位置和内容']+'；'+g['原因或边界'],*response(g,result)] for g in gaps]),'',
          '**基本信息、归属和版本管理专项**','',table(['原管理问题','原原因','当前实现与验证边界'],[[x[0],x[1],{
             '基本信息':'已从同一清洗结果生成entity_basic候选，字段见上表；本井字段不写到父级。正式更新入口已修改并通过Java测试，未对本文件逐一确认入库。',
             '层级与确认':'普通井级资料允许不选井眼登记；有轨迹时必须选择真实井眼，当前与上级不可改。邻井候选随确认载荷传递并校验。浏览器验证井级固定范围和井眼候选；四级全部发布组合未重跑。',
             '多井眼归属':'每个提取对象保留真实井眼名，可单独修改关联；报告封面复合名称不直接创建井眼。真实重解析检查通过，未批量发布六个表示。',
             '版本传递':'源outcome/series/revision/phase与文件edition分别传到发布链，业务版本reference保存source_business_identity；编译及单元测试通过，未填写本文件未实测的正式业务版本。',
             '文件状态与当前版本':'PROTOTYPE新文件默认草稿；显式启用才更新正式数据及当前指针。非启用文件不导入正式表。前端载荷、后端策略已测，未对本原件做真实指针切换。',
             '用途与轨迹':'完井资料原件用途与其实际测斜数据类别独立保留；不是把整个井史强改为工程设计。浏览器已显示用途完井数据与实际轨迹/入靶分组。'}.get(x[0],x[2])] for x in management['gaps']]),''])
    out.extend(['## 5 测试日志、剩余边界与本地版本','',
       '原件没有明确名称、无标题辅助列、只有MD/TVD的设计曲线、源文件两个同名E靶点，都保留核对要求。源误差表缺少完整协方差方向信息时，不把半轴乘除sigma后假称已完成完整误差模型转换。PDF保留源版式回写已做相关回归；本轮没有为21份逐一执行前端下载后重新比对。','',
       '浏览器上传留下的是待确认暂存来源；改名测试已恢复。已有业务库中的旧解析数据不会在升级时自动重写，需重新上传并核对确认。正式文件/轨迹版本、四级组合、发布后恢复的全链验证尚未在本轮全部重跑。','',
       '本地分支`feat/witsml-doc-parse-unmerged`；修复前基点`6e3e842`。应用代码提交：`5f846de`（解析及业务字段）、`04d4239`（实体/确认/版本）、`effd708`（HTTP身份、重复来源审查及表单）、`570e9a7`（提前完钻井底资料）、`12a3663`（来源表头去重）。本文、回归工具与证据另作本地提交。没有推送远程或合并main。','',
       '需要恢复代码时，可先在当前提交建立备份分支，再新建分支指向修复前基点查看旧版本，或用git revert按提交逆序撤销修复。代码回退不会自动回退数据库中的用户业务操作，不能用reset替代数据库备份。','',
       '测试日志：'+ '；'.join(link(p) for p in sorted((NEW/'测试日志').glob('*')))+'。',''])
    (DOCS/'解析匹配修复与回归结果.md').write_text('\n'.join(out),encoding='utf-8')


if __name__=='__main__':main()
