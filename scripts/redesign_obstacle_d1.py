"""Minimum-curvature integration and smooth isolated ACTUAL candidate geometry."""
import numpy as np
from verify_ae_obstacle_paper import axis_distances, tangents


def reduce(md,inc,azi,origin):
    raw=np.column_stack((md,inc,azi%360,np.zeros((len(md),3))))
    t=tangents(raw);beta=np.arctan2(np.linalg.norm(np.cross(t[:-1],t[1:]),axis=1),np.einsum('ij,ij->i',t[:-1],t[1:]))
    rf=np.ones(len(beta));use=beta>1e-10;rf[use]=2*np.tan(beta[use]/2)/beta[use]
    increments=np.diff(md)[:,None]*(t[:-1]+t[1:])/2*rf[:,None]
    raw[:,3:6]=np.vstack((origin,origin+np.cumsum(increments,axis=0)))
    return raw


def make_candidate(design,kop,pivot,rise,hold,fall,angle):
    md=design[:,0];offset=np.zeros(len(md))
    x=np.clip((md-pivot)/rise,0,1);up=x*x*(3-2*x)
    x=np.clip((md-pivot-rise-hold)/fall,0,1);down=x*x*(3-2*x)
    offset=angle*up*(1-down)
    offset[md<=kop]=0
    inc=design[:,1].copy();azi=(design[:,2]+offset)%360;azi[inc<1e-8]=0
    return reduce(md,inc,azi,design[0,3:6])
