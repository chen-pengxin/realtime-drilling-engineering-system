"""Lossless neighbor transport using the collision service's six-column format."""
import base64
import zlib
import numpy as np


def compact_obstacles(payload):
    result=dict(payload)
    neighbors=[]
    for source in payload.get('obstacles',[]):
        row=dict(source)
        stations=row.get('stations') or []
        if row.get('canonical_coordinates') and len(stations)>=32:
            values=np.asarray([[s[k] for k in ('md','inclination','azimuth','north','east','tvd')] for s in stations],dtype='<f8')
            if not np.isfinite(values).all():
                raise ValueError('邻井归算坐标必须是有限数')
            row['geometry_f64le_zlib']=base64.b64encode(zlib.compress(values.tobytes(),level=1)).decode('ascii')
            row['stations']=[]
        neighbors.append(row)
    result['obstacles']=neighbors
    return result
