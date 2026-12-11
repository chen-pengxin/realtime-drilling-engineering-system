from app.domain.chinese_engineering import build_manifest
from app.domain.engineering_documents import describe_document
from app.adapters.source_documents import extract_tables


def record(folder, filename, text, trajectories=None):
    return {"relative_path": f"采气二厂煤岩气完井资料+设计（11口）/{folder}井完井资料/{filename}",
            "text_excerpt": text, "sha256": filename, "trajectories": trajectories or []}


def test_body_title_corrects_reversed_filename_without_changing_the_original_path():
    r = record("双48-45YH4", "双45-48YH4钻井液完井总结.doc",
               "长庆油田分公司采气二厂气田产能建设项目组\n双48-45YH4井\n（双48-45井组，共3口）\n钻井液完井总结")
    d = describe_document("双45-48YH4钻井液完井总结.doc", r["text_excerpt"], r["relative_path"])
    assert d["well"] == "双48-45YH4"
    assert d["well_group"] == "双48-45"
    assert d["conflicts"][0]["value"] == "双45-48YH4"
    assert d["source_project"] == d["block_code"] == ""


def test_foreign_design_in_a_folder_uses_its_title_and_keeps_the_conflict():
    r = record("米41-37YH3", "米45-30YH5井钻井工程设计(7.docx", "米45-30YH5井钻井工程设计")
    d = describe_document("米45-30YH5井钻井工程设计(7.docx", r["text_excerpt"], r["relative_path"])
    assert d["well"] == "米45-30YH5"
    assert d["directory_well"] == "米41-37YH3"
    assert d["conflicts"][0]["field"] == "directory"


def test_truncated_and_misspelled_names_do_not_become_physical_wells():
    a = record("米45-30YH3", "米45-30指令统计.docx", "")
    b = record("米45-30YH3", "米45-30TH3井固井卡片.doc", "米45-30YH3井\n（米45-30井组，共7口）\n固井卡片")
    m = build_manifest([a, b])
    assert m["primary_wells"] == ["米45-30YH3"]
    assert {t["well"] for f in m["files"] for t in f["targets"]} == {"米45-30YH3"}


def test_shared_pad_is_a_parent_and_not_a_merged_well():
    records = [record(n, n+"井基本数据表.doc", n+"井基本数据表\n（米41-37井组，共4口）")
               for n in ("米41-37YH3", "米41-37YH5")]
    m = build_manifest(records)
    assert len(m["primary_wells"]) == 2
    assert {t["well_group"] for f in m["files"] for t in f["targets"]} == {"米41-37"}


def test_same_numeric_prefix_alone_does_not_infer_shared_pad():
    records = [record(n, n+"井工程设计.docx", n+"井工程设计") for n in ("米41-37YH3", "米41-37YH5")]
    m = build_manifest(records)
    assert len({t["well_group"] for f in m["files"] for t in f["targets"]}) == 2
    assert all(t["well_group_basis"].endswith("待确认）") for f in m["files"] for t in f["targets"])


def test_catalog_manifest_exposes_only_the_four_confirmed_engineering_levels():
    manifest = build_manifest([record("米125H", "米125H井工程设计.pdf", "米125H井工程设计")])
    assert manifest["scope_order"] == ["BLOCK", "WELL_GROUP", "WELL", "WELLBORE", "PLAN/SURVEY"]
    assert "project_status" not in manifest


def test_multiwell_report_is_one_original_with_two_bindings():
    a = record("米41-37YH3", "申请报告.doc", "煤岩气（米41-37YH3、米45-30YH3）井技术套管下深优化申请报告")
    b = record("米45-30YH3", "米45-30YH3井基本数据表.doc", "米45-30YH3井基本数据表")
    m = build_manifest([a, b])
    report = next(f for f in m["files"] if "申请" in f["path"])
    assert len(report["targets"]) == 2
    assert report["descriptor"]["document_role"] == "ENGINEERING_REPORT"
    assert len(m["files"]) == 2


def test_pilot_is_a_separate_bore_only_when_explicitly_supported():
    relation = "说明：麒35井变更为麒35H井的导眼井，麒35H井为麒35井回填侧钻实施的水平井。原井眼水泥填至侧钻点（2250m）以上50m。"
    records = [record("麒35H", "麒35H井钻井工程设计.pdf", "麒35H井钻井工程设计\n"+relation),
               record("麒35H", "麒35井工程设计.pdf", "麒35井钻井工程设计"),
               record("麒35H", "麒35H井井斜数据表.xlsx", "麒35井单点数据表\n麒35H井基本数据表",
                      [{"locator": "sheet:先导眼单点:header:2", "kind": "ACTUAL"},
                       {"locator": "sheet:水平井单点:header:2", "kind": "ACTUAL"}])]
    m = build_manifest(records)
    assert m["primary_wells"] == ["麒35H"]
    assert m["bore_relationships"][0]["kickoff_md"] == 2250
    pilot = next(f for f in m["files"] if f["path"].endswith("麒35井工程设计.pdf"))
    assert pilot["targets"][0]["well"] == "麒35H"
    assert pilot["targets"][0]["wellbore"] == "麒35"
    workbook = next(f for f in m["files"] if f["path"].endswith(".xlsx"))
    assert [e["wellbore"] for e in workbook["extractions"]] == ["麒35", "麒35H"]


