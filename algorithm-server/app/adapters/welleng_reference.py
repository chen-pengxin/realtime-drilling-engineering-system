"""Expose the installed welleng uncertainty and geomagnetic implementations."""
from __future__ import annotations

import math
import json
import time
from collections import OrderedDict
from threading import RLock

_cache=OrderedDict()
_cache_lock=RLock()

def service_config(raw=None):
    raw=raw or {}
    if raw.get('source','local') not in ('local','auto') or raw.get('endpoint'):
        raise ValueError('内网部署仅允许本地地磁模型，不允许外部API或服务地址')
    result={'source':'local','model':raw.get('model','auto'),'cacheTtlSeconds':float(raw.get('cacheTtlSeconds',86400))}
    if result['model'] not in ('auto','wmm','igrf'):raise ValueError('地磁参考模型无效')
    if not math.isfinite(result['cacheTtlSeconds']) or not 0<=result['cacheTtlSeconds']<=31536000:raise ValueError('地磁缓存有效期超出范围')
    return result


def geomagnetic(payload: dict) -> dict:
    started=time.perf_counter()
    config=service_config(payload.get('service'))
    from welleng.geomag import lookup_field, wmm_validity
    if (payload.get('latitude') is None or payload.get('longitude') is None
            or all(payload.get(key) is not None for key in ('crs','wellhead_east','wellhead_north'))):
        from pyproj import CRS, Transformer
        crs=str(payload.get('crs') or '')
        if not crs.upper().startswith('EPSG:'):
            raise ValueError('当前版本缺少井位经纬度或可转换的井口坐标')
        if payload.get('wellhead_east') is None or payload.get('wellhead_north') is None:
            raise ValueError('当前版本缺少井口横纵坐标')
        source=CRS.from_user_input(crs)
        longitude,latitude=Transformer.from_crs(source,4326,always_xy=True).transform(float(payload['wellhead_east']),float(payload['wellhead_north']))
    else:
        latitude = float(payload["latitude"]); longitude = float(payload["longitude"])
    altitude = float(payload.get("altitude", 0))
    if not all(math.isfinite(x) for x in (latitude, longitude, altitude)) or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("经纬度超出有效范围")
    if not -20000 <= altitude <= 100000:
        raise ValueError("高程超出有效范围")
    model=payload.get('model') or config['model']
    if model=='auto':
        year=int(str(payload.get('date') or __import__('datetime').date.today().isoformat())[:4])
        model='wmm' if 2025<=year<2030 else 'igrf'
    if model not in {"wmm", "igrf"}:
        raise ValueError("不支持的地磁模型")
    source=payload.get('source',config['source'])
    if source not in ('local','auto'):raise ValueError('内网部署禁止外部地磁API')
    source='local';key=json.dumps([latitude,longitude,altitude,payload.get('date'),model,source,config],sort_keys=True)
    with _cache_lock:
        hit=_cache.get(key)
        if hit and time.monotonic()-hit[0]<config['cacheTtlSeconds']:return {**hit[1],'cache_hit':True,'elapsed_ms':(time.perf_counter()-started)*1000}
    try:
        if model == 'igrf':
            from .igrf_reference import field
            result = field(latitude, longitude, altitude, str(payload['date']))
        else:
            result = lookup_field(latitude, longitude, altitude=altitude, date=payload.get('date'),
                                  source='local', model='wmm')
    except Exception as exc:
        raise ValueError('本地地磁计算失败，请检查日期与已安装系数的有效期：'+str(exc)) from exc
    fields = result.get("field-value", {})
    output={"latitude": latitude, "longitude": longitude, "altitude": altitude,
            "date": payload.get("date"), "model": result.get("model_name", model),
            "source": result.get("source", "local"), "local_validity": [1900,2030] if result.get('source')=='local-igrf' else list(wmm_validity()),
            "total_intensity_nt": fields.get("total-intensity", {}).get("value"),
            "dip_deg": fields.get("inclination", {}).get("value"),
            "declination_deg": fields.get("declination", {}).get("value"), "reference": result,'service':config,'cache_hit':False,'elapsed_ms':(time.perf_counter()-started)*1000}
    if not all(isinstance(output[k],(float,int)) and math.isfinite(output[k]) for k in ('total_intensity_nt','dip_deg','declination_deg')):raise ValueError('地磁服务没有返回完整的磁场参考值')
    with _cache_lock:
        _cache[key]=(time.monotonic(),output)
        while len(_cache)>512:_cache.popitem(last=False)
    return output

