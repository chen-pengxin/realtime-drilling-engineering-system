from copy import deepcopy
import pytest
from app.adapters.source_documents import extract_tables
from app.adapters.engineering_tables import engineering_tables
from app.adapters.well_history_equipment import equipment_tables
from app.adapters.source_unit_evidence import apply_units, declarations, resolve


def test_only_selected_azimuth_column_can_declare_its_north_reference():
    rows=[['井深(m)','井斜(°)','方位(°)','真方位(°)'],[0,0,0,3.41],[30,2,210,213.41]]
    table=extract_tables(rows,'survey')[0]
    assert table.mapping['azimuth']==2
    assert table.rows[-1]['azimuth']==210
    assert table.reference.get('north_reference')!='TRUE_NORTH'
    true=extract_tables([['井深(m)','井斜(°)','真方位(°)'],[0,0,0],[30,2,213.41]],'true')
    # Explicit true azimuth is also an admissible primary azimuth.
    assert true[0].reference['north_reference']=='TRUE_NORTH'


def test_node_remark_is_not_the_first_numeric_column():
    rows=[['测深(m)','井斜(°)','网格方位(°)'],[0,0,0],[2100,0,0]]
    doc={'blocks':[{'type':'TABLE','semantic_type':'DESIGN_NODES','locator':'node','rows':rows}]}
    nodes=engineering_tables(doc,'',{})['design_nodes']
    assert all(not r.get('remark') and 'source_label' not in r for r in nodes)
    doc['blocks'][0]['rows']=[['站点','测深(m)','井斜(°)','网格方位(°)','备注'],['井口',0,0,0,'起点'],['造斜点',2100,0,0,'']]
    nodes=engineering_tables(doc,'',{})['design_nodes']
    assert nodes[0]['remark']=='起点' and nodes[1]['remark']=='造斜点'


def test_only_source_merge_ranges_expand_formation_hierarchy_and_source_is_unchanged():
    block={'type':'TABLE','locator':'layers','rows':[['地层','','','','设计地层m',''],['系','统','组','段','底界井深','厚度'],['三\n叠\n系','下统','和尚沟组','',100,50],['','','刘家沟组','',150,50],['二叠系','','石千峰组','',200,50]],'merges':[{'row':2,'column':0,'rowspan':2,'colspan':1},{'row':2,'column':1,'rowspan':2,'colspan':1}]}
    original=deepcopy(block)
    values=equipment_tables({'blocks':[block]})['formations']
    assert [(v.get('system'),v.get('series')) for v in values]==[('三叠系','下统'),('三叠系','下统'),('二叠系',None)]
    assert values[1]['formation']=='刘家沟组' and 'member' not in values[1]
    assert block==original


def test_source_units_resolve_same_document_and_correct_invalid_density_header():
    doc={'blocks':[{'type':'TABLE','locator':'shift','rows':[['密度(Mpa)','钻压','排量'],['1.05',50,30]]},{'type':'TABLE','locator':'mud','rows':[['密度(g/cm3)','钻压(tf)','排量(L/s)'],[1.1,1,30]]}]}
    tables={'drilling_logs':[{'source_locator':'shift','wob':2,'source_values':{'mud_density':'1.05 [MPa]'},'_unit_issues':[{'field':'mud_density','unit':'MPa'}]}]}
    apply_units(tables,doc)
    r=tables['drilling_logs'][0]
    assert r['wob']==pytest.approx(19.6133) and r['mud_density']==1.05
    assert r['_unit_evidence']['mud_density']['locator']=='mud'
    assert not r['_unit_issues'] and r['_unit_corrections'][0]['resolved_unit']=='g/cm3'
    assert len(r['_unit_corrections'])==1


def test_conflicting_units_are_not_arbitrarily_reused_and_defaults_are_not_evidence():
    evidence=[{'field':'wob','unit':'kN','locator':'a'},{'field':'wob','unit':'tf','locator':'b'}]
    assert resolve(evidence,'wob','missing') is None
    assert resolve(evidence,'wob','a')['unit']=='kN'
    tables={'drilling_time':[{'source_locator':'x','source_values':{'drilling_time':'9'},'_unit_issues':[{'field':'drilling_time','unit':'未声明'}]}]}
    apply_units(tables,{'blocks':[]})
    assert 'drilling_time' not in tables['drilling_time'][0]
    apply_units(tables,{'blocks':[]},[{'field':'drilling_time','unit':'min/m','file_id':12,'locator':'unit-table'}])
    assert tables['drilling_time'][0]['drilling_time']==9
    assert tables['drilling_time'][0]['_unit_evidence']['drilling_time']['file_id']==12


def test_pump_group_does_not_assign_liner_or_strokes_units_to_flow():
    doc={'blocks':[{'type':'TABLE','locator':'pump','rows':[['排量','',''],['缸径(mm)','泵速(次/min)','排量(L/s)']],'merges':[{'row':0,'column':0,'rowspan':1,'colspan':3}]}]}
    found=[e['unit'] for e in declarations(doc) if e['field']=='flow_rate']
    assert found==['L/s']


def test_zero_source_cells_survive_for_auditing():
    table=extract_tables([['井深(m)','井斜(°)','方位(°)'],[0,0,0],[30,2,210]],'zero')[0]
    assert table.rows[0]['raw_cells']==['0','0','0']


def test_drilling_time_keeps_mud_performance_and_original_motor_speed():
    rows=[['井深(m)','岩性','钻时','','钻井参数','','','','钻井液性能','','','',''],
          ['','','min','min/m','钻压(KN)','转数(r/min)','排量(L/s)','泵压(MPa)','密度(g/cm3)','漏斗粘度(s)','θ3','θ300','θ600'],
          [3302,'棕褐色泥岩',7,7,60,'45+LG',20,19,1.17,66,3,55,86]]
    doc={'blocks':[{'type':'TABLE','locator':'drill','rows':rows}]}
    tables=equipment_tables(doc);apply_units(tables,doc)
    row=tables['drilling_time'][0]
    assert [row[k] for k in ('mud_density','funnel_viscosity_s','rheology_3rpm','rheology_300rpm','rheology_600rpm')]==[1.17,66,3,55,86]
    assert row['source_values']['rpm']=='45+LG'
    assert 'drilling_parameters' not in tables


def test_vector_pdf_preserves_actual_merged_cells(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    from app.adapters.document_structure import _pdf, expanded_table_rows
    path=tmp_path/'merged.pdf'
    canvas=Canvas(str(path),pagesize=(300,300))
    for y in (100,200,250):canvas.line(20,y,220,y)
    canvas.line(120,150,220,150)
    for x in (20,120,220):canvas.line(x,100,x,250)
    for x,y,text in ((25,220,'System'),(125,220,'Formation'),(25,170,'Triassic'),(125,170,'Upper'),(125,120,'Lower')):
        canvas.drawString(x,y,text)
    canvas.save()
    blocks,_,_=_pdf(path.read_bytes(),'merged.pdf','ACTUAL',[])
    table=next(b for b in blocks if b['type']=='TABLE')
    assert {'row':1,'column':0,'rowspan':2,'colspan':1} in table['merges']
    assert expanded_table_rows(table)[2]==['Triassic','Lower']
    assert not table['rows'][2][0]
