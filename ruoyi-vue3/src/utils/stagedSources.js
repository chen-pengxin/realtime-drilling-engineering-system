export function isUnconfirmedSource(row = {}) {
  return !!(row.source_id || row.file_id) && !row.confirmed_at &&
    !['CONFIRMED', 'REJECTED'].includes(row.source_review_status || row.review_status)
}

export function displayedFileState(row = {}) {
  return isUnconfirmedSource(row) ? 'DRAFT' : row.file_usage_state || row.file_status || 'DRAFT'
}

export function stagedSourceRow(file, id, fallbackNodeId) {
  const role = file.document_role || 'ENGINEERING_REPORT'
  return {
    id, existing: true, file: { name: file.original_name, size: Number(file.file_size || 0) },
    relativePath: file.source_path || file.original_name, nodeId: Number(file.node_id || fallbackNodeId),
    displayName: file.system_name || file.file_label, editionNo: Number(file.edition_no || 1),
    revisionReason: file.file_revision_reason || file.revision_reason || '',
    role, roles: file.document_roles?.length ? [...file.document_roles] : [role], kind: '',
    status: 'PENDING', uploadStatus: 'SUCCESS', parseStatus: 'PARSING', error: '',
    source: { ...file, source_id: file.source_id || file.file_id, staged_new: false }
  }
}
