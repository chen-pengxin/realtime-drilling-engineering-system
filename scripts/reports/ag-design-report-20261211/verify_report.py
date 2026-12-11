"""保存后回读每个模板单元格、三项约束汇总及逐井正式求解证据。"""
from pathlib import Path
from collections import Counter
from zipfile import ZipFile
import json,hashlib,math
import openpyxl
from lxml import etree as ET

ROOT=Path(__file__).resolve().parents[3]/'outputs/ag-design-report-20261211'

def main():
    d=json.loads((ROOT/'报告输入.json').read_text());path=Path(d['output']);template=Path(d['template'])
    assert hashlib.sha256(template.read_bytes()).hexdigest()==d['template_sha256']
    w=openpyxl.load_workbook(path,data_only=False);cached=openpyxl.load_workbook(path,data_only=True);s=w['Sheet1'];c=cached['Sheet1']
    t=openpyxl.load_workbook(template,read_only=True);assert w.sheetnames==t.sheetnames==['Sheet1']
    assert [s.cell(1,i).value for i in range(1,28)]==d['headers']==[t.active.cell(1,i).value for i in range(1,28)];t.close()
    assert len(d['rows'])==457 and len({r[2] for r in d['rows']})==457
    assert Counter(r[4] for r in d['rows'])=={'已钻井':400,'正钻井':52,'设计井':5}
    for index,row in enumerate(d['rows'],2):
        for column,expected in enumerate(row,1):
            actual=s.cell(index,column).value
            if isinstance(expected,(int,float)):assert isinstance(actual,(int,float)) and math.isclose(actual,expected,rel_tol=1e-13,abs_tol=1e-9),(index,column,actual,expected)
            else:assert actual==expected,(index,column,actual,expected)
    assert s.freeze_panes=='E2'
    assert all(s.cell(r,24).value is None for r in range(1,s.max_row+1))
    assert all(cell.data_type!='e' for sheet in (s,c) for row in sheet for cell in row)
    for l in 'ABCDE':
        rows=[r for r in d['rows'] if r[0]=='模拟区块'+l]
        assert len(rows)==60 and Counter(r[4] for r in rows)=={'已钻井':50,'正钻井':10}
        assert Counter(r[17] for r in rows if r[4]=='正钻井')==dict.fromkeys(('增斜','降斜','扭方位','稳斜微调','绕障'),2)
    assert all(r[24]!='不适用' and isinstance(r[25],float) for r in d['rows'] if r[4]=='正钻井')
    assert all(p['source_input_current'] for p in d['solves']) and len(d['solves'])==52
    assert all('历史' not in str(v) for r in d['rows'] for v in r)
    summary=[]
    for i,maximum in enumerate(d['constraint_maxima']):
        row=len(d['rows'])+4+i
        assert c.cell(row,8).value=='全部满足' and c.cell(row,12).value==0
        assert math.isclose(c.cell(row,10).value,maximum,rel_tol=1e-12,abs_tol=1e-9)
        summary.append(dict(row=row,label=c.cell(row,1).value,maximum=maximum,result=c.cell(row,8).value))
    with ZipFile(path) as z:
        ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        calc=ET.fromstring(z.read('xl/workbook.xml')).find('s:calcPr',ns)
        assert calc.get('calcMode')=='autoNoTable' and calc.get('iterate') in ('1','true')
    result=dict(passed=True,wells=457,current_drilling_wells=52,verified_detail_cells=457*27,template_headers_equal=True,
        template_sha256_unchanged=True,blank_X_preserved=True,all_current_drilling_submitted=True,all_solver_inputs_current=True,
        accepted_solver_runs=sum(p['status'] not in ('UNKNOWN','TRANSPORT_ERROR') for p in d['solves']),
        rejected_or_failed_calls=sum(p['verdict']=='调用失败，未判定' for p in d['solves']),
        states=d['counts'],solve_verdicts=d['solve_verdicts'],constraint_summary=summary,output_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    (ROOT/'报告核验结果.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
