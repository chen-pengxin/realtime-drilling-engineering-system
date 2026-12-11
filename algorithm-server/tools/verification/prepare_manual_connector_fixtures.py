"""Prepare synthetic inputs for human-operated connector acceptance.

No tests or services run, and no business database/API is contacted.
"""
from datetime import datetime
from pathlib import Path
import csv
import json
import sys
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'algorithm-server'))
from app.adapters.standard_exchange import export_data
from app.adapters.wits_ascii import encode as ascii_encode
from app.adapters.wits_lis import encode as lis_encode
from app.shared.trajectory.min_curvature import compute_minimum_curvature
from openpyxl import Workbook


def prepare(output):
    output=Path(output).resolve()
    if not output.is_relative_to((ROOT/'.local-runtime').resolve()):
        raise ValueError('Inputs must stay inside this project .local-runtime')
    output.mkdir(parents=True,exist_ok=False)
    rows=[{'md':md,'inclination':inc,'azimuth':azi} for md,inc,azi in [(0,0,0),(100,1,10),(110,2,12),(120,3,15)]]
    frames=output/'wits0';frames.mkdir()
    for row in rows[1:]+[{'md':130,'inclination':3.5,'azimuth':16.5},
                         {'md':140,'inclination':4,'azimuth':18}]:
        (frames/f'md-{row["md"]}.txt').write_bytes(ascii_encode([row],{}))
    quality=[rows[1],rows[2],rows[2],{'md':105,'inclination':1.5,'azimuth':11},
             {'md':120,'inclination':3},{'md':130,'inclination':181,'azimuth':15},
             {'md':140,'inclination':4,'azimuth':18}]
    (output/'quality.json').write_text(json.dumps(quality,ensure_ascii=False,indent=2))
    (frames/'quality.txt').write_text(''.join(
        '&&\n'+f'0708{row["md"]}\n'+f'0713{row["inclination"]}\n'+
        (f'0715{row["azimuth"]}\n' if 'azimuth' in row else '')+'!!\n' for row in quality),encoding='ascii')
    profiles={'baseline':rows[:1],'stage-1':rows[:2],'stage-2':rows[:3],'stage-3':rows,
              'quality':quality}
    manifest={'project':ROOT.name,'business_records_created':0,'profiles':{}}
    for name,points in profiles.items():
        folder=output/name;folder.mkdir()
        with (folder/'survey.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=['md','inclination','azimuth']);writer.writeheader();writer.writerows(points)
        book=Workbook();sheet=book.active;sheet.title='survey';sheet.append(['md','inclination','azimuth'])
        for row in points:sheet.append([row.get(key) for key in ('md','inclination','azimuth')])
        book.save(folder/'survey.xlsx');book.close()
        if name!='quality':
            calculated=compute_minimum_curvature(points)
            metadata={'well_uid':'acceptance-well','wellbore_uid':'acceptance-bore','trajectory_uid':'acceptance-track',
                      'trajectory_uuid':'00000000-0000-4000-8000-000000000001',
                      'north_reference':'grid north','wellhead_north':0,'wellhead_east':0}
            for fmt in ('witsml141','witsml20'):
                raw,_suffix,_mime=export_data(calculated,fmt,metadata=metadata)
                (folder/f'{fmt}.xml').write_bytes(raw)
            (folder/'survey.lis').write_bytes(lis_encode(points,{'wellIdentifier':'ACCEPTANCE','northReference':'GRID_NORTH'}))
        manifest['profiles'][name]={'rows':points,'expected_use':'source input; import baseline only as baseline'}
    # Only this directory is changed during the live HTTP polling exercise.
    live=output/'live';live.mkdir()
    import shutil
    for path in (output/'stage-1').iterdir():shutil.copyfile(path,live/path.name)
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    return output


if __name__=='__main__':
    directory=ROOT/'.local-runtime/manual-connector-acceptance'/datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
    print(prepare(directory))
    print('Only synthetic files prepared. No connector enabled, no business data written.')
