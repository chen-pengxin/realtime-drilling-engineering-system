"""Draw the actual 3D trajectories in local plan and obstacle section views."""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/rq-simulated-20261212'
FONT = '/System/Library/Fonts/STHeiti Light.ttc'


def font(size):
    return ImageFont.truetype(FONT, size)


def panel(canvas, box, own, arrays):
    left, top, width, height = box
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((left, top, left + width, top + height), 12, fill='white', outline='#cbd5e1')
    original=arrays[own['name']+':design']
    d, a = arrays[own['name'] + ':bypass_reference'], arrays[own['name'] + ':actual']
    at = len(a) - 1
    target = int(np.argmin(abs(d[:, 0] - own['bypass_reference_target_md'])))
    az = np.deg2rad(own['segments'][1]['azimuth_to'])
    transform = np.array([[np.cos(az), np.sin(az)], [-np.sin(az), np.cos(az)]])
    reference = np.array(own['obstacle_cross_point'])
    local = (d[:, 3:5] - reference[:2]) @ transform.T
    obstacle = arrays[own['case']['obstacle'] + ':actual']
    ob = (obstacle[:, 3:5] - reference[:2]) @ transform.T
    p = local[at:target+1]
    name = f"R{int(own['group'][-2:]):02d} / ({own['case_type']})"
    layout = '扭方位—稳斜—扭方位' if own['case_type'] in ('a', 'c') else '三段扭方位'
    shape = '稳斜直线障碍' if own['case_type'] in ('a', 'b') else '圆弧障碍'
    draw.text((left+18, top+12), f'{name}  {shape} / {layout}', font=font(22), fill='#0f172a')
    c = own['case']
    draw.text((left+18, top+46), f"d1={c['latest_d1_m']:.2f} m   d2={c['d2_m']:.2f} m   绕行极角={c['angular_wrap_deg']:.1f}°", font=font(19), fill='#334155')
    area = (left+58, top+104, width-100, height-195)
    xlo, xhi = min(p[:, 0].min(), -60)-80, max(p[:, 0].max(), 60)+100
    ylo, yhi = min(p[:, 1].min(), -90)-60, max(p[:, 1].max(), 90)+80
    scale = min(area[2]/(xhi-xlo), area[3]/(yhi-ylo))
    cx, cy = (xlo+xhi)/2, (ylo+yhi)/2
    def xy(v):
        return (area[0]+area[2]/2+(float(v[0])-cx)*scale,
                area[1]+area[3]/2-(float(v[1])-cy)*scale)
    for x in np.arange(np.ceil(xlo/250)*250, xhi, 250):
        draw.line((xy((x,ylo)),xy((x,yhi))), fill='#f1f5f9', width=1)
    for y in np.arange(np.ceil(ylo/250)*250, yhi, 250):
        draw.line((xy((xlo,y)),xy((xhi,y))), fill='#f1f5f9', width=1)
    draw.polygon([xy(v) for v in p], fill='#e8f0fd')
    def line(points, color, size=3, dashed=False):
        points = list(points)
        if dashed and len(points)==2:
            v0, v1 = np.array(points[0]), np.array(points[1])
            n = max(2, int(np.linalg.norm(v1-v0)*scale/12))
            points = [v0+(v1-v0)*i/n for i in range(n+1)]
        if len(points)<2:
            return
        if dashed:
            for i in range(0,len(points)-1,2):
                draw.line((xy(points[i]),xy(points[i+1])), fill=color, width=size)
        else:
            draw.line([xy(v) for v in points], fill=color, width=size)
    line([p[-1],p[0]], '#94a3b8', 2, True)
    line(local[max(0,at-4):at+1], '#dc2626', 5)
    line(p, '#2563eb', 5)
    original_local=(original[:,3:5]-reference[:2])@transform.T
    original_target=int(np.argmin(abs(original[:,0]-own['first_target_md'])))
    line(original_local[at:original_target+1], '#f97316',3,True)
    near = abs(obstacle[:,5]-reference[2]) < 180
    line(ob[near], '#7e22ce', 4)
    x,y=xy((0,0)); r=max(6,20*scale)
    draw.ellipse((x-r,y-r,x+r,y+r), fill='#7e22ce', outline='#581c87',width=2)
    draw.text((x+10,y+8), '障碍轴线与规划平面交点', font=font(16), fill='#581c87')
    angle=np.deg2rad(a[-1,2]-own['segments'][1]['azimuth_to'])
    end=local[at]+(c['forward_foot_m']+70)*np.array([np.cos(angle),np.sin(angle)])
    line([p[0],end], '#ef4444', 2, True)
    for index,label in [(at,'A 最新测点'),(target,'T1 首靶点')]:
        x,y=xy(local[index]);draw.ellipse((x-5,y-5,x+5,y+5), fill='#0f172a')
        draw.text((x+8 if index==at else x-80,y-28),label,font=font(18),fill='#0f172a')
    ix,iy,iw,ih=left+width-180,top+90,155,130
    draw.rounded_rectangle((ix,iy,ix+iw,iy+ih),6,fill='#faf5ff',outline='#e9d5ff')
    draw.text((ix+8,iy+4),'邻井垂直剖面',font=font(16),fill='#581c87')
    run=np.linalg.norm(ob-ob[0],axis=1);z=obstacle[:,5]
    mask=abs(z-reference[2])<450
    if mask.sum()<2:
        mask=np.ones(len(z),bool)
    sx=run[mask];sz=z[mask]
    rng=max(float(np.ptp(sx)),float(np.ptp(sz)),1)
    pts=[(ix+15+(v-sx.min())/rng*100,iy+32+(w-sz.min())/rng*85) for v,w in zip(sx,sz)]
    draw.line(pts,fill='#7e22ce',width=3)
    draw.text((left+20,top+height-78),'橙虚线：原设计待钻段（碰撞）  红：实钻及方向延长线',font=font(17),fill='#334155')
    draw.text((left+20,top+height-49),'蓝：可行绕障参考曲线（非原始设计）  紫：障碍邻井',font=font(17),fill='#334155')
    draw.text((left+20,top+height-25),'浅蓝为参考包络；灰弦线不是井段；实际再规划结果由系统求解',font=font(15),fill='#64748b')


