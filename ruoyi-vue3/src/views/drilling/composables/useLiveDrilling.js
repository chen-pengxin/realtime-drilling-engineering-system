import {selectedWellbore} from '@/utils/engineeringSelection'
import {trajectoryIdentity,wellboreName} from '@/utils/wellboreHierarchy'
import { computed, ref, shallowRef } from 'vue'
import request from '@/utils/request'
import {ensureCollision} from '@/api/drillingAutomation'
import {readNeighborTrajectory} from '@/api/drillingNeighborTrajectories'
import {retryDrillingRead} from '@/utils/retryDrillingRead'
import { listWellbores, boreNeighbors, boreVersions, trajectoryVersion, registry } from '@/api/drillingRegistry'
import { listTargets } from '@/api/engineeringLibrary'
import { predictedNetworkRisk } from '@/utils/realtimeCollision'
import {evaluationNotice,collisionFailureNotice} from '@/utils/collisionRiskDisplay'
import {trajectoryColors} from '@/utils/trajectoryColors'
import { neighborEvaluationMessage } from '@/utils/neighborEvaluationMessage'
import { isEvaluationNeighbor, hasIncompatibleNeighborSelection } from '@/utils/neighborSelection'
import { liveWellboresForWellGroup, liveRequestMessage, incompatibleNeighborNotice } from '@/utils/liveDrillingSelection'
import { useDrillingContext } from './useDrillingContext'
import { bindTrajectoryTargets } from '@/utils/trajectoryTargets'
import {evaluationTrajectoryKind,isDrillingTarget} from '@/utils/drillingTarget'

// One live snapshot is shared by the dashboard, ingest page and layout monitor.
// Results from an earlier field/request may never overwrite the current one.
const bores=ref([]),boreId=ref(null),detail=shallowRef(null),mwd=shallowRef(null),designDetail=shallowRef(null),designTargets=ref([]),neighborDetails=shallowRef([]),network=shallowRef(null),prediction=shallowRef(null),futureRisk=ref(null),loading=ref(false),error=ref(''),refreshedAt=ref(null),refreshLatencyMs=ref(null)
const configuration=ref(null)
const neighborNotice=ref('')
let sequence=0,pending,lastScanKey='',selectedWellGroup=null
const trajectoryCache=new Map()
async function cachedTrajectory(field,version,reference,options,force=false,read=()=>trajectoryVersion(field,version,reference,options)){
 const key=[field,version,reference||''].join(':')
 if(force)trajectoryCache.delete(key)
 if(!trajectoryCache.has(key)){
  const request=read().catch(error=>{trajectoryCache.delete(key);throw error})
  trajectoryCache.set(key,request)
  if(trajectoryCache.size>64)trajectoryCache.delete(trajectoryCache.keys().next().value)
 }
 return trajectoryCache.get(key)
}
const bore=computed(()=>bores.value.find(b=>Number(b.wellbore_id)===Number(boreId.value)))
const latest=computed(()=>{const station=detail.value?.stations?.at(-1)||{};const values=mwd.value?.values&&typeof mwd.value.values==='object'?mwd.value.values:{};const raw=values.raw&&typeof values.raw==='object'?values.raw:{};return {...raw,...values,...station,md:station.md??values.md??raw.md}})
const trajectories=computed(()=>[
  ...(detail.value?.stations?.length?[{...trajectoryIdentity(bore.value),id:'actual',kind:'ACTUAL',reference:detail.value.reference,focusPoint:latest.value,label:`${bore.value?.well_code||'正钻井'} / ${wellboreName(bore.value)}`,points:detail.value.plot_stations||detail.value.stations,color:trajectoryColors.ACTUAL}]:[]),
  ...(designDetail.value?.stations?.length?[{...trajectoryIdentity(bore.value),id:detail.value?'design':'planned-design',kind:'DESIGN',reference:designDetail.value.reference,focusPoint:designDetail.value.stations.at(-1),targetPoints:designTargets.value,label:detail.value?'原始设计方案':'待钻设计轨迹',versionLabel:`v${designDetail.value.version_no}`,points:designDetail.value.plot_stations||designDetail.value.stations,color:trajectoryColors.DESIGN}]:[]),
  // Only a successful trained-model response gets a future visual line.
  // Missing or failed inference leaves the future portion empty and keeps
  // the evaluation on the measured version.
  ...(prediction.value?.source==='TRAINED_MODEL'&&prediction.value?.point&&latest.value?[{...trajectoryIdentity(bore.value),id:'forecast',kind:'PREDICTED',label:'模型预测延伸',dash:true,points:[latest.value,...(prediction.value.points||[prediction.value.point])],color:trajectoryColors.PREDICTED}]:[]),
  ...neighborDetails.value.map(v=>({...trajectoryIdentity(v),id:`neighbor-${v.survey_version_id}`,kind:'NEIGHBOR',survey_version_id:v.survey_version_id,trajectory_kind:v.trajectory_kind||'ACTUAL',label:`${v.well_code||v.well_id} / ${v.wellbore_name||v.wellbore_id}`,versionLabel:`v${v.version_no}`,points:v.plot_stations||v.stations,color:trajectoryColors.NEIGHBOR}))
])

