from app.adapters.well_history_equipment import equipment_tables

def test_motor_history_preserves_original_cells_and_separates_diameter_from_bend():
    data=equipment_tables({'blocks':[{'type':'TABLE','locator':'table:1','rows':[
        ['使用井段m','类型','规格','型号','厂家','出厂编号','使用时间','','机械钻速','下入轴向间隙','起出轴向间隙','损坏情况'],
        ['','','','','','','纯钻时间h','划眼时间h','','','',''],
        ['0-300','螺杆','1.25','185','江钻','X1','20','1','15','.2','.3','无']]}]})
    row=data['motors'][0]
    assert row['outer_diameter_mm']==185 and row['bend_angle_deg']==1.25
    assert row['source_model']=='185' and row['source_specification']=='1.25'
    assert 'model' not in row and row['from_md']==0 and row['to_md']==300

def test_blank_cells_are_unknown_and_templates_do_not_create_equipment():
    block={'type':'TABLE','rows':[['标准井深(m)','垂直井深(m)','迟到井深(m)','钻时','钻压','转盘转速','立管压力','总泵速','泵冲','排量','扭矩','钻头直径','大钩负荷','机械钻速','岩性'],['100','99','98','9','','45','14','100','100','22','','165','1140','6.7','泥岩']]}
    result=equipment_tables({'blocks':[block]})['drilling_time'][0]
    assert 'wob' not in result and 'torque' not in result and result['md']==100
    assert equipment_tables({'blocks':[{**block,'template':True}]})=={}


def test_standard_specification_remains_diameter_and_full_designation_is_retained():
    data=equipment_tables({'blocks':[{'type':'TABLE','rows':[
        ['使用井段m','类型','规格','型号','厂家','出厂编号','使用时间','','机械钻速','下入轴向间隙','起出轴向间隙','损坏情况'],
        ['','','','','','','纯钻时间h','划眼时间h','','','',''],
        ['0-300','螺杆','185','5LZ185×7.0-4','','','','','','','','']]}]})
    row=data['motors'][0]
    assert row['outer_diameter_mm']==185
    assert row['model']=='5LZ185×7.0-4'
    assert 'bend_angle_deg' not in row

def test_daily_mud_performance_table_is_parsed_with_rheometer_and_fluid_loss_fields():
    rows=[
        ['取样日期','取样井深m','取样地点','层位','出口温度','密度g/cm3','漏斗粘度s','含砂量%','PH值','3转','6转','100转','200转','300转','600转','失水ml','泥饼mm'],
        ['2025-05-10','800.00','振动筛','罗汉洞','','1.02','30','0.30','10','','','','','0.00','0.00','10.00','0.20'],
    ]
    data=equipment_tables({'blocks':[{'type':'TABLE','locator':'table:mud','rows':rows}]})
    assert len(data['mud_performance'])==1
    row=data['mud_performance'][0]
    assert row['sample_md']==800 and row['mud_density']==1.02 and row['rheology_300rpm']==0
    assert row['fluid_loss_ml']==10 and row['filter_cake_mm']==0.2

def test_drilling_log_table_maps_work_mode_to_only_two_modes():
    rows=[
        ['日期','井深m','日进尺m','钻头规范(尺寸×型号)','钻压kN','转速r/min','排量l/s','泵压MPa','密度g/cm3','粘度s','失水ml','测斜点井深(m)','方位角(°)','井斜角(°)','值班干部','本日主要工作'],
        ['10','800','800','241.30×JH502','60','55','36','10','1.02','30','10','763.10','170.80','0.40','张维军','一开准备，复合钻进'],
        ['11','1230','430','241.30×JH502','60','0','36','10','1.04','36','10','839.80','259.30','1.00','张维军','滑动钻进'],
    ]
    data=equipment_tables({'blocks':[{'type':'TABLE','locator':'table:log','rows':rows}]})
    assert [r['drilling_mode'] for r in data['drilling_logs']]==['COMPOSITE','SLIDING']
    assert data['drilling_logs'][1]['rpm']==0 and data['drilling_logs'][1]['hole_depth_md']==1230
    assert data['drilling_logs'][0]['funnel_viscosity_s']==30
    assert 'viscosity' not in data['drilling_logs'][0]

