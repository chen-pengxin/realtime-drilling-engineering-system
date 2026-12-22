import math
from types import SimpleNamespace
import numpy as np
import pytest
from app.shared.engineering_units import convert_quantity
from app.adapters.source_documents import extract_tables,columns,_source_units
from app.adapters.business_fields import measurements
from app.schemas import TargetInput
from app.tasks.replanning.target_regions import basis,ray_hit,native_target,install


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
    assert not ray_hit(np.array([10.,0,105]),np.array([0.,0,1.]),target,.5)
    assert ray_hit(np.array([.2,0,99]),np.array([0.,0,1.]),target,.5)


def test_rectangle_target_keeps_plane_orientation_and_only_requires_two_in_plane_limits():
    target=TargetInput(kind='RECTANGLE',north=1,east=2,tvd=3,
                       lateral_tolerance_m=4,vertical_tolerance_m=5,
                       target_plane_inclination_deg=35,target_plane_azimuth_deg=120)
    assert target.model_dump()['kind']=='RECTANGLE'
    assert target.target_plane_inclination_deg==35
    assert target.target_plane_azimuth_deg==120
    from app.tasks.replanning.trajectory_planning import Target as PlannerTarget
    planned_target=PlannerTarget(**target.model_dump())
    assert planned_target.target_plane_inclination_deg==35
    assert planned_target.target_plane_azimuth_deg==120
    with pytest.raises(ValueError):
        TargetInput(kind='RECTANGLE',north=1,east=2,tvd=3,lateral_tolerance_m=4)
    with pytest.raises(ValueError):
        TargetInput(kind='RECTANGLE',north=1,east=2,tvd=3,longitudinal_tolerance_m=4,
                    lateral_tolerance_m=4,vertical_tolerance_m=5)


def test_box_longitudinal_and_lateral_axes_rotate_with_its_bearing():
    box=TargetInput(kind='BOX',north=0,east=0,tvd=100,longitudinal_tolerance_m=20,lateral_tolerance_m=2,vertical_tolerance_m=1,axis_azimuth_deg=90)
    assert ray_hit(np.array([0,15,0]),np.array([0.,0,1.]),box,.5)
    assert not ray_hit(np.array([15,0,0]),np.array([0.,0,1.]),box,.5)
    assert native_target(box,.5)['position_tolerance_m']==pytest.approx([2,20,1])
    with pytest.raises(ValueError):TargetInput(kind='BOX',north=0,east=0,tvd=0,lateral_tolerance_m=3)


def test_circle_seed_uses_page_tolerance_without_a_hidden_tvd_limit():
    target=TargetInput(kind='CIRCLE',north=0,east=0,tvd=100,radius_m=10)
    assert native_target(target,.5)=={'position_mode':'sphere','position_tolerance_m':.5}
    assert target.plane_tolerance_m is None


def test_target_a_screenshot_deviations_use_the_design_bearing_and_preserve_distance():
    # User screenshot 2026-12-03 17.30.24. The first coordinate is interpreted
    # as East, the second as North; both positions must share the same datum.
    center=np.array([4191723.08,19391412.54,2816.97])
    measured=np.array([4191757.33,19391410.95,2819.52])
    target=TargetInput(kind='BOX',north=center[0],east=center[1],tvd=center[2],
                       longitudinal_tolerance_m=30,lateral_tolerance_m=17,
                       vertical_tolerance_m=3,axis_azimuth_deg=26.57)
    delta=measured-center
    error=basis(target)@delta
    assert delta==pytest.approx([34.25,-1.59,2.55],abs=1e-8)
    assert error==pytest.approx([29.9216157437,-16.7417893693,2.55],abs=1e-8)
    assert np.linalg.norm(error[:2])==pytest.approx(34.2868867061,abs=1e-8)
    # Source-reported left/longitudinal offsets are retained as evidence, not
    # treated as independently reproduced calculation values.
    assert abs(np.linalg.norm(error[:2])-math.hypot(16.92,29.72))>.08
    reference=np.array([4191323.08,19391212.54,0.])
    assert basis(target)@((measured-reference)-(center-reference))==pytest.approx(error,abs=1e-8)


@pytest.mark.parametrize('length,lateral,vertical,expected',[
    (30,17,3,True),(29.9,17,3,False),(30,16.7,3,False),(30,17,2.5,False)])
def test_target_a_screenshot_checks_each_rotated_box_boundary(length,lateral,vertical,expected):
    # Tolerances below are deliberate test boundaries, NOT values in the image.
    center=np.array([4191723.08,19391412.54,2816.97])
    measured=np.array([4191757.33,19391410.95,2819.52])
    target=TargetInput(kind='BOX',north=center[0],east=center[1],tvd=center[2],
                       longitudinal_tolerance_m=length,lateral_tolerance_m=lateral,
                       vertical_tolerance_m=vertical,axis_azimuth_deg=26.57)
    problem=SimpleNamespace(pt=center,evaluate=lambda z:{'p':measured,'g':np.ones(2)})
    install(problem,target)
    assert bool(np.min(problem.evaluate(None)['g'])>=0) is expected
    assert ray_hit(measured,np.array([0.,0.,1.]),target,.5) is expected
    if lateral==16.7:
        # An axis-aligned initializer alone would accept this point; the exact
        # rotated-box constraints must reject its lateral overrun.
        bounds=native_target(target,.5)['position_tolerance_m']
        assert np.all(np.abs(measured-center)<=np.asarray(bounds))
