from pathlib import Path
from math import ceil
from copy import deepcopy
from PIL import Image
import shutil
from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.oxml.xmlchemy import OxmlElement
from pptx.oxml.ns import qn

ROOT = Path('/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system')
SOURCE = Path('/Users/ermoon/Documents/项目报告/答辩PPT/结题汇报.pptx')
BASE_COPY = ROOT / 'outputs/stage-report-replanned-20261217/.build/base-template.pptx'
CANDIDATE = ROOT / 'outputs/stage-report-replanned-20261217/.build/assembled.pptx'

prs = Presentation(str(SOURCE))

RED = RGBColor(192, 0, 0)
NAVY = RGBColor(0, 0, 102)
BLACK = RGBColor(0, 0, 0)
GRAY = RGBColor(90, 90, 90)
FONT = '微软雅黑'


def font_east_asia(run, name=FONT):
    run.font.name = name
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find(qn('a:ea'))
    if ea is None:
        ea = OxmlElement('a:ea')
        latin = rpr.find(qn('a:latin'))
        if latin is not None:
            latin.addnext(ea)
        else:
            rpr.append(ea)
    ea.set('typeface', name)
    cs = rpr.find(qn('a:cs'))
    if cs is None:
        cs = OxmlElement('a:cs')
        rpr.append(cs)
    cs.set('typeface', name)


def set_shape_text(shape, text, font_size, color, bold=False, align=PP_ALIGN.LEFT):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    p.space_before = Pt(0)
    p.space_after = Pt(0)
    run = p.add_run()
    run.text = text
    font_east_asia(run)
    run.font.size = Pt(font_size)
    run.font.color.rgb = color
    run.font.bold = bold
    return tf


def add_box(slide, x, y, w, h, text='', size=20, color=BLACK, bold=False,
            align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, margin=0):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(margin)
    tf.margin_right = Inches(margin)
    tf.margin_top = Inches(0.01)
    tf.margin_bottom = Inches(0.01)
    tf.vertical_anchor = valign
    p = tf.paragraphs[0]
    p.alignment = align
    p.space_before = Pt(0)
    p.space_after = Pt(0)
    p.line_spacing = 1.08
    if text:
        r = p.add_run()
        r.text = text
        font_east_asia(r)
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
    return shape


def add_note(slide, seconds, text, source=''):
    suffix = f' 来源：{source}。' if source else ''
    slide.notes_slide.notes_text_frame.text = f'建议用时{seconds}秒。{text}{suffix}'


def set_page_number(slide, number):
    for ph in slide.placeholders:
        if ph.placeholder_format.type == PP_PLACEHOLDER.SLIDE_NUMBER:
            ph.text = str(number)
            for paragraph in ph.text_frame.paragraphs:
                for run in paragraph.runs:
                    font_east_asia(run)


# Keep the supplied cover, outline and original body model. For every body
# slide copy the original title and one native text frame, including its bullet.
reference = prs.slides[2]
reference_title = deepcopy(reference.shapes[-1]._element)
reference_body = deepcopy(reference.shapes[-2]._element)


def insert_copy(slide, element):
    model = deepcopy(element)
    existing_ids = [sh.shape_id for sh in slide.shapes]
    model.find('.//' + qn('p:cNvPr')).set('id', str(max(existing_ids, default=1) + 1))
    slide.shapes._spTree.insert_element_before(model, 'p:extLst')
    return slide.shapes[-1]


def base_slide(section_title):
    if len(prs.slides) == 3 and not getattr(base_slide, 'used_model', False):
        slide = reference
        base_slide.used_model = True
        for sh in list(slide.shapes)[1:]:
            sh._element.getparent().remove(sh._element)
    else:
        slide = prs.slides.add_slide(reference.slide_layout)
        for shape in list(slide.shapes):
            if shape.is_placeholder and shape.placeholder_format.type == PP_PLACEHOLDER.SLIDE_NUMBER:
                continue
            shape._element.getparent().remove(shape._element)
    title = insert_copy(slide, reference_title)
    set_shape_text(title, section_title, 32, RED, True, PP_ALIGN.CENTER)
    set_page_number(slide, len(prs.slides))
    return slide


def set_model_paragraph(p, pieces, size, spacing):
    p.clear()
    p.line_spacing = spacing
    p.space_before = Pt(0)
    p.space_after = Pt(0)
    for value, bold, color in pieces:
        r = p.add_run()
        r.text = value
        font_east_asia(r)
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color


def add_content(section_title, subsection, paragraph, lead, bullets, seconds, note, source):
    slide = base_slide(section_title)
    body = insert_copy(slide, reference_body)
    body.name = '正文：说明段、导语及箭头要点'
    body.height = Inches(5.77)
    tf = body.text_frame
    reference_paras = list(tf.paragraphs)
    models = [deepcopy(p._p) for p in (reference_paras[0], reference_paras[1], reference_paras[2], reference_paras[3])]
    for p in reference_paras[1:]:
        tf._txBody.remove(p._p)
    rows = [([(subsection, True, NAVY)], 0, 24, 1.28),
            ([(paragraph, False, BLACK)], 1, 20, 1.20),
            ([(lead, False, BLACK)], 2, 20, 1.20)]
    rows.extend(([(label, True, BLACK), (value, False, BLACK)], 3, 20, 1.20) for label, value in bullets)
    for i, (pieces, role, size, spacing) in enumerate(rows):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p._p.get_or_add_pPr().getparent().replace(p._p.get_or_add_pPr(), deepcopy(models[role].find(qn('a:pPr'))))
        set_model_paragraph(p, pieces, size, spacing)
        # Contiguous figure/value tokens should not break at the end of a line.
        for r in p.runs:
            import re
            r.text = re.sub(r'(?<=\d)[ \u00a0](?=(?:GB|ms|fps|m|s))', '', r.text)
        if i >= 3:
            p.space_before = Pt(2)
    add_note(slide, seconds, note, source)
    return slide


