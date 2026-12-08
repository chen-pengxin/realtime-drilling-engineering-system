"""Bidirectional, generated-data exchange (never source-file download)."""
from __future__ import annotations
from app.shared.runtime_configuration import get as runtime_value

import base64
import io
import json
import math
import os
import re
import sqlite3
from app.shared import subprocess_safe as subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from .survey_io import stations_to_csv, stations_to_json, export_field_mapping, parse_file
from ..shared.trajectory.min_curvature import compute_minimum_curvature

FORMATS = {
    "csv": ("csv", "text/csv"), "json": ("json", "application/json"),
    "xlsx": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "sqlite": ("sqlite", "application/vnd.sqlite3"), "sqlserver": ("sql", "application/sql"),
    "witsml": ("xml", "application/xml"), "witsml141": ("xml", "application/xml"),
    "witsml20": ("xml", "application/xml"), "las": ("las", "text/plain"),
    "wits0": ("wits", "text/plain"),
    "wits1": ("lis", "application/octet-stream"),
    "wbp": ("wbp", "text/plain"),
}


def komle(request: dict) -> dict:
    working_directory = str(Path(__file__).resolve().parents[2])
    command = [sys.executable, "-m", "app.adapters.komle_worker"]
    legacy_spawn = os.name == "posix" and sys.platform != "darwin"
    if legacy_spawn:
        bootstrap = "import os,sys,runpy; os.chdir(sys.argv[1]); runpy.run_module('app.adapters.komle_worker',run_name='__main__')"
        command = [sys.executable, "-c", bootstrap, working_directory]
    result = subprocess.run(command,
        input=json.dumps(request), text=True, capture_output=True, timeout=runtime_value('connector.xmlSeconds'),
        cwd=None if legacy_spawn else working_directory, close_fds=not legacy_spawn)
    if result.returncode:
        raise ValueError("WITSML 校验进程异常")
    answer = json.loads(result.stdout)
    if "error" in answer:
        raise ValueError("WITSML 结构或单位校验失败：" + answer["message"])
    return answer


def validate_xml(raw: bytes, purpose: str = 'write') -> dict:
    from .witsml_pds import inspect_witsml
    # XML whitespace after the document element has no semantic content.
    # Keep transfer bytes intact while avoiding megabytes of padding across
    # the schema-validation subprocess boundary during a live ETP session.
    validation_bytes = raw.rstrip(b' \t\r\n')
    version = inspect_witsml(validation_bytes)["version"]
    if version == "UNKNOWN":
        raise ValueError("缺少标准 WITSML 命名空间")
    return komle({"action": "validate", "version": version, "purpose": purpose, "content": base64.b64encode(validation_bytes).decode()})


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", value):
        raise ValueError("表名和字段名必须是简单 SQL 标识符")
    return value


def _qualified_identifier(value: str) -> str:
    parts=str(value).split('.')
    if len(parts)>2 or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",part) for part in parts):
        raise ValueError("SQL表名必须是表名或架构.表名")
    return '.'.join('['+part+']' for part in parts)


def _canonical_rows(rows):
    if not rows:return []
    from .survey_io import _resolve_columns
    columns=_resolve_columns(list(rows[0]))
    return [{key:row[label] for key,label in columns.items()} for row in rows]


