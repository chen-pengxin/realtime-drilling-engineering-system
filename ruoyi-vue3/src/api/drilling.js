import request from '@/utils/request'

export function calculateSurvey(data) {
  return request({ url: '/api/algorithm/survey/calculate', method: 'post', data })
}

export function exportSurvey(data) {
  return request({ url: '/api/algorithm/survey/export', method: 'post', data, responseType: 'blob' })
}

export function importSurveyFile(formData) {
  // Let the browser/Axios generate the multipart boundary.  Sending a bare
  // Content-Type without that boundary makes Spring's multipart resolver
  // reject otherwise valid survey files before the gateway can forward them.
  return request({ url: '/api/algorithm/survey/import', method: 'post', data: formData, timeout: 0 })
}

export function checkSurveyQuality(data) {
  return request({ url: '/api/algorithm/survey/quality-check', method: 'post', data })
}

export function previewIncrementalSurvey(data) {
  return request({ url: '/api/algorithm/survey/import/incremental', method: 'post', data })
}

export function scanAntiCollision(data) {
  return request({ url: '/api/algorithm/anti-collision/scan', method: 'post', data })
}

export function scanAntiCollisionNetwork(data, options = {}) {
  return request({ url: '/api/algorithm/anti-collision/network-scan', method: 'post', data, timeout: 0, ...options })
}

export function assessTrajectoryPlan(data, signal) {
  return request({url:'/api/algorithm/trajectory-plan/assess',method:'post',data,signal,timeout:60000})
}

export function solveTrajectoryPlan(data, signal, maxWaitSeconds = 30) {
  // The gateway allows five seconds for result persistence and transport.
  // Keep the browser's fallback close to that same deadline so a lost
  // response cannot leave the page spinning for another fifteen seconds.
  return request({ url: '/api/algorithm/trajectory-plan/solve', method: 'post', data, signal, timeout: Math.max(1, Number(maxWaitSeconds) * 1000 + 8000) })
}

export function ingestRealtime(data) {
  return request({ url: '/api/algorithm/realtime/ingest', method: 'post', data, timeout: 0 })
}

export function listCollisionTasks(wellGroupId) {
  return request({ url: '/api/algorithm/anti-collision/tasks', method: 'get', params: { wellGroupId } })
}

export function listCollisionAlarms(wellGroupId, status = 'ACTIVE') {
  return request({ url: '/api/algorithm/anti-collision/alarms', method: 'get', params: { wellGroupId, status } })
}

export function acknowledgeCollisionAlarm(alarmId) {
  return request({ url: `/api/algorithm/anti-collision/alarms/${alarmId}/acknowledge`, method: 'post' })
}

export function resolveCollisionAlarm(alarmId) {
  return request({ url: `/api/algorithm/anti-collision/alarms/${alarmId}/resolve`, method: 'post' })
}

export function listPlanningTasks(wellGroupId) {
  return request({ url: '/api/algorithm/trajectory-plan/tasks', method: 'get', params: { wellGroupId } })
}

export function getAlgorithmResources() {
  return request({ url: '/api/algorithm/resources', method: 'get' })
}

export function listTrainingTasks(wellGroupId) {
  return request({ url: '/api/train/task/list', method: 'get', params: wellGroupId ? { well_group_id: wellGroupId } : {} })
}

export function startTraining(data) {
  return request({ url: '/api/train/task/submit', method: 'post', data })
}

export function stopTraining(taskId) {
  return request({ url: `/api/train/task/${taskId}/stop`, method: 'post' })
}

export function getTrainingStatus(taskId) {
  return request({ url: `/api/train/task/${taskId}`, method: 'get' })
}

export function listModels(wellGroupId) {
  return request({ url: `/api/drilling/well-groups/${wellGroupId}/models`, method: 'get' })
}

export function downloadModel(modelVersionId, wellGroupId) {
  return request({ url: `/api/drilling/well-groups/${wellGroupId}/models/${modelVersionId}/download`, method: 'get', responseType: 'blob' })
}

export function exportDrillingReport(data) {
  return request({ url: '/api/algorithm/report/export', method: 'post', data, responseType: 'blob', timeout: 0, headers: { repeatSubmit: false } })
}

export function collisionDailyReport(wellGroupId, date) {
  return request({ url: '/api/drilling/centers/alerts/daily-report', method: 'get', params: { wellGroupId, date } })
}

export function collisionDailyReportRange(wellGroupId, wellboreId, surveyVersionId, date) {
  return request({ url: '/api/drilling/centers/alerts/daily-report-range', method: 'get', params: { wellGroupId, wellboreId, surveyVersionId, date } })
}

export function startPrediction(data) {
  return request({ url: '/api/drilling/predictions', method: 'post', data, timeout: 310000 })
}

export function cancelPrediction(taskId) {
  return request({ url: `/api/drilling/predictions/${taskId}/cancel`, method: 'post' })
}

export function listPredictionTasks(wellGroupId) {
  return request({ url: '/api/drilling/predictions', method: 'get', params: wellGroupId ? { wellGroupId } : {} })
}

export function exportPredictionTasks(wellGroupId) {
  return request({ url: '/api/drilling/predictions/export', method: 'get', params: { wellGroupId }, responseType: 'blob' })
}

export function testModelInference(wellGroupId, modelVersionId, data) {
  return request({ url: `/api/drilling/well-groups/${wellGroupId}/models/${modelVersionId}/infer-test`, method: 'post', data, timeout: 0 })
}

export function reviewSavedPlanCollision(wellGroupId,planId){return request({url:`/api/algorithm/trajectory-plan/${planId}/collision-review`,method:'post',params:{wellGroupId},timeout:0})}

const nextControlPath = '/api/algorithm/trajectory-plan/next-control'
export function getNextControlSettings(wellGroupId, signal) {
  return request({ url: `${nextControlPath}/settings`, params: { wellGroupId }, signal, timeout: 30000, silentError: true })
}

export function calculateNextControl(data, signal, sample = false) {
  return request({ url: sample ? `${nextControlPath}/sample` : nextControlPath, method: 'post', data, signal,
    timeout: 120000, headers: { repeatSubmit: false }, silentError: true })
}
