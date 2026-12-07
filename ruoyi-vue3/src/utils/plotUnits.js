import {displayQuantity,displayUnit,unitLabel} from './engineeringUnits.js'
export function trajectoryPlotUnits(traces,layout,policy={}){
 const length=x=>typeof x==='number'?displayQuantity(x,'length',policy):x
 const label=unitLabel(displayUnit('length',policy))
 for(const trace of traces){
  for(const key of ['x','y','z'])if(Array.isArray(trace[key]))trace[key]=trace[key].map(length)
  if(trace.customdata&&/井斜角 %{customdata\[1\]|INC %{customdata\[1\]/.test(trace.hovertemplate||''))trace.customdata=trace.customdata.map(row=>[displayQuantity(row[0],'md',policy),displayQuantity(row[1],'inclination',policy),displayQuantity(row[2],'azimuth',policy),length(row[3]),...row.slice(4)])
  else if(trace.customdata&&trace.hovertemplate?.includes('北坐标 %{customdata[2]'))trace.customdata=trace.customdata.map(row=>[row[0],length(row[1]),...row.slice(2).map(length)])
  if(trace.hovertemplate)trace.hovertemplate=trace.hovertemplate.replace(/ m(<br>|<extra>)/g,` ${label}$1`).replaceAll('}°',`} ${unitLabel(displayUnit('angle',policy))}`)
 }
 for(const axis of [layout.xaxis,layout.yaxis,layout.yaxis2,layout.scene?.xaxis,layout.scene?.yaxis,layout.scene?.zaxis])if(axis){if(axis.range)axis.range=axis.range.map(length);if(axis.title?.text)axis.title.text=axis.title.text.replaceAll('（m）',`（${label}）`)}
 for(const row of layout.annotations||[]){if(row.xref!=='paper')row.x=length(row.x);if(row.yref!=='paper')row.y=length(row.y)}
 for(const row of layout.shapes||[]){for(const key of ['x0','x1'])if(row.xref!=='paper')row[key]=length(row[key]);for(const key of ['y0','y1'])if(row.yref!=='paper')row[key]=length(row[key])}
 layout.uirevision=String(layout.uirevision||'')+':'+label
 return {traces,layout}
}
