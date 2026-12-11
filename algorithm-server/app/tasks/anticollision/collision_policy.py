"""Explicit distance and covariance-radius definitions for engineering scans.

Coordinates are N/E/TVD in metres; covariance is one-sigma in m². Physical
wellbore diameters are distinct from uncertainty and do not enlarge covariance.
"""
import math
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from app.shared.trajectory.uncertainty_policy import RECOMMENDED_RADIUS, recommended_radius

DISTANCE_METHODS = ('all', 'closest', 'normal_plane', 'horizontal_plane')
RADIUS_METHODS = ('legacy', 'auto', 'pedal_curve', 'ellipsoid_distance', 'ecou', 'major_axis')
# Application defaults, shown explicitly in the UI; these are not claims that
# an instrument standard prescribes one unique collision-clearance algorithm.
def covariance_radius(cov, direction, method, tangent):
    cov = np.asarray(cov, dtype=float)
    direction = np.asarray(direction, dtype=float)
    if method == 'major_axis':
        return math.sqrt(max(0., float(np.linalg.eigvalsh(cov)[-1])))
    if method == 'ecou':
        tangent = np.asarray(tangent, dtype=float)
        tangent = tangent / max(np.linalg.norm(tangent), 1e-15)
        projected = direction - np.dot(direction, tangent) * tangent
        norm = np.linalg.norm(projected)
        if norm < 1e-12:
            # The cylinder is unbounded along its axis. An axial connecting
            # direction cannot certify a finite clearance.
            return math.inf
        normal = projected / norm
        projector=np.eye(3)-np.outer(tangent,tangent)
        cross_section=projector@cov@projector
        values,vectors=np.linalg.eigh(cross_section)
        components=vectors.T@normal
        positive=values>1e-12
        # Intersection of the connecting ray with the tangent-normal ellipse;
        # unlike a support radius, this uses the inverse quadratic form.
        if np.any(np.abs(components[~positive])>1e-8):return 0.
        inverse=float(np.sum(components[positive]**2/values[positive]))
        return 1./(math.sqrt(inverse)*norm) if inverse>0 else 0.
    # Pedal/support radius: foot of the covariance ellipsoid's tangent plane.
    return math.sqrt(max(0., float(direction @ cov @ direction)))


def ellipsoid_normal(delta, ca, cb, k, *, rms=False, sigma_pa=0.):
    """Common separating normal of two closed convex covariance ellipsoids.

Maximise n·delta - K(h1(n)+h2(n)), |n|=1. For disjoint ellipsoids the
positive maximum equals their Euclidean surface distance. The returned
support radii refer to that shared normal, rather than the longest axes.
"""
    delta = np.asarray(delta, dtype=float)
    if np.linalg.norm(delta) < 1e-12:
        return np.array([1., 0., 0.])
    unit = delta / np.linalg.norm(delta)
    def objective(n):
        variances=[max(0.,float(n@c@n)) for c in (ca,cb)]
        boundary=math.sqrt(sum(variances)+sigma_pa**2) if rms else sum(math.sqrt(v) for v in variances)
        return -float(n@delta)+k*boundary
    answer = minimize(objective, unit, method='SLSQP',
                      constraints={'type': 'eq', 'fun': lambda n: float(n @ n) - 1.},
                      options={'ftol': 1e-10, 'maxiter': 100})
    if not answer.success or not np.isfinite(answer.x).all():
        raise ValueError('误差椭球公共法线计算未收敛，不能返回简化半轴结果')
    return answer.x / np.linalg.norm(answer.x)