export function clearLiveDrilling(){trajectoryCache.clear();sequence++;pending=null;lastScanKey='';loading.value=false;bores.value=[];boreId.value=null;useDrillingContext().liveWellboreId.value=null;detail.value=null;designDetail.value=null;mwd.value=null;designTargets.value=[];neighborDetails.value=[];network.value=null;prediction.value=null;futureRisk.value=null;configuration.value=null;error.value='';neighborNotice.value='';refreshedAt.value=null;refreshLatencyMs.value=null}

export async function selectLiveBore(id){
  const p=useDrillingContext().wellGroupId.value
  if(p&&id)localStorage.setItem(`drilling.liveBoreId.${p}`,String(id))
  if(Number(id)!==Number(boreId.value)){sequence++;pending=null;lastScanKey='';detail.value=null;designDetail.value=null;designTargets.value=[];neighborDetails.value=[];network.value=null;prediction.value=null;futureRisk.value=null;neighborNotice.value='';boreId.value=id}
  return refreshLiveDrilling({force:true})
}

export function refreshLiveDrilling({force=false,wellboreId,incrementalFrom,incrementalTo}={}){
  const ctx=useDrillingContext(),p=ctx.wellGroupId.value
  if(!p)return Promise.resolve()
  if(selectedWellGroup!==p){clearLiveDrilling();selectedWellGroup=p}
  if(pending)return pending.then(()=>refreshLiveDrilling({force,wellboreId,incrementalFrom,incrementalTo}))
  const selection=Number(wellboreId||ctx.selectedWellboreId.value||0)
  const n=++sequence,valid=()=>n===sequence&&p===ctx.wellGroupId.value&&Number(wellboreId||ctx.selectedWellboreId.value||0)===selection,startedAt=performance.now()
  loading.value=true
  const operation=(async()=>{
    try{
      // Background refresh errors belong to the live view. A late response
      // must not raise a global toast on the directory after navigation.
      const silent={silentError:true}
      const rows=await listWellbores(p,silent)
      if(!valid())return
      const ownedRows=liveWellboresForWellGroup(rows,p)
      if(JSON.stringify(bores.value)!==JSON.stringify(ownedRows))bores.value=ownedRows
      const chosen=selectedWellbore(ownedRows,wellboreId||ctx.selectedWellboreId.value,p)
      if(Number(chosen?.wellbore_id)!==Number(boreId.value)){
        detail.value=null;mwd.value=null;designDetail.value=null;designTargets.value=[];neighborDetails.value=[];network.value=null;prediction.value=null;futureRisk.value=null;neighborNotice.value='';lastScanKey=''
      }
      boreId.value=chosen?.wellbore_id
      if(chosen)localStorage.setItem(`drilling.liveBoreId.${p}`,String(chosen.wellbore_id))
      ctx.liveWellboreId.value=chosen?.wellbore_id||null
      if(!chosen){error.value='';return}
      const kind=evaluationTrajectoryKind(chosen),referenceId=kind==='DESIGN'?chosen?.design_version_id:chosen?.actual_version_id
      if(!referenceId){detail.value=null;network.value=null;error.value='当前井眼没有可用的实钻或设计轨迹版本';return}
      const settled=promise=>promise.then(value=>({value}),error=>({error}))
      const mwdRequest=settled(request({url:`/api/drilling/well-groups/${p}/mwd/latest`,params:{wellboreId:chosen.wellbore_id},silentError:true}))
      const linksRequest=settled(retryDrillingRead(()=>boreNeighbors(p,chosen.wellbore_id,silent),valid))
      const confirmationRequest=settled(registry(p,'/engine-confirmation','get',undefined,undefined,silent))
      const designVersionsRequest=kind==='ACTUAL'?settled(boreVersions(p,chosen.wellbore_id,'DESIGN',silent)):{value:[]}
      const designTargetsRequest=settled(listTargets(p,chosen.wellbore_id))
      const previousDetail=kind==='DESIGN'?designDetail.value:detail.value
      const reference=await cachedTrajectory(p,referenceId,undefined,silent)
      const mwdResult=await mwdRequest
      if(!valid())return
      mwd.value=mwdResult.error?null:mwdResult.value||null
      const changedVersion=Number(previousDetail?.survey_version_id)!==Number(reference.survey_version_id)
      const revisionSummary=reference.revision_summary||{}
      // Realtime connectors publish the affected MD window with the new
      // immutable version. Use it automatically when the caller did not
      // provide an explicit range, so a connector update never falls back to
      // a cold full-network scan.
      const calculatedIncrementalFrom=incrementalFrom??(changedVersion&&Number.isFinite(Number(revisionSummary.from_md))?Number(revisionSummary.from_md):undefined)
      const calculatedIncrementalTo=incrementalTo??(changedVersion&&Number.isFinite(Number(revisionSummary.to_md))?Number(revisionSummary.to_md):undefined)
      // Measured data remains visible even if neighbor discovery, coordinate
      // conversion or the evaluation configuration cannot be loaded.
      if(Number(detail.value?.survey_version_id)!==Number(reference.survey_version_id)){
        prediction.value=null;futureRisk.value=null;network.value=null
      }
      if(kind==='ACTUAL'&&Number(detail.value?.survey_version_id)!==Number(referenceId))detail.value=reference
      if(kind==='DESIGN')detail.value=null
      refreshedAt.value=new Date();error.value='';neighborNotice.value=''
      const [linksResult,confirmationResult,designVersionsResult,designTargetsResult]=await Promise.all([linksRequest,confirmationRequest,designVersionsRequest,designTargetsRequest])
      if(!valid())return
      const designVersion=(designVersionsResult.value||[]).find(v=>Number(v.is_active))||(designVersionsResult.value||[])[0]
      const loadedTargets=bindTrajectoryTargets('DESIGN',designTargetsResult.value||[])
      if(JSON.stringify(designTargets.value)!==JSON.stringify(loadedTargets))designTargets.value=loadedTargets
      if(kind==='DESIGN'){
        if(Number(designDetail.value?.survey_version_id)!==Number(referenceId))designDetail.value=reference
      }else if(designVersion){
        const designResponse=await settled(cachedTrajectory(p,designVersion.survey_version_id,reference.survey_version_id,silent))
        if(valid()&&designDetail.value!==designResponse.value)designDetail.value=designResponse.value||null
      }else designDetail.value=null
      if(!valid())return
      if(linksResult.error||confirmationResult.error){
        neighborDetails.value=[];network.value=null;futureRisk.value=null
        error.value=liveRequestMessage(linksResult.error||confirmationResult.error);return
      }
      const links=linksResult.value,confirmation=confirmationResult.value
      configuration.value=confirmation.configuration
      const selected=reference.quality_status!=='READY'?[]:links.filter(isEvaluationNeighbor)
      const neighborResults=await Promise.all(selected.map(async x=>settled(cachedTrajectory(p,x.survey_version_id,reference.survey_version_id,silent,false,()=>readNeighborTrajectory(p,x.survey_version_id,reference.survey_version_id,valid)).then(value=>({...x,...value})))))
      if(!valid())return
      const loadedNeighbors=neighborResults.filter(result=>!result.error).map(result=>result.value)
      if(changedVersion||JSON.stringify(neighborDetails.value.map(v=>[v.survey_version_id,v.label,v.wellbore_name]))!==JSON.stringify(loadedNeighbors.map(v=>[v.survey_version_id,v.label,v.wellbore_name])))neighborDetails.value=loadedNeighbors
      neighborNotice.value=incompatibleNeighborNotice(links)
      if(neighborResults.some(result=>result.error)){
        network.value=null;futureRisk.value=null;error.value='部分邻井轨迹读取失败，尚未完成防碰评价';return
      }
      if(hasIncompatibleNeighborSelection(links)){
        network.value=null;futureRisk.value=null;error.value='已选邻井坐标基准不一致，请调整邻井关系';return
      }
      if(kind==='DESIGN'){
        prediction.value=null;futureRisk.value=null
      }
      // The collision request must retain the complete measured history.  A
      // previous implementation sent only the optional prediction point,
      // which made a non-zero-MD survey look like an incomplete MD=0 history
      // to the native uncertainty model.
      const measuredStations=Array.isArray(reference.stations)?reference.stations:[]
      const lastMeasured=measuredStations.at(-1)
      // Preserve the last evaluation when unchanged inputs reuse its cache.
      if(reference.quality_status!=='READY'){error.value='当前版本不可用于防碰评价';return}
      {
        const saved=await retryDrillingRead(()=>request({url:`/api/drilling/well-groups/${p}/automation/latest`,params:{wellboreId:chosen.wellbore_id,includePredicted:kind==='ACTUAL',includeProfiles:false},silentError:true}),valid)
        if(!valid())return
        if(kind==='ACTUAL'&&isDrillingTarget(chosen)&&(['NOT_SCHEDULED','REVIEW_REQUIRED'].includes(saved.evaluation_state)||saved.repair_recommended)&&ctx.configForm.algorithmDefaults.automation?.enabled!==false)
          await ensureCollision(p,chosen.wellbore_id)
        if(!valid())return
        const evaluatedNetwork=saved.evaluation_state==='NO_NEIGHBORS'||(kind==='DESIGN'&&Number(saved.survey_version_id)!==Number(referenceId))?null:saved.network||null
        if(JSON.stringify(network.value)!==JSON.stringify(evaluatedNetwork))network.value=evaluatedNetwork
        const task=kind!=='ACTUAL'||!isDrillingTarget(chosen)||saved.prediction?.input_is_current===false?null:saved.prediction,pose=task?.result?.predicted_pose||task?.result?.predicted_stations?.at(-1)
        const nextPrediction=pose?{points:task.result?.predicted_stations||[pose],source:'TRAINED_MODEL',point:{...pose,predicted:true,source:'PREDICTED_TRAINED_MODEL'},modelVersionId:task.model_version}:null
        if(JSON.stringify(prediction.value)!==JSON.stringify(nextPrediction))prediction.value=nextPrediction
        futureRisk.value=kind==='ACTUAL'&&saved.predicted_network?predictedNetworkRisk(saved.predicted_network,lastMeasured?.md):null
        if(kind==='DESIGN'){
          error.value=collisionFailureNotice({network:network.value})
          if(network.value?.input_is_current===false)neighborNotice.value='设计防碰历史结果待核验'
          else if(network.value?.topology_warnings?.length)neighborNotice.value=network.value.topology_warnings.map(w=>w.reason).join('；')
          return
        }
        if(saved.network_is_current===false&&network.value){
          neighborNotice.value=evaluationNotice(saved);return
        }
        error.value=collisionFailureNotice(saved)
        if(!network.value)neighborNotice.value=evaluationNotice(saved)
        if(network.value?.topology_warnings?.length)neighborNotice.value=network.value.topology_warnings.map(w=>w.reason).join('；')
        return
      }
    }catch(e){if(valid()){error.value=liveRequestMessage(e,'实时监测刷新失败');network.value=null;futureRisk.value=null}}
    finally{if(valid()){loading.value=false;refreshLatencyMs.value=Math.round(performance.now()-startedAt)}}
  })()
  pending=operation
  operation.finally(()=>{if(pending===operation)pending=null})
  return operation
}

export function useLiveDrilling(){return {bores,boreId,bore,detail,mwd,designDetail,designTargets,neighborDetails,latest,network,prediction,futureRisk,configuration,trajectories,loading,error,neighborNotice,refreshedAt,refreshLatencyMs,refresh:refreshLiveDrilling,selectBore:selectLiveBore}}
