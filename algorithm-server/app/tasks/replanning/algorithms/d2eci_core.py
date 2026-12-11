"""D2ECI R5 numerical core adapted from the supplied diffusion study.

Only numerical proposal/refinement code is included; no research data or I/O.
"""
import time
from collections import OrderedDict
import numpy as np
from scipy.optimize import minimize, least_squares
from scipy.special import softmax
from wellpath.geometry.arc import angles
from wellpath.planning.geometry_problem import WellControlProblem
from ..direction_closure import DirectionClosure
from .slsqp_eci import EndpointChart
from .stopping import OPTIMIZATION_TOLERANCE

RECIPES = {5: dict(steps=2, batch=4, prescreen=True, adaptive=True, fast=True)}

class BudgetStop(Exception):pass

class Oracle:
    def __init__(self,p,seconds):
        self.p=p;self.begin=time.perf_counter();self.deadline=self.begin+seconds
        self.geom_calls=0;self.full_calls=0;self.full_seconds=0.;self.geom_seconds=0.;self.trace=[]
        self.fullcache=OrderedDict();self.geomcache=OrderedDict();self.root_failures=0;self.bound_rejections=0;self.last_solver_x=None
        self.maxiter=int(p.cfg.get('solver',{}).get('maxiter',300))
        self.max_evaluations=int(p.cfg.get('solver',{}).get('max_function_evaluations',5000))
    def tick(self):
        if time.perf_counter()>self.deadline:raise BudgetStop('timeout_not_converged')
        if self.geom_calls+self.full_calls>=self.max_evaluations:
            raise BudgetStop('function_evaluation_limit')
    def geom(self,z):
        self.tick();z=np.asarray(z,float);key=z.tobytes()
        if key not in self.geomcache:
            t=time.perf_counter();e=WellControlProblem.evaluate(self.p,z);self.geom_seconds+=time.perf_counter()-t;self.geom_calls+=1;self.geomcache[key]=e
            if len(self.geomcache)>64:self.geomcache.popitem(last=False)
        return self.geomcache[key]
    def full(self,z):
        self.tick();z=np.asarray(z,float);key=z.tobytes()
        if key not in self.fullcache:
            t=time.perf_counter();e=self.p.evaluate(z);self.full_seconds+=time.perf_counter()-t;self.full_calls+=1;self.fullcache[key]=e
            if len(self.fullcache)>64:self.fullcache.popitem(last=False)
        return self.fullcache[key]
    def valid_box(self,z):
        return bool(np.isfinite(z).all() and np.min(z)>=-1e-10 and np.max(z)<=1+1e-10)
    def counters(self):return dict(full_calls=self.full_calls,geometry_calls=self.geom_calls,full_seconds=self.full_seconds,geometry_seconds=self.geom_seconds,root_failures=self.root_failures,bound_rejections=self.bound_rejections)

