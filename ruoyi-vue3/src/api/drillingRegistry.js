import request from '@/utils/request'
const root=p=>`/api/drilling/well-groups/${p}/registry`
export const registry=(p,path,method='get',data,params,options={})=>request({url:root(p)+path,method,data,params,timeout:path==='/engine-confirmation'?20000:240000,...options})
export const listWellbores=(p,options={})=>registry(p,'/wellbores','get',undefined,undefined,options)
export const boreVersions=(p,b,kind,options={})=>registry(p,`/wellbores/${b}/versions`,'get',undefined,{kind},options)
export const boreTrajectoryUncertainty=(p,b)=>registry(p,`/wellbores/${b}/trajectory-uncertainty`)
export const saveBoreTrajectoryUncertainty=(p,b,data)=>registry(p,`/wellbores/${b}/trajectory-uncertainty`,'put',data)
export const trajectoryVersion=(p,v,viewReferenceId,options={})=>registry(p,`/versions/${v}`,'get',undefined,{viewReferenceId,viewStep:10,alignStations:options.alignStations||undefined},options)
export const trajectoryInterpolation=(p,v,params)=>registry(p,`/versions/${v}/interpolation`,'get',undefined,params)
export const boreNeighbors=(p,b,options={})=>registry(p,`/wellbores/${b}/neighbors`,'get',undefined,undefined,options)
export const activateTrajectoryVersion=(p,v,expectedCurrentVersionId)=>registry(p,`/versions/${v}/activate`,'put',{expectedCurrentVersionId})
export const saveTrajectoryStations=(p,v,stations,note='',options={})=>registry(p,`/versions/${v}/stations`,'post',{stations,note,...options})
export const saveDesignStations=saveTrajectoryStations
export const compareTrajectoryVersions=(p,from,to)=>registry(p,`/versions/${from}/compare`,'get',undefined,{otherId:to})
function sourceUploadData(data,association={}){for(const key of ['nodeId','wellboreId','documentRole','trajectoryKind','documentId','expectedEditionNo','displayName','deferTrajectory','sourcePath']){const value=association[key];if(value!=null&&value!=='')data.append(key,value)}return data}
export const uploadSurveySource=(p,file,association={},options={})=>{const data=new FormData();data.append('file',file);sourceUploadData(data,association);return request({url:root(p)+'/sources',method:'post',data,headers:{'Content-Type':undefined,repeatSubmit:false},timeout:660000,silentError:options.silentError===true})}
export const sourceExtractions=(p,s)=>registry(p,`/sources/${s}/extractions`)
export const sourceReview=(p,s,summary=false)=>registry(p,`/sources/${s}/${summary?'review-summary':'review'}`)
export const confirmSourceReview=(p,s,data,summary=false)=>registry(p,`/sources/${s}/${summary?'review-summary':'review'}`,'put',data)
export const previewSurveyRevision=(p,e,data)=>registry(p,`/extractions/${e}/preview`,'post',data)
export const commitSurveyRevision=(p,e,data)=>registry(p,`/extractions/${e}/commit`,'post',data)
export const engineToolParameters=name=>request({url:'/api/algorithm/engine/tool-parameters',params:{name}})
export const engineCatalog=()=>request({url:'/api/algorithm/engine/catalog'})
export const downloadBlob=(blob,name)=>{const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name||'工程资料';a.style.display='none';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}
export function surveyInput(version){const rows=version?.stations||[];const p=rows[0]||{};return {origin_north:Number(p.north||0),origin_east:Number(p.east||0),origin_tvd:Number(p.tvd||0),stations:rows.map(r=>({md:Number(r.md),inclination:Number(r.inclination),azimuth:Number(r.azimuth)}))}}
export const exportReduction=(p,v)=>request({url:`${root(p)}/versions/${v}/reduction-export`,method:'get',responseType:'blob'})
const historyType=type=>type==='anticollision'?'COLLISION':type==='next-control'?'NEXT_CONTROL':type.toUpperCase()
export const taskHistory=(p,type,wellboreId,pagination={},options={})=>request({url:`${root(p)}/wellbores/${wellboreId}/task-history/${historyType(type)}`,method:'get',params:{pageNum:1,pageSize:20,...pagination},timeout:120000,silentError:true,...options})
export const taskHistoryDetail=(p,key,wellboreId,options={})=>request({url:`${root(p)}/wellbores/${wellboreId}/task-history/${historyType(key.split(':')[0])}/${encodeURIComponent(key)}`,timeout:120000,silentError:true,...options})
export const downloadSourceOriginal=(p,s)=>request({url:`${root(p)}/sources/${s}/original`,method:'get',responseType:'blob'})
export const exportTrajectorySource=(p,v,mode='PATCHED',tableRole='',format='SOURCE',schema='CANONICAL')=>request({url:`${root(p)}/versions/${v}/source-export`,method:'get',params:{mode,tableRole,format,schema},responseType:'blob',timeout:240000})
export const uploadSourceBatch=(p,files,association={})=>{const data=new FormData();files.forEach(f=>data.append('files',f));data.append('sourcePaths',JSON.stringify(files.map(f=>f.webkitRelativePath||f.name)));sourceUploadData(data,association);return request({url:root(p)+'/sources/batch',method:'post',data,headers:{'Content-Type':undefined,repeatSubmit:false},timeout:600000})}
export const cleanedSourceData=(p,s,params={})=>registry(p,`/sources/${s}/cleaned-data`,'get',undefined,params)
export function renameParsedTarget(wellGroupId,sourceId,index,name){return request({url:`/api/drilling/well-groups/${wellGroupId}/registry/sources/${sourceId}/cleaned-data/targets/${index}/name`,method:'put',data:{name}})}
export function updateParsedRow(wellGroupId,sourceId,dataset,index,fields){return request({url:`/api/drilling/well-groups/${wellGroupId}/registry/sources/${sourceId}/cleaned-data/rows/${encodeURIComponent(dataset)}/${index}`,method:'put',data:fields})}
export function deleteParsedRow(wellGroupId,sourceId,dataset,index){return request({url:`/api/drilling/well-groups/${wellGroupId}/registry/sources/${sourceId}/cleaned-data/rows/${encodeURIComponent(dataset)}/${index}`,method:'delete'})}