def _closest_major_axis(md,points,inc,azi,u,nmd,start,segment,lengths2,nu,nearby,model,*,metrics_only=False):
    """Exact same closest-segment/major-axis policy, evaluated in bounded batches."""
    chosen=np.empty(len(points),dtype=int);fraction=np.empty(len(points));centers=np.empty(len(points));q=np.empty_like(points,dtype=float)
    for offset in range(0,len(points),128):
        candidates=nearby[offset:offset+128];counts=np.array([len(ids) for ids in candidates])
        ids=np.concatenate(candidates);owners=np.repeat(np.arange(len(counts)),counts)
        relative=points[offset+owners]-start[ids]
        t=np.clip(np.einsum('ij,ij->i',relative,segment[ids])/np.maximum(lengths2[ids],1e-30),0,1)
        targets=start[ids]+t[:,None]*segment[ids]
        d2=np.einsum('ij,ij->i',targets-points[offset+owners],targets-points[offset+owners])
        begins=np.r_[0,np.cumsum(counts)[:-1]];minimum=np.minimum.reduceat(d2,begins)
        # Sorted segment IDs preserve the scalar implementation's first-tie rule.
        selected=np.minimum.reduceat(np.where(d2==minimum[owners],np.arange(len(ids)),len(ids)),begins)
        limit=offset+len(counts);chosen[offset:limit]=ids[selected];fraction[offset:limit]=t[selected]
        q[offset:limit]=targets[selected];centers[offset:limit]=np.sqrt(d2[selected])
    return _major_axis_result(md,points,inc,azi,u,nmd,nu,chosen,fraction,q,centers,model,metrics_only=metrics_only)


def _major_axis_result(md,points,inc,azi,u,nmd,nu,chosen,fraction,q,centers,model,*,metrics_only=False):
    neighbor_md=nmd[chosen]+fraction*(nmd[chosen+1]-nmd[chosen])
    ca=u.get('covariance_nev_m2');cb=nu.get('covariance_nev_m2')
    ra=np.asarray(u['_major_axis_radius']) if '_major_axis_radius' in u else (np.asarray(u['radius_m']) if ca is None else np.sqrt(np.maximum(np.linalg.eigvalsh(ca)[:,-1],0)))
    if cb is None:rb=np.interp(neighbor_md,nmd,nu['radius_m'])
    else:
        covariance=(1-fraction[:,None,None])*cb[chosen]+fraction[:,None,None]*cb[chosen+1]
        rb=np.sqrt(np.maximum(np.linalg.eigvalsh(covariance)[:,-1],0))
    wall=(model.reference_diameter_m+model.neighbor_diameter_m)/2
    clearance=np.maximum(0,centers-wall-model.radii_margin_m)
    boundary=model.k*(np.sqrt(ra*ra+rb*rb+model.sigma_pa_m**2) if model.sf_method=='project_rss' else ra+rb)
    sf=np.divide(clearance,boundary,out=np.where(clearance>0,np.inf,0.),where=boundary>0)
    if metrics_only:
        return {'md': np.asarray(md), 'sf': sf}
    inc=np.deg2rad(inc);azi=np.deg2rad(azi)
    tangent=np.column_stack((np.sin(inc)*np.cos(azi),np.sin(inc)*np.sin(azi),np.cos(inc)))
    delta=q-points;normal=np.linalg.norm(delta-np.einsum('ij,ij->i',delta,tangent)[:,None]*tangent,axis=1)
    return [{'md':float(md[i]),'neighbor_md':float(neighbor_md[i]),'reference_point':points[i].tolist(),'neighbor_point':q[i].tolist(),
             'center_distance':float(centers[i]),'horizontal_distance':float(np.linalg.norm(delta[i,:2])),'normal_distance':float(normal[i]),
             'distance_d':float(clearance[i]),'physical_clearance':float(max(0,centers[i]-wall)),
             'reference_radius':float(ra[i]),'neighbor_radius':float(rb[i]),'reference_radius_method':'major_axis','neighbor_radius_method':'major_axis',
             'distance_method':model.distance_method,'error_envelope_radius':float(boundary[i]),'net_distance':float(clearance[i]-boundary[i]),'sf':float(sf[i]),'operating_sf':float(sf[i])} for i in range(len(points))]


