// Preserve source business identity separately from the editable file edition.
export function sourceDatasets(review={}) {
  const trajectories=review.extractions||[]
  const catalogue=review.metadata?.business_measurements?.catalogue||[]
  // A survey can also supply MWD values. Its one source table is reviewed
  // once; separate MWD/log tables remain independently selectable.
  const measurements=catalogue.filter(item=>!trajectories.some(table=>
    table.locator===item.locator||table.reference?.source_log_locator===item.locator||
    (table.locator?.replace(/:header:\d+$/,'')===item.locator&&Number(table.row_count)===Number(item.point_count))))
    .map(item=>({extraction_id:'measurement:'+item.locator,label:item.name||item.locator,row_count:item.point_count,kind:'',measurement_locator:item.locator,reference:{well_name:item.well,wellbore_name:item.wellbore}}))
  return [...trajectories,...measurements]
}

export function initialSourceState(row, proposal) {
  const identity=row.reviewData?.metadata?.engineering || row.source?.parsed_engineering || {}
  return !proposal.file_unchanged && identity.phase==='PROTOTYPE' ? 'DRAFT' : proposal.file_usage_state
}

export function sourceConfirmation(row, entry, multiple=false) {
  const identity={...(row.reviewData?.metadata?.engineering || row.source?.parsed_engineering || {})}
  if(multiple&&entry.reference?.design_name){identity.outcome_name=entry.reference.design_name;identity.series_name=entry.reference.design_name.replace(/\brev(?:ision)?\s*#?\s*\d+(?:\.\d+)?.*$/i,'').trim()||entry.reference.design_name}
  const file=multiple?{file_name:entry.file_name,file_edition_no:entry.file_edition_no,file_usage_state:entry.file_usage_state,file_revision_reason:entry.file_revision_reason}
    :{file_name:row.displayName,file_edition_no:row.editionNo,file_usage_state:row.fileState,file_revision_reason:row.revisionReason}
  const result={association_confirmed:true,data_parse_confirmed:true,document_role:entry.document_role||row.role,
    trajectory_kind:entry.trajectory_kind||row.kind||'',selected_extraction_id:entry.selected_extraction_id,
    measurement_locator:entry.measurement_locator,document_scope:entry.wellbore?.trim()?'WELLBORE':'WELL',
    block:entry.block.trim(),field:entry.field.trim(),well:entry.well.trim(),wellbore:entry.wellbore.trim(),site:entry.field.trim(),
    neighbor_candidates:[...(entry.neighbor_candidates||[])],neighbors_edited:!!entry.neighbors_edited,
    reference:entry.reference||row.reviewData?.proposed?.reference||{},...file}
  for(const key of ['outcome_name','series_name','business_revision','phase'])if(identity[key]!=null)result[key]=identity[key]
  result.activate_trajectory=file.file_usage_state==='ACTIVE'
  return result
}


// A report may contain survey points without becoming a survey source file.
export function parsedSourceRole(parsedRole, kind, fileName, fallback='ENGINEERING_REPORT') {
  if (['ENGINEERING_REPORT','TRAJECTORY_DATA','PRODUCTION_DATA','CEMENTING_DATA','WELL_SUMMARY'].includes(parsedRole)) return parsedRole
  if (kind==='DESIGN') return 'ENGINEERING_REPORT'
  if (kind==='ACTUAL' && /\.(csv|xlsx?|witsml|xml|las|wits|lis|wbp|sqlite3?|db)$/i.test(fileName)) return 'TRAJECTORY_DATA'
  return fallback
}
