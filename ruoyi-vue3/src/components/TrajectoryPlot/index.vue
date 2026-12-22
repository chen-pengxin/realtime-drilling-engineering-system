<template><div class="trajectory-plot" :data-link-revision="link?.state.value?.revision" :data-view="view" :data-selected-md="selection?.md" :data-selected-pair="selection?.pair_key"><div ref="el" class="plot-canvas"/><el-empty v-if="!visibleTrajectories.length" description="暂无所选版本的轨迹数据" :image-size="50"/><div v-if="error" class="plot-error">{{error}}</div></div></template>
<script setup>
import {collisionReportImage} from '@/utils/collisionReportImage'
import {referenceFocusPoint,localFocusPoints,paddedRange} from '@/utils/trajectoryFocus'
import {scanPoint} from '@/utils/collisionScanGeometry'
import {trajectoryPlotUnits} from '@/utils/plotUnits'
import {displayQuantity} from '@/utils/engineeringUnits'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import {ref,computed,watch,onMounted,onBeforeUnmount,onActivated,onDeactivated} from 'vue'
import {loadPlotly,chartPalette,plotConfig,dragModeButton,cartesianDragButtons,defaultCartesianDragMode,defaultSceneDragMode} from '@/utils/plotlyRuntime'
import {mergeRiskSegments,insertRiskBoundaries} from '@/utils/collisionRiskDisplay'
import {riskColors,riskLabels} from '@/utils/trajectoryColors'
import {trajectoryCategory} from '@/utils/trajectoryStyles'
import {trajectoryTargets,targetPosition,projectTarget,targetCallout} from '@/utils/trajectoryTargets'
import useTrajectoryAppearance from '@/views/drilling/composables/useTrajectoryAppearance'
import {simplifyTrajectory,batchNeighborTraces,legendVisibility} from '@/utils/trajectoryRendering'
import {cameraAtAzimuth,sectionAzimuth,sameAzimuth} from '@/utils/trajectoryCamera'
import {useTrajectoryLink} from '@/views/drilling/composables/useTrajectoryLink'
import {viewportFromProjection,projectionViewport,viewportFromCamera,cameraFromViewport,sceneViewportRanges} from '@/utils/trajectoryViewport'
import {createPlotScheduler} from '@/utils/plotScheduler'
const props=defineProps({trajectories:{type:Array,default:()=>[]},view:{type:String,default:'3d'},azimuth:{type:Number,default:0},camera:{type:Object,default:null},selection:{type:Object,default:null},markers:{type:Boolean,default:true},showTargets:{type:Boolean,default:false},showStartPoint:{type:Boolean,default:false},grid:{type:Boolean,default:true},legend:{type:Boolean,default:true},hidden:{type:Array,default:()=>[]},targetMds:{type:Array,default:()=>[]},targetPoints:{type:Array,default:()=>[]},nearestPair:{type:Object,default:null},riskSegments:{type:Array,default:()=>[]},selectable:{type:Boolean,default:false}})
const emit=defineEmits(['visibility-change','camera-change','point-select'])
const link=useTrajectoryLink(),linkSource=Symbol('plot');let applyingLink=0,linkTimer
const el=ref(),error=ref('');let P,observer,theme,serial=0,disposed=false,renderedIdentity='',fullView=null
let currentCamera=props.camera&&sameAzimuth(sectionAzimuth(props.camera),props.azimuth)?props.camera:cameraAtAzimuth(props.azimuth,props.camera),lastCameraAzimuth=null,cameraTimer=null,pendingCamera=null,cameraSettleTimer=null
function publishCamera(){cameraTimer=null;if(!pendingCamera||disposed)return;currentCamera=renderedCamera()||pendingCamera;pendingCamera=null;lastCameraAzimuth=sectionAzimuth(currentCamera,props.azimuth);emit('camera-change',{camera:currentCamera,azimuth:lastCameraAzimuth})}
function cameraChanged(event){if(applyingLink||props.view!=='3d'||!event['scene.camera'])return;pendingCamera=JSON.parse(JSON.stringify(event['scene.camera']));if(!cameraTimer)cameraTimer=setTimeout(publishCamera,100)}
// Plotly's public layout and relayout events can trail its WebGL camera.
// Capture the displayed direction before switching views or saving a view.
function renderedCamera(){const target=el.value;if(!target?.data?.some(trace=>trace.type==='scatter3d'))return null;return target._fullLayout?.scene?._scene?.getCamera?.()||target.layout?.scene?.camera}
const appearance=useTrajectoryAppearance()
const {configForm}=useDrillingContext()
watch(()=>configForm.algorithmDefaults.quantityUnits,()=>renderer.request(),{deep:true})
const renderer=createPlotScheduler(()=>{if(!disposed)return draw()},{onError:e=>{error.value='图形加载失败：'+e.message}})
const visibleTrajectories=computed(()=>props.trajectories.filter((t,i)=>!props.hidden.includes(String(t.id??i))&&(t.points||[]).length))
const largeScene=computed(()=>props.view==='3d'&&props.trajectories.length>=20)
const plotType=computed(()=>props.view==='3d'?'scatter3d':'scatter')
const point=p=>Array.isArray(p)?{north:p[0],east:p[1],tvd:p[2]}:p
const risks=riskColors
async function draw(){const n=++serial;try{P=await loadPlotly()}catch(e){if(!disposed)error.value='图形组件加载失败，请刷新重试：'+e.message;return;}if(disposed||n!==serial||!el.value?.isConnected)return;if(!props.trajectories.some(t=>t.points?.length)){if(el.value._fullLayout)P.purge(el.value);error.value='';renderedIdentity='';fullView=null;return}const palette=chartPalette();const a=props.azimuth*Math.PI/180;const reference=props.trajectories.find(t=>trajectoryCategory(t).role==='REFERENCE');const first=point(reference?.points?.[0]||props.trajectories[0]?.points?.[0]||{}),frame=reference?.reference||{};const origin={north:frame.wellhead_north??frame.origin_north??first.north??0,east:frame.wellhead_east??frame.origin_east??first.east??0,tvd:0};let traces=[],riskTraces=[],annotations=[],shapes=[];const riskSegments=mergeRiskSegments(props.riskSegments)
 let targetLabelIndex=0
 props.trajectories.filter(t=>(t.points||[]).length).forEach((t,i)=>{const sourcePoints=insertRiskBoundaries((t.points||[]).map(point),riskSegments);const trackTargets=trajectoryTargets(t,props.targetPoints);const trackMds=trackTargets.map(target=>Number(target.md)).filter(Number.isFinite);const requiredMds=[...(t.key_mds||[]),...(t.segment_endpoints||[]),...(t.segmentEndpointMds||[]),...trackMds,...(props.selection?[Number(props.selection.md)]:[]),...riskSegments.flatMap(s=>[s.start_md,s.end_md])];const points=props.selectable?sourcePoints:simplifyTrajectory(sourcePoints,.02,requiredMds);const style=appearance.styleFor(t),c=style.color;const coords=points.map(p=>props.view==='horizontal'?[p.east-(origin.east||0),p.north-(origin.north||0)]:props.view==='vertical'?[(p.north-(origin.north||0))*Math.cos(a)+(p.east-(origin.east||0))*Math.sin(a),p.tvd-(origin.tvd||0)]:[p.north-(origin.north||0),p.east-(origin.east||0),p.tvd-(origin.tvd||0)]);
 const {role,type}=trajectoryCategory(t);const design=type==='DESIGN'||type==='PLANNED';
 // The source trajectory may contain dense stations for interpolation.  A
 // marker is meaningful only at a design node/segment endpoint; measured and
 // neighbouring actual surveys must remain line-only.  Prefer explicit MD
 // lists, then per-point metadata, then segment transitions.  When an older
 // design source has no node metadata at all, retain only its two endpoints
 // instead of turning every survey station into a circle.
 const explicitKeys=points.some(p=>p.is_key_node!=null||p.key_node!=null||p.segment_endpoint!=null||p.is_segment_endpoint!=null||p.node_type!=null||p.segment!=null||p.segment_id!=null);
 const keyMds=new Set([...(t.key_mds||[]),...(t.segment_endpoints||[]),...(t.segmentEndpointMds||[])].map(Number));const targetKeys=new Set(trackMds);
 const metadataKeys=new Set();
 points.forEach((p,index)=>{
   const isNode=p.is_key_node||p.key_node||p.segment_endpoint||p.is_segment_endpoint||String(p.node_type||'').toUpperCase().includes('NODE');
   if(isNode)metadataKeys.add(Number(p.md));
   const segment=p.segment_id??p.segment;
   const previous=index>0?(points[index-1].segment_id??points[index-1].segment):undefined;
   if(segment!=null&&(index===0||segment!==previous))metadataKeys.add(Number(p.md));
   if(segment!=null&&index===points.length-1)metadataKeys.add(Number(p.md));
 });
 const fallbackKeys=new Set(points.length?[Number(points[0].md),Number(points[points.length-1].md)]:[]);
 const markerKeys=new Set(keyMds);if(!markerKeys.size)for(const md of (metadataKeys.size?metadataKeys:fallbackKeys))markerKeys.add(md)
 const markerSizes=points.map(p=>!props.markers||!design?0:(props.selectable||markerKeys.has(Number(p.md))?style.nodeSize:0));const markerSymbols=points.map(()=>'circle');const hasMarkers=markerSizes.some(v=>v>0);
 const fullName=t.label||`轨迹 ${i+1}`,name=fullName.length>24?`${fullName.slice(0,12)}…${fullName.slice(-9)}`:fullName
 const base={type:plotType.value,name,legendgroup:String(t.id??i),_neighbor:role==='NEIGHBOR',_surveyVersionId:t.survey_version_id,_role:role,_trajectoryIds:[String(t.id??i)],visible:props.hidden.includes(String(t.id??i))?'legendonly':true,mode:hasMarkers?'lines+markers':'lines',opacity:style.opacity,line:{color:c,width:style.width,dash:style.dash},marker:{size:markerSizes,color:c,symbol:markerSymbols,line:{color:c,width:1}},x:coords.map(p=>p[0]),y:coords.map(p=>p[1]),customdata:points.map(p=>[p.md??null,p.inclination??null,p.azimuth??null,p.tvd,fullName,targetKeys.has(Number(p.md))?'靶点':'',p.md,t.survey_version_id,{north:p.north,east:p.east,tvd:p.tvd}]),hovertemplate:'%{customdata[4]}<br>测深 %{customdata[0]:.2f} m<br>井斜角 %{customdata[1]:.2f}° 方位角 %{customdata[2]:.2f}°<br>垂深 %{customdata[3]:.2f} m<br>%{customdata[5]}<extra></extra>'};if(props.view==='3d')base.z=coords.map(p=>p[2]);traces.push(base)
 if(props.showStartPoint&&coords.length){
  const start=coords[0],startTrace={type:plotType.value,mode:'markers+text',name:`${fullName} · 起始点`,legendgroup:String(t.id??i),showlegend:false,visible:base.visible,x:[start[0]],y:[start[1]],text:['起始点'],textposition:'bottom right',marker:{color:c,size:props.view==='3d'?5:9,symbol:'circle-open',line:{color:c,width:1.5}},hoverinfo:'skip'}
  if(props.view==='3d')startTrace.z=[start[2]]
  traces.push(startTrace)
 }
 if(props.showTargets&&trackTargets.length){
  const targets=trackTargets.flatMap(target=>{const position=targetPosition(target,t);return position?[{...position,label:target.target_no||target.target_name||target.name||'靶点',xy:projectTarget(position,origin,props.view,props.azimuth)}]:[]})
  if(targets.length){
   const group=String(t.id??i),targetTrace={type:plotType.value,mode:'markers',name:`${fullName} · 靶心`,legendgroup:group,showlegend:false,visible:base.visible,x:targets.map(v=>v.xy[0]),y:targets.map(v=>v.xy[1]),marker:{color:'#606266',size:props.view==='3d'?6:12,symbol:props.view==='3d'?'cross':'cross-thin',line:{color:'#606266',width:1}},customdata:targets.map(v=>[v.label,v.md,v.north,v.east,v.tvd]),hovertemplate:'%{customdata[0]}<br>北坐标 %{customdata[2]:.3f} m<br>东坐标 %{customdata[3]:.3f} m<br>垂深 %{customdata[4]:.3f} m<extra></extra>'}
   if(props.view==='3d'){
    targetTrace.z=targets.map(v=>v.xy[2])
    // Spread labels using the actual curve extents. A TVD-only offset puts
    // shallow targets on one visual layer and makes their labels overlap.
    const extent=axis=>{const values=coords.map(point=>Number(point[axis])).filter(Number.isFinite);return values.length?Math.max(...values)-Math.min(...values):1}
    const horizontal=Math.max(extent(0),extent(1),1),vertical=Math.max(extent(2),1)
    const slots=[[1,1,1],[-1,1,1],[1,-1,1],[-1,-1,1],[1,1,-1],[-1,1,-1],[1,-1,-1],[-1,-1,-1]]
    for(const target of targets){const index=targetLabelIndex++,slot=slots[index%slots.length],ring=Math.floor(index/slots.length)+1;const xOffset=horizontal*(.075+.018*ring)*slot[0],yOffset=horizontal*(.055+.014*ring)*slot[1],zOffset=vertical*(.08+.018*ring)*slot[2];traces.push({type:'scatter3d',mode:'lines+text',x:[target.xy[0],target.xy[0]+xOffset],y:[target.xy[1],target.xy[1]+yOffset],z:[target.xy[2],target.xy[2]+zOffset],text:['',`${target.label} 靶心`],textposition:slot[0]>0?'top right':'top left',textfont:{size:10,color:'#303133'},line:{color:'#606266',width:1,dash:'dash'},showlegend:false,visible:base.visible,legendgroup:group,hoverinfo:'skip'})}
   }else if(base.visible!=='legendonly') {
    // Order only the callouts so adjacent targets receive a stable alternating
    // layout. The trajectory and target data remain in their original order.
    const ordered=targets.map((target,index)=>({target,index})).sort((a,b)=>a.target.xy[0]-b.target.xy[0]||a.target.xy[1]-b.target.xy[1])
    for(const item of ordered){const callout=targetCallout(item.target.xy,item.target.label,targetLabelIndex++);shapes.push(callout.shape);annotations.push(callout.annotation)}
   }
   traces.push(targetTrace)
  }
 }
 if(role==='REFERENCE'&&['ACTUAL','DESIGN','PLANNED','PREDICTED'].includes(type))for(const seg of riskSegments){const pts=points.filter(p=>p.md>=seg.start_md&&p.md<=seg.end_md);if(!pts.length)continue;const idx=points.indexOf(pts[0]);const sub=coords.slice(idx,idx+pts.length);riskTraces.push({...base,_neighbor:false,_riskLevel:seg.risk_level,mode:pts.length===1?'markers':'lines',opacity:1,x:sub.map(p=>p[0]),y:sub.map(p=>p[1]),...(props.view==='3d'?{z:sub.map(p=>p[2])}:{}),customdata:base.customdata.slice(idx,idx+pts.length),marker:{...base.marker,color:risks[seg.risk_level],size:pts.length===1?3:0},hovertemplate:`${riskLabels[seg.risk_level]||seg.risk_level}<br>${base.hovertemplate}`,name:`${riskLabels[seg.risk_level]||seg.risk_level} 测深 ${seg.start_md}–${seg.end_md}`,line:{color:risks[seg.risk_level]||c,width:Math.max(style.width+.25,props.view==='3d'?1.65:1.35),dash:'solid'},showlegend:false})}
 })
 traces.push(...riskTraces)
 // Keep the selected scan pair in canonical coordinates across all projections.
 const selected=props.selection
 if(selected&&selectionReference()){
  const ref=scanPoint(selected.reference||selected.reference_point),neighbor=scanPoint(selected.neighbor||selected.neighbor_point)
  const selectedTrack=selected.neighbor_survey_version_id==null?null:visibleTrajectories.value.find(t=>trajectoryCategory(t).role==='NEIGHBOR'&&String(t.survey_version_id)===String(selected.neighbor_survey_version_id)),referenceTrack=selectionReference()
  const visible=t=>t&&t.points?.length&&!props.hidden.includes(String(t.id))
  const points=[visible(referenceTrack)?ref:null,visible(selectedTrack)?neighbor:null].filter(Boolean)
  const project=p=>props.view==='horizontal'?[p.east-origin.east,p.north-origin.north]:props.view==='vertical'?[(p.north-origin.north)*Math.cos(a)+(p.east-origin.east)*Math.sin(a),p.tvd]:[p.north-origin.north,p.east-origin.east,p.tvd]
  if(points.length){const coords=points.map(project);traces.push({type:plotType.value,mode:'lines+markers',name:selected.pair_key?'选中扫描井对':'选中轨迹测点',_scanSelection:true,x:coords.map(p=>p[0]),y:coords.map(p=>p[1]),...(props.view==='3d'?{z:coords.map(p=>p[2])}:{}),marker:{color:'#0d9488',size:props.view==='3d'?6:10,symbol:'diamond'},line:{color:'#0d9488',width:3,dash:'dash'},showlegend:false,hovertemplate:`选中测点<br>测深 ${Number(selected.md).toFixed(2)} m<extra></extra>`})}

 }
 // Plotly only draws an overlay axis when a trace references it. The invisible
 // point duplicates an existing point so the right-hand scale cannot change
 // the trajectory bounds or add a legend item.
 if(props.view!=='3d'&&traces.length)traces.push({type:plotType.value,mode:'markers',x:[traces[0].x[0]],y:[traces[0].y[0]],yaxis:'y2',marker:{opacity:0,size:0},showlegend:false,hoverinfo:'skip'})
 const pair=props.nearestPair,visibleReference=visibleTrajectories.value.some(t=>{const c=trajectoryCategory(t);return c.role==='REFERENCE'&&c.type==='ACTUAL'}),visibleNeighbor=visibleTrajectories.value.some(t=>trajectoryCategory(t).role==='NEIGHBOR'&&(pair?.neighbor_survey_version_id?Number(t.survey_version_id)===Number(pair.neighbor_survey_version_id):Number(t.well_id)===Number(pair?.neighbor_well_id)));if(pair?.reference&&pair?.neighbor&&props.view==='3d'&&visibleReference&&visibleNeighbor){const ps=[point(pair.reference),point(pair.neighbor)];traces.push({type:'scatter3d',mode:'lines',x:ps.map(p=>p.north-(origin.north||0)),y:ps.map(p=>p.east-(origin.east||0)),z:ps.map(p=>p.tvd-(origin.tvd||0)),name:'最近中心距',line:{color:risks[pair.risk_level]||'#6B7280',width:2.5,dash:'dash'},hoverinfo:'skip',showlegend:false})}
 const axis=title=>({automargin:props.view!=='3d',title:{text:title,standoff:12},gridcolor:appearance.gridStyle.color,gridwidth:appearance.gridStyle.width,zerolinecolor:palette.border,showgrid:props.grid,showline:true,linecolor:palette.text,mirror:true,ticks:'outside'});const compact=el.value.clientWidth<420;const sceneAxis=title=>({...axis(title),showbackground:props.grid,backgroundcolor:props.grid?palette.background:'rgba(0,0,0,0)'});const layout={autosize:true,dragmode:defaultCartesianDragMode,margin:{l:props.view==='3d'?0:60,r:props.view==='3d'?15:65,t:props.legend?65:12,b:props.view==='3d'?0:65},paper_bgcolor:palette.background,plot_bgcolor:palette.background,font:{family:'Arial, Microsoft YaHei, sans-serif',size:11,color:palette.text},showlegend:props.legend,legend:{orientation:'h',y:1.02,yanchor:'bottom',maxheight:65,entrywidthmode:'fraction',entrywidth:compact?1:.5,font:{size:10}},uirevision:props.view==='3d'?'camera-preserved':`${props.view}-${props.view==='horizontal'?0:props.azimuth}`,scene:{xaxis:sceneAxis('北向偏移（m）'),yaxis:sceneAxis('东向偏移（m）'),zaxis:{...sceneAxis('垂深（m）'),autorange:'reversed'},aspectmode:'data',dragmode:defaultSceneDragMode,camera:currentCamera},xaxis:axis(props.view==='horizontal'?'西（−）/东（+）（m）':`垂直剖面位移（m）<br>方位 ${props.azimuth.toFixed(2)}°`),yaxis:{...axis(props.view==='horizontal'?'南（−）/北（+）（m）':'垂深（m）'),autorange:props.view==='horizontal'?true:'reversed',scaleanchor:'x',scaleratio:1},annotations,shapes,...(props.view!=='3d'?{yaxis2:{automargin:true,title:{standoff:12,text:props.view==='horizontal'?'南（−）/北（+）（m）':'垂深（m）'},overlaying:'y',matches:'y',side:'right',showgrid:false,zeroline:false,autorange:props.view==='horizontal'?true:'reversed'}}:{})}
 const rangeTraces=traces.filter(trace=>trace.visible!=='legendonly'&&trace.visible!==false&&trace.yaxis!=='y2')
 if(props.view==='vertical'){
  const depth=rangeTraces.reduce((maximum,trace)=>(trace.y||[]).reduce((value,y)=>Number.isFinite(y)?Math.max(value,y):value,maximum),0)
  layout.yaxis={...layout.yaxis,autorange:false,range:[Math.max(1,depth)*1.05,0],constrain:'domain'}
  layout.yaxis2={...layout.yaxis2,autorange:false,range:[...layout.yaxis.range]}
 }
 if(props.view!=='3d'&&traces.length){
  const xs=rangeTraces.flatMap(t=>t.x||[]).filter(Number.isFinite),ys=rangeTraces.flatMap(t=>t.y||[]).filter(Number.isFinite)
  if(xs.length&&ys.length){
   const minX=xs.reduce((a,b)=>Math.min(a,b),Infinity),maxX=xs.reduce((a,b)=>Math.max(a,b),-Infinity),minY=props.view==='vertical'?0:ys.reduce((a,b)=>Math.min(a,b),Infinity),maxY=ys.reduce((a,b)=>Math.max(a,b),-Infinity)
   const w=Math.max(80,el.value.clientWidth-layout.margin.l-layout.margin.r),h=Math.max(80,el.value.clientHeight-layout.margin.t-layout.margin.b)
   const unit=Math.max((maxX-minX)/w,(maxY-minY)/h,1e-5)*1.08,cx=(minX+maxX)/2,cy=(minY+maxY)/2
   layout.xaxis={...layout.xaxis,range:[cx-unit*w/2,cx+unit*w/2],autorange:false}
   layout.yaxis={...layout.yaxis,scaleanchor:'x',constrain:'range',range:props.view==='vertical'?[unit*h,0]:[cy-unit*h/2,cy+unit*h/2],autorange:false}
   layout.yaxis2={...layout.yaxis2,range:[...layout.yaxis.range],autorange:false}
  }
 }
 trajectoryPlotUnits(traces,layout,configForm.algorithmDefaults.quantityUnits||{})
 if(largeScene.value)traces=batchNeighborTraces(traces)
 fullView=JSON.parse(JSON.stringify({xaxis:layout.xaxis,yaxis:layout.yaxis,yaxis2:layout.yaxis2}));
 const identity=JSON.stringify([props.view,props.view==='vertical'?props.azimuth:null,reference?.wellbore_id||reference?.id,reference?.reference?.crs,configForm.algorithmDefaults.quantityUnits])
 if(identity===renderedIdentity&&el.value._fullLayout){
  layout.meta=el.value.layout?.meta
  layout.dragmode=el.value.layout?.dragmode??defaultCartesianDragMode
  if(props.view==='3d')layout.scene.dragmode=el.value.layout?.scene?.dragmode??defaultSceneDragMode
  if(props.view==='3d'){const camera=renderedCamera();if(camera){currentCamera=camera;layout.scene.camera=camera}for(const axis of ['xaxis','yaxis','zaxis']){const previous=el.value.layout?.scene?.[axis];if(previous?.autorange===false&&previous.range)layout.scene[axis]={...layout.scene[axis],range:[...previous.range],autorange:false}}}
  else for(const axis of ['xaxis','yaxis','yaxis2']){const previous=el.value.layout?.[axis];if(previous?.range){layout[axis]={...layout[axis],range:[...previous.range],autorange:false}}}
 }
 const previousScene=el.value._fullLayout?.scene
 const hadVisibleTrajectory=el.value.data?.some(trace=>trace._role&&trace.visible!==false&&trace.visible!=='legendonly')
 const previousViewport=props.view==='3d'&&identity===renderedIdentity&&previousScene&&hadVisibleTrajectory&&visibleTrajectories.value.length?viewportFromCamera(renderedCamera()||currentCamera,sceneViewportRanges(previousScene).map(range=>range.map(canonical)),previousScene.aspectratio,el.value._fullLayout._size):null
 const target=el.value;applyingLink++;try{
 // A WebGL pick belongs to the previous trace buffers. Clear it before
 // replacing/batching lines, otherwise Plotly can read a removed point while
 // the pointer is still over the scene.
 const selection=target._fullLayout?.scene?._scene?.glplot?.selection
 if(selection)selection.object=null
 if(target._fullLayout)P.Fx?.unhover(target)
 await P.react(target,traces,layout,{...plotConfig,doubleClick:false,modeBarButtons:modeBarButtons(),toImageButtonOptions:{...plotConfig.toImageButtonOptions,format:props.view==='3d'?'png':'svg'}});if(disposed||n!==serial||!target.isConnected){P.purge(target);return}
 if(previousViewport){const scene=target._fullLayout.scene;currentCamera=cameraFromViewport(previousViewport,renderedCamera()||currentCamera,sceneViewportRanges(scene).map(range=>range.map(canonical)),scene.aspectratio,target._fullLayout._size);await quietRelayout({'scene.camera':currentCamera})}
 // React can replace scene bounds even when this chart published the window.
 // Reapply that window after redraws, including hidden-to-visible transitions.
 renderedIdentity=identity;await focusSelection();if(!props.selection||link?.state.value?.selection_key===selectionKey())await applyLinkedView(link?.state.value,true);target.removeAllListeners?.('plotly_relayout');target.removeAllListeners?.('plotly_relayouting');target.on('plotly_relayout',event=>{if(applyingLink)return;clearTimeout(linkTimer);cameraChanged(event);clearTimeout(cameraTimer);publishCamera();publishViewport(event);if(props.view==='3d'&&event['scene.camera']){clearTimeout(cameraSettleTimer);cameraSettleTimer=setTimeout(()=>{if(disposed||applyingLink)return;pendingCamera=renderedCamera();publishCamera();publishViewport({'scene.camera':currentCamera})},150)}});target.on('plotly_relayouting',event=>{if(applyingLink)return;cameraChanged(event);clearTimeout(linkTimer);linkTimer=setTimeout(()=>publishViewport(event),70)});
 target.removeAllListeners?.('plotly_legendclick');target.removeAllListeners?.('plotly_legenddoubleclick');
 const change=(event,isolate)=>{const ids=traces[event.curveNumber]?._trajectoryIds;if(ids?.length){emit('visibility-change',legendVisibility(props.hidden,ids,isolate,props.trajectories.map((t,i)=>String(t.id??i))));return false}};
 // Picking is opt-in for the original-design target dialog. Ordinary plots
 // retain their existing camera/gesture behavior.
 target.removeAllListeners?.('plotly_click');
 if(props.selectable)target.on('plotly_click',event=>{
   const hit=event.points?.[0],trace=hit&&traces[hit.curveNumber]
   const track=trace?._trajectoryIds?.length===1?props.trajectories.find((t,i)=>String(t.id??i)===trace._trajectoryIds[0]&&t.kind==='DESIGN'):null
   const md=hit?.customdata?.[6]
   if(!track||md==null)return
   const station=track.points.find(p=>Number(p.md)===Number(md))
   if(station)emit('point-select',{station,surveyVersionId:track.survey_version_id})
 })
 target.on('plotly_legendclick',event=>change(event,false));target.on('plotly_legenddoubleclick',event=>change(event,true));error.value=''}catch(e){if(!disposed)error.value='图形加载失败：'+e.message}finally{applyingLink--}
 if(props.view==='3d'&&link&&!link.state.value&&visibleTrajectories.value.length)publishViewport({'scene.camera':renderedCamera()})
}
async function exportImage(format='png'){if(!P||!el.value)throw Error('轨迹图尚未生成');await P.downloadImage(el.value,{format,filename:props.view==='vertical'?'轨迹垂直投影':props.view==='horizontal'?'轨迹水平投影':'轨迹三维视图',width:1400,height:1000})}
async function imageData(format='png',options={}){if(!P||!el.value)throw Error('轨迹图尚未生成');if(options.collisionReport&&props.view==='horizontal')return collisionReportImage(P,el.value,{horizontal:true});return P.toImage(el.value,{format,width:1400,height:1000})}
const focusPoint=computed(()=>referenceFocusPoint(props.trajectories))
function modeBarButtons(){
 const focus={name:'聚焦局部',icon:{width:1000,height:1000,path:'M400 0H0V400H100V100H400ZM600 0H1000V400H900V100H600ZM0 600V1000H400V900H100V600ZM1000 600V1000H600V900H900V600ZM400 400H600V600H400Z'},click:focusCurrent}
 const reset={name:'重置全井视图',icon:P.Icons.home||P.Icons.autoscale,click:resetFullView}
 const mode=(name,value,icon)=>dragModeButton(P,name,value,icon,setCameraMode)
 return props.view==='3d'?[['toImage'],[mode('缩放','zoom','zoombox'),mode('平移','pan','pan'),mode('自由旋转','orbit','3d_rotate'),mode('水平旋转','turntable','z-axis'),focus,reset]]:[['toImage'],[...cartesianDragButtons(P),'zoomIn2d','zoomOut2d',focus,reset]]
}
async function setCameraMode(mode){
 if(!P||disposed||!el.value?._fullLayout)return
 // Mode changes rebuild the scene from the public layout. Include the camera
 // actually displayed by WebGL so a preceding pan/zoom cannot be rolled back.
 currentCamera=JSON.parse(JSON.stringify(renderedCamera()||currentCamera))
 await quietRelayout({'scene.camera':currentCamera,'scene.dragmode':mode??defaultSceneDragMode,dragmode:mode&&mode!=='pan'?'zoom':defaultCartesianDragMode,meta:{...el.value.layout?.meta,dragTool:mode}})
 pendingCamera=currentCamera;publishCamera();publishViewport({'scene.camera':currentCamera},true)
}
function centeredCamera(){
 const c=JSON.parse(JSON.stringify(renderedCamera()||currentCamera))
 for(const a of ['x','y','z'])c.eye[a]-=c.center?.[a]||0
 const factor=Math.hypot(2,2,1.2)/Math.max(Math.hypot(c.eye.x,c.eye.y,c.eye.z),1e-8)
 for(const axis of ['x','y','z'])c.eye[axis]*=factor
 c.center={x:0,y:0,z:0};return c
}
function selectionReference(){return visibleTrajectories.value.find(t=>trajectoryCategory(t).role==='REFERENCE'&&(props.selection?.reference_survey_version_id==null||String(t.survey_version_id)===String(props.selection.reference_survey_version_id)))}
let lastSelectionFocus=''
async function quietRelayout(update){
 clearTimeout(linkTimer);clearTimeout(cameraTimer);clearTimeout(cameraSettleTimer);cameraTimer=null;pendingCamera=null
 applyingLink++
 try{await P.relayout(el.value,update)}finally{applyingLink--}
}
async function focusSelection(){
 const selection=props.selection
 if(!selection||!selectionReference()){lastSelectionFocus='';return}
 const identity=JSON.stringify([selection.pair_key,selection.md,props.view,configForm.algorithmDefaults.quantityUnits])
 if(lastSelectionFocus===identity||!P||!el.value?._fullLayout)return
 const ref=scanPoint(selection.reference||selection.reference_point),neighbor=scanPoint(selection.neighbor||selection.neighbor_point)
 if(!ref)return
 const track=props.trajectories.find(t=>trajectoryCategory(t).role==='REFERENCE'),first=point(track?.points?.[0]||{}),frame=track?.reference||{}
 const n0=frame.wellhead_north??frame.origin_north??first.north??0,e0=frame.wellhead_east??frame.origin_east??first.east??0,a=props.azimuth*Math.PI/180
 const display=v=>displayQuantity(v,'length',configForm.algorithmDefaults.quantityUnits||{}),points=[ref,neighbor].filter(Boolean)
 const coords=points.map(p=>{const n=display(p.north-n0),e=display(p.east-e0),d=display(p.tvd);return props.view==='horizontal'?[e,n]:props.view==='vertical'?[n*Math.cos(a)+e*Math.sin(a),d]:[n,e,d]})
 const padding=display(Math.max(25,Number(selection.safety_radius||0)*1.5)),range=i=>paddedRange(coords.map(p=>p[i]),padding,props.view==='3d'?i===2:props.view==='vertical'&&i===1)
 lastSelectionFocus=identity
 if(props.view==='3d'){const camera=centeredCamera();currentCamera=camera;await quietRelayout({'scene.xaxis.range':range(0),'scene.yaxis.range':range(1),'scene.zaxis.range':range(2),'scene.xaxis.autorange':false,'scene.yaxis.autorange':false,'scene.zaxis.autorange':false,'scene.camera':camera})}
 else await quietRelayout({'xaxis.range':range(0),'yaxis.range':range(1),'yaxis2.range':range(1),'xaxis.autorange':false,'yaxis.autorange':false,'yaxis2.autorange':false})
}
async function focusCurrent(localOnly=false){
 if(link&&localOnly!==true){link.publish({source:linkSource,action:'focus'});return focusCurrent(true)}
 if(!P||!el.value?._fullLayout)return
 const local=localFocusPoints(props.trajectories)
 if(!local.length)return
 const reference=props.trajectories.find(t=>trajectoryCategory(t).role==='REFERENCE')
 const first=point(reference?.points?.[0]||{}),frame=reference?.reference||{}
 const units=configForm.algorithmDefaults.quantityUnits||{},display=v=>displayQuantity(v,'length',units)
 const n0=frame.wellhead_north??frame.origin_north??first.north??0,e0=frame.wellhead_east??frame.origin_east??first.east??0
 const a=props.azimuth*Math.PI/180
 const coords=local.map(p=>{const n=display(p.north-n0),e=display(p.east-e0),d=display(p.tvd);return props.view==='horizontal'?[e,n]:props.view==='vertical'?[n*Math.cos(a)+e*Math.sin(a),d]:[n,e,d]})
 const range=axis=>paddedRange(coords.map(p=>p[axis]),display(25),props.view==='3d'?axis===2:props.view==='vertical'&&axis===1)
 if(props.view==='3d'){
  const camera=centeredCamera();currentCamera=camera
  await quietRelayout({'scene.xaxis.range':range(0),'scene.yaxis.range':range(1),'scene.zaxis.range':range(2),'scene.xaxis.autorange':false,'scene.yaxis.autorange':false,'scene.zaxis.autorange':false,'scene.camera':camera})
  publishViewport({'scene.camera':camera},true)
 }else await quietRelayout({'xaxis.range':range(0),'yaxis.range':range(1),'yaxis2.range':range(1),'xaxis.autorange':false,'yaxis.autorange':false,'yaxis2.autorange':false})
}
async function resetFullView(localOnly=false){
 if(link&&localOnly!==true){link.publish({source:linkSource,action:'reset'});return resetFullView(true)}
 if(!P||!el.value?._fullLayout)return
 if(props.view==='3d'){
  const camera=centeredCamera();currentCamera=camera
  await quietRelayout({'scene.xaxis.autorange':true,'scene.yaxis.autorange':true,'scene.zaxis.autorange':'reversed','scene.camera':camera})
  publishViewport({'scene.camera':camera},true)
 }else if(fullView)await quietRelayout({'xaxis.range':fullView.xaxis.range,'yaxis.range':fullView.yaxis.range,'yaxis2.range':fullView.yaxis2.range})
}
function selectionKey(){return JSON.stringify([props.selection?.pair_key,props.selection?.md,props.selection?.reference_survey_version_id])}
function canonical(v){return Number(v)/displayQuantity(1,'length',configForm.algorithmDefaults.quantityUnits||{})}
function display(v){return displayQuantity(v,'length',configForm.algorithmDefaults.quantityUnits||{})}
function initialViewport(){
 const track=props.trajectories.find(t=>trajectoryCategory(t).role==='REFERENCE'),first=point(track?.points?.[0]||{}),frame=track?.reference||{}
 const n0=frame.wellhead_north??frame.origin_north??first.north??0,e0=frame.wellhead_east??frame.origin_east??first.east??0
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity]
 for(const t of visibleTrajectories.value)for(const p of t.points||[]){const q=point(p);for(const [i,v]of [q.north-n0,q.east-e0,q.tvd].entries())if(Number.isFinite(v)){min[i]=Math.min(min[i],v);max[i]=Math.max(max[i],v)}}
 return {center:min.map((v,i)=>Number.isFinite(v)?(v+max[i])/2:0)}
}
function publishViewport(event,explicit=false){
 if(!link||(!explicit&&applyingLink)||!el.value?._fullLayout)return
 let viewport,camera
 if(props.view==='3d'){
  camera=renderedCamera()||event['scene.camera'];if(!event['scene.camera']||!camera)return
  const scene=el.value._fullLayout.scene
  const ranges=sceneViewportRanges(scene).map(range=>range.map(canonical))
  viewport=viewportFromCamera(camera,ranges,scene.aspectratio,el.value._fullLayout._size)
 }else{
  if(!Object.keys(event).some(k=>/^[xy]axis.*(range|autorange)/.test(k)))return
  viewport=viewportFromProjection(props.view,el.value._fullLayout.xaxis.range.map(canonical),el.value._fullLayout.yaxis.range.map(canonical),props.azimuth,link.state.value?.viewport||initialViewport(),el.value._fullLayout._size)
 }
 link.publish({source:linkSource,selection_key:selectionKey(),viewport,camera:camera||link.state.value?.camera,azimuth:camera?sectionAzimuth(camera,props.azimuth):(link.state.value?.azimuth??props.azimuth),view:props.view,ranges:props.view==='3d'?sceneViewportRanges(el.value._fullLayout.scene).map(range=>range.map(canonical)):undefined})
}
async function applyLinkedView(message,resized=false){
 if(!message||(!resized&&message.source===linkSource)||!P||disposed||!el.value?._fullLayout||!visibleTrajectories.value.length)return
 clearTimeout(linkTimer);clearTimeout(cameraTimer);clearTimeout(cameraSettleTimer);cameraTimer=null;pendingCamera=null
 applyingLink++
 try{
  if(message.action==='focus'){await focusCurrent(true);return}
  if(message.action==='reset'){await resetFullView(true);return}
  if(!message.viewport)return
  const update={}
  if(props.view==='3d'){
   const scene=el.value._fullLayout.scene,ranges=sceneViewportRanges(scene).map(range=>range.map(canonical))
   const basis=!resized&&message.view==='3d'&&message.camera?message.camera:renderedCamera()||currentCamera
   const camera=cameraFromViewport(message.viewport,basis,ranges,scene.aspectratio,el.value._fullLayout._size)
   currentCamera=camera;update['scene.camera']=camera
  }else{
   const ranges=projectionViewport(props.view,message.viewport,props.view==='vertical'?(message.azimuth??props.azimuth):props.azimuth,el.value._fullLayout._size)
   update['xaxis.range']=ranges.x.map(display);update['yaxis.range']=ranges.y.map(display);update['yaxis2.range']=ranges.y.map(display)
   update['xaxis.autorange']=update['yaxis.autorange']=update['yaxis2.autorange']=false
  }
  await P.relayout(el.value,update)
  if(props.view!=='3d')for(let attempt=0;attempt<3;attempt++){
   const layout=el.value._fullLayout,ranges=projectionViewport(props.view,message.viewport,props.view==='vertical'?(message.azimuth??props.azimuth):props.azimuth,layout._size)
   const x=ranges.x.map(display),y=ranges.y.map(display)
   if(x.every((v,i)=>Math.abs(v-layout.xaxis.range[i])<1e-8)&&y.every((v,i)=>Math.abs(v-layout.yaxis.range[i])<1e-8))break
   await P.relayout(el.value,{'xaxis.range':x,'yaxis.range':y,'yaxis2.range':y})
  }
 }finally{applyingLink--}
}
const linkRenderer=createPlotScheduler(()=>applyLinkedView(link?.state.value),{onError:e=>{if(!disposed)error.value='视图联动失败：'+e.message}})
watch(()=>link?.state.value,()=>linkRenderer.request())
function captureView(){const layout=el.value?.layout;return layout?JSON.parse(JSON.stringify({camera:renderedCamera()||layout.scene?.camera,xRange:layout.xaxis?.range,yRange:layout.yaxis?.range,frame:{width:el.value.parentElement.clientWidth,height:el.value.parentElement.clientHeight}})):null}
async function restoreView(saved){if(!saved||!P||!el.value)return;if(saved.frame&&props.view!=='3d'){const frame=el.value.parentElement;frame.style.width=`${Math.max(240,saved.frame.width)}px`;frame.style.height=`${Math.max(320,saved.frame.height)}px`;await P.Plots.resize(el.value)}const update=props.view==='3d'?{'scene.camera':saved.camera}:{'xaxis.range':saved.xRange,'yaxis.range':saved.yRange,'yaxis2.range':saved.yRange};P.relayout(el.value,update)}
defineExpose({focusCurrent,resetFullView,exportImage,imageData,captureView,restoreView,whenRendered:async()=>{await renderer.whenIdle();await linkRenderer.whenIdle()},resize:()=>P?.Plots.resize(el.value)})
watch(()=>[props.trajectories,props.view,props.markers,props.showTargets,props.showStartPoint,props.grid,props.legend,props.hidden,props.targetMds,props.targetPoints,props.nearestPair,props.riskSegments,props.selection,appearance.preferences,appearance.engineeringStyles],renderer.request)
watch(()=>props.azimuth,value=>{if(props.view!=='3d'){renderer.request();return}if(lastCameraAzimuth!==null&&sameAzimuth(value,lastCameraAzimuth))return;clearTimeout(cameraTimer);cameraTimer=null;pendingCamera=null;currentCamera=cameraAtAzimuth(value,currentCamera);if(P&&el.value?._fullLayout)P.relayout(el.value,{'scene.camera':currentCamera})})
watch(()=>props.camera,async camera=>{if(!camera||props.view!=='3d'||JSON.stringify(camera)===JSON.stringify(currentCamera))return;currentCamera=camera;if(P&&el.value?._fullLayout){applyingLink++;try{await P.relayout(el.value,{'scene.camera':camera})}finally{applyingLink--}}})
let resizeFrame,wheelFrame,wheelUntil=0,wheelCamera=''
function syncWheelCamera(){
 if(props.view!=='3d'||disposed)return
 wheelUntil=performance.now()+250
 if(wheelFrame)return
 const tick=()=>{
  wheelFrame=null
  if(disposed||!el.value?._fullLayout)return
  const camera=renderedCamera(),key=JSON.stringify(camera)
  if(camera&&!applyingLink&&key!==wheelCamera){wheelCamera=key;pendingCamera=camera;publishCamera();publishViewport({'scene.camera':camera})}
  if(performance.now()<wheelUntil)wheelFrame=requestAnimationFrame(tick)
 }
 wheelFrame=requestAnimationFrame(tick)
}
function requestResize(){
 cancelAnimationFrame(resizeFrame)
 resizeFrame=requestAnimationFrame(async()=>{
  if(disposed||!el.value?._fullLayout)return
  const layout=el.value._fullLayout
  if(Math.abs(layout.width-el.value.clientWidth)<1&&Math.abs(layout.height-el.value.clientHeight)<1)return
  try{await P.Plots.resize(el.value);await applyLinkedView(link?.state.value,true)}catch(e){if(!disposed)error.value='图形调整失败：'+e.message}
 })
}
function releasePlot(){const displayedCamera=renderedCamera();if(displayedCamera)pendingCamera=JSON.parse(JSON.stringify(displayedCamera));if(pendingCamera&&!disposed)publishCamera();clearTimeout(cameraTimer);clearTimeout(linkTimer);clearTimeout(cameraSettleTimer);cameraTimer=null;cancelAnimationFrame(resizeFrame);cancelAnimationFrame(wheelFrame);wheelFrame=null;disposed=true;serial++;observer?.disconnect();theme?.disconnect();if(P&&el.value?._fullLayout)P.purge(el.value)}
onMounted(()=>{el.value.addEventListener('wheel',syncWheelCamera,{passive:true});renderer.request();observer=new ResizeObserver(()=>{if(P&&el.value?.clientWidth)requestResize()});observer.observe(el.value);theme=new MutationObserver(renderer.request);theme.observe(document.documentElement,{attributes:true,attributeFilter:['class','style']})})
onActivated(()=>{disposed=false;if(el.value)observer?.observe(el.value);theme?.observe(document.documentElement,{attributes:true,attributeFilter:['class','style']});renderer.request()})
onDeactivated(releasePlot)
onBeforeUnmount(()=>{el.value?.removeEventListener('wheel',syncWheelCamera);renderer.dispose();linkRenderer.dispose();releasePlot()})
</script>
<style scoped>
.trajectory-plot{position:relative;width:100%;height:100%;min-width:0;min-height:220px;overflow:hidden}.plot-canvas{width:100%;height:100%;min-width:0}.plot-canvas :deep(.scrollbar){display:none!important;opacity:0!important}.el-empty{position:absolute;inset:0;pointer-events:none}.plot-error{position:absolute;bottom:10px;color:var(--el-color-danger);padding:12px}</style>
