"""IGRF14 coefficients with the existing welleng spherical harmonic basis.

Coefficients: IAGA IGRF14, https://doi.org/10.5281/zenodo.14012302,
SHC copy distributed by ppigrf 2.1.0 (MIT). No pandas date arithmetic is used.
"""
from datetime import date
from functools import lru_cache
from pathlib import Path
import math
import numpy as np


@lru_cache(maxsize=1)
def coefficients():
    lines=[line for line in Path(__file__).with_name('data').joinpath('IGRF14.shc').read_text().splitlines() if line.strip() and not line.startswith('#')]
    years=np.array([float(x) for x in lines[1].split()])
    rows=[line.split() for line in lines[2:]]
    return years,[(int(row[0]),int(row[1]),np.array([float(x) for x in row[2:]])) for row in rows]


def field(latitude, longitude, altitude, iso_date):
    from welleng.geomag import _schmidt_legendre
    day=date.fromisoformat(iso_date)
    year=day.year+(day-date(day.year,1,1)).days/(date(day.year+1,1,1)-date(day.year,1,1)).days
    years,rows=coefficients()
    if not years[0]<=year<=years[-1]:raise ValueError('IGRF14参考日期须在1900～2030年有效期内')
    g=np.zeros((14,14));h=np.zeros((14,14))
    for n,m,values in rows:(g if m>=0 else h)[n,abs(m)]=np.interp(year,years,values)
    lat,lon=math.radians(latitude),math.radians(longitude)
    # WGS84 geodetic location -> geocentric radius/colatitude, metres.
    e2=(1/298.257223563)*(2-1/298.257223563)
    rc=6378137/math.sqrt(1-e2*math.sin(lat)**2)
    p=(rc+altitude)*math.cos(lat);z=(rc*(1-e2)+altitude)*math.sin(lat)
    radius=math.hypot(p,z);theta=math.atan2(p,z)
    P,dP=_schmidt_legendre(theta,13)
    Br=Bt=Bp=0.
    for n in range(1,14):
        factor=(6371200/radius)**(n+2)
        for m in range(n+1):
            value=g[n,m]*math.cos(m*lon)+h[n,m]*math.sin(m*lon)
            derivative=-g[n,m]*math.sin(m*lon)+h[n,m]*math.cos(m*lon)
            Br+=factor*(n+1)*value*P[n,m]
            Bt-=factor*value*dP[n,m]
            Bp-=factor*m*derivative*P[n,m]/max(math.sin(theta),1e-12)
    psi=math.pi/2-lat-theta
    north=-Bt*math.cos(psi)+Br*math.sin(psi)
    east=Bp
    down=-Bt*math.sin(psi)-Br*math.cos(psi)
    horizontal=math.hypot(north,east)
    return {'source':'local-igrf','model_name':'IGRF14','field-value':{
        'total-intensity':{'value':math.hypot(horizontal,down),'units':'nT'},
        'declination':{'value':math.degrees(math.atan2(east,north)),'units':'deg'},
        'inclination':{'value':math.degrees(math.atan2(down,horizontal)),'units':'deg'},
        'north-intensity':{'value':north,'units':'nT'},'east-intensity':{'value':east,'units':'nT'},'vertical-intensity':{'value':down,'units':'nT'}}}
