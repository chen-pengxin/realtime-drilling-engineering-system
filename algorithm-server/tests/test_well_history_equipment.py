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
