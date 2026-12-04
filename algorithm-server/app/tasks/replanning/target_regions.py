"""Target-centred engineering regions; N/E solver bounds are private compatibility inputs."""
import math
import numpy as np

def value(target,key,default=None):
    return target.get(key,default) if isinstance(target,dict) else getattr(target,key,default)

def kind(target):return str(value(target,'kind','POINT')).upper()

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
    radius=bounding_radius(target,fallback)
    if kind(target)=='CIRCLE':
        n=normal(target);den=float(n@direction);distance=float(n@d);epsilon=float(value(target,'plane_tolerance_m',.001))
        if abs(den)<1e-12:
            if abs(distance)>epsilon:return False
            along=max(0.,float(d@direction))
        else:
            along=distance/den
            if along<0:return False
        return bool(np.linalg.norm(d-along*direction)<=radius+1e-9)
    return bool(np.linalg.norm(d-max(0.,float(d@direction))*direction)<=radius+1e-9)

def native_target(target,fallback):
    local_box=kind(target) in ('BOX','RECTANGLE') and value(target,'longitudinal_tolerance_m') is not None
    if kind(target)=='CIRCLE':
        # Give the initializer a containing box instead of an unrelated
        # three-dimensional ball. The exact disk is checked below.
        n=normal(target);radius=bounding_radius(target,fallback);epsilon=float(value(target,'plane_tolerance_m',.001))
        extents=radius*np.sqrt(np.maximum(0.,1-n*n))+epsilon*.5*np.abs(n)
        return {'position_mode':'box','position_tolerance_m':extents.tolist()}
    if local_box:
        return {'position_mode':'box','position_tolerance_m':(np.abs(basis(target)).T@half_extents(target)).tolist()}
    return {'position_mode':'box' if kind(target) in ('BOX','RECTANGLE') and not local_box else 'sphere',
            'position_tolerance_m':half_extents(target).tolist() if kind(target) in ('BOX','RECTANGLE') and not local_box else min(bounding_radius(target,fallback),fallback)}

def install(problem,target):
    """Append exact circle/rotated-box constraints inside native bounding geometry."""
    local_box=kind(target) in ('BOX','RECTANGLE') and value(target,'longitudinal_tolerance_m') is not None
    if kind(target)!='CIRCLE' and not local_box:return
    original=problem.evaluate
    def evaluate(z,*args,**kwargs):
        e=dict(original(z,*args,**kwargs));delta=np.asarray(e['p'])-problem.pt
        if local_box:
            error=basis(target)@delta;half=half_extents(target);g=np.r_[(half-error)/np.maximum(half,1.),(half+error)/np.maximum(half,1.)]
        else:
            n=normal(target);vertical=float(n@delta);plane=delta-vertical*n;radius=bounding_radius(target,1.)
            epsilon=float(value(target,'plane_tolerance_m',.001))
            # Reserve half the numerical plane tolerance for the engine's
            # feasibility tolerance, without an ill-conditioned 1/epsilon
            # gradient in initial feasible-point search.
            g=np.r_[(radius*radius-float(plane@plane))/(2*radius*radius),(epsilon*.5-vertical),(epsilon*.5+vertical)]
        e['g']=np.r_[e['g'],g];return e
    problem.evaluate=evaluate
