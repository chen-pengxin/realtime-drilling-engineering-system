import math
from types import SimpleNamespace
import numpy as np
import pytest
from app.shared.engineering_units import convert_quantity
from app.adapters.source_documents import extract_tables,columns,_source_units
from app.adapters.business_fields import measurements
from app.schemas import TargetInput
from app.tasks.replanning.target_regions import ray_hit,native_target,install


@pytest.mark.parametrize('unit,expected',[('°/25m',1.2),('度/100米',.3),('deg/100ft',30/30.48),('rad/30m',180/math.pi)])
def test_explicit_dogleg_denominator_is_converted(unit,expected):
    value,result_unit=convert_quantity(1,'dogleg',unit)
    assert value==pytest.approx(expected) and result_unit=='deg/30m'


@pytest.mark.parametrize('field,value,unit,expected',[('wob',1,'klbf',4.4482216152605),('flow_rate',60,'L/min',1),('rop',10,'ft/h',3.048),('gravity_x',1,'g',9.80665),('magnetic_x',1,'µT',1000),('standpipe_pressure',100,'bar',10),('temperature',20,'℃',20),('temperature',32,'℉',0)])
def test_dimensional_fields_use_declared_units(field,value,unit,expected):
    assert convert_quantity(value,field,unit)[0]==pytest.approx(expected)


def test_separate_unit_row_and_chinese_coordinate_headers_do_not_invent_utm_columns():
    rows=[['测深','井斜','网格方位','东坐标','北坐标','狗腿度'],['m','°','°','m','m','°/25m'],[0,0,0,0,0,0],[25,1,90,-.23,-.5,1]]
    table=extract_tables(rows,'sheet:井斜')[0]
    assert len(table.rows)==2 and table.rows[-1]['dogleg']==pytest.approx(1.2)
    assert table.rows[-1]['north']==-.5 and table.rows[-1]['east']==-.23
    assert not {'northing','easting'} & table.mapping.keys()
    assert table.reference['source_units']['dogleg']=='°/25m'
    assert table.reference['field_units']['dogleg']=='deg/30m'
    restored=_source_units(table.rows,table.reference)
    assert restored[-1]['dogleg']==pytest.approx(1.)


def test_invalid_rate_unit_does_not_discard_valid_geometry():
    table=extract_tables([['md','inclination','azimuth','狗腿度（kg）'],[0,0,0,1],[30,1,90,2]],'table:1')[0]
    assert len(table.rows)==2 and 'dogleg' not in table.rows[-1]
    assert table.reference['unit_issues'][0]['source_unit']=='kg'


def test_ascii_headers_with_feet_and_unbracketed_dls_unit_are_recognized():
    table=extract_tables([['MD(ft)','INC(deg)','AZI(deg)','DLS °/100ft'],[0,0,0,0],[100,1,90,1]],'table:feet')[0]
    assert len(table.rows)==2 and table.reference['length_unit']=='ft'
    assert table.rows[-1]['dogleg']==pytest.approx(30/30.48)


def test_pdf_rate_units_override_template_defaults_per_column():
    from app.adapters.compass_documents import _rate_units,SURVEY_COLUMNS
    item={'columns':[dict(key=k,label=l,unit=u) for k,l,u in SURVEY_COLUMNS],
          'raw_lines':['(m) (°) (°) (m) (m) (m) (m) (°/25m) (°/100m) (°/100ft)']}
    assert _rate_units(item)=={'dogleg':'°/25m','build_rate':'°/100m','turn_rate':'°/100ft'}
    item['raw_lines'].append('(m) (°) (°) (m) (m) (m) (m) (°/30m) (°/100m) (°/100ft)')
    with pytest.raises(ValueError):_rate_units(item)


def test_business_quantities_keep_original_and_canonical_units():
    result=measurements({'blocks':[{'locator':'sheet:1','rows':[['测深（ft）','狗腿度（°/100m）','排量（L/min）'],[100,2,60]],'columns':[]}]})
    record=result['records'][0]
    assert record['values']['md']==pytest.approx(30.48)
    assert record['values']['dogleg']==pytest.approx(.6)
    assert record['values']['flow_rate']==1
    assert record['units']['dogleg']=='deg/30m' and record['source_units']['dogleg']=='°/100m'


def test_circle_and_sphere_have_different_hit_conditions():
    circle=TargetInput(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=10)
    sphere=TargetInput(kind='SPHERE',north=0,east=0,tvd=100,radius_m=10)
    assert not ray_hit(np.array([-20,0,105]),np.array([1.,0,0]),circle,.5)
    assert ray_hit(np.array([-20,0,105]),np.array([1.,0,0]),sphere,.5)
    assert ray_hit(np.array([0,0,0]),np.array([0.,0,1.]),circle,.5)


def test_inclined_circle_gets_deeper_along_the_declared_dip_direction():
    target=TargetInput(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=20,dip_angle=45,dip_direction=0)
    assert ray_hit(np.array([10.,0,105]),np.array([0.,0,1.]),target,.5)
    problem=SimpleNamespace(pt=np.array([0.,0,100]),scale=100.,evaluate=lambda z:{'p':np.array([10.,0,110]),'g':np.ones(2)})
    install(problem,target)
    assert min(problem.evaluate(None)['g'])>=0


def test_box_longitudinal_and_lateral_axes_rotate_with_its_bearing():
    box=TargetInput(kind='BOX',north=0,east=0,tvd=100,longitudinal_tolerance_m=20,lateral_tolerance_m=2,vertical_tolerance_m=1,axis_azimuth_deg=90)
    assert ray_hit(np.array([0,15,0]),np.array([0.,0,1.]),box,.5)
    assert not ray_hit(np.array([15,0,0]),np.array([0.,0,1.]),box,.5)
    assert native_target(box,.5)['position_tolerance_m']==pytest.approx([2,20,1])
    with pytest.raises(ValueError):TargetInput(kind='BOX',north=0,east=0,tvd=0,lateral_tolerance_m=3)


def test_native_evaluation_appends_actual_circle_constraints_without_mutating_cache():
    cached={'p':np.array([0.,0,105]),'g':np.ones(2)}
    problem=SimpleNamespace(pt=np.array([0.,0,100]),scale=100.,evaluate=lambda z:cached)
    target=TargetInput(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=10)
    install(problem,target)
    result=problem.evaluate(None)
    assert len(result['g'])==5 and min(result['g'])<0
    assert len(cached['g'])==2 and len(problem.evaluate(None)['g'])==5