def add_evidence_table(section_title, subsection, paragraph, headers, rows, source, widths=None):
    slide = base_slide(section_title)
    add_box(slide, 0.18, 1.31, 12.93, 0.53, subsection, size=24, color=NAVY, bold=True)
    add_box(slide, 0.66, 1.93, 12.45, 0.84, paragraph, size=17.5, color=BLACK)
    n = len(rows) + 1
    cols = len(headers)
    h = min(4.0, 0.58 * n)
    width = Inches(12.27)
    table = slide.shapes.add_table(n, cols, Inches(0.53), Inches(2.78), width, Inches(h)).table
    fractions = widths or [1] * cols
    for col, fraction in zip(table.columns, fractions):
        col.width = int(width * fraction / sum(fractions))
    table.first_row = False
    table.horz_banding = False
    for i, values in enumerate([headers, *rows]):
        assert len(values) == cols, (subsection, values)
        for j, value in enumerate(values):
            cell = table.cell(i, j)
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = cell.margin_bottom = Inches(0.013)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if i == 0 else RGBColor(*( (238,242,248) if i % 2 else (248,249,252) ))
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if cols >= 6 or j == 0 else PP_ALIGN.LEFT
            set_model_paragraph(p, [(str(value), i == 0, RGBColor(255,255,255) if i == 0 else BLACK)],
                                14 if n >= 10 else 16, 1.04)
    add_box(slide, 0.55, 6.87, 11.4, 0.30, f'来源：{source}', size=12, color=GRAY)
    add_note(slide, 0, '答疑查阅。', source)
    return slide


def add_evidence_figures(section_title, subsection, paragraph, figures, source):
    slide = base_slide(section_title)
    add_box(slide, 0.18, 1.30, 12.93, 0.52, subsection, size=24, color=NAVY, bold=True)
    add_box(slide, 0.64, 1.91, 12.42, 0.73, paragraph, size=17.5)
    frame_w = 12.3 / len(figures)
    for i, (filename, caption) in enumerate(figures):
        file = CANDIDATE.parent / filename
        with Image.open(file) as im:
            ratio = im.width / im.height
        max_h = 3.60 if len(figures) > 1 else 3.95
        w = min(frame_w - 0.24, max_h * ratio)
        h = w / ratio
        x = 0.52 + frame_w * i + (frame_w - w) / 2
        slide.shapes.add_picture(str(file), Inches(x), Inches(2.63 + (max_h-h)/2), Inches(w), Inches(h))
        add_box(slide, 0.52 + frame_w*i, 6.35, frame_w, 0.44, caption, size=15, color=NAVY, align=PP_ALIGN.CENTER)
    add_box(slide, 0.55, 6.86, 11.4, 0.30, f'来源：{source}', size=12, color=GRAY)
    add_note(slide, 0, '答疑查阅。', source)
    return slide


assert len(prs.slides) == 3
cover = prs.slides[0]
cover_title = cover.shapes.title.text_frame.paragraphs[0]
cover_title.runs[0].text = '密集井网防碰与轨迹预测系统'
cover_title.runs[1].text = '阶段性汇报'
for sh in cover.shapes:
    if sh.name == '副标题 2':
        sh.text = '测试进展与阶段结果'
        for paragraph in sh.text_frame.paragraphs:
            for run in paragraph.runs:
                font_east_asia(run)
add_note(cover, 10, '各位领导，下面汇报密集井网防碰与井眼轨迹预测、规划方法的阶段性测试工作。')

agenda = prs.slides[1]
agenda_sections = [
    '一、密集井网防碰等级评价方法',
    '二、井眼轨迹预测方法',
    '三、井眼轨迹规划方法',
    '四、进一步计划',
]
for p, text in zip(agenda.shapes[-1].text_frame.paragraphs, agenda_sections):
    p.runs[0].text = text
set_page_number(agenda, 2)
add_note(agenda, 10,
         '按作业顺序先说明邻井风险如何识别，再讲如何预测钻头与前方姿态，接着用实例讲下一段怎么规划，最后交代实井和现场验证安排。')

# I. Dense-well anti-collision risk evaluation.
add_content(
    '一、密集井网防碰等级评价方法', '1. 测试目标与工作链路',
    '密集井网内，正钻井每增加一批测斜，井眼位置和邻井接近关系都可能变化。工程人员既要知道哪一口邻井、哪一段井眼最接近，也要判断这个间距考虑测量不确定性后是否仍然安全。为此，本阶段把轨迹计算、空间扫描、分级提示连成一条测试链，分别检查工程资料能否用于计算、距离能否复核，以及风险井段能否在图件和日报中定位。',
    '本阶段按以下环节开展模拟区块与解析算例验证：',
    [
        ('数据组织：', 'F、G用于50口和100口邻井规模测试，Q用于风险等级展示，X用于坐标归算及测斜版本对比；另解析XML、XLSX、TXT、DOCX四类工程资料。'),
        ('计算与评价：', '统一井口坐标、深度和方位基准，采用最小曲率法生成轨迹，再开展最近距离、法面、水平面扫描，并结合SF和中心距判级。'),
        ('测试方法：', '通过解析算例、测斜更新回放、风险边界、规模压力和成果一致性检查，分别核对计算、更新、告警和报表。'),
    ], 20,
    '先说明测试覆盖的工作链条。本轮数据包含F、G密集井网压力测试，Q风险等级展示，X区块坐标与版本对比，以及四种格式的原始工程资料。后续分别看资料处理、轨迹计算、空间扫描、风险判级和系统响应。',
    '测试报告第2.1.1至2.1.3节')

