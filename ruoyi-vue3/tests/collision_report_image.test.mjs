import test from 'node:test'
import assert from 'node:assert/strict'
import {collisionReportImage} from '../src/utils/collisionReportImage.js'

test('report includes all legend entries, preserves source and balances projection axes',async()=>{
 const source={data:Array.from({length:31},(_,i)=>({name:`井眼${i}`,legendgroup:String(i),x:[0,i+1],y:[0,2*(i+1)]})),layout:{showlegend:true,xaxis:{range:[-10000,10000]},yaxis:{range:[-6000,6000]},yaxis2:{},legend:{maxheight:65}}}
 const previous=JSON.stringify(source);let rendered,removed=false,purged=false
 globalThis.document={createElement:()=>({style:{},remove(){removed=true}}),body:{appendChild(){}}}
 const Plotly={newPlot:async(target,data,layout)=>{rendered={data,layout}},toImage:async()=> 'data:image/png;base64,test',purge:()=>{purged=true}}
 assert.equal(await collisionReportImage(Plotly,source,{horizontal:true}),'data:image/png;base64,test')
 assert.equal(rendered.data.length,31);assert.ok(rendered.data.every(t=>!('legendgroup' in t)))
 assert.equal(rendered.layout.legend.traceorder,'normal');assert.ok(rendered.layout.legend.maxheight>=16*20)
 const {xaxis,yaxis,width,height,margin}=rendered.layout
 const ux=(xaxis.range[1]-xaxis.range[0])/(width-margin.l-margin.r),uy=(yaxis.range[1]-yaxis.range[0])/(height-margin.t-margin.b)
 assert.ok(Math.abs(ux-uy)<.0000001);assert.ok(xaxis.range[1]-xaxis.range[0]<150)
 assert.equal(JSON.stringify(source),previous);assert.ok(removed&&purged)
})

test('temporary chart is removed when image rendering fails',async()=>{
 let removed=false,purged=false
 globalThis.document={createElement:()=>({style:{},remove(){removed=true}}),body:{appendChild(){}}}
 await assert.rejects(collisionReportImage({newPlot:async()=>{throw Error('render failed')},purge:()=>{purged=true}},{data:[],layout:{}}),/render failed/)
 assert.ok(removed&&purged)
})

test('large safety cylinder preserves every point, maximum radius and null gaps',async()=>{
 const count=1001,traceCount=55*3
 const source={layout:{},data:Array.from({length:traceCount},()=>({type:'scatterpolar',mode:'lines+markers',marker:{size:3,color:'#2563eb'},r:Array(count).fill(7),theta:Array(count).fill(90)}))}
 source.data[0].r[0]=null
 source.data[0].marker.color=Array(count).fill('#dc2626')
 source.data.at(-1).r[count-1]=42
 const points={count:0,colors:new Set()}
 const context={beginPath(){},arc(x,y,r){assert.ok(Number.isFinite(x)&&Number.isFinite(y)&&r===3);points.count++},fill(){points.colors.add(this.fillStyle)}}
 globalThis.document={createElement:kind=>kind==='canvas'?{getContext:()=>context,toDataURL:()=> 'data:image/png;base64,markers'}:{style:{},remove(){}},body:{appendChild(){}}}
 const Plotly={newPlot:async(_,data,layout)=>{
  assert.equal(data.length,traceCount)
  assert.ok(data.every(t=>t.type==='scatter'&&t.mode==='lines'&&t.x.length===count&&t.y.length===count))
  assert.equal(data[0].x[0],null);assert.equal(data[0].y[0],null)
  assert.equal(data.at(-1).x[count-1],42)
  assert.ok(Math.abs(layout.xaxis.range[1]-48.3)<1e-9)
  assert.equal(points.count,traceCount*count-1)
  assert.deepEqual(points.colors,new Set(['#dc2626','#2563eb']))
  assert.equal(layout.images[0].source,'data:image/png;base64,markers')
 },toImage:async()=> 'png',purge(){}}
 assert.equal(await collisionReportImage(Plotly,source,{polar:true}),'png')
 assert.equal(source.data[0].type,'scatterpolar')
})
