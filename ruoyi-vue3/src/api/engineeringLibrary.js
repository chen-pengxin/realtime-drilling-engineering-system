import request from '@/utils/request'
const root = wellGroupId => `/api/drilling/well-groups/${wellGroupId}/library`
// Several engineering pages mount together and can ask for the same catalog
// during the first render. Share that request so one slow query cannot create
// a stack of identical timeout notifications.
let catalogTreeRequest = null
export const catalogTree = () => {
  if (catalogTreeRequest) return catalogTreeRequest
  catalogTreeRequest = request({ silentError: true, url: '/api/drilling/library/tree', method: 'get', timeout: 30000 })
    .finally(() => { catalogTreeRequest = null })
  return catalogTreeRequest
}
// A field tree can contain five blocks and hundreds of wellbore nodes. The
// generic axios timeout is 10 seconds, which incorrectly turns a slow first
// catalog read into a visible "接口请求超时" error. Keep the request bounded,
// but give the database-backed catalog enough time to finish.
export const libraryTree = wellGroupId => request({ silentError: true, url: `${root(wellGroupId)}/tree`, method: 'get', timeout: 30000 })
export const libraryNode = (wellGroupId, nodeId, params = {}) => request({ silentError: true, url: `${root(wellGroupId)}/nodes/${nodeId}`, method: 'get', params })
export const createLibraryNode = (wellGroupId, data) => request({ silentError: true, url: `${root(wellGroupId)}/nodes`, method: 'post', data })
export const updateLibraryNode = (wellGroupId, nodeId, data) => request({ silentError: true, url: `${root(wellGroupId)}/nodes/${nodeId}`, method: 'put', data })
export const archiveLibraryNode = (wellGroupId, nodeId) => request({ silentError: true, url: `${root(wellGroupId)}/nodes/${nodeId}`, method: 'delete' })
export const libraryDeleteImpact = (wellGroupId, nodeId) => request({ silentError: true, url: `${root(wellGroupId)}/nodes/${nodeId}/delete-impact`, method: 'get' })
export const attachLibraryDocument = (wellGroupId, nodeId, data) => request({ silentError: true, url: `${root(wellGroupId)}/nodes/${nodeId}/documents`, method: 'post', data })
export const createLibraryRevision = (wellGroupId, nodeId, data) => request({ silentError: true, url: `${root(wellGroupId)}/nodes/${nodeId}/revisions`, method: 'post', data })
export const attachRevisionData = (wellGroupId, revisionId, surveyVersionId, label) => request({ silentError: true, url: `${root(wellGroupId)}/revisions/${revisionId}/data`, method: 'post', data: { surveyVersionId, label } })
export const activateLibraryRevision = (wellGroupId, revisionId, data) => request({ silentError: true, url: `${root(wellGroupId)}/revisions/${revisionId}/activate`, method: 'put', data })
export const libraryRevision = (wellGroupId, revisionId) => request({ silentError: true, url: `${root(wellGroupId)}/revisions/${revisionId}`, method: 'get' })
export const libraryDocumentHistory = (wellGroupId, documentId) => request({ silentError: true, url: `${root(wellGroupId)}/documents/${documentId}/history`, method: 'get' })
export const updateLibraryFileStatus = (wellGroupId, documentId, usageState, documentFileId) => request({ silentError: true, url: `${root(wellGroupId)}/documents/${documentId}/status`, method: 'put', data: { usageState, documentFileId } })
export const libraryDocument = (wellGroupId, documentId) => request({ silentError: true, url: `${root(wellGroupId)}/documents/${documentId}`, method: 'get' })
export const listTargets = (wellGroupId, wellboreId) => request({ silentError: true, url: `${root(wellGroupId)}/wellbores/${wellboreId}/targets`, method: 'get', timeout: 30000 })
export const createTarget = (wellGroupId, wellboreId, data) => request({ silentError: true, url: `${root(wellGroupId)}/wellbores/${wellboreId}/targets`, method: 'post', data })
export const updateTarget = (wellGroupId, targetId, data) => request({ silentError: true, url: `${root(wellGroupId)}/targets/${targetId}`, method: 'put', data })
export const archiveTarget = (wellGroupId, targetId) => request({ silentError: true, url: `${root(wellGroupId)}/targets/${targetId}`, method: 'delete' })
export const listTrajectoryTargetPoints = (wellGroupId, wellboreId, versionId) => request({ silentError: true, url: `${root(wellGroupId)}/wellbores/${wellboreId}/trajectory-target-points`, method: 'get', params: { versionId }, timeout: 30000 })
export const updateTrajectoryTargetPoint = (wellGroupId, wellboreId, targetPointId, data) => request({ silentError: true, url: `${root(wellGroupId)}/wellbores/${wellboreId}/trajectory-target-points/${targetPointId}`, method: 'put', data })
export const archiveTrajectoryTargetPoint = (wellGroupId, wellboreId, targetPointId, versionId) => request({ silentError: true, url: `${root(wellGroupId)}/wellbores/${wellboreId}/trajectory-target-points/${targetPointId}`, method: 'delete', params: { versionId } })
export const engineeringTableData=(p,b,versionId)=>request({url:`${root(p)}/wellbores/${b}/engineering-data`,params:{versionId},timeout:30000})
export const engineeringTrainingDataset=(p,b)=>request({silentError:true,url:`${root(p)}/wellbores/${b}/training-dataset`,method:'get',timeout:120000})
export const generateEngineeringTrainingDataset=(p,b)=>request({silentError:true,url:`${root(p)}/wellbores/${b}/training-dataset`,method:'post',timeout:120000})
export const saveEngineeringBasic=(p,b,data)=>request({url:`${root(p)}/wellbores/${b}/basic-data`,method:'put',data})
export const engineeringFileImpact=(p,d,documentFileId)=>request({url:`${root(p)}/documents/${d}/impact`,params:{documentFileId}})
export const deleteEngineeringDocument=(p,d,documentFileId)=>request({url:`${root(p)}/documents/${d}`,method:'delete',params:{documentFileId}})
export const exportLibraryFiles=(p,nodeId,sourceIds)=>request({silentError:true,url:`${root(p)}/nodes/${nodeId}/files/export`,method:'post',data:{sourceIds},responseType:'blob',timeout:240000})
export const createTrajectoryTargetPoint=(p,b,data)=>request({url:`${root(p)}/wellbores/${b}/trajectory-target-points`,method:'post',data})
export const proposeLibraryFile=(p,n,data)=>request({silentError:true,url:`${root(p)}/nodes/${n}/file-proposal`,method:'post',data})