add_content(
    '一、密集井网防碰等级评价方法', '2. 工程资料接入、坐标归算与轨迹计算',
    '防碰计算首先依赖两口井的测斜资料处于一致的坐标和深度基准。测试先解析不同来源的测斜记录，检查单位、测深顺序及测量版本，再用轨迹计算结果支持后续空间扫描。',
    '本轮完成了资料处理与轨迹基础核验：',
    [
        ('多格式解析：', 'P-1至P-4分别覆盖WITSML日报、电子井斜表、标准测斜文本和井史文档，四份测斜记录均完整提取，比较字段一致。'),
        ('归算与版本：', 'X区块两井统一到CGCS2000后位置差均小于0.01 m；V-1以88点为首批资料，3个复测点替换旧值并追加62点，形成150点版本。'),
        ('最小曲率计算：', 'M-1、M-2共20口井、71,115个原始测点全部生成轨迹数据；单井原始点数为3,351至3,751点。'),
    ], 25,
    '这页讲计算前的工程数据处理。四类原始资料均提取了测斜记录；X区块测试两井基准统一后的位置差小于1厘米。版本回放中，88个首批点经过3点复测替换和62点追加后形成150点，再从受影响井段重算。20口井共71,115个点全部完成最小曲率轨迹计算。',
    '测试报告第2.1.2至2.1.4节、表2-1-2及资料解析与归算结果表')

add_content(
    '一、密集井网防碰等级评价方法', '3. 三类扫描的适用性验证',
    '最近距离扫描用于找空间上最接近的位置，法面扫描用于查看垂直于参考井局部走向的近接关系，水平面扫描用于查看同垂深位置的水平间距。三类扫描在倾斜井段的配对井深可以不同。测试按默认1.00 m步长，用解析几何确定各自对照值，再检查系统输出。',
    '解析算例覆盖平行轨迹、倾斜轨迹及退化段：',
    [
        ('平行直井：', '北向间隔30 m、东向间隔40 m，两井解析间距为50.00 m；三种扫描均得50.00 m，邻井配对测深均为50.00 m。'),
        ('60°倾斜参考井：', '最近距离与水平面扫描均为20.00 m，邻井配对测深50.00 m；法面扫描为40.00 m，配对测深15.36 m；各项距离差均为0.00 m。'),
        ('特殊几何：', '段内近接算例3.00 m、零长度段算例5.00 m，扫描结果均与解析值一致；局部法面投影复核值为10.00 m。'),
    ], 30,
    '三种扫描不能只拿数值互相比较。平行直井中三者都得到50米。参考井倾斜60度时，最近距离和水平面结果为20米，法面结果为40米，而且邻井配对测深不同。所有解析距离差为零；段内近接、零长度段和法面投影也分别完成了核验。',
    '测试报告第2.1.3至2.1.4节及扫描适用性算例表')

add_content(
    '一、密集井网防碰等级评价方法', '4. 密集井网扫描结果与不确定性影响',
    '解析算例核验后，从F、G、Q模拟区块分别选取一个典型井对，对比三类扫描的最小中心距与最小分离系数。前者反映两条轨迹的绝对间隔，后者还受测量不确定性影响；两项最小值的井段可能不同，须分别定位。',
    '报告中的典型井对结果如下：',
    [
        ('F区块代表井对：', '三类扫描最小中心距均为49.48 m；\n按最近距离、法面、水平面排序的最小SF为66.92、66.92、66.73。'),
        ('G区块代表井对：', '三种扫描最小中心距均为72.25 m；最近距离、法面、水平面最小SF为82.67、86.09、76.42。'),
        ('Q区块与误差边界：', '三种扫描中心距为20.12、20.13、20.13 m，SF均为0.49；边界倍数取1.0、1.5、2.0时，SF分别为0.49、0.33、0.25。'),
    ], 25,
    '这里看F、G、Q各一个代表井对。F井对三种扫描的最小中心距均为49.48米，G井对为72.25米；两组最小SF随扫描方式略有变化。Q区块风险展示中，中心距约20.1米、SF为0.49。把不确定性边界倍数从1提高至2，SF从0.49降至0.25，体现了误差边界对风险评价的影响。',
    '测试报告第2.1.3至2.1.4节及表2-1-21、2-1-22')

add_content(
    '一、密集井网防碰等级评价方法', '5. 双指标分级及边界算例结果',
    '风险分级先检查中心距，再按SF判级；中心距门槛识别绝对近接，SF用于结合测斜不确定性评价间隔。测试在四级边界及其相邻值上设置算例。',
    '边界规则与Q区块风险展示结果如下：',
    [
        ('分级规则：', '中心距≤5.00m直接判红；其余按SF判级：红≤1.00，橙为(1.00,1.50]，黄为(1.50,2.50]，蓝>2.50。'),
        ('边界复核：', 'SF=1.00/1.01/1.50/1.51/2.50/2.51分别判红/橙/橙/黄/黄/蓝；中心距5.00m判红，5.01m且SF=10判蓝，8项结果均一致。'),
        ('风险井段展示：', 'Q区块3,458个计算位置显示蓝、黄、橙、红四级；代表点SF依次3.00、2.00、1.25、0.75，对应中心距45.49、40.48、33.82、26.16 m。'),
    ], 25,
    '分级的判断顺序是先看中心距：不大于5米直接红色；超过5米后再按SF分红橙黄蓝。报告在六个SF阈值点及中心距5米边界两侧共做8个算例，计算结果全部一致。Q区块还在3,458个计算位置形成了四级风险展示。',
    '测试报告第2.1.3至2.1.4节、表2-1-7及风险边界算例表')