def export_data(stations, format: str, schema: str = "CANONICAL", metadata: dict | None = None,
                mapping: dict | None = None) -> tuple[bytes, str, str]:
    if format not in FORMATS:
        raise ValueError("不支持的交换格式")
    columns = export_field_mapping(schema, mapping)
    # Canonical and vendor DLS columns share the same deg/30m quantity.
    # The separate dogleg_angle value is an interval angle in degrees.
    rows = [s.to_dict() for s in stations]
    if not rows:
        raise ValueError("没有可导出的测点")
    if any(not all(math.isfinite(float(v)) for v in r.values() if isinstance(v, (float, int))) for r in rows):
        raise ValueError("轨迹含无效数值")
    fields = list(columns)
    meta = metadata or {}
    policy=meta.get('quantity_units') or {}
    configured=bool(policy.get('displayUnits') or policy.get('fieldUnits') or float(policy.get('doglegIntervalM',30))!=30)
    export_units={}
    if configured and format in ('csv','xlsx','las'):
        from app.shared.engineering_units import dimension,display_unit,convert_between,CANONICAL_BY_DIMENSION
        export_units={key:display_unit(key,policy) for key in fields if dimension(key)}
        rows=[{key:convert_between(value,dimension(key),CANONICAL_BY_DIMENSION[dimension(key)],export_units[key],policy) if key in export_units else value for key,value in row.items()} for row in rows]

    if format == "csv":
        # Keep the generated CSV byte-compatible with the existing download
        # endpoint. Excel accepts UTF-8 without a BOM when the user chooses
        # the explicit CSV format, and legacy callers expect the header at byte
        # zero.
        if configured:
            import csv
            output=io.StringIO();writer=csv.writer(output);writer.writerow([columns[f]+(' ('+export_units[f]+')' if f in export_units else '') for f in fields]);writer.writerows([[row[f] for f in fields] for row in rows]);raw=output.getvalue().encode('utf-8-sig')
        else:raw = stations_to_csv(stations, schema, mapping).encode("utf-8")
    elif format == "json":
        raw = stations_to_json(stations, schema, mapping).encode()
    elif format == "xlsx":
        from openpyxl import Workbook
        book = Workbook(); sheet = book.active; sheet.title = "轨迹数据"
        sheet.append([columns[f]+(" ("+export_units[f]+")" if f in export_units else "") for f in fields])
        for row in rows:
            sheet.append([row[f] for f in fields])
        sheet.freeze_panes = "A2"; sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            sheet.column_dimensions[cell.column_letter].width = 19
        info = book.create_sheet("单位与基准")
        for item in [("长度单位", "m"), ("角度单位", "deg"), ("狗腿单位", "deg/30m"),
                     ("曲率单位", "rad/m"), ("北向基准", meta.get("north_reference", "true north")),
                     ("深度基准", meta.get("depth_datum", "RKB")), ("字段方案", schema)]:
            info.append(item)
        if configured:
            for key,unit in export_units.items():info.append((columns[key],unit))
        output = io.BytesIO(); book.save(output); raw = output.getvalue()
    elif format in {"sqlite", "sqlserver"}:
        labels = [_identifier(columns[f]) for f in fields]
        table = _qualified_identifier(meta.get("table") or "survey") if format=="sqlserver" else _identifier(meta.get("table") or "survey")
        if format == "sqlite":
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "survey.sqlite"
                with sqlite3.connect(path) as conn:
                    conn.execute(f'CREATE TABLE "{table}" (' + ",".join(f'"{label}" REAL NOT NULL' for label in labels) + ")")
                    conn.executemany(f'INSERT INTO "{table}" VALUES (' + ",".join("?" for _ in fields) + ")",
                                     [[row[f] for f in fields] for row in rows])
                raw = path.read_bytes()
        else:
            definitions = ",".join(f"[{label}] FLOAT NOT NULL" for label in labels)
            sql = ["SET XACT_ABORT ON;", "BEGIN TRANSACTION;", f"CREATE TABLE {table} ({definitions});"]
            sql.extend(f"INSERT INTO {table} VALUES (" + ",".join(format_number(row[f]) for f in fields) + ");" for row in rows)
            raw = ("\n".join(sql + ["COMMIT;"]) + "\n").encode("utf-8-sig")
    elif format.startswith("witsml"):
        version = "2.0" if format == "witsml20" else "1.4.1.1"
        answer = komle({"action": "export", "version": version, "stations": rows, "metadata": meta})
        raw = base64.b64decode(answer["content"])
    elif format == "wits0":
        from .wits_ascii import encode
        raw = encode(_wits_true_bearings(rows,meta), {})
    elif format == "wits1":
        from .wits_lis import encode
        raw = encode(_wits_true_bearings(rows,meta), meta)
    elif format == 'wbp':
        from .welleng_exchange import write_wbp
        raw=write_wbp(stations,meta)
    else:
        import lasio
        las = lasio.LASFile()
        las.well.WELL = meta.get("well_name") or "well"
        las.well.NULL = -999.25
        for key, mnemonic, unit in [("md", "DEPT", "M"), ("inclination", "INC", "DEG"),
                                   ("azimuth", "AZI", "DEG"), ("tvd", "TVD", "M"),
                                   ("north", "NORTH", "M"), ("east", "EAST", "M")]:
            las.append_curve(mnemonic, [row[key] for row in rows], unit=export_units.get(key,unit), descr=key)
        output = io.StringIO(); las.write(output, version=2.0, wrap=False, fmt="%.12f"); raw = output.getvalue().encode()
    extension, mime = FORMATS[format]
    return raw, extension, mime


def format_number(value) -> str:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("不能导出非有限数值")
    return repr(number)


def _wits_true_bearings(rows,metadata):
    north=metadata.get('north_reference','true north')
    if north=='grid north' and metadata.get('meridian_convergence') is None:
        if not all(metadata.get(key) is not None for key in ('crs','wellhead_north','wellhead_east')):
            raise ValueError('网格北数据输出WITS校正方位需要收敛角或完整井口投影坐标')
        from pyproj import CRS,Proj,Transformer
        crs=CRS.from_user_input(metadata['crs'])
        lon,lat=Transformer.from_crs(crs,crs.geodetic_crs,always_xy=True).transform(metadata['wellhead_east'],metadata['wellhead_north'])
        correction=Proj(crs).get_factors(lon,lat).meridian_convergence
    elif north=='magnetic north' and metadata.get('magnetic_declination') is None:
        raise ValueError('磁北数据输出WITS校正方位需要磁偏角')
    else:
        correction=float(metadata.get('meridian_convergence',0)) if north=='grid north' else float(metadata.get('magnetic_declination',0)) if north=='magnetic north' else 0.
    return [{**row,'azimuth':(row['azimuth']+correction)%360} for row in rows]


