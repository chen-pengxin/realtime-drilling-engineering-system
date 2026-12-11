"""回读报告，对照已整理的逐井快照、原模板与独立统计基准。"""
from pathlib import Path
from collections import Counter
from zipfile import ZipFile
import hashlib
import json
import math
from openpyxl import load_workbook
from lxml import etree as ET

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[2]
NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def run():
    payload=json.loads((ROOT/'报告输入.json').read_text())
    file=PROJECT/payload['output']
    assert file.resolve().is_relative_to(PROJECT.resolve())
    sources=json.loads((ROOT/'来源文件清单.json').read_text())
    template=Path(sources['template'])
    assert hashlib.sha256(template.read_bytes()).hexdigest()==sources['template_sha256']
    # 来源清单用于追溯整理阶段的数据版本；本次不访问项目外数据仓库。
    baseline=json.loads((ROOT/'统计校验基准.json').read_text())
    rows=payload['rows']
    actual_counts=dict(wells=len(rows),blocks=dict(Counter(r[0] for r in rows)),
                       states=dict(Counter(r[4] for r in rows)),
                       horizontal=sum(r[8].startswith('水平井') for r in rows),
                       angle_outliers=sum(r[8].startswith('范围外') for r in rows),
                       actual_points=sum(r[18] for r in rows if isinstance(r[18],int)),
                       surveys_over_2000=sum(isinstance(r[18],int) and r[18]>2000 for r in rows),
                       neighbor_count_sum=sum(r[13] for r in rows))
    assert actual_counts==baseline,(actual_counts,baseline)
    wb=load_workbook(file,data_only=False)
    cached=load_workbook(file,data_only=True)
    assert wb.sheetnames==['Sheet1']
    sheet=wb['Sheet1'];values=cached['Sheet1']
    original=load_workbook(template,data_only=False).active
    assert [c.value for c in sheet[1]][:19]==[c.value for c in original[1]]
    for index,row in enumerate(payload['rows'],2):
        saved=[sheet.cell(index,col+1).value for col in range(22)]
        for col,(a,b) in enumerate(zip(saved,row),1):
            if isinstance(b,(int,float)):
                assert isinstance(a,(int,float)) and math.isclose(a,b,rel_tol=1e-14,abs_tol=1e-9),(index,col,a,b)
            else:assert a==b,(index,col,a,b)
    assert len({row[2] for row in payload['rows']})==431
    assert sheet.freeze_panes=='E2',sheet.freeze_panes
    table=next(iter(sheet.tables.values()))
    assert table.ref=='A1:V432'
    assert len(table.tableColumns)==22
    for row in sheet:
        for c in row:
            assert c.data_type!='e',(c.coordinate,c.value)
    for row in values:
        for c in row:assert c.data_type!='e',(c.coordinate,c.value)
    last=len(payload['rows'])+1
    begin=last+3
    total=begin+9
    for i in range(7):
        block='模拟区块'+'ABCDEFG'[i]
        actual=[r for r in payload['rows'] if r[0]==block]
        expected=[len(actual),payload['groups'][i],sum(r[4]=='已钻井' for r in actual),
                  sum(r[4]=='正钻井' for r in actual),sum(r[4]=='设计井' for r in actual),
                  sum(r[8].startswith('水平井') for r in actual),sum(r[8].startswith('范围外') for r in actual),
                  sum(isinstance(r[18],int) and r[18]>2000 for r in actual)]
        saved=[values.cell(begin+2+i,c).value for c in range(2,10)]
        assert saved==expected,(block,saved,expected)
    constraint_results=[]
    for i,col in enumerate((19,20,21)):
        r=total+3+i
        data=[row[col] for row in payload['rows']]
        assert all(isinstance(v,(int,float)) and math.isfinite(v) and v>=0 for v in data)
        failed=sum(v>6.000001 for v in data)
        assert sheet.cell(r,5).data_type=='f' and 'COUNT(' in sheet.cell(r,5).value
        assert values.cell(r,5).value==('全部符合' if failed==0 else '存在不符合')
        assert values.cell(r,9).value==failed
        assert math.isclose(values.cell(r,7).value,max(data),abs_tol=1e-9)
        constraint_results.append(dict(column='TUV'[i],maximum_deg30m=max(data),failed_wells=failed))
    with ZipFile(file) as z:
        book=ET.fromstring(z.read('xl/workbook.xml'))
        calc=book.find('s:calcPr',NS)
        assert calc.get('calcMode')=='autoNoTable' and calc.get('iterate') in ('1','true')
    result=dict(passed=True,wells=431,fields=22,original_template_fields_preserved=19,
                design_constraints=constraint_results,source_manifest_records=len(sources['office_files']),
                external_dataset_rechecked=False,input_snapshot_matches_independent_baseline=True,
                original_template_sha256_unchanged=True,formula_cached_summary_matches_source=True,
                worksheet_count=1,filter_range=table.ref,freeze_panes=sheet.freeze_panes,
                output_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    (ROOT/'报告核验结果.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':run()
