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
