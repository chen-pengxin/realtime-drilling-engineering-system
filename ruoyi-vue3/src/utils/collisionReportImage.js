// Plot every scan marker on a single image layer for large polar traces.
// Leaving the curves and text in Plotly preserves gaps, legends and labels.
function polarScanMarkers(data,extent,size){
 const scans=data.filter(t=>t.mode==='lines+markers'&&Array.isArray(t.x))
 if(scans.reduce((count,t)=>count+t.x.length,0)<=5000)return null
 const canvas=document.createElement('canvas');canvas.width=canvas.height=size*2
 const context=canvas.getContext('2d')
 if(!context)throw Error('无法绘制安全圆柱扫描点')
 const half=size,scale=half/extent
 for(const trace of scans){
  if(trace.visible===false||trace.visible==='legendonly')continue
  const color=trace.marker?.color,radius=Number(trace.marker?.size||3)
  for(let i=0;i<trace.x.length;i++){
   const x=trace.x[i],y=trace.y[i]
   if(!Number.isFinite(x)||!Number.isFinite(y))continue
   context.fillStyle=(Array.isArray(color)?color[i]:color)||trace.line?.color||'#2563eb'
   context.beginPath();context.arc(half+x*scale,half-y*scale,radius,0,2*Math.PI);context.fill()
  }
  trace.mode='lines';delete trace.marker
 }
 return {source:canvas.toDataURL('image/png'),xref:'x',yref:'y',x:-extent,y:extent,sizex:extent*2,sizey:extent*2,sizing:'stretch',layer:'above'}
}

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
   let extent=1e-8
   for(const trace of data){
    const radii=trace.r||[],x=new Array(radii.length),y=new Array(radii.length)
    for(let i=0;i<radii.length;i++){
     const radius=radii[i],angle=Number(trace.theta?.[i]||0)*Math.PI/180
     if(radius==null){x[i]=y[i]=null;continue}
     x[i]=Number(radius)*Math.sin(angle);y[i]=Number(radius)*Math.cos(angle)
     const length=Math.hypot(x[i],y[i]);if(Number.isFinite(length))extent=Math.max(extent,length)
    }
    trace.x=x;trace.y=y;delete trace.r;delete trace.theta
   }
   const bound=extent*1.15
   layout.xaxis.range=[-bound,bound];layout.yaxis.range=[-bound,bound]
   const markers=polarScanMarkers(data,bound,plotHeight)
   if(markers)layout.images=[...(layout.images||[]),markers]
   const ring=Array.from({length:8},(_,i)=>({type:'circle',xref:'x',yref:'y',x0:-extent*(i+1)/8,x1:extent*(i+1)/8,y0:-extent*(i+1)/8,y1:extent*(i+1)/8,line:{color:i===7?'#6b91b3':'#a8c9e5',width:i===7?1.4:.65}})),spokes=Array.from({length:12},(_,i)=>{const a=i*Math.PI/6;return {type:'line',xref:'x',yref:'y',x0:0,y0:0,x1:extent*Math.cos(a),y1:extent*Math.sin(a),line:{color:'#a8c9e5',width:.65}}});layout.shapes=[...ring,...spokes]
  }
  await Plotly.newPlot(target,data,layout,{staticPlot:true,displayModeBar:false});return await Plotly.toImage(target,{format:'png',width,height})}
 finally{Plotly.purge(target);target.remove()}
}
