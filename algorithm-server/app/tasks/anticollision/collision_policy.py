"""Explicit distance and covariance-radius definitions for engineering scans.

Coordinates are N/E/TVD in metres; covariance is one-sigma in m². Physical
wellbore diameters are distinct from uncertainty and do not enlarge covariance.
"""
import math
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from .diameter_profile import diameter_at
from .ellipsoid_geometry import contact_normal, eigensystem, ellipsoid_clearance, support
from app.shared.trajectory.uncertainty_policy import SF_FORMULAS_BY_METHOD, SF_DEFAULTS, recommended_radius

DISTANCE_METHODS = ('all', 'closest', 'normal_plane', 'horizontal_plane')
RADIUS_METHODS = ('legacy', 'auto', 'pedal_curve', 'ellipsoid_distance', 'ecou', 'major_axis')
SF_CALCULATION_METHODS = tuple(SF_FORMULAS_BY_METHOD)
SF_POLICY_VERSION = SF_DEFAULTS['policy_version']
SF_DETAIL_FIELDS = ('error_envelope_radius', 'distance_d', 'reference_radius', 'neighbor_radius',
                    'reference_radius_method', 'neighbor_radius_method', 'physical_clearance', 'net_distance')


def sf_order(row):
    if row.get('sf_status') == 'ELLIPSOIDS_OVERLAP':
        return -1, row.get('sf_contact_scale', 0.)
    return 0, row['sf'] if row.get('sf') is not None else math.inf


def normal_ellipse_radius(covariance, tangent):
    """Major semiaxis of the marginal ellipse in the well-normal plane."""
    norm = np.linalg.norm(tangent, axis=-1, keepdims=True)
    if np.any(norm == 0.):
        raise ValueError('无法确定误差椭圆的井轴法平面')
    t = tangent / norm
    projector = np.eye(3) - t[..., :, None]*t[..., None, :]
    return np.sqrt(np.maximum(0., np.linalg.eigvalsh(projector @ covariance @ projector)[..., -1]))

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
        if np.any(np.abs(components[~positive])>64*np.finfo(float).eps):return 0.
        inverse=float(np.sum(components[positive]**2/values[positive]))
        return 1./(math.sqrt(inverse)*norm) if inverse>0 else 0.
    if method == 'center_vector':
        # Ray/ellipsoid intersection radius in the center-to-center direction.
        values,vectors=eigensystem(cov)
        positive=values>0.
        components=vectors.T@direction
        if np.any(np.abs(components[~positive])>64*np.finfo(float).eps):return 0.
        inverse=float(np.sum(components[positive]**2/values[positive]))
        return 1./math.sqrt(inverse) if inverse>0 else 0.
    # Pedal/support radius: foot of the covariance ellipsoid's tangent plane.
    return math.sqrt(max(0., float(direction @ cov @ direction)))


def _formula_components(distance, a, b, formula, k, wall=0., margin=0., pa=0., combined=None):
    # The standalone formulas and all scan kernels share this arithmetic.
    if formula == 'sfs':
        numerator, sigma = distance, a + b
    elif formula == 'sfe':
        numerator, sigma = distance - wall, (np.hypot(a, b) if combined is None else combined)
    elif formula == 'sfwpts':
        numerator, sigma = distance - wall - margin, np.hypot(np.hypot(a, b), pa)
    else:
        raise ValueError('未知分离系数公式模型')
    boundary = k * sigma
    sf = np.divide(numerator, boundary, out=np.where(numerator > 0., np.inf, 0.), where=boundary > 0.)
    return sf, numerator, boundary


