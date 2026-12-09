"""SY/T 5435-2012 coordinate, projection and target-entry calculations."""
import math
import numpy as np
from functools import lru_cache
from .min_curvature import interpolate_segment, tangent


def meridian_convergence_geodetic(latitude, longitude_delta, eccentricity_squared):
    b,l=map(math.radians,(latitude,longitude_delta));t=math.tan(b)
    eta2=eccentricity_squared/(1-eccentricity_squared)*math.cos(b)**2
    return math.degrees(math.sin(b)*l*(1+(1+3*eta2+2*eta2**2)*math.cos(b)**2*l*l/3+(2-t*t)*math.cos(b)**4*l**4/15))


def meridian_convergence_grid(footpoint_latitude, easting_from_central, semi_major_axis, eccentricity_squared):
    b=math.radians(footpoint_latitude);t=math.tan(b);eta2=eccentricity_squared/(1-eccentricity_squared)*math.cos(b)**2
    n=semi_major_axis/math.sqrt(1-eccentricity_squared*math.sin(b)**2);q=easting_from_central/n
    return math.degrees(q*t*(1-q*q*(1+t*t-eta2-2*eta2**2)/3+q**4*(2+5*t*t+3*t**4)/15))


def horizontal_increment(a,b):
    """Spatial-circle horizontal length, §5.5.2 (21); angles in radians."""
    i0,i1=map(math.radians,(a.inclination,b.inclination))
    t0,t1=tangent(a.inclination,a.azimuth),tangent(b.inclination,b.azimuth)
    bend=math.atan2(float(np.linalg.norm(np.cross(t0,t1))),float(t0@t1));length=b.md-a.md
    if bend<1e-10:return length*math.sin(i0)
    da=math.radians((b.azimuth-a.azimuth+180)%360-180)
    ratio=1. if abs(da)<1e-10 else (da/2)/math.tan(da/2)
    return length/bend*math.tan(bend/2)*ratio*(math.sin(i0)+math.sin(i1))


def position(station):return np.array([station.north,station.east,station.tvd],float)


def station_at(stations,md):
    for s in stations:
        if abs(s.md-md)<1e-7:return s
    for a,b in zip(stations,stations[1:]):
        if a.md<md<b.md:return interpolate_segment(a,b,md)
    raise ValueError('计算点不在轨迹覆盖范围内')


@lru_cache(maxsize=16)
def _arc_arrays(stations):
    md=np.array([s.md for s in stations]);p=np.array([position(s) for s in stations])
    t=np.array([tangent(s.inclination,s.azimuth) for s in stations])
    beta=np.arctan2(np.linalg.norm(np.cross(t[:-1],t[1:]),axis=1),np.einsum('ij,ij->i',t[:-1],t[1:]))
    radius=np.divide(np.diff(md),beta,out=np.zeros_like(beta),where=beta>1e-10)
    normals=np.divide(t[1:]-np.cos(beta)[:,None]*t[:-1],np.sin(beta)[:,None],out=np.zeros_like(t[:-1]),where=beta[:,None]>1e-10)
    return md,p,t,beta,radius,normals