def _plane_major_axis(md,points,inc,azi,u,nmd,start,segment,lengths2,nu,model,*,metrics_only=False):
    a,b=np.deg2rad(inc),np.deg2rad(azi)
    normals=np.column_stack((np.sin(a)*np.cos(b),np.sin(a)*np.sin(b),np.cos(a))) if model.distance_method=='normal_plane' else np.tile([0.,0.,1.],(len(md),1))
    indices=[];chosen=[];fractions=[];targets=[];centers=[]
    # Bounded matrices retain every segment/intersection and the scalar tie
    # rule. No decimation of either trajectory is used for optimization.
    for offset in range(0,len(points),32):
        p=points[offset:offset+32];normal=normals[offset:offset+32]
        relative=p[:,None,:]-start
        numerator=np.einsum('ijk,ik->ij',relative,normal);denominator=normal@segment.T
        parallel=np.abs(denominator)<=1e-12
        t=np.divide(numerator,denominator,out=np.zeros_like(numerator),where=~parallel)
        coincident=parallel&(np.abs(numerator)<=1e-8)
        closest=np.clip(np.einsum('ijk,jk->ij',relative,segment)/np.maximum(lengths2,1e-30),0,1)
        t=np.where(coincident,closest,t)
        valid=(~parallel|coincident)&(t>=0)&(t<=1)
        q=start+t[:,:,None]*segment
        delta=q-p[:,None,:];d2=np.einsum('ijk,ijk->ij',delta,delta)
        d2[~valid]=np.inf;pick=np.argmin(d2,axis=1);owners=np.flatnonzero(np.isfinite(d2[np.arange(len(p)),pick]))
        indices.extend(offset+owners);chosen.extend(pick[owners]);fractions.extend(t[owners,pick[owners]])
        targets.extend(q[owners,pick[owners]]);centers.extend(np.sqrt(d2[owners,pick[owners]]))
    if not indices:raise ValueError('所选距离关系在两条轨迹范围内没有有效交点，请检查井段或距离关系')
    ids=np.asarray(indices);subset={k:(v[ids] if isinstance(v,np.ndarray) and len(v)==len(md) else v) for k,v in u.items()}
    result=_major_axis_result(np.asarray(md)[ids],points[ids],np.asarray(inc)[ids],np.asarray(azi)[ids],subset,nmd,nu,np.asarray(chosen),np.asarray(fractions),np.asarray(targets),np.asarray(centers),model,metrics_only=metrics_only)
    if metrics_only:
        sf=np.full(len(md),np.inf);sf[ids]=result['sf'];return {'md':np.asarray(md),'sf':sf}
    return result


def prepare_neighbor_geometry(offsets):
    start,segment=offsets[:-1],np.diff(offsets,axis=0)
    lengths2=np.einsum('ij,ij->i',segment,segment)
    return start,segment,lengths2,cKDTree(start+segment/2),float(np.sqrt(lengths2).max())/2


