"""Bounded immutable neighbor geometry; a miss requests a complete safe retry."""
from app.shared.runtime_configuration import get as runtime_value
from collections import OrderedDict
from threading import RLock
from fastapi import HTTPException
import hashlib
import orjson
import base64
import zlib
import numpy as np

_entries=OrderedDict()
_lock=RLock()
_points=0


class _StationTuple(tuple):
    """Immutable validated stations with one bounded numerical source matrix.

    The matrix has six float64 columns (48 bytes per cached station); it shares
    this tuple's existing geometryPoints/geometryEntries limits and lifetime.
    Model-dependent covariance is retained only in the prepared-data LRU.
    """
    def __new__(cls,rows):
        value=super().__new__(cls,rows)
        value._source=None;value._source_lock=RLock()
        return value

    def preparation_source(self,build):
        with self._source_lock:
            if self._source is None:self._source=build(self)
            return self._source


def _digest(rows):
    return hashlib.sha256(orjson.dumps([[float(getattr(s,k)) for k in ('md','inclination','azimuth','north','east','tvd')] for s in rows])).hexdigest()

def digest(key,rows):
    with _lock:
        entry=_entries.get(key)
        if entry is not None and entry[0] is rows:return entry[1]
    return _digest(rows)

def resolve(item,read):
    global _points
    key=item.geometry_key
    packed=item.geometry_f64le_zlib
    supplied=_StationTuple(decode(packed)) if packed is not None else _StationTuple(read(item)) if item.stations else None
    if not key:return supplied if supplied is not None else read(item)
    with _lock:
        entry=_entries.get(key)
        if entry is not None:
            hit=entry[0]
            if supplied is not None and supplied!=hit:raise HTTPException(422,detail='邻井轨迹版本或计算基准变化，不能复用原缓存标识')
            _entries.move_to_end(key)
            return hit
    if supplied is None:raise HTTPException(409,detail='COLLISION_GEOMETRY_CACHE_MISS')
    rows=supplied
    if len(rows)<=runtime_value('collision.geometryPoints'):
        with _lock:
            old=_entries.pop(key,None)
            if old is not None:_points-=len(old[0])
            _entries[key]=(rows,_digest(rows));_points+=len(rows)
            while len(_entries)>runtime_value('collision.geometryEntries') or _points>runtime_value('collision.geometryPoints'):
                _,old=_entries.popitem(last=False);_points-=len(old[0])
    return rows


def decode(encoded):
    """Bound expansion before allocation; all normal survey validation still applies."""
    from app.shared.trajectory.min_curvature import canonical_station_values
    try:
        compressed=base64.b64decode(encoded,validate=True)
        decoder=zlib.decompressobj()
        raw=decoder.decompress(compressed,runtime_value('collision.geometryPoints')*48+1)
        if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or not raw or len(raw)%48 or len(raw)>runtime_value('collision.geometryPoints')*48:
            raise ValueError('invalid compressed geometry size')
        return canonical_station_values(np.frombuffer(raw,dtype='<f8').reshape(-1,6))
    except (ValueError,zlib.error) as error:
        raise HTTPException(422,detail='邻井压缩轨迹无效：须为有限数、递增MD及完整的六列归算坐标') from error