def separation_factor_value(distance_m, sigma_reference_m, sigma_neighbor_m, *,
                            formula_model, k, reference_diameter_m=0.,
                            neighbor_diameter_m=0., safety_margin_m=0., sigma_pa_m=0.):
    """Equations (5)–(7) of Madeira & Sui; radii are one-sigma metres."""
    distance, a, b, factor, da, db, margin, pa = map(float, (
        distance_m, sigma_reference_m, sigma_neighbor_m, k, reference_diameter_m,
        neighbor_diameter_m, safety_margin_m, sigma_pa_m))
    if not all(math.isfinite(value) and value >= 0 for value in (distance,a,b,da,db,margin,pa)) or not math.isfinite(factor) or factor <= 0:
        raise ValueError('距离、井径和误差参数须为非负有限数，K 须为正的有限数')
    return tuple(map(float, _formula_components(distance,a,b,formula_model,factor,da/2.+db/2.,margin,pa)))


def ellipsoid_metrics(delta, ca, cb, k, *, measure_clearance=False, metrics_only=False):
    normal, unbounded = contact_normal(delta, ca, cb)
    a, b = (0., 0.) if unbounded else (support(ca, normal), support(cb, normal))
    distance = max(0., float(normal @ delta))
    sf, _, boundary = _formula_components(distance, a, b, 'sfs', k)
    sf = float(sf)
    extra = {'sf_direction_nev': normal.tolist()}
    if measure_clearance:
        extra['sf_contact_scale'] = sf
        if sf < 1. - 2e-10:
            extra.update(sf_status='ELLIPSOIDS_OVERLAP', sf_ellipsoid_clearance_m=0.)
            sf = None
        elif sf <= 1. + 2e-10:
            extra.update(sf_status='ELLIPSOIDS_TOUCH', sf_ellipsoid_clearance_m=0.)
        elif not metrics_only:
            clearance, direction = ellipsoid_clearance(delta, ca, cb, k, normal)
            extra.update(sf_ellipsoid_clearance_m=clearance, sf_clearance_direction_nev=direction.tolist())
    return sf, distance, float(boundary), a, b, extra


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
    return _major_axis_result(md,points,inc,azi,u,nmd,nu,segment,chosen,fraction,q,centers,model,metrics_only=metrics_only)


def neighbor_directions(nu, chosen, fraction, segment):
    tangents = nu.get('station_tangents')
    chord = segment[chosen]
    if tangents is None:
        return chord
    a, b = tangents[chosen], tangents[chosen+1]
    beta = np.arccos(np.clip(np.sum(a*b,axis=-1), -1., 1.))
    # Spherical interpolation of unit tangents; sinc also covers beta=0.
    f = np.asarray(fraction)
    t = ((1.-f)*np.sinc((1.-f)*beta/np.pi))[...,None]*a + (f*np.sinc(f*beta/np.pi))[...,None]*b
    backup=np.where((np.linalg.norm(chord,axis=-1)>0.)[...,None],chord,a)
    return np.where((beta < np.pi-1e-8)[...,None],t,backup)


def diameters(uncertainty, depths, fallback):
    profile=uncertainty.get('diameter_profile')
    if profile is None or not len(profile):
        return np.full(len(depths),fallback), ['FALLBACK']*len(depths)
    covered=(depths >= profile[0,0]-1e-8) & (depths <= profile[-1,0]+1e-8)
    return np.where(covered,np.interp(depths,profile[:,0],profile[:,1]),fallback), np.where(covered,'MEASURED_PROFILE','FALLBACK')


