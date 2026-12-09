from app.adapters.survey_metadata import survey_metadata

def test_explicit_local_absolute_and_wellhead_datum_have_separate_semantics():
    metadata=survey_metadata('坐标基准 | 模拟平面坐标 网格北 N/E为绝对坐标\n测深与垂深基准 | 井口为0 向下为正')
    assert metadata['coordinates_are_offsets'] is False
    assert metadata['coordinate_system']=='LOCAL_ENU'
    assert metadata['local_frame_explicit'] is True
    assert metadata['depth_datum']=='WELLHEAD'
    assert metadata['depth_datum_elevation_m']==0
    assert 'crs' not in metadata
    ordinary=survey_metadata('坐标基准 | 北京54\n')
    assert 'local_frame_explicit' not in ordinary
