"""WITS Level 0 ASCII framing with directional record 7 field mapping."""
import math
import re

DEFAULT_ITEMS = {"md": "0708", "inclination": "0713", "azimuth": "0715"}


def mapping(config: dict) -> dict:
    result = {key: str((config.get("witsItems") or {}).get(key, default)) for key, default in DEFAULT_ITEMS.items()}
    if any(not re.fullmatch(r"[0-9]{4}", code) for code in result.values()) or len(set(result.values())) != 3:
        raise ValueError("WITS 测深、井斜、方位项码必须是不同的四位数字")
    return result


def decode(content: bytes, config: dict, partial: str = "") -> tuple[list[dict], str]:
    text = partial + content.decode("ascii", errors="replace")
    items = mapping(config); rows = []
    while "!!" in text:
        packet, text = text.split("!!", 1)
        raw_packet = packet[-4096:]
        if "&&" not in packet:
            rows.append({"_parse_error": "WITS 缺少 && 记录起始标记", "_raw": raw_packet})
            continue
        packet = packet.rsplit("&&", 1)[1]
        try:
            values = {}
            for line in packet.splitlines():
                line = line.strip()
                if not line:
                    continue
                if len(line) < 5 or not line[:4].isdigit():
                    raise ValueError("WITS 项必须以四位项码开头")
                values[line[:4]] = line[4:].strip()
            if not any(code in values for code in items.values()):
                continue  # Other WITS record types are not trajectory measurements.
            row = {}
            for key, code in items.items():
                if code not in values:
                    raise ValueError("WITS 记录缺少已配置测斜项 " + code)
                value = float(values[code])
                if not math.isfinite(value):
                    raise ValueError("WITS 测点包含非有限数值")
                row[key] = value
        except (TypeError, ValueError) as exc:
            rows.append({"_parse_error": f"WITS测点解析失败：{exc}", "_raw": packet[-4096:]})
            continue
        if config.get("lengthUnit", "m") == "ft":
            row["md"] *= 0.3048
        if config.get("angleUnit", "deg") == "rad":
            row["inclination"] = math.degrees(row["inclination"])
            row["azimuth"] = math.degrees(row["azimuth"])
        if items['azimuth']=='0715':row['north_reference']=config.get('northReference','TRUE_NORTH')
        rows.append(row)
    return rows, text if text.strip() else ""


def encode(rows: list[dict], config: dict) -> bytes:
    items = mapping(config); records = []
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