def _major_axis_result(md,points,inc,azi,u,nmd,nu,segment,chosen,fraction,q,centers,model,*,metrics_only=False):
    neighbor_md=nmd[chosen]+fraction*(nmd[chosen+1]-nmd[chosen])
    ca=u.get('covariance_nev_m2');cb=nu.get('covariance_nev_m2')
    inc=np.deg2rad(inc);azi=np.deg2rad(azi)
    tangent=np.column_stack((np.sin(inc)*np.cos(azi),np.sin(inc)*np.sin(azi),np.cos(inc)))
    ra=np.asarray(u['radius_m']) if ca is None else normal_ellipse_radius(ca,tangent)
    if cb is None:rb=np.interp(neighbor_md,nmd,nu['radius_m'])
    else:
        covariance=(1-fraction[:,None,None])*cb[chosen]+fraction[:,None,None]*cb[chosen+1]
        neighbor_tangent=neighbor_directions(nu,chosen,fraction,segment)
        rb=normal_ellipse_radius(covariance,neighbor_tangent)
    sf,clearance,boundary=_formula_components(centers,ra,rb,model.sf_formula_model,model.k)
    if metrics_only:
        return {'md': np.asarray(md), 'sf': sf}
    da,sa=diameters(u,md,model.reference_diameter_m)
    db,sb=diameters(nu,neighbor_md,model.neighbor_diameter_m)
    wall=(da+db)/2.
    delta=q-points;normal=np.linalg.norm(delta-np.einsum('ij,ij->i',delta,tangent)[:,None]*tangent,axis=1)
    horizontal=np.linalg.norm(delta[:,:2],axis=1)
    physical=centers-wall;net=clearance-boundary
    return [{'md':float(md[i]),'neighbor_md':float(neighbor_md[i]),'reference_point':points[i].tolist(),'neighbor_point':q[i].tolist(),
             'center_distance':float(centers[i]),'horizontal_distance':float(horizontal[i]),'normal_distance':float(normal[i]),
             'distance_d':float(clearance[i]),'physical_clearance':float(physical[i]),
             'reference_diameter_m':float(da[i]),'neighbor_diameter_m':float(db[i]),'reference_diameter_source':sa[i],'neighbor_diameter_source':sb[i],
             'reference_radius':float(ra[i]),'neighbor_radius':float(rb[i]),'reference_radius_method':'well_normal_major_axis','neighbor_radius_method':'well_normal_major_axis',
             'distance_method':model.distance_method,'sf_calculation_method':model.sf_calculation_method,
             'sf_policy_version':SF_POLICY_VERSION,'sf_status':'UNBOUNDED' if np.isposinf(sf[i]) else 'VALID',
             'error_envelope_radius':float(boundary[i]),'net_distance':float(net[i]),'sf_formula_model':model.sf_formula_model,'sf':float(sf[i]),'operating_sf':float(sf[i])} for i in range(len(points))]


def _plane_blocks(start,segment):
    """Enclose both endpoints of every segment, including long/reversed ones."""
    begins=np.arange(0,len(start),32)
    lower=np.minimum.reduceat(np.minimum(start,start+segment),begins)
    upper=np.maximum.reduceat(np.maximum(start,start+segment),begins)
    center=lower+(upper-lower)/2
    # Outward padding also covers rounding when the box center is formed.
    extent=np.maximum(center-lower,upper-center)
    return center,extent


def _dense_plane_minima(points,normals,start,segment,lengths2):
    """Use compact dense batches when most boxes intersect (e.g. coplanar wells)."""
    indices=[];chosen=[];fractions=[];targets=[];centers=[]
    for offset in range(0,len(points),32):
        p=points[offset:offset+32];normal=normals[offset:offset+32]
        relative=p[:,None,:]-start
        numerator=np.einsum('ijk,ik->ij',relative,normal);denominator=normal@segment.T
        parallel=np.abs(denominator)<=1e-12
        t=np.divide(numerator,denominator,out=np.zeros_like(numerator),where=~parallel)
        coincident=parallel&(np.abs(numerator)<=1e-8)
        if np.any(coincident):
            closest=np.clip(np.einsum('ijk,jk->ij',relative,segment)/np.maximum(lengths2,1e-30),0,1)
            t=np.where(coincident,closest,t)
        valid=(~parallel|coincident)&(t>=0)&(t<=1)
        q=start+t[:,:,None]*segment
        delta=q-p[:,None,:];d2=np.einsum('ijk,ijk->ij',delta,delta)
        d2[~valid]=np.inf;pick=np.argmin(d2,axis=1)
        owners=np.flatnonzero(np.isfinite(d2[np.arange(len(p)),pick]))
        indices.append(offset+owners);chosen.append(pick[owners]);fractions.append(t[owners,pick[owners]])
        targets.append(q[owners,pick[owners]]);centers.append(np.sqrt(d2[owners,pick[owners]]))
    return tuple(np.concatenate(v) for v in (indices,chosen,fractions,targets,centers))


