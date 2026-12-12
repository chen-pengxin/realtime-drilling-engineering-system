// Export the rendered Plotly traces with room for every legend entry.
// Keeping the source chart untouched also preserves interactive zoom/selection.
export async function collisionReportImage(Plotly,source,{horizontal=false}={}){
 const data=JSON.parse(JSON.stringify(source.data)),layout=JSON.parse(JSON.stringify(source.layout))
 for(const trace of data)delete trace.legendgroup
 const count=data.filter(trace=>trace.showlegend!==false).length
 const legendHeight=layout.showlegend===false?0:Math.ceil(count/2)*20+24
 const width=1400,plotHeight=horizontal?820:440,height=plotHeight+legendHeight+130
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
 try{await Plotly.newPlot(target,data,layout,{staticPlot:true,displayModeBar:false});return await Plotly.toImage(target,{format:'png',width,height})}
 finally{Plotly.purge(target);target.remove()}
}