def _projection_roots(stations,point,mode):
    md,p,t,beta,radius,normals=_arc_arrays(tuple(stations));delta=point-p[:-1]
    # Straight intervals are analytic; curved intervals retain every real root.
    roots=[];curved=beta>1e-10
    for j in np.flatnonzero(~curved):
        direction=t[j].copy()
        if mode=='horizontal':direction[2]=0
        den=float(t[j]@direction)
        if den<1e-14:
            # A vertical design has no unique horizontal tangent. Use its
            # normal-plane point; horizontal displacement remains explicit.
            distance=float(delta[j]@t[j])
        else:distance=float(delta[j]@direction)/den
        if -1e-8<=distance<=md[j+1]-md[j]+1e-8:roots.append(float(md[j]+np.clip(distance,0,md[j+1]-md[j])))
    indices=np.flatnonzero(curved)
    if not len(indices):return roots
    ta,na=t[indices],normals[indices];ra=radius[indices]
    if mode=='normal':
        aa=np.einsum('ij,ij->i',delta[indices],ta)
        bb=np.einsum('ij,ij->i',delta[indices],na)-ra
        for k,j in enumerate(indices):
            base=math.atan2(-aa[k],bb[k])
            for theta in (base-math.pi,base,base+math.pi):
                if -1e-10<=theta<=beta[j]+1e-10:roots.append(float(md[j]+np.clip(theta,0,beta[j])*ra[k]))
        return roots
    # Substitute u=tan(theta/2). The horizontal projection equation is a
    # quartic, so all real roots can be found without fixed sampling gaps.
    for k,j in enumerate(indices):
        d=delta[j,:2];t0=ta[k,:2];n0=na[k,:2];r=ra[k]
        q=np.array([d,-2*r*t0,d-2*r*n0]);v=np.array([t0,2*n0,-t0])
        coefficients=sum((np.convolve(q[:,axis],v[:,axis]) for axis in (0,1)))
        if np.max(np.abs(coefficients))<1e-10:
            roots.extend([float(md[j]),float(md[j+1])]);continue
        for u in np.polynomial.polynomial.polyroots(coefficients):
            if abs(u.imag)>1e-7:continue
            theta=2*math.atan(float(u.real))
            if -1e-10<=theta<=beta[j]+1e-10:roots.append(float(md[j]+np.clip(theta,0,beta[j])*r))
    return roots


def comparison_point(design,point,mode='normal',previous_md=None,extend=True):
    p=position(point);roots=_projection_roots(design,p,mode)
    if roots:
        md=min(roots,key=lambda md:abs(md-previous_md) if previous_md is not None else np.linalg.norm(position(station_at(design,md))-p))
        return station_at(design,md),False
    if not extend:raise ValueError('设计轨道内没有对应投影点')
    candidates=[]
    for s,sign in ((design[0],-1),(design[-1],1)):
        direction=tangent(s.inclination,s.azimuth);d=direction.copy()
        if mode!='normal':d[2]=0
        denominator=float(direction@d)
        if denominator<1e-14:d=direction;denominator=1.
        distance=float((p-position(s))@d)/denominator
        if distance*sign>=-1e-8:
            from dataclasses import replace
            xyz=position(s)+distance*direction
            candidates.append(replace(s,md=s.md+distance,north=xyz[0],east=xyz[1],tvd=xyz[2]))
    if not candidates:raise ValueError('设计轨道及端部趋势线没有对应投影点')
    return min(candidates,key=lambda s:np.linalg.norm(position(s)-p)),True


def horizontal_length_at(design,md):
    total=0.
    if md<design[0].md:return (md-design[0].md)*math.sin(math.radians(design[0].inclination))
    for a,b in zip(design,design[1:]):
        if md>=b.md:total+=horizontal_increment(a,b)
        else:return total+horizontal_increment(a,interpolate_segment(a,b,md))
    return total+(md-design[-1].md)*math.sin(math.radians(design[-1].inclination))


def target_basis(normal_inclination_deg,normal_azimuth_deg):
    i,a=map(math.radians,(normal_inclination_deg,normal_azimuth_deg))
    return np.array([[math.cos(i)*math.cos(a),math.cos(i)*math.sin(a),-math.sin(i)],[-math.sin(a),math.cos(a),0.],[math.sin(i)*math.cos(a),math.sin(i)*math.sin(a),math.cos(i)]])


