import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {catalogRows,fieldDimensions} from '../src/utils/engineeringUnitCatalog.js'
import {convertUnits,displayQuantity,canonicalQuantity,validateUnits,displayUnit} from '../src/utils/engineeringUnits.js'
import {standardRows,trajectoryColumns} from '../src/utils/appendixTables.js'
test('frontend catalog equals the shared backend conversion tables',()=>{
 const base=new URL('../../algorithm-server/app/shared/',import.meta.url)
 const rows=fs.readFileSync(new URL('engineering_units.tsv',base),'utf8').trimEnd().split('\n').slice(1).map(line=>line.split('\t'))
 assert.deepEqual(catalogRows.map(r=>r.slice(0,5)),rows.map(r=>r.slice(0,5)))
 const fields=Object.fromEntries(fs.readFileSync(new URL('engineering_fields.tsv',base),'utf8').trim().split('\n').slice(1).map(line=>line.split('\t')))
 assert.deepEqual(fieldDimensions,fields)
})
test('petroleum units respect scale, temperature offsets and physical dimensions',()=>{
 assert.equal(convertUnits(1,'length','in','mm'),25.4)
 assert.equal(convertUnits(1,'force','tf','kN'),9.80665)
 assert.equal(convertUnits(1,'dynamicViscosity','cP','Pa.s'),.001)
 assert.equal(convertUnits(32,'temperature','°F','°C'),0)
 assert.notEqual(convertUnits(1,'pressure','atm','MPa'),convertUnits(1,'pressure','bar','MPa'))
 assert.throws(()=>convertUnits(1,'force','t','kN'))
 for(const [dimension,canonical,symbol] of catalogRows){const converted=convertUnits(125.25,dimension,symbol,canonical);assert.ok(Math.abs(convertUnits(converted,dimension,canonical,symbol)-125.25)<1e-8,dimension+symbol)}
})
test('configured inputs and trajectory cells round trip without changing stored quantities',()=>{
 const policy={displayUnits:{length:'ft',angle:'rad',temperature:'°F',angularRate:'deg/100ft'}}
 const canonical={md:30,inclination:90,azimuth:180,temperature:20,north:1,east:2,tvd:29,dogleg:1}
 for(const [key,value] of Object.entries(canonical))assert.ok(Math.abs(canonicalQuantity(displayQuantity(value,key,policy),key,policy)-value)<1e-10,key)
 const displayed=standardRows([{md:0,north:0,east:0,inclination:0,azimuth:0},{md:30,north:1,east:2,tvd:29,inclination:90,azimuth:180}],{},true,{units:policy})
 assert.ok(Math.abs(displayed[1].md-30/.3048)<1e-10)
 assert.ok(trajectoryColumns(false,policy).find(c=>c.key==='md').label.includes('ft'))
})
test('custom definitions cannot shadow standard units and can be selected independently',()=>{
 const policy={customUnits:[{dimension:'length',symbol:'local_span',scale:2,offset:0}],displayUnits:{length:'local_span'}}
 validateUnits(policy);assert.equal(displayQuantity(10,'md',policy),5)
 assert.equal(displayUnit('pressure',policy),'MPa')
 assert.throws(()=>validateUnits({customUnits:[{dimension:'force',symbol:'lbf',scale:1,offset:0}]}))
 assert.throws(()=>validateUnits({displayUnits:{pressure:'ft'}}))
})

test('trajectory graph axes, hover coordinates and annotations share the configured units',async()=>{
 const {trajectoryPlotUnits}=await import('../src/utils/plotUnits.js')
 const trajectory={x:[30],y:[60],z:[90],customdata:[[30,90,180,90,'本井','']],hovertemplate:'INC %{customdata[1]:.2f}° AZI %{customdata[2]:.2f}°<br>TVD %{customdata[3]:.2f} m<extra></extra>'}
 const target={x:[30],y:[60],customdata:[['靶点',30,60,90,120]],hovertemplate:'北坐标 %{customdata[2]:.3f} m<br>'}
 const layout={scene:{xaxis:{title:{text:'北坐标（m）'}}},annotations:[{x:30,y:.5,yref:'paper'}],shapes:[{x0:30,x1:60,y0:0,y1:1,yref:'paper'}]}
 trajectoryPlotUnits([trajectory,target],layout,{displayUnits:{length:'ft',angle:'rad'}})
 assert.ok(Math.abs(trajectory.x[0]-30/.3048)<1e-10)
 assert.equal(trajectory.customdata[1],undefined)
 assert.equal(trajectory.customdata[0][1],Math.PI/2)
 assert.equal(target.customdata[0][0],'靶点')
 assert.ok(Math.abs(target.customdata[0][4]-120/.3048)<1e-10)
 assert.equal(layout.annotations[0].y,.5);assert.equal(layout.shapes[0].y1,1)
 assert.ok(layout.scene.xaxis.title.text.includes('ft'))
})
test('native error parameter units convert without altering their canonical contracts',()=>{
 assert.equal(convertUnits(1,'angle','rad','deg'),180/Math.PI)
 assert.equal(convertUnits(1,'rotation','rad/h','r/min'),1/(Math.PI*120))
 assert.equal(convertUnits(1,'area','m2','ft2'),1/.09290304)
 assert.equal(displayQuantity(30,'length',{displayUnits:{length:'ft'}}),30/.3048)
})
