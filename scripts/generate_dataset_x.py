#!/usr/bin/env python3
"""Build the explicitly requested X pair using the existing dataset generator.

Uploads contain raw magnetic MD/INC/AZI only. Canonical coordinates are retained
in the separate verification JSON, never inserted into the raw survey files.
"""
from pathlib import Path
import sys,json,math,hashlib
sys.dont_write_bytecode=True
ROOT=Path(__file__).absolute().parents[1]
GENERATOR=ROOT.parent/'构造模拟数据集/代码/配置生成'
sys.path.insert(0,str(GENERATOR));sys.path.insert(0,str(ROOT/'algorithm-server'))
import numpy as np
from design import solve_design
from geometry import Point,Segment,segments_from_plan
from pyproj import Transformer,Proj
from app.adapters.welleng_reference import geomagnetic
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment

OUT=ROOT/'outputs/dataset-x-20261212';OUT.mkdir(parents=True,exist_ok=True)
UPLOADS=OUT/'导入文件';UPLOADS.mkdir(exist_ok=True)
CRS='EPSG:4546';projection=Proj(CRS);transform=Transformer.from_crs(4490,CRS,always_xy=True)
BLOCK='模拟区块X';GROUP=BLOCK+'-井组01'
manifest=[];records=[]

def independent_minimum_curvature(rows,origin):
    """Reference equations, independent of the system's trajectory reducer."""
    n,e,t=origin;result=[];previous=None
    for row in rows:
        inc,azi=map(math.radians,(row['inclination'],row['azimuth']))
        tangent=(math.sin(inc)*math.cos(azi),math.sin(inc)*math.sin(azi),math.cos(inc))
        if previous:
            last_md,last_tangent=previous
            beta=math.acos(max(-1.,min(1.,sum(a*b for a,b in zip(tangent,last_tangent)))))
            ratio=2*math.tan(beta/2)/beta if beta>1e-8 else 1.+beta*beta/12
            dn,de,dt=((row['md']-last_md)/2*(a+b)*ratio for a,b in zip(tangent,last_tangent))
            n+=dn;e+=de;t+=dt
        result.append({**row,'north':n,'east':e,'tvd':t})
        previous=(row['md'],tangent)
    return result

def write_book(path,meta,kind,rows):
    book=Workbook();basic=book.active;basic.title='基本信息';basic.append(['字段','内容'])
    for key,value in meta:basic.append([key,value])
    sheet=book.create_sheet('设计轨道节点数据' if kind=='DESIGN' else '实钻测斜数据')
    headers=['测深（m）','井斜角（°）','网格方位角（°）'] if kind=='DESIGN' else ['测深（m）','井斜角（°）','磁方位角（°）']
    sheet.append(headers)
    for row in rows:sheet.append([row[k] for k in ('md','inclination','azimuth')])
    for ws in book:
        ws.freeze_panes='A2'
        for cell in ws[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='1F4E78')
        for col in ('A','B','C'):ws.column_dimensions[col].width=30 if ws==basic else 24
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment=Alignment(vertical='center')
                if isinstance(cell.value,(int,float)):cell.number_format='0.0000000000'
    book.save(path)
    manifest.append(dict(path=str(path.relative_to(ROOT)),kind=kind,points=len(rows),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))

