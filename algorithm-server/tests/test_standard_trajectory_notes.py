from app.shared.trajectory.min_curvature import SurveyStation
from app.shared.trajectory.reduction import standard_table


def test_standard_table_marks_profile_landmarks_and_keeps_source_remark():
    stations = [
        SurveyStation(0, 0, 90),
        SurveyStation(100, 0, 90),
        SurveyStation(200, 10, 90),
        SurveyStation(300, 20, 90),
        SurveyStation(400, 10, 90),
        SurveyStation(500, 10, 90),
    ]

    rows = standard_table(
        stations,
        kind="DESIGN",
        target_mds=[300],
        source_rows=[{"md": 200, "remark": "造斜控制点"}],
    )

    assert rows[0]["remark"] == "井口"
    assert rows[2]["remark"] == "造斜控制点；造斜点；增斜段"
    assert "靶点" in rows[3]["remark"]
    assert "降斜段" in rows[4]["remark"]
    assert rows[-1]["remark"] == "井底"
