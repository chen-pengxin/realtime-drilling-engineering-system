"""Planning -> collision HTTP client. No in-process numerical fallback."""
from dataclasses import asdict
from contextlib import contextmanager
from contextvars import ContextVar
import os
import time
import urllib.error
import urllib.request
import orjson
import numpy as np
from .numeric_wire import encode,decode
_sessions=ContextVar('collision_sessions',default=None)


@contextmanager
def session_scope():
    sessions=[];token=_sessions.set(sessions)
    try:yield
    finally:
        for session in sessions:session.close()
        _sessions.reset(token)


def _request(path,payload,*,timeout_seconds=None,retry_capacity=True):
    base=os.getenv('DRILLING_COLLISION_URL','').strip()
    if not base:
        from app.service_roles import role
        if role()!='all':raise RuntimeError('再规划服务必须配置 DRILLING_COLLISION_URL')
        base=os.getenv('DRILLING_ALGORITHM_URL','http://127.0.0.1:8000')
    from urllib.parse import urlsplit
    base=base.removesuffix('/').removesuffix('/api/algorithm')
    if urlsplit(base).scheme not in {'http','https'}:raise RuntimeError('防碰服务地址必须使用 HTTP 或 HTTPS')
    headers={'Content-Type':'application/json','X-Algorithm-Token':os.getenv('DRILLING_SERVICE_TOKEN',''),
             'X-Collision-Profile-References':'1'}
    request=urllib.request.Request(base+'/api/algorithm/anti-collision/'+path,data=orjson.dumps(payload,option=orjson.OPT_SERIALIZE_NUMPY),headers=headers)
    deadline=time.monotonic()+(float(os.getenv('DRILLING_COLLISION_TIMEOUT_SECONDS','120')) if timeout_seconds is None else timeout_seconds)
    while True:
        try:
            with urllib.request.urlopen(request,timeout=max(.01,deadline-time.monotonic())) as response:
                result=orjson.loads(response.read())
                references=result.pop('_profile_references',None) if isinstance(result,dict) else None
                if references is not None:
                    result['pairs']=result['results']
                    index=references['nearest_pair_index']
                    if index is not None:
                        result['nearest_pair']['profile']=result['results'][index]['profile']
                return result
        except urllib.error.HTTPError as error:
            if error.code==409 and path in {'planning/evaluate','planning/rank'}:
                error.close();raise ContextExpired() from error
            # Independent solvers share bounded collision capacity. Queue by
            # retrying admission; the outer planning deadline still applies.
            if retry_capacity and error.code in {429,503} and deadline-time.monotonic()>.1:
                error.close();time.sleep(min(.1,deadline-time.monotonic()));continue
            body=error.read(2048).decode('utf-8',errors='replace');error.close()
            raise CollisionServiceError(error.code,body) from error
        except (OSError,ValueError) as error:
            raise RuntimeError('防碰服务不可用，不能确认再规划可行性') from error


class ContextExpired(RuntimeError):pass


class CollisionServiceError(RuntimeError):
    def __init__(self,status_code,body):
        self.status_code=status_code
        try:self.detail=orjson.loads(body).get('detail',body)
        except (ValueError,AttributeError):self.detail=body
        super().__init__('防碰服务调用失败（HTTP '+str(status_code)+'）：'+body)



def _policy_payload(policy):
    # The diameter curve is station data on the survey. Keep the public and
    # internal policy overloads free of transient preparation attributes.
    fields=asdict(policy)
    fields.pop('survey_diameter_profile',None)
    return fields


