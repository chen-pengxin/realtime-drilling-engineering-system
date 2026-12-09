"""LAS log fidelity through lasio and the existing source/export pipeline."""
import csv
import io
import math
from pathlib import Path

import lasio
import numpy as np
import pytest

from app.adapters.las_exchange import read_log,write_log
from app.adapters.source_documents import export_source_document,inspect_document
from app.adapters.standard_exchange import import_data


REPEATED=b'''~Version
VERS. 2.0 : CWLS
WRAP. NO
~Well
STRT.M 100
STOP.M 101
STEP.M 1
NULL. -999.25
WELL. F-1 A
~Curve
DEPT.M : depth
GR.API : gamma A
GR.API : gamma B
~Parameter
RUN. 1 : first
RUN. 2 : second
~Other
original comment
~Ascii
100 15 16
101 -999.25 17
'''


def test_valid_duplicate_curves_and_parameters_survive_upstream_lasio_roundtrip():
    payload=read_log(REPEATED)
    assert [c['mnemonic'] for c in payload['curves']]==['DEPT','GR:1','GR:2']
    assert [p['original_mnemonic'] for p in payload['params']]==['RUN','RUN']
    raw=write_log(payload)
    decoded=lasio.read(io.StringIO(raw.decode()))
    assert [c.original_mnemonic for c in decoded.curves]==['DEPT','GR','GR']
    assert [p.value for p in decoded.params]==[1,2]
    assert [p.descr for p in decoded.params]==['first','second']
    np.testing.assert_allclose(decoded.data,[[100,15,16],[101,np.nan,17]],equal_nan=True)
    assert 'original comment' in decoded.other


@pytest.mark.parametrize('version',[1.2,2.0])
@pytest.mark.parametrize('wrap',[False,True])
def test_las_versions_wrapping_descending_depth_and_full_double_precision(version,wrap):
    value=0.12345678901234566
    payload=read_log(REPEATED);payload.update(version=version,wrap=wrap)
    payload['curves'][0]['data']=[101.,100.]
    payload['curves'][1]['data']=[value,None]
    raw=write_log(payload);restored=read_log(raw)
    assert float(restored['version'])==version and restored['wrap']==wrap
    assert restored['curves'][0]['data']==[101.,100.]
    assert restored['curves'][1]['data']==[value,None]


def test_existing_source_export_rewrites_selected_survey_and_preserves_other_curves(tmp_path):
    path=Path(__file__).parent/'fixtures/volve_15_9_f_1_a.csv'
    points=[{k:float(v) for k,v in row.items()} for row in csv.DictReader(path.open())]
    curves=[]
    for key,mnemonic,unit,factor in [('md','DEPT','FT',.3048),('inclination','INC','RAD',180/math.pi),
        ('azimuth','AZI','DEG',1.),('north','NORTH','M',1.),('east','EAST','M',1.),('tvd','TVD','FT',.3048)]:
        curves.append({'mnemonic':mnemonic,'unit':unit,'data':[row[key]/factor for row in points]})
    curves.extend([{'mnemonic':'GR','unit':'API','description':'simulated curve A','data':list(range(103))},
                   {'mnemonic':'GR','unit':'API','description':'simulated curve B','data':[None]*103}])
    raw=write_log({'well':[{'mnemonic':'WELL','value':'F-1 A'}],'curves':curves})
    source=tmp_path/'F-1_A.las';source.write_bytes(raw)
    inspected=inspect_document(source);assert len(inspected['trajectories'])==1
    extraction=inspected['trajectories'][0]
    # Change an existing measurement, remove one depth and append a new depth.
    revised=[dict(row) for row in points if row['md']!=points[5]['md']]
    revised[10]['inclination']+=.125
    revised.append(dict(points[-1],md=3700.,inclination=45.,north=points[-1]['north']+1))
    output,name,mime=export_source_document(raw,source.name,revised,extraction)
    assert name==source.name and mime=='text/plain'
    log=lasio.read(io.StringIO(output.decode()))
    assert log.curves.DEPT.unit=='FT' and log.curves.INC.unit=='RAD'
    np.testing.assert_allclose(log['DEPT']*.3048,[r['md'] for r in revised],rtol=0,atol=1e-9)
    assert log['INC'][10]*180/math.pi==pytest.approx(revised[10]['inclination'])
    assert log['GR:1'][4]==4 and log['GR:1'][5]==6 and np.isnan(log['GR:1'][-1])
    assert np.isnan(log['GR:2']).all()
    restored=import_data(output,'las')
    np.testing.assert_allclose([[r.md,r.inclination,r.azimuth,r.north,r.east,r.tvd] for r in restored],
        [[r[k] for k in ('md','inclination','azimuth','north','east','tvd')] for r in revised],rtol=0,atol=1e-8)


def test_las_original_format_export_does_not_fall_back_to_old_bytes(tmp_path):
    raw=write_log({'curves':[{'mnemonic':'DEPT','unit':'M','data':[100.,101.]},
        {'mnemonic':'INC','unit':'DEG','data':[1.,2.]},{'mnemonic':'AZI','unit':'DEG','data':[3.,4.]}]})
    source=tmp_path/'survey.las';source.write_bytes(raw)
    extraction=inspect_document(source)['trajectories'][0]
    output,_,_=export_source_document(raw,source.name,[{'md':100.,'inclination':8.,'azimuth':9.},
        {'md':101.,'inclination':10.,'azimuth':11.}],extraction)
    assert output!=raw
    assert [s.inclination for s in import_data(output,'las')]==[8.,10.]


def test_ambiguous_survey_curve_is_rejected_and_header_newlines_are_not_injected():
    raw=write_log({'curves':[{'mnemonic':'DEPT','unit':'M','data':[0.,1.]},
        {'mnemonic':'INC','unit':'DEG','data':[1.,2.]},{'mnemonic':'INC','unit':'DEG','data':[3.,4.]},
        {'mnemonic':'AZI','unit':'DEG','data':[5.,6.]}]})
    with pytest.raises(ValueError,match='重复'):import_data(raw,'las')
    with pytest.raises(ValueError,match='换行'):
        write_log({'well':[{'mnemonic':'WELL','value':'F-1\n~Ascii'}],
                   'curves':[{'mnemonic':'DEPT','unit':'M','data':[1.]}]})
