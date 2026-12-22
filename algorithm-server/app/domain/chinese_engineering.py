"""Chinese source identities. Titles and explicit relationships precede folders.

Dataset/organization/geological structure are provenance, not an asset identity.
The catalog builder exposes only block -> field -> well -> wellbore.
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

# A well identity is determined from a labelled well value or the nearby
# ``井`` heading.  It must not depend on a surname/prefix allow-list: Chinese
# source sets contain names such as 李20-24, 青石峁-12 and other local codes.
# Keep this expression deliberately structural (letters + digits + an optional
# branch/sequence suffix), and apply it only to identity contexts below.
WELL = r"(?:[\u4e00-\u9fffA-Za-z]{1,12}\s*)?(?:\d+(?:\s*[-_/]\s*\d+)+(?:\s*[A-Za-z]{1,4}\s*\d*)?|\d+(?:\s*[A-Za-z]{1,4}\s*\d*)?)"


def well_names(text: str) -> list[str]:
    values=[]
    for value in re.findall(WELL, text):
        value=re.sub(r"\s+", "", value)
        if _valid_well_name(value): values.append(value)
    return list(dict.fromkeys(values))


def _valid_well_name(value: str) -> bool:
    if not value or re.fullmatch(r"\d+(?:\.\d+)?m?", value, re.I): return False
    first_digit=next((i for i,ch in enumerate(value) if ch.isdigit()), -1)
    prefix=value[:first_digit] if first_digit>=0 else ""
    if not prefix and not re.search(r"[-_/]", value): return False
    if any(ch in prefix for ch in "井组口其它同"):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z]", value) or re.search(r"[-_/]", value))


def _canonical_well_name(value: str) -> str:
    """Remove document prose that was captured before a labelled well name.

    A cover can print ``青石峁 地区李20-24井`` without a separator.  The
    structural matcher quite correctly sees the whole run, but ``地区`` is a
    geographic marker and is never part of the asset identity.
    """
    value = re.sub(r"\s+", "", str(value or ""))
    value = re.sub(r"^(?:关于|地区)", "", value)
    return value


def _near_well_names(text: str) -> list[str]:
    """Read names used immediately before a Chinese ``井`` heading."""
    return list(dict.fromkeys(
        re.sub(r"\s+", "", match.group(1))
        for match in re.finditer(r"(" + WELL + r")\s*井(?![组场])", text)
        if _valid_well_name(re.sub(r"\s+", "", match.group(1)))
    ))


def _label_value(text: str, labels: str) -> str:
    # Source forms use both ``标签：值`` and wide-spaced Word cells such as
    # ``工 程 师：巢发邦``. Expand only spaces *inside* each known label so the
    # separator between the label and value remains a real boundary.
    expanded=[]
    for label in labels.split('|'):
        chars=list(label)
        expanded.append(''.join(re.escape(ch)+(r'[ \t]*' if i < len(chars)-1 and '\u4e00' <= ch <= '\u9fff' else '') for i,ch in enumerate(chars)))
    label_pattern='|'.join(expanded)
    match = re.search(r"(?im)^\s*(?:\d+[、.)]?[ \t]*)?(?:" + label_pattern + r")(?:[：:][ \t]*|[ \t]+)([^\n|；;]+)", text)
    if not match:
        # Chinese forms frequently put several labelled fields on one line,
        # for example ``井别：开发评价井 井型：水平井``.
        match = re.search(r"(?:" + label_pattern + r")(?:[：:][ \t]*|[ \t]+)([^\n|；;]+)", text)
    return re.sub(r"\s+", " ", match.group(1)).strip(" ：:,。；;\t") if match else ""


def _first_label_number(text: str, labels: str) -> float | None:
    value = _label_value(text, labels)
    match = re.search(r"[+-]?\d+(?:\.\d+)?", value)
    return float(match.group()) if match else None


def _section_value(text: str, labels: str) -> str:
    """Read a paragraph printed below a standalone Chinese heading."""
    names = tuple(labels.split('|'))
    lines = text.splitlines()
    for index, line in enumerate(lines):
        compact = re.sub(r"\s+", "", line).strip('：:')
        if compact not in names:
            continue
        for candidate in lines[index + 1:index + 4]:
            value = re.sub(r"\s+", " ", candidate).strip(' ，,。；;\t')
            if not value:
                continue
            if value in names or value in ('变更依据', '设计依据', '变更原因') or re.fullmatch(r"\d+(?:\.\d+)*\.?", value):
                continue
            return value
    return ""


def describe_chinese(name: str, text: str, source_path: str) -> dict:
    parts = PurePosixPath(source_path or name).parts
    folder = next((p for p in reversed(parts[:-1]) if re.search(WELL, p)), "")
    folder_well = (well_names(folder) or [""])[0]
    filename_well = (well_names(name) or [""])[0]
    # A neighbouring-well list or a numeric table is not a document title.
    title = text.lstrip()[:2000]
    labelled_well = _label_value(title, r"井号|井名|井名称|Well")
    body_names = [_canonical_well_name(value) for value in _near_well_names(title)]
    body_names.extend(well_names(labelled_well))
    body_names = list(dict.fromkeys(body_names))
    multi_title = re.match(r"[^\n]{0,35}[（(]([^\n）)]+)[）)]\s*井", title)
    multi = well_names(multi_title.group(1)) if multi_title else []
    if len(multi) > 1:
        targets = multi
    else:
        # Full well names in a title beat truncated file names. Otherwise keep
        # folder evidence when it is a strict extension of a title/file alias.
        cover_names = [_canonical_well_name(n) for n in _near_well_names(title[:600]) if _canonical_well_name(n) not in body_names]
        if labelled_well:
            cover_names.extend(well_names(labelled_well))
        chosen = body_names[0] if body_names else (cover_names[0] if cover_names else filename_well or folder_well)
        if (folder_well and chosen and folder_well.startswith(chosen) and chosen != folder_well
                and not re.search(re.escape(chosen) + r"\s*井", name)):
            chosen = folder_well
        targets = [_canonical_well_name(chosen)] if chosen else []
    conflicts = []
    for field, value in (("filename", filename_well), ("directory", folder_well)):
        if value and targets and value not in targets:
            conflicts.append({"field": field, "value": value, "resolved_to": targets,
                              "evidence": "正文标题" if body_names or multi else "完整井名/来源目录"})
    group = re.search("(" + WELL + r")\s*井组", text[:1800])
    def asset_label(labels):
        # Only an explicit field label can establish a site. In prose, e.g.
        # ‘离井场 300m 以上’, the words following 井场 describe a distance.
        match = re.search(r'(?im)(?:^|[|])\s*(?:' + labels + r')[ \t]*(?:[：:|][ \t]*|[ \t]+)([^\n|；;，,。]+)', text)
        value = match[1].strip() if match else ''
        return value if value and not re.match(r'^\d+(?:\.\d+)?\s*(?:m\b|米)', value, re.I) else ''

    labelled_site = asset_label(r'井[ \t]*组(?:[ \t]*号)?')
    site = (well_names(labelled_site) or [re.sub(r'\s+', '', labelled_site)])[0] if labelled_site else (re.sub(r'\s+', '', group.group(1)) if group else '')
    field = asset_label(r'井[ \t]*场(?:名称)?|平台(?:名称)?|作业区').split('井口坐标', 1)[0].strip()
    field_match = re.search(r"属于\s*([\u4e00-\u9fffA-Za-z0-9_/\- \t]{2,60}?)\s*井场", text)
    if not field and field_match:
        field = re.sub(r"\s+", "", field_match.group(1))
    project_group_match = re.search(r"(?:^|[ \t])([\u4e00-\u9fffA-Za-z0-9]{2,40}评价项目组)", title)
    if not project_group_match:
        project_group_match = re.search(r"(?:^|[ \t])([\u4e00-\u9fffA-Za-z0-9]{2,40}项目组)", title)
    project_group = project_group_match.group(1).strip() if project_group_match else ""
    if not field:
        # “李20-24井组，共2口” is the well-site/group level printed between
        # the block heading and the individual well name.  The project group
        # above it remains project metadata and must not replace this field.
        field = site
    if field.startswith('地区') and len(field) > 2:
        field = field[2:]
    targets = [_canonical_well_name(target) for target in targets]
    block = _label_value(text, r"区块名称|开发区块|区块")
    if not block:
        # ``青石峁 地区 李20-24井`` is a block heading, not a field name.
        block_match = re.search(r"([\u4e00-\u9fffA-Za-z0-9]{2,40}\s*(?:地区|区块|区域))", title)
        block = re.sub(r"\s+", "", block_match.group(1)) if block_match else ""
    location = re.search(r"(?:井场位于|地理位置\s*[：:|]?\s*)([^\n。；;|]{5,160})", text)
    location_value = location.group(1).strip() if location else ""
    if location_value:
        location_value = re.split(r"\s+(?:\d+[、.]|井场|本井|井口|地面|构造|坐标)", location_value, maxsplit=1)[0].strip(" ，,；;")
    structure = re.search(r"鄂\s*尔\s*多\s*斯\s*盆\s*地\s*伊\s*陕\s*斜\s*坡", text)
    gasfield = re.search(r"(神木气田|米脂气田)", text)
    development_block = re.search(r"(米脂北[—\-至]佳县区块|米脂北[—\-至]佳县)", text)

    def scalar(patterns, source=None):
        source = text if source is None else source
        for pattern in patterns:
            for found in re.finditer(pattern, source, re.I):
                # Ranges such as "850m～1260m" describe regional relief, not
                # the wellhead value.  DMS latitude/longitude is retained as
                # source text and is not reduced to the first degree number.
                tail = source[found.end(1):found.end(1) + 12]
                if re.match(r"\s*(?:m|米)?\s*[～\-—至]", tail, re.I):
                    continue
                if "计算" in tail[:8] or "范围" in tail[:8]:
                    continue
                value = found.group(1).replace(",", "").replace("，", "").strip()
                try:
                    return float(value)
                except ValueError:
                    continue
        return None

    north = scalar((
        r"(?:纵\s*(?:坐标)?\s*[（(]\s*[Xx]\s*[)）]|纵坐标|北坐标|北位移|\bX)\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",
    ))
    east = scalar((
        r"(?:横\s*(?:坐标)?\s*[（(]\s*[Yy]\s*[)）]|横坐标|东坐标|东位移|\bY)\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",
    ))
    ground = scalar((
        r"地面\s*(?:海拔|高程|高度)\s*(?:[（(]\s*m\s*[)）])?\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",
    ))
    kb = scalar((r"(?:转盘面\s*海拔(?:\s*[（(]\s*补心高\s*[)）])?|补心\s*(?:海拔|高程|高度|高))\s*(?:[（(]\s*m\s*[)）])?\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",))
    coordinate_system_text = ""
    if re.search(r"北京\s*54\s*坐标|北京54", text):
        coordinate_system_text = "北京54"
    epsg = re.search(r"EPSG\s*[:：]?\s*(\d{4,6})", text, re.I)
    if epsg:
        coordinate_system_text = "EPSG:" + epsg.group(1)
    latitude = scalar((r"(?:北纬|纬度)\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",))
    longitude = scalar((r"(?:东经|经度)\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",))
    design_depth = scalar((
        r"设计井深\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",
        r"设计完钻井深\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",
    ))
    design_tvd = scalar((r"设计垂深\s*(?:[（(]\s*m\s*[)）])?\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",))
    actual_depth = scalar((
        r"(?:实际井底井深|实际井深|完井井深|完钻井深)\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",
    ))
    formation_match = re.search(r"(?:完钻层位|目的层|目标层位)\s*(?:[：:]\s*|\s+)([^\s|；;（）()]{2,30})", text)
    if not formation_match:
        formation_match = re.search(r"((?:本溪组|太原组|山西组|延安组|盒\s*\d+|\d+#\s*煤))", text)
    formation = formation_match.group(1).strip() if formation_match and not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", formation_match.group(1).strip()) else ""
    structural = _label_value(text, r"构造位置|所属构造|构造")
    basin_match = re.search(r"([\u4e00-\u9fffA-Za-z]{2,30}盆地)", text)
    basin = basin_match.group(1) if basin_match else ""
    operator_name = _label_value(text, r"钻井单位|施工单位|作业单位|承包单位")
    engineer = _label_value(text, r"工程师|责任工程师|钻井工程师")
    engineer = re.split(r"\s*(?:井史填写人|平台经理|钻井公司|钻井队)", engineer, maxsplit=1)[0].strip()
    well_type = _label_value(text, r"井型")
    well_category = _label_value(text, r"井别")
    paired_type = re.search(r"井\s*别\s*([^\s|；;]+)\s+井\s*型\s*([^\s|；;]+)", text)
    if paired_type:
        well_category, well_type = paired_type.group(1).strip(" ：:"), paired_type.group(2).strip(" ：:")
    well_type = re.split(r"\s*井\s*别\s*[:：]?|\s*(?:构造|井口坐标)", well_type, maxsplit=1)[0].strip()
    well_category = re.split(r"\s*井\s*型\s*[:：]?|\s*(?:构造|井口坐标)", well_category, maxsplit=1)[0].strip()
    if not well_category:
        category_match = re.search(r"井\s*别\s*[:：]?\s*([^\s|；;]+)", text)
        if category_match:
            well_category = category_match.group(1).strip()
    well_type = re.sub(r"\s+", "", well_type).strip("：:")
    well_category = re.sub(r"\s+", "", well_category).strip("：:")
    if well_type == "垂直井":
        well_type = "直井"
    risk_level = re.sub(r"\s+", "", _label_value(text, r"风险级别|风险等级"))
    change_reason = _label_value(text, r"设计变更原因|变更原因")
    if re.fullmatch(r"\d+(?:\.\d+)*\.?", change_reason or ""):
        change_reason = ""
    change_reason = change_reason or _section_value(text, '设计变更原因|变更原因')
    design_basis = _label_value(text, r"设计依据|变更依据")
    if re.fullmatch(r"\d+(?:\.\d+)*\.?", design_basis or ""):
        design_basis = ""
    design_basis = design_basis or _section_value(text, '设计依据|变更依据')
    # Read both numbered basis subsections, instead of returning only the
    # first application paragraph from a change-design document.
    basis_parts=[];lines=text.splitlines()
    for index,line in enumerate(lines):
        heading=re.sub(r'\s+','',line)
        if not re.fullmatch(r'(?:\d+(?:\.\d+)*\.?)?(?:设计依据|变更依据)',heading):continue
        part=[]
        for following in lines[index+1:index+12]:
            compact=re.sub(r'\s+','',following)
            if not compact:continue
            if re.fullmatch(r'\d+(?:\.\d+)*\.?',compact):continue
            if re.match(r'^\d+\.\d+\s*[^\d]',compact) or re.fullmatch(r'(?:设计依据|变更依据)',compact):break
            part.append(following.strip())
            if following.rstrip().endswith(('。','；',';')):break
        if part:
            value=' '.join(part).strip(' ，,。；;\t')
            if value not in basis_parts:basis_parts.append(value)
    if basis_parts:design_basis='；'.join(basis_parts)
    drilling_purpose = _label_value(text, r"钻探目的|钻井目的|作业目的")
    if re.fullmatch(r"\d+(?:\.\d+)*\.?", drilling_purpose or ""):
        drilling_purpose = _section_value(text, '钻探目的|作业目的')
    completion_status = _label_value(text, r"完井状态|完钻状态")
    project_name = _label_value(text, r"项目名称|工程名称")
    magnetic_declination = None
    from app.shared.source_values import angle_degrees
    angle=_label_value(text,r"磁偏角")
    if angle:
        try:magnetic_declination=angle_degrees(angle)
        except ValueError:pass
    well_bottom_section = re.search(r"井底坐标[：:]?(.{0,160})", text, re.S)
    well_bottom_text = well_bottom_section.group(1) if well_bottom_section else ""
    bottom_north = scalar((r"纵\s*(?:坐标)?\s*[（(]\s*[Xx]\s*[)）]\s*([+-]?\d+(?:\.\d+)?)",), well_bottom_text) if well_bottom_text else None
    bottom_east = scalar((r"横\s*(?:坐标)?\s*[（(]\s*[Yy]\s*[)）]\s*([+-]?\d+(?:\.\d+)?)",), well_bottom_text) if well_bottom_text else None
    # Some basic forms use labelled rows instead of a 井底坐标 heading.
    if bottom_north is None:
        bottom_north = scalar((r"井底\s*(?:纵坐标|北坐标|X)\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",), text)
    if bottom_east is None:
        bottom_east = scalar((r"井底\s*(?:横坐标|东坐标|Y)\s*[：:]?\s*([+-]?\d+(?:\.\d+)?)",), text)
    target_match = re.search(r"(?:靶点|目标点)\s*[：:]\s*[^\n]{1,160}", text)
    target_text = target_match.group(0).strip() if target_match else ""
    neighbours = []
    for match in re.finditer(r"(?:邻井|井场中有|同井组其它井口)[^\n。；;]{0,180}", text):
        clause=re.sub(r'^(?:邻井|井场中有|同井组其它井口)','',match.group(0))
        clause=re.sub(r'\d+\s*口(?:完钻)?井','',clause)
        for fragment in re.split(r'[、，,]|(?:和|及)(?=[\u4e00-\u9fffA-Za-z]*\d)',clause):
            fragment=re.sub(r'^[：:\s的]*(?:完钻井)?','',fragment)
            for candidate in _near_well_names(fragment):
                if not re.search('综合|预测|根据|参见|设计|附近|附图',candidate):neighbours.append(candidate)
    neighbours = [x for x in dict.fromkeys(neighbours) if x not in targets]
    role = "REFERENCE"
    purpose = "参考资料"
    classify = name if re.search(r"井斜|测斜|设计|靶点|井史|基本数据|完井|固井|套管|班报|申请|指令|审核|审批", name) else name + title[:160]
    for pattern, r, p in (
        (r"井斜|测斜", "TRAJECTORY_DATA", "实钻测斜"),
        (r"申请|指令|审核|审批", "ENGINEERING_REPORT", "工程指令与审批"),
        (r"变更设计|设计[（(]变更|优化", "ENGINEERING_REPORT", "工程设计变更"),
        (r"地质设计", "ENGINEERING_REPORT", "地质设计"),
        (r"工程设计|钻井设计", "ENGINEERING_REPORT", "钻井工程设计"),
        (r"靶点", "ENGINEERING_REPORT", "靶点资料"),
        (r"井史|基本数据|完井卡片|完井总结", "WELL_SUMMARY", "完井资料"),
        (r"固井", "CEMENTING_DATA", "固井数据"),
        (r"套管", "ENGINEERING_REPORT", "套管资料"),
        (r"班报|日报|钻井报表", "PRODUCTION_DATA", "钻井报表"),
    ):
        if re.search(pattern, classify):
            role, purpose = r, p
            break
    phase = "ACTUAL" if role == "TRAJECTORY_DATA" else "PLAN" if re.search(r"设计|靶点|优化", name) and purpose != "工程指令与审批" else ""
    if phase == 'PLAN':
        # Design reports quote completed neighbours; their average TD is not
        # an observation of the subject well's completed depth.
        actual_depth = None
    revision = "变更" if re.search(r"变更", name) else "三开优化" if "三开优化" in name else ""
    relations = []
    compact = re.sub(r"\s+", "", text)
    # Large numeric trajectory tables can become a long digit run after
    # whitespace removal. The well-name expression backtracks heavily on it.
    # Both literal markers are necessary for this relationship; retain the
    # complete text and run the existing matcher only when they are present.
    relation = (re.search("(" + WELL + r")井变更为(" + WELL + r")井的导眼井", compact)
                if '井变更为' in compact and '井的导眼井' in compact else None)
    if relation:
        kickoff = re.search(r"侧钻点[（(](\d+(?:\.\d+)?)m[）)]", compact)
        relations.append({"pilot": relation.group(1), "sidetrack": relation.group(2),
                          "kickoff_md": float(kickoff.group(1)) if kickoff else None,
                          "evidence": compact[max(0, relation.start()-10):relation.end()+40]})
    normalized_well = targets[0] if targets else ""
    if normalized_well.startswith('地区') and len(normalized_well) > 2:
        normalized_well = normalized_well[2:]
    return {"well": normalized_well, "source_wells": targets,
            "wellbore": "", "directory_well": folder_well,
            "filename_well": filename_well,
            "basin": basin or ("鄂尔多斯盆地" if structure else ""),
            "structural_position": structural or ("鄂尔多斯盆地伊陕斜坡" if structure else ""),
            "block": block or (development_block.group(1) if development_block else ""),
            "well_group": field,
            "project_name": project_name or project_group,
            "project_group": project_group,
            "operator_name": operator_name,
            "engineer": engineer,
            "well_type": well_type,
            "well_category": well_category,
            "risk_level": risk_level,
            "change_reason": change_reason,
            "design_basis": design_basis,
            "completion_status": completion_status,
            "drilling_purpose": drilling_purpose,
            "oilfield": gasfield.group(1) if gasfield else "",
            "location": location_value,
            "coordinate_system_text": coordinate_system_text,
            "coordinate_datum_name": coordinate_system_text if coordinate_system_text == "北京54" else "",
            "wellhead_north": north,
            "wellhead_east": east,
            "well_bottom_north": bottom_north,
            "well_bottom_east": bottom_east,
            "ground_elevation_m": ground,
            "kelly_bushing_elevation_m": kb,
            "latitude": latitude,
            "longitude": longitude,
            "design_depth_m": design_depth,
            "design_tvd_m": design_tvd,
            "actual_depth_m": actual_depth,
            "formation": formation,
            "magnetic_declination": magnetic_declination,
            "target_metadata": target_text,
            "neighbor_candidates": neighbours,
            "document_role": role, "document_purpose": purpose, "phase": phase,
            "trajectory_kind": "ACTUAL" if phase == "ACTUAL" else "DESIGN" if phase == "PLAN" else None,
            "business_revision": revision, "series_name": purpose,
            "outcome_name": purpose, "conflicts": conflicts, "bore_relationships": relations,
            "field_alias_conflicts": ([{"field": "well_group", "canonical_value": field,
                "source_key": "井组原文", "source_value": site}] if field and site and field != site else []),
            "identity_evidence": "正文标题" if body_names or multi or (not multi and cover_names) else "原始文件名" if filename_well else "来源目录"}


def build_manifest(records: list[dict]) -> dict:
    """Resolve a whole package without confusing its folders with its entities."""
    coal = [r for r in records if r["relative_path"].split("/")[0].startswith("采气")]
    descriptors = {r["relative_path"]: describe_chinese(PurePosixPath(r["relative_path"]).name,
                   r.get("text_excerpt", ""), r["relative_path"]) for r in coal}
    relations = {x["pilot"]: {**x, "source_path": path} for path, d in descriptors.items()
                 for x in d["bore_relationships"]}
    primaries = sorted({d["directory_well"] for d in descriptors.values() if d["directory_well"]})
    identities = set(primaries) | set(relations)
    # Shared well groups are evidence from the cover of a basic table/card.
    sites, evidence = {}, {}
    for path, d in descriptors.items():
        for source_well in d["source_wells"]:
            if source_well not in identities or not d["well_group"]:
                continue
            canonical = relations.get(source_well, {}).get("sidetrack", source_well)
            sites.setdefault(canonical, d["well_group"])
            evidence.setdefault(canonical, []).append({"source_path": path, "well_group": d["well_group"],
                                                       "location": d["location"]})
    # No shared group is invented from a numeric prefix. Single-well site
    # labels are derived administrative labels, clearly marked as such.
    files = []
    for r in coal:
        path = r["relative_path"]
        d = descriptors[path]
        targets = []
        for name in d["source_wells"]:
            if name not in identities:
                # A shortened alias (e.g. 米45-30指令) is scoped by its source
                # folder, never turned into another physical well.
                name = d["directory_well"]
            if not name:
                continue
            canonical = relations.get(name, {}).get("sidetrack", name)
            targets.append({"well": canonical, "wellbore": name,
                            "well_group": sites.get(canonical, canonical),
                            "well_group_basis": "井组资料" if canonical in sites else "独立井场管理名称（待确认）"})
        extractions = []
        for t in r.get("trajectories", []):
            target = dict(targets[0])
            # The package has one workbook containing both pilot and lateral.
            # Sheet purpose is explicit and independently retained per locator.
            relation = next((x for x in relations.values() if x["sidetrack"] == target["well"]), None)
            if relation and ("先导眼" in t["locator"] or "导眼" in t.get("label", "")):
                target["wellbore"] = relation["pilot"]
            extractions.append({"locator": t["locator"], "kind": t["kind"], **target})
        files.append({"path": path, "sha256": r.get("sha256"), "descriptor": d,
                      "targets": targets, "extractions": extractions})
    return {"primary_wells": primaries, "bore_relationships": list(relations.values()),
            "well_group_evidence": evidence, "files": sorted(files, key=lambda f: f["path"]),
            "block_status": "UNCONFIRMED",
            "scope_order": ["BLOCK", "WELL_GROUP", "WELL", "WELLBORE", "PLAN/SURVEY"]}