def main():
    for index,lat,lon,date,status in [(1,38.100000,109.700000,'2026-12-12','正钻井'),(2,38.100600,109.700800,'2026-08-12','已钻井')]:
        name=f'{GROUP}-{index:02d}';bore=name+'-井眼01'
        east,north=map(float,transform.transform(lon,lat));convergence=float(projection.get_factors(lon,lat).meridian_convergence)
        field=geomagnetic(dict(latitude=lat,longitude=lon,altitude=1250.,date=date))
        declination=round(field['declination_deg'],10);convergence=round(convergence,10)
        origin=[north,east,0.];azimuth=43. if index==1 else 43.35
        # Construct the target from the intended three engineering segments, then
        # call the generator's constrained design solver without relaxing limits.
        p=Point(0.,0.,azimuth,*origin);segments=[]
        for number,length,inc in [(1,300.,0.),(2,450.,45.),(3,1050.,45.)]:
            segment=Segment(number,p,length,inc,azimuth);segments.append(segment);p=segment.at(segment.end_md)
        target=dict(north=p.north,east=p.east,tvd=p.tvd,inclination=45.,azimuth=azimuth,subtype='大斜度井',shape=dict(type='圆形靶区',radius_m=40.))
        design,plan=solve_design(origin,target,segment_count=3,arc_attitudes=[[45.,azimuth]],fixed_lengths={'1':300.,'2':450.,'3':1050.},step=1.)
        model_segments=segments_from_plan(plan)
        def at(md):return next(s for s in model_segments if s.start.md-1e-8<=md<=s.end_md+1e-8).at(md)
        mds=[float(v) for v in np.arange(0,600.1,25.)]+[round(600+9.6*k,6) for k in range(1,126)]
        grid=[]
        for md in mds:
            p=at(md);inc=p.inclination+(0.12*math.sin((md-300)/170) if md>300 else 0.)
            azi=(p.azimuth+(0.18*math.sin((md-300)/240) if md>300 else 0.))%360
            grid.append(dict(md=md,inclination=inc,azimuth=azi))
        raw=[{**r,'azimuth':round((r['azimuth']-declination+convergence)%360,10),'inclination':round(r['inclination'],10)} for r in grid]
        meta=[('区块',BLOCK),('井组',GROUP),('井号',name),('井眼名称',bore),('井型','定向井'),('定向井子类型','大斜度井'),('施工状态',status),('地理位置','陕西省榆林市模拟双井井场'),('构造位置','鄂尔多斯盆地伊陕斜坡'),('坐标系统','CGCS2000 / 3-degree Gauss-Kruger CM 111E，EPSG:4546'),('井口纬度',lat),('井口经度',lon),('井口纵坐标N（m）',north),('井口横坐标E（m）',east),('Surface NS',north),('Surface EW',east),('地面海拔（m）',1250.),('补心海拔（m）',1260.),('深度基准','RKB'),('基准高程（m）',1260.),('磁偏角（°）',declination),('子午线收敛角（°）',convergence),('测量日期',date),('地磁模型','WMM2025'),('测量仪器','MWD'),('设计井深（m）',1800.),('设计垂深（m）',target['tvd']),('关联邻井',f'{GROUP}-{3-index:02d} / {GROUP}-{3-index:02d}-井眼01')]
        write_book(UPLOADS/f'{name}-设计轨道.xlsx',meta+[('方位基准','网格北')],'DESIGN',plan['nodes'])
        first=[r for r in raw if r['md']<=1204.8]
        write_book(UPLOADS/f'{name}-实钻第1批.xlsx',meta+[('方位基准','磁北'),('测量记录','0–600m每25m一测，其后每9.6m一测')],'ACTUAL',first)
        final=list(first);repeats=[]
        if index==2:
            second=[dict(r) for r in raw if r['md']>=1185.6]
            for row in second[:3]:
                row['inclination']=round(row['inclination']+.08,10);row['azimuth']=round(row['azimuth']+.12,10);repeats.append(row['md'])
            write_book(UPLOADS/f'{name}-实钻第2批-连续3点复测.xlsx',meta+[('方位基准','磁北'),('变更原因','1185.6m、1195.2m、1204.8m连续三点复测；后续为新增实测')],'ACTUAL',second)
            revised={r['md']:r for r in first}
            revised.update({r['md']:r for r in second});final=[revised[k] for k in sorted(revised)]
        canonical_input=[{**r,'azimuth':(r['azimuth']+declination-convergence)%360} for r in final]
        expected=independent_minimum_curvature(canonical_input,origin)
        records.append(dict(well=name,wellbore=bore,status=status,latitude=lat,longitude=lon,crs=CRS,wellhead_north=north,wellhead_east=east,magnetic_declination=declination,meridian_convergence=convergence,date=date,geomagnetic=field,plan=plan,first_batch_points=len(first),final_points=len(final),remeasured_mds=repeats,expected_canonical=expected))
    heads=np.array([[r['wellhead_north'],r['wellhead_east']] for r in records]);distance=float(np.linalg.norm(heads[1]-heads[0]))
    assert 50<distance<200 and all(records[0][k]!=records[1][k] for k in ('latitude','longitude','magnetic_declination','meridian_convergence'))
    assert records[1]['remeasured_mds']==[1185.6,1195.2,1204.8]
    result=dict(block=BLOCK,well_group=GROUP,wells=records,head_distance_m=distance,files=manifest,generator=str(GENERATOR/'design.py'),raw_uploads_have_coordinates=False,raw_north_reference='MAGNETIC_NORTH',azimuth_normalization='grid = magnetic + declination - convergence',sampling=dict(change_md=600.,before_m=25.,after_m=9.6))
    (OUT/'构造与独立核验.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='wells'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
