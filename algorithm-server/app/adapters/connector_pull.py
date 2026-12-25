"""Bounded connector reads for the Java project-authorized connector worker.

Transport reads return raw records; only the durable Java inbox commits surveys.
TCP/serial accept the existing gateway's JSON-lines or CSV field contract.
"""
from __future__ import annotations
from app.shared.runtime_configuration import get as runtime_value

import base64
import csv
import io
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import sqlite3
import time
import subprocess
import tempfile
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET



def _arrival_rows(rows: list[dict], received_at: int, include: bool) -> list[dict]:
    """Keep transport timing metadata internal to the connector worker.

    The Java gateway requests it explicitly for latency accounting. Direct
    adapter callers receive only source fields, preserving the public parser
    contract and avoiding leakage of implementation bookkeeping.
    """
    if not include:
        return rows
    return [{**row, "_connector_received_at_epoch_ms": received_at} for row in rows]


def _snapshot_page(rows, cursor, limit):
    """Follow a growing/rolling WITSML snapshot by its last delivered station."""
    def signature(row):
        return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    offset = max(0, int(cursor.get('offset', 0)))
    anchor = cursor.get('station_anchor')
    reset = False
    if anchor and not (0 < offset <= len(rows) and signature(rows[offset - 1]) == anchor):
        found = next((i for i in range(len(rows) - 1, -1, -1) if signature(rows[i]) == anchor), None)
        offset = found + 1 if found is not None else 0
        reset = found is None
    elif offset > len(rows):
        offset = 0
        reset = True
    batch = rows[offset:offset + limit]
    next_cursor = {'offset': offset + len(batch)}
    if batch:next_cursor['station_anchor'] = signature(batch[-1])
    elif anchor:next_cursor['station_anchor'] = anchor
    if reset:next_cursor['snapshot_reset'] = True
    return batch, next_cursor


def _records(content: bytes, suffix: str, config=None) -> list[dict]:
    if len(content) > (runtime_value('connector.maxMessageMiB')*1024*1024):
        raise ValueError("source exceeds 8 MB per poll")
    if suffix.lower() == "mdb":
        config = config or {}
        table = str(config.get('table') or 'Path')
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', table):
            raise ValueError('Access数据表名无效')
        with tempfile.NamedTemporaryFile(suffix='.mdb') as source:
            source.write(content); source.flush()
            def export(name):
                try:
                    result = subprocess.run(['mdb-export', source.name, name], check=True,
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            timeout=10)
                except FileNotFoundError as exc:
                    raise ValueError('服务器未安装MDB解析工具') from exc
                except subprocess.CalledProcessError as exc:
                    return b''
                return result.stdout
            raw = export(table)
            # OrtRTD installations may keep the current station in Well while
            # Path is an empty historical table. Treat that single station as
            # a valid baseline instead of silently returning no data.
            if not raw or len(raw.splitlines()) <= 1:
                raw = export('Well')
            if not raw:
                return []
            text = raw.decode('utf-8-sig', errors='replace')
            return list(csv.DictReader(io.StringIO(text)))
    if suffix.lower() in {"xlsx", "xls"}:
        # A workbook often starts with its cover. Locate the actual survey
        # header instead of treating the first sheet as the data table.
        from .source_documents import extract_tables
        config=config or {};requested=config.get('sheetName') or config.get('sheet')
        sheets=[]
        if suffix.lower()=='xlsx':
            from openpyxl import load_workbook
            book=load_workbook(io.BytesIO(content),read_only=True,data_only=True)
            try:
                for sheet in book:
                    if requested and sheet.title!=requested:continue
                    sheets.append((sheet.title,[list(row) for row in sheet.values]))
            finally:book.close()
        else:
            import xlrd
            book=xlrd.open_workbook(file_contents=content,on_demand=True)
            try:
                for sheet in book.sheets():
                    if requested and sheet.name!=requested:continue
                    sheets.append((sheet.name,[sheet.row_values(i) for i in range(sheet.nrows)]))
            finally:book.release_resources()
        candidates=[]
        for name,rows in sheets:
            for table in extract_tables(rows,'sheet:'+name):
                if table.rows and 'target_no' not in table.mapping:candidates.append((name,table))
        if not candidates:raise ValueError('电子表格未找到测深、井斜、方位数据，请检查工作表和表头')
        actual=[entry for entry in candidates if __import__('re').search(r'实钻|实际|测斜|井斜|actual|survey',entry[0],__import__('re').I)]
        selected=actual or candidates
        if len(selected)!=1:raise ValueError('电子表格存在多个轨迹表，请通过sheetName指定工作表，禁止混合不同井眼或版本')
        return [{k:v for k,v in row.items() if k not in ('raw_cells','source_row')} for row in selected[0][1].rows]
    text = content.decode("utf-8-sig", errors="replace")
    if text.lstrip().startswith("["):
        rows = json.loads(text)
        if not isinstance(rows, list):
            raise ValueError("expected a record array")
        return [row if isinstance(row, dict) else {
            "_parse_error": "JSON数组元素不是对象",
            "_raw": str(row)[:2000],
        } for row in rows]
    lines = [line for line in text.splitlines() if line.strip()]
    if lines and lines[0].lstrip().startswith("{"):
        rows = []
        for index, line in enumerate(lines, start=1):
            try:
                row = json.loads(line)
                rows.append(row if isinstance(row, dict) else {
                    "_parse_error": f"JSON第{index}条记录不是对象",
                    "_raw": line[:2000],
                })
            except json.JSONDecodeError as exc:
                rows.append({
                    "_parse_error": f"JSON第{index}条记录解析失败（第{exc.colno}列）",
                    "_raw": line[:2000],
                })
        return rows
    if not lines:
        return []
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines[:5]), delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    parsed = list(csv.reader(io.StringIO("\n".join(lines)), dialect=dialect))
    # Serial gateways commonly send a single headerless MD/INC/AZI row.
    try:
        headerless = len(parsed[0]) == 3 and all(math.isfinite(float(x)) for x in parsed[0])
    except (TypeError, ValueError):
        headerless = False
    if headerless:
        if any(len(row) != 3 for row in parsed):
            raise ValueError("headerless CSV requires MD,INC,AZI on every row")
        return [dict(zip(("md", "inc", "azi"), row)) for row in parsed]
    return list(csv.DictReader(io.StringIO("\n".join(lines)), dialect=dialect))


