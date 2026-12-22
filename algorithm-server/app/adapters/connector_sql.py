"""Restricted SQL identifiers and transactional, idempotent survey writes."""
from __future__ import annotations

from contextlib import contextmanager
import math
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import unquote, urlparse


def identifiers(config: dict, *, sql_server=False) -> tuple[str, list[str]]:
    table = str(config.get("table") or "survey")
    columns = [str(config.get(key) or default) for key, default in
               [("mdColumn", "md"), ("incColumn", "inclination"), ("aziColumn", "azimuth")]]
    table_parts=table.split('.') if sql_server else [table]
    if len(table_parts)>2 or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", item) for item in [*table_parts, *columns]):
        raise ValueError("数据表和字段名必须是简单标识符")
    if len(set(columns)) != 3:
        raise ValueError("测深、井斜和方位必须使用不同字段")
    return table, columns


def quoted_table(name):
    return '.'.join('['+part+']' for part in name.split('.'))


def sqlite_path(endpoint: str, *, create: bool = False) -> Path:
    uri = urlparse(endpoint)
    if uri.scheme != "sqlite" or uri.netloc or uri.query or uri.fragment or not uri.path.startswith("/"):
        raise ValueError("SQLite 地址必须是 sqlite:///绝对路径")
    root_setting = os.getenv("DRILLING_SQLITE_ROOT") or os.getenv("TRAIN_DATA_ROOT")
    root_settings = ([root_setting] if root_setting else []) + [
        value for value in os.getenv("DRILLING_SQLITE_EXTRA_ROOTS", "").split(os.pathsep) if value
    ]
    if not root_settings:
        raise ValueError("请在服务端配置 DRILLING_SQLITE_ROOT")
    roots = [Path(value).expanduser().resolve() for value in root_settings]
    path = Path(unquote(uri.path)).resolve()
    if not any(path.is_relative_to(root) for root in roots) or path.suffix.lower() not in {".sqlite", ".sqlite3", ".db"}:
        raise ValueError("SQLite 文件必须位于服务端授权目录")
    if not path.parent.is_dir() or (not path.is_file() and not create):
        raise ValueError("SQLite 数据库文件不存在")
    return path


def units(config: dict) -> tuple[float, float]:
    length, angle = config.get("lengthUnit", "m"), config.get("angleUnit", "deg")
    if length not in {"m", "ft"} or angle not in {"deg", "rad"}:
        raise ValueError("数据库接入单位无效")
    return (0.3048 if length == "ft" else 1.0), (180 / math.pi if angle == "rad" else 1.0)


@contextmanager
def connection(payload: dict, *, write: bool = False):
    config = payload.get("config") or {}
    timeout = min(5, max(1, float(config.get("timeoutSeconds", 5))))
    if payload["type"] == "SQLITE":
        path = sqlite_path(str(payload.get("endpoint", "")), create=write and bool(config.get("createTable")))
        mode = "rwc" if write and config.get("createTable") else "rw" if write else "ro"
        db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=timeout)
        if write:
            db.execute("BEGIN IMMEDIATE")
        else:
            db.execute("PRAGMA query_only=ON")
    elif payload["type"] == "SQL_SERVER":
        import pyodbc
        credential = str(payload.get("credential") or "")
        if not credential:
            raise ValueError("SQL Server 缺少服务端凭据引用")
        db = pyodbc.connect(credential, timeout=int(timeout), autocommit=not write)
        db.timeout = int(timeout)
        if write:
            db.execute("SET XACT_ABORT ON")
            db.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
    else:
        raise ValueError("不支持的数据库类型")
    try:
        yield db
        if write:
            db.commit()
    except BaseException:
        if write:
            db.rollback()
        raise
    finally:
        db.close()