class Space:
    def __init__(self,o,x0,direction=False):
        self.o=o;self.p=o.p;self.direction=direction;self.chart=None;self.controls=False
        endpoint=(self.p.segment_types==['arc','straight','arc']
                  and self.p.arc_segment_model=='minimum_curvature'
                  and not hasattr(self.p,'_circle_target'))
        if not direction and not endpoint:
            self.controls=True;self.y0=np.asarray(x0,float).copy();self.dim=len(self.y0)
            return
        if direction:
            self.closure=DirectionClosure(self.p)
            e=o.geom(x0)
            knots=[]
            for j in self.closure.arc_indices[:-1]:
                i,a=angles(e['records'][j][3]);knots.extend([i,a%360])
            values=np.r_[knots,e['physical'][self.closure.free_lengths,2]]
            self.y0=(values-self.closure.lower)/(self.closure.upper-self.closure.lower)
        else:
            before=time.perf_counter()
            self.chart=EndpointChart(self.p,x0)
            # Chart constructor calls the full oracle once: include this cost.
            o.full_calls+=1;o.full_seconds+=time.perf_counter()-before
            self.y0=self.chart.project(self.chart.y0)
        self.dim=len(self.y0)
    def project(self,y):return np.clip(y,0,1) if self.direction or self.controls else self.chart.project(y)
    def decode(self,y):
        self.o.tick();y=self.project(y)
        if self.controls:z=y
        elif self.direction:
            physical,_=self.closure.unpack(y)
            if np.any(physical[:,2]<=0):raise ValueError('nonpositive_closure_length')
            z=self.p.pack(physical)
        else:z,_=self.chart.decode(y)
        if not self.o.valid_box(z):
            self.o.bound_rejections+=1;raise ValueError('decoded_controls_outside_original_bounds')
        return np.asarray(z,float)
    def grad(self,y):
        if self.chart is not None:return self.chart.gradient(self.project(y))
        h=1e-5;out=np.zeros(len(y))
        for j in range(len(y)):
            a=y.copy();b=y.copy();a[j]-=h;b[j]+=h
            out[j]=(self.objective(b)-self.objective(a))/(2*h)
        return out
    def objective(self,y):
        z=self.decode(y);return float(self.p.unpack(z)[:,2].sum()/self.p.scale)
    def geometry(self,y):
        z=self.decode(y)
        return np.asarray((self.o.full(z) if self.controls else self.o.geom(z))['g'],float)
    def repair(self,y):
        if not self.controls:return y
        cfg=self.p.cfg.get('solver',{})
        result=least_squares(lambda z:np.minimum(self.o.full(z)['g']-2e-7,0),
                             self.project(y),bounds=(0.,1.),
                             max_nfev=cfg.get('feasibility_max_nfev',200),
                             ftol=1e-10,xtol=1e-10,gtol=1e-10)
        return result.x

def weights(logits,adaptive):
    l=np.asarray(logits,float);temp=1.
    if adaptive and len(l)>1:
        # R2 measured near-uniform weights, NOT collapsed weights. Solve for
        # an ESS target in both temperature directions rather than only heat.
        target=min(float(len(l)),max(2.,.5*len(l)))
        spread=float(np.ptp(l))
        if spread>1e-14:
            lo,hi=-25.+np.log(spread),25.+np.log(spread)
            for _ in range(32):
                mid=(lo+hi)/2;w=softmax((l-l.max())/np.exp(mid))
                if 1/(w@w)<target:lo=mid
                else:hi=mid
            temp=float(np.exp(hi))
    w=softmax((l-l.max())/temp);return w,float(1/(w@w)),temp

