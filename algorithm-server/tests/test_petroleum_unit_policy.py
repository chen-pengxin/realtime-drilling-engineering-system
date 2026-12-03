import io,json,math,csv
from pathlib import Path
import numpy as np
import pytest
from app.shared.engineering_units import CATALOG,convert_between,convert_quantity,unit_policy
from app.adapters.business_fields import measurements
from app.adapters.standard_exchange import export_data,import_data
from app.shared.trajectory.min_curvature import compute_minimum_curvature

@pytest.mark.parametrize('dimension,source,target,value,expected',[
 ('length','in','mm',1,25.4),('length','feet','m',10,3.048),
 ('force','tf','kN',1,9.80665),('mass','t','kg',1,1000),
 ('pressure','bar','MPa',1,.1),('pressure','atm','MPa',1,.101325),('pressure','at','MPa',1,.0980665),
 ('pressure','psi','MPa',1000,6.894757293168),('dynamicViscosity','CP','Pa.s',1,.001),
 ('temperature','°F','°C',32,0),('temperature','K','°C',273.15,0),
 ('density','ppg','kg/m3',1,119.826427316),('torque','lbf.ft','N.m',1,1.3558179483314),
 ('flow','USgal/min','L/s',60,3.785411784),('flow','UKgal/min','L/s',60,4.54609),
 ('angularRate','deg/100ft','deg/30m',1,30/30.48)])
def test_known_physical_conversions(dimension,source,target,value,expected):
 assert convert_between(value,dimension,source,target)==pytest.approx(expected)

@pytest.mark.parametrize('row',CATALOG,ids=lambda row:row['dimension']+':'+row['symbol'])
def test_all_registered_units_round_trip_without_a_dimension_change(row):
 source=row['symbol'];dimension=row['dimension'];canonical=row['canonical']
 for value in (-2.5,0,1,125.25):
  result=convert_between(value,dimension,source,canonical)
  assert convert_between(result,dimension,canonical,source)==pytest.approx(value,abs=1e-9)

def test_mass_and_force_dynamic_and_kinematic_viscosity_are_not_interchangeable():
 for field,unit in [('wob','吨'),('wob','kg'),('viscosity','cSt'),('mud_density','psi')]:
  with pytest.raises(ValueError):convert_quantity(1,field,unit)

def test_custom_units_are_request_scoped_and_cannot_override_builtins():
 custom={'customUnits':[{'dimension':'length','symbol':'local_span','scale':2,'offset':0}]}
 with unit_policy(custom):assert convert_quantity(3,'md','local_span')==(6,'m')
 with pytest.raises(ValueError):convert_quantity(3,'md','local_span')
 with pytest.raises(ValueError):convert_between(1,'length','m','ft',{'customUnits':[{'dimension':'length','symbol':'feet','scale':2}]})

def test_mixed_petroleum_units_are_cleaned_and_source_units_remain_available():
 raw={'blocks':[{'locator':'sheet:drilling','rows':[['测深（ft）','钻压（tf）','立管压力（psi）','塑性黏度（cP）','钻井液密度（ppg）','扭矩（lbf.ft）'],[100,1,1000,30,10,100]],'columns':[]}]}
 record=measurements(raw)['records'][0]
 assert record['values']['md']==pytest.approx(30.48)
 assert record['values']['wob']==pytest.approx(9.80665)
 assert record['values']['plastic_viscosity']==pytest.approx(.03)
 assert record['values']['mud_density']==pytest.approx(1198.26427316)
 assert record['source_units']['standpipe_pressure']=='psi' and record['units']['standpipe_pressure']=='MPa'

@pytest.mark.parametrize('format',['csv','xlsx'])
def test_selected_export_units_round_trip_to_identical_canonical_geometry(format):
 stations=compute_minimum_curvature([(0,5,10),(30,8,20),(60,10,30)])
 policy={'displayUnits':{'length':'ft','angle':'rad','angularRate':'deg/100ft'}}
 data,_,_=export_data(stations,format,metadata={'quantity_units':policy})
 if format=='csv':
  header=data.decode('utf-8-sig').splitlines()[0];assert 'md (ft)' in header and 'inclination (rad)' in header
 else:
  from openpyxl import load_workbook
  book=load_workbook(io.BytesIO(data),read_only=True);assert book.active.cell(1,1).value=='md (ft)';book.close()
 restored=import_data(data,format)
 assert np.array([[s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd] for s in restored])==pytest.approx(np.array([[s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd] for s in stations]))

def test_trajectory_reduction_honors_each_explicit_column_unit():
 from app.shared.trajectory.reduction import reduce_trajectory
 rows=[{'md':0,'inclination':0,'azimuth':math.pi/2},{'md':100,'inclination':10,'azimuth':math.pi/2}]
 stations=reduce_trajectory(rows,{'length_unit':'ft','angle_unit':'deg','field_units':{'md':'ft','inclination':'deg','azimuth':'rad'}})
 assert stations[-1].md==pytest.approx(30.48)
 assert stations[-1].azimuth==pytest.approx(90)
 assert stations[-1].inclination==pytest.approx(10)
 assert stations[-1].east>0 and abs(stations[-1].north)<1e-8

def test_custom_source_units_are_restorable_after_request_context_ends(tmp_path):
 from app.adapters.source_documents import inspect_document,_source_units
 source=tmp_path/'custom.csv';source.write_text('md (span),inclination (deg),azimuth (deg)\n0,0,0\n10,2,90\n')
 definitions=[{'dimension':'length','symbol':'span','scale':2,'offset':0}]
 with unit_policy({'customUnits':definitions}):parsed=inspect_document(source)
 trajectory=parsed['trajectories'][0]
 assert trajectory['rows'][-1]['md']==20
 restored=_source_units([{'md':20,'inclination':2,'azimuth':90,'north':1,'east':2,'tvd':19}],trajectory['reference'])
 assert restored[-1]['md']==10
 assert parsed['metadata']['parser_custom_units']==definitions

@pytest.mark.parametrize('format',['csv','xlsx','las'])
def test_public_export_contract_accepts_nested_unit_policy(format):
 from app.schemas import SurveyExportInput
 from app.main import export_survey
 payload=SurveyExportInput(stations=[{'md':0,'inclination':0,'azimuth':0},{'md':30,'inclination':2,'azimuth':90}],format=format,metadata={'quantity_units':{'displayUnits':{'length':'ft','angle':'rad'}}})
 response=export_survey(payload)
 assert response.status_code==200 and len(response.body)>30
 if format=='csv':assert b'md (ft)' in response.body
