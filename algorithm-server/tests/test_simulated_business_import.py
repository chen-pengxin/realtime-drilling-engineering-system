"""Generated files use generic names: declared forms and table roles are authoritative."""
from pathlib import Path
from docx import Document
from openpyxl import Workbook
import pytest
from app.adapters.source_documents import inspect_document
from app.adapters.connector_pull import _records

BASIC=[['字段','内容'],['区块','模拟区块C'],['井组','井组01'],['井名','C-08'],['井眼名称','C-08-井眼01'],['井口纵坐标N（m）',2000004],['井口横坐标E（m）',1999985]]
HEADER=['MD（m）','井斜（°）','网格方位（°）','TVD（m）','北坐标N（m）','东坐标E（m）','备注']
ROWS=[[0,0,30,0,2000004,1999985,'井口'],[300,0,30,300,2000004,1999985,'造斜点'],[900,45,30,830,2000080,2000100,'靶点']]

@pytest.mark.parametrize('state',['已完成','正钻','待钻'])
@pytest.mark.parametrize('suffix',['.docx','.xlsx'])
def test_explicit_construction_state_is_retained_in_generic_office_sources(tmp_path,state,suffix):
 path=tmp_path/('设计文档' if suffix=='.docx' else '实钻轨迹');path=path.with_suffix(suffix)
 cover=[*BASIC,['施工状态',state]]
 if suffix=='.docx':
  doc=Document()
  for title,rows in [('井基本信息',cover),('井轨道设计明细表',[HEADER,*ROWS])]:
   doc.add_paragraph(title);table=doc.add_table(rows=0,cols=len(rows[0]))
   for row in rows:
    for cell,value in zip(table.add_row().cells,row):cell.text=str(value)
  doc.save(path)
 else:
  book=Workbook();book.active.title='基本信息'
  for row in cover:book.active.append(row)
  sheet=book.create_sheet('实钻轨迹数据')
  for row in [HEADER,*ROWS]:sheet.append(row)
  book.save(path)
 result=inspect_document(path)
 assert result['metadata']['engineering_tables']['basic']['construction_status']==state
 assert result['engineering']['construction_status']==state
 assert result['metadata']['construction_status']==state


def test_completion_information_does_not_guess_a_construction_state():
 from app.adapters.engineering_tables import engineering_tables
 result=engineering_tables({'blocks':[]},'设计方案已完成',{'completion_status':'已完成'})
 assert 'construction_status' not in result['basic']

def test_design_identity_targets_nodes_and_details_have_distinct_roles(tmp_path):
 doc=Document()
 for title,values in [('井基本信息',BASIC),('设计靶点表',[['靶点','北坐标N（m）','东坐标E（m）','TVD（m）','靶区形状','尺寸（m）'],['T1',2000080,2000100,830,'长方体','30×30×30']]),('井剖面设计表',[HEADER,*ROWS]),('井轨道设计明细表',[HEADER,*ROWS[:1],[150,0,30,150,2000004,1999985,''],*ROWS[1:]])]:
  doc.add_paragraph(title);table=doc.add_table(rows=0,cols=len(values[0]))
  for row in values:
   cells=table.add_row().cells
   for cell,value in zip(cells,row):cell.text=str(value)
 path=tmp_path/'设计文档.docx';doc.save(path);result=inspect_document(path);t=result['metadata']['engineering_tables']
 assert result['status']=='PARSED',result['diagnostics']
 assert {k:result['engineering'][k] for k in ('block','well_group','well','wellbore')}=={'block':'模拟区块C','well_group':'井组01','well':'C-08','wellbore':'C-08-井眼01'}
 assert len(t['design_nodes'])==3 and len(t['design_details'])==4
 assert t['locators']['design_nodes']!=t['locators']['design_details']
 assert t['targets'][0]['name']=='T1' and t['targets'][0]['geometry']=={'length':30.,'width':30.,'height':30.}
 assert result['engineering']['document_roles']==['ENGINEERING_REPORT']

def test_generated_planar_targets_keep_dimensions_and_orientation(tmp_path):
 doc=Document()
 doc.add_paragraph('设计靶点表')
 rows=[['靶点','北坐标N（m）','东坐标E（m）','TVD（m）','井斜（°）','网格方位（°）','靶区形状','尺寸（m）'],
       ['T1',2000080,2000100,830,45,30,'圆形靶','半径7.884'],
       ['T2',2000180,2000200,835,89.5,127.5,'矩形靶','纵向±2.759；横向±3.301；上下±12.443']]
 table=doc.add_table(rows=0,cols=len(rows[0]))
 for row in rows:
  for cell,value in zip(table.add_row().cells,row):cell.text=str(value)
 path=tmp_path/'设计文档.docx';doc.save(path)
 parsed=inspect_document(path)['metadata']['engineering_tables']['targets']
 assert [(t['name'],t['shape']) for t in parsed]==[('T1','圆形靶'),('T2','矩形靶')]
 circle,rectangle=parsed
 assert circle['radius']==7.884
 assert rectangle['longitudinal_tolerance_m']==2.759
 assert rectangle['lateral_tolerance_m']==3.301
 assert rectangle['vertical_tolerance_m']==12.443
 assert rectangle['target_plane_inclination_deg']==89.5
 assert rectangle['target_plane_azimuth_deg']==127.5


def test_cover_and_bottom_target_are_read_without_duplicate_survey(tmp_path):
 book=Workbook();cover=book.active;cover.title='基本信息'
 for row in BASIC:cover.append(row)
 survey=book.create_sheet('实钻轨迹数据')
 for row in [HEADER,*ROWS,[],['实钻靶点数据'],['靶点编号','MD（m）','井斜（°）','网格方位（°）','TVD（m）','北坐标N（m）','东坐标E（m）','状态'],['T1',900,45,30,830,2000080,2000100,'已命中']]:survey.append(row)
 path=tmp_path/'实钻轨迹.xlsx';book.save(path);result=inspect_document(path);t=result['metadata']['engineering_tables']
 assert len(result['trajectories'])==1 and len(t['survey'])==3 and len(t['target_points'])==1
 assert t['target_points'][0]['tvd']==830 and t['target_points'][0]['status']=='已命中'
 assert set(result['engineering']['document_roles'])=={'TRAJECTORY_DATA','WELL_SUMMARY'}
 # The connector must not consume the first-sheet cover or the target footer.
 rows=_records(path.read_bytes(),'xlsx');assert len(rows)==3 and rows[-1]['md']==900


def test_one_document_can_contain_both_design_and_actual_trajectories(tmp_path):
 doc=Document()
 for title in ['井轨道设计明细表','实际轨迹测斜数据']:
  doc.add_paragraph(title);table=doc.add_table(rows=0,cols=len(HEADER))
  for row in [HEADER,*ROWS]:
   for cell,value in zip(table.add_row().cells,row):cell.text=str(value)
 path=tmp_path/'综合设计文档.docx';doc.save(path);result=inspect_document(path)
 assert {table['kind'] for table in result['trajectories']}=={'DESIGN','ACTUAL'}
 assert set(result['engineering']['document_roles'])=={'ENGINEERING_REPORT','TRAJECTORY_DATA'}
