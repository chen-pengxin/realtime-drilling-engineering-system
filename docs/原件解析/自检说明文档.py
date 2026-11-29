"""核对报告完整性、原件指纹及与保存解析输出的一致性；不测试生产写入。"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from 核查工具 import ROOT, DOCS, EVIDENCE, dump
from 生成详细核查说明 import GROUPS, data_table


def main():
    records=json.loads((EVIDENCE/'输入清单.json').read_text())
    checks=[];errors=[];links=set();business_count=0;field_count=0
    def check(file,name,success):
        checks.append({'文件':file,'检查':name,'通过':bool(success)})
        if not success:errors.append(file+'：'+name)

    catalog=(ROOT/'ruoyi-vue3/src/views/drilling/basic/CatalogPage.vue').read_text()
    appendix=(ROOT/'ruoyi-vue3/src/utils/appendixTables.js').read_text()
    def function_keys(start,end):
        return re.findall(r"\{key:'([^']+)'",catalog.split(start,1)[1].split(end,1)[0])
    catalog_keys=function_keys('function catalogDisplayFields(node)','function wellDisplayFields(node)')
    well_keys=function_keys('function wellDisplayFields(node)','const hiddenSourceRoots=')
    basic_keys=re.findall(r"c\('([^']+)'",appendix.split('export const basicColumns=',1)[1].split('export const targetColumns=',1)[0])
    expected_fields={'BLOCK':catalog_keys,'FIELD':catalog_keys,'WELL':well_keys,
                     'WELLBORE':['name','code','engineering_status','status',*basic_keys]}
    empty_entity_count=0
    for item in records:
        n=item['number'];name=item['report'];folder=EVIDENCE/f'{n:02d}'
        text=(DOCS/name).read_text()
        result=json.loads((folder/'当前解析器完整输出.json').read_text())
        raw=json.loads((folder/'未清洗原文结构.json').read_text())
        run=json.loads((folder/'本次运行.json').read_text())
        audit=json.loads((folder/'基本信息层级版本核查.json').read_text())
        if not result['metadata'].get('entity_basic',{}).get('values'):empty_entity_count+=1
        check(name,'主章节1至10齐全',all(re.search(rf'^## {i} ',text,re.M) for i in range(1,11)))
        check(name,'基本信息层级版本独立小节齐全',all(re.search(rf'^### {part} ',text,re.M) for part in ('2.3','2.4','2.5','2.6','2.7','3.2','3.3')))
        check(name,'四级基本信息独立列出',all('#### '+scope+'基本信息' in text for scope in ('区块','井场','井','井眼')))
        check(name,'四级页面字段与实际前端清单一致',all(
            [v['字段'] for v in audit['basic_fields'] if v['scope']==scope]==keys for scope,keys in expected_fields.items()))
        check(name,'四级身份与解析输出逐值一致',audit['hierarchy'][0]['实际解析对象']=={'block':result['engineering'].get('block'),'block_code':result['engineering'].get('block_code')}
              and audit['hierarchy'][1]['实际解析对象']=={k:result['engineering'].get(k) for k in ('field','site','well_group')}
              and all(audit['hierarchy'][i]['实际解析对象']=={key:result['engineering'].get(key)} for i,key in ((2,'well'),(3,'wellbore'))))
        source_revision=next(r[1] for r in audit['file_version']['rows'] if r[0]=='源业务修订号')
        check(name,'源修订号未替换为系统版次',source_revision==result['engineering'].get('business_revision') and '本次没有数据库版次值' in text)
        check(name,'同SHA关系按真实指纹确定',audit['file_version']['same_sha_files']==[
            other['number'] for other in records if other['number']!=n
            and json.loads((EVIDENCE/f"{other['number']:02d}"/'本次运行.json').read_text())['sha256']==run['sha256']])
        check(name,'八个文件管理字段齐全',all('| '+label+' |' in text for label in ('文件名称','工程层级','文件用途','文件版次','文件修订原因','文件状态','文件格式','操作')))
        check(name,'没有乱码替换字符','\ufffd' not in text)
        check(name,'原文每块均在清单',all('| '+b['locator']+' |' in text for b in raw['blocks']))
        check(name,'原件SHA与保存证据一致',hashlib.sha256(Path(item['source']).read_bytes()).hexdigest()==run['sha256']==run['source_sha256_after'])
        check(name,'明确离线核查未写库','没有连接数据库' in text and '没有上传' in text and '没有确认发布' in text)
        table_section=text.split('## 4 ',1)[1].split('## 5 ',1)[0]
        for key in GROUPS:
            rows=result['metadata']['engineering_tables'].get(key,[])
            expected='\n'.join(data_table(rows)).strip()
            check(name,key+'原有全量记录保留',expected in table_section)
            business_count+=len(rows)
        previous=subprocess.run(['git','show','HEAD:docs/原件解析/'+name],cwd=ROOT,capture_output=True,text=True,check=True).stdout
        check(name,'此前业务表清洗及逐项缺口正文完整保留',previous.split('## 4 ',1)[1].split('## 9 ',1)[0]==text.split('## 4 ',1)[1].split('## 9 ',1)[0])
        # HTML、Markdown图片/链接都用绝对本地路径；片段去除后检查目标存在。
        for match in re.finditer(r'\]\((?:<([^>]+)>|([^\s)]+))\)',text):
            target=unquote(match.group(1) or match.group(2))
            if target.startswith('/'):
                links.add(target)
        field_count+=len(audit['basic_fields'])
    for index in ('README.md','米41-37YH3解析说明索引.md'):
        for match in re.finditer(r'\]\(<([^>]+)>\)',(DOCS/index).read_text()):
            target=unquote(match.group(1))
            if target.startswith('/'):links.add(target)
    check('全部报告','全部本地链接有效',all(Path(target).exists() for target in links))
    for path,expected in json.loads((EVIDENCE/'核查所依据代码指纹.json').read_text()).items():
        check(path,'核查应用代码指纹一致',hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==expected)
    diff=subprocess.run(['git','diff','--name-only','-z','HEAD'],cwd=ROOT,capture_output=True,check=True).stdout.decode().split('\0')
    untracked=subprocess.run(['git','ls-files','--others','--exclude-standard','-z'],cwd=ROOT,capture_output=True,check=True).stdout.decode().split('\0')
    check('工作区','全部变更限定docs/原件解析',all(not p or p.startswith('docs/原件解析/') for p in diff+untracked))
    totals={'结论':'未通过' if errors else '通过','核查时间':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
            '报告份数':len(records),'业务表全量记录行数':business_count,'四级页面字段逐文件核对数':field_count,
            '无实体基础候选的原件数':empty_entity_count,'核对链接数':len(links),'检查项数':len(checks),
            '应用实现改动':'无；只更新docs/原件解析内的说明、核查脚本与派生证据',
            '错误':errors,'说明':'复用逐文件实测输出，新增四级基本信息/层级/版本静态核对。自检仅证明文档与证据一致，不证明应用缺口已修复，也未执行上传、数据库写入、确认发布、恢复或浏览器操作。',
            '检查明细':checks}
    dump(EVIDENCE/'说明文档自检结果.json',totals)
    print(json.dumps({k:v for k,v in totals.items() if k!='检查明细'},ensure_ascii=False,indent=2))
    if errors:raise SystemExit(1)


if __name__=='__main__':
    main()