add_content(
    '一、密集井网防碰等级评价方法', '6. 50口与100口邻井扫描响应',
    '压力测试在Apple M5处理器、16 GiB内存环境下进行，F、G区块各按相同输入顺序执行三轮扫描。计时分别记录轨迹准备、三类扫描、全网刷新和单邻井扫描，便于区分常规规模与压力规模。',
    '扫描耗时和风险提示响应如下：',
    [
        ('F区块50口邻井：', '三轮准备耗时0.76/0.24/0.26 s，扫描耗时2.47/2.59/2.60 s，全网3.23/2.83/2.86 s；单邻井最大0.08/0.12/0.06 s。'),
        ('G区块100口邻井：', '三轮准备耗时1.44/0.49/0.47 s，扫描耗时6.77/5.51/5.66 s，全网8.22/6.00/6.13 s；单邻井最大0.16/0.07/0.08 s。'),
        ('响应要求：', 'F区块50口全网刷新均不超过5.00 s；F、G两组单邻井扫描均不超过1.00 s；风险等级跃变后1 s内出现弹窗，声音及记录追溯通过。'),
    ], 20,
    'F区块50口邻井三轮全网刷新均在5秒以内，满足本轮刷新要求。G区块100口邻井三轮全网扫描为6.00到8.22秒，作为压力规模结果单独记录；两组的单邻井扫描都小于1秒。风险等级变化后1秒内出现弹窗，声音和记录追溯也通过。',
    '测试报告第2.1.4节及表2-1-23、2-1-24')

add_content(
    '一、密集井网防碰等级评价方法', '7. 三维交互与成果一致性',
    '除数值计算外，测试还检查密集井网下的三维操作、二维三维联动、风险井段表达和报告输出。相关结果用于确认计算结果可以定位、浏览、保存并在成果表中复核。',
    '界面与成果核对结果如下：',
    [
        ('三维交互：', '100口邻井、单井不少于2,000点，连续操作30秒；3D旋转、水平旋转、缩放、平移分别为58.2、51.6、28.2、28.2 fps，均达到20 fps要求。'),
        ('视图与定位：', '二维投影随三维旋转同步更新，视图保存与恢复一致；最近距离20.12 m与扫描输出一致，风险井段着色和最小SF井深定位一致。'),
        ('成果文件：', 'Word与Excel抽样5行、20项数值差为0；分离系数曲线3,457点、水平投影303点、图形2幅，防碰日报下载后5个工作表均可读。'),
    ], 20,
    '100口邻井下四种三维操作都超过20帧每秒。二维投影与三维视图联动，保存恢复结果一致，最近距离和风险井深定位与扫描结果对应。Word、Excel抽样数值完全一致，曲线、投影、两幅图和五个工作表的日报均完成检查。',
    '测试报告第2.1.4节及表2-1-25至2-1-27')

# II. Bit attitude prediction.
add_content(
    '二、井眼轨迹预测方法', '1. 预测数据与盲测组织',
    '预测测试关注测斜站点与钻头之间存在距离时，系统能否根据当时已有工程资料估计钻头姿态，并给出前方一个步长的姿态预测。报告以已钻井轨迹组织模拟回放，近钻头与常规MWD两种测量条件分别统计。',
    '输入资料与回放范围如下：',
    [
        ('测试样本：', '由19口李字头井和3口煤岩气井轨迹模板形成22口测试模拟井，并另设20口真实封存井作缺少作业信息时的延拓评估。'),
        ('工程记录：', '22口模拟井包含近钻头测斜63,936条、MWD测斜2,867条、测量零长22条、已执行作业记录10,883条及作业计划42,128条。'),
        ('回放位置：', '每隔9 m冻结一次预测时点，计算钻头处和前方9 m姿态，并补充前方28 m趋势评价；评分时才读取对应参考姿态。'),
    ], 20,
    '预测测试使用22口模拟井，分别考察近钻头和常规MWD输入。22口井的记录包括六万余条近钻头测斜、两千余条MWD测斜，以及执行记录和计划。回放每推进9米冻结一次当时可用输入，先生成预测，再用后续参考姿态评分，覆盖钻头处、前方9米和28米。',
    '测试报告第2.2.1至2.2.2节、表2-2-1')

add_content(
    '二、井眼轨迹预测方法', '2. 机理—数据双驱动预测流程与输入控制',
    '预测方法面向作业人员提供的是钻头及前方井眼姿态估计。测试按工程信息形成预测输入，结合机理推进与数据修正得到姿态，再用后续测斜对结果评分；流程重点是输入时点、预测位置和误差评价口径。',
    '本轮对预测过程和输入边界进行了检查：',
    [
        ('姿态预测：', '以当前已到达测斜、测量零长、作业模式、工具面和已发布计划为输入，结合机理推进与数据修正，输出井斜角、方位角及前方一个预测步长结果。'),
        ('盲测边界：', '近钻头与MWD条件分别抽查20个预测时点，扰动时点之后的数据后预测结果变化为0；含未到达测站时自动剔除。'),
        ('数据与几何检查：', '乱序测站自动排序；重复测深、空井斜或不足3个已到达测站时拒绝预测。5个井深的零长推进与积分差约0.0002°以内，零长上限为30 m。'),
    ], 25,
    '这页说明预测流程而不展开算法细节。系统按预测时点读取已到达的测斜、零长、作业模式、工具面和已发布计划，结合机理推进与数据修正，输出钻头处和前方姿态。盲测中两种输入条件各抽查20次，改动未来记录没有改变预测；未到达测站会被剔除。重复测深等不合格输入按规则拒绝，五个井深的零长推进计算差约0.0002度。',
    '测试报告第2.2.2至2.2.3节、表2-2-2至2-2-4')