def sheet(cases, arrays, columns, name):
    rows=(len(cases)+columns-1)//columns
    pw,ph=880,650
    canvas=Image.new('RGB',(columns*pw+40,rows*ph+100),'#f8fafc')
    draw=ImageDraw.Draw(canvas)
    draw.text((25,15),'R 区块：原设计碰撞风险与可行绕障参考对照',font=font(29),fill='#0f172a')
    draw.text((25,57),'实钻只到首次 d1<20 m；原设计存在碰撞风险；蓝色参考不作为原始设计导入',font=font(20),fill='#475569')
    for i,own in enumerate(cases):
        panel(canvas,(20+(i%columns)*pw,95+(i//columns)*ph,pw-16,ph-15),own,arrays)
    canvas.save(name)


def surface_sections(cases, arrays, name):
    canvas=Image.new('RGB',(1800,1380),'#f8fafc')
    draw=ImageDraw.Draw(canvas)
    draw.text((25,15),'四类完整井轨迹：统一地面 TVD=0 起钻',font=font(30),fill='#0f172a')
    draw.text((25,60),'沿两井井口连线作垂直投影；局部绕障平面图另见 R-four-cases',font=font(20),fill='#475569')
    for i,w in enumerate(cases):
        left,top=20+(i%2)*890,105+(i//2)*630
        d=arrays[w['name']+':design'];a=arrays[w['name']+':actual']
        n=arrays[w['case']['obstacle']+':actual']
        direction=n[0,3:5]-d[0,3:5];direction/=np.linalg.norm(direction)
        p=np.column_stack(((d[:,3:5]-d[0,3:5])@direction,d[:,5]))
        ob=np.column_stack(((n[:,3:5]-d[0,3:5])@direction,n[:,5]))
        combined=np.vstack([p,ob]);xlo=combined[:,0].min()-150;xhi=combined[:,0].max()+150;zmax=combined[:,1].max()+180
        scale=min(760/(xhi-xlo),440/zmax)
        def xy(v):return (left+50+(float(v[0])-xlo)*scale,top+95+float(v[1])*scale)
        draw.rounded_rectangle((left,top,left+870,top+610),12,fill='white',outline='#cbd5e1')
        shape='稳斜直线障碍' if w['case_type'] in ('a','b') else '圆弧障碍'
        draw.text((left+20,top+15),f"({w['case_type']}) {shape} — 两口井从地面连续下钻",font=font(22),fill='#0f172a')
        draw.line((xy((xlo,0)),xy((xhi,0))),fill='#4d7c0f',width=4)
        draw.text((left+30,top+65),'共同地面 TVD=0 m',font=font(18),fill='#4d7c0f')
        draw.line([xy(v) for v in ob],fill='#7e22ce',width=5)
        draw.line([xy(v) for v in p],fill='#2563eb',width=4)
        draw.line([xy(v) for v in p[:len(a)]],fill='#dc2626',width=4)
        for arr,label in [(p,'本井井口'),(ob,'邻井井口')]:
            x,y=xy(arr[0]);draw.ellipse((x-5,y-5,x+5,y+5),fill='#0f172a')
            draw.text((x-30,y+10),label,font=font(17),fill='#0f172a')
        draw.text((left+20,top+555),'本井：直井—造斜—绕障；邻井：直井—造斜—稳斜',font=font(18),fill='#334155')
        draw.text((left+20,top+583),'蓝：原始设计（待钻段有风险） 红：实钻 紫：邻井设计=实钻',font=font(17),fill='#334155')
    canvas.save(name)


def main():
    meta=json.loads((OUT/'manifest.json').read_text())
    arrays=np.load(OUT/'trajectories.npz')
    cases=[w for w in meta['wells'] if w['role']=='BYPASS']
    folder=OUT/'轨迹图';folder.mkdir(exist_ok=True)
    representatives=[next(w for w in cases if w['case_type']==t) for t in 'abcd']
    sheet(representatives,arrays,2,folder/'R-four-cases.png')
    surface_sections(representatives,arrays,folder/'R-surface-sections.png')
    sheet(cases,arrays,2,folder/'R-10-cases.png')
    for w in representatives:
        sheet([w],arrays,1,folder/f"R-type-{w['case_type']}.png")


if __name__ == '__main__':
    main()