def test_mud_headers_with_line_breaks_and_numeric_zero_are_retained():
    rows=[['取样\n日期','取样 井深m','密度g/cm3','漏斗\n黏度s','PH值','3 转','300转','600转','含砂量%'],
          ['2026-12-06',0,1.05,30,8,0,20,40,0]]
    row=equipment_tables({'blocks':[{'type':'TABLE','rows':rows}]})['mud_performance'][0]
    assert row['sample_md']==0 and row['rheology_3rpm']==0 and row['sand_content_pct']==0

def test_drilling_mode_does_not_assign_a_single_mode_to_mixed_work():
    rows=[['日期','井深','日进尺','钻压','转速r/min','本日主要工作'],
          ['1',100,20,50,60,'钻井'],['2',120,20,50,60,'滑动钻进后复合钻进'],
          ['3',120,0,0,0,'起下钻']]
    logs=equipment_tables({'blocks':[{'type':'TABLE','rows':rows}]})['drilling_logs']
    assert logs[0]['drilling_mode']=='COMPOSITE'
    assert 'drilling_mode' not in logs[1] and 'drilling_mode' not in logs[2]
    assert logs[2]['daily_footage_m']==0 and logs[2]['wob']==0

def test_shift_report_uses_flow_not_pump_liner_and_preserves_pressure_observations():
    rows=[['时间','','井深','','工作内容','钻井参数','','排量','','泵压'],
          ['自','至','自','至','','钻压','转速','缸径','排量L/s','泵压MPa'],
          ['7:00','9:00',0,100,'钻进',50,'45+LZ',170,55,'8/8'],
          ['9:00','10:00',100,110,'滑动钻进',50,'L',170,50,'8-10']]
    result=equipment_tables({'blocks':[{'type':'TEXT','text':'井号 XX 2023年 7月 27日 白班'},{'type':'TABLE','locator':'shift:1','rows':rows}]})['drilling_logs']
    assert result[0]['date']=='2023-07-27'
    assert result[0]['flow_rate']==55 and result[0]['rpm']==45 and result[0]['standpipe_pressure']==8
    assert result[0]['from_md']==0 and result[0]['to_md']==100
    assert result[1]['rpm']==0 and result[1]['drilling_mode']=='SLIDING'
    assert 'standpipe_pressure' not in result[1] and result[1]['source_values']['standpipe_pressure']=='8-10'


def test_mud_rheology_subtable_joins_only_on_explicit_sample_time():
    rows=[['时间','井深','密度','漏斗粘度'],['7:00',100,1.1,40],['19:00',120,1.2,45],
          ['时间','旋转粘度计读数','','','','含砂量'],['','φ600','φ300','φ3','φ6',''],
          ['7:00',60,30,3,6,.1],['19:00',80,40,4,8,.2]]
    result=equipment_tables({'blocks':[{'type':'TABLE','locator':'mud','rows':rows}]})['mud_performance']
    assert len(result)==2
    assert result[0]['sample_md']==100 and result[0]['rheology_600rpm']==60
    assert result[0]['rheology_300rpm']==30 and result[0]['rheology_3rpm']==3
    assert result[1]['sample_md']==120 and result[1]['sand_content_pct']==.2


def test_completion_card_and_bit_card_keep_explicit_ranges_and_duration_units():
    tables=[{'type':'TABLE','locator':'bha','rows':[['序号','钻具结构','起始井深','结束井深','用途'],[1,'Φ172LZ(1.5°)*5.4+Φ165NDC*6.0',0,100,'钻进']]},
            {'type':'TABLE','locator':'bit','rows':[['钻头使用记录卡片'],['厂家','','','','钻头编号','尺寸','型号'],['厂','','','','001',241.3,'HS141'],['下井次数','','','','','本次使用井段','','进尺','钻遇地层'],[1,'','','','','0-100','',100,'延安组'],['纯钻时间','起下钻时间','扩划眼时间','机械钻速'],['24:00',.125,'/',4.16]]}]
    result=equipment_tables({'blocks':tables})
    assert result['bha_runs'][0]['components'][0]['length_m']==5.4
    assert result['motors'][0]['bend_angle_deg']==1.5
    assert result['bits'][0]['from_md']==0 and result['bits'][0]['to_md']==100
    assert result['bits'][0]['drilling_hours']==24 and result['bits'][0]['trip_hours']==3


def test_design_geology_is_labeled_and_does_not_fabricate_actual_depth():
    rows=[['地层','','','','设计地层m',''],['系','统','组','段','底界井深','厚度'],['第四系','','','',49,39.7]]
    row=equipment_tables({'blocks':[{'type':'TABLE','rows':rows}]})['formations'][0]
    assert row['data_role']=='DESIGN' and row['design_base_md']==49
    assert 'base_md' not in row

