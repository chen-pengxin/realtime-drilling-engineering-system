const fields={BLOCK:'blockId',WELL_GROUP:'wellGroupId',WELL:'wellId',WELLBORE:'wellboreId'}
const ids={BLOCK:'block_id',WELL_GROUP:'well_group_id',WELL:'well_id',WELLBORE:'wellbore_id'}

export function connectorScopeOptions(nodes=[]){
  const options=new Map()
  for(const node of nodes){
    const id=Number(node[ids[node.node_type]])
    if(!fields[node.node_type]||node.status==='ARCHIVED'||!Number.isSafeInteger(id)||id<=0)continue
    options.set(String(node.node_id),{value:`${node.node_type}:${id}`,label:node.node_name,children:[]})
  }
  const roots=[]
  for(const node of nodes){const option=options.get(String(node.node_id));if(!option)continue;const parent=options.get(String(node.parent_id));if(parent)parent.children.push(option);else roots.push(option)}
  for(const option of options.values())if(!option.children.length)delete option.children
  return roots
}

export function connectorScopeParams(value){
  if(!value)return {}
  const match=/^(BLOCK|WELL_GROUP|WELL|WELLBORE):([1-9][0-9]*)$/.exec(value)
  if(!match||!Number.isSafeInteger(Number(match[2])))return {}
  return {[fields[match[1]]]:Number(match[2])}
}

export function connectorGroups(rows,fallback){
  const result=new Map()
  for(const row of rows){const group=Number(row.well_group_id||fallback);if(!Number.isSafeInteger(group)||group<=0)throw Error('连接器所属井组无效');if(!result.has(group))result.set(group,[]);result.get(group).push(row.record_key)}
  return result
}
