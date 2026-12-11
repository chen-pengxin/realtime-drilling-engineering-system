/* Temporary read-only browser monitor. Run as a Chrome DevTools Snippet.
 * Copy the actual GET .../connectors/<id>/runs?... URL from Network, then:
 * rdesAcceptanceWatch.start('copied URL')
 * rdesAcceptanceWatch.stop() stops it. Reload removes all state.
 */
(() => {
  window.rdesAcceptanceWatch?.stop();
  let timer, endTimer, controller, current, busy = false, polls = 0;
  let observations = [], seen = new Set();
  const parse = value => { try { return typeof value === 'string' ? JSON.parse(value) : value || {}; } catch { return {}; } };
  function columns(row) {
    const timing = parse(row.timings_json);
    const value = key => row[key] ?? '未测';
    return {
      '日志ID': row.run_id, '服务器时间': row.create_time ?? row.created_at,
      '方向': timing.direction ?? '未记录', '结果': row.outcome,
      '接收': value('received_count'), '发送': value('sent_count'),
      '对账': value('acknowledged_count'), '重复': value('duplicate_count'),
      '隔离': value('isolated_count'), '补拉': value('backfill_count'),
      '重连次数': value('reconnect_count'), '时间偏差ms': value('source_time_skew_ms'),
      '时间对齐样本数': timing.timestamp_alignment_samples ?? '未测',
      '测斜版本': value('survey_version_id'), '日志保留至': value('retention_until'),
    };
  }
  function stop() {
    clearInterval(timer); timer = null;
    clearTimeout(endTimer); endTimer = null;
    controller?.abort();
    current = null;
  }
  async function tick() {
    if (busy || !current) return;
    const url = current;
    busy = true;
    const abort = new AbortController(); controller = abort;
    const timeout = setTimeout(() => abort.abort(), 8000);
    try {
      const headers = { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' };
      const match = document.cookie.split('; ').find(item => item.startsWith('Admin-Token='));
      const token = match ? decodeURIComponent(match.slice('Admin-Token='.length)) : '';
      if (token && token !== 'shiro-session') headers.Authorization = 'Bearer ' + token;
      const response = await fetch(url.href, { method: 'GET', credentials: 'same-origin', headers, signal: abort.signal, cache: 'no-store' });
      if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw Error('HTTP ' + response.status + '；请检查登录和权限');
      const body = await response.json();
      if (body.code != null && Number(body.code) !== 200) throw Error('接口未成功；code=' + body.code);
      if (!Array.isArray(body.rows)) throw Error('响应没有 rows；请复制运行日志 GET 地址');
      if (current !== url) return;
      for (const row of body.rows) {
        if (row.run_id == null || seen.has(String(row.run_id))) continue;
        seen.add(String(row.run_id)); observations.push(columns(row));
      }
      observations = observations.slice(-500);
      if (seen.size > 5000) { console.warn('已达到观察上限，停止；可导出本次保留的最多500条日志'); stop(); }
      console.info('真实运行日志', new Date().toISOString(), '服务器总数', body.total, '本次保留', observations.length, '仅已观察窗口；不计算重连耗时，不代替正式测点核对');
      console.table(body.rows.slice(0, 20).map(columns));
    } catch (error) {
      if (current === url) { console.error('观察停止：' + error.message + '。未将失败结果填为0或通过。'); stop(); }
    } finally {
      clearTimeout(timeout); busy = false;
      if (current === url && ++polls >= 150) { console.info('已观察150轮，自动停止'); stop(); }
    }
  }
  window.rdesAcceptanceWatch = {
    start(input) {
      if (busy) throw Error('上一请求尚未结束，请稍后再启动');
      const url = new URL(input, location.origin);
      if (url.origin !== location.origin || !/\/api\/drilling\/centers\/connectors\/\d+\/runs$/.test(url.pathname) || !/^\d+$/.test(url.searchParams.get('wellGroupId') || '')) throw Error('只能使用当前站点、指定井组的连接器运行日志 GET 地址');
      url.searchParams.set('pageNum', '1'); url.searchParams.set('pageSize', '100');
      url.searchParams.set('sort', 'record_id'); url.searchParams.set('order', 'desc');
      url.searchParams.delete('status');
      stop(); observations = []; seen = new Set(); polls = 0; current = url;
      void tick(); timer = setInterval(tick, 2000);
      endTimer = setTimeout(() => { console.info('已观察5分钟，自动停止'); stop(); }, 300000);
    },
    stop,
    rows: () => observations.map(row => ({ ...row })),
    exportCsv() {
      const rows = observations;
      if (!rows.length) throw Error('没有已观察日志可导出');
      const keys = Object.keys(rows[0]), quote = value => '"' + String(value ?? '').replaceAll('"', '""') + '"';
      const csv = '\uFEFF' + [keys, ...rows.map(row => keys.map(key => row[key]))].map(row => row.map(quote).join(',')).join('\r\n');
      const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
      const link = document.createElement('a'); link.href = url; link.download = '连接器本次观察日志.csv'; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  };
  console.info('临时观察器已加载。start(运行日志完整URL) 启动；stop() 停止；exportCsv() 下载本次观察。全部请求为 GET，不启用连接器、不发测试数据。');
})();