add_content(
    '二、井眼轨迹预测方法', '3. 近钻头测量条件下的姿态预测结果',
    '近钻头测量位置更接近钻头，本轮22口模拟井共形成6,890个预测样本。钻头处和前方9 m按井斜误差±0.5°、方位误差±2.0°联合计分；前方28 m按报告口径放宽到±1.0°和±3.0°，目标命中率为90%。',
    '报告统计的各位置结果为：',
    [
        ('钻头处：', '6,609/6,890个样本命中，联合命中率95.9%，95%区间94.3%–97.3%；较98%要求低2.1个百分点。'),
        ('前方9 m：', '6,447/6,890个样本命中，联合命中率93.6%，95%区间91.7%–95.1%；较98%要求低4.4个百分点。'),
        ('前方28 m：', '6,551/6,890个样本命中，联合命中率95.1%，95%区间94.1%–96.0%；超过该位置90%的要求。'),
    ], 25,
    '近钻头测量组有6,890个样本。钻头处命中率95.9%，前方9米93.6%，都未达到98%；前方28米为95.1%，达到90%的要求。每项同时给出合格样本数和95%区间，便于区分实测比例与统计区间。',
    '测试报告表2-2-6、表2-2-7')

add_content(
    '二、井眼轨迹预测方法', '4. 常规MWD条件下的姿态预测结果',
    '常规MWD测站与钻头距离较远，需由已测位置推算钻头及前方姿态。测试沿用近钻头组的22口模拟井，共形成6,832个样本，各位置按上一页列明的对应容差联合计分。',
    '常规MWD结果与对应技术指标如下：',
    [
        ('钻头处：', '5,874/6,832命中，联合命中率86.0%（95%区间83.2%–88.6%），低于98%要求。'),
        ('前方9 m：', '5,474/6,832命中，联合命中率80.1%（95%区间77.0%–83.0%），低于98%要求。'),
        ('前方28 m：', '6,139/6,832命中，联合命中率89.9%（95%区间87.6%–91.8%），比90%目标低0.1个百分点。'),
    ], 25,
    '常规MWD组共有6,832个样本。钻头处命中率86.0%，前方9米80.1%，均低于98%；前方28米89.9%，比90%要求低0.1个百分点。两种测量条件、三个评价位置共六项组合中，只有近钻头测量的前方28米达到相应指标。',
    '测试报告表2-2-6、表2-2-7')

add_content(
    '二、井眼轨迹预测方法', '5. 低井斜评分规则与误差构成',
    '报告以井斜和方位联合命中率评价常规样本；当参考井斜低于3°时，按测试规则只评价井斜角。这个规则会改变低井斜样本的合格判定，因此需要与不执行该规则的结果并列查看。',
    '统计规则及误差抽查结果如下：',
    [
        ('低井斜样本：', '钻头处、前方9 m、前方28 m参考井斜<3°的样本数为403、382、345；执行豁免后联合率95.9%、93.6%、95.1%，不执行时为92.8%、89.4%、91.1%。'),
        ('方位豁免影响：', '因低井斜方位豁免计为合格的样本分别为218、290、272；前方9 m的290个样本是执行该规则后新增的合格样本。'),
        ('前方9 m误差：', '近钻头组443个未联合命中样本中，415个井斜合格但方位超过±2.0°；报告未分别统计井斜、方位单项达标率，不能由联合率反推。'),
    ], 25,
    '低井斜样本按报告规则只评价井斜。三个位置低于3度的样本分别为403、382和345个；不执行豁免时命中率分别下降到92.8%、89.4%和91.1%。前方9米有443个未联合命中，其中415个仅方位超差。报告没有单列每个角度各自落在容差内的样本占比，需从逐样本误差重新统计。',
    '测试报告第2.2.3至2.2.4节、表2-2-8')

add_content(
    '二、井眼轨迹预测方法', '6. 作业信息完整度与真实封存井延拓结果',
    '预测结果会随预测时点可用的作业资料变化。报告对同一模拟井按不同缺失条件重新预测，并对缺少执行记录和计划的真实封存井做延拓测试；两类条件应分别解读。',
    '输入完整度和真实井结果如下：',
    [
        ('缺少输入的模拟回放：', '完整输入三位置为95.9%/93.6%/95.1%；缺作业计划为96.0%/81.5%/73.8%；作业记录和计划均无工具面为94.8%/89.9%/89.6%；缺执行记录及计划为95.0%/89.7%/89.3%。'),
        ('真实封存井：', '20口井，前方9 m统计3,579个预测时点；钻头处、前方9 m和28 m命中率依次为57.6%/46.5%/55.6%，9 m的95%区间40.2%–52.5%。'),
        ('同条件模拟井：', '19口模板模拟井，前方9 m统计5,806个预测时点；三个位置命中率为74.6%/61.2%/71.9%，9 m的95%区间57.6%–64.7%；输入缺失，不能作为完整实井作业预测结论。'),
    ], 30,
    '缺少计划会显著拉低前方预测命中，特别是前方9米从93.6%降到81.5%。真实封存井因为没有执行记录和计划，只能做延拓，20口井前方9米命中率46.5%；同条件19口模拟井为61.2%。两组都不是完整作业输入验证，后续需在真实作业中保留预测时点快照。',
    '测试报告第2.2.4节、表2-2-10至2-2-12')

add_content(
    '二、井眼轨迹预测方法', '7. 新井训练、盲测表现与单点计算时效',
    '报告还检查了模型新增井训练、留段盲测、影子评估与单点预测耗时。这些结果用于判断现有流程是否适合继续验证，并不替代井斜、方位的完整现场达标评估。',
    '模型扩展与计算测试的量化结果如下：',
    [
        ('新增井训练：', '父模型覆盖102口井、100,248个样本；新增3口后形成105口井、102,783个样本，单轮训练5.0 s，全流程约138 s；深部检验未见提升。'),
        ('新增井评估：', '父模型在新井845个样本上的三位置命中率为93.4%/87.3%/92.5%；172个影子样本中，父模型为91.3%/85.5%/90.1%，新模型为91.3%/84.9%/90.1%。'),
        ('单点时效：', '4核开发机两组测试最大耗时14.6 ms，低于100 ms指标；报告未在目标i5级CPU上实测，不能据此确认目标硬件时效。'),
    ], 25,
    '新增3口模拟井后，训练集变为105口井、102,783个样本，单轮训练5秒，含盲测和登记的全流程约138秒。新模型的影子评估没有显示相对父模型的提升。单点预测在4核开发机最大14.6毫秒，但目标i5级CPU尚未测试。',
    '测试报告第2.2.4至2.2.5节、表2-2-13至2-2-16')

