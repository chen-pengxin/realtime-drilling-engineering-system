import request from '@/utils/request'

const base = '/api/drilling/centers'
export const centerList = (module, wellGroupId, params = {}) => request({ url: `${base}/${module}`, params: { wellGroupId, ...params } })
export const centerGet = (module, wellGroupId, key) => request({ url: `${base}/${module}/${encodeURIComponent(key)}`, params: { wellGroupId } })
export const centerAction = (module, wellGroupId, action, data = {}) => request({ url: `${base}/${module}${action ? `/${action}` : ''}`, method: 'post', params: { wellGroupId }, data, headers: module==='connectors'&&!action?{repeatSubmit:false}:{}, timeout: 180000 })
export const centerBlob = (module, wellGroupId, action, data = {}) => request({ url: `${base}/${module}/${action}`, method: 'post', params: { wellGroupId }, data, responseType: 'blob', timeout: 180000 })
export const reportSources = (wellGroupId, params) => request({ url: `${base}/reports/sources`, params: { wellGroupId, ...params } })
export const connectorFiles = wellGroupId => request({ url: `${base}/connectors/files`, params: { wellGroupId } })
export const reportDownload = (wellGroupId, id) => request({ url: `${base}/reports/${id}/download`, params: { wellGroupId }, responseType: 'blob' })
export function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob), link = document.createElement('a')
  link.href = url; link.download = name; link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const connectorRuns = (wellGroupId,id,params={}) => request({url:`${base}/connectors/${id}/runs`,params:{wellGroupId,...params}})

export const connectorMdbTables = (wellGroupId,id) => request({url:`${base}/connectors/${id}/mdb-tables`,params:{wellGroupId}})
export const connectorMdbRows = (wellGroupId,id,table,after=0) => request({url:`${base}/connectors/${id}/mdb-tables/${table}/rows`,params:{wellGroupId,after}})
export const connectorMeasurements = (wellGroupId,id,limit=100) => request({url:`${base}/connectors/${id}/measurements`,params:{wellGroupId,limit}})
