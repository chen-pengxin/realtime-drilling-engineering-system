import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const src=fs.readFileSync(new URL('../src/utils/trajectoryRendering.js',import.meta.url),'utf8')
const {simplifyTrajectory,batchNeighborTraces,legendVisibility}=await import('data:text/javascript;base64,'+Buffer.from(src).toString('base64'))
test('display simplification retains endpoints, required nodes and the curve within tolerance',()=>{
 const points=Array.from({length:1001},(_,i)=>({md:i,north:i,east:20*Math.sin(i/100),tvd:i*.8}))
 points[412].is_segment_endpoint=true;points[613].segment_id='hold';points[614].segment_id='build';
 const result=simplifyTrajectory(points,.02,[333,777]);assert(result.length<points.length/5)
 for(const i of [0,333,412,613,614,777,1000])assert(result.includes(points[i]))
 for(const p of points){const end=result.findIndex(q=>q.md>=p.md);if(end<=0)continue;const a=result[end-1],b=result[end],v=['north','east','tvd'].map(k=>b[k]-a[k]),len=v.reduce((s,x)=>s+x*x,0),u=['north','east','tvd'].reduce((s,k,i)=>s+(p[k]-a[k])*v[i],0)/len;assert(Math.sqrt(['north','east','tvd'].reduce((s,k,i)=>s+(p[k]-a[k]-u*v[i])**2,0))<=.020001)}
 assert.equal(points.length,1001)
})
test('batch neighbour draw calls without joining wells or losing identity',()=>{
 const trace=id=>({_neighbor:true,_trajectoryIds:[id],mode:'lines',line:{color:'#aaa'},x:[0,1],y:[2,3],z:[4,5],customdata:[[id],[id]]})
 const result=batchNeighborTraces([trace('a'),trace('b'),{mode:'lines',x:[9]}]);assert.equal(result.length,2);assert.deepEqual(result[0].x,[0,1,null,0,1]);assert.deepEqual(result[0]._trajectoryIds,['a','b']);assert.equal(result[0].customdata[4][0],'b')
})
test('legend group changes update the same visibility state for all projections',()=>{
 assert.deepEqual(legendVisibility([],['a','b']),['a','b']);assert.deepEqual(legendVisibility(['a','b'],['a','b']),[]);assert.deepEqual(legendVisibility([],['b'],true,['a','b','c']),['a','c'])
})