def test_report_work_mentioning_casing_does_not_remove_the_table_or_its_provenance():
    from app.adapters.document_structure import table_block
    block=table_block('shift:1','钻井班报',[['日期','井深','日进尺','钻压','转速','本日主要工作'],['','m','m','kN','r/min',''],['2026-12-07',100,20,50,60,'钻进完成后下套管']])
    assert block['semantic_type']!='CASING'
    assert equipment_tables({'blocks':[block]})['drilling_logs'][0]['hole_depth_md']==100


def test_separate_parenthesized_rate_units_are_read_before_station_values():
    from app.adapters.source_documents import extract_tables
    tables=extract_tables([['测深','井斜','方位','狗腿度'],['(m)','(°)','(°)','(°/30m)'],[0,0,0,0],[30,3,0,3]],'survey')
    assert not tables[0].reference.get('unit_issues')
    assert tables[0].rows[-1]['dogleg']==3


def test_spaced_report_dates_and_partial_samples_keep_their_own_day():
    blocks=[]
    for day in (27,28):
        blocks.extend([{'type':'TEXT','text':f'2023  年 7 月 {day} 日'},
                       {'type':'TABLE','locator':str(day),'rows':[['时间','井深','密度','漏斗粘度'],['7:00',506,'','']]}])
    rows=equipment_tables({'blocks':blocks})['mud_performance']
    assert [r['sample_date'] for r in rows]==['2023-07-27','2023-07-28']
    assert all(r['sample_md']==506 and 'mud_density' not in r for r in rows)


def test_daily_summary_is_a_log_not_a_mud_sample_or_casing_table():
    from app.adapters.document_structure import table_block
    rows=[['日期','井深','日进尺','技术措施','','','','钻井液性能','','生产时间'],
          ['','','','钻压','转速','排量','泵压','密度','漏斗粘度','下套管'],
          ['2023/8/1',506,0,100,'60+LZ',48,14,1.02,32,24]]
    block=table_block('daily','每日施工汇总',rows)
    assert block['semantic_type']!='CASING'
    result=equipment_tables({'blocks':[block]})
    assert 'mud_performance' not in result
    assert result['drilling_logs'][0]['hole_depth_md']==506
    assert result['drilling_logs'][0]['rpm']==60


def test_bha_l1_is_not_a_depth_and_range_bend_is_not_a_single_angle():
    block={'type':'TABLE','locator':'bha','rows':[
        ['序号','钻具结构','L1(m)','L2(m)','用途'],
        [1,'Φ197mmLZ(1.0～1.25°)*7.68m+Φ165mmNDC*8.89m',8.63,'','一开'],
        ['','L1     L2     L3','','',''],['','井漏处理说明','','','']]}
    result=equipment_tables({'blocks':[block]})
    assert len(result['bha_runs'])==1 and len(result['motors'])==1
    assert result['bha_runs'][0]['l1_m']==8.63
    assert 'from_md' not in result['bha_runs'][0]
    assert result['motors'][0]['total_length_m']==7.68
    assert 'bend_angle_deg' not in result['motors'][0]
    assert result['motors'][0]['source_values']['bend_angle_deg']=='1.0～1.25°'


def test_design_tvd_geology_keeps_page_continuation_without_inventing_md():
    blocks=[{'type':'TABLE','locator':'page:7','rows':[
        ['层位','','','','设计分层(m)','','邻井','岩性简述',''],
        ['系','统','组','段','垂深','垂厚','','',''],
        ['第四系','','','',150,142,'150','粘土','防塌']]},
        {'type':'TABLE','locator':'page:8','rows':[
        ['','','','','','','','及砾石层',''],
        ['白垩系','','宜君组','',960,810,'960','泥岩','']]}]
    rows=equipment_tables({'blocks':blocks})['formations']
    assert len(rows)==2 and rows[0]['lithology']=='粘土\n及砾石层'
    assert all(r['data_role']=='DESIGN' and 'base_md' not in r and 'design_base_md' not in r for r in rows)
    assert rows[1]['design_base_tvd']==960


def test_log_embedded_survey_attitude_never_uses_daily_hole_depth_as_survey_md():
    from app.adapters.source_documents import extract_tables
    rows=[['日期','井深','日进尺','钻压','转速','本日主要工作','测斜点井深','井斜角','方位角'],
          ['2025-07-27',1000,100,50,60,'钻进',950,10,20]]
    assert not extract_tables(rows,'daily')


