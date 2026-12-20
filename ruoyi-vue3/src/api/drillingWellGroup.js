import request from '@/utils/request'

export function listDrillingWellGroups() { return request({ url: '/api/drilling/well-groups', method: 'get' }) }
export function getDrillingWellGroup(wellGroupId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}`, method: 'get' }) }
export function listEngineeringConfigs() { return request({ url: `/api/drilling/engineering-config`, method: 'get' }) }
export function deleteEngineeringConfigHistory() { return request({ url: `/api/drilling/engineering-config/history`, method: 'delete' }) }
export function getCurrentEngineeringConfig() { return request({ url: `/api/drilling/engineering-config/current`, method: 'get' }) }
export function createEngineeringConfig(data) { return request({ url: `/api/drilling/engineering-config`, method: 'post', data }) }
export function patchEngineeringConfig(data) { return request({ url: `/api/drilling/engineering-config`, method: 'patch', data }) }
export function activateEngineeringConfig(version,section) { return request({ url: `/api/drilling/engineering-config/${version}/activate`, method: 'put',params:{section} }) }
export function listWells(wellGroupId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/wells`, method: 'get' }) }
export function createWell(wellGroupId, data) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/wells`, method: 'post', data }) }
export function listSurveyVersions(wellGroupId, wellId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/wells/${wellId}/surveys`, method: 'get' }) }
export function saveSurveyVersion(wellGroupId, wellId, data) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/wells/${wellId}/surveys`, method: 'post', data }) }
export function getSurveyVersion(wellGroupId, wellId, versionId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/wells/${wellId}/surveys/${versionId}`, method: 'get' }) }
export function activateSurveyVersion(wellGroupId, wellId, versionId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/wells/${wellId}/surveys/${versionId}/activate`, method: 'put' }) }
export function listDrillingBlocks() { return request({ url: '/api/drilling/blocks', method: 'get' }) }
export function createDrillingBlock(data) { return request({ url: '/api/drilling/blocks', method: 'post', data }) }
export function updateDrillingBlock(blockId, data) { return request({ url: `/api/drilling/blocks/${blockId}`, method: 'put', data }) }
export function archiveDrillingBlock(blockId) { return request({ url: `/api/drilling/blocks/${blockId}`, method: 'delete' }) }
export function createDrillingWellGroup(data) { return request({ url: '/api/drilling/well-groups', method: 'post', data }) }
export function updateDrillingWellGroup(wellGroupId, data) { return request({ url: `/api/drilling/well-groups/${wellGroupId}`, method: 'put', data }) }
export function archiveDrillingWellGroup(wellGroupId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}`, method: 'delete' }) }
export function listWellGroupFiles(wellGroupId, options = {}) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/files`, method: 'get', params: options }) }
export function uploadWellGroupFile(wellGroupId, formData) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/files`, method: 'post', data: formData, headers: { 'Content-Type': undefined }, timeout: 0 }) }
export function downloadWellGroupFile(wellGroupId, fileId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/files/${fileId}/download`, method: 'get', responseType: 'blob', timeout: 0 }) }
export function deleteWellGroupFile(wellGroupId, fileId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/files/${fileId}`, method: 'delete' }) }
export function listWellGroupLogs(wellGroupId, limit = 200) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/logs`, method: 'get', params: { limit } }) }
export function listTrainingDatasets(wellGroupId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/training/datasets`, method: 'get' }) }
export function createTrainingDataset(wellGroupId, data) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/training/datasets`, method: 'post', data }) }
export function listTrainingTemplates(wellGroupId) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/training/templates`, method: 'get' }) }
export function createTrainingTemplate(wellGroupId, data) { return request({ url: `/api/drilling/well-groups/${wellGroupId}/training/templates`, method: 'post', data }) }
