"""Real uploaded Volve DDRS reports, through the actual source import/export entry."""
from pathlib import Path
from copy import deepcopy
import math
from lxml import etree as XML
import pytest
from app.adapters.source_documents import inspect_document,export_source_document
from app.adapters.witsml_reports import inspect_report,patch_report_survey

FIXTURES=Path(__file__).parent/'fixtures/witsml_ddrs_1400'
NO_SURVEY=FIXTURES/'15_9_F_9_A_2016_10_17.xml'
WITH_SURVEY=FIXTURES/'15_9_19_A_1980_01_01.xml'

def test_real_report_uses_declared_subject_not_other_wells_in_narrative():
 result=inspect_document(NO_SURVEY)
 assert result['status']=='PARSED',result['diagnostics']
 assert result['engineering']['well']==result['engineering']['wellbore']=='15/9-F-9 A'
 assert result['engineering']['document_role']=='PRODUCTION_DATA'
 assert result['format']=='xml' and result['document']['format']=='witsml-report'
 assert not result['trajectories']
 assert result['metadata']['witsml_schema_version']=='1.4.0.0'
 assert result['metadata']['witsml_validator']!='komle'
 tables=result['metadata']['engineering_tables'];report=tables['drilling_reports'][0]
 assert len(tables['drilling_reports'])==1 and len(tables['drilling_activities'])==9
 assert 'F-15 D' in report['summary_24h']
 assert 'md' not in report and 'design_depth_m' not in report and 'rop' not in report
 assert report['operator_name']=='Maersk Drilling' and report['source_operator']=='Statoil'
 assert tables['basic']['kelly_bushing_elevation_m']==54.9
 assert tables['basic']['wellhead_elevation_m']==20.9 and 'elevation' not in tables['basic']
 assert result['metadata']['witsml_cleaning']['issues']
 assert any('csg' in x for x in result['metadata']['witsml_cleaning']['excluded_locators'])
 assert all('<' not in str(v) for v in result['engineering'].values())

def test_report_survey_stations_are_kept_with_their_tvd_and_no_fictitious_surface():
 result=inspect_document(WITH_SURVEY);assert result['status']=='PARSED',result['diagnostics']
 assert result['engineering']['well']=='15/9-19 A'
 table=result['trajectories'][0];assert len(table['rows'])==5
 assert [r['md'] for r in table['rows']]==[2200.,2210.,2220.,2881.1,3836.4]
 assert table['rows'][0]['tvd']==1638.3
 assert table['reference']['reference_status']=='NEEDS_MD0_HISTORY'
 assert table['reference']['origin_md']==2200.
 assert all('north' not in r and 'east' not in r for r in table['rows'])

@pytest.mark.parametrize('source',[NO_SURVEY,WITH_SURVEY])
def test_original_export_preserves_all_source_bytes(source):
 raw=source.read_bytes();out,name,_=export_source_document(raw,source.name,[],{},mode='ORIGINAL')
 assert out==raw and name==source.name

def test_report_inverse_restore_keeps_narrative_namespace_and_other_report_fields():
 raw=WITH_SURVEY.read_bytes();table=inspect_document(WITH_SURVEY)['trajectories'][0]
 rows=deepcopy(table['rows']);rows[0]['inclination']=57.25;rows[0]['tvd']=1639.1
 out,name,mime=export_source_document(raw,WITH_SURVEY.name,rows,table)
 assert mime=='application/xml' and name==WITH_SURVEY.name
 restored=inspect_report(out);actual=restored[1][0]['rows']
 assert len(actual)==5 and actual[0]['inclination']==57.25 and actual[0]['tvd']==1639.1
 def other(content):
  root=XML.fromstring(content)
  for node in root.findall('.//{*}surveyStation'):node.getparent().remove(node)
  return XML.tostring(root,method='c14n')
 assert other(out)==other(raw)
 assert XML.fromstring(out).get('version')=='1.4.0.0'

