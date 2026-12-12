"""Clear derived runtime caches after the gateway drains experiment jobs."""
def reset_runtime(wellbore_id,block_keys=(),preview=False,clear_actual_history=False):
    if wellbore_id<=0:raise ValueError('井眼编号无效')
    import re
    if len(block_keys)>1000000 or any(not isinstance(k,str) or not re.fullmatch('[0-9a-f]{64}',k) for k in block_keys):
        raise ValueError('防碰缓存标识无效')
    from .prediction.attitude_v1.runtime import runtime
    model=runtime();key=str(wellbore_id)
    with model.lock:
        manifest=model.manifest()
        if (any(job.get('status')=='RUNNING' for job in model.jobs.values()) if clear_actual_history else model.jobs.get(key,{}).get('status')=='RUNNING'):
            raise ValueError('增量训练尚未结束，请等待训练完成')
        removed_models=[]
        training=manifest.get('training_wells',{})
        if clear_actual_history:
            import json
            model_journal=model.root/'actual-cleanup-pending.json'
            if model_journal.exists():
                pending=json.loads(model_journal.read_text())
                if pending['wellbore_id']!=wellbore_id:raise ValueError('另一井眼的模型清理尚未完成')
                plan=pending['plan']
            else:plan=actual_history_model_plan(model,manifest,key)
            if preview:return {'wellbore_id':wellbore_id,'preview':True,**plan}
            import shutil
            # Publish the retained manifest before idempotent file removal so
            # a partial disk failure can be retried without missing weights.
            if not model_journal.exists():
                import os
                model.root.mkdir(parents=True,exist_ok=True)
                temporary=model_journal.with_suffix('.tmp')
                with temporary.open('w') as stream:
                    json.dump({'wellbore_id':wellbore_id,'plan':plan},stream)
                    stream.flush();os.fsync(stream.fileno())
                temporary.replace(model_journal)
            for version in plan['trained_models_removed']:
                manifest['versions'].pop(version,None)
            manifest['active']=plan['active_after_cleanup']
            manifest['versions'][manifest['active']]['status']='ACTIVE'
            model.save(manifest)
            for version in plan['trained_models_removed']:
                directory=model.path(version).parent
                if directory.exists():shutil.rmtree(directory)
                model.cache.pop(version,None)
                model.inference_pools.pop(version,None)
            relative=training.pop('system-'+key,None)
            if relative:(model.root/relative).unlink(missing_ok=True)
            manifest['active']=plan['active_after_cleanup']
            manifest['versions'][manifest['active']]['status']='ACTIVE'
            removed_models=plan['trained_models_removed']

        elif 'system-'+key in training:
            if preview:return {'wellbore_id':wellbore_id,'preview':True,'trained_models_removed':[v for v in manifest['versions'] if v!='att_t2_des_v1']}
            if set(training)!={'system-'+key}:
                raise ValueError('模型含其他井眼训练资料，须按模型来源拆分后清理')
            from .prediction.attitude_v1.runtime import BASE_ID
            import shutil
            for version in list(manifest['versions']):
                if version==BASE_ID:continue
                directory=model.path(version).parent.resolve()
                if directory.parent!=model.root.resolve():raise ValueError('模型存储路径异常')
                shutil.rmtree(directory);manifest['versions'].pop(version);model.cache.pop(version,None);removed_models.append(version)
            data=(model.root/training.pop('system-'+key)).resolve()
            if not data.is_relative_to(model.root.resolve()):raise ValueError('训练样本路径异常')
            data.unlink(missing_ok=True)
            manifest['active']=BASE_ID;manifest['versions'][BASE_ID]['status']='ACTIVE'
        if preview:return {'wellbore_id':wellbore_id,'preview':True,'trained_models_removed':removed_models}
        manifest.get('training_cursors',{}).pop(key,None)
        model.jobs.pop(key,None);model.save(manifest)
        if clear_actual_history:model_journal.unlink(missing_ok=True)
    from .anticollision import evaluation,geometry_cache,network_cache
    # These are derived caches. Official trajectories and saved calculations
    # remain in the gateway database and are rebuilt lazily when needed.
    with evaluation._cache() as db:
        db.execute('PRAGMA secure_delete=ON')
        blocks=0
        keys=sorted(set(block_keys))
        for start in range(0,len(keys),300):
            batch=keys[start:start+300]
            marks=','.join('?' for _ in batch)
            blocks+=db.execute('DELETE FROM scan_block WHERE cache_key IN ('+marks+')',batch).rowcount
            # Summary keys append the configured scan step to the block hash.
            db.executemany('DELETE FROM scan_block_summary WHERE cache_key>=? AND cache_key<?',[(key+':',key+';') for key in batch])
    db.close()
    with evaluation._prepared_lock:
        evaluation._prepared_cache.clear();evaluation._prepared_bytes=0
    with geometry_cache._lock:
        geometry_cache._entries.clear();geometry_cache._points=0
    with network_cache._lock:
        network_cache._entries.clear();network_cache._bytes=0
    return {'wellbore_id':wellbore_id,'training_cursor_removed':True,'trained_models_removed':removed_models,'derived_scan_blocks_removed':blocks,'memory_caches_cleared':True}


def actual_history_model_plan(model,manifest,key):
    """Inspect registered, hash-verified weights when old metadata lacks origin.

    An incremental child retains its parent's training set, so descendants of
    affected versions also depend on deleted inputs. Unrelated versions and
    other wells' sample files remain available.
    """
    from .prediction.attitude_v1.runtime import BASE_ID
    from .prediction.attitude_v1.serialization import load_legacy
    import hashlib
    affected=set()
    for version,metadata in manifest.get('versions',{}).items():
        if version==BASE_ID:continue
        path=model.path(version).resolve()
        if path.parent.parent!=model.root.resolve():raise ValueError('模型存储路径异常')
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=metadata.get('sha256'):
            raise ValueError('模型权重完整性检查失败，未执行物理清理')
        wells=metadata.get('training_well_names')
        if wells is None:wells=getattr(load_legacy(str(path)),'wells_tr',None)
        if wells is None:raise ValueError('模型缺少可核对的训练来源')
        if 'system-'+key in wells:affected.add(version)
    while True:
        children={v for v,m in manifest.get('versions',{}).items() if m.get('parent') in affected}
        if children<=affected:break
        affected.update(children)
    active=manifest['active']
    visited=set()
    while active in affected:
        if active in visited:raise ValueError('模型父版本关系存在循环')
        visited.add(active);active=manifest['versions'][active].get('parent') or BASE_ID
    relative=manifest.get('training_wells',{}).get('system-'+key)
    if relative and not (model.root/relative).resolve().is_relative_to(model.root.resolve()):
        raise ValueError('训练样本路径异常')
    if relative and any(name!='system-'+key and (model.root/path).resolve()==(model.root/relative).resolve() for name,path in manifest.get('training_wells',{}).items()):
        raise ValueError('训练样本仍被其他井眼使用')
    return {'trained_models_removed':sorted(affected),'active_after_cleanup':active,'training_samples_removed':bool(relative)}