def test_side_by_side_surveys_keep_both_groups_and_original_columns():
    from app.adapters.source_documents import extract_tables
    from app.adapters.engineering_tables import engineering_tables
    rows=[['井深(m)','井斜(°)','方位(°)','水平位移(m)','井深(m)','井斜(°)','方位(°)','水平位移(m)'],
          [0,0,0,0,100,10,20,5],[50,5,10,1,150,15,30,10]]
    tables=extract_tables(rows,'survey')
    assert len(tables)==2
    assert tables[1].mapping['md']==4 and tables[1].rows[0]['source_row']==2
    assert len(tables[1].rows[0]['raw_cells'])==8
    result=engineering_tables({'blocks':[{'type':'TABLE','semantic_type':'SURVEY_STATIONS','locator':'survey','rows':rows}]},'',{})
    assert [r['md'] for r in result['survey']]==[0,50,100,150]


def test_populated_unmapped_engineering_table_requires_review_and_blank_template_does_not():
    from app.adapters.well_history_equipment import equipment_coverage
    table={'type':'TABLE','locator':'unknown-bha','rows':[['钻具组合','规格','长度'],['钻铤',165,8]]}
    audit=equipment_coverage({'blocks':[table]}, {})
    assert audit[0]['group']=='bha_runs' and audit[0]['status']=='REVIEW_REQUIRED'
    table['rows'][1]=['','','']
    assert equipment_coverage({'blocks':[table]}, {})[0]['status']=='EMPTY'


def test_shift_without_depth_is_still_a_log_and_daily_bha_keeps_observation_identity():
    doc={'blocks':[{'type':'TEXT','text':'2023 年 9 月 8 日'},
        {'type':'TABLE','locator':'log','rows':[
            ['时间','','井深','','工作内容','钻压','转速'],['自','至','自','至','','',''],
            ['20:00','3:00','','','划眼','','']]},
        {'type':'TABLE','locator':'summary','rows':[
            ['钻具组合','','','','钻井液性能','时效分析'],
            ['名称','规范','数量','长度(m)','',''],
            ['PDC',215.9,1,.25,'',''],['螺杆',172,1,7.6,'','']]}]}
    result=equipment_tables(doc)
    assert result['drilling_logs'][0]['date']=='2023-09-08'
    assert result['drilling_logs'][0]['work_summary']=='划眼'
    assert result['bha_runs'][0]['observation_date']=='2023-09-08'
    assert 'from_md' not in result['bha_runs'][0]
    assert result['motors'][0]['outer_diameter_mm']==172


def test_original_density_pressure_unit_typo_is_quarantined_instead_of_silently_relabelled():
    rows=[['时间','','井深','','工作内容','钻压','转速','密度(MPa)'],
          ['自','至','自','至','','','',''],['7:00','8:00',100,110,'钻进',50,60,1.42]]
    record=equipment_tables({'blocks':[{'type':'TABLE','locator':'log','rows':rows}]})['drilling_logs'][0]
    assert 'mud_density' not in record
    assert record['source_values']['mud_density']=='1.42 [MPa]'
    assert record['_unit_issues'][0]=={'field':'mud_density','unit':'MPa'}


def test_design_mud_ranges_are_preserved_without_fabricating_actual_samples():
    block={'type':'TABLE','locator':'design','title':'钻井液设计表','rows':[
        ['一开钻井液设计'],['井段','','第四系-安定','','','钻井液体系','聚合物'],
        ['钻井液性能','密度(g/cm3)','漏斗黏度(s)','API滤失量(mL)'],['','1.0-1.03','30-60','≤8']]}
    record=equipment_tables({'blocks':[block]})['mud_performance'][0]
    assert record['data_role']=='DESIGN'
    assert record['source_values']['mud_density']=='1.0-1.03'
    assert record['source_values']['fluid_loss_ml']=='≤8'
    assert 'mud_density' not in record and 'sample_md' not in record


def test_undeclared_drilling_time_unit_keeps_raw_value_without_assigning_min_per_metre():
    block={'type':'TABLE','locator':'time','rows':[
        ['标准井深(m)','垂直井深(m)','迟到井深(m)','钻时','钻压','转盘转速','立管压力','总泵速','泵冲','排量','扭矩','钻头直径','大钩负荷','机械钻速','岩性'],
        [3250,3201,3240,9,60,45,17,100,90,20,120,165,500,35,'砂岩']]}
    row=equipment_tables({'blocks':[block]})['drilling_time'][0]
    assert 'drilling_time' not in row and row['source_values']['drilling_time']=='9'
    assert row['_unit_issues']==[{'field':'drilling_time','unit':'未声明'}]


