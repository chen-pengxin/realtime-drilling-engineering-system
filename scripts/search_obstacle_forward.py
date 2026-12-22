"""Deterministic isolated forward obstacle search; no business writes."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from scipy.optimize import brentq
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'algorithm-server')]
from redesign_obstacle_d1 import reduce, tangents, axis_distances
SNAP=ROOT/'.local-runtime/obstacle-paper-review-20261212';OUT=ROOT/'outputs/obstacle-redesign-20261212/forward'

class Geometry:
 def __init__(self,neighbors,arrays,stride):
  ss=[];vv=[];oo=[]
  for i,n in enumerate(neighbors):
   a=arrays[str(n['survey_version_id'])][:,3:6];ids=np.unique(np.r_[np.arange(0,len(a),stride),len(a)-1]);a=a[ids]
   ss.append(a[:-1]);vv.append(np.diff(a,axis=0));oo.extend([i]*(len(a)-1))
  self.s=np.vstack(ss);self.v=np.vstack(vv);self.o=np.array(oo)
 def scan(self,a):
  out=[];owner=[];along=[]
  for row,u in zip(a,tangents(a)):
   w=self.s-row[3:6];ax=w@u;proj=w-ax[:,None]*u;pu=self.v@u;v=self.v-pu[:,None]*u
   f=np.clip(-np.einsum('ij,ij->i',proj,v)/np.maximum(np.einsum('ij,ij->i',v,v),1e-30),0,1)
   ds=np.linalg.norm(proj+f[:,None]*v,axis=1);j=np.argmin(ds)
   out.append(ds[j]);owner.append(self.o[j]);along.append(ax[j]+f[j]*pu[j])
  return np.array(out),np.array(owner),np.array(along)

def arc(p,u,v,angle,radius,md0,step=1):
 length=radius*angle;ss=np.r_[np.arange(step,length,step),length];th=ss/radius
 coords=p+radius*np.sin(th)[:,None]*u+radius*(1-np.cos(th))[:,None]*v
 tt=np.cos(th)[:,None]*u+np.sin(th)[:,None]*v
 inc=np.rad2deg(np.arctan2(np.linalg.norm(tt[:,:2],axis=1),tt[:,2]));azi=np.rad2deg(np.arctan2(tt[:,1],tt[:,0]))%360
 return np.column_stack((md0+ss,inc,azi,coords))

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--well',default='all');args=ap.parse_args()
 meta=json.loads((SNAP/'snapshot.json').read_text());z=np.load(SNAP/'snapshot.npz');arrays={k:z[k] for k in z.files};OUT.mkdir(parents=True,exist_ok=True)
 actual=[r for r in meta['versions'] if r['trajectory_kind']=='ACTUAL'];designs=[r for r in meta['versions'] if r['trajectory_kind']=='DESIGN' and (args.well=='all' or args.well in r['well_name'])]
 for f in OUT.glob('模拟*.json'):
  r=json.loads(f.read_text());own=next(x for x in actual if x['well_id']==r['well_id']);arrays[str(own['survey_version_id'])]=np.load(f.with_suffix('.npz'))['actual']
 for dr in designs:
  name=dr['well_name'];base=OUT/name
  if base.with_suffix('.json').exists():print('EXIST',name,flush=True);continue
  design=arrays[str(dr['survey_version_id'])];target=next(t for t in dr['targets'] if '无约束' not in t['geometry_json']);g=json.loads(target['geometry_json']);tp=np.array([g[k] for k in ('north','east','tvd')]);ti=np.argmin(np.linalg.norm(design[:,3:6]-tp,axis=1));ut=tangents(design[ti:ti+1])[0];tmd=design[ti,0]
  kopid=np.flatnonzero(design[:,1]>1e-6)[0]-1;kop=design[kopid,0];span=tmd-kop
  neighbors=[n for n in actual if n['block_name']==dr['block_name'] and n['well_id']!=dr['well_id']]
  d2=np.array([axis_distances(tp[None,:],ut,arrays[str(n['survey_version_id'])][:,3:6])[0][0] for n in neighbors])
  fast=Geometry(neighbors,arrays,30);exact=Geometry(neighbors,arrays,1);found=False;stats={}
  def fail(k):stats[k]=stats.get(k,0)+1
  # Build away from compact platform, then bend toward a genuinely forward neighbor.
  for trial,(dls,inc,azoff) in enumerate(__import__('itertools').product([6.,4.5],[45.,60.,30.,75.],[70.,-70.,110.,-110.,150.,-150.,35.,-35.]),1):
   azi=(design[min(kopid+100,len(design)-1),2]+azoff)%360
   length=inc/dls*30
   if length>span-80:continue
   stop=min(tmd+150,kop+length+450)
   md=np.unique(np.r_[design[:kopid+1,0],np.arange(kop+1,stop,1),stop]);ii=np.clip((md-kop)/length,0,1)*inc;phase=np.clip((md-kop-length*.4)/max(180,length),0,1);aa=(design[min(kopid+100,len(design)-1),2]+azoff*phase*phase*(3-2*phase))%360;aa[md<=kop]=0
   a=reduce(md,ii,aa,design[0,3:6]);ids=np.flatnonzero((md>=kop+max(70,length*.35))&(md<=tmd+120))[::15]
   val,_,_=fast.scan(a[ids]);safe=np.flatnonzero(val>=22)
   if not len(safe):fail('no_safe');continue
   for si in safe[::max(1,len(safe)//4)][:4]:
    anchor=ids[si];prefix=a[:anchor+1];p=prefix[-1,3:6];u=tangents(prefix[-1:])[0]
    pv,_,_=exact.scan(prefix[-1:])
    if pv[0]<21:fail('false_safe');continue
    # Freeze enough history to establish a real safe episode, without deleting any point.
    ss=np.arange(1.,41.);hold=np.column_stack((prefix[-1,0]+ss,np.full(len(ss),prefix[-1,1]),np.full(len(ss),prefix[-1,2]),p+ss[:,None]*u));prefix=np.vstack((prefix,hold));p=prefix[-1,3:6]
    aims=[]
    for ni,n in enumerate(neighbors):
     if d2[ni]<=10.1:continue
     points=arrays[str(n['survey_version_id'])][::80,3:6];w=points-p;ax=w@u;rad=np.linalg.norm(w-ax[:,None]*u,axis=1);dist=np.linalg.norm(w,axis=1)
     valid=(ax>60)&(rad>23)&(rad<1200)&(dist<2500)
     for q,aa,bb in zip(points[valid],ax[valid],rad[valid]):aims.append((float(np.arctan2(bb,aa)),ni,q))
    aims.sort(key=lambda x:x[0]);counts={};selected=[]
    for aim in aims:
     if counts.get(aim[1],0)>=3:continue
     counts[aim[1]]=counts.get(aim[1],0)+1;selected.append(aim)
     if len(selected)>=60:break
    for _,ni,q in selected:
     w=q-p;aa=float(w@u);v=w-aa*u;bb=float(np.linalg.norm(v));v/=bb
     radius=30/np.deg2rad(6.)
     def f(theta):return bb*np.cos(theta)-aa*np.sin(theta)+radius*(1-np.cos(theta))
     grid=np.linspace(1e-7,1.6,60);roots=np.flatnonzero(np.array([f(t) for t in grid])<0)
     if not len(roots):fail('no_arc');continue
     theta=brentq(f,1e-12,float(grid[roots[0]]));curve=arc(p,u,v,theta,radius,prefix[-1,0],step=5)
     if curve[-1,0]>tmd+250: # Only search the portion before first target MD.
      curve=curve[curve[:,0]<tmd+250]
     if not len(curve):continue
     vals,owns,alongs=fast.scan(curve);bad=np.flatnonzero(vals<19.5)
     if not len(bad):fail('no_return');continue
     cb=int(bad[0])
     if alongs[cb]<=20 or d2[int(owns[cb])]<=10.05:fail('coarse_behind_or_d2');continue
     if np.linalg.norm(curve[cb,3:6]-tp)<=215:fail('coarse_gap');continue
     upto=min(theta,float((curve[bad[0],0]-prefix[-1,0]+6)/radius));fine=arc(p,u,v,upto,radius,prefix[-1,0]);values,owner,along=exact.scan(fine);bad=np.flatnonzero(values<19.999)
     if not len(bad):fail('false_return');continue
     at=int(bad[0]);trigger=int(owner[at]);latest=fine[at];gap=float(np.linalg.norm(latest[3:6]-tp))
     if along[at]<=10:fail('behind');continue
     if d2[trigger]<=10.05:fail('d2');continue
     if gap<=220:fail('gap');continue
     # Local history is safe for >=40m; full-trajectory scan follows in joint validation.
     joined=np.vstack((prefix,fine[:at+1]));start=len(prefix)-41
     allvalues,allowner,allalong=exact.scan(joined[start:])
     if np.min(allvalues[:-1])<20 or allvalues[-1]>=20:fail('history');continue
     result={'status':'CANDIDATE','well':name,'well_id':dr['well_id'],'wellbore_id':dr['wellbore_id'],'baseline_design_version':dr['survey_version_id'],
      'safety_start_md':float(joined[start,0]),'latest_md':float(joined[-1,0]),'latest_d1_m':float(allvalues[-1]),'previous_d1_m':float(allvalues[-2]),
      'minimum_episode_history_d1_m':float(allvalues[:-1].min()),'latest_trigger_neighbor':neighbors[trigger]['well_name'],'trigger_neighbor_d2_m':float(d2[trigger]),
      'trigger_forward_distance_m':float(allalong[-1]),'target_gap_m':gap,'max_actual_dls_deg_per30m':float(np.max(np.rad2deg(np.arccos(np.clip(np.sum(tangents(joined)[:-1]*tangents(joined)[1:],axis=1),-1,1)))*30/np.diff(joined[:,0]))),
      'parameters':{'initial_build_dls':dls,'initial_inc':inc,'initial_azi':azi,'anchor_md':float(a[anchor,0]),'hold_m':40,'turn_radius':radius,'aim_neighbor':neighbors[ni]['well_name']},'rule':'Retained all-neighbor safe episode then latest first d1<20; triggering neighbor d2>10 and ahead; gap>200'}
     np.savez_compressed(base.with_suffix('.npz'),design=design,actual=joined);base.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');own=next(x for x in actual if x['well_id']==dr['well_id']);arrays[str(own['survey_version_id'])]=joined
     print('FOUND',json.dumps(result,ensure_ascii=False),flush=True);found=True;break
    if found:break
   if found:break
   if trial%1==0:print(name,'trial',trial,stats,flush=True)
  if not found:print('FAILED',name,stats,flush=True)
if __name__=='__main__':main()
