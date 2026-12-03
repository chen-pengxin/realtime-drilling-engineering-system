"""Regenerate the frontend catalog from the two shared TSV definitions."""
from pathlib import Path
import csv
import json
ROOT=Path(__file__).resolve().parents[2]
SHARED=ROOT/'algorithm-server/app/shared'
with (SHARED/'engineering_units.tsv').open(encoding='utf-8',newline='') as source:
    rows=list(csv.reader(source,delimiter='\t'))[1:]
with (SHARED/'engineering_fields.tsv').open(encoding='utf-8',newline='') as source:
    fields=dict(list(csv.reader(source,delimiter='\t'))[1:])
target=ROOT/'ruoyi-vue3/src/utils/engineeringUnitCatalog.js'
target.write_text('// Generated from app/shared/engineering_{units,fields}.tsv. Keep conversion data identical across runtimes.\nexport const catalogRows='+json.dumps(rows,ensure_ascii=False)+'\nexport const fieldDimensions='+json.dumps(fields,ensure_ascii=False)+'\n',encoding='utf-8')
print(f'Updated {target.name}: {len(rows)} units, {len(fields)} fields')