def test_ocr_design_flow_unit_digit_does_not_hide_flow_column_or_mix_rheology_speeds():
    block={'type':'TABLE','locator':'ocr','title':'钻井液参数 工程参数','rows':[
        ['钻井液参数','','工程参数'],
        ['井段','密度（g/cml）','排量（1/s）','3转','300转'],
        ['表层','1.0-1.05','30-35',3,30]]}
    row=equipment_tables({'blocks':[block]})['mud_performance'][0]
    assert row['source_values']['flow_rate']=='30-35'
    from app.adapters.well_history_equipment import _index
    assert _index(['Ø300','Ø3'],('Ø3',))==1


def test_same_page_ocr_subject_identity_preserves_wellhead_not_target_coordinates():
    from app.adapters.engineering_forms import subject_basic_form
    blocks=[{'type':'TEXT','page':3,'text':'一、李20-24井基本情况\n井号 李20-24 井别 开发井'},
        {'type':'TABLE','page':3,'ocr':True,'locator':'page:3:ocr-table:1','rows':[
            ['井口坐标','纵坐标（X）','4164039.31','靶点位移（m）','506.89'],
            ['（复测，m） 地面海拔（m）','横坐标（Y）','18676004.94 1470.50（复测）','靶点方位','38.86'],
            ['靶心坐标（m） 中靶垂深','纵坐标（X） 横坐标（Y）','4164434 18676323','靶区半径','≤50']]}]
    form=subject_basic_form({'blocks':blocks},'李20-24')
    assert form['basic']['north']==4164039.31
    assert form['basic']['east']==18676004.94
    assert not subject_basic_form({'blocks':blocks},'邻井')['evidence']


def test_design_bha_stage_table_keeps_expression_without_inventing_depth_interval():
    block={'type':'TABLE','locator':'ocr-bha','rows':[
        ['井段','井眼尺寸(mm)','钻具组合'],
        ['一开',241.3,'241.3mmPDC+135mmLZ+236mmSTAB'],
        ['二开',165.1,'165.1mmPDC+135mmLZ+127mmSDC']]}
    rows=equipment_tables({'blocks':[block]})
    assert len(rows['bha_runs'])==2
    assert rows['bha_runs'][0]['data_role']=='DESIGN'
    assert rows['bha_runs'][0]['source_expression']=='241.3mmPDC+135mmLZ+236mmSTAB'
    assert 'from_md' not in rows['bha_runs'][0]


def test_scanned_ruled_table_preserves_wide_last_column():
    from PIL import Image,ImageDraw
    from types import SimpleNamespace
    from app.adapters.document_ocr import scanned_tables
    image=Image.new('L',(1500,1000),255);draw=ImageDraw.Draw(image)
    for x in (500,550,650,1100):draw.line((x,400,x,600),fill=0,width=2)
    for y in (400,450,525,600):draw.line((500,y,1100,y),fill=0,width=2)
    class Page:
        width=1500;height=1000
        def to_image(self,**kwargs):return SimpleNamespace(original=image)
    lines=[{'words':[{'text':text,'x0':x,'x1':x+10,'top':y,'bottom':y+10}]} for text,x,y in [('井段',510,410),('井眼尺寸',560,410),('钻具组合',700,410),('一开',510,470),('241.3',560,470),('PDC+LZ',700,470)]]
    tables=scanned_tables(Page(),lines)
    assert len(tables)==1
    assert tables[0][1]==['一开','241.3','PDC+LZ']


def test_ocr_centered_merged_target_heading_never_replaces_wellhead_north():
    from app.adapters.engineering_forms import subject_basic_form
    rows=[['井号','测试1','井别','开发井'],['井口坐标','纵坐标(X)',1000],
          ['', '横坐标(Y)',2000],['','纵坐标(X)',1100],
          ['靶心坐标(m)','横坐标(Y)',2100],['中靶垂深(m)','',300],
          ['靶心海拔(m)','',-200,'磁偏角（',-4.1]]
    form=subject_basic_form({'blocks':[{'type':'TABLE','locator':'ocr','rows':rows}]},'测试1')
    assert form['basic']['north']==1000 and form['basic']['east']==2000
    assert form['targets'][0]['north']==1100 and form['targets'][0]['east']==2100
    assert form['targets'][0]['tvd']==300
    assert form['basic']['magnetic_declination']==-4.1
