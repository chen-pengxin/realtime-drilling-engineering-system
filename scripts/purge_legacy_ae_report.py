"""从旧混合报告快照物理移除A–E业务行，逐值保留F/G来源和数据。"""
from pathlib import Path
from collections import Counter
import json,hashlib,re
ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/'scripts/reports/ag-design-report-20261210'
def read(name):return json.loads((FOLDER/name).read_text())
def save(name,value):(FOLDER/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def fingerprint(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def main():
    data=read('报告输入.json');before=data['rows'];kept=[r for r in before if r[0] in ('模拟区块F','模拟区块G')];assert len(kept)==157
    fg_digest=fingerprint(kept);data.update(rows=kept,groups=[1,1],notes=[],sample_row_indices=[],output='outputs/ag-design-report-20261210/F-G数据集设计情况.xlsx');save('报告输入.json',data)
    sources=read('来源文件清单.json');old_files=sources['office_files'];sources['office_files']=[r for r in old_files if not re.search(r'模拟区块[A-E](?:/|-)',r['file'])];save('来源文件清单.json',sources)
    scenarios=read('场景复核依据.json');kept_scenarios={k:v for k,v in scenarios.items() if not re.match(r'模拟区块[A-E]-',k)};save('场景复核依据.json',kept_scenarios)
    baseline=dict(wells=len(kept),blocks=dict(Counter(r[0] for r in kept)),states=dict(Counter(r[4] for r in kept)),horizontal=sum(r[8].startswith('水平井') for r in kept),
        angle_outliers=sum(r[8].startswith('范围外') for r in kept),actual_points=sum(r[18] for r in kept if isinstance(r[18],int)),surveys_over_2000=sum(isinstance(r[18],int) and r[18]>2000 for r in kept),neighbor_count_sum=sum(r[13] for r in kept));save('统计校验基准.json',baseline)
    save('报告核验结果.json',dict(scope='原F/G来源快照保留，旧A–E报告记录已物理移除',fg_rows=157,fg_rows_sha256=fg_digest,current_report='outputs/ag-design-report-20261211/A-G数据集设计情况.xlsx'))
    assert fingerprint(read('报告输入.json')['rows'])==fg_digest
    report=dict(removed_old_ae_rows=len(before)-len(kept),preserved_fg_rows=157,preserved_fg_rows_sha256=fg_digest,removed_old_ae_source_records=len(old_files)-len(sources['office_files']),
        removed_old_ae_scenario_records=len(scenarios)-len(kept_scenarios),preserved_fg_report='outputs/ag-design-report-20261210/F-G数据集设计情况.xlsx')
    dest=ROOT/'docs/verification/ae-legacy-report-records-purge-20261211.json';dest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