def _plane_major_axis(md,points,inc,azi,u,nmd,start,segment,lengths2,nu,model,*,blocks=None,metrics_only=False):
    a,b=np.deg2rad(inc),np.deg2rad(azi)
    normals=np.column_stack((np.sin(a)*np.cos(b),np.sin(a)*np.sin(b),np.cos(a))) if model.distance_method=='normal_plane' else np.tile([0.,0.,1.],(len(md),1))
    indices=[];chosen=[];fractions=[];targets=[];centers=[]
    dense=len(start)<64 or (model.distance_method=='horizontal_plane' and np.ptp(start[:,2])==0 and np.all(segment[:,2]==0))
    if dense:
        found,pick,t,q,distance=_dense_plane_minima(points,normals,start,segment,lengths2)
        indices.append(found);chosen.append(pick);fractions.append(t);targets.append(q);centers.append(distance)
    block_center,block_extent=blocks if blocks is not None else _plane_blocks(start,segment)
    for offset in range(0,0 if dense else len(points),128):
        p=points[offset:offset+128];normal=normals[offset:offset+128]
        # A plane can meet a segment only if it meets that segment's enclosing
        # box. The support radius is exact for an AABB. Include the original
        # coincident-plane tolerance and an outward floating-point guard;
        # uncertain blocks are retained, never sampled or distance-truncated.
        relative_center=p[:,None,:]-block_center
        signed=np.einsum('ijk,ik->ij',relative_center,normal)
        radius=np.abs(normal)@block_extent.T
        guard=1e-8+32*np.finfo(float).eps*np.einsum('ij,ij->i',np.abs(p)+1,np.abs(normal))[:,None]
        guard=guard+32*np.finfo(float).eps*(np.abs(normal)@np.abs(block_center).T+radius)
        owners,block_ids=np.nonzero(np.abs(signed)<=radius+guard)
        if not len(owners):continue
        # Sparse expansion costs more than the original matrix kernel when
        # screening cannot reject most segments. Keep the full exact kernel
        # for that domain instead of paying to materialize every pair.
        if len(owners)*32>=len(p)*len(start)*.4:
            found,pick,t,q,distance=_dense_plane_minima(p,normal,start,segment,lengths2)
            indices.append(offset+found);chosen.append(pick);fractions.append(t)
            targets.append(q);centers.append(distance)
            continue
        ids=(block_ids[:,None]*32+np.arange(32)).ravel()
        owners=np.repeat(owners,32)
        exists=ids<len(start);ids=ids[exists];owners=owners[exists]
        relative=p[owners]-start[ids]
        numerator=np.einsum('ij,ij->i',relative,normal[owners])
        denominator=np.einsum('ij,ij->i',normal[owners],segment[ids])
        parallel=np.abs(denominator)<=1e-12
        t=np.divide(numerator,denominator,out=np.zeros_like(numerator),where=~parallel)
        coincident=parallel&(np.abs(numerator)<=1e-8)
        if np.any(coincident):
            t[coincident]=np.clip(np.einsum('ij,ij->i',relative[coincident],segment[ids[coincident]])/np.maximum(lengths2[ids[coincident]],1e-30),0,1)
        valid=(~parallel|coincident)&(t>=0)&(t<=1)
        ids=ids[valid];owners=owners[valid];t=t[valid]
        q=start[ids]+t[:,None]*segment[ids]
        delta=q-p[owners];d2=np.einsum('ij,ij->i',delta,delta)
        minimum=np.full(len(p),np.inf);np.minimum.at(minimum,owners,d2)
        # Candidate IDs remain ordered within each point, preserving the
        # existing first-segment tie rule, including shared endpoints.
        pick=np.full(len(p),len(ids),dtype=int)
        np.minimum.at(pick,owners,np.where(d2==minimum[owners],np.arange(len(ids)),len(ids)))
        found=np.flatnonzero(np.isfinite(minimum));selected=pick[found]
        indices.append(offset+found);chosen.append(ids[selected]);fractions.append(t[selected])
        targets.append(q[selected]);centers.append(np.sqrt(d2[selected]))
    if not indices or not any(len(v) for v in indices):raise ValueError('所选距离关系在两条轨迹范围内没有有效交点，请检查井段或距离关系')
    ids=np.concatenate(indices);subset={k:(v[ids] if isinstance(v,np.ndarray) and len(v)==len(md) else v) for k,v in u.items()}
    result=_major_axis_result(np.asarray(md)[ids],points[ids],np.asarray(inc)[ids],np.asarray(azi)[ids],subset,nmd,nu,segment,np.concatenate(chosen),np.concatenate(fractions),np.concatenate(targets),np.concatenate(centers),model,metrics_only=metrics_only)
    if metrics_only:
        sf=np.full(len(md),np.inf);sf[ids]=result['sf'];return {'md':np.asarray(md),'sf':sf}
    return result


