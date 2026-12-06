"""Clear derived runtime caches after the gateway drains experiment jobs."""
def reset_runtime(wellbore_id,block_keys=()):
    if wellbore_id<=0:raise ValueError('井眼编号无效')
    import re
    if len(block_keys)>100000 or any(not isinstance(k,str) or not re.fullmatch('[0-9a-f]{64}',k) for k in block_keys):
        raise ValueError('防碰缓存标识无效')
    from .prediction.attitude_v1.runtime import runtime
    model=runtime();key=str(wellbore_id)
    with model.lock:
        manifest=model.manifest()
        if model.jobs.get(key,{}).get('status')=='RUNNING':
            raise ValueError('该井眼的增量训练尚未结束')
        removed_models=[]
        training=manifest.get('training_wells',{})
        if 'system-'+key in training:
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
        manifest.get('training_cursors',{}).pop(key,None)
        model.jobs.pop(key,None);model.save(manifest)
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