def test_report_reader_is_namespace_aware_not_prefix_dependent():
 raw=NO_SURVEY.read_bytes().replace(b'witsml:',b'w:').replace(b'xmlns:witsml=',b'xmlns:w=')
 result=inspect_report(raw)
 assert result[0]['metadata']['structured_engineering']['well']=='15/9-F-9 A'

def test_report_inverse_restores_each_original_unit():
 root=XML.fromstring(WITH_SURVEY.read_bytes())
 for node in root.findall('.//{*}surveyStation'):
  md=node.find('{*}md');md.text=str(float(md.text)/.3048);md.set('uom','ft')
  inc=node.find('{*}incl');inc.text=str(math.radians(float(inc.text)));inc.set('uom','rad')
 raw=XML.tostring(root);table=inspect_report(raw)[1][0];rows=deepcopy(table['rows']);rows[0]['inclination']=56.0
 out=patch_report_survey(raw,rows,table['locator']);restored=inspect_report(out)[1][0]['rows']
 assert restored[0]['md']==pytest.approx(2200.) and restored[0]['inclination']==pytest.approx(56.)
 assert all(n.get('uom')=='ft' for n in XML.fromstring(out).findall('.//{*}surveyStation/{*}md'))

@pytest.mark.parametrize('bad',[b'<!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>',b'<!ENTITY x "bad">'])
def test_external_entities_are_rejected(bad):
 with pytest.raises(ValueError,match='DOCTYPE|ENTITY'):inspect_report(bad+NO_SURVEY.read_bytes())

def test_trajectoryless_report_cannot_be_exported_as_a_survey():
 with pytest.raises(ValueError,match='没有测斜记录'):patch_report_survey(NO_SURVEY.read_bytes(),[{'md':0,'inclination':0,'azimuth':0}],'xml:drillReport:1:survey')


def test_inverse_preserves_comments_and_other_reports():
 root=XML.fromstring(WITH_SURVEY.read_bytes());report=root.find('{*}drillReport');second=deepcopy(report);second.find('{*}nameWell').text='另一口井';root.append(second);root.insert(0,XML.Comment('原始注释'))
 raw=XML.tostring(root);table=inspect_report(raw)[1][0];rows=deepcopy(table['rows']);rows[0]['inclination']=57.
 out=patch_report_survey(raw,rows,table['locator']);restored=XML.fromstring(out)
 assert b'<!--' in out
 assert XML.tostring(restored.findall('{*}drillReport')[1],method='c14n')==XML.tostring(second,method='c14n')

@pytest.mark.parametrize('field,value',[('md',-1),('inclination',181),('azimuth',float('nan'))])
def test_inverse_rejects_invalid_geometry(field,value):
 raw=WITH_SURVEY.read_bytes();table=inspect_report(raw)[1][0];rows=deepcopy(table['rows']);rows[0][field]=value
 with pytest.raises(ValueError,match='无效'):patch_report_survey(raw,rows,table['locator'])


@pytest.mark.parametrize('name,role',[('original_PLAN.xml','ENGINEERING_REPORT'),('original_ACTUAL.xml','TRAJECTORY_DATA')])
def test_standard_trajectory_keeps_design_and_actual_purposes(tmp_path,name,role):
 from app.adapters.standard_exchange import export_data
 from app.shared.trajectory.min_curvature import compute_minimum_curvature
 raw,_,_=export_data(compute_minimum_curvature([(0,0,0),(100,10,20)]),'witsml141',metadata={'well_name':'15/9-F-2','wellbore_name':'15/9-F-2 A'})
 path=tmp_path/name;path.write_bytes(raw);result=inspect_document(path)
 assert result['status']=='PARSED',result['diagnostics']
 assert result['engineering']['well']=='15/9-F-2'
 assert result['engineering']['wellbore']=='15/9-F-2 A'
 assert result['engineering']['document_role']==role
