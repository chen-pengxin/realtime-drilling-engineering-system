"""Isolated schema bindings: PyXB cannot load read/write namespaces together.

Run with ``python -m app.adapters.komle_worker``.  komle's generated bindings
validate both writes and reads; no global validation disabling is permitted.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
import sys
import uuid


def process(request: dict) -> dict:
    import pyxb
    version = request.get("version", "1.4.1.1")
    if version == "2.0":
        from komle.bindings.v20 import witsml as w
    elif version == "1.4.1.1":
        if request.get('purpose') == 'read':
            from komle.bindings.v1411.read import witsml as w
        else:
            from komle.bindings.v1411.write import witsml as w
    else:
        raise ValueError("不支持的 WITSML 版本")
    if request["action"] == "validate":
        raw = base64.b64decode(request["content"], validate=True)
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("XML 禁止外部实体")
        doc = w.CreateFromDocument(raw)
        doc.validateBinding()
        return {"valid": True, "version": version, "validator": "komle"}
    meta = request.get("metadata") or {}
    name = meta.get("wellbore_name") or "wellbore"
    uid = str(uuid.uuid5(uuid.NAMESPACE_URL, "drilling:" + name))
    if version == "2.0":
        doc = w.Trajectory(
            uuid=meta.get('trajectory_uuid') or str(uuid.uuid4()), schemaVersion="2.0", GrowingStatus="inactive",
            Citation=pyxb.BIND(Title=name, Originator="realtime-drilling-engineering-system",
                               Creation=datetime.now(timezone.utc), Format="WITSML 2.0"),
            Wellbore=pyxb.BIND(ContentType="application/x-witsml+xml;version=2.0;type=obj_Wellbore",
                              Title=name, Uuid=uid), AziRef=meta.get("north_reference", "grid north"))
    else:
        doc = w.trajectorys(version="1.4.1.1")
        trajectory = w.obj_trajectory(uidWell=meta.get("well_uid") or uid,
            uidWellbore=meta.get("wellbore_uid") or uid, uid=meta.get('trajectory_uid') or str(uuid.uuid4()),
            nameWell=meta.get("well_name") or name, nameWellbore=name, name=name,
            objectGrowing=False, aziRef=meta.get("north_reference", "grid north"))
        doc.append(trajectory)
    for index, row in enumerate(request["stations"]):
        fields = {"md": ("Md", "m"), "tvd": ("Tvd", "m"),
                  "inclination": ("Incl", "dega"), "azimuth": ("Azi", "dega"),
                  "north": ("DispNs", "m"), "east": ("DispEw", "m")}
        values = {}
        for key, (tag, unit) in fields.items():
            if key not in row:
                continue
            attrs = {"uom": unit}
            if version == "2.0" and key in {"md", "tvd"}:
                attrs["datum"] = meta.get("depth_datum") or "RKB"
            value = float(row[key])
            if key in {'north','east'}:value -= float(meta.get('wellhead_' + key, 0))
            values[tag if version == "2.0" else tag[0].lower() + tag[1:]] = pyxb.BIND(value, **attrs)
        crs = str(meta.get('crs') or '')
        if crs.upper().startswith('EPSG:') and all(row.get(k) is not None for k in ('north','east')):
            if version == '2.0':
                from komle.bindings.v20 import _eml
                from pyproj import CRS
                north_first = CRS.from_user_input(crs).axis_info[0].direction == 'north'
                values['Location'] = [w.ProjectedWellLocation(uid='position',
                    Coordinate1=float(row['north' if north_first else 'east']),
                    Coordinate2=float(row['east' if north_first else 'north']),
                    Crs=_eml.ProjectedEpsgCrs(EpsgCode=int(crs.split(':')[1])))]
            else:
                values['location'] = [w.cs_location(uid='position',
                    easting=pyxb.BIND(float(row['east']),uom='m'), northing=pyxb.BIND(float(row['north']),uom='m'),
                    description=crs)]
        if version == "2.0":
            doc.TrajectoryStation.append(w.TrajectoryStation(uid=f"station-{index + 1}", TypeTrajStation="unknown", **values))
        else:
            trajectory.trajectoryStation.append(w.cs_trajectoryStation(uid=f"station-{index + 1}", typeTrajStation="unknown", **values))
    raw = doc.toxml("utf-8")  # Includes schema, unit enumeration and required-field validation.
    return {"content": base64.b64encode(raw).decode(), "valid": True, "validator": "komle"}


if __name__ == "__main__":
    try:
        result = process(json.load(sys.stdin))
    except Exception as exc:
        result = {"error": type(exc).__name__, "message": str(exc)[:1000]}
    json.dump(result, sys.stdout, ensure_ascii=False)
