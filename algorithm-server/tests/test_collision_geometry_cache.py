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
    monkeypatch.setattr(cache,'MAX_POINTS',10);monkeypatch.setattr(cache,'MAX_ENTRIES',2)
    for i in range(100):
        cache.resolve(survey(i),_stations)
        assert cache._points<=10 and len(cache._entries)<=2
    with pytest.raises(HTTPException):cache.resolve(survey(1,stations=False),_stations)
    assert len(cache.resolve(survey(99,stations=False),_stations))==3
