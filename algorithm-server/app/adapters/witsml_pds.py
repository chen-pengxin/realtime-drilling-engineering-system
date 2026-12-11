"""WITSML 1.4.1/2.0 boundary adapter.

The upstream PDS.WITSMLstudio project is a .NET WITSML Store implementation.
This project uses its published WITSML object/API semantics through a small
Python boundary adapter rather than copying its runtime into the Java/Python
services.  The adapter is deliberately read-only at the XML boundary: source
bytes are retained by the engineering file registry and canonical stations are
handed to the existing versioned import transaction.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from typing import Any


_DOCTYPE = re.compile(br"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _number(node: ET.Element | None, *, angle: bool = False) -> float | None:
    if node is None or node.text is None or not node.text.strip():
        return None
    value = float(node.text.strip().replace(",", ""))
    if not math.isfinite(value):raise ValueError('WITSML轨迹数值必须为有限数')
    unit = str(node.attrib.get("uom") or ("dega" if angle else "m")).lower()
    if angle:
        if unit in {"rad", "radian", "radians"}:
            value = math.degrees(value)
        elif unit not in {"deg", "dega", "degree", "degrees"}:
            raise ValueError(f"unsupported trajectory unit: {unit}")
    elif unit == 'ftus':
        value *= 1200/3937
    elif unit in {"ft", "feet"}:
        value *= 0.3048
    elif unit not in {"m", "meter", "meters"}:
        raise ValueError(f"unsupported trajectory unit: {unit}")
    return value


def _version(root: ET.Element) -> str:
    namespace = root.tag.split("}", 1)[0].lstrip("{") if "}" in root.tag else ""
    if "witsmlv2" in namespace.lower() or "energistics.org" in namespace.lower():
        return "2.0"
    if "witsml" in namespace.lower():
        return "1.4.1.1"
    return "UNKNOWN"


def _location(station, values):
    for location in station:
        if _local(location.tag) != 'location':continue
        parts = {_local(child.tag): child for child in location}
        if 'northing' in parts and 'easting' in parts:
            values.update(north=_number(parts['northing']),east=_number(parts['easting']))
            description=parts.get('description')
            match=re.search(r'EPSG\s*:\s*(\d+)',description.text or '',re.I) if description is not None else None
            return {'coordinates_are_offsets':False,**({'crs':'EPSG:'+match[1]} if match else {})}
        elif 'coordinate1' in parts and 'coordinate2' in parts and 'crs' in parts:
            code = next((node.text for node in parts['crs'].iter() if _local(node.tag)=='epsgcode'),None)
            if code:
                from pyproj import CRS
                first,second=float(parts['coordinate1'].text),float(parts['coordinate2'].text)
                if not all(math.isfinite(v) for v in (first,second)):raise ValueError('WITSML位置坐标必须为有限数')
                north_first=CRS.from_epsg(int(code)).axis_info[0].direction=='north'
                values.update(north=first if north_first else second,east=second if north_first else first)
                return {'coordinates_are_offsets':False,'crs':'EPSG:'+str(code)}
    return {}


def inspect_witsml(content: bytes | str) -> dict[str, Any]:
    """Inspect a WITSML document without resolving external entities."""
    raw = content.encode("utf-8") if isinstance(content, str) else bytes(content)
    if not raw or len(raw) > 256 * 1024 * 1024:
        raise ValueError("WITSML 原文为空或超过256MiB")
    if _DOCTYPE.search(raw):
        raise ValueError("WITSML 禁止包含 DOCTYPE 或 ENTITY")
    root = ET.fromstring(raw)
    version = _version(root)
    objects: list[dict[str, Any]] = []
    trajectories: list[dict[str, Any]] = []
    implicit_stations: list[dict[str, Any]] = []
    implicit_reference={'length_unit':'m','angle_unit':'deg'}
    implicit_frames=[];implicit_origins=[]
    has_explicit_trajectory = any(_local(element.tag) == "trajectory" for element in root.iter())
    for node in root.iter():
        kind = _local(node.tag)
        if kind == "station" or (kind == "trajectorystation" and not has_explicit_trajectory):
            values: dict[str, Any] = {}
            for child in node:
                field = _local(child.tag)
                if field in {"dtimstn", "dtimstation"} and child.text and child.text.strip():
                    values["timestamp"] = child.text.strip()
                key = {"md": "md", "measureddepth": "md", "incl": "inclination", "inc": "inclination",
                       "inclination": "inclination", "azi": "azimuth", "azimuth": "azimuth",
                       "tvd": "tvd", "north": "north", "east": "east", "dispns": "north", "dispew": "east"}.get(field)
                if key:
                    parsed = _number(child, angle=key in {"inclination", "azimuth"})
                    if parsed is not None:
                        values[key] = parsed
            if {"md", "inclination", "azimuth"} <= values.keys():
                location_reference=_location(node, values)
                if location_reference:
                    implicit_reference.update(location_reference);implicit_frames.append('ABSOLUTE')
                    if all(values.get(k) is not None for k in ('north','east')):
                        implicit_origins.append([values['north'],values['east']])
                elif all(values.get(k) is not None for k in ('north','east')):implicit_frames.append('OFFSETS')
                else:implicit_frames.append('NONE')
                implicit_stations.append(values)
            continue
        if kind not in {"well", "wellbore", "trajectory", "log", "mudlog"}:
            continue
        obj = {"type": kind, "uid": node.attrib.get("uid") or node.attrib.get("uuid"), "uid_witsml": node.attrib.get("uidWellbore") or node.attrib.get("uidWell")}
        source_reference={'length_unit':'m','angle_unit':'deg'}
        for child in node:
            key={'namewell':'well_name','namewellbore':'wellbore_name'}.get(_local(child.tag))
            if key and child.text:source_reference[key]=child.text.strip()
            if _local(child.tag)=='wellbore':
                for item in child:
                    if _local(item.tag)=='title' and item.text:source_reference['wellbore_name']=item.text.strip()
            if _local(child.tag)=='citation':
                for item in child:
                    if _local(item.tag)=='title' and item.text:obj['name']=item.text.strip()
        origins=[];coordinate_frames=[]
        name = next((child.text.strip() for child in node if _local(child.tag) in {"name", "wellname", "wellborename"} and child.text and child.text.strip()), None)
        if name:
            obj["name"] = name
        if kind != "trajectory":
            objects.append(obj)
            continue
        stations: list[dict[str, Any]] = []
        for station in node.iter():
            if _local(station.tag) != "trajectorystation":
                continue
            values: dict[str, Any] = {}
            for child in station:
                field = _local(child.tag)
                if field in {"dtimstn", "dtimstation"} and child.text and child.text.strip():
                    values["timestamp"] = child.text.strip()
                key = {"md": "md", "measureddepth": "md", "incl": "inclination", "inc": "inclination",
                       "inclination": "inclination", "azi": "azimuth", "azimuth": "azimuth",
                       "tvd": "tvd", "north": "north", "east": "east", "dispns": "north", "dispew": "east"}.get(field)
                if key:
                    parsed = _number(child, angle=key in {"inclination", "azimuth"})
                    if parsed is not None:
                        values[key] = parsed
            if {"md", "inclination", "azimuth"} <= values.keys():
                displacement={key:values.get(key) for key in ('north','east')}
                location_reference=_location(station, values)
                if location_reference:
                    if source_reference.get('crs') and location_reference.get('crs') and source_reference['crs']!=location_reference['crs']:
                        raise ValueError('同一WITSML轨迹包含不同坐标基准，请先分别归算')
                    source_reference.update(location_reference);coordinate_frames.append('ABSOLUTE')
                    if all(displacement.get(k) is not None for k in ('north','east')):
                        origins.append([values[k]-displacement[k] for k in ('north','east')])
                elif all(k in values for k in ('north','east')):
                    coordinate_frames.append('OFFSETS')
                else:coordinate_frames.append('NONE')
                for child in station:
                    if _local(child.tag) in ('md','tvd') and child.get('datum'):
                        source_reference.setdefault('depth_datum',child.get('datum'))
                values["uid"] = station.attrib.get("uid")
                stations.append(values)
        obj["stations"] = stations
        azi_ref=next((child.text for child in node if _local(child.tag)=='aziref'),None)
        if azi_ref:
            obj['north_reference']={'grid north':'GRID_NORTH','true north':'TRUE_NORTH','magnetic north':'MAGNETIC_NORTH'}.get(azi_ref)
            if obj['north_reference']:source_reference['north_reference']=obj['north_reference']
        if origins:
            if any(max(abs(a-b) for a,b in zip(origin,origins[0]))>.02 for origin in origins[1:]):
                raise ValueError('WITSML绝对坐标与井口位移使用了不一致的原点')
            for key,value in zip(('north','east'),origins[0]):source_reference['wellhead_'+key]=value
        if coordinate_frames and set(coordinate_frames)<= {'OFFSETS','NONE'}:
            source_reference['coordinates_are_offsets']=True
        elif 'OFFSETS' in coordinate_frames:
            if not origins:raise ValueError('WITSML混合绝对坐标与相对位移，缺少可确定的井口原点')
            for row,frame in zip(stations,coordinate_frames):
                if frame=='OFFSETS':
                    for key in ('north','east'):row[key]+=source_reference['wellhead_'+key]
        stations.sort(key=lambda row: row['md'])
        if stations:
            first=stations[0];source_reference['origin_md']=first['md']
            for key in ('north','east','tvd'):
                if first.get(key) is not None:source_reference['origin_'+key]=first[key]
        obj['reference']=source_reference
        obj["station_count"] = len(stations)
        trajectories.append(obj)
    if implicit_stations:
        implicit_stations.sort(key=lambda row: row["md"])
        if implicit_origins:
            implicit_reference['wellhead_north']=implicit_origins[0][0];implicit_reference['wellhead_east']=implicit_origins[0][1]
        if implicit_frames and set(implicit_frames)<= {'OFFSETS','NONE'}:implicit_reference['coordinates_are_offsets']=True
        implicit_reference['origin_md']=implicit_stations[0]['md']
        for key in ('north','east','tvd'):
            if implicit_stations[0].get(key) is not None:implicit_reference['origin_'+key]=implicit_stations[0][key]
        trajectories.append({"type": "trajectory", "uid": root.attrib.get("uid"), "stations": implicit_stations,
                             "reference":implicit_reference,"station_count": len(implicit_stations)})
    if not trajectories:
        raise ValueError("WITSML XML 中没有 trajectoryStation")
    return {"version": version, "namespace": root.tag.split("}", 1)[0].lstrip("{") if "}" in root.tag else "", "objects": objects, "trajectories": trajectories}


def patch_witsml(content: bytes, stations: list[dict], locator: str, reference: dict) -> bytes:
    """Rewrite one selected trajectory, including its existing coordinate fields.

    Values arrive in source bearing / SI units. Restore each XML measure's own
    units, preserve unrelated trajectories, and validate the final document.
    """
    from copy import deepcopy
    from lxml import etree as XML
    from .standard_exchange import validate_xml
    validate_xml(content,'read')
    if not stations:raise ValueError('WITSML轨迹至少需要一个测点')
    # xsi:type values contain namespace prefixes. ElementTree can rename the
    # declarations without rewriting those QName values; lxml preserves them.
    root=XML.fromstring(content,parser=XML.XMLParser(resolve_entities=False,no_network=True))
    containers=[e for e in root.iter() if _local(e.tag)=='trajectory'] or [root]
    match=re.fullmatch(r'xml:trajectory:(\d+)',locator)
    if not match or not 0<=int(match[1])-1<len(containers):raise ValueError('WITSML来源轨迹定位无效')
    index=int(match[1])-1;container=containers[index]
    candidates=[e for e in container.iter() if _local(e.tag)=='trajectorystation']
    if not candidates:raise ValueError('WITSML来源中没有轨迹测点')
    original=inspect_witsml(content)['trajectories'][index]
    context={**original.get('reference',{}),**reference}
    head={}
    for key in ('north','east'):
        value=context.get('wellhead_'+key)
        if value is None and context.get('coordinates_are_offsets') and context.get('origin_'+key) is not None and original['stations'][0].get(key) is not None:
            value=float(context['origin_'+key])-original['stations'][0][key]
        if value is not None:head[key]=float(value)

    def write_measure(node,value,angle=False):
        unit=str(node.get('uom') or ('dega' if angle else 'm')).lower()
        if angle:
            if unit in {'rad','radian','radians'}:value=math.radians(value)
            elif unit not in {'deg','dega','degree','degrees'}:raise ValueError('不能安全回写WITSML角度单位：'+unit)
        elif unit in {'ft','feet'}:value/=.3048
        elif unit=='ftus':value/=1200/3937
        elif unit not in {'m','meter','meters'}:raise ValueError('不能安全回写WITSML长度单位：'+unit)
        node.text=format(float(value),'.17g')

    parents={child:parent for parent in container.iter() for child in parent}
    used={e.get('uid') for e in container.iter() if e.get('uid')}
    for i,row in enumerate(stations):
        if i<len(candidates):station=candidates[i]
        else:
            station=deepcopy(candidates[-1]);parent=parents[candidates[-1]]
            parent.insert(list(parent).index(candidates[-1])+1+i-len(candidates),station)
            uid='station-'+str(i+1)
            while uid in used:uid+='-new'
            station.set('uid',uid);used.add(uid)
        for child in station:
            field=_local(child.tag)
            key={'md':'md','measureddepth':'md','incl':'inclination','inc':'inclination',
                 'inclination':'inclination','azi':'azimuth','azimuth':'azimuth','tvd':'tvd'}.get(field)
            if key:
                if row.get(key) is None:raise ValueError('所选版本缺少WITSML回写字段：'+key)
                write_measure(child,float(row[key]),key in {'inclination','azimuth'})
            elif field in {'dispns','dispew'}:
                axis='north' if field=='dispns' else 'east'
                if row.get(axis) is None or axis not in head:raise ValueError('WITSML位移回写缺少井口坐标或所选版本坐标')
                write_measure(child,float(row[axis])-head[axis])
            elif field=='location':
                parts={_local(c.tag):c for c in child}
                if not all(row.get(k) is not None for k in ('north','east')):raise ValueError('所选版本缺少位置坐标')
                if 'northing' in parts and 'easting' in parts:
                    write_measure(parts['northing'],float(row['north']));write_measure(parts['easting'],float(row['east']))
                elif 'coordinate1' in parts and 'coordinate2' in parts and 'crs' in parts:
                    code=next((n.text for n in parts['crs'].iter() if _local(n.tag)=='epsgcode'),None)
                    if not code:raise ValueError('WITSML位置回写需要明确的投影EPSG坐标基准')
                    from pyproj import CRS
                    first_north=CRS.from_epsg(int(code)).axis_info[0].direction=='north'
                    parts['coordinate1'].text=format(float(row['north' if first_north else 'east']),'.17g')
                    parts['coordinate2'].text=format(float(row['east' if first_north else 'north']),'.17g')
                else:raise ValueError('此WITSML位置类型尚不能安全回写')
    for station in candidates[len(stations):]:parents[station].remove(station)
    for child in container:
        field=_local(child.tag)
        key={'mdmn':'md','mdmx':'md','tvdmn':'tvd','tvdmx':'tvd'}.get(field)
        if key and all(row.get(key) is not None for row in stations):
            value=(min if field.endswith('mn') else max)(float(row[key]) for row in stations)
            write_measure(child,value)
    raw=XML.tostring(root,encoding='utf-8',xml_declaration=True)
    validate_xml(raw,'read')
    return raw


def stations_from_witsml(content: bytes | str, trajectory_uid: str | None = None) -> list[dict[str, Any]]:
    """Select a single trajectory; never concatenate different wellbores."""
    result = inspect_witsml(content)
    trajectories=result["trajectories"]
    if trajectory_uid:
        trajectories=[t for t in trajectories if t.get('uid')==trajectory_uid]
        if len(trajectories)!=1:raise ValueError('所选 WITSML 轨迹标识不存在或不唯一')
    elif len(trajectories)!=1:
        raise ValueError('WITSML 包含多条轨迹，请在连接器配置中选择轨迹标识')
    rows: list[dict[str, Any]] = []
    for trajectory in trajectories:
        for row in trajectory["stations"]:
            converted=dict(row, trajectory_uid=trajectory.get("uid"), witsml_version=result["version"])
            if trajectory.get('north_reference'):converted['north_reference']=trajectory['north_reference']
            reference=trajectory.get('reference') or {}
            if reference.get('coordinates_are_offsets'):
                converted['coordinates_are_offsets']=True
            rows.append(converted)
    rows.sort(key=lambda row: row["md"])
    return rows
