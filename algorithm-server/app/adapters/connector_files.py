"""Bounded polling of changing survey files, separate from uploaded source documents."""
from concurrent.futures import ThreadPoolExecutor
import fnmatch
import hashlib
import io
import json
import math
import os
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import zipfile
import subprocess
import tempfile

from app.shared.runtime_configuration import get as runtime_value


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':'), default=str).encode()).hexdigest()


def _station(row):
    values = []
    for key in ('md', 'inclination', 'azimuth'):
        try:
            value = float(row[key])
            if not math.isfinite(value):
                raise ValueError('nonfinite')
            values.append((value % 360 if key == 'azimuth' else value) or 0.0)
        except (KeyError, TypeError, ValueError):
            values.append(str(row.get(key)))
    return values + [row.get('_parse_error')]


def _prefix(rows):
    return _hash([_station(row) for row in rows])


def _sources(payload):
    config = payload.get('config') or {}
    suffixes = ({'.csv'} if payload['type'] == 'CSV' else
                {'.xls', '.xlsx'} if payload['type'] == 'EXCEL' else {'.mdb'})
    mode = config.get('fileSourceMode')
    if mode == 'DIRECTORY':
        setting = os.getenv('DRILLING_FILE_SOURCE_ROOT') or os.getenv('TRAIN_DATA_ROOT')
        if not setting:
            raise ValueError('请配置服务端 DRILLING_FILE_SOURCE_ROOT')
        raw = Path(str(payload.get('endpoint') or ''))
        if not raw.is_absolute():
            raise ValueError('采集目录必须为服务端绝对路径')
        root, folder = Path(setting).expanduser().resolve(), raw.resolve()
        if not folder.is_relative_to(root) or not folder.is_dir():
            raise ValueError('采集目录必须位于服务端授权目录且已经存在')
        pattern = str(config.get('filePattern') or '*')
        if len(pattern) > 128 or '/' in pattern or '\\' in pattern:
            raise ValueError('文件匹配规则只能包含文件名，不能包含目录')
        sources = []
        for child in folder.iterdir():
            if child.name.startswith(('~$', '.')) or child.suffix.lower() not in suffixes:
                continue
            if not fnmatch.fnmatchcase(child.name, pattern):
                continue
            resolved = child.resolve()
            if child.is_symlink() or not resolved.is_relative_to(root) or not child.is_file():
                continue
            sources.append((str(child), child.suffix.lower()[1:], child.name))
            if len(sources) > runtime_value('connector.maxSources'):
                raise ValueError(f"单个连接器最多采集{runtime_value('connector.maxSources')}个文件，请缩小文件匹配范围")
        return sorted(sources)
    if mode != 'HTTP':
        raise ValueError('文件轮询需要选择服务器目录或HTTP文件列表')
    urls = config.get('fileUrls')
    if not isinstance(urls, list) or not 1 <= len(urls) <= runtime_value('connector.maxSources') or len(set(urls)) != len(urls):
        raise ValueError('HTTP文件列表需要1～50个不重复的地址')
    sources = []
    for url in urls:
        parsed = urlparse(str(url))
        if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError('文件地址必须为不包含账号密码的HTTP(S)地址')
        suffix = Path(parsed.path).suffix.lower()
        if suffix and suffix not in suffixes:
            raise ValueError('文件地址后缀与连接器类型不一致；无后缀Excel接口按xlsx读取')
        sources.append((str(url), suffix[1:] or {'CSV': 'csv', 'EXCEL': 'xlsx', 'ACCESS_MDB': 'mdb'}[payload['type']],
                        Path(parsed.path).name or '轨迹接口'))
    return sources