def test_long_numeric_survey_does_not_infer_a_pilot_relationship():
    # Compact source excerpts contain runs of adjacent numeric table cells.
    text = '李20-24井钻井工程设计\n' + ('1234567890 ' * 3000)
    descriptor = describe_document('设计文档.docx', text)
    assert descriptor['well'] == '李20-24'
    assert descriptor.get('bore_relationships', []) == []


def test_neighbouring_wells_and_a_geological_structure_are_not_catalog_entities():
    d = describe_document("米125H井工程设计.pdf", "米125H井工程设计\n构造：鄂尔多斯盆地伊陕斜坡\n邻井米126井", "")
    assert d["source_wells"] == ["米125H"]
    assert d["structural_position"] == "鄂尔多斯盆地伊陕斜坡"
    assert d["block_code"] == ""


def test_survey_files_are_actual_and_do_not_fabricate_business_revision_numbers():
    a = describe_document("双48-45YH4井井斜数据表.xls")
    b = describe_document("双48-45YH4井井斜数据表（4235米）.xls")
    assert a["phase"] == b["phase"] == "ACTUAL"
    assert a["business_revision"] == b["business_revision"] == ""
    assert a["series_name"] == b["series_name"] == "实钻测斜"


def test_labeled_chinese_identity_does_not_depend_on_prefix_allowlist():
    text = """长庆油田分公司 宁榆天然气评价项目组\n青石峁 地区 李20-24 井\n（李20-24井组，共2口，该井为第2口）\n钻井单位：甘肃鑫恒泰石油工程服务有限公司\n工程师：巢发邦\n2、井    型        定向井\n3、井    别        开发井\n构造位置  鄂尔多斯盆地天环坳陷\n井口坐标：横（Y） 18676004.94\n          纵（X） 4164039.31\n井底坐标：横（Y） 18676341.56\n          纵（X） 4164475.81\n地面海拔 1470.50 m\n转盘面海拔（补心高） 1478.50 m\n设计井深 3987.00 m\n完井井深 4029.00 m\n磁偏角 -4.10\n地理位置 宁夏回族自治区吴忠市盐池县冯记沟乡丁记掌村\n完钻层位 拉什仲组"""
    d = describe_document("李20-24井钻井井史.doc", text)
    assert d["well"] == "李20-24"
    assert d["block"] == "青石峁地区"
    assert d["well_group"] == "李20-24"
    assert d["project_group"] == "宁榆天然气评价项目组"
    assert d["wellhead_east"] == 18676004.94 and d["wellhead_north"] == 4164039.31
    assert d["well_bottom_east"] == 18676341.56 and d["well_bottom_north"] == 4164475.81
    assert d["ground_elevation_m"] == 1470.5 and d["kelly_bushing_elevation_m"] == 1478.5
    assert d["operator_name"] and d["engineer"] == "巢发邦"
    assert d["well_type"] == "定向井" and d["well_category"] == "开发井"
    assert d["magnetic_declination"] == -4.1 and d["formation"] == "拉什仲组"


def test_chinese_trajectory_headers_cover_source_table_terms():
    rows = [
        ["序号", "测深", "井斜", "方位", "垂深", "投影\n位移", "南北", "东西", "闭合距", "闭合\n方位", "狗腿度", "真方位", "总方位", "E坐标", "N坐标"],
        ["1", "100", "2", "30", "99", "8", "6", "5", "7.8", "40", "0.6", "29", "28", "5", "6"],
    ]
    tables = extract_tables(rows, "legacy:table:test")
    assert len(tables) == 1
    mapping = tables[0].mapping
    assert {"md", "inclination", "azimuth", "tvd", "horizontal_length", "offset_north", "offset_east", "closure_distance", "closure_azimuth", "dogleg", "true_azimuth", "total_azimuth", "east", "north"} <= set(mapping)
    assert not {"easting", "northing"} & set(mapping)


def test_cover_group_and_depth_labels_do_not_become_numeric_site_or_design_depth():
    text = """青石峁 地区李20-24井
（李20-24井组，共2口，该井为第2口）
实际井底井深：4029.00
设计井深：3987.00
工程师：巢发邦 井史填写人：巢发邦
井型：定向井 井别：开发井"""
    d = describe_document("李20-24井钻井工程井史.docx", text)
    assert d["well"] == "李20-24"
    assert d["well_group"] == "李20-24"
    assert d["well_group"] == "李20-24"
    assert d["actual_depth_m"] == 4029.0
    assert d["design_depth_m"] == 3987.0
    assert d["engineer"] == "巢发邦"


def test_inline_change_design_labels_are_normalized_and_kept():
    text = """构 造：鄂尔多斯盆地
井 别：开发评价井 井 型：水平井
风险级别：二 级 风 险 井
设计变更原因
因地层变化提前完钻。
设计依据
变更依据
项目组提供的提前完钻申请。"""
    d = describe_document("米41-37YH3井钻井工程变更设计.pdf", text)
    assert d["well"] == "米41-37YH3"
    assert d["well_type"] == "定向井" and d["well_category"] == "开发评价井"
    assert d["risk_level"] == "二级风险井"
    assert d["change_reason"] == "因地层变化提前完钻"
    assert d["design_basis"] == "项目组提供的提前完钻申请"