# III. Trajectory planning.
add_content(
    '三、井眼轨迹规划方法', '1. 正钻过程中规划任务的触发与测试范围',
    '预测提示前方可能偏离设计，或防碰扫描发现原计划后续井段靠近邻井时，工程人员需要判断下一段还能否沿原方案钻进。自动规划保留已钻轨迹，以最新位置、井斜和方位为起点，在既定靶点与工程限制下重新安排未钻井段。测试按五种现场常见调整方向布置实例，检查系统能否给出可复核的施工方案。',
    '报告按典型触发情况组织了50项规划任务：',
    [
        ('触发条件：', '以最新实钻位置、井斜和方位为新起点；当邻井约束影响后续路径时，规划绕障路线并保留已钻轨迹。'),
        ('测试数据：', '用A至E及R六个模拟区块组织场景，区块共325口井；选取50口正钻井形成50项规划用例。'),
        ('工况覆盖：', '增斜、降斜、扭方位、稳斜微调和绕障各10例；报告未证明用例覆盖不少于2个实际密集井网区块。'),
    ], 20,
    '规划测试的对象是已钻井后续未钻部分。触发条件包括实钻状态偏离设计，以及前方空间受邻井约束需要绕障。50项用例来自A至E和R六个模拟区块，五种典型工况各10例。数据虽覆盖50口正钻井，但不能据此证明已完成实际区块或两个密集井网区块的工程验证。',
    '测试报告第2.3.1至2.3.2节、表2-3-1至2-3-6')

add_content(
    '三、井眼轨迹规划方法', '2. 从规划输入到分段施工建议的完整流程',
    '从工程操作看，先确定本井从哪里续钻、最后要到哪里、哪些邻井和井眼变化率不能突破；再构造一条可接续的初步路线，在允许范围内调整分段参数。候选路线生成后，逐项核对中靶、井眼变化以及邻井安全，决定是否形成施工建议。',
    '规划过程依次完成以下工作：',
    [
        ('轨迹参数化：', '采用最小曲率轨迹表达后续井段，将当前井眼位置和方向接续到目标方向，并保留分段长度、井斜和方位等参数。'),
        ('可行初值构造：', '依据起点、靶点、邻井和狗腿度、造斜率等工程边界，先形成可接续的候选路线；无可行初值时保留失败原因。'),
        ('约束求解与复核：', '通过非线性规划调整分段参数，再独立检查终点误差、工程限制、SF及中心距；通过后输出分段轨迹和工具面、滑动/复合建议。'),
    ], 20,
    '规划流程先将后续轨迹按最小曲率段组织，再构造满足起点和约束边界的可行初值，之后通过非线性规划调整分段参数。最终结果还要独立复核到靶精度、工程约束和邻井防碰，合格后输出段长、井斜、方位和作业建议。这里汇报工程过程，不展开求解器细节。',
    '测试报告第2.3.2至2.3.4节、技术要求第3部分')

add_content(
    '三、井眼轨迹规划方法', '3. 五类规划场景的成功率与中靶结果',
    '一次规划成功以形成满足约束的可行方案为准；候选轨迹返回和终点到靶分别记录。报告对每类场景统计可行数，并对全部50例统一检查终点与设计靶点距离。',
    '五类场景和中靶结果如下：',
    [
        ('候选轨迹：', '50/50项任务均返回候选；增斜10/10、降斜9/10、扭方位10/10、稳斜微调10/10、绕障10/10形成可行方案。'),
        ('一次规划成功率：', '49/50形成可行方案，成功率98.00%，达到95.00%要求；唯一未形成可行方案的是G-17。'),
        ('中靶精度：', '50/50例终点距靶误差≤0.50m；到靶结果还需通过工程与防碰约束复核。'),
    ], 25,
    '五类场景各10例，50例都返回候选轨迹，其中49例形成可行方案，一次成功率98%，达到95%的要求。50例终点到靶误差均不超过0.5米。G-17虽然到靶，但后续还需通过井眼变化率和防碰检查，因此单独列为不可行。',
    '测试报告第2.3.4节、规划场景汇总表')

add_content(
    '三、井眼轨迹规划方法', '4. 可行方案的工程约束与成果复核',
    '规划结果需同时满足中靶、井眼工程限制和邻井安全要求。报告将已形成可行解的49例逐项复核，对无邻井用例标注防碰不适用，并检查分段结果及作业建议是否完整。',
    '完整复核覆盖以下结果：',
    [
        ('工程复核：', '49个可行方案均通过工程约束及最终完整核验，狗腿度、井斜变化率等按各井设定限值检查。'),
        ('防碰复核：', '46个配置邻井的可行方案全部满足SF>1.50、中心距>5.00 m；另外3例无邻井输入，防碰项不适用；绕障10/10通过。'),
        ('成果字段：', '50例均有轨迹几何字段；49个可行方案均形成有效滑动/复合配比建议。G-17未通过约束，不形成可行方案。'),
    ], 25,
    '49个可行方案都通过工程限制和最终完整复核。46个有邻井的可行方案全部满足SF和中心距要求，另外3例没有邻井输入。五类场景中的绕障10例全部通过。轨迹字段完整，作业配比建议对49个可行方案齐全。',
    '测试报告第2.3.4节及规划约束核验结果表')

