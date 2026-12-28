"""WITS Level 0 ASCII framing with directional and MWD field mapping."""
from __future__ import annotations

from datetime import datetime, timezone
import math
import re

DEFAULT_ITEMS = {"md": "0708", "inclination": "0713", "azimuth": "0715"}

# WITS item codes used by the common directional/MWD record.  A source may
# override any of these through config.witsItems; unknown configured names are
# still retained by their business name and raw item code.
KNOWN_ITEMS = {
    "date": "0705",
    "time": "0706",
    "md": "0708",
    "tvd": "0709",
    "inclination": "0713",
    "azimuth_raw": "0714",
    "azimuth": "0715",
    "mtf": "0716",
    "gtf": "0717",
    "north": "0718",
    "east": "0719",
    "magnetic_field_strength": "0723",
    "magnetic_dip": "0724",
    "total_gravity": "0727",
    "bit_depth": "0810",
    "bit_tvd": "0811",
    "gamma": "0824",
    "gamma_up": "0827",
    "gamma_down": "0828",
    "near_bit_inclination": "0830",
    "resistivity_1": "0831",
    "resistivity_2": "0832",
    "gamma_left": "0833",
    "gamma_right": "0834",
    "temperature": "0835",
    "standoff_toolface": "0841",
    "standoff": "0842",
}

# Values are represented in the canonical units used by the Java MWD store.
FIELD_UNITS = {
    "md": "m",
    "tvd": "m",
    "north": "m",
    "east": "m",
    "inclination": "deg",
    "azimuth_raw": "deg",
    "azimuth": "deg",
    "mtf": "deg",
    "gtf": "deg",
    "magnetic_dip": "deg",
    "near_bit_inclination": "deg",
    "standoff_toolface": "deg",
    "magnetic_field_strength": "nT",
    "total_gravity": "mGal",
    "bit_depth": "m",
    "bit_tvd": "m",
    "gamma": "API",
    "gamma_up": "API",
    "gamma_down": "API",
    "gamma_left": "API",
    "gamma_right": "API",
    "resistivity_1": "ohm.m",
    "resistivity_2": "ohm.m",
    "temperature": "degC",
    "standoff": "m",
}

_LENGTH_FIELDS = {"md", "tvd", "north", "east", "bit_depth", "bit_tvd", "standoff"}
_ANGLE_FIELDS = {
    "inclination", "azimuth_raw", "azimuth", "mtf", "gtf", "magnetic_dip",
    "near_bit_inclination", "standoff_toolface",
}


def _validate_items(items: dict | None) -> dict[str, str]:
    """Validate the configured WITS map and return its effective field map.

    Geometry fields always have a value.  Additional fields are accepted so a
    source can expose the directional and MWD channels carried by the same
    WITS record.  The effective map is checked as one namespace to prevent a
    configured override from leaving the previous built-in code ambiguous.
    """
    if items is None:
        items = {}
    if not isinstance(items, dict):
        raise ValueError("WITS字段映射必须是对象")
    result: dict[str, str] = {key: str(default) for key, default in DEFAULT_ITEMS.items()}
    for key, value in items.items():
        field = str(key)
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", field):
            raise ValueError("WITS 字段名无效")
        code = str(value)
        if not re.fullmatch(r"[0-9]{4}", code):
            raise ValueError("WITS 项码必须是四位数字")
        result[field] = code

    required_codes = [result[key] for key in DEFAULT_ITEMS]
    if len(set(required_codes)) != len(required_codes):
        raise ValueError("WITS 测深、井斜、方位项码必须是不同的四位数字")

    # Built-in non-geometry fields are part of the same record namespace.  A
    # configured extension or override may not alias any active built-in code.
    effective_known = dict(KNOWN_ITEMS)
    for field, code in result.items():
        if field in effective_known:
            effective_known[field] = code
    known_codes = list(effective_known.values())
    if len(known_codes) != len(set(known_codes)):
        raise ValueError("WITS 项码不能重复")
    all_codes = known_codes + [code for field, code in result.items() if field not in effective_known]
    if len(all_codes) != len(set(all_codes)):
        raise ValueError("WITS 项码不能重复")
    return result


def mapping(config: dict) -> dict:
    """Return the required geometry mapping (kept for encode compatibility)."""
    return {key: _validate_items(config.get("witsItems") or {})[key] for key in DEFAULT_ITEMS}


def _field_codes(config: dict) -> dict[str, str]:
    configured = _validate_items(config.get("witsItems") or {})
    result = dict(KNOWN_ITEMS)
    # An override replaces the built-in code for that field.  Do not retain the
    # old code in the reverse map: that would make one source item ambiguous.
    for field, code in configured.items():
        if field in result:
            result[field] = code
        else:
            result[field] = code
    return result


