import {catalogRows,fieldDimensions} from './engineeringUnitCatalog.js'
export const dimensionLabels={length:'长度',angle:'角度',angularRate:'狗腿度、造斜率和转向率',curvature:'轨迹曲率',force:'力、钻压',pressure:'压力',temperature:'温度',speed:'机械钻速',flow:'排量',rotation:'转速',acceleration:'重力、冲击和振动加速度',magnetic:'磁场强度',resistivity:'电阻率',gamma:'自然伽马',density:'密度',dynamicViscosity:'动力黏度',kinematicViscosity:'运动黏度',torque:'扭矩',mass:'质量',volume:'体积',area:'面积',time:'时间',power:'功率',energy:'能量',frequency:'频率',dimensionless:'无量纲比值',permeability:'渗透率',inverseLength:'单位长度系数',varianceRate:'单位测深方差增量',angularMagnetic:'地磁方位误差系数'}
export const canonicalUnits=Object.fromEntries(catalogRows.map(r=>[r[0],r[1]]))
export const normalizeUnit=value=>String(value||'').replace(/\s+/g,'').toLowerCase().replaceAll('℃','degc').replaceAll('℉','degf').replaceAll('／','/').replaceAll('°','deg').replaceAll('度','deg').replaceAll('英尺','ft').replaceAll('米','m').replaceAll('²','2').replaceAll('³','3').replaceAll('·','.').replaceAll('μ','µ')
export function fieldDimension(key=''){
 return fieldDimensions[key]||(/_m$|_error$|_bias$/.test(key)?'length':/_deg$|_degrees$/.test(key)?'angle':/_seconds$|_s$/.test(key)?'time':null)
}
export function unitOptions(dimension,policy={}){
 return [...catalogRows.filter(r=>r[0]===dimension).map(r=>({symbol:r[2],scale:Number(r[3]),offset:Number(r[4]),aliases:r[5].split('|')})),...(policy.customUnits||[]).filter(r=>r.dimension===dimension).map(r=>({...r,aliases:[]}))]
}
export function unitDefinition(dimension,symbol,policy={}){
 const key=normalizeUnit(symbol),found=unitOptions(dimension,policy).find(r=>[r.symbol,...r.aliases].some(s=>normalizeUnit(s)===key))
 if(found){if(!Number.isFinite(Number(found.scale))||Number(found.scale)<=0||!Number.isFinite(Number(found.offset??0)))throw Error('单位换算系数无效');return {...found,offset:Number(found.offset??0)}}
 if(dimension==='angularRate'){
  const match=key.match(/^(deg|rad)\/(\d+(?:\.\d+)?)(m|ft)$/)
  if(match&&Number(match[2])>0)return {scale:(match[1]==='rad'?180/Math.PI:1)*30/(Number(match[2])*(match[3]==='ft'?.3048:1)),offset:0,symbol}
 }
 throw Error(`单位与${dimensionLabels[dimension]||dimension}不匹配或未登记：${symbol}`)
}
export function convertUnits(value,dimension,source,target,policy={}){
 if(value==null||value==='')return value
 const n=Number(value);if(!Number.isFinite(n))throw Error('数值必须有限')
 const a=unitDefinition(dimension,source,policy),b=unitDefinition(dimension,target,policy),v=(n*Number(a.scale)+Number(a.offset)-Number(b.offset))/Number(b.scale)
 if(!Number.isFinite(v))throw Error('换算结果超出有限范围');return v
}
export function doglegInterval(units={}){
 const base=Number(units.doglegIntervalM??30)
 if(!Number.isFinite(base)||base<=0||base>10000)throw Error('狗腿度显示基长须大于0且不超过10000m')
 return base
}
export function displayUnit(key,policy={}){
 const dimension=fieldDimension(key)|| (canonicalUnits[key]?key:null)
 if(!dimension)return '—'
 return policy.fieldUnits?.[key]||policy.displayUnits?.[dimension]||(dimension==='angularRate'?`deg/${doglegInterval(policy)}m`:canonicalUnits[dimension])
}
export const unitLabel=s=>String(s).replaceAll('deg','°').replaceAll('ohm.m','Ω·m').replaceAll('m3','m³').replaceAll('m2','m²')
export const doglegUnit=(units={})=>unitLabel(displayUnit('dogleg',units))
export function displayQuantity(value,key,policy={}){const dimension=fieldDimension(key)||(canonicalUnits[key]?key:null);return dimension?convertUnits(value,dimension,canonicalUnits[dimension],displayUnit(key,policy),policy):value}
// Resolve the unit definitions once for a series of scan or trajectory values.
export function displayQuantityConverter(key,policy={}){
 const dimension=fieldDimension(key)||(canonicalUnits[key]?key:null)
 if(!dimension)return value=>value
 const a=unitDefinition(dimension,canonicalUnits[dimension],policy),b=unitDefinition(dimension,displayUnit(key,policy),policy)
 return value=>{
  if(value==null||value==='')return value
  const n=Number(value);if(!Number.isFinite(n))throw Error('数值必须有限')
  const v=(n*Number(a.scale)+Number(a.offset)-Number(b.offset))/Number(b.scale)
  if(!Number.isFinite(v))throw Error('换算结果超出有限范围')
  return v
 }
}
export function canonicalQuantity(value,key,policy={}){const dimension=fieldDimension(key)||(canonicalUnits[key]?key:null);return dimension?convertUnits(value,dimension,displayUnit(key,policy),canonicalUnits[dimension],policy):value}
export const displayRate=(value,units={})=>displayQuantity(value,'dogleg',units)
export const canonicalRate=(value,units={})=>canonicalQuantity(value,'dogleg',units)
export function displayRow(row,policy={}){return Object.fromEntries(Object.entries(row).map(([k,v])=>[k,typeof v==='number'&&fieldDimension(k)?displayQuantity(v,k,policy):v]))}
export function canonicalTrajectoryRates(row,units={}){
 return Object.fromEntries(Object.entries(row).map(([key,value])=>[key,typeof value==='number'&&fieldDimension(key)?canonicalQuantity(value,key,units):value]))
}
export function unitDefaults(){return {doglegIntervalM:30,displayUnits:{},fieldUnits:{},customUnits:[]}}
export function validateUnits(policy={}){
 for(const [d,u] of Object.entries(policy.displayUnits||{})){if(!canonicalUnits[d])throw Error('未知物理量');unitDefinition(d,u,policy)}
 for(const [key,u] of Object.entries(policy.fieldUnits||{})){const d=fieldDimension(key);if(!d)throw Error('未知字段');unitDefinition(d,u,policy)}
 const seen=new Set()
 for(const row of policy.customUnits||[]){if(!canonicalUnits[row.dimension]||!String(row.symbol||'').trim())throw Error('请填写自定义单位及物理量');const k=row.dimension+':'+normalizeUnit(row.symbol);if(seen.has(k)||unitOptions(row.dimension).some(r=>[r.symbol,...r.aliases].some(s=>normalizeUnit(s)===normalizeUnit(row.symbol))))throw Error('自定义单位重复或覆盖标准单位');seen.add(k);if(!(Number(row.scale)>0&&Number.isFinite(Number(row.scale))&&Number.isFinite(Number(row.offset??0))))throw Error('单位换算系数无效')}
 doglegInterval(policy);return policy
}