def scan_policy(md, points, inc, azi, u, neighbor, model, *, neighbor_geometry=None, metrics_only=False):
    if model.distance_method=='all':
        from dataclasses import replace
        rows=[]
        for method in ('closest','normal_plane','horizontal_plane'):
            try:
                result=scan_policy(md,points,inc,azi,u,neighbor,replace(model,distance_method=method),neighbor_geometry=neighbor_geometry,metrics_only=metrics_only)
            except ValueError as error:
                if method=='closest' or '没有有效交点' not in str(error):raise
                continue
            if isinstance(result,dict):
                rows.extend({'md':float(m),'sf':float(v)} for m,v in zip(result['md'],result['sf']))
            else:rows.extend(result)
        if metrics_only:
            minima={float(m):math.inf for m in md}
            for row in rows:minima[row['md']]=min(minima[row['md']],row['sf'])
            return {'md':np.asarray(md),'sf':np.array([minima[float(m)] for m in md])}
        return sorted(rows,key=lambda row:(row['md'],row.get('distance_method','')))
    from wellpath.geometry.arc import tangent
    nmd, offsets, nu = neighbor
    start,segment,lengths2,tree,half_length=neighbor_geometry or prepare_neighbor_geometry(offsets)
    nearby=None
    if model.distance_method=='closest':
        # Exact candidate bound, not a k-nearest approximation: any segment
        # improving upper has midpoint distance <= upper + half its length.
        # Thus uneven sampling and a long crossing segment cannot be missed.
        guess=np.asarray(tree.query(points)[1],dtype=int)
        frac=np.clip(np.einsum('ij,ij->i',points-start[guess],segment[guess])/np.maximum(lengths2[guess],1e-30),0,1)
        upper=np.linalg.norm(points-start[guess]-frac[:,None]*segment[guess],axis=1)
        nearby=tree.query_ball_point(points,upper+half_length+1e-8,return_sorted=True)
    rows = []
    method1 = recommended_radius(u['model']) if model.radius_method == 'auto' else model.radius_method
    method2 = recommended_radius(nu['model']) if model.radius_method == 'auto' else model.radius_method
    if method1 == 'legacy':
        method1 = method2 = 'major_axis' if model.sf_method == 'major_axis_sum' else 'pedal_curve'
    if model.distance_method=='closest' and method1==method2=='major_axis':
        fast=_closest_major_axis(md,points,inc,azi,u,nmd,start,segment,lengths2,nu,nearby,model,metrics_only=metrics_only)
        if fast is not None:return fast
    if model.distance_method in ('normal_plane','horizontal_plane') and method1==method2=='major_axis':
        return _plane_major_axis(md,points,inc,azi,u,nmd,start,segment,lengths2,nu,model,metrics_only=metrics_only)
    wall_margin = (model.reference_diameter_m + model.neighbor_diameter_m) / 2.
    for i, p in enumerate(points):
        direction = tangent(inc[i], azi[i])
        ids=np.asarray(nearby[i],dtype=int) if nearby is not None else np.arange(len(segment))
        starts,segments,l2=start[ids],segment[ids],lengths2[ids]
        relative = p - starts
        fractions = np.clip(np.einsum('ij,ij->i', relative, segments) / np.maximum(l2, 1e-30), 0., 1.)
        valid = np.ones(len(ids), dtype=bool)
        if model.distance_method != 'closest':
            normal = direction if model.distance_method == 'normal_plane' else np.array([0., 0., 1.])
            denominator = segments @ normal
            numerator = relative @ normal
            fractions = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=np.abs(denominator)>1e-12)
            coincident = (np.abs(denominator)<=1e-12) & (np.abs(numerator)<=1e-8)
            closest = np.clip(np.einsum('ij,ij->i', relative, segments) / np.maximum(l2, 1e-30), 0., 1.)
            fractions = np.where(coincident, closest, fractions)
            valid = ((np.abs(denominator)>1e-12) | coincident) & (fractions>=0.) & (fractions<=1.)
        if not np.any(valid):
            continue
        candidates = starts + fractions[:, None] * segments
        distances = np.linalg.norm(candidates-p, axis=1)
        distances[~valid] = np.inf
        local = int(np.argmin(distances));j=int(ids[local]);t = float(fractions[local]); q = candidates[local]
        delta = q-p; center = float(distances[local]); axis = delta / max(center, 1e-15)
        cov1, cov2 = u.get('covariance_nev_m2'), nu.get('covariance_nev_m2')
        # Scalar envelopes are isotropic spheres; retain the selected geometry.
        ca = np.eye(3)*float(u['radius_m'][i])**2 if cov1 is None else np.asarray(cov1[i])
        neighbor_radius=float(np.interp(nmd[j]+t*(nmd[j+1]-nmd[j]),nmd,nu['radius_m']))
        cb = np.eye(3)*neighbor_radius**2 if cov2 is None else (1-t)*cov2[j]+t*cov2[j+1]
        ellipsoid = 'ellipsoid_distance' in (method1, method2)
        if ellipsoid and ca is not None and cb is not None:
            axis = ellipsoid_normal(delta,ca,cb,model.k,rms=model.sf_method=='project_rss',sigma_pa=model.sigma_pa_m)
        ra = float(u['radius_m'][i]) if ca is None else covariance_radius(ca, axis, method1, direction)
        rb = float(np.interp(nmd[j]+t*(nmd[j+1]-nmd[j]), nmd, nu['radius_m'])) if cb is None else covariance_radius(cb, axis, method2, segment[j])
        metric = float(axis @ delta) if ellipsoid else center
        clearance = max(0., metric-wall_margin-model.radii_margin_m)
        boundary = model.k * (math.sqrt(ra*ra+rb*rb+model.sigma_pa_m**2) if model.sf_method=='project_rss' else ra+rb)
        sf = clearance/boundary if boundary>0 else (math.inf if clearance>0 else 0.)
        rows.append({'md':float(md[i]),'neighbor_md':float(nmd[j]+t*(nmd[j+1]-nmd[j])),
                     'reference_point':p.tolist(),'neighbor_point':q.tolist(),'center_distance':center,
                     'horizontal_distance':float(np.linalg.norm(delta[:2])),
                     'normal_distance':float(np.linalg.norm(delta-np.dot(delta,direction)*direction)),
                     'distance_d':clearance,'physical_clearance':max(0.,center-wall_margin),
                     'reference_radius':ra,'neighbor_radius':rb,'reference_radius_method':method1,
                     'neighbor_radius_method':method2,'distance_method':model.distance_method,
                     'error_envelope_radius':boundary,'net_distance':clearance-boundary,'sf':sf,'operating_sf':sf})
    if not rows:
        raise ValueError('所选距离关系在两条轨迹范围内没有有效交点，请检查井段或距离关系')
    return rows


