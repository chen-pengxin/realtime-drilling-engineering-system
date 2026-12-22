"""Bounded summaries for exactly unchanged, fully persisted scan inputs."""
from app.shared.runtime_configuration import get as runtime_value
from collections import OrderedDict
import hashlib
import os
from threading import RLock
import orjson

_entries=OrderedDict()
_lock=RLock()
_bytes=0


def key(payload,neighbors):
    from .geometry_cache import digest
    from .collision_policy import SF_POLICY_VERSION
    raw=payload.model_dump(exclude={'neighbors','known_profile_blocks','input_versions','evaluation_context'})
    # Hash resolved geometry as well: an evicted/restarted geometry cache or
    # an internal caller reusing an ID must never revive an older summary.
    raw['sf_policy_version']=SF_POLICY_VERSION
    raw['neighbors']=[]
    for item,(_,_,stations) in zip(payload.neighbors,neighbors):
        row=item.model_dump(exclude={'stations','geometry_f64le_zlib'})
        row['geometry_digest']=digest(item.geometry_key,stations)
        raw['neighbors'].append(row)
    return hashlib.sha256(os.getenv('DRILLING_SCAN_CACHE','data/native_scan_cache.sqlite3').encode()+orjson.dumps(raw,option=orjson.OPT_SORT_KEYS)).hexdigest()


def read(cache_key,known):
    with _lock:
        hit=_entries.get(cache_key)
        if hit is None or not hit[1].issubset(known):return None
        _entries.move_to_end(cache_key)
        # A caller owns its returned maps. Mutating a response never changes
        # the summary held for another request or browser.
        return orjson.loads(hit[0])


def put(cache_key,result):
    global _bytes
    if result.get('status')!='COMPLETED':return
    raw=orjson.dumps({k:v for k,v in result.items() if k not in ('profile_block_data','pairs')})
    if len(raw)>(runtime_value('collision.networkMiB')*1024*1024):return
    manifest=frozenset(b['key'] for p in result['results'] for b in p.get('profile_blocks',[]))
    with _lock:
        previous=_entries.pop(cache_key,None)
        if previous:_bytes-=len(previous[0])
        _entries[cache_key]=(raw,manifest);_bytes+=len(raw)
        while len(_entries)>runtime_value('collision.networkEntries') or _bytes>(runtime_value('collision.networkMiB')*1024*1024):
            _,old=_entries.popitem(last=False);_bytes-=len(old[0])
