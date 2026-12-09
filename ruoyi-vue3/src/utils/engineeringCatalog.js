// Directory operations use the selected object's ownership, independently of
// the wellbore currently being evaluated on the drilling task pages.
export const catalogTypeLabels = {
  BLOCK: '区块', WELL_GROUP: '井组', WELL: '井', WELLBORE: '井眼',
  PLAN: '设计方案', SURVEY: '实钻测斜资料', INBOX: '井组资料'
}

export function catalogNodeWritable(node) {
  return !!node && (!node.status || node.status === 'ACTIVE') && !node.properties?.reference_only
}

export function catalogFileTargetAllowed(node) {
  return catalogNodeWritable(node) && ['BLOCK', 'WELL_GROUP', 'INBOX', 'WELL', 'WELLBORE', 'PLAN', 'SURVEY'].includes(node.node_type)
}

export function catalogBoreConflict(scope, parsedBore, fixedBore) {
  if (scope !== 'WELLBORE' || !parsedBore || !fixedBore) return ''
  const identity = value => String(value).trim().replace(/^NO\s*/i, '').replace(/^15[/_]9[-_ ]?/i, '').replace(/[^\p{L}\p{N}]/gu, '').toLowerCase()
  return identity(parsedBore) === identity(fixedBore) ? '' : `原件识别的井眼“${parsedBore}”与当前井眼“${fixedBore}”不一致，请在正确井眼导入；如需修正识别结果，请在上级井中导入并修改归属后确认。`
}

export function catalogAccess(node, permissions = []) {
  const has = permission => permissions.includes('*:*:*') || permissions.includes(permission)
  const readFiles = has('drilling:file:list'), readData = has('drilling:well:list')
  const writeData = catalogNodeWritable(node) && has('drilling:well:survey:import') && readData
  return {
    readFiles, readData,
    upload: catalogFileTargetAllowed(node) && readFiles && has('drilling:well:survey:import'),
    attach: catalogFileTargetAllowed(node) && readFiles && has('drilling:file:add'),
    writeData,
    renameFile: catalogFileTargetAllowed(node) && readFiles && has('drilling:file:upload')
  }
}

export function catalogUploadError(node, role, kind) {
  if (!catalogFileTargetAllowed(node)) return '请选择可编辑的区块、井组、井、井眼或资料目录'
  // Block/field/well imports are staged for parser confirmation; the
  // confirmation form resolves or creates the missing wellbore.
  if (role === 'TRAJECTORY_DATA' && !node.wellbore_id && !['BLOCK','WELL_GROUP','INBOX','WELL'].includes(node.node_type)) return '轨迹数据请选择具体井眼'
  if (role === 'TRAJECTORY_DATA' && !kind) return '请选择设计方案或实钻测斜'
  if (kind) {
    if (!['DESIGN', 'ACTUAL'].includes(kind) || (!node.wellbore_id && !['BLOCK','WELL_GROUP','INBOX','WELL'].includes(node.node_type))) return '设计或实钻资料请选择具体井眼'
    if (node.node_type === 'PLAN' && kind !== 'DESIGN' || node.node_type === 'SURVEY' && kind !== 'ACTUAL') return '文件用途与所选资料目录不一致'
  }
  return ''
}

export function catalogPath(node, nodes) {
  const byId = new Map(nodes.map(item => [Number(item.node_id), item]))
  const path = [], visited = new Set()
  for (let current = node; current; current = byId.get(Number(current.parent_id))) {
    const id = Number(current.node_id)
    if (visited.has(id)) throw new Error('工程目录层级存在循环，请检查所属关系')
    visited.add(id)
    path.unshift(current)
  }
  return path
}

export function catalogCreationTarget(node, nodes, type) {
  const allowed = { BLOCK: ['WELL_GROUP'], WELL_GROUP: ['WELL'], WELL: ['WELLBORE'], WELLBORE: ['PLAN', 'SURVEY'] }
  if (!node || !allowed[node.node_type]?.includes(type)) throw new Error('请先选择对应的区块、井组、井或井眼')
  const path = catalogPath(node, nodes)
  const block = path.find(item => item.node_type === 'BLOCK')
  const field = path.find(item => item.node_type === 'WELL_GROUP')
  const well = path.find(item => item.node_type === 'WELL')
  if (!block?.block_id || (type !== 'WELL_GROUP' && (!field?.well_group_id || Number(node.well_group_id) !== Number(field.well_group_id)))) {
    throw new Error('所属区块或井组不完整，请重新选择工程目录')
  }
  if (['WELLBORE', 'PLAN', 'SURVEY'].includes(type) && !well?.well_id) throw new Error('请先选择所属井')
  return {
    parentId: Number(node.node_id), wellGroupId: field ? Number(field.well_group_id) : null,
    blockId: Number(block.block_id), nodeType: type, path: path.map(item => ({ ...item }))
  }
}
