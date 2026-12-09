"""Version-scoped uncertainty output for the measurement dialog."""
import time
import numpy as np
from wellpath.api import calculate_uncertainty
from wellpath.anticollision.error_models.schema import _model_type
from app.tasks.anticollision.evaluation import ErrorModelConfig,clean_json


def uncertainty_view(payload):
    started=time.perf_counter();rows=payload['stations']
    model=ErrorModelConfig(**payload['error_model']).for_survey(payload.get('profile'))
    settings=model.resolved();kind=_model_type(settings)
    raw=np.asarray([[r[k] for k in ('md','inclination','azimuth','north','east','tvd')] for r in rows],dtype=float)
    if len(raw)<2 or not np.isfinite(raw).all():raise ValueError('误差传播至少需要两个完整有效测点')
    md=raw[:,0]-raw[0,0] if kind in ('iscwsa_rev0','iscwsa','wdw') else raw[:,0]
    result=calculate_uncertainty(md,raw[:,1],raw[:,2],raw[:,3:],settings)
    cov=result['covariance_nev_m2'];records=[]
    for i,row in enumerate(rows):
        item={'md':row['md'],'radius_m':result['radius_m'][i],'expanded_radius_m':result['radius_m'][i]*model.k,'north':row['north'],'east':row['east'],'tvd':row['tvd']}
        if row.get('source_covariance_nev_m2') is not None:
            source=np.asarray(row['source_covariance_nev_m2'],dtype=float)
            if source.shape==(3,3) and np.isfinite(source).all():item.update(source_covariance_nev_m2=source,source_radius_m=np.sqrt(max(np.linalg.eigvalsh(source).max(),0)))
        if cov is not None:
            matrix=np.asarray(cov[i]);values,vectors=np.linalg.eigh(matrix)
            if np.min(values)<-1e-7:raise ValueError('误差传播得到非半正定协方差矩阵')
            axes=np.sqrt(np.maximum(values,0))[::-1]
            item.update(cov_nn=matrix[0,0],cov_ne=matrix[0,1],cov_nt=matrix[0,2],cov_ee=matrix[1,1],cov_et=matrix[1,2],cov_tt=matrix[2,2],sigma_n=np.sqrt(max(matrix[0,0],0)),sigma_e=np.sqrt(max(matrix[1,1],0)),sigma_t=np.sqrt(max(matrix[2,2],0)),semi_major=axes[0],semi_middle=axes[1],semi_minor=axes[2],eigenvectors=vectors[:,::-1],covariance_nev_m2=matrix)
        records.append(item)
    return clean_json({'model':kind,'k':model.k,'sf_method':model.sf_method,'settings':settings,'tie_on_md':raw[0,0],'records':records,'details':result.get('details',{}),'parameter_source':(payload.get('profile') or {}).get('parameter_source','ENGINEERING_DEFAULT'),'timings':{'uncertainty_ms':(time.perf_counter()-started)*1000}})