def planned_interval(network, start_md):
    """Keep propagated history in the computation, expose only the new segment."""
    pairs=[]
    for original in network.get('results', []):
        rows=[row for row in original.get('profile', []) if row['md']>=start_md-1e-7]
        if not rows:
            continue
        center=min(rows,key=lambda row:row['center_distance'])
        minimum=min(rows,key=lambda row:math.inf if row.get('sf') is None else row['sf'])
        risks=[{**risk,'start_md':max(start_md,risk['start_md'])} for risk in original.get('risk_segments',[]) if risk['end_md']>=start_md]
        pair={**original,'profile':rows,'min_distance':center['center_distance'],
              'reference_md':center['md'],'neighbor_md':center['neighbor_md'],
              'reference_point':center['reference_point'],'neighbor_point':center['neighbor_point'],
              'sf':minimum['sf'],'operating_sf':minimum['sf'],'sf_reference_md':minimum['md'],
              'sf_neighbor_md':minimum['neighbor_md'],'risk_segments':risks}
        pair['risk_level']=pair['operating_risk_level']=min((row['risk_level'] for row in rows),key={'RED':0,'ORANGE':1,'YELLOW':2,'BLUE':3}.get)
        if network.get('evaluation_from_md') is not None:
            # The scan already excluded the historical geometry after full
            # covariance propagation. Retain its continuous polyline minimum.
            for key in ('min_distance','reference_md','neighbor_md','reference_point','neighbor_point','risk_level','operating_risk_level'):
                if key in original:pair[key]=original[key]
        pairs.append(pair)
    network={**network,'results':pairs,'pairs':pairs,'nearest_pair':min(pairs,key=lambda p:p['min_distance'],default=None),
             'minimum_sf':min((p['sf'] for p in pairs if p['sf'] is not None),default=None),
             'min_distance':min((p['min_distance'] for p in pairs),default=None),
             'risk_segments':[{**risk,'neighbor_well_id':p['neighbor_well_id']} for p in pairs for risk in p['risk_segments']],
             'scope':'新增再规划段（协方差由已钻历史连续传播）','start_md':start_md}
    network['operational_risk_level']=network['risk_level']=network['operating_risk_level']=min((p['risk_level'] for p in pairs),key={'RED':0,'ORANGE':1,'YELLOW':2,'BLUE':3}.get,default='UNKNOWN')
    return network