def _xml_measure(node: ET.Element | None, angle: bool = False):
    if node is None:
        return None
    unit = str(node.get("uom") or ("dega" if angle else "m")).lower()
    factors = {"dega": 1, "deg": 1, "rad": 180 / math.pi} if angle else {"m": 1, "ft": 0.3048}
    if unit not in factors:
        raise ValueError("unsupported trajectory unit: " + unit)
    return node.text if factors[unit] == 1 else float(node.text) * factors[unit]


def _mapped_records(content, suffix, config):
    return _map_rows(_records(content,suffix,config),config)


def _map_rows(records, config):
    from .connector_sql import units
    from .survey_io import _resolve_columns
    if not records:return []
    # A malformed JSON line is already an isolated record. Resolve the
    # column mapping from the first usable row so it cannot discard the rest
    # of an otherwise valid batch.
    usable = next((row for row in records if isinstance(row, dict) and "_parse_error" not in row), None)
    if usable is None:
        return records
    columns=_resolve_columns(list(usable))
    length,angle=units(config)
    def convert(value,factor):
        if factor==1:return value
        try:return float(value)*factor
        except (TypeError,ValueError):return value  # Java's durable inbox isolates invalid source rows.
    mapped = []
    for row in records:
        if not isinstance(row, dict) or row.get("_parse_error"):
            mapped.append(row)
            continue
        mapped.append({**row, **{
            key: convert(row[label], length if key == 'md' else angle)
            for key, label in columns.items()
            if key in {'md', 'inclination', 'azimuth'} and label in row
        }})
    return mapped


