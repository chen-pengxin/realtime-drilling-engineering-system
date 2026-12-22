"""Target-centred engineering regions; N/E solver bounds are private compatibility inputs."""
import math
import numpy as np

def value(target,key,default=None):
    return target.get(key,default) if isinstance(target,dict) else getattr(target,key,default)

def kind(target):return str(value(target,'kind','CIRCLE')).upper()

def basis(target):
    a=math.radians(float(value(target,'axis_azimuth_deg',0) or 0))
    return np.array([[math.cos(a),math.sin(a),0],[-math.sin(a),math.cos(a),0],[0,0,1.]])

def normal(target):
    dip=math.radians(float(value(target,'dip_angle',0) or 0));a=math.radians(float(value(target,'dip_direction',0) or 0))
    # TVD is positive down: along the dip direction the plane gets deeper.
    return np.array([-math.sin(dip)*math.cos(a),-math.sin(dip)*math.sin(a),math.cos(dip)])

def half_extents(target):
    return np.array([value(target,'longitudinal_tolerance_m') or value(target,'tolerance_north',.5),
                     value(target,'lateral_tolerance_m') or value(target,'tolerance_east',.5),
                     value(target,'vertical_tolerance_m') or value(target,'tolerance_tvd',.5)],float)

def bounding_radius(target,fallback):
    if kind(target) in ('BOX','RECTANGLE'):return float(np.linalg.norm(half_extents(target)))
    return float(value(target,'radius_m') or value(target,'radius') or fallback)


def plane_intersection(start,direction,target):
    """Intersect the forward terminal tangent with the declared target plane.

    The stored disk radius and legacy plane_tolerance_m are not acceptance
    tolerances. Only floating-point roundoff is used to detect a coplanar ray.
    """
    start=np.asarray(start,float);direction=np.asarray(direction,float)
    center=np.array([value(target,k) for k in ('north','east','tvd')],float)
    length=float(np.linalg.norm(direction))
    if not np.isfinite(np.r_[start,direction,center]).all() or length==0:
        return dict(status='INVALID_DIRECTION',point=None,extension_m=None)
    direction=direction/length;n=normal(target);delta=center-start
    den=float(n@direction);distance=float(n@delta)
    roundoff=8*np.finfo(float).eps*max(1.,float(np.max(np.abs(np.r_[center,start]))))
    # Classify plane distance before dividing by the tangent's normal
    # component. A grazing tangent otherwise amplifies coordinate roundoff
    # into an apparent backward intersection at an exact endpoint.
    if abs(distance)<=roundoff:distance=0.
    if abs(den)<=1e-12:
        if abs(distance)>roundoff:return dict(status='PARALLEL',point=None,extension_m=None)
        along=max(0.,float(delta@direction))
    else:
        along=distance/den
        if along < -roundoff:return dict(status='BEHIND',point=None,extension_m=along)
        along=max(0.,along)
    point=start+along*direction
    return dict(status='INTERSECTION',point=point,extension_m=along,
                distance_m=float(np.linalg.norm(point-center)))


def circle_audit(row,target,tolerance):
    """Public audit shared by final results and interrupted candidates."""
    inc,azi=map(math.radians,(row['inclination'],row['azimuth']))
    direction=[math.sin(inc)*math.cos(azi),math.sin(inc)*math.sin(azi),math.cos(inc)]
    hit=plane_intersection([row[k] for k in ('north','east','tvd')],direction,target)
    terminal_distance=float(np.linalg.norm(np.asarray([row[k] for k in ('north','east','tvd')])-
        np.asarray([value(target,k) for k in ('north','east','tvd')])))
    entry=None
    if hit['point'] is not None:
        entry={**{k:float(v) for k,v in zip(('north','east','tvd'),hit['point'])},
               'md':float(row['md'])+hit['extension_m'],
               'inclination':float(row['inclination']),'azimuth':float(row['azimuth'])}
    return dict(method='CIRCLE_PLANE_INTERSECTION',target_kind='CIRCLE',
                maximum_distance_m=float(tolerance),terminal_distance_m=terminal_distance,
                intersection_distance_m=hit.get('distance_m'),extension_m=hit['extension_m'],
                entry={'status':hit['status'],'entry':entry},
                passed=bool(hit['status']=='INTERSECTION' and hit['distance_m']<tolerance
                            and terminal_distance<tolerance))