class CollisionSession:
    def __init__(self,obstacles,step,policy,profiles=None,centerline=None):
        if profiles is not None and len(profiles)!=len(obstacles):raise ValueError('邻井与误差参数数量不匹配')
        self.payload=encode(dict(obstacles=[[[s.md,s.inclination,s.azimuth,s.north,s.east,s.tvd] for s in rows] for rows in obstacles],
            step=step,policy=_policy_payload(policy),profiles=profiles or [None]*len(obstacles),centerline=centerline))
        self.context=None
        if _sessions.get() is not None:_sessions.get().append(self)

    def evaluate(self,md,points,inc,azi,u,*,centerline=None,dense=False,evaluation=None):
        return self._context_request('evaluate',dict(md=np.asarray(md),points=np.asarray(points),inc=np.asarray(inc),azi=np.asarray(azi),u=u,centerline=centerline,dense=dense,evaluation=evaluation))

    def score_candidates(self,points,start_radius):
        # The rank service consumes a dense n×m×3 array.  Initializers may
        # naturally provide batches as lists of paths, so normalize the wire
        # shape here instead of relying on callers to know the transport type.
        return self._context_request('rank',dict(points=np.asarray(points,dtype=float),start_radius=start_radius))['scores']

    def _context_request(self,path,value):
        if self.context is None:self.context=_request('planning/context',self.payload)['context']
        payload=encode(dict(context=self.context,**value))
        try:return decode(_request('planning/'+path,payload))
        except ContextExpired:
            self.context=_request('planning/context',self.payload)['context']
            payload['context']=self.context
            return decode(_request('planning/'+path,payload))

    def close(self):
        if self.context is not None:
            try:_request('planning/release',{'context':self.context},timeout_seconds=1,retry_capacity=False)
            except RuntimeError:pass
            self.context=None


def _survey(rows,profile=None):
    return dict(canonical_coordinates=True,stations=[s.to_dict() for s in rows],uncertainty=profile)


def scan_network(reference,neighbors,step,error_model,*,reference_uncertainty=None,neighbor_uncertainties=None,evaluation_from_md=None,screening=None,thresholds=None,reference_identity=None,**unused):
    from .survey_wire import compact_surveys
    profiles=neighbor_uncertainties or [None]*len(neighbors)
    if len(profiles)!=len(neighbors):raise ValueError('邻井与误差参数数量不匹配')
    payload=dict(reference_well_id=(reference_identity or (1,1))[0] or 1,reference_survey_version_id=(reference_identity or (1,1))[1] or 1,reference=_survey(reference,reference_uncertainty),
        neighbors=[dict(_survey(rows,p),well_id=wid or i+2,survey_version_id=vid or i+2) for i,((wid,vid,rows),p) in enumerate(zip(neighbors,profiles))],
        step=step,error_model=_policy_payload(error_model),evaluation_from_md=evaluation_from_md,screening=screening or {})
    # Placeholder reference identity is transport-only: real immutable identities
    # remain on neighbor records and the enclosing planning input snapshot.
    identities={n['survey_version_id'] for n in payload['neighbors']}
    if not reference_identity or not reference_identity[1]:payload['reference_survey_version_id']=max(identities|{1})+1
    if thresholds is not None:payload['thresholds']=asdict(thresholds)
    for key in ('incremental_from_md','incremental_to_md','evaluation_checkpoints_md','profile_mode','known_profile_blocks'):
        if key in unused:payload[key]=unused[key]
    # Reuse the service's existing lossless geometry format. Avoid parsing
    # six JSON scalars per station before the actual scene-risk scan begins.
    payload['neighbors']=compact_surveys(payload['neighbors'])
    result=_request('network-scan',payload)
    result['pairs']=result.get('results',[])
    return result


def review(reference,neighbors,step,policy,start_md,**kwargs):
    # The service owns both interval filtering and engineering summary minima.
    timeout=kwargs.pop('timeout_seconds',None)
    topologies=kwargs.pop('neighbor_topologies',None) or [None]*len(neighbors)
    if len(topologies)!=len(neighbors):raise ValueError('邻井分支资料与所选版本数不一致')
    profiles=kwargs.pop('neighbor_uncertainties',None) or [None]*len(neighbors)
    if len(profiles)!=len(neighbors):raise ValueError('邻井与误差参数数量不匹配')
    payload=dict(reference=[s.to_dict() for s in reference],neighbors=[dict(well_id=w,survey_version_id=v,stations=[s.to_dict() for s in rows],uncertainty=p,branch_topology=t) for (w,v,rows),p,t in zip(neighbors,profiles,topologies)],
        step=step,error_model=_policy_payload(policy),start_md=start_md,**kwargs)
    return _request('planning/review',payload,timeout_seconds=timeout)


def native_summary(final,neighbors,identities):
    return _request('planning/native-summary',encode(dict(final=final,neighbors=neighbors,identities=identities)))