def _timestamp(date_value: str | None, time_value: str | None) -> str | None:
    if not date_value or not time_value:
        return None
    date_text = re.sub(r"\D", "", date_value)
    time_text = re.sub(r"\D", "", time_value).zfill(6)
    if len(date_text) == 6:
        date_text = ("20" if int(date_text[:2]) < 70 else "19") + date_text
    if len(date_text) != 8 or len(time_text) < 6:
        return None
    try:
        value = datetime.strptime(date_text + time_text[:6], "%Y%m%d%H%M%S")
    except ValueError:
        return None
    return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _numeric(value: str, field: str, config: dict) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("WITS 测点包含非有限数值")
    length_unit = config.get("lengthUnit", "m")
    angle_unit = config.get("angleUnit", "deg")
    if field in _LENGTH_FIELDS and length_unit == "ft":
        number *= 0.3048
    if field in _ANGLE_FIELDS and angle_unit == "rad":
        number = math.degrees(number)
    return number


def decode(content: bytes, config: dict, partial: str = "") -> tuple[list[dict], str]:
    text = partial + content.decode("ascii", errors="replace")
    required = mapping(config)
    field_codes = _field_codes(config)
    code_to_field: dict[str, str] = {}
    for field, code in field_codes.items():
        # A configured code is authoritative over a default catalogue code.
        code_to_field[code] = field
    rows = []
    while "!!" in text:
        packet, text = text.split("!!", 1)
        raw_packet = packet[-4096:]
        if "&&" not in packet:
            rows.append({"_parse_error": "WITS 缺少 && 记录起始标记", "_raw": raw_packet})
            continue
        packet = packet.rsplit("&&", 1)[1]
        values: dict[str, str] = {}
        try:
            for line in packet.splitlines():
                line = line.strip()
                if not line:
                    continue
                if len(line) < 5 or not line[:4].isdigit():
                    raise ValueError("WITS 项必须以四位项码开头")
                values[line[:4]] = line[4:].strip()
        except ValueError as exc:
            rows.append({"_parse_error": f"WITS测点解析失败：{exc}", "_raw": packet[-4096:]})
            continue
        if not any(code in values for code in required.values()):
            continue  # Other WITS record types are not trajectory measurements.

        row: dict = {}
        warnings: list[str] = []
        raw: dict[str, str] = {}
        units: dict[str, str] = {}
        has_extension = any(code not in required.values() for code in values)
        for code, raw_value in values.items():
            raw[code] = raw_value
            field = code_to_field.get(code)
            if not field:
                continue
            if field in {"date", "time"}:
                continue
            try:
                row[field] = _numeric(raw_value, field, config)
                if field in FIELD_UNITS:
                    units[field] = FIELD_UNITS[field]
            except (TypeError, ValueError):
                if field in required:
                    row = {}
                    warnings = []
                    rows.append({
                        "_parse_error": f"WITS测点解析失败：必填字段 {field} 不是有效数值",
                        "_raw": packet[-4096:],
                    })
                    break
                warnings.append(f"{field}（{code}）不是有效数值，已保留原始项码")
        else:
            missing = [key for key, code in required.items() if code not in values]
            if missing:
                rows.append({
                    "_parse_error": "WITS 记录缺少已配置测斜项 " + ",".join(required[key] for key in missing),
                    "_raw": packet[-4096:],
                    "_wits_raw": raw,
                })
                continue
            timestamp = _timestamp(values.get(field_codes.get("date", KNOWN_ITEMS["date"])),
                                  values.get(field_codes.get("time", KNOWN_ITEMS["time"])))
            if timestamp:
                row["timestamp"] = timestamp
            if "azimuth" in row and required["azimuth"] == "0715":
                row["north_reference"] = config.get("northReference", "TRUE_NORTH")
            # Preserve the original three-field geometry contract for existing
            # callers. Extended or unknown items carry the raw evidence and units.
            if has_extension:
                row["_wits_raw"] = raw
                if units:
                    row["_units"] = units
                if warnings:
                    row["_parse_warnings"] = warnings
            rows.append(row)
    return rows, text if text.strip() else ""


def encode(rows: list[dict], config: dict) -> bytes:
    # Keep the established Level 0 encoder contract: geometry fields are the
    # only values emitted unless a sender explicitly implements its own writer.
    items = mapping(config)
    records = []
    for row in rows:
        lines = ["&&"]
        for key, code in items.items():
            value = float(row[key])
            if config.get("lengthUnit", "m") == "ft" and key == "md":
                value /= 0.3048
            if config.get("angleUnit", "deg") == "rad" and key != "md":
                value = math.radians(value)
            if not math.isfinite(value):
                raise ValueError("WITS 测点包含非有限数值")
            lines.append(code + format(value, ".12g"))
        records.append("\r\n".join(lines + ["!!", ""]))
    return "".join(records).encode("ascii")