class _NeighborGeometry(tuple):
    """Keep the five-value geometry contract and cache plane-screening boxes."""


def prepare_neighbor_geometry(offsets):
    start,segment=offsets[:-1],np.diff(offsets,axis=0)
    lengths2=np.einsum('ij,ij->i',segment,segment)
    geometry=_NeighborGeometry((start,segment,lengths2,cKDTree(start+segment/2),float(np.sqrt(lengths2).max())/2))
    geometry.plane_blocks=_plane_blocks(start,segment)
    # The continuous center-distance scan needs a vertex seed in addition to
    # this same midpoint tree. Build it lazily only for that distance relation.
    geometry.vertex_tree=None
    return geometry


def validate_uncertainty_pair(method, reference, neighbor):
    if method in SF_DEFAULTS['requires_covariance'] and any(
        survey.get('covariance_nev_m2') is None for survey in (reference,neighbor)
    ):
        raise ValueError('定向分离系数法要求正钻井和邻井均具有位置协方差')


def scan_policy(md, points, inc, azi, u, neighbor, model, *, neighbor_geometry=None, metrics_only=False):
    if model.distance_method=='all':
        from dataclasses import replace
        rows=[];minimum=np.full(len(md),np.inf)
        neighbor_geometry=neighbor_geometry or prepare_neighbor_geometry(neighbor[1])
        # Repeated MDs retain the historical minimum-by-MD semantics.
        unique,inverse=np.unique(md,return_inverse=True) if metrics_only else (None,None)
        for method in ('closest','normal_plane','horizontal_plane'):
            try:
                result=scan_policy(md,points,inc,azi,u,neighbor,replace(model,distance_method=method),neighbor_geometry=neighbor_geometry,metrics_only=metrics_only)
            except ValueError as error:
                if method=='closest' or '没有有效交点' not in str(error):raise
                continue
            if metrics_only:
                if isinstance(result,dict):np.minimum(minimum,result['sf'],out=minimum)
                else:
                    values=np.full(len(unique),np.inf)
                    np.minimum.at(values,np.searchsorted(unique,[row['md'] for row in result]),[row['sf'] for row in result])
                    np.minimum(minimum,values[inverse],out=minimum)
            else:rows.extend(result)
        if metrics_only:
            if len(unique)!=len(md):
                values=np.full(len(unique),np.inf);np.minimum.at(values,inverse,minimum);minimum=values[inverse]
            return {'md':np.asarray(md),'sf':minimum}
        return sorted(rows,key=lambda row:(row['md'],row.get('distance_method','')))
    from wellpath.geometry.arc import tangent
    nmd, offsets, nu = neighbor
    neighbor_geometry=neighbor_geometry or prepare_neighbor_geometry(offsets)
    start,segment,lengths2,tree,half_length=neighbor_geometry
    nearby=None
    if model.distance_method=='closest':
        # Exact candidate bound, not a k-nearest approximation: any segment
        # improving upper has midpoint distance <= upper + half its length.
        # Thus uneven sampling and a long crossing segment cannot be missed.
        guess=np.asarray(tree.query(points)[1],dtype=int)
        frac=np.clip(np.einsum('ij,ij->i',points-start[guess],segment[guess])/np.maximum(lengths2[guess],1e-30),0,1)
        upper=np.linalg.norm(points-start[guess]-frac[:,None]*segment[guess],axis=1)
        nearby=tree.query_ball_point(points,upper+half_length+1e-8,return_sorted=True)
    model=model.calculation_policy(u.get('model'))
    rows = []
    algorithm=model.sf_calculation_method
    validate_uncertainty_pair(algorithm, u, nu)
    if algorithm=='traditional':
        if model.distance_method=='closest':
            return _closest_major_axis(md,points,inc,azi,u,nmd,start,segment,lengths2,nu,nearby,model,metrics_only=metrics_only)
        return _plane_major_axis(md,points,inc,azi,u,nmd,start,segment,lengths2,nu,model,blocks=getattr(neighbor_geometry,'plane_blocks',None),metrics_only=metrics_only)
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
        matched_md=float(nmd[j]+t*(nmd[j+1]-nmd[j]))
        dia_a,source_a=diameter_at(u.get('diameter_profile'),md[i],model.reference_diameter_m)
        dia_b,source_b=diameter_at(nu.get('diameter_profile'),matched_md,model.neighbor_diameter_m)
        wall_margin=(dia_a+dia_b)/2.
        delta = q-p; center = float(distances[local]); axis = delta/center if center else np.array([1.,0.,0.])
        cov1, cov2 = u.get('covariance_nev_m2'), nu.get('covariance_nev_m2')
        # A scalar radius is an isotropic envelope, not a measured covariance.
        ca = np.eye(3)*float(u['radius_m'][i])**2 if cov1 is None else np.asarray(cov1[i])
        neighbor_radius=float(np.interp(matched_md,nmd,nu['radius_m'])) if cov2 is None else None
        cb = np.eye(3)*neighbor_radius**2 if cov2 is None else (1-t)*cov2[j]+t*cov2[j+1]
        method1=method2=algorithm
        extra={}
        if algorithm=='oriented':
            # Diao et al. (2015), Eq. (2), for independent survey errors.
            oriented_sigma=covariance_radius(ca+cb,axis,'center_vector',direction)
            extra.update(sf_combined_uncertainty_m=oriented_sigma,sf_well_error_relation='INDEPENDENT',
                         sf_formula_variant='ORIENTED_COMBINED_RADIAL')
            sf,clearance,boundary=map(float,_formula_components(center,0.,0.,model.sf_formula_model,model.k,
                                                                wall_margin,combined=oriented_sigma))
            ra=rb=method1=method2=None
        elif algorithm in ('ellipsoid_scaling','ellipsoid_distance'):
            sf,clearance,boundary,ra,rb,extra=ellipsoid_metrics(delta,ca,cb,model.k,measure_clearance=algorithm=='ellipsoid_distance',metrics_only=metrics_only)
            method1=method2='ellipsoid_contact_support'
        else:
            ra=covariance_radius(ca,axis,algorithm,direction)
            rb=covariance_radius(cb,axis,algorithm,direction)
            sf,clearance,boundary=map(float,_formula_components(center,ra,rb,model.sf_formula_model,model.k,wall_margin,
                                                                model.radii_margin_m,model.sigma_pa_m))
        if metrics_only:
            # Keep an overlap score for optimizers; report no distance SF.
            score=(extra['sf_contact_scale']-1. if sf is None else
                   0. if extra.get('sf_status')=='ELLIPSOIDS_TOUCH' else sf)
            rows.append({'md':float(md[i]),'sf':float(score)})
            continue
        extra.setdefault('sf_status','UNBOUNDED' if sf==math.inf else 'VALID')
        rows.append({'md':float(md[i]),'neighbor_md':float(nmd[j]+t*(nmd[j+1]-nmd[j])),
                     'reference_point':p.tolist(),'neighbor_point':q.tolist(),'center_distance':center,
                     'horizontal_distance':float(np.linalg.norm(delta[:2])),
                     'normal_distance':float(np.linalg.norm(delta-np.dot(delta,direction)*direction)),
                     'distance_d':clearance,'physical_clearance':center-wall_margin,
                     'reference_diameter_m':dia_a,'neighbor_diameter_m':dia_b,'reference_diameter_source':source_a,'neighbor_diameter_source':source_b,
                     'reference_radius':ra,'neighbor_radius':rb,'reference_radius_method':method1,
                     'neighbor_radius_method':method2,'distance_method':model.distance_method,
                     'sf_calculation_method':algorithm,'error_envelope_radius':boundary,'net_distance':clearance-boundary,'sf_formula_model':model.sf_formula_model,'sf_policy_version':SF_POLICY_VERSION,'sf':sf,'operating_sf':sf,**extra})
    if not rows:
        raise ValueError('所选距离关系在两条轨迹范围内没有有效交点，请检查井段或距离关系')
    return {'md':np.asarray([row['md'] for row in rows]),'sf':np.asarray([row['sf'] for row in rows])} if metrics_only else rows