def _restore_coordinates(stations: list, records: list[dict]) -> list:
    if len(stations)!=len(records):
        raise ValueError("轨迹坐标和测点数量不一致")
    output=[]
    for station,row in zip(stations,records):
        normal={str(k).strip().lower().replace('_','').replace(' ',''):v for k,v in row.items()}
        values={}
        for key,aliases in {'north':('north','northing','n'),'east':('east','easting','e'),'tvd':('tvd',)}.items():
            candidate=next((normal[a] for a in aliases if a in normal),None)
            if candidate is not None:
                number=float(candidate)
                if not math.isfinite(number):raise ValueError('轨迹包含无效坐标')
                values[key]=number
        output.append(replace(station,**values) if len(values)==3 else station)
    return output


def import_data(raw: bytes, suffix: str) -> list:
    suffix = suffix.lower().lstrip(".")
    if suffix not in {"csv", "txt", "tsv", "xlsx", "xls", "sqlite", "sqlite3", "db", "xml", "witsml", "las", "wits", "json", "lis", "wbp"}:
        raise ValueError("不支持的交换文件类型")
    if suffix=='wbp':
        from .welleng_exchange import read_wbp
        return read_wbp(raw)
    if suffix in {"wits", "lis"}:
        if suffix == 'lis':
            from .wits_lis import decode
        else:
            from .wits_ascii import decode
        rows, partial = decode(raw, {})
        if partial:
            raise ValueError("WITS 文件末尾记录不完整")
        return compute_minimum_curvature(rows)
    if suffix == "json":
        rows = json.loads(raw)
        if not isinstance(rows, list):
            raise ValueError("JSON 必须是测点数组")
        canonical=_canonical_rows(rows)
        return _restore_coordinates(compute_minimum_curvature(canonical),rows)
    if suffix == "las":
        from .las_exchange import read_log,trajectory_curves
        log=read_log(raw);selected=trajectory_curves(log)
        columns={key:[float(v)*factor if v is not None else math.nan for v in log['curves'][index]['data']]
                 for key,(index,factor) in selected.items()}
        values=list(zip(*(columns[key] for key in ('md','inclination','azimuth'))))
        if any(not all(math.isfinite(x) for x in row) for row in values):
            raise ValueError("LAS 的轨迹曲线包含空值，请先完成数据审核")
        stations=compute_minimum_curvature(values)
        axes={key:columns[key] for key in ('north','east','tvd') if key in columns}
        if len(axes)==3:
            return _restore_coordinates(stations,[{key:values[i] for key,values in axes.items()} for i in range(len(stations))])
        return stations
    if suffix in {"xml", "witsml"}:
        validate_xml(raw, 'read')
        from .witsml_pds import stations_from_witsml
        records=stations_from_witsml(raw)
        return _restore_coordinates(compute_minimum_curvature(records),records)
    if suffix in ('csv','txt','tsv','xlsx','xls'):
        from .document_structure import inspect_structure
        from .source_documents import extract_tables
        document,_=inspect_structure(raw,'trajectory.'+suffix)
        candidates=[]
        for block in document.get('blocks',[]):candidates.extend(extract_tables(block.get('rows') or [],block.get('locator','')))
        selected=next((t for t in candidates if t.reference.get('source_units')),None)
        if selected:
            from app.shared.engineering_units import convert_quantity,dimension
            canonical=[]
            for raw_row in selected.rows:
                row=dict(raw_row)
                for key,value in list(row.items()):
                    declared=selected.reference.get('field_units',{}).get(key)
                    if declared and isinstance(value,(int,float)) and dimension(key):row[key]=convert_quantity(value,key,declared)[0]
                canonical.append(row)
            return _restore_coordinates(compute_minimum_curvature(canonical),canonical)
    with tempfile.NamedTemporaryFile(suffix="." + suffix) as source:
        source.write(raw); source.flush()
        stations=parse_file(source.name)
        records=None
        if suffix in {'csv','txt','tsv'}:
            import csv
            text=raw.decode('utf-8-sig')
            try:dialect=csv.Sniffer().sniff(text[:2048],delimiters=',\t;')
            except csv.Error:dialect=csv.excel
            records=list(csv.DictReader(io.StringIO(text),dialect=dialect))
        elif suffix in {'xls','xlsx'}:
            import pandas as pd
            records=pd.read_excel(io.BytesIO(raw)).to_dict(orient='records')
        elif suffix in {'sqlite','sqlite3','db'}:
            from .survey_io import _resolve_columns
            with sqlite3.connect(Path(source.name).as_uri()+'?mode=ro',uri=True) as db:
                db.row_factory=sqlite3.Row
                columns=[r[1] for r in db.execute('PRAGMA table_info(survey)')]
                md=_resolve_columns(columns)['md']
                records=[dict(r) for r in db.execute(f'SELECT * FROM survey ORDER BY "{md}"')]
        return _restore_coordinates(stations,records) if records is not None else stations
