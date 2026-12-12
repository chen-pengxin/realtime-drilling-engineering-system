import request from '@/utils/request'
const base = wellGroupId => `/api/drilling/well-groups/${wellGroupId}/models`
export const getIncrementalLearning = wellGroupId => request({ url: `${base(wellGroupId)}/incremental-learning` })
export const saveIncrementalLearning = (wellGroupId, data) => request({ url: `${base(wellGroupId)}/incremental-learning`, method: 'put', data })
export const registerPredictionModel = (wellGroupId, data) => request({ url: `${base(wellGroupId)}/register`, method: 'post', data, timeout: 0 })
export const archivePredictionModel = (wellGroupId, modelId) => request({ url: `${base(wellGroupId)}/${modelId}`, method: 'delete' })
export const readPrediction = taskId => request({ url: `/api/drilling/predictions/${taskId}` })
export function decode(value, fallback = {}) { try { return typeof value === 'string' ? JSON.parse(value) : value || fallback } catch { return fallback } }
export function formatNumber(value, precision = 2) { return value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value)) ? Number(value).toFixed(precision) : '—' }
export function downloadBlob(blob, name) { const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href = url; link.download = name; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000) }
export const learningStatus = status => ({ ACTIVE:'正在使用', HISTORY:'历史版本', CANDIDATE:'待核对模型',BLOCKED_TRAINING:'训练失败，等待检查',WAITING_FOR_DATA: '等待新增实测数据', QUEUED: '等待模型更新', RUNNING: '增量更新中', SUCCEEDED: '模型更新完成', FAILED: '模型更新失败', STOPPED: '更新已停止', LOST: '更新进程中断' }[status] || '尚未触发')

export const readBuiltinPredictionModels = () => request({url:'/api/drilling/predictions/builtin-models'})
export const activateBuiltinPredictionModel = version => request({url:'/api/drilling/predictions/builtin-models/activate',method:'post',data:{version}})
