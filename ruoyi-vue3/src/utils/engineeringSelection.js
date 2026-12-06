export const wellboreStates = [
  { value: 'PLANNED', label: '设计井' },
  { value: 'DRILLING', label: '正钻井' },
  { value: 'COMPLETED', label: '已钻井' }
]

export function selectionStatus(row) {
  const status = row?.engineering_status
  return ({ UNPLANNED: 'PLANNED', SUSPENDED: 'DRILLING', ABANDONED: 'COMPLETED' })[status] || status
}

export function wellboreStatusLabel(row) {
  return wellboreStates.find(state => state.value === selectionStatus(row))?.label || '—'
}

export function catalogWellbores(nodes = []) {
  const byId = new Map(nodes.map(node => [String(node.node_id), node]))
  return nodes.filter(node => node.node_type === 'WELLBORE' && node.status !== 'ARCHIVED').map(node => {
    const parents = new Map()
    let parent = byId.get(String(node.parent_id))
    const visited = new Set([String(node.node_id)])
    while (parent && !visited.has(String(parent.node_id))) {
      visited.add(String(parent.node_id))
      parents.set(parent.node_type, parent)
      parent = byId.get(String(parent.parent_id))
    }
    const field = parents.get('FIELD'), block = parents.get('BLOCK'), well = parents.get('WELL')
    return { ...node, field_id: node.field_id || field?.field_id, field_name: field?.node_name,
      block_id: block?.block_id, block_name: block?.node_name,
      well_name: node.well_name || well?.node_name, wellbore_name: node.node_name }
  })
}

// An explicit selection must never silently fall back to another wellbore.
export function selectedWellbore(rows, id, fieldId) {
  if (!id) return undefined
  return rows.find(row => Number(row.wellbore_id) === Number(id)
    && Number(row.owner_field_id || row.field_id) === Number(fieldId))
}

export function rememberedWellbore(rows, cookie) {
  try {
    const id = Number(JSON.parse(cookie)?.wellboreId)
    if (!Number.isSafeInteger(id) || id <= 0) return undefined
    return rows.find(row => Number(row.wellbore_id) === id
      && wellboreStates.some(state => state.value === selectionStatus(row)))
  } catch { return undefined }
}