def target_entry(stations,center,normal_inclination_deg,normal_azimuth_deg,preferred_md=None):
    matrix=target_basis(normal_inclination_deg,normal_azimuth_deg);center=np.asarray(center,float)
    mds,positions,tangents,bends,radii,normals=_arc_arrays(tuple(stations));roots=[]
    for j,(a,b) in enumerate(zip(stations,stations[1:])):
        c=float((positions[j]-center)@matrix[2]);t=float(tangents[j]@matrix[2])
        if bends[j]<1e-10:
            if abs(t)<1e-12:
                if abs(c)<1e-8:roots.extend([a.md,b.md])
            else:
                distance=-c/t
                if -1e-8<=distance<=b.md-a.md+1e-8:roots.append(a.md+float(np.clip(distance,0,b.md-a.md)))
            continue
        r=radii[j];n=float(normals[j]@matrix[2]);aa=r*t;bb=-r*n;constant=c+r*n
        amplitude=math.hypot(aa,bb)
        if amplitude<1e-12:
            if abs(constant)<1e-8:roots.extend([a.md,b.md])
            continue
        value=-constant/amplitude
        if abs(value)>1+1e-12:continue
        angle=math.asin(float(np.clip(value,-1,1)));phase=math.atan2(bb,aa)
        for base in (angle-phase,math.pi-angle-phase):
            for turn in (-2*math.pi,0,2*math.pi):
                theta=base+turn
                if -1e-10<=theta<=bends[j]+1e-10:roots.append(a.md+float(np.clip(theta,0,bends[j]))*r)
    if not roots:return {'status':'NO_INTERSECTION','entry':None}
    md=min(roots,key=lambda md:abs(md-preferred_md) if preferred_md is not None else np.linalg.norm(position(station_at(stations,md))-center))
    entry=station_at(stations,md);x,y,z=matrix@(position(entry)-center)
    return {'status':'INTERSECTION','entry':entry.to_dict(),'longitudinal_deviation_m':float(x),'lateral_deviation_m':float(y),'normal_deviation_m':float(z),'vertical_deviation_m':float(entry.tvd-center[2]),'target_distance_m':math.hypot(x,y),'scan_angle_deg':math.degrees(math.atan2(y,x))%360}


def reference_convergence(reference):
    supplied=reference.get('meridian_convergence')
    if supplied is not None:
        result=float(supplied)
        if not math.isfinite(result) or abs(result)>180:raise ValueError('子午线收敛角无效')
        return result
    if all(reference.get(k) is not None for k in ('footpoint_latitude','easting_from_central','semi_major_axis','eccentricity_squared')):
        return meridian_convergence_grid(*(float(reference[k]) for k in ('footpoint_latitude','easting_from_central','semi_major_axis','eccentricity_squared')))
    if all(reference.get(k) is not None for k in ('latitude','longitude','central_meridian','eccentricity_squared')):
        return meridian_convergence_geodetic(float(reference['latitude']),float(reference['longitude'])-float(reference['central_meridian']),float(reference['eccentricity_squared']))
    if reference.get('crs'):
        if any(reference.get(k) is None for k in ('origin_east','origin_north')):
            raise ValueError('按投影坐标归算子午线收敛角需要井口北坐标和东坐标')
        from pyproj import CRS,Transformer,Proj
        crs=CRS.from_user_input(reference['crs'])
        if not crs.is_projected:raise ValueError('轨迹归算要求投影或明确局部坐标基准')
        lon,lat=Transformer.from_crs(crs,crs.geodetic_crs,always_xy=True).transform(float(reference['origin_east']),float(reference['origin_north']))
        operation=crs.coordinate_operation
        params={p.name.lower():p.value for p in operation.params}
        central=params.get('longitude of natural origin',params.get('longitude of false origin'))
        if 'transverse mercator' in operation.method_name.lower() and central is not None:
            ellipsoid=crs.ellipsoid;e2=1-(ellipsoid.semi_minor_metre/ellipsoid.semi_major_metre)**2
            return meridian_convergence_geodetic(lat,lon-central,e2)
        return float(Proj(crs).get_factors(lon,lat).meridian_convergence)
    if reference.get('north_reference','GRID_NORTH')!='GRID_NORTH':raise ValueError('非网格北测斜需要明确子午线收敛角或可归算坐标')
    return 0.