def _fetch(source, state, payload):
    location, suffix, name = source
    config = payload.get('config') or {}
    complete = bool(state.get('complete'))
    if config['fileSourceMode'] == 'DIRECTORY':
        path = Path(location)
        if path.is_symlink():
            raise ValueError('采集文件不能是符号链接')
        before = path.stat()
        marker = f'{before.st_dev}:{before.st_ino}:{before.st_mtime_ns}:{before.st_ctime_ns}:{before.st_size}'
        if complete and marker == state.get('file_marker'):
            return None, {}
        if before.st_size > (runtime_value('connector.maxFileMiB') * 1024 * 1024):
            raise ValueError(f"单个采集文件不能超过{runtime_value('connector.maxFileMiB')}MiB")
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        with os.fdopen(fd, 'rb') as stream:
            content = stream.read((runtime_value('connector.maxFileMiB') * 1024 * 1024) + 1)
        after = path.stat()
        if (before.st_ino, before.st_mtime_ns, before.st_ctime_ns, before.st_size) != (after.st_ino, after.st_mtime_ns, after.st_ctime_ns, after.st_size):
            raise ValueError('源文件正在写入，下轮重试')
        return content, {'file_marker': marker}
    headers = {}
    if payload.get('credential'):
        headers['Authorization'] = str(payload['credential'])
    if complete:
        if state.get('etag'):
            headers['If-None-Match'] = state['etag']
        if state.get('last_modified'):
            headers['If-Modified-Since'] = state['last_modified']
    timeout = min(5, max(1, float(config.get('timeoutSeconds', 5))))
    try:
        deadline = time.monotonic() + timeout
        with urlopen(Request(location, headers=headers), timeout=timeout) as response:
            chunks, size = [], 0
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError('file read deadline')
                chunk = response.read1(min(65536, (runtime_value('connector.maxFileMiB') * 1024 * 1024) + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > (runtime_value('connector.maxFileMiB') * 1024 * 1024):
                    raise ValueError(f"单个采集文件不能超过{runtime_value('connector.maxFileMiB')}MiB")
            content = b''.join(chunks)
            return content, {'etag': response.headers.get('ETag'),
                             'last_modified': response.headers.get('Last-Modified')}
    except HTTPError as exc:
        if exc.code == 304 and complete:
            return None, {}
        raise


def _page(rows, previous, limit):
    offset = max(0, int(previous.get('offset', 0)))
    prefix = previous.get('prefix_hash')
    if prefix and (offset > len(rows) or _prefix(rows[:offset]) != prefix):
        anchor = previous.get('last_row_hash')
        found = next((i for i in range(len(rows)-1, -1, -1) if _hash(_station(rows[i])) == anchor), None)
        if found is not None and found != offset-1:
            offset = found + 1
        else:
            try:
                forward = bool(rows) and all(math.isfinite(float(row['md'])) and
                                             float(row['md']) > float(previous['last_md']) for row in rows)
            except (KeyError, TypeError, ValueError):
                forward = False
            if forward:
                offset = 0
            else:
                raise ValueError('源文件已修改或移除已采集测点，请核对历史修订；该文件本轮未推进')
    batch = rows[offset:offset + limit]
    end = offset + len(batch)
    state = {'offset': end, 'prefix_hash': _prefix(rows[:end]), 'complete': end >= len(rows)}
    if end:
        state['last_row_hash'] = _hash(_station(rows[end-1]))
        try:
            state['last_md'] = float(rows[end-1]['md'])
        except (KeyError, TypeError, ValueError):
            state['last_md'] = previous.get('last_md')
    return batch, state


def _check_workbook(content, suffix):
    if suffix == 'xlsx':
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > (runtime_value('connector.maxWorkbookMiB') * 1024 * 1024):
                raise ValueError('Excel解压后不能超过32MiB')
        from openpyxl import load_workbook
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            for sheet in book:
                if (sheet.max_row or 0) > 100_000 or (sheet.max_column or 0) > 128:
                    raise ValueError('Excel每个工作表最多100000行、128列')
        finally:
            book.close()
    elif suffix == 'xls':
        import xlrd
        book = xlrd.open_workbook(file_contents=content, on_demand=True)
        try:
            if any(sheet.nrows > 100_000 or sheet.ncols > 128 for sheet in book.sheets()):
                raise ValueError('Excel每个工作表最多100000行、128列')
        finally:
            book.release_resources()


def read_file_sources(payload, limit):
    from .connector_pull import _mapped_records
    config = payload.get('config') or {}
    sources = _sources(payload)
    if payload['type'] == 'ACCESS_MDB':
        from .ort_mdb import read_sources
        return read_sources(payload, limit, sources, _fetch)
    cursor = payload.get('cursor') or {}
    old = cursor.get('file_sources') or {}
    keys = {_hash(source[0]) for source in sources}
    states = {key: value for key, value in old.items() if key in keys}
    failures = {key: value for key, value in (cursor.get('file_source_errors') or {}).items() if key in keys}
    start = int(cursor.get('file_scan_offset', 0)) % len(sources) if sources else 0
    ordered = sources[start:] + sources[:start]
    selected = ordered[:runtime_value('connector.filesPerPoll')]
    rows = []
    attempted = 0
    with ThreadPoolExecutor(max_workers=runtime_value('connector.filesPerPoll')) as pool:
        futures = [(source, pool.submit(_fetch, source, states.get(_hash(source[0]), {}), payload))
                   for source in selected]
        for source, future in futures:
            if len(rows) >= limit:
                break
            attempted += 1
            key, previous = _hash(source[0]), states.get(_hash(source[0]), {})
            try:
                content, metadata = future.result()
                if content is None:
                    failures.pop(key, None)
                    continue
                if not content or len(content) > (runtime_value('connector.maxFileMiB') * 1024 * 1024):
                    raise ValueError('源文件暂为空或超过8MiB，下轮重试')
                digest = hashlib.sha256(content).hexdigest()
                if previous.get('complete') and digest == previous.get('content_hash'):
                    states[key] = {**previous, **metadata}
                    failures.pop(key, None)
                    continue
                if source[1] in {'xlsx', 'xls'}:
                    _check_workbook(content, source[1])
                if source[1] == 'csv':
                    encoding = config.get('csvEncoding', 'utf-8-sig')
                    if encoding not in {'utf-8-sig', 'gb18030'}:
                        raise ValueError('CSV编码只支持UTF-8或GB18030')
                    text = content.decode(encoding)
                    if text.count('\n') > 100_001:
                        raise ValueError('单个采集文件不能超过100000行')
                    content = text.encode('utf-8')
                parsed = _mapped_records(content, source[1], config)
                if len(parsed) > 100_000:
                    raise ValueError('单个采集文件不能超过100000行')
                batch, state = _page(parsed, previous, limit-len(rows))
                states[key] = {**state, **metadata, 'content_hash': digest}
                rows.extend(batch)
                failures.pop(key, None)
            except Exception as exc:
                message = str(exc) if isinstance(exc, ValueError) else f'文件读取或解析失败（{type(exc).__name__}），下轮重试'
                failures[key] = {'file': source[2], 'message': message[:300]}
    def md(row):
        try:
            value = float(row.get('md', math.inf))
            return value if math.isfinite(value) else math.inf
        except (TypeError, ValueError):
            return math.inf
    rows.sort(key=md)
    if payload.get('includeArrivalMetadata'):
        arrived = time.time_ns() // 1_000_000
        rows = [{**row, '_connector_received_at_epoch_ms': arrived} for row in rows]
    return {'records': rows, 'cursor': {'file_sources': states,
            'file_scan_offset': (start + attempted) % len(sources) if sources else 0,
            'source_errors': list(failures.values()), 'file_source_errors': failures, 'source_file_count': len(sources),
            'checked_file_count': attempted}, 'transport': 'CONNECTED'}