def planned_interval(network, start_md):
    """Keep propagated history in the computation, expose only the new segment."""
    pairs=[]
    for original in network.get('results', []):
        rows=[row for row in original.get('profile', []) if row['md']>=start_md-1e-7]
        if not rows:
            continue
        center=min(rows,key=lambda row:row['center_distance'])
        minimum=min(rows,key=sf_order)
        risks=[{**risk,'start_md':max(start_md,risk['start_md'])} for risk in original.get('risk_segments',[]) if risk['end_md']>=start_md]
        pair={**original,'profile':rows,'min_distance':center['center_distance'],
              'reference_md':center['md'],'neighbor_md':center['neighbor_md'],
              'reference_point':center['reference_point'],'neighbor_point':center['neighbor_point'],
              'sf':minimum['sf'],'operating_sf':minimum['sf'],'sf_reference_md':minimum['md'],
              'sf_neighbor_md':minimum['neighbor_md'],'risk_segments':risks,
              **{k:v for k,v in minimum.items() if k in SF_DETAIL_FIELDS or k.startswith('sf_')}}
        pair['risk_level']=pair['operating_risk_level']=min((row['risk_level'] for row in rows),key={'RED':0,'ORANGE':1,'YELLOW':2,'BLUE':3}.get)
        if network.get('evaluation_from_md') is not None:
            # The scan already excluded the historical geometry after full
            # covariance propagation. Retain its continuous polyline minimum.
            for key in ('min_distance','reference_md','neighbor_md','reference_point','neighbor_point','risk_level','operating_risk_level'):
                if key in original:pair[key]=original[key]
        pairs.append(pair)
    network={**network,'results':pairs,'pairs':pairs,'nearest_pair':min(pairs,key=lambda p:p['min_distance'],default=None),
             'minimum_sf':min(pairs,key=sf_order)['sf'] if pairs else None,
             'sf_status':min(pairs,key=sf_order).get('sf_status') if pairs else None,
             'min_distance':min((p['min_distance'] for p in pairs),default=None),
             'risk_segments':[{**risk,'neighbor_well_id':p['neighbor_well_id']} for p in pairs for risk in p['risk_segments']],
             'scope':'新增再规划段（协方差由已钻历史连续传播）','start_md':start_md}
    network['operational_risk_level']=network['risk_level']=network['operating_risk_level']=min((p['risk_level'] for p in pairs),key={'RED':0,'ORANGE':1,'YELLOW':2,'BLUE':3}.get,default='UNKNOWN')
    return network
