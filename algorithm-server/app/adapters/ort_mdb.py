"""Read OrtRTD tables without routing non-survey rows through the survey parser."""
import hashlib
import json
from pathlib import Path
import shutil
from app.shared import subprocess_safe as subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from app.shared.runtime_configuration import get as runtime_value


def read_tables(content):
    """Export all user tables; preserve column order, nulls and binary bytes as hex."""
    helper = Path(__file__).resolve().parents[2] / 'tools/legacy-office-reader/target/legacy-office-reader.jar'
    java = shutil.which('java')
    if not helper.is_file() or not java:
        raise ValueError('MDB 读取组件未安装，请构建 tools/legacy-office-reader')
    with tempfile.TemporaryDirectory(prefix='drilling-mdb-') as tmp:
        source = Path(tmp) / 'source.mdb'
        source.write_bytes(content)
        try:
            run = subprocess.run([java, '-Xmx128m', '-cp', str(helper),
                                  'com.drilling.documents.AccessDatabaseReader', str(source)],
                                 capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError('MDB 读取组件启动失败或读取超时') from exc
    if run.returncode:
        if b'MDB_ROW_LIMIT' in run.stderr:
            raise ValueError('单个 MDB 文件最多接入 100000 行')
        if b'ClassNotFoundException: com.drilling.documents.AccessDatabaseReader' in run.stderr:
            raise ValueError('请重新构建 MDB 读取组件 tools/legacy-office-reader')
        raise ValueError('MDB 内容无法完整读取；请核对文件格式、加密状态和字段类型')
    tables = json.loads(run.stdout)
    return {name: (table['columns'], table['rows']) for name, table in tables.items()}


def survey_rows(tables, config):
    from .connector_pull import _map_rows
    by_name = {name.casefold(): table for name, table in tables.items()}
    columns, rows = by_name.get(str(config.get('table') or 'Path').casefold(), ((), ()))
    if not rows:
        columns, rows = by_name.get('well', ((), ()))
    return _map_rows([dict(zip(columns, values)) for values in rows], config)


def page_tables(tables, prior, limit):
    from .connector_files import _hash
    catalog, page, states = [], [], {}
    for name, (columns, rows) in tables.items():
        previous = prior.get(name, {})
        offset = min(len(rows), int(previous.get('offset', 0)))
        # Upstream software can revise a prefix. Re-read it, retaining the new
        # row revision and idempotently recognizing unchanged observations.
        if offset and _hash([columns, rows[:offset]]) != previous.get('prefix'):
            offset = 0
        end = min(len(rows), offset + limit - len(page))
        for i in range(offset, end):
            page.append({'table': name, 'row_no': i + 1, 'values': dict(zip(columns, rows[i])),
                         'row_hash': _hash([columns, rows[i]])})
        states[name] = {'offset': end, 'prefix': _hash([columns, rows[:end]])}
        catalog.append({'table': name, 'columns': columns, 'row_count': len(rows), 'read_count': end})
    return catalog, page, states


def fetch_state_complete(prior, archive_only):
    return bool(prior.get('mdb_archive_complete') if archive_only else prior.get('complete') and 'mdb_tables' in prior)


def read_sources(payload, limit, sources, fetch):
    from .connector_files import _hash, _page
    config = payload.get('config') or {}
    archive_only = payload.get('mdbArchiveOnly') is True
    cursor = payload.get('cursor') or {}
    previous_files = cursor.get('file_sources') or {}
    keys = {_hash(source[0]) for source in sources}
    states = {key: value for key, value in previous_files.items() if key in keys}
    errors = {key: value for key, value in (cursor.get('file_source_errors') or {}).items() if key in keys}
    start = int(cursor.get('file_scan_offset', 0)) % len(sources) if sources else 0
    ordered = sources[start:] + sources[:start]
    selected = ordered[:runtime_value('connector.filesPerPoll')]
    surveys, pages = [], []
    raw_count = attempted = 0
    with ThreadPoolExecutor(max_workers=runtime_value('connector.filesPerPoll')) as pool:
        futures = []
        for source in selected:
            key = _hash(source[0]); prior = states.get(key, {})
            # Older cursors refer only to Path/Well. Do not let their matched
            # file marker hide all of the other MDB tables on upgrade.
            fetch_state = {**prior, 'complete': fetch_state_complete(prior, archive_only)}
            futures.append((source, key, prior, pool.submit(fetch, source, fetch_state, payload)))
        for source, key, prior, future in futures:
            if raw_count >= limit or len(surveys) >= limit:
                break
            attempted += 1
            try:
                content, metadata = future.result()
                if content is None:
                    if not prior.get('mdb_survey_error'):
                        errors.pop(key, None)
                    continue
                if not content or len(content) > runtime_value('connector.maxFileMiB') * 1024 * 1024:
                    raise ValueError('MDB 源文件为空或超过采集文件大小限制')
                digest = hashlib.sha256(content).hexdigest()
                if fetch_state_complete(prior, archive_only) and prior.get('content_hash') == digest:
                    states[key] = {**prior, **metadata}
                    if not prior.get('mdb_survey_error'):
                        errors.pop(key, None)
                    continue
                tables = read_tables(content)
                catalog, rows, raw_state = page_tables(tables, prior.get('mdb_tables', {}), limit-raw_count)
                pages.append({'file_key': key, 'file_name': source[2], 'tables': catalog, 'rows': rows})
                raw_count += len(rows)
                survey_state = prior.get('mdb_survey', prior)
                issue = None
                try:
                    if not archive_only:
                        parsed = survey_rows(tables, config)
                        batch, survey_state = _page(parsed, survey_state, limit-len(surveys))
                        surveys.extend(batch)
                        errors.pop(key, None)
                except ValueError as exc:
                    issue = str(exc)[:280]
                    errors[key] = {'file': source[2], 'message': '测斜：' + issue}
                states[key] = {**metadata, 'content_hash': digest, 'mdb_tables': raw_state,
                               'mdb_survey': survey_state, 'mdb_survey_error': issue,
                               'mdb_archive_complete': all(t['row_count'] == t['read_count'] for t in catalog),
                               'complete': not archive_only and (issue is not None or survey_state.get('complete', False)) and
                                           all(t['row_count'] == t['read_count'] for t in catalog)}
            except Exception as exc:
                message = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                errors[key] = {'file': source[2], 'message': message[:300]}
    def depth(row):
        try:
            return float(row.get('md') or 0)
        except (ValueError, TypeError):
            return float('inf')
    surveys.sort(key=depth)
    arrived = time.time_ns() // 1_000_000
    if payload.get('includeArrivalMetadata'):
        surveys = [{**row, '_connector_received_at_epoch_ms': arrived} for row in surveys]
    return {'records': surveys, 'mdb_pages': pages, 'mdb_received_at_ms': arrived, 'transport': 'CONNECTED',
            'cursor': {'file_sources': states, 'file_scan_offset': (start + attempted) % len(sources) if sources else 0,
                       'file_source_errors': errors, 'source_errors': list(errors.values()),
                       'source_file_count': len(sources), 'checked_file_count': attempted}}
