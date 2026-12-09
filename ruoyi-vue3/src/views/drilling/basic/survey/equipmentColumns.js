import schema from './engineeringTableSchema.json' with {type:'json'}
export const equipmentLabels=schema.labels
export const toolGroupTabs=[['bha_runs','钻具组合'],['stabilizers','稳定器'],['motors','螺杆数据'],['bits','钻头数据']]
export const equipmentColumns=schema.columns
export const trainingDatasetColumns=schema.training
export const componentColumns=schema.components
export const flatColumns=columns=>columns.flatMap(c=>c.children||[c])

export const motorDiameters=[38,43,45,54,60,65,73,79,86,89,95,100,102,105,120,127,130,135,146,150,159,165,172,175,178,185,197,203,210,216,228,241,244,286,292,305]

// SY/T 5383—2025 表 1；多种连接螺纹保留为可选项。
export const motorConnections=diameter=>{
 const d=Number(diameter)
 if([38,43,45].includes(d))return {upper:['1 REG'],lower:['1 REG'],hole:'2 1/8～3 3/4'}
 if([54,60,65,73].includes(d))return {upper:['1 1/2 REG'],lower:['1 1/2 REG'],hole:[54,60].includes(d)?'2 3/4～3 3/4':'3 3/8～4 3/4'}
 if([79,86].includes(d))return {upper:['2 3/8 REG','2 3/8 PAC'],lower:['2 3/8 REG','2 3/8 PAC'],hole:d===79?'3 3/4～4 3/4':'4 1/4～5 7/8'}
 if(d===89)return {upper:['2 3/8 REG'],lower:['2 3/8 REG'],hole:'4 1/4～5 7/8'}
 if([95,100,102,105].includes(d))return {upper:['2 7/8 REG'],lower:['2 7/8 REG'],hole:'4 1/4～5 7/8'}
 if([120,127,130,135].includes(d))return {upper:['NC38'],lower:['3 1/2 REG'],hole:d<=127?'5 7/8～7 7/8':'6 1/2～7 7/8'}
 if([146,150].includes(d))return {upper:['4 1/2 REG'],lower:['4 1/2 REG'],hole:'7～8 1/2'}
 if([159,165].includes(d))return {upper:['4 1/2 REG','NC50'],lower:['4 1/2 REG'],hole:'7 3/8～8 3/4'}
 if([172,175,178,185].includes(d))return {upper:['NC50'],lower:d<178?['4 1/2 REG']:['4 1/2 REG','6 5/8 REG'],hole:'8 3/8～9 7/8'}
 if([197,203].includes(d))return {upper:['5 1/2 REG','6 5/8 REG'],lower:['6 5/8 REG'],hole:'9 7/8～12 1/4'}
 if([210,216].includes(d))return {upper:['6 5/8 REG'],lower:['6 5/8 REG'],hole:'9 7/8～12 1/4'}
 if([228,241,244].includes(d))return {upper:d===244?['6 5/8 REG','7 5/8 REG']:['6 5/8 REG'],lower:d===244?['6 5/8 REG','7 5/8 REG']:['6 5/8 REG'],hole:'12 1/4～17 1/2'}
 if([286,292,305].includes(d))return {upper:['7 5/8 REG','8 5/8 REG'],lower:['7 5/8 REG','8 5/8 REG'],hole:'14 1/2～26'}
 return {upper:[],lower:[],hole:''}
}

export function engineeringDisplayColumns(group,rows=[]){
 const columns=equipmentColumns[group]||[],all=Object.values(equipmentColumns).flatMap(flatColumns)
 const label=key=>flatColumns(columns).find(c=>c.key===key)?.label||all.find(c=>c.key===key)?.label||key
 return [...columns,
  ...(rows.some(r=>r.observation_date)?[{key:'observation_date',label:'观察日期',width:150}]:[]),
  ...(rows.some(r=>r.source_values)?[{key:'source_values',label:'原件保留值',width:240,formatter:v=>Object.entries(v||{}).map(([key,value])=>`${label(key)}：${value}`).join('；')}]:[]),
  ...(rows.some(r=>r._unit_corrections?.length)?[{key:'_unit_corrections',label:'单位纠正记录',width:260,formatter:v=>(v||[]).map(i=>`${label(i.field)}：${i.unit} → ${i.resolved_unit}`).join('；')}]:[]),
  ...(!flatColumns(columns).some(c=>c.key==='data_role')&&rows.some(r=>r.data_role)?[{key:'data_role',label:'阶段',width:110}]:[]),
  ...(rows.some(r=>r._source_count)?[{key:'_source_count',label:'来源记录数',width:110}]:[]),
  ...(rows.some(r=>Object.keys(r._conflicts||{}).length)?[{key:'_merge_status',label:'合并状态',width:120}]:[])]
}
