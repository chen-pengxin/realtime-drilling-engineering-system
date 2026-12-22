package com.ruoyi.web.controller.drilling;

/** Numeric evidence written when an alarm is detached from its retired scan result. */
public final class CollisionAlarmEvidenceSql
{
    private CollisionAlarmEvidenceSql() {}

    public static final String NEIGHBOR_WELL_ID = number("neighbor_well_id", "UNSIGNED");
    static final String MIN_DISTANCE = number("min_distance", "DECIMAL(24,10)");
    static final String SF = number("sf", "DECIMAL(24,10)");
    static final String REFERENCE_MD = number("reference_md", "DECIMAL(24,10)");
    static final String NEIGHBOR_MD = number("neighbor_md", "DECIMAL(24,10)");

    private static String number(String field, String type)
    {
        // The archive writes numeric fields to JSON. Missing or nonnumeric evidence stays null.
        String json = "JSON_EXTRACT(a.rule_snapshot_json,'$.scan_evidence." + field + "')";
        return "CASE WHEN JSON_TYPE(" + json + ") IN ('INTEGER','UNSIGNED INTEGER','DOUBLE','DECIMAL')"
                + " THEN CAST(JSON_UNQUOTE(" + json + ") AS " + type + ") END";
    }
}