def read_database(payload: dict, limit: int) -> dict:
    config = payload.get("config") or {}
    table, columns = identifiers(config,sql_server=payload['type']=='SQL_SERVER')
    length_factor, angle_factor = units(config)
    last = float((payload.get("cursor") or {}).get("md", -1))
    source_last=float((payload.get('cursor') or {}).get('source_md',last/length_factor))
    if not math.isfinite(last) or not math.isfinite(source_last):
        raise ValueError("数据库读取位置无效")
    timestamp_column = str(config.get("timestampColumn") or "").strip()
    if timestamp_column and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", timestamp_column):
        raise ValueError("时间字段必须是简单标识符")
    if timestamp_column and timestamp_column in columns:
        raise ValueError("时间字段不能与测深、井斜或方位字段相同")
    selected_columns = [*(f"[{c}]" for c in columns)]
    if timestamp_column:
        selected_columns.append(f"[{timestamp_column}]")
    selected = ",".join(selected_columns)
    backfill = payload.get("backfill") or (payload.get("cursor") or {}).get("backfill") or {}
    backfill_from = str(backfill.get("from") or "").strip()
    backfill_to = str(backfill.get("to") or "").strip()
    is_backfill = bool(backfill_from)
    if is_backfill and not timestamp_column:
        raise ValueError("断线补拉需要配置时间字段")
    backfill_last = float(backfill.get("source_md", "-1e308")) if is_backfill else None
    if is_backfill and not math.isfinite(backfill_last):
        backfill_last = -1e308
    fetch_limit = limit + 1 if is_backfill else limit
    top = f"TOP {fetch_limit} " if payload["type"] == "SQL_SERVER" else ""
    tail = "" if top else f" LIMIT {fetch_limit}"
    backfill = payload.get("backfill") or (payload.get("cursor") or {}).get("backfill") or {}
    if is_backfill:
        backfill_timestamp = backfill.get("timestamp")
        if backfill_timestamp:
            where = (f"([{timestamp_column}]>? OR ([{timestamp_column}]=? AND "
                     f"[{columns[0]}]>?))")
            params = [backfill_timestamp, backfill_timestamp, backfill_last]
        else:
            where = f"[{timestamp_column}]>=?"
            params = [backfill_from]
        if backfill_to:
            where += f" AND [{timestamp_column}]<=?"
            params.append(backfill_to)
        ordering = f"[{timestamp_column}],[{columns[0]}]"
    else:
        where = f"[{columns[0]}]>?"
        params = [source_last]
        ordering = f"[{columns[0]}]"
    sql = f"SELECT {top}{selected} FROM {quoted_table(table)} WHERE {where} ORDER BY {ordering}{tail}"
    with connection(payload) as db:
        values = list(db.cursor().execute(sql, tuple(params)))
    has_more_backfill = is_backfill and len(values) > limit
    values = values[:limit]
    received_at = int(time.time() * 1000)
    records = []
    rejected = list((payload.get('cursor') or {}).get('rejected_rows') or [])[-256:]
    source_depths = [backfill_last if is_backfill else source_last]
    for row in values:
        fingerprint = hashlib.sha256(json.dumps(list(row), default=str, ensure_ascii=False).encode()).hexdigest()
        if fingerprint in rejected:
            continue
        try:
            source_depth = float(row[0])
            if math.isfinite(source_depth):
                source_depths.append(source_depth)
        except (ValueError, TypeError, OverflowError):
            pass
        try:
            record = {"md": float(row[0]) * length_factor,
                      "inclination": float(row[1]) * angle_factor,
                      "azimuth": float(row[2]) * angle_factor,
                      **({"timestamp": row[3]} if timestamp_column else {}),
                      **({"_connector_received_at_epoch_ms": received_at} if payload.get("includeArrivalMetadata") else {})}
            if not all(math.isfinite(float(record[key])) for key in ("md", "inclination", "azimuth")):
                raise ValueError("测斜数值不是有限数")
        except (TypeError, ValueError, OverflowError) as exc:
            rejected.append(fingerprint)
            record = {"_parse_error": f"数据库测点解析失败：{exc}",
                      "_raw": [str(value)[:500] for value in row]}
        records.append(record)
    # Keep the driver's source-unit MD as well as normalized metres. Repeated
    # multiply/divide conversions can move the cursor one ULP backwards and
    # make a one-row poll repeat the SAME record indefinitely.
    next_cursor = {
        "md": max((r["md"] for r in records if "md" in r), default=last),
        "source_md": max(source_depths) if not is_backfill else source_last,
        "rejected_rows": rejected[-256:],
        "source_timestamp": str(records[-1].get("timestamp")) if records and timestamp_column and not is_backfill else None,
        "backfill_supported": bool(timestamp_column),
        "backfill_count": len(records) if is_backfill else 0,
    }
    if is_backfill:
        next_backfill = dict(backfill)
        if values:
            try:
                next_backfill["source_md"] = float(values[-1][0])
            except (ValueError, TypeError, OverflowError):
                next_backfill["source_md"] = max(source_depths)
            next_backfill["timestamp"] = str(values[-1][3])
        if has_more_backfill:
            next_cursor["backfill"] = next_backfill
        else:
            next_cursor["backfill_done"] = True
    return {"records": records, "cursor": next_cursor}


def write_database(payload: dict, stations: list[dict]) -> dict:
    config = payload.get("config") or {}
    table, columns = identifiers(config,sql_server=payload['type']=='SQL_SERVER')
    length_factor, angle_factor = units(config)
    inserted = duplicates = 0
    names = ",".join(f"[{c}]" for c in columns)
    with connection(payload, write=True) as db:
        cursor = db.cursor()
        if config.get("createTable"):
            definitions = f"[{columns[0]}] FLOAT NOT NULL PRIMARY KEY,[{columns[1]}] FLOAT NOT NULL,[{columns[2]}] FLOAT NOT NULL"
            if payload["type"] == "SQLITE":
                cursor.execute(f"CREATE TABLE IF NOT EXISTS {quoted_table(table)} ({definitions})")
            else:
                cursor.execute(f"IF OBJECT_ID(?, 'U') IS NULL CREATE TABLE {quoted_table(table)} ({definitions})", (table,))
        for row in stations:
            values = (float(row["md"]) / length_factor,
                      float(row["inclination"]) / angle_factor, float(row["azimuth"]) / angle_factor)
            tolerance=1e-6/length_factor
            matches = list(cursor.execute(f"SELECT {names} FROM {quoted_table(table)} WHERE [{columns[0]}]>=? AND [{columns[0]}]<=?", (values[0]-tolerance,values[0]+tolerance)))
            if matches:
                # A conflict must not silently change an external authoritative survey.
                if len(matches) != 1 or abs(float(matches[0][1]) - values[1])*angle_factor > 1e-8 or abs(((float(matches[0][2]) - values[2]) * angle_factor + 180) % 360 - 180) > 1e-8:
                    raise ValueError("目标数据库在同一测深存在不同测点；本批写入已回滚")
                duplicates += 1
            else:
                cursor.execute(f"INSERT INTO {quoted_table(table)} ({names}) VALUES (?,?,?)", values)
                inserted += 1
    return {"count": len(stations), "inserted": inserted, "duplicates": duplicates, "delivery": "COMMITTED"}
