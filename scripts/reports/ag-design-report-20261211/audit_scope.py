"""只读核对系统保留井数据、F/G交付件和A–E物理清理范围。"""
from pathlib import Path
import sys,json,hashlib,subprocess
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts'))
from purge_simulated_datasets import connect

def main():
    mode=sys.argv[1];db,_,_=connect();output=ROOT/'outputs/ag-design-report-20261211';output.mkdir(parents=True,exist_ok=True)
    result={};cur=db.cursor()
    cur.execute('SELECT b.block_name,COUNT(DISTINCT w.well_id) wells FROM drilling_block b LEFT JOIN drilling_well_group g USING(block_id) LEFT JOIN drilling_well w USING(well_group_id) GROUP BY b.block_id,b.block_name ORDER BY b.block_id')
    result['database_blocks']=cur.fetchall()
    assert not any(r['block_name'] in ['模拟区块'+l for l in 'ABCDE'] for r in result['database_blocks'])
    assert {r['block_name']:r['wells'] for r in result['database_blocks'] if r['block_name'] in ('模拟区块F','模拟区块G')}=={'模拟区块F':56,'模拟区块G':101}
    snapshots={}
    for table,key in [('drilling_well','well_id'),('drilling_wellbore','wellbore_id'),('drilling_trajectory_version','survey_version_id'),('drilling_trajectory_station','station_id')]:
        cur.execute('SELECT * FROM '+table+' ORDER BY '+key);digest=hashlib.sha256();count=0
        while True:
            batch=cur.fetchmany(1000)
            if not batch:break
            for row in batch:digest.update(json.dumps(row,sort_keys=True,default=str).encode());digest.update(b'\n');count+=1
        snapshots[table]=dict(count=count,sha256=digest.hexdigest())
    result['database_snapshot']=snapshots;cur.close();db.close()
    dataset=ROOT.parent/'构造模拟数据集';manifest=json.loads((output/'FG当前来源清单.json').read_text())
    for record in manifest['files']:assert hashlib.sha256((dataset/record['path']).read_bytes()).hexdigest()==record['sha256'],record['path']
    result['fg_office_files_unchanged']=len(manifest['files'])
    original=json.loads((dataset/'代码/区块AE重构/替换前清单.json').read_text())['preserved_fg']
    for record in original:assert hashlib.sha256((dataset/record['path']).read_bytes()).hexdigest()==record['sha256'],record['path']
    result['fg_files_unchanged']=len(original)
    for letter in 'ABCDE':
        assert not (dataset/'数据'/('模拟区块'+letter)).exists()
        folder=dataset/'模拟数据集'/('模拟区块'+letter)
        assert len(list(folder.glob('*/*/设计文档.docx')))==60 and len(list(folder.glob('*/*/实钻轨迹.xlsx')))==60
    result['new_ae_files']=600;result['old_ae_directories_absent']=True
    if mode=='after':
        before=json.loads((output/'范围核对_before.json').read_text())
        assert result['database_snapshot']==before['database_snapshot'],'系统保留井数据发生变化'
        result['database_unchanged_from_before']=True
    (output/('范围核对_'+mode+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
