"""Exact polyline segment distance using conservative midpoint bounds.

No nearest-k truncation: a better segment pair must lie within the current
upper bound plus both segment half-lengths. Long, sparse and zero-length
segments therefore remain candidates. Refinement uses the finite-segment
closest-point equations, in bounded NumPy batches.
"""
import numpy as np
from scipy.spatial import cKDTree

def centerline_minimum_distance(a,b,*,neighbor_geometry=None):
    a=np.asarray(a,float);b=np.asarray(b,float)
    if min(len(a),len(b))<2 or not np.isfinite(a).all() or not np.isfinite(b).all():raise ValueError('中心距需要两条有限的三维轨迹')
    av=np.diff(a,axis=0);am=a[:-1]+av/2
    ah=np.linalg.norm(av,axis=1)/2
    if neighbor_geometry is None:
        bv=np.diff(b,axis=0);bh_max=float(np.linalg.norm(bv,axis=1).max())/2
        tree=cKDTree(b[:-1]+bv/2);vertex_tree=cKDTree(b)
    else:
        _,bv,_,tree,bh_max=neighbor_geometry
        # This internal index is bound to the exact same immutable neighbor
        # domain by scan_pair, including any branch-prefix split.
        vertex_tree=neighbor_geometry.vertex_tree
        if vertex_tree is None:
            vertex_tree=cKDTree(b);neighbor_geometry.vertex_tree=vertex_tree
    d,j=vertex_tree.query(a);seed=int(np.argmin(d));best=float(d[seed]);j=int(j[seed])
    pair=(min(seed,len(av)-1),min(j,len(bv)-1));pa,pb=a[seed],b[j]
    refined=0
    for start in range(0,len(av),64):
        nearby=tree.query_ball_point(am[start:start+64],best+ah[start:start+64]+bh_max+1e-8,return_sorted=True)
        counts=np.array([len(x) for x in nearby]);size=int(counts.sum())
        if not size:continue
        ii=start+np.repeat(np.arange(len(counts)),counts);jj=np.concatenate([np.asarray(x,dtype=int) for x in nearby])
        u=av[ii];v=bv[jj];w=a[ii]-b[jj]
        aa=np.einsum('ij,ij->i',u,u);bb=np.einsum('ij,ij->i',u,v);cc=np.einsum('ij,ij->i',v,v);dd=np.einsum('ij,ij->i',u,w);ee=np.einsum('ij,ij->i',v,w)
        den=aa*cc-bb*bb;safea=np.maximum(aa,1e-30);safec=np.maximum(cc,1e-30)
        s=np.clip(np.divide(bb*ee-cc*dd,den,out=np.zeros(size),where=den>1e-24),0,1)
        s=np.where(cc<1e-24,np.clip(-dd/safea,0,1),s);s=np.where(aa<1e-24,0,s)
        t=np.where(cc<1e-24,0,(bb*s+ee)/safec)
        s=np.where(t<0,np.clip(-dd/safea,0,1),np.where(t>1,np.clip((bb-dd)/safea,0,1),s));s=np.where(aa<1e-24,0,s)
        t=np.clip(t,0,1);x=a[ii]+s[:,None]*u;y=b[jj]+t[:,None]*v
        distances=np.linalg.norm(x-y,axis=1);at=int(np.argmin(distances));refined+=size
        if distances[at]<best:
            best=float(distances[at]);pair=int(ii[at]),int(jj[at]);pa,pb=x[at],y[at]
    return dict(distance_m=best,segment_a=pair[0],segment_b=pair[1],point_a_m=pa.tolist(),point_b_m=pb.tolist(),refined_segment_pairs=refined,total_segment_pairs=len(av)*len(bv),method='exact-midpoint-bound-and-vectorized-finite-segments')
