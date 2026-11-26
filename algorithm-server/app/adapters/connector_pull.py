"""Bounded connector reads for the Java project-authorized connector worker.

Transport reads return raw records; only the durable Java inbox commits surveys.
TCP/serial accept the existing gateway's JSON-lines or CSV field contract.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import math
import os
from pathlib import Path
import re
import socket
import sqlite3
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

MAX_BYTES = 8 * 1024 * 1024
MAX_WITSML_BYTES = 256 * 1024 * 1024


def _records(content: bytes, suffix: str) -> list[dict]:
    if len(content) > MAX_BYTES:
        raise ValueError("source exceeds 8 MB per poll")
    if suffix.lower() in {"xlsx", "xls"}:
        import pandas as pd
        frame = pd.read_excel(io.BytesIO(content)).where(lambda x: x.notna(), None)
        return json.loads(frame.to_json(orient="records"))
    text = content.decode("utf-8-sig")
    if text.lstrip().startswith("["):
        rows = json.loads(text)
        if not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
            raise ValueError("expected a record array")
        return rows
    lines = [line for line in text.splitlines() if line.strip()]
    if lines and lines[0].lstrip().startswith("{"):
        return [json.loads(line) for line in lines]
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
    from .connector_sql import units
    from .survey_io import _resolve_columns
    records=_records(content,suffix)
    if not records:return []
    columns=_resolve_columns(list(records[0]))
    length,angle=units(config)
    def convert(value,factor):
        if factor==1:return value
        try:return float(value)*factor
        except (TypeError,ValueError):return value  # Java's durable inbox isolates invalid source rows.
    return [{**row,**{key:convert(row[label],length if key=='md' else angle)
                     for key,label in columns.items() if key in {'md','inclination','azimuth'}}} for row in records]


def read_connector(payload: dict) -> dict:
    kind = payload.get("type")
    config = payload.get("config") or {}
    limit = int(config.get("batchSize", 500))
    if not 1 <= limit <= 2000:
        raise ValueError("batchSize must be 1–2000")
    timeout = min(10, max(1, float(config.get("timeoutSeconds", 5))))
    endpoint = str(payload.get("endpoint") or "")
    if kind in {"WITS_TCP", "SERIAL"} and payload.get("sessionKey"):
        from .connector_stream import read_stream
        return read_stream(payload)
    if kind in {"CSV", "EXCEL"}:
        if "files" in payload:
            files = payload["files"]
            if not isinstance(files, list) or not 1 <= len(files) <= 50:
                raise ValueError("每个连接器最多配置 50 个文件")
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
            return {"records": rows, "cursor": {"files": offsets}}
        raw = base64.b64decode(payload.get("contentBase64", ""), validate=True)
        rows = _mapped_records(raw, str(payload.get("suffix", "csv")),config)
        # File reads are repeatable. The durable event key suppresses already committed rows.
        cursor = int((payload.get("cursor") or {}).get("offset", 0))
        offset = max(0, min(cursor, len(rows)))
        return {"records": rows[offset:offset + limit], "cursor": {"offset": min(len(rows), offset + limit)}}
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
                content = response.read(MAX_WITSML_BYTES + 1)
        if len(content) > MAX_WITSML_BYTES or b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
            raise ValueError("unsafe or oversized XML")
        from .witsml_pds import stations_from_witsml, inspect_witsml
        document = inspect_witsml(content)
        expected='2.0' if kind=='WITSML_2_0' else '1.4.1.1'
        if document["version"]!=expected:
            raise ValueError("WITSML 文档版本或命名空间与连接器配置不一致")
        from .standard_exchange import validate_xml
        validate_xml(content, 'read')
        rows = stations_from_witsml(content,config.get('trajectoryUid'))
        # Preserve authoritative source positions when present. The durable
        # Java ingest validates the attitude but must not discard TVD/N/E and
        # silently reconstruct another path from MD/I/A.
        rows = [{key: row[key] for key in ("md", "inclination", "azimuth", "tvd", "north", "east", "north_reference", "coordinates_are_offsets") if key in row} for row in rows]
        if not rows:
            raise ValueError("XML contains no trajectory stations")
        offset = int((payload.get("cursor") or {}).get("offset", 0))
        if offset > len(rows):
            offset = 0
        return {"records": rows[offset:offset + limit], "cursor": {"offset": min(len(rows), offset + limit)}}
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
            while len(chunks) < MAX_BYTES:
                try:
                    block = connection.recv(min(65536, MAX_BYTES - len(chunks)))
                except socket.timeout:
                    break
                if not block:
                    break
                chunks.extend(block)
        if not chunks:
            return {"records": [], "cursor": payload.get("cursor") or {}}
        if b"&&" in chunks or (payload.get("cursor") or {}).get("partial"):
            from .wits_ascii import decode
            rows, partial = decode(bytes(chunks), config, str((payload.get("cursor") or {}).get("partial", "")))
            if len(rows) > limit:
                raise ValueError("WITS 本批记录过多，请调整数据源发送频率")
            return {"records": rows, "cursor": {"partial": partial}}
        rows = _records(bytes(chunks), "csv")
        if len(rows) > limit:
            raise ValueError("TCP batch exceeds batchSize; increase batchSize or reduce upstream batch")
        return {"records": rows, "cursor": payload.get("cursor") or {}}
    if kind == "SERIAL":
        import serial
        device = endpoint
        if not (device.startswith("/dev/") or device.upper().startswith("COM")):
            raise ValueError("serial device must be /dev/... or COM...")
        with serial.Serial(device, int(config.get("baudrate", 9600)), timeout=timeout) as port:
            if config.get('wireFormat') == 'WITS1':
                from .wits_lis import decode
                pending=base64.b64decode((payload.get('cursor') or {}).get('binaryPartial',''))
                content=port.read(min(MAX_BYTES, int(config.get('batchSize',500))*256))
                rows,partial=decode(pending+content,config)
                return {'records':rows,'cursor':{'binaryPartial':base64.b64encode(partial).decode()}}
            content = port.read_until(b"\n", MAX_BYTES)
            if content.lstrip().startswith(b"&&") or (payload.get("cursor") or {}).get("partial"):
                while b"!!" not in content and len(content) < MAX_BYTES:
                    extra = port.read_until(b"\n", MAX_BYTES - len(content))
                    if not extra:
                        break
                    content += extra
                from .wits_ascii import decode
                rows, partial = decode(content, config, str((payload.get("cursor") or {}).get("partial", "")))
                return {"records": rows, "cursor": {"partial": partial}}
        return {"records": _records(content, "csv") if content else [], "cursor": payload.get("cursor") or {}}
    raise ValueError("unsupported connector type")
