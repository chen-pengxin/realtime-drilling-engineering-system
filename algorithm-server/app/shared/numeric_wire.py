"""Lossless arrays for internal numerical HTTP contracts (never pickle)."""
import base64
import math
import zlib
import numpy as np


def encode(value):
    if isinstance(value,np.ndarray):
        array=np.ascontiguousarray(value,dtype='<f8')
        return {'$f64':base64.b64encode(zlib.compress(array.tobytes(),1)).decode('ascii'),'shape':list(array.shape)}
    if isinstance(value,np.generic):return value.item()
    if isinstance(value,dict):return {k:encode(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [encode(v) for v in value]
    return value


def decode(value):
    if isinstance(value,dict) and '$f64' in value:
        shape=value['shape']
        if not isinstance(shape,list) or len(shape)>4 or any(not isinstance(n,int) or n<0 for n in shape):raise ValueError('数值数组维度无效')
        size=math.prod(shape)*8
        if size>64*1024*1024:raise ValueError('数值数组超出传输上限')
        unpack=zlib.decompressobj();raw=unpack.decompress(base64.b64decode(value['$f64'],validate=True),size+1)
        if len(raw)!=size or not unpack.eof or unpack.unused_data or unpack.unconsumed_tail:raise ValueError('数值数组长度不匹配')
        return np.frombuffer(raw,dtype='<f8').reshape(shape)
    if isinstance(value,dict):return {k:decode(v) for k,v in value.items()}
    if isinstance(value,list):return [decode(v) for v in value]
    return value
