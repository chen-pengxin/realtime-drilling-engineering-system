"""Regression tests for separating source appendix records without inventing data."""
from app.adapters.engineering_tables import engineering_tables

def test_nodes_and_details_remain_separate_and_targets_use_explicit_wellhead():
    headers=['测深','井斜','网格方位','垂深','北坐标','东坐标','全角变化率']
    document={'blocks':[
        {'type':'TABLE','semantic_type':'TARGETS','locator':'table:1','rows':[['控制点','纵坐标X','横坐标Y','海拔H'],['井口',4200000,19400000,1107.8],['A',4200100,19400050,-1400]]},
        {'type':'TABLE','semantic_type':'DESIGN_NODES','locator':'table:2','rows':[headers,[0,0,0,0,0,0,0],[100,10,90,99,0,8.7,3]]},
        {'type':'TABLE','semantic_type':'DESIGN_STATIONS','locator':'table:3','rows':[headers,[0,0,0,0,0,0,0],[50,5,90,49.9,0,2.2,3],[100,10,90,99,0,8.7,3]]}]}
    data=engineering_tables(document,'地面海拔：1100\n补心距：7.8',{})
    assert len(data['design_nodes'])==2 and len(data['design_details'])==3
    assert data['design_nodes'][1]['is_key_node']
    assert data['basic']['north']==4200000 and data['basic']['kelly_height']==7.8
    assert data['targets'][0]['tvd']==2507.8
    assert data['target_points']==[]  # Targets are not observations of an actual hit.

def test_compass_targets_use_absolute_columns_and_actuals_use_offsets():
    data=engineering_tables({'blocks':[
      {'type':'TABLE','semantic_type':'TARGETS','records':[{'name':'T','offset_north':10,'offset_east':20,'northing':6500010,'easting':435020,'tvd':2000}]},
      {'type':'TABLE','semantic_type':'SURVEY_STATIONS','records':[{'md':100,'inclination':1,'azimuth':90,'offset_north':10,'offset_east':20,'vertical_section':18}]}]},'',{})
    assert data['targets'][0]['north']==6500010
    assert data['survey'][0]['north']==10
    assert data['survey'][0]['apparent_horizontal_length']==18

def test_unknown_values_are_not_zero_and_templates_do_not_create_records():
    data=engineering_tables({'blocks':[{'type':'TABLE','semantic_type':'TARGETS','template':True,'rows':[['控制点','纵坐标X','横坐标Y'],['A',10,20]]}]},'',{})
    assert data['basic']=={} and data['targets']==[] and data['target_points']==[]

def test_merged_basic_cells_and_west_declination_are_read_with_their_sign():
    document={'blocks':[{'type':'TABLE','rows':[['地面海拔','','1150.902m'],['补心距','','7.8m'],['磁偏角','','(西偏)3°41']]}]}
    data=engineering_tables(document,'',{})
    assert data['basic']['elevation']==1150.902 and data['basic']['kelly_height']==7.8
    assert abs(data['basic']['magnetic_declination']+3+41/60)<1e-10
    assert data['basic']['depth_datum_elevation_m']==1158.702

def test_completion_card_merged_target_block_creates_actual_hit_rows_only():
    rows=[
      ['项目','设 计','实际（单点数据）'],
      ['靶点A','井深（m）',2965,2938],
      ['', '垂深（m）',2598.50,2597.29],
      ['', '坐标','E：19421285，N：4230781','E：19421285.781，N：4230756.367'],
      ['', '左右偏差（m）','随钻调整','9.81 (左偏)'],
      ['', '前后偏差（m）','随钻调整','22.61 (提前)'],
      ['', '闭合方位(º)',334.73,333.88],
      ['', '靶点水平位移（m）',685.07,662.53],
    ]
    data=engineering_tables({'blocks':[{'type':'TABLE','rows':rows}]},'',{})
    assert len(data['target_points'])==1
    point=data['target_points'][0]
    assert point['target_no']=='靶点A' and point['md']==2938
    assert point['east']==19421285.781 and point['north']==4230756.367
    assert point['closure_distance']==662.53


def test_appendix_target_table_keeps_design_and_actual_rows_separate():
    from app.adapters.engineering_tables import engineering_tables
    data = engineering_tables({'blocks': [{'type': 'TABLE', 'locator': 'table:142', 'rows': [
        ['靶点名称', '设计数据', '', '', '', '', '', '', '实际数据', '', '', '', ''],
        ['靶点名称', '井深(m)', '垂深(m)', '井斜角(。)', '方位角(。)', '水平位移(m)', '设计靶半宽(m)', '设计靶半高(m)', '井深(m)', '垂深(m)', '井斜角(。)', '方位角(。)', '水平位移(m)'],
        ['1', '3832.58', '3767.00', '14.91', '39.25', '506.89', '75', '30', '3834.71', '3767.00', '10.62', '33.53', '518.69'],
    ]}]}, '', {})
    assert data['targets'][0]['md'] == 3832.58
    assert data['targets'][0]['inclination'] == 14.91
    assert data['targets'][0]['width'] == 75.0 and data['targets'][0]['height'] == 30.0
    assert data['target_points'][0]['md'] == 3834.71
    assert data['target_points'][0]['inclination'] == 10.62


def test_survey_appendix_hit_row_is_not_lost_after_long_station_table():
    from app.adapters.engineering_tables import engineering_tables
    data = engineering_tables({'blocks': [{'type': 'TABLE', 'locator': 'sheet:单点', 'rows': [
        ['序号', '测深', '井斜角', '方位角', '垂深', '投影位移', '南北', '东西', '闭合距', '闭合方位', '全角'],
        ['1', '100', '1', '20', '99', '2', '1', '1', '1.4', '45', '0.2'],
        ['测深', '井斜', '网格方位', '垂深', '北坐标', '东坐标', '闭合距', '闭合方位', '靶心距', '中靶', '靶区名称'],
        ['3834.71', '10.62', '33.53', '3767', '409.02', '318.97', '518.69', '37.95', '14.52', '内', '3767'],
    ]}]}, '', {})
    assert data['target_points'][0]['md'] == 3834.71
    assert data['target_points'][0]['status'] == '内'


def test_plan_text_station_records_are_stored_as_design_details():
    data = engineering_tables({'blocks': [{
        'type': 'TABLE', 'semantic_type': 'SURVEY_STATIONS', 'trajectory_kind': 'DESIGN',
        'records': [{'md': 145.9, 'inclination': 0, 'azimuth': 0, 'tvd': 145.9}],
    }]}, '', {})
    assert len(data['design_details']) == 1 and data['survey'] == []
