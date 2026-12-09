import {trainingDatasetColumns} from './equipmentColumns.js'

export const trainingModeLabels={SLIDING:'滑动钻进',COMPOSITE:'复合钻进'}
export const trainingStatusLabels={VALID:'可用',WITH_GAPS:'含空项',INCOMPLETE:'数据缺失',CONFLICT:'数据冲突'}
export function trainingCell(row,key){
 const value=row[key]
 if(value==null)return ''
 if(key==='drilling_mode')return trainingModeLabels[value]||value
 if(key==='cleaning_status')return trainingStatusLabels[value]||value
 return value
}
export function trainingDatasetCsv(rows,columns=trainingDatasetColumns){
 const quote=value=>{
  let text=String(value??'')
  if(typeof value==='string'&&/^[\s]*[=+\-@]/.test(text))text="'"+text
  return '"'+text.replaceAll('"','""')+'"'
 }
 return '\ufeff'+[columns.map(c=>c.label),...rows.map(row=>columns.map(c=>trainingCell(row,c.key)))].map(row=>row.map(quote).join(',')).join('\r\n')+'\r\n'
}