def read_connector(payload: dict) -> dict:
    kind = payload.get("type")
    config = payload.get("config") or {}
    include_arrival = bool(payload.get("includeArrivalMetadata"))
    limit = int(config.get("batchSize", 500))
    if not 1 <= limit <= 2000:
        raise ValueError("batchSize must be 1–2000")
    timeout = min(5, max(1, float(config.get("timeoutSeconds", 5))))
    endpoint = str(payload.get("endpoint") or "")
    if kind in {"WITS_TCP", "SERIAL"} and payload.get("sessionKey"):
        from .connector_stream import read_stream
        return read_stream(payload)
    if kind in {"CSV", "EXCEL", "ACCESS_MDB"}:
        if config.get('fileSourceMode') in {'DIRECTORY', 'HTTP'}:
            from .connector_files import read_file_sources
            return read_file_sources(payload, limit)
        if "files" in payload:
            files = payload["files"]
            if not isinstance(files, list) or not 1 <= len(files) <= 50:
                raise ValueError("每个连接器最多配置 50 个文件")
            if kind == "ACCESS_MDB":
                from .ort_mdb import read_sources
                by_id = {}
                for file in files:
                    file_id = str(file["fileId"])
                    if file_id in by_id or str(file.get("suffix", "mdb")).lower() != "mdb":
                        raise ValueError("MDB 文件必须不重复且后缀为 .mdb")
                    by_id[file_id] = file
                sources = [(key, 'mdb', str(file.get('originalName') or f'{key}.mdb')) for key, file in by_id.items()]
                def fetch(source, state, payload):
                    return base64.b64decode(by_id[source[0]]["contentBase64"], validate=True), {}
                return read_sources(payload, limit, sources, fetch)
            offsets = dict((payload.get("cursor") or {}).get("files") or {})
            rows = []
            identifiers = set()
            for source in files:
                key = str(source["fileId"])
                if key in identifiers:
                    raise ValueError("数据文件不能重复")
                identifiers.add(key)
                if len(rows) == limit:
                    continue
                records = _mapped_records(base64.b64decode(source["contentBase64"], validate=True), str(source.get("suffix", "csv")),config)
                offset = min(len(records), max(0, int(offsets.get(key, 0))))
                batch = records[offset:offset + limit - len(rows)]
                rows.extend(batch)
                offsets[key] = offset + len(batch)
            return {"records": _arrival_rows(rows, int(time.time() * 1000), include_arrival), "cursor": {"files": offsets}}
        raw = base64.b64decode(payload.get("contentBase64", ""), validate=True)
        rows = _mapped_records(raw, str(payload.get("suffix", "csv")),config)
        # File reads are repeatable. The durable event key suppresses already committed rows.
        cursor = int((payload.get("cursor") or {}).get("offset", 0))
        offset = max(0, min(cursor, len(rows)))
        return {"records": _arrival_rows(rows[offset:offset + limit], int(time.time() * 1000), include_arrival), "cursor": {"offset": min(len(rows), offset + limit)}}
    if kind in {"WITSML_1_4_1", "WITSML_2_0"}:
        parsed = urlparse(endpoint)
        protocol=config.get('witsmlProtocol','XML_HTTP')
        if parsed.scheme not in ({'ws','wss'} if protocol=='ETP12' else {"http", "https"}) or parsed.username or parsed.password:
            raise ValueError("WITSML trajectory XML endpoint must be HTTP(S) without embedded credentials")
        headers = {"Accept": "application/xml"}
        if payload.get("credential"):
            headers["Authorization"] = str(payload["credential"])
        if protocol == 'ETP12':
            if kind!='WITSML_2_0':raise ValueError('ETP连接必须选择WITSML 2.0')
            from .witsml_etp import read_etp
            content=read_etp(payload)
        elif protocol == 'SOAP':
            if kind != 'WITSML_1_4_1':raise ValueError('WITSML 2.0 不使用1.4.1 Store SOAP协议')
            from .witsml_store import read_store
            content = read_store(payload)
        else:
            with urlopen(Request(endpoint, headers=headers), timeout=timeout) as response:
                content = response.read((runtime_value('connector.maxObjectMiB')*1024*1024) + 1)
        received_at = int(time.time() * 1000)
        if len(content) > (runtime_value('connector.maxObjectMiB')*1024*1024) or b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
            raise ValueError("unsafe or oversized XML")
        from .witsml_pds import stations_from_witsml, inspect_witsml
        document = inspect_witsml(content)
        expected='2.0' if kind=='WITSML_2_0' else '1.4.1.1'
        if document["version"]!=expected:
            raise ValueError("WITSML 文档版本或命名空间与连接器配置不一致")
        from .standard_exchange import validate_xml
        validate_xml(content, 'read')
        # ETP selects one UUID-addressed data object. A retained SOAP/XML UID
        # belongs to another protocol and must not override that selection.
        rows = stations_from_witsml(content,None if protocol=='ETP12' else config.get('trajectoryUid'))
        # Preserve authoritative source positions when present. The durable
        # Java ingest validates the attitude but must not discard TVD/N/E and
        # silently reconstruct another path from MD/I/A.
        rows = [{key: row[key] for key in ("md", "inclination", "azimuth", "tvd", "north", "east", "north_reference", "coordinates_are_offsets", "timestamp") if key in row} for row in rows]
        if not rows:
            return {"records": [], "cursor": dict(payload.get("cursor") or {})}
        cursor = payload.get("cursor") or {}
        backfill = cursor.get("backfill") or {}
        if not backfill:
            batch, next_cursor = _snapshot_page(rows, cursor, limit)
            return {"records": _arrival_rows(batch, received_at, include_arrival), "cursor": next_cursor}
        normal_offset = max(0, int(cursor.get("offset", 0)))
        offset = max(0, int(cursor.get("backfill_offset", 0))) if backfill else normal_offset
        if offset > len(rows):
            offset = 0
        batch = rows[offset:offset + limit]
        next_offset = min(len(rows), offset + limit)
        next_cursor = {"offset": normal_offset if backfill else next_offset}
        if backfill:
            next_cursor["backfill_count"] = len(batch)
            if next_offset < len(rows):
                next_cursor["backfill"] = backfill
                next_cursor["backfill_offset"] = next_offset
            else:
                next_cursor["backfill_done"] = True
        return {"records": _arrival_rows(batch, received_at, include_arrival),
                "cursor": next_cursor}
    if kind in {"SQLITE", "SQL_SERVER"}:
        from .connector_sql import read_database
        return read_database(payload, limit)
    if kind == "WITS_TCP":
        parsed = urlparse(endpoint)
        if parsed.scheme != "tcp" or not parsed.hostname or not parsed.port:
            raise ValueError("WITS endpoint must use tcp://host:port")
        chunks = bytearray()
        with socket.create_connection((parsed.hostname, parsed.port), timeout=timeout) as connection:
            connection.settimeout(timeout)
            while len(chunks) < (runtime_value('connector.maxMessageMiB')*1024*1024):
                try:
                    block = connection.recv(min(65536, (runtime_value('connector.maxMessageMiB')*1024*1024) - len(chunks)))
                except socket.timeout:
                    break
                if not block:
                    break
                chunks.extend(block)
        if not chunks:
            return {"records": [], "cursor": payload.get("cursor") or {}}
        received_at = int(time.time() * 1000)
        if b"&&" in chunks or (payload.get("cursor") or {}).get("partial"):
            from .wits_ascii import decode
            try:
                rows, partial = decode(bytes(chunks), config, str((payload.get("cursor") or {}).get("partial", "")))
            except (UnicodeError, ValueError) as exc:
                rows, partial = [{"_parse_error": f"WITS帧解析失败：{exc}", "_raw": bytes(chunks)[-4096:].decode("ascii", errors="replace")}], ""
            if len(rows) > limit:
                raise ValueError("WITS 本批记录过多，请调整数据源发送频率")
            return {"records": _arrival_rows(rows, received_at, include_arrival),
                    "cursor": {"partial": partial}}
        rows = _records(bytes(chunks), "csv")
        if len(rows) > limit:
            raise ValueError("TCP batch exceeds batchSize; increase batchSize or reduce upstream batch")
        return {"records": _arrival_rows(rows, received_at, include_arrival),
                "cursor": payload.get("cursor") or {}}
    if kind == "SERIAL":
        import serial
        device = endpoint
        from .serial_device import valid_device
        if not valid_device(device):
            raise ValueError("串口应为/dev/...、COM端口或指向/dev/设备的有效符号链接")
        with serial.Serial(device, int(config.get("baudrate", 9600)), timeout=timeout) as port:
            if config.get('wireFormat') == 'WITS1':
                from .wits_lis import decode
                pending=base64.b64decode((payload.get('cursor') or {}).get('binaryPartial',''))
                content=port.read(min((runtime_value('connector.maxMessageMiB')*1024*1024), int(config.get('batchSize',500))*256))
                received_at=int(time.time()*1000)
                rows,partial=decode(pending+content,config)
                return {'records':_arrival_rows(rows, received_at, include_arrival),
                        'cursor':{'binaryPartial':base64.b64encode(partial).decode()}}
            content = port.read_until(b"\n", (runtime_value('connector.maxMessageMiB')*1024*1024))
            received_at=int(time.time()*1000)
            if content.lstrip().startswith(b"&&") or (payload.get("cursor") or {}).get("partial"):
                while b"!!" not in content and len(content) < (runtime_value('connector.maxMessageMiB')*1024*1024):
                    extra = port.read_until(b"\n", (runtime_value('connector.maxMessageMiB')*1024*1024) - len(content))
                    if not extra:
                        break
                    content += extra
                from .wits_ascii import decode
                try:
                    rows, partial = decode(content, config, str((payload.get("cursor") or {}).get("partial", "")))
                except (UnicodeError, ValueError) as exc:
                    rows, partial = [{"_parse_error": f"WITS帧解析失败：{exc}", "_raw": content[-4096:].decode("ascii", errors="replace")}], ""
                return {"records": _arrival_rows(rows, received_at, include_arrival),
                        "cursor": {"partial": partial}}
        rows = _records(content, "csv") if content else []
        return {"records": _arrival_rows(rows, received_at, include_arrival),
                "cursor": payload.get("cursor") or {}}
    raise ValueError("unsupported connector type")