add_content(
    '三、井眼轨迹规划方法', '5. G-17案例：到靶结果未通过防碰与工程限制',
    'G-17为D井组降斜用例，规划起点测深1,289.11米，输入邻井57口。该例说明规划结果需通过全部安全与工程检查，终点到靶并不代表已形成可行方案。',
    'G-17的检查结果为：',
    [
        ('中靶：', '候选终点距靶0.00 m，满足≤0.50 m标准。'),
        ('检查：', 'SF=0.58（要求>1.50），中心距0.00米（要求>5.00米）；井斜变化率7.95°/30米，超过7.00°/30米限值。'),
        ('可行性判定：', '未构造出可行初值，最终核验未完成，计为规划不成功；全过程耗时另在时效页统计。'),
    ], 20,
    'G-17起点测深1,289.11米，输入邻井57口。终点误差为零，但SF只有0.58、中心距为零，井斜变化率7.95度每30米超过该例7度限值。由于邻井关系无法满足，未构造出可行初值，最终核验未完成，因此不能计为成功。下面将可行与不可行用例分开核对时效。',
    '测试报告第2.3.4节、G-17逐例结果及汇总表')

add_content(
    '三、井眼轨迹规划方法', '6. 单次规划时效：优化阶段与全过程分别统计',
    '规划时效分为优化阶段与全过程两种口径。全过程还包括输入准备、初始路线构造、最终约束及防碰复核和结果整理，需同时查看才能判断能否及时交付现场。',
    '报告统计的时效结果如下：',
    [
        ('优化阶段：', '49/49个可行方案均在10秒内完成，平均0.31秒，最长4.33秒。'),
        ('全过程：', '47/49个可行方案在10秒内完成（95.92%），平均5.17秒；G-37为11.50秒，G-43为19.66秒。'),
        ('不可行方案：', 'G-17全程14.01秒，单独统计为0/1在10秒内；优化阶段无记录，不计入49个可行方案的优化统计。'),
    ], 25,
    '优化阶段49个可行方案全部在10秒内，平均0.31秒，最大4.33秒。全过程达标数是47/49，平均5.17秒；G-37为11.50秒，G-43为19.66秒。不可行例G-17另计，全程14.01秒，但没有优化阶段记录。全过程和优化阶段不能混为一个时效结论。',
    '测试报告第2.3.3至2.3.4节、表2-3-9及单例计时结果')

add_content(
    '三、井眼轨迹规划方法', '7. G-43绕障实例：约束通过，全过程耗时19.66 s',
    'G-43属于R井组绕障B场景，规划起点测深1,838.21米，指定一口邻井作为障碍。该例同时检查中靶、安全间距和全过程10秒时效。',
    '工程结果与时间分项如下：',
    [
        ('中靶与安全：', '终点误差0.00 m；最小SF=1.66>1.50，中心距28.25 m>5.00 m。'),
        ('工程约束：', '最大狗腿度5.19°/30米，低于该例10.00°/30米限值；完整复核通过，计为可行方案。'),
        ('全过程耗时：', '全过程19.66秒，其中初始路线构造18.14秒、优化0.94秒；其余为准备、复核和整理，主要耗时在初始构造。'),
    ], 30,
    'G-43是绕障B场景，起点测深1,838.21米，指定一口障碍邻井。终点到靶误差为零，SF为1.66，中心距28.25米，最大狗腿度5.19度每30米，低于本例限值，最终复核通过。全程19.66秒，初始路线构造18.14秒、优化0.94秒；其他准备、复核和整理环节也计入总时间，因此分项时间不需要简单相加等于全过程。',
    '测试报告第2.3.3至2.3.4节、G-43逐例结果表')

# IV. Further plan.
add_content(
    '四、进一步计划', '1. 阶段结果与技术要求对照',
    '当前测试已形成防碰、预测和规划三类方法的模拟数据结果与典型用例证据。技术要求还包含实际区块覆盖、完整实井输入、目标设备和密集井网工程实例，需要将已验证范围与待验证范围分开说明。',
    '当前证据边界集中在三项：',
    [
        ('防碰：', 'F、G、Q、X均为模拟区块，50/100口邻井规模测试已完成；不少于5个实际区块、其中至少2个密集区块的要求尚无实井证据。'),
        ('预测：', '模拟回放覆盖22口井，精度多数低于目标；实井封存测试缺少作业记录和计划，单角命中率未统计，目标i5级CPU未测。'),
        ('规划：', '50项用例完成五类场景测试，但均为模拟数据；实际工程井不少于20口、密集井网区块不少于2个尚未得到证明，全过程仍有G-37、G-43超时。'),
    ], 30,
    '阶段证据说明了三类方法在模拟测试中的表现，也给出了需要补齐的验收边界。防碰的50口和100口邻井规模已测，但区块均为模拟数据。预测有真实封存井延拓结果，却缺少作业记录和计划，不能代表完整实井输入。规划有50项模拟用例，还需证明真实工程井数量和密集井网区块覆盖。',
    '测试报告第3章与项目技术要求第2、3部分')

add_content(
    '四、进一步计划', '3. 实井验证的样本组织与评价口径',
    '统一坐标、测斜版本与作业时序，再按工程井及预测时点留存输入、结果和复核记录。',
    '现场验证按技术要求组织：',
    [
        ('区块防碰：', '选取不少于5个实际区块，其中密集井网区块不少于2个；至少评价50口邻井，并单列区块与井组覆盖清单。'),
        ('预测回放：', '历史测试集不少于20口井、总测点不少于1万，其中至少覆盖2个密集井网区块；按时间切分预测输入与后续参考值。'),
        ('连续预测：', '现场连续滚动统计30天；统计井斜误差±0.5°、方位误差±2.0°以内的单角及联合占比，按≥98%考核。'),
        ('规划实例：', '规划实例不少于20口真实井、至少2个密集区块，覆盖五类场景；逐井核验终点误差≤0.50 m、一次成功率≥95%、全过程≤10 s。'),
    ], 15,
    '本页明确现场验收样本的范围和记录方式。按实际区块登记防碰邻井覆盖；历史预测集按时间隔离训练段和测试段，并连续留存30天现场预测；规划逐井复核五类场景和三项指标。本轮报告尚未提供实区块覆盖及连续现场证据。',
    '技术要求第2.2、2.3、3.1节及测试报告第3章')

