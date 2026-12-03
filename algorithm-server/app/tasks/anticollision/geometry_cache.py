"""Bounded immutable neighbor geometry; a miss requests a complete safe retry."""
from collections import OrderedDict
from threading import RLock
from fastapi import HTTPException

_entries=OrderedDict()
_lock=RLock()
_points=0
MAX_POINTS=200_000
MAX_ENTRIES=256

def resolve(item,read):
    global _points
    key=item.geometry_key
    if not key:return read(item)
    supplied=tuple(read(item)) if item.stations else None
    with _lock:
        hit=_entries.get(key)
        if hit is not None:
            if supplied is not None and supplied!=hit:raise HTTPException(422,detail='邻井轨迹版本或计算基准变化，不能复用原缓存标识')
            _entries.move_to_end(key)
            return hit
    if not item.stations:raise HTTPException(409,detail='COLLISION_GEOMETRY_CACHE_MISS')
    rows=supplied
    if len(rows)<=MAX_POINTS:
        with _lock:
            old=_entries.pop(key,None)
            if old is not None:_points-=len(old)
            _entries[key]=rows;_points+=len(rows)
            while len(_entries)>MAX_ENTRIES or _points>MAX_POINTS:
                _,old=_entries.popitem(last=False);_points-=len(old)
    return rows
