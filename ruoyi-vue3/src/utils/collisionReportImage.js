// Export the rendered Plotly traces with room for every legend entry.
// Keeping the source chart untouched also preserves interactive zoom/selection.
export async function collisionReportImage(Plotly,source,{horizontal=false,polar=false}={}){
 const data=JSON.parse(JSON.stringify(source.data)),layout=JSON.parse(JSON.stringify(source.layout))
 for(const trace of data)delete trace.legendgroup
 const count=data.filter(trace=>trace.showlegend!==false&&trace.visible!==false&&trace.visible!=='legendonly').length
 const legendHeight=layout.showlegend===false?0:Math.ceil(count/2)*20+24
 const width=1400,plotHeight=horizontal||polar?820:440,height=plotHeight+legendHeight+130
 layout.autosize=false;layout.width=width;layout.height=height
 layout.margin={l:80,r:80,t:30,b:legendHeight+100}
 layout.legend={...layout.legend,orientation:'h',traceorder:'normal',tracegroupgap:0,x:0,y:-.12,yanchor:'top',entrywidthmode:'fraction',entrywidth:.5,maxheight:legendHeight+10,font:{...layout.legend?.font,size:11}}
 if(horizontal){
  let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity
  for(const trace of data){if(trace.visible==='legendonly'||trace.visible===false||trace.yaxis==='y2')continue
   for(const x of trace.x||[])if(Number.isFinite(x)){minX=Math.min(minX,x);maxX=Math.max(maxX,x)}
   for(const y of trace.y||[])if(Number.isFinite(y)){minY=Math.min(minY,y);maxY=Math.max(maxY,y)}
  }
  if(Number.isFinite(minX)&&Number.isFinite(minY)){
   const unit=Math.max((maxX-minX)/(width-160),(maxY-minY)/plotHeight,1e-5)*1.08,cx=(minX+maxX)/2,cy=(minY+maxY)/2
   layout.xaxis={...layout.xaxis,autorange:false,range:[cx-unit*(width-160)/2,cx+unit*(width-160)/2]}
   layout.yaxis={...layout.yaxis,autorange:false,range:[cy-unit*plotHeight/2,cy+unit*plotHeight/2]}
   if(layout.yaxis2)layout.yaxis2={...layout.yaxis2,autorange:false,range:[...layout.yaxis.range]}
  }
 }
 const target=document.createElement('div');target.style.cssText=`position:fixed;left:-16000px;top:0;width:${width}px;height:${height}px`;document.body.appendChild(target)
 try{
  if(polar){for(const trace of data)if(String(trace.type).startsWith('scatterpolar'))trace.type='scatter'
   layout.polar=undefined;layout.showlegend=layout.showlegend!==false
   layout.xaxis={...layout.xaxis,visible:false,scaleanchor:'y',scaleratio:1};layout.yaxis={...layout.yaxis,visible:false}
   const extent=Math.max(1e-8,...data.flatMap(trace=>(trace.r||[]).map((radius,i)=>Number.isFinite(Number(radius))?Math.hypot(Number(radius)*Math.sin(Number(trace.theta?.[i]||0)*Math.PI/180),Number(radius)*Math.cos(Number(trace.theta?.[i]||0)*Math.PI/180)):0)))
   for(const trace of data){const points=(trace.r||[]).map((radius,i)=>{const angle=Number(trace.theta?.[i]||0)*Math.PI/180;return radius==null?[null,null]:[Number(radius)*Math.sin(angle),Number(radius)*Math.cos(angle)]});trace.x=points.map(point=>point[0]);trace.y=points.map(point=>point[1]);delete trace.r;delete trace.theta}
   layout.xaxis.range=[-extent*1.15,extent*1.15];layout.yaxis.range=[-extent*1.15,extent*1.15]
   const ring=Array.from({length:8},(_,i)=>({type:'circle',xref:'x',yref:'y',x0:-extent*(i+1)/8,x1:extent*(i+1)/8,y0:-extent*(i+1)/8,y1:extent*(i+1)/8,line:{color:i===7?'#6b91b3':'#a8c9e5',width:i===7?1.4:.65}})),spokes=Array.from({length:12},(_,i)=>{const a=i*Math.PI/6;return {type:'line',xref:'x',yref:'y',x0:0,y0:0,x1:extent*Math.cos(a),y1:extent*Math.sin(a),line:{color:'#a8c9e5',width:.65}}});layout.shapes=[...ring,...spokes]
  }
  await Plotly.newPlot(target,data,layout,{staticPlot:true,displayModeBar:false});return await Plotly.toImage(target,{format:'png',width,height})}
 finally{Plotly.purge(target);target.remove()}
}