add_content(
    '四、进一步计划', '4. 目标设备与商业软件对标',
    '本轮轨迹及防碰计算和三维帧率主要来自Apple M系列开发环境，预测单点结果来自4核开发机。技术附件还规定i5级设备、16 GB内存和商业软件对标条件，需在统一输入和参数下复测。',
    '补齐目标设备与基准软件验证：',
    [
        ('目标设备：', '在i5级CPU、16 GB内存办公机上测试预测单点≤0.1 s，以及100口邻井三维操作连续30 s、帧率≥20 fps。'),
        ('商业软件：', '选择不少于3组典型井对，以相同插值方法比较轨迹计算和最近距离扫描；保留软件版本、输入参数及差值。'),
    ], 15,
    '本轮的计算机与技术附件规定的目标设备不同，因此要在i5级、16 GB办公机上复测预测时效和三维帧率。商业软件对标选择不少于三组典型井对，使用同一插值方法，保存输入、版本和偏差。',
    '技术要求第2.1、2.2及3.4节、测试报告第1.3节')

add_content(
    '四、进一步计划', '5. 接口稳定性与规划异常处置',
    '除单次计算结果外，现场应用还依赖持续数据接入、故障恢复和异常方案提示。本轮报告没有连续运行和接口压力数据，需要按技术附件开展链路及软件整体测试，并记录过程中的资源变化和失败原因。',
    '系统级验收补测包括：',
    [
        ('连续运行：', '接口链路与软件整体分别连续运行≥72 h，无崩溃或功能失效，内存增长≤5%/24 h。'),
        ('接口链路：', '在隔离办公网覆盖WITS、WITSML 1.4.1/2.0、CSV/Excel及数据库接入；核对完整率≥99.5%、解析成功率≥99.9%、数据到计算≤2 s（P95≤5 s）及断线重连≤10 s。'),
        ('无可行解：', '说明导致规划失败的工程或防碰约束，并给出最接近可行的备选轨迹供工程复核。'),
    ], 15,
    '接口链路和软件整体都要分别连续运行至少72小时，核对崩溃、功能失效及内存变化。接口测试覆盖技术附件规定的多种协议和文件接入，并记录数据完整率、解析成功率、触发时延和断线重连。规划无可行解时，要把失败约束讲清楚并提供最近可行备选方案。当前测试报告没有这些系统级验收结果。',
    '技术要求第2.1至2.3及3.4节')

add_evidence_figures(
    '一、密集井网防碰等级评价方法', '备查｜Q区块风险井段分布',
    '沿井深展示分离系数与红、橙、黄风险边界。曲线用于定位风险等级变化位置，实际级别仍按中心距门槛和分离系数双指标判定。',
    [('图2-1-20-0.png', '报告图2-1-20：分离系数曲线及四级风险边界')],
    '用户提供的测试报告第2.1.4节、图2-1-20')

add_evidence_figures(
    '二、井眼轨迹预测方法', '备查｜近钻头条件下的两角误差分布',
    '直方图展示22口模拟井前方9 m预测时点的井斜与方位误差分布，橙色虚线为±0.5°和±2.0°控制界限。该图辅助解释联合命中率，不替代单角统计。',
    [('图2-2-1-0.png', '报告图2-2-1：前方9 m井斜角与方位角预测误差')],
    '用户提供的测试报告第2.2.4节、图2-2-1')

add_evidence_figures(
    '三、井眼轨迹规划方法', '备查｜五类规划场景与绕障方案工程记录',
    '五类典型轨迹说明规划调整方向；G-43记录展示到靶、安全间距、工程约束、优化时间和全过程时间，便于工程复核。',
    [('图2-3-2-0.png', '报告图2-3-2：五类典型规划轨迹'), ('report-g43-0.png', 'G-43：终点0.00 m，SF 1.66，中心距28.25 m，全程19.66 s')],
    '用户提供的测试报告第2.3.2至2.3.4节、图2-3-2及G-43计算结果')

from collision_prediction_evidence import add_collision_prediction_evidence
from planning_evidence import add_planning_evidence
add_collision_prediction_evidence(add_content, add_evidence_table)
add_planning_evidence(add_content, add_evidence_table)

# Verify requested structure and total speaking time.
expected_slides = 43
if len(prs.slides) != expected_slides:
    raise AssertionError(f'Expected {expected_slides} slides, got {len(prs.slides)}')
seconds = []
for i, slide in enumerate(prs.slides, 1):
    note_text = slide.notes_slide.notes_text_frame.text
    import re
    match = re.search(r'建议用时(\d+)秒', note_text)
    if not match:
        raise AssertionError(f'Missing timing on slide {i}')
    seconds.append(int(match.group(1)))
if sum(seconds) != 600:
    raise AssertionError(f'Expected exactly 600 seconds, got {sum(seconds)}')
if any(v != 0 for v in seconds[27:]):
    raise AssertionError('Evidence appendix pages must not add to the 10-minute talk')

prs.save(str(CANDIDATE))
print(f'Saved {CANDIDATE}')
print(f'Slides={len(prs.slides)}; mainTalk=600 seconds; appendix={len(prs.slides)-27} slides')
for i, slide in enumerate(prs.slides, 1):
    print(f'{i:02d}: {next((sh.text.splitlines()[0] for sh in slide.shapes if sh.has_text_frame and sh.text.strip()), "")}')
