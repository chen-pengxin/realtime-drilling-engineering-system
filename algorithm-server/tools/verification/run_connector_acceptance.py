"""Repeatable local acceptance evidence. Does not create business records."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import fnmatch
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ALGORITHM_ROOT=Path(__file__).resolve().parents[2]
PROJECT_ROOT=ALGORITHM_ROOT.parent
sys.path.insert(0,str(ALGORITHM_ROOT))
from tools.verification.connector_acceptance_cases import NORMAL_ROWS,QUALITY_ROWS,horizontal_payload

PYTHON_TESTS=[
    'test_connector_acceptance_synthetic','test_sql_server_verification','test_connector_pull','test_connector_push',
    'test_connector_stream','test_connector_quality_metrics','test_connector_configuration',
    'test_connector_file_polling','test_witsml_store','test_witsml_etp',
    'test_witsml_rolling_cursor','test_witsml_pds_adapter','test_wits_lis_stream_recovery',
    'test_wits_lis','test_collision_report_outputs','test_planning_report_layout',
    'test_multibore_collision_identity','test_collision_policy',
]
JAVA_TESTS='Connector*Test,RealtimeConnectorPayloadTest,RealtimeQuarantineTest,RealtimeTimestampAlignmentTest,TaskCalculationSettingsTest'


def junit_cases(paths):
    cases=[]
    for path in sorted(paths):
        for case in ET.parse(path).getroot().iter('testcase'):
            outcome='PASS'
            for tag,status in (('skipped','SKIP'),('failure','FAIL'),('error','ERROR')):
                if case.find(tag) is not None:outcome=status
            cases.append({'suite':case.get('classname'),'name':case.get('name'),
                          'outcome':outcome,'seconds':float(case.get('time','0')),
                          'values':{p.get('name'):p.get('value') for p in case.findall('./properties/property')}})
    return cases


def run_group(name,command,cwd,log_path,xml_paths):
    print(f'正在执行 {name}；日志：{log_path.relative_to(PROJECT_ROOT)}',flush=True)
    with log_path.open('w') as log:
        process=subprocess.run(command,cwd=cwd,stdout=log,stderr=subprocess.STDOUT,check=False)
    cases=junit_cases(xml_paths())
    counts={key:sum(c['outcome']==key for c in cases) for key in ('PASS','FAIL','ERROR','SKIP')}
    return {'exit_code':process.returncode,'counts':counts,'cases':cases,
            'outcome':'FAIL' if process.returncode or not cases else ('PARTIAL' if counts['SKIP'] else 'PASS')}


def copy_java_reports(output,started):
    reports=output/'java-junit';reports.mkdir(exist_ok=True)
    for path in (PROJECT_ROOT/'ruoyi-java/ruoyi-admin/target/surefire-reports').glob('TEST-*.xml'):
        name=path.stem.rsplit('.',1)[-1]
        if path.stat().st_mtime>=started and any(fnmatch.fnmatchcase(name,pattern) for pattern in JAVA_TESTS.split(',')):
            shutil.copyfile(path,reports/path.name)
    return list(reports.glob('TEST-*.xml'))


def write_artifacts(output):
    data=output/'data';data.mkdir()
    (data/'normal.json').write_text(json.dumps(NORMAL_ROWS,ensure_ascii=False,indent=2))
    (data/'quality.json').write_text(json.dumps(QUALITY_ROWS,ensure_ascii=False,indent=2))
    with (data/'normal.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(NORMAL_ROWS[0]));writer.writeheader();writer.writerows(NORMAL_ROWS)
    from openpyxl import Workbook
    book=Workbook();sheet=book.active;sheet.title='survey';sheet.append(list(NORMAL_ROWS[0]))
    for row in NORMAL_ROWS:sheet.append(list(row.values()))
    book.save(data/'normal.xlsx')
    from app.domain.reports import _anticollision_snapshot,export_report
    from app.domain.planning_report import _collision_horizontal_figure
    for count in (7,55):
        payload=horizontal_payload(count)
        _collision_horizontal_figure(_anticollision_snapshot(payload),output/f'horizontal-{count}.png')
    for fmt in ('docx','pdf','xlsx'):
        path=export_report('独立验收井防碰状态报告',horizontal_payload(),fmt)
        try:shutil.copyfile(path,output/f'collision-7.{fmt}')
        finally:Path(path).unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--java',action='store_true',help='also run Maven controller/vault tests')
    parser.add_argument('--out',help='new output directory under this project .local-runtime')
    args=parser.parse_args()
    runtime=PROJECT_ROOT/'.local-runtime'
    timestamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
    output=Path(args.out).expanduser().resolve() if args.out else runtime/'connector-acceptance'/timestamp
    if not output.is_relative_to(runtime.resolve()):parser.error('--out must be within this project .local-runtime')
    output.mkdir(parents=True,exist_ok=False)
    groups={}
    # Pytest source DBs, stream inboxes and virtual-source files are destroyed
    # when this context closes; only evidence and synthetic input copies remain.
    with tempfile.TemporaryDirectory(prefix='_test-data-',dir=output) as temporary:
        groups['python']=run_group('Python 协议、数据质量及报告回归',
            [sys.executable,'-m','pytest',*[f'tests/{name}.py' for name in PYTHON_TESTS],'-q',
             '-o','junit_family=xunit1',f'--junitxml={output / "python-junit.xml"}',
             f'--basetemp={Path(temporary)/"pytest"}'],ALGORITHM_ROOT,output/'python.log',
            lambda:[output/'python-junit.xml'] if (output/'python-junit.xml').exists() else [])
    if args.java:
        started=time.time()
        groups['java']=run_group('Java 网关、凭据、日志及参数回归',
            ['mvn','-pl','ruoyi-admin','-am','test',f'-Dtest={JAVA_TESTS}',
             '-Dsurefire.failIfNoSpecifiedTests=false'],
            PROJECT_ROOT/'ruoyi-java',output/'java.log',lambda:copy_java_reports(output,started))
    else:groups['java']={'outcome':'NOT_RUN','reason':'Use --java; real MySQL session test also needs the three documented environment variables.'}
    try:
        write_artifacts(output)
        groups['artifacts']={'outcome':'PASS'}
    except Exception as error:
        # Avoid printing exception values which a future driver could populate
        # with a source credential. The error type is sufficient to locate it.
        groups['artifacts']={'outcome':'FAIL','error_type':type(error).__name__}
    summary={'project':PROJECT_ROOT.name,'time_zone':'Asia/Shanghai','groups':groups,
             'temporary_source_data_removed':not any(output.glob('_test-data-*')),
             'business_records_created':0,'all_connector_field_acceptance_complete':False,
             'not_verified':['现场 SQL Server','物理串口','现场 WITSML/ETP 对端',
                             '黑洞网络恢复时限','设备授时及无时间戳格式的 1 s 对齐',
                             '浏览器业务端到端；需按验收 MD 另行操作']}
    (output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    lines=['# 本地连接器验收结果','',f'项目：{PROJECT_ROOT.name}。时间：{timestamp}（Asia/Shanghai）。','',
           '| 范围 | 结果 | 通过 | 失败 | 错误 | 跳过 |','| --- | --- | ---: | ---: | ---: | ---: |']
    for name,group in groups.items():
        counts=group.get('counts',{});lines.append(f'| {name} | {group["outcome"]} | '+ ' | '.join(str(counts.get(k,'—')) for k in ('PASS','FAIL','ERROR','SKIP'))+' |')
    lines+=['','## 本次实际测量值','','| 测试 | 数值 |','| --- | --- |']
    for group in groups.values():
        for case in group.get('cases',[]):
            if case['values']:lines.append(f'| {case["name"]} | '+ '; '.join(f'{k}={v}' for k,v in case['values'].items())+' |')
    lines+=['','临时源数据库与收件箱已删除：'+str(summary['temporary_source_data_removed']),
            '业务新增记录：0。未连接现场来源，不能将本地回归通过视为全部连接器现场验收通过。',
            '打开 summary.json 查看逐条测试；打开 python.log/java.log 查看失败原因；SKIP、NOT_RUN 均不算通过。',
            'horizontal-7.png、horizontal-55.png 和 collision-7.docx/pdf/xlsx 为独立生成的视觉验收样例。']
    (output/'result.md').write_text('\n'.join(lines)+'\n')
    print('\n验收结果：'+str(output/'result.md'))
    for name,group in groups.items():print(name,group['outcome'],group.get('counts',{}))
    print('现场全部能力验收：未完成；请继续按 MD 执行现场和可见浏览器步骤。')
    return int(any(group['outcome']=='FAIL' for group in groups.values()))


if __name__=='__main__':raise SystemExit(main())