def ray_hit(start,direction,target,fallback):
    center=np.array([value(target,k) for k in ('north','east','tvd')],float);d=center-np.asarray(start,float);direction=np.asarray(direction,float)
    if kind(target) in ('BOX','RECTANGLE'):
        d=basis(target)@d;direction=basis(target)@direction;lo,hi=0.,math.inf
        for delta,axis,extent in zip(d,direction,half_extents(target)):
            if abs(axis)<1e-12:
                if abs(delta)>extent:return False
            else:
                x,y=sorted(((delta-extent)/axis,(delta+extent)/axis));lo=max(lo,x);hi=min(hi,y)
        return bool(hi>=lo and hi>=0)
    if kind(target)=='CIRCLE':
        hit=plane_intersection(start,direction,target)
        return hit['status']=='INTERSECTION' and hit['distance_m']<=fallback
    radius=bounding_radius(target,fallback)
    return bool(np.linalg.norm(d-max(0.,float(d@direction))*direction)<=radius+1e-9)

def native_target(target,fallback):
    local_box=kind(target) in ('BOX','RECTANGLE') and value(target,'longitudinal_tolerance_m') is not None
    if kind(target)=='CIRCLE':
        # Both the finite endpoint and the forward tangent entry use the page tolerance.
        return {'position_mode':'sphere','position_tolerance_m':float(fallback)}
    if local_box:
        return {'position_mode':'box','position_tolerance_m':(np.abs(basis(target)).T@half_extents(target)).tolist()}
    return {'position_mode':'box' if kind(target) in ('BOX','RECTANGLE') and not local_box else 'sphere',
            'position_tolerance_m':half_extents(target).tolist() if kind(target) in ('BOX','RECTANGLE') and not local_box else min(bounding_radius(target,fallback),fallback)}

def install(problem,target,tolerance=None,*,native=False):
    """Append exact circle/rotated-box constraints inside native bounding geometry."""
    local_box=kind(target) in ('BOX','RECTANGLE') and value(target,'longitudinal_tolerance_m') is not None
    if kind(target)!='CIRCLE' and not local_box:return
    if kind(target)=='CIRCLE':
        _install_circle(problem,target,float(tolerance if tolerance is not None else np.min(problem.position_tol)),native)
        return
    original=problem.evaluate
    def evaluate(z,*args,**kwargs):
        e=dict(original(z,*args,**kwargs));delta=np.asarray(e['p'])-problem.pt
        if local_box:
            error=basis(target)@delta;half=half_extents(target);g=np.r_[(half-error)/np.maximum(half,1.),(half+error)/np.maximum(half,1.)]
        e['g']=np.r_[e['g'],g];return e
    problem.evaluate=evaluate


def _install_circle(problem,target,tolerance,native):
    """Keep every endpoint/geometry/safety constraint and append entry constraints.

    position_error retains its endpoint meaning, including for endpoint charts.
    The independent entry error is computed from the same finite trajectory.
    """
    original=problem.evaluate;original_check=problem.check
    problem._circle_target=target;problem._circle_tolerance=tolerance
    problem.cfg['target'].update(position_constraint='CIRCLE_ENDPOINT_AND_ENTRY',
                                 intersection_tolerance_m=tolerance)
    def evaluate(z,*args,**kwargs):
        e=dict(original(z,*args,**kwargs))
        hit=plane_intersection(e['p'],e['t'],target)
        raw=np.asarray(e['p'])-problem.pt
        error=raw if hit['point'] is None else hit['point']-problem.pt
        scale=float(problem.scale)
        # Interior numerical margin; the public check uses strict page limits.
        limit=max(tolerance-1e-5,tolerance*.999)
        radial=(limit*limit-float(error@error))/(2*scale*limit)
        forward=hit['extension_m']/scale if hit['extension_m'] is not None else -1.
        terminal_radial=(limit*limit-float(raw@raw))/(2*scale*limit)
        e.update(g=np.r_[e['g'],terminal_radial,radial,forward],
                 position_error=raw,terminal_position_error=raw,
                 entry_position_error=error,target_intersection=hit)
        return e
    def check(z,*args,**kwargs):
        result=original_check(z,*args,**kwargs);e=problem.evaluate(z);hit=e['target_intersection']
        distance=float(np.linalg.norm(e['terminal_position_error']))
        valid=hit['status']=='INTERSECTION'
        result.update(position_error_m=distance,terminal_distance_m=distance,
                      entry_distance_m=hit.get('distance_m'),
                      position_error_components_m=e['position_error'].tolist(),
                      target_intersection_status=hit['status'],
                      minimum_scaled_constraint=float(np.min(e['g'])),
                      feasible=bool(result['feasible'] and valid and hit['distance_m']<tolerance
                                    and distance<tolerance))
        return result
    problem.evaluate=evaluate;problem.check=check
    problem._cache_z=None;problem._cache_e=None
