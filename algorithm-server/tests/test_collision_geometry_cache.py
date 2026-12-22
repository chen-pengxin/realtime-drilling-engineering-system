from app.shared import runtime_configuration
import hashlib
import pytest
from fastapi import HTTPException
from app.main import _stations
from app.schemas import CollisionNeighborInput
from app.tasks.anticollision import geometry_cache as cache

def survey(key,offset=0,stations=True):
    value=dict(well_id=1,survey_version_id=2,geometry_key=hashlib.sha256(str(key).encode()).hexdigest(),canonical_coordinates=True)
    if stations:value['stations']=[dict(md=md,inclination=0,azimuth=0,north=offset,east=0,tvd=md) for md in range(3)]
    return CollisionNeighborInput(**value)

def test_geometry_cache_miss_is_explicit_and_changed_geometry_is_rejected(monkeypatch):
    monkeypatch.setattr(cache,'_entries',cache.OrderedDict());monkeypatch.setattr(cache,'_points',0)
    with pytest.raises(HTTPException) as error:cache.resolve(survey(1,stations=False),_stations)
    assert error.value.status_code==409
    rows=cache.resolve(survey(1),_stations)
    assert cache.resolve(survey(1,stations=False),_stations) is rows
    with pytest.raises(HTTPException) as error:cache.resolve(survey(1,offset=10),_stations)
    assert error.value.status_code==422

def test_geometry_cache_obeys_station_and_entry_limits(monkeypatch):
    monkeypatch.setattr(cache,'_entries',cache.OrderedDict());monkeypatch.setattr(cache,'_points',0)
    monkeypatch.setitem(runtime_configuration._values,'collision.geometryPoints',10);monkeypatch.setitem(runtime_configuration._values,'collision.geometryEntries',2)
    for i in range(100):
        cache.resolve(survey(i),_stations)
        assert cache._points<=10 and len(cache._entries)<=2
    with pytest.raises(HTTPException):cache.resolve(survey(1,stations=False),_stations)
    assert len(cache.resolve(survey(99,stations=False),_stations))==3


def packed(rows):
    import base64,struct,zlib
    raw=b''.join(struct.pack('<6d',*(row[k] for k in ('md','inclination','azimuth','north','east','tvd'))) for row in rows)
    return base64.b64encode(zlib.compress(raw,1)).decode()


def test_compressed_geometry_preserves_coordinates_dogleg_and_cache_identity(monkeypatch):
    monkeypatch.setattr(cache,'_entries',cache.OrderedDict());monkeypatch.setattr(cache,'_points',0)
    source=survey('wire').model_dump();source['stations'][1].update(inclination=20,azimuth=359.5,north=-6.12,east=435052.248)
    expected=cache.resolve(CollisionNeighborInput(**source),_stations)
    encoded=packed(source.pop('stations'));source['geometry_f64le_zlib']=encoded
    assert cache.resolve(CollisionNeighborInput(**source),_stations) is expected
    source['geometry_key']=None
    assert cache.resolve(CollisionNeighborInput(**source),_stations)==expected


def test_immutable_geometry_reuses_numeric_source_without_reusing_changed_model(monkeypatch):
    import numpy as np
    from dataclasses import replace
    from app.tasks.anticollision import evaluation
    monkeypatch.setattr(cache,'_entries',cache.OrderedDict());monkeypatch.setattr(cache,'_points',0)
    rows=cache.resolve(survey('source'),_stations)
    calls=[];build=evaluation._preparation_source
    def observed(stations):
        calls.append(len(stations));return build(stations)
    monkeypatch.setattr(evaluation,'_preparation_source',observed)
    model=evaluation.ErrorModelConfig()
    first=evaluation._prepare(rows,1.,model)
    assert evaluation._prepare(rows,10.,model) is first
    changed=evaluation._prepare(rows,1.,replace(model,model_version='constant_covariance',
        settings={'uncertainty_model':{'type':'constant_covariance','cov_nev_m2':np.eye(3).tolist()}}))
    assert not np.array_equal(first[4]['covariance_nev_m2'],changed[4]['covariance_nev_m2'])
    assert calls==[len(rows)]
    assert not rows._source[0].flags.writeable
    # A caller-owned list may be edited; it never enters the identity shortcut.
    mutable=list(rows);original=evaluation._prepare(mutable,1.,model)
    mutable[-1]=replace(mutable[-1],east=10.)
    assert evaluation._prepare(mutable,1.,model) is not original
    assert len(calls)==3


@pytest.mark.parametrize('case',['base64','truncated','nonfinite','decreasing','oversized','trailing'])
def test_bad_compressed_geometry_is_rejected_before_evaluation(monkeypatch,case):
    import base64,zlib
    rows=survey('invalid').model_dump()['stations']
    if case=='nonfinite':rows[1]['north']=float('nan')
    if case=='decreasing':rows[1]['md']=0
    encoded=packed(rows)
    if case=='base64':encoded='!!invalid'
    if case=='truncated':encoded=base64.b64encode(zlib.compress(b'12345')).decode()
    if case=='oversized':monkeypatch.setitem(runtime_configuration._values,'collision.geometryPoints',2)
    if case=='trailing':encoded=base64.b64encode(base64.b64decode(encoded)+b'extra').decode()
    with pytest.raises(HTTPException) as error:cache.decode(encoded)
    assert error.value.status_code==422
