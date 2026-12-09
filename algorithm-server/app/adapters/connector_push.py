"""Generate transport objects from canonical stations and send to a configured peer."""
from __future__ import annotations

import base64
import io
import json
import socket
import time
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .standard_exchange import export_data
from .wits_ascii import encode
from .connector_sql import write_database
from ..shared.trajectory.min_curvature import compute_minimum_curvature


def validated_stations(payload: dict) -> list[dict]:
    incoming = payload.get("stations") or []
    if not isinstance(incoming, list) or not 1 <= len(incoming) <= 50000:
        raise ValueError("发送测点数应为1～50000")
    # Validate the complete batch before opening a destination or writing a byte.
    calculated = compute_minimum_curvature(incoming)
    return [{**s.to_dict(), **{k: float(row[k]) for k in ("north", "east", "tvd") if row.get(k) is not None}}
            for s, row in zip(calculated, incoming)]


def wire_content(stations: list[dict], config: dict, metadata: dict | None = None) -> bytes:
    kind = config.get("wireFormat", "WITS0")
    if kind in {"WITS0", "WITS1"}:
        from .wits_lis import encode as encode_lis
        if kind == "WITS1":
            return encode_lis(stations, {**(metadata or {}), **config})
        return encode(stations, config)
    if kind == "JSONL":
        return ("\n".join(json.dumps(row, allow_nan=False) for row in stations) + "\n").encode()
    if kind == "CSV":
        import csv
        output = io.StringIO(); writer = csv.writer(output)
        writer.writerow(["md", "inclination", "azimuth"])
        writer.writerows([row[k] for k in ("md", "inclination", "azimuth")] for row in stations)
        return output.getvalue().encode()
    raise ValueError("不支持的发送记录格式")


def write_connector(payload: dict) -> dict:
    stations = validated_stations(payload)
    kind = payload.get("type")
    config = payload.get("config") or {}
    timeout = min(10, max(1, float(config.get("timeoutSeconds", 5))))
    endpoint = str(payload.get("endpoint") or "")
    if kind in {"SQLITE", "SQL_SERVER"}:
        return write_database(payload, stations)
    if kind in {"CSV", "EXCEL"}:
        from dataclasses import replace
        rows = compute_minimum_curvature(stations)
        rows = [replace(s, north=r["north"], east=r["east"], tvd=r["tvd"]) for s, r in zip(rows, stations)]
        raw, extension, mime = export_data(rows, "xlsx" if kind == "EXCEL" else "csv",
                                         config.get("exportSchema", "CANONICAL"), payload.get("metadata"))
        return {"count": len(rows), "contentBase64": base64.b64encode(raw).decode(), "extension": extension,
                "mediaType": mime, "delivery": "GENERATED"}
    if kind == "WITS_TCP":
        uri = urlparse(endpoint)
        if uri.scheme != "tcp" or not uri.hostname or not uri.port or uri.username or uri.password:
            raise ValueError("TCP 地址应为 tcp://主机:端口")
        from .standard_exchange import _wits_true_bearings
        content = wire_content(_wits_true_bearings(stations,payload.get('metadata') or {}), config, payload.get('metadata') or {})
        from .connector_stream import send_to_stream
        if send_to_stream(payload,content,timeout):
            return {"count":len(stations),"bytes":len(content),"delivery":"TRANSPORT_SENT"}
        with socket.create_connection((uri.hostname, uri.port), timeout=timeout) as peer:
            peer.settimeout(timeout); peer.sendall(content); peer.shutdown(socket.SHUT_WR)
        return {"count": len(stations), "bytes": len(content), "delivery": "TRANSPORT_SENT"}
    if kind == "SERIAL":
        import serial
        from .serial_device import valid_device
        if not valid_device(endpoint):
            raise ValueError("串口地址无效")
        from .standard_exchange import _wits_true_bearings
        content = wire_content(_wits_true_bearings(stations,payload.get('metadata') or {}), config, payload.get('metadata') or {})
        from .connector_stream import send_to_stream
        if send_to_stream(payload,content,timeout):
            return {"count":len(stations),"bytes":len(content),"delivery":"TRANSPORT_SENT"}
        with serial.Serial(endpoint, int(config.get("baudrate", 9600)), timeout=timeout, write_timeout=timeout) as peer:
            offset = 0
            while offset < len(content):
                sent = peer.write(content[offset:])
                if not sent:
                    raise ValueError("串口发送未完成")
                offset += sent
            # POSIX tcdrain (used by flush) has no timeout and can hang even
            # on a disconnected virtual serial device. Respect our configured
            # deadline while waiting for the OS output queue instead.
            deadline = time.monotonic() + timeout
            while peer.out_waiting:
                if time.monotonic() >= deadline:
                    raise TimeoutError("串口输出队列未在配置时间内排空")
                time.sleep(.01)
        return {"count": len(stations), "bytes": len(content), "delivery": "TRANSPORT_SENT"}
    if kind in {"WITSML_1_4_1", "WITSML_2_0"}:
        from dataclasses import replace
        uri = urlparse(endpoint)
        if uri.scheme not in ({'ws','wss'} if config.get('witsmlProtocol')=='ETP12' else {"http", "https"}) or not uri.hostname or uri.username or uri.password:
            raise ValueError("WITSML 地址应为不含凭据的 HTTP(S) 地址")
        rows = [replace(s, north=r["north"], east=r["east"], tvd=r["tvd"])
                for s, r in zip(compute_minimum_curvature(stations), stations)]
        metadata = {**(payload.get("metadata") or {})}
        metadata.update({key:config[value] for key,value in {'well_uid':'wellUid','wellbore_uid':'wellboreUid','trajectory_uid':'trajectoryUid'}.items() if config.get(value)})
        if config.get('witsmlProtocol')=='ETP12':
            from .witsml_etp import _uri
            import re
            metadata['trajectory_uuid']=re.search(r'([0-9a-fA-F-]{36})',_uri(payload)).group(1)
        raw, _, _ = export_data(rows, "witsml20" if kind == "WITSML_2_0" else "witsml141", metadata=metadata)
        if config.get('witsmlProtocol')=='ETP12':
            from .witsml_etp import write_etp
            write_etp(payload,raw)
            return {'count':len(rows),'delivery':'REMOTE_ACCEPTED'}
        if config.get('witsmlProtocol') == 'SOAP':
            if kind != 'WITSML_1_4_1':raise ValueError('WITSML 2.0 不使用1.4.1 Store SOAP协议')
            from .witsml_store import write_store
            write_store(payload, raw)
            return {"count": len(rows), "delivery": "REMOTE_ACCEPTED"}
        headers = {"Content-Type": "application/xml", "Accept": "application/xml"}
        if payload.get("credential"):
            headers["Authorization"] = str(payload["credential"])
        with urlopen(Request(endpoint, data=raw, method="PUT", headers=headers), timeout=timeout) as answer:
            answer.read(1024)
            status = answer.status
        return {"count": len(rows), "httpStatus": status, "delivery": "REMOTE_ACCEPTED"}
    raise ValueError("当前数据源不支持反向发送")