def proposals(o,x0,round_id,method,seed,ablation=None):
    cfg=RECIPES[round_id];rng=np.random.default_rng(seed);history=[];pool=[]
    try:space=Space(o,x0)
    except ValueError:
        if round_id<2:return None,None,None,dict(history=[],failure='chart_construction_failed')
        space=Space(o,x0,direction=True)
    mu=space.y0.copy();betas=np.linspace(1e-4,.01,cfg['steps']+1);abar=np.cumprod(1-betas)
    for step in range(cfg['steps']):
        o.tick();sigma=float(np.sqrt(1-abar[-1-step]));batch=cfg['batch']
        eps=rng.normal(size=(batch,space.dim))
        if round_id>=5:
            eps[batch//2:]=-eps[:batch//2]
        # R5 gradient-conditioned Gaussian mean is an explicitly proposed
        # hybrid, not a trained score model nor a literal paper reproduction.
        if round_id>=5 and not space.direction and ablation!='random':
            try:
                gg=space.grad(mu);mu=space.project(mu-.2*gg/max(np.linalg.norm(gg),1e-12))
            except (ValueError,np.linalg.LinAlgError):pass
        Y=np.array([space.project(mu+sigma*e) for e in eps])
        valid=[];logits=[];partial=[]
        for y in Y:
            o.tick()
            try:
                y=space.repair(y);z=space.decode(y)
                e=o.geom(z) if cfg['prescreen'] and not space.controls else o.full(z)
                gg=np.asarray(e['g'],float)
                if cfg['prescreen'] and gg.min()<-1e-8:
                    partial.append((float(np.sum(np.minimum(gg,0)**2)),y,z));continue
                if not cfg['fast'] and cfg['prescreen']:e=o.full(z);gg=np.asarray(e['g'],float)
                violation=float(np.max(np.maximum(-gg,0)))
                f=float(e['physical'][:,2].sum()/o.p.scale)
                logit=-f/.1-min(violation**2,1e8)/.01
                valid.append((y.copy(),z.copy(),f));logits.append(logit)
            except (ValueError,np.linalg.LinAlgError):o.root_failures+=1
        if not valid:
            # A failed local chart does not establish physical infeasibility.
            # R2+ samples the alternative exact target-closure coordinates.
            if round_id>=2 and not space.direction and not space.controls:
                try:space=Space(o,x0,direction=True);mu=space.y0.copy()
                except ValueError:pass
            elif space.direction:
                mu=rng.uniform(size=space.dim)
            history.append(dict(step=step,candidates=batch,valid=0,ess=0,space='direction' if space.direction else 'endpoint'))
            continue
        w,ess,temp=weights(logits,cfg['adaptive'])
        if ablation=='random':w=np.full(len(valid),1/len(valid))
        # MC Gaussian score identity: (E_w[y]-mu)/sigma^2.  Projected finite
        # steps with constraints; this is not an exact diffusion law on a manifold.
        score=(sum(ww*r[0] for ww,r in zip(w,valid))-mu)/(sigma*sigma)
        mu=space.project(mu+sigma*sigma*score)
        history.append(dict(step=step,candidates=batch,valid=len(valid),ess=ess,temperature=temp,score_norm=np.linalg.norm(score),space='direction' if space.direction else 'endpoint'))
        pool.extend((r[2],r[0],r[1],space) for r in valid)
        if round_id>=5 and len(pool)>=2:break
    if not pool:return None,None,None,dict(history=history,failure='no_valid_generated_candidate',evaluated_initial_as_result=False)
    pool.sort(key=lambda r:r[0]);_,y,z,space=pool[0]
    yy=np.array([r[1] for r in pool if r[3] is space]);cov=np.cov(yy,rowvar=False) if len(yy)>1 else np.eye(space.dim)*.01
    cov=np.atleast_2d(cov)
    if cfg['adaptive']:
        cov=.75*cov+.25*np.trace(cov)/space.dim*np.eye(space.dim)
        eig,Q=np.linalg.eigh(cov);eig=np.clip(eig,max(eig.max()*.05,1e-5),1.)
        cov=(Q*eig)@Q.T
    cov+=1e-5*np.eye(space.dim)
    return space,y,z,dict(history=history,covariance=cov,pool_size=len(pool),failure=None,proposal_controls=z)

def fast_refine(o,space,y,cov,method,round_id,ablation=None):
    """Reduced constrained SQP with full-oracle safety cuts.

    Geometric inequalities are always present. Nonlinear safety evaluated at
    each outer output; rejected unsafe outputs add first-order safety cuts.
    Hence failures remain failures, rather than accepting an unsafe surrogate.
    """
    p=o.p;cuts=[];history=[];current=y.copy();last=None;termination='max_outer_iterations'
    T=np.eye(space.dim)
    if method=='D2AB-SQP' and ablation!='identity_metric':
        ev,Q=np.linalg.eigh(cov)
        if round_id>=5:ev=1+.5*ev/max(float(ev.max()),1e-8)
        T=(Q*np.sqrt(np.maximum(ev,1e-5)))@Q.T
        T/=max(np.linalg.norm(T,2),1e-8)
    # Coordinate preconditioning really enters the reduced SQP, as opposed to
    # reporting an unused precision matrix.
    for outer in range(4):
        o.tick();base=current.copy()
        objective_scale=p.scale if round_id>=5 else 1.
        def decode_u(u):return space.project(base+T@u)
        def objective(u):
            try:return objective_scale*space.objective(decode_u(u))
            except (ValueError,np.linalg.LinAlgError):return 1e6+float(u@u)
        def grad(u):
            try:return objective_scale*T.T@space.grad(decode_u(u))
            except (ValueError,np.linalg.LinAlgError):return np.zeros(space.dim)
        def constraints(u):
            yy=base+T@u
            try:gg=space.geometry(space.project(yy))
            except (ValueError,np.linalg.LinAlgError):gg=np.full(len(o.geom(space.decode(current))['g']),-1e3)
            if space.direction or space.controls:simple=np.r_[yy,1-yy]
            else:simple=np.r_[yy[:2],1-yy[:2],1-np.dot(yy[2:5],yy[2:5]),1-yy[5:],1+yy[5:]]
            ct=np.array([v+J@(yy-at) for at,v,J in cuts])
            return np.r_[gg,simple,ct.ravel()]
        def callback(u):
            o.tick()
            try:o.last_solver_x=space.decode(decode_u(u)).copy()
            except (ValueError,np.linalg.LinAlgError):pass
            row=dict(iteration=len(history),elapsed_seconds=time.perf_counter()-o.begin,objective=objective(u),outer=outer)
            history.append(row);o.trace.append(row)
        result=minimize(objective,np.zeros(space.dim),jac=grad,method='SLSQP',constraints=[dict(type='ineq',fun=constraints)],callback=callback,options=dict(maxiter=o.maxiter,ftol=1e-11*objective_scale))
        current=space.project(base+T@result.x)
        try:last=space.decode(current);e=o.full(last)
        except (ValueError,np.linalg.LinAlgError):termination='decode_failure';break
        g=np.asarray(e['g']);bound_ok=o.valid_box(last)
        if g.min()>=-1e-9 and bound_ok:
            # Independent same-chart projected gradient diagnostic. It is
            # sufficient for these runs only when other inequalities inactive.
            try:pg=float(np.linalg.norm(space.project(current-space.grad(current))-current,np.inf))
            except ValueError:pg=None
            if history:history[-1]['projected_gradient']=pg
            termination='reduced_sqp_converged' if result.success else 'reduced_sqp_not_converged';break
        active=np.argsort(g)[:min(12,len(g))];jac=np.zeros((len(active),space.dim))
        for j in range(space.dim):
            o.tick();a=current.copy();b=current.copy();a[j]-=2e-5;b[j]+=2e-5
            try:jac[:,j]=(o.full(space.decode(b))['g'][active]-o.full(space.decode(a))['g'][active])/(4e-5)
            except ValueError:continue
        cuts.extend((current.copy(),float(g[k]),jac[i].copy()) for i,k in enumerate(active))
    return last,dict(termination=termination,history=history,cut_count=len(cuts),coordinate_metric=T)

def implicit_secant_refine(o,space,y,cov,round_id,ablation=None):
    """Implicit projected secant descent with lazy nonlinear safety separation.

    Geometry participates in each line-search trial. Actual full safety is
    queried before and after the inner iteration. An unsafe oracle response
    invokes the cut-constrained SQP, never acceptance or x0 fallback.
    """
    current=y.copy();history=[];previous=None;alpha=1.;status='max_iterations'
    initial=space.decode(current)
    if min(o.full(initial)['g']) < -1e-9:
        return fast_refine(o,space,current,cov,'D2ECI',round_id,ablation)
    for it in range(o.maxiter):
        o.tick();z=space.decode(current);f=space.objective(current);gradient=space.grad(current)
        pg=float(np.linalg.norm(space.project(current-gradient)-current,np.inf))
        row=dict(iteration=it,elapsed_seconds=time.perf_counter()-o.begin,length_m=f*o.p.scale,projected_gradient=pg)
        history.append(row);o.trace.append(row);o.last_solver_x=z.copy()
        if min(o.geom(z)['g'])>=-1e-9 and pg<OPTIMIZATION_TOLERANCE:
            status='projected_gradient_tolerance';break
        if previous is not None:
            old,gg=previous;s=current-old;dg=gradient-gg
            if s@dg>1e-14:alpha=float(np.clip((s@s)/(s@dg),.1,1e5))
        accepted=False
        for backtrack in range(24):
            o.tick();candidate=space.project(current-alpha*gradient)
            try:
                cz=space.decode(candidate);cf=space.objective(candidate)
                good=min(o.geom(cz)['g'])>=-1e-9
            except (ValueError,np.linalg.LinAlgError):good=False
            if good and cf<=f+1e-4*float(gradient@(candidate-current)):
                previous=(current.copy(),gradient.copy());current=candidate;accepted=True;break
            alpha*=.5
        if not accepted:status='line_search_stalled_not_converged';break
    final=space.decode(current);safety=o.full(final)
    if min(safety['g']) < -1e-9:
        x,ref=fast_refine(o,space,current,cov,'D2ECI',round_id,ablation)
        ref['history']=history+ref['history'];ref['safety_feedback_required']=True
        return x,ref
    return final,dict(termination=status,history=history,cut_count=0,coordinate_metric=np.eye(space.dim),safety_feedback_required=False)
