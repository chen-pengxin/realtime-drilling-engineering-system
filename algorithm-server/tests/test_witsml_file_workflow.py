"""The existing file importer/exporter must match connector WITSML semantics."""
import csv
from copy import deepcopy
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from app.adapters.source_documents import inspect_document,export_source_document
from app.adapters.standard_exchange import export_data,validate_xml
from app.adapters.witsml_pds import inspect_witsml,_number
from app.shared.trajectory.min_curvature import SurveyStation,compute_minimum_curvature


def fixture():
    rows=list(csv.DictReader((Path(__file__).parent/'fixtures/volve_15_9_f_1_a.csv').open()))
    return [SurveyStation(**{k:float(v) for k,v in row.items()}) for row in rows]


META={'well_name':'15/9-F-1','wellbore_name':'15/9-F-1 A','crs':'EPSG:23031',
      'north_reference':'grid north','wellhead_north':6478566.687,'wellhead_east':435046.488}


@pytest.mark.parametrize('format',['witsml141','witsml20'])
def test_volve_file_import_keeps_absolute_locations_and_declared_grid(tmp_path,format):
    stations=fixture();raw=export_data(stations,format,metadata=META)[0]
    path=tmp_path/'15_9-F-1 A.xml';path.write_bytes(raw)
    parsed=inspect_document(path)
    assert parsed['status']=='PARSED',parsed['diagnostics']
    table=parsed['trajectories'][0];ref=table['reference']
    assert ref['north_reference']=='GRID_NORTH' and ref['crs']=='EPSG:23031'
    assert ref['wellbore_name']=='15/9-F-1 A'
    assert ref['coordinates_are_offsets'] is False
    assert ref['wellhead_north']==pytest.approx(META['wellhead_north'])
    assert ref['origin_md']==145.9 and ref['length_unit']=='m' and ref['angle_unit']=='deg'
    np.testing.assert_allclose([[r[k] for k in ('md','inclination','azimuth','north','east','tvd')] for r in table['rows']],
                               [[getattr(s,k) for k in ('md','inclination','azimuth','north','east','tvd')] for s in stations],atol=1e-9)


def test_each_xml_measure_is_normalized_independently(tmp_path):
    samples=fixture()[-3:]
    raw=export_data(samples,'witsml141',metadata=META)[0];root=ET.fromstring(raw)
    for station in [e for e in root.iter() if e.tag.endswith('trajectoryStation')]:
        for node in station:
            name=node.tag.rsplit('}',1)[-1]
            if name=='md':node.text=str(float(node.text)/.3048);node.set('uom','ft')
            if name=='incl':node.text=str(math.radians(float(node.text)));node.set('uom','rad')
    path=tmp_path/'mixed.xml';path.write_bytes(ET.tostring(root))
    result=inspect_document(path);assert result['status']=='PARSED',result['diagnostics']
    table=result['trajectories'][0]
    assert table['reference']['length_unit']=='m' and table['reference']['angle_unit']=='deg'
    for actual,expected in zip(table['rows'],samples):
        for key in ('md','inclination','azimuth','north','east','tvd'):assert actual[key]==pytest.approx(getattr(expected,key))


@pytest.mark.parametrize('format',['witsml141','witsml20'])
def test_original_format_rewrites_coordinates_as_well_as_attitude(tmp_path,format):
    original=fixture()[:3];raw=export_data(original,format,metadata=META)[0]
    path=tmp_path/'source.xml';path.write_bytes(raw);table=inspect_document(path)['trajectories'][0]
    selected=[s.to_dict() for s in compute_minimum_curvature([(145.9,1,20),(160.,2,30),(190.,3,40),(220.,4,50)],
        origin=(META['wellhead_north']+1,META['wellhead_east']+2,145.8))]
    out,_,_=export_source_document(raw,path.name,selected,table)
    assert validate_xml(out,'read')['valid']
    restored=inspect_witsml(out)['trajectories'][0]
    assert len(restored['stations'])==4
    for a,b in zip(restored['stations'],selected):
        for key in ('md','inclination','azimuth','north','east','tvd'):assert a[key]==pytest.approx(b[key],abs=1e-8)
    assert restored['reference']['wellhead_north']==pytest.approx(META['wellhead_north'])


def test_file_import_rejects_invalid_namespace_and_entities(tmp_path):
    raw=export_data(fixture()[:2],'witsml141',metadata=META)[0]
    for i,content in enumerate([raw.replace(b'http://www.witsml.org/schemas/1series',b'urn:untrusted'),
        b'<!DOCTYPE t [<!ENTITY x "1">]>'+raw]):
        path=tmp_path/f'invalid{i}.xml';path.write_bytes(content)
        result=inspect_document(path)
        assert not result['trajectories']
        assert result['status']=='REVIEW_REQUIRED' and result['document']['status']=='FAILED'


def test_multiple_trajectory_objects_remain_separate_during_import_and_export(tmp_path):
    raw=export_data(fixture()[:2],'witsml141',metadata=META)[0];root=ET.fromstring(raw)
    second=deepcopy(list(root)[0]);second.set('uid','second-trajectory');second.set('uidWellbore','second-bore')
    for child in second:
        if child.tag.endswith('nameWellbore'):child.text='另一井眼'
    root.append(second);raw=ET.tostring(root)
    path=tmp_path/'multi.xml';path.write_bytes(raw);parsed=inspect_document(path)
    assert len(parsed['trajectories'])==2
    assert parsed['trajectories'][1]['reference']['wellbore_name']=='另一井眼'
    selected=[s.to_dict() for s in fixture()[:1]]
    out,_,_=export_source_document(raw,path.name,selected,parsed['trajectories'][0])
    restored=ET.fromstring(out)
    assert ET.tostring(list(restored)[1])==ET.tostring(second)
    assert [len(t['stations']) for t in inspect_witsml(out)['trajectories']]==[1,2]


def test_us_survey_foot_is_not_the_international_foot():
    node=ET.fromstring('<md uom="ftUS">1000000</md>')
    assert _number(node)==pytest.approx(1000000*1200/3937)


def test_nonfinite_xml_measure_becomes_parse_diagnostic_instead_of_invalid_json(tmp_path):
    raw=export_data(fixture()[:2],'witsml141',metadata=META)[0]
    root=ET.fromstring(raw)
    next(n for n in root.iter() if n.tag.endswith('incl')).text='NaN'
    path=tmp_path/'invalid-measure.xml';path.write_bytes(ET.tostring(root))
    result=inspect_document(path)
    assert result['document']['status']=='FAILED' and not result['trajectories']
    assert '有限数' in result['diagnostics'][0]['message']
