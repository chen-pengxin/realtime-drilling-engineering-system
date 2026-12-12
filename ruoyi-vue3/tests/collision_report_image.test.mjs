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
