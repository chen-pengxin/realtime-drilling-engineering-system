"""Canonical engineering identity names; aliases are accepted only at boundaries.

Never rename raw document cells, SQL name columns, coordinate axes or units.
Conflicting source labels remain evidence rather than creating another entity.
"""
IDENTITY_ALIASES = {
    "well_group": ("site", "field", "site_name"),
    "block": ("development_block",),
    "location": ("administrative_location",),
    "structural_position": ("geological_structure",),
}
IDENTITY_CONTAINERS = {
    "metadata", "engineering", "confirmed_engineering", "engineering_tables",
    "basic", "entity_basic", "reference", "proposed", "confirmed", "values", "properties",
    "BLOCK", "WELL_GROUP", "WELL", "WELLBORE", "source_evidence", "descriptor",
}
IDENTITY_LISTS = {"associations", "engineering_relations", "targets", "files", "extractions", "trajectories"}


def normalize_identity(value, *, strict=False):
    """Copy a business identity/known envelopes; canonical key wins, blank doesn't.

    Raw source namespace, document cells, logs and immutable source evidence are
    deliberately not visited. Thus a protocol's FIELD heading is not a site.
    """
    if not isinstance(value, dict):
        return value
    result = dict(value)
    conflicts = list(result.get("field_alias_conflicts") or [])
    for canonical, aliases in IDENTITY_ALIASES.items():
        candidates = [(key, result[key].strip() if isinstance(result[key], str) else result[key])
                      for key in (canonical, *aliases) if result.get(key) not in (None, "")]
        candidates = [(key, item) for key, item in candidates if item != ""]
        if candidates:
            selected = candidates[0][1]
            result[canonical] = selected
            for key, item in candidates[1:]:
                if item == selected:
                    continue
                conflict = {"field": canonical, "canonical_value": selected,
                            "source_key": key, "source_value": item}
                if strict:
                    raise ValueError(f"字段 {canonical} 与旧字段 {key} 的值冲突，请只提交确认后的统一字段")
                if conflict not in conflicts:
                    conflicts.append(conflict)
        for alias in aliases:
            result.pop(alias, None)
    if conflicts:
        result["field_alias_conflicts"] = conflicts
    for key in IDENTITY_CONTAINERS & result.keys():
        if isinstance(result[key], dict):
            result[key] = normalize_identity(result[key], strict=strict)
    for key in IDENTITY_LISTS & result.keys():
        if isinstance(result[key], list):
            result[key] = [normalize_identity(item, strict=strict) for item in result[key]]
    return result
