// Compatibility belongs at the input boundary, not in each business form.
export const sourceIdentityAliases = Object.freeze({
  well_group: ['site', 'field', 'site_name'],
  block: ['development_block'],
  location: ['administrative_location'],
  structural_position: ['geological_structure']
})

export function normalizeSourceIdentity(value = {}) {
  const result = { ...value }, conflicts = [...(value.field_alias_conflicts || [])]
  for (const [canonical, aliases] of Object.entries(sourceIdentityAliases)) {
    let selected
    for (const key of [canonical, ...aliases]) {
      const item = typeof result[key] === 'string' ? result[key].trim() : result[key]
      if (item == null || item === '') continue
      if (selected === undefined) { selected = item; result[canonical] = item }
      else if (item !== selected) {
        const conflict = { field: canonical, canonical_value: selected, source_key: key, source_value: item }
        if (!conflicts.some(previous => Object.entries(conflict).every(([k, v]) => previous[k] === v))) conflicts.push(conflict)
      }
    }
    aliases.forEach(key => delete result[key])
  }
  if (conflicts.length) result.field_alias_conflicts = conflicts
  return result
}

// Preserve source business identity separately from the editable file edition.
export function sourceDatasets(review={}) {
  const locators=review.metadata?.engineering_tables?.locators||{}
  const trajectories=(review.extractions||[]).map(table=>({...table,label:table.reference?.survey_source_label||(table.locator&&table.locator===locators.design_nodes?'设计轨道节点数据':table.kind==='DESIGN'?'设计轨道详细数据':'实际轨迹测斜数据')}))
  const catalogue=review.metadata?.business_measurements?.catalogue||[]
  // A survey can also supply MWD values. Its one source table is reviewed
  // once; separate MWD/log tables remain independently selectable.
  const measurements=catalogue.filter(item=>!trajectories.some(table=>
    table.reference?.source_tables?.includes(item.locator)||table.locator===item.locator||table.reference?.source_log_locator===item.locator||
    (table.locator?.replace(/:header:\d+$/,'')===item.locator&&Number(table.row_count)===Number(item.point_count))))
    .map(item=>({extraction_id:'measurement:'+item.locator,label:'钻井参数数据',source_table_name:item.name||item.locator,row_count:item.point_count,kind:'',measurement_locator:item.locator,reference:{well_name:item.well,wellbore_name:item.wellbore}}))
  return [...trajectories,...measurements]
}

export function historySurveys(row) {
  return (row.reviewItems || []).filter(entry=>entry.reference?.survey_source)
}

export function currentSurvey(row, entry) {
  const versions=historySurveys(row).filter(item=>['block','well_group','well','wellbore'].every(key=>item[key]===entry[key]))
  return versions.find(item=>item.selected_extraction_id===row.currentSurveyId)
    || versions.find(item=>item.reference.survey_source==='SURVEY_RECORD') || versions[0]
}

export function initialSourceState(row, proposal) {
  const identity=row.reviewData?.metadata?.engineering || row.source?.parsed_engineering || {}
  return !proposal.file_unchanged && identity.phase==='PROTOTYPE' ? 'DRAFT' : proposal.file_usage_state
}

export function sourceConfirmation(row, entry, multiple=false) {
  const identity={...(row.reviewData?.metadata?.engineering || row.source?.parsed_engineering || {})}
  if(multiple&&entry.reference?.design_name){identity.outcome_name=entry.reference.design_name;identity.series_name=entry.reference.design_name.replace(/\brev(?:ision)?\s*#?\s*\d+(?:\.\d+)?.*$/i,'').trim()||entry.reference.design_name}
  const file={file_name:row.displayName,file_edition_no:row.editionNo,file_usage_state:row.fileState,file_revision_reason:row.revisionReason}
  const result={association_confirmed:true,data_parse_confirmed:true,document_role:entry.document_role||row.role,
    document_roles:[...new Set([entry.document_role||row.role,...(row.roles||[])])],
    trajectory_kind:entry.trajectory_kind||row.kind||'',selected_extraction_id:entry.selected_extraction_id,
    measurement_locator:entry.measurement_locator,document_scope:entry.wellbore?.trim()?'WELLBORE':'WELL',
    block:entry.block.trim(),well_group:entry.well_group.trim(),well:entry.well.trim(),wellbore:entry.wellbore.trim(),
    neighbor_candidates:[...(entry.neighbor_candidates||[])],neighbors_edited:!!entry.neighbors_edited,
    import_categories:[...(entry.import_categories||row.importCategories||[])],
    reference:entry.reference||row.reviewData?.proposed?.reference||{},...file}
  for(const key of ['outcome_name','series_name','business_revision','phase'])if(identity[key]!=null)result[key]=identity[key]
  result.activate_trajectory=file.file_usage_state==='ACTIVE'
  if(entry.full_snapshot)result.full_snapshot=true
  if(entry.reference?.survey_source){
    result.activate_trajectory &&= !multiple || currentSurvey(row,entry)?.selected_extraction_id===entry.selected_extraction_id
    if(row.surveySelectionEdited&&row.currentSurveyId===entry.selected_extraction_id)result.select_current_survey=true
    result.reference_edited=!!entry.referenceEdited
    result.outcome_name=entry.reference.survey_source_label
  }
  return result
}


// A report may contain survey points without becoming a survey source file.
export function parsedSourceRole(parsedRole, kind, fileName, fallback='ENGINEERING_REPORT') {
  if (['ENGINEERING_REPORT','TRAJECTORY_DATA','PRODUCTION_DATA','CEMENTING_DATA','WELL_SUMMARY'].includes(parsedRole)) return parsedRole
  if (kind==='DESIGN') return 'ENGINEERING_REPORT'
  if (kind==='ACTUAL' && /\.(csv|xlsx?|witsml|xml|las|wits|lis|wbp|sqlite3?|db)$/i.test(fileName)) return 'TRAJECTORY_DATA'
  return fallback
}

export function neighborOptionLabel(option={}) {
  return option.engineering_label || [option.block_name,option.well_group_name,option.well_name||option.well_code,option.wellbore_name||option.wellbore_code].filter(Boolean).join(' / ')
}
export function reviewScopeIdentity(review){
  const metadata=review?.metadata||{},scope=metadata.import_scope_type
  const key={WELLBORE:'wellbore_id',WELL:'well_id',WELL_GROUP:'well_group_id',BLOCK:'block_id'}[scope]
  if(!key)return {}
  const id=Number(metadata[`import_scope_${key}`])
  if(!id)return {}
  return (review.neighbor_options||[]).find(row=>Number(row[key])===id)||{}
}
