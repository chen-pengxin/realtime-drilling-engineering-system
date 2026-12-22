<template>
  <ResizableDialog v-model="open" title="文件导入与解析" width="min(1180px, calc(100vw - 32px))" append-to-body :close-on-click-modal="false" :before-close="beforeClose">
    <div class="fixed-scope"><span>当前工程层级</span><strong>{{ fixedScopePath }}</strong></div>
    <div class="file-toolbar">
      <template v-if="!stagedReview">
        <input ref="fileInput" aria-label="批量选择文件" type="file" multiple hidden @change="selectImportFiles" />
        <input ref="folderInput" aria-label="批量选择文件夹" type="file" webkitdirectory directory multiple hidden @change="selectImportFiles" />
        <el-button icon="Plus" :disabled="uploading || reviewSaving || !defaultNodeId" @click="fileInput.click()">选择文件</el-button>
        <el-button icon="FolderOpened" :disabled="uploading || reviewSaving || !defaultNodeId" @click="folderInput.click()">选择文件夹</el-button>
      </template>
      <span v-if="rows.length">共 {{ rows.length }} 个文件</span>
    </div>
    <el-table :data="rows" border max-height="430" row-key="id">
      <el-table-column label="文件名称" min-width="230" show-overflow-tooltip><template #default="s">{{ rowFileNames(s.row) || s.row.file.name }}</template></el-table-column>
      <el-table-column label="文件夹路径" min-width="200" show-overflow-tooltip><template #default="s">{{ s.row.relativePath || '—' }}</template></el-table-column>
      <el-table-column label="工程层级" min-width="300" show-overflow-tooltip><template #default="s">{{ rowEngineeringPaths(s.row) }}</template></el-table-column>
      <el-table-column label="文件用途" width="115"><template #default="s">{{ (s.row.roles?.length?s.row.roles:[s.row.role]).map(role=>documentRoles[role]||'待识别').join('、') }}</template></el-table-column>
      <el-table-column label="文件版次" width="95"><template #default="s">{{ s.row.editionNo ? `第 ${s.row.editionNo} 版` : '—' }}</template></el-table-column>
      <el-table-column label="文件修订原因" width="110"><template #default="s"><el-button :icon="View" link type="primary" :disabled="!s.row.revisionReason" :aria-label="`查看${s.row.file.name}修订原因`" @click="showReason(s.row)" /></template></el-table-column>
      <el-table-column label="文件状态" width="95"><template #default="s">{{ stateLabels[s.row.status==='CONFIRMED'?s.row.fileState:'DRAFT'] || '草稿' }}</template></el-table-column>
      <el-table-column label="文件格式" width="95"><template #default="s">{{ formatForRow(s.row) }}</template></el-table-column>
      <el-table-column label="上传状态" width="100"><template #default="s"><el-tag :type="uploadTagType(s.row.uploadStatus)">{{ uploadStatusLabel(s.row.uploadStatus) }}</el-tag></template></el-table-column>
      <el-table-column label="解析状态" width="100"><template #default="s"><el-tag :type="parseTagType(s.row.parseStatus)">{{ parseStatusLabel(s.row.parseStatus) }}</el-tag></template></el-table-column>
      <el-table-column label="解析内容" width="95"><template #default="s"><el-button :icon="View" link type="primary" :disabled="!s.row.source?.source_id" :aria-label="`查看${s.row.file.name}解析数据`" @click="parsedData.show(Number(s.row.source.source_well_group_id || s.row.source.well_group_id || activeWellGroupId),s.row.source.source_id)" /></template></el-table-column>
      <el-table-column label="操作" width="125"><template #default="s"><el-button link type="primary" :disabled="s.row.status!=='PARSED' || uploading || reviewSaving" @click="editRow(s.row)">修改</el-button><el-button link type="danger" :disabled="uploading || reviewSaving" @click="removeRow(s.row)">移除</el-button></template></el-table-column>
    </el-table>
    <div v-if="error" class="error-text import-error">{{ error }}</div><div v-for="row in rows.filter(item=>item.error || item.scopeConflict)" :key="row.id" class="error-text import-error">{{row.file.name}}：{{row.error || row.scopeConflict}}</div>
    <el-progress v-if="uploading" :percentage="progress" class="import-progress" />
    <div class="confirmation-checks" v-if="rows.length"><el-checkbox v-model="associationConfirmed" :disabled="uploading || reviewSaving">确认关联层级正确</el-checkbox><el-checkbox v-model="parseConfirmed" :disabled="uploading || reviewSaving">确认数据解析正确</el-checkbox></div>
    <template #footer><el-button :disabled="uploading || reviewSaving" @click="close">取消</el-button><el-button type="primary" :loading="reviewSaving" :disabled="uploading || !reviewRows.length || reviewRows.length+completed.length!==rows.length || rows.some(row=>row.scopeConflict) || !associationConfirmed || !parseConfirmed" @click="confirmAllInlineReviews">确认</el-button></template>
  </ResizableDialog>
  <ResizableDialog v-model="selectionOpen" title="选择导入文件和文件夹" width="min(760px, calc(100vw - 32px))" append-to-body :close-on-click-modal="false">
    <div class="file-toolbar">
      <el-button @click="checkAllSelection">全选</el-button>
      <el-button @click="clearSelection">清空选择</el-button>
      <el-button icon="Plus" @click="fileInput.click()">添加文件</el-button>
      <el-button icon="FolderOpened" @click="folderInput.click()">添加文件夹</el-button>
      <span aria-live="polite">已选 {{ selectedFileCount }} / {{ selectionFiles.length }} 个文件</span>
    </div>
    <p class="scope-description">可批量勾选文件和文件夹；勾选文件夹将包含其全部子文件。</p>
    <el-tree ref="selectionTree" aria-label="待导入文件和文件夹" :data="selectionNodes" node-key="id" show-checkbox :default-expanded-keys="selectionNodes.map(node=>node.id)" class="import-selection-tree" @check="selectionChanged">
      <template #default="{ data }"><span>{{ data.label }}<small v-if="data.children">（{{ data.fileCount }} 个文件）</small></span></template>
    </el-tree>
    <template #footer><el-button @click="selectionOpen=false">取消</el-button><el-button type="primary" :disabled="!selectedFileCount" @click="confirmSelection">导入所选文件</el-button></template>
  </ResizableDialog>
  <ResizableDialog v-model="editOpen" title="修改文件信息与工程关联" width="min(860px, calc(100vw - 32px))" append-to-body :close-on-click-modal="false">
    <el-form v-if="editForm" label-position="top" class="file-edit-form">
      <el-form-item label="原始文件名"><el-input :model-value="editForm.file.name" readonly /></el-form-item>
      <el-form-item label="文件用途" required><el-select v-model="editForm.roles" multiple @change="editRoleChanged"><el-option v-for="(label,key) in documentRoles" :key="key" :label="label" :value="key" /></el-select></el-form-item>
        <el-form-item label="文件名称" required><el-input v-model="editForm.displayName" maxlength="255" @input="editForm.metadataEdited=true" /></el-form-item>
        <el-form-item label="文件版次" required><el-input-number v-model="editForm.editionNo" :min="1" :precision="0" :disabled="editForm.fileUnchanged" @change="editForm.metadataEdited=true" /></el-form-item>
        <el-form-item label="确认后文件状态" required><el-select v-model="editForm.fileState"><el-option v-for="(label,key) in stateLabels" :key="key" :label="label" :value="key" /></el-select></el-form-item>
        <el-form-item label="文件修订原因" class="wide-field"><el-input v-model="editForm.revisionReason" type="textarea" :rows="3" maxlength="1000" show-word-limit /></el-form-item>
      <el-form-item v-if="multipleDatasets(editForm)" label="导入轨迹与测量数据" class="wide-field"><el-select v-model="editForm.extractionIds" multiple filterable @change="editExtractionsChanged"><el-option v-for="item in datasetOptions(editForm)" :key="item.extraction_id" :value="item.extraction_id" :label="`${item.label} · ${item.row_count} 条`" /></el-select><span class="field-hint">默认全选；取消选择的数据仅保留在解析结果中，不写入工程业务表。</span></el-form-item>
      <el-form-item v-if="importCategoryOptions(editForm).length" label="导入数据类别" class="wide-field"><el-select v-model="editForm.importCategories" multiple filterable><el-option v-for="item in importCategoryOptions(editForm)" :key="item.key" :value="item.key" :label="`${item.label} · ${item.count} 条`" /></el-select><span class="field-hint">默认全选。原始文件始终保留，取消的类别不写入工程业务表。</span></el-form-item>
      <el-form-item v-if="historySurveys(editForm).length>1" label="当前实钻测斜版本" class="wide-field">
        <el-select v-model="editForm.currentSurveyId" @change="editForm.surveySelectionEdited=true">
          <el-option v-for="entry in historySurveys(editForm)" :key="entry.selected_extraction_id" :value="entry.selected_extraction_id" :label="entry.label" />
        </el-select>
        <span class="field-hint">同一井眼的其他测斜来源保存为独立历史版本。</span>
      </el-form-item>
      <section v-for="(entry,index) in (editForm.reviewItems || [editForm.review])" :key="entry.selected_extraction_id || index" class="association-fields wide-field">
        <h4 v-if="entry.label">{{ entry.label }}</h4>
        <div class="file-edit-form">
          <el-form-item v-if="entry.trajectory_kind==='ACTUAL'&&!entry.reference?.survey_source" label="测斜版本">
            <el-checkbox v-model="entry.full_snapshot">完整新版本（不合并历史测点）</el-checkbox>
          </el-form-item>
          <template v-if="entry.reference?.survey_source">
            <el-form-item label="来源指北方向" required>
              <el-select v-model="entry.reference.north_reference" @change="entry.referenceEdited=true">
                <el-option label="网格北" value="GRID_NORTH"/><el-option label="真北" value="TRUE_NORTH"/><el-option label="磁北" value="MAGNETIC_NORTH"/>
              </el-select>
            </el-form-item>
            <el-form-item v-if="entry.reference.north_reference && entry.reference.north_reference!=='GRID_NORTH'" label="子午线收敛角（°）">
              <el-input-number v-model="entry.reference.meridian_convergence" :precision="6" :min="-180" :max="180" :controls="false" @change="entry.referenceEdited=true"/>
            </el-form-item>
            <el-form-item v-if="entry.reference.north_reference==='MAGNETIC_NORTH'" label="磁偏角（°）" required>
              <el-input-number v-model="entry.reference.magnetic_declination" :precision="6" :min="-180" :max="180" :controls="false" @change="entry.referenceEdited=true"/>
            </el-form-item>
          </template>
          <el-form-item label="区块" required><el-input v-model="entry.block" :disabled="editForm.reviewLocks.block" @change="refreshEditedDefaults" /></el-form-item>
          <el-form-item label="井组" required><el-input v-model="entry.well_group" :disabled="editForm.reviewLocks.well_group" @change="refreshEditedDefaults" /></el-form-item>
          <el-form-item label="井" required><el-input v-model="entry.well" :disabled="editForm.reviewLocks.well" @change="refreshEditedDefaults" /></el-form-item>
          <el-form-item label="井眼"><el-select v-model="entry.wellbore" filterable allow-create clearable :disabled="editForm.reviewLocks.wellbore" placeholder="选择井眼或填写原文名称" @change="refreshEditedDefaults"><el-option v-for="name in boreOptions(entry)" :key="name" :value="name" :label="name" /></el-select></el-form-item>
          <el-form-item label="关联邻井" class="wide-field"><el-select v-model="entry.neighbor_candidates" multiple filterable @change="entry.neighbors_edited=true"><el-option v-for="option in editForm.reviewData?.neighbor_options || []" :key="option.wellbore_id" :value="`id:${option.wellbore_id}`" :label="neighborOptionLabel(option)" /></el-select></el-form-item><p class="wide-field">候选井眼来自当前井组。防碰计算会按轨迹范围和位置不确定性进行空间初筛。</p>

        </div>
      </section>
    </el-form>
    <div v-if="editError" class="error-text">{{editError}}</div>
    <template #footer><el-button @click="editOpen=false">取消</el-button><el-button type="primary" :loading="defaultsLoading" @click="saveEditedRow">确认</el-button></template>
  </ResizableDialog>
  <ResizableDialog v-model="reasonOpen" title="文件修订原因" width="560px" append-to-body><p class="reason-content">{{ reasonText }}</p><template #footer><el-button @click="reasonOpen=false">关闭</el-button></template></ResizableDialog>
  <ParsedBusinessDataDialog ref="parsedData" @changed="associationConfirmed=false;parseConfirmed=false" />
</template>

<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import { computed, ref, nextTick, markRaw } from 'vue'
import { ElMessage } from 'element-plus'
import { View } from '@element-plus/icons-vue'
import ParsedBusinessDataDialog from './ParsedBusinessDataDialog.vue'
import { uploadSurveySource, sourceReview, confirmSourceReview } from '@/api/drillingRegistry'
import { libraryDocument, proposeLibraryFile, discardStagedDocument } from '@/api/engineeringLibrary'
import { fileDisplayName } from '@/utils/fileNames'
import {historySurveys,currentSurvey,sourceConfirmation, initialSourceState, sourceDatasets,parsedSourceRole,neighborOptionLabel,normalizeSourceIdentity} from '@/utils/sourceImport'
import { catalogFileTargetAllowed, catalogUploadError, catalogBoreConflict } from '@/utils/engineeringCatalog'
import { mergeImportFiles, importSelectionTree, selectedImportFiles } from '@/utils/importFileSelection'
import { isUnconfirmedSource, stagedSourceRow } from '@/utils/stagedSources'

const props = defineProps({ nodes: { type: Array, default: () => [] }, documentRoles: Object, wellGroupId: Number })
const emit = defineEmits(['uploaded'])
const open = ref(false), uploading = ref(false), defaultNodeId = ref(null), rows = ref([]), fileInput = ref(), folderInput = ref(), error = ref(''), activeWellGroupId = ref(null), activeBlockId = ref(null), activeScopeType = ref(''), activeNodeId = ref(null), reviewSaving = ref(false), associationConfirmed = ref(false), parseConfirmed = ref(false)
const versionTarget = ref(null)
const stagedReview = ref(false)
const selectionOpen = ref(false), selectionFiles = ref([]), selectionTree = ref(), selectedFileCount = ref(0)
const selectionNodes = computed(() => importSelectionTree(selectionFiles.value))
const treeProps = { label:'label', children: 'children', disabled: 'disabled' }
const nodeMap = computed(() => new Map(props.nodes.map(n => [Number(n.node_id), n])))
const targetTree = computed(() => {
  const all = new Map(props.nodes.map(n => [Number(n.node_id), n]))
  const inScope = n => {
    if (Number(n.node_id) === Number(activeNodeId.value)) return true
    if (n.node_type === 'BLOCK') return Number(n.block_id) === Number(activeBlockId.value)
    if (activeScopeType.value === 'BLOCK') return Number(n.block_id) === Number(activeBlockId.value)
    let current=n, seen=new Set()
    while(current && !seen.has(Number(current.node_id))){ if(Number(current.parent_id)===Number(activeNodeId.value)) return true; seen.add(Number(current.node_id)); current=all.get(Number(current.parent_id)) }
    return false
  }
  const available = props.nodes.filter(inScope)
  const nodes = available.map(n => ({ ...n, children: [], disabled: !catalogFileTargetAllowed(n) }))
  const map = new Map(nodes.map(n => [Number(n.node_id), n])), roots = []
  nodes.forEach(n => { const parent = map.get(Number(n.parent_id)); if (parent) parent.children.push(n); else roots.push(n) })
  // Keep an empty block selectable. It is still the user's explicit import
  // scope; if no storage well_group exists, submit() reports that prerequisite.
  return roots.filter(n => n.node_type !== 'BLOCK' || n.children.length || activeScopeType.value === 'BLOCK')
})
const nodeFor = id => nodeMap.value.get(Number(id))
const nodePath = id => nodeFor(id)?.engineering_path || ''
const fixedScopePath = computed(() => nodePath(activeNodeId.value) || nodePath(defaultNodeId.value))
const parsedPath = (engineering, metadata={}) => { const e=normalizeSourceIdentity(engineering||{}); return [e.block||e.block_name, e.well_group||e.well_group_name, e.well||e.well_name, e.wellbore||e.wellbore_name].filter(Boolean).join(' / ') || metadata?.import_scope_path || '未识别，待确认' }
const uploadStatusLabel = value => ({PENDING:'待上传',UPLOADING:'上传中',SUCCESS:'已上传',FAILED:'上传失败'}[value]||'待上传')
const uploadTagType = value => ({SUCCESS:'success',FAILED:'danger',UPLOADING:'warning'}[value]||'info')
const parseStatusLabel = value => ({PENDING:'待解析',PARSING:'解析中',PARSED:'待确认',CONFIRMED:'已确认',FAILED:'解析失败'}[value]||'待解析')
const parseTagType = value => ({CONFIRMED:'success',PARSED:'warning',FAILED:'danger',PARSING:'warning'}[value]||'info')
function parsedContent(row) {
  const extractions = row.reviewData?.extractions || []
  if (extractions.length) return extractions.map(item => `${item.kind==='DESIGN'?'设计':item.measurement_locator?'随钻测量':'实测'} ${item.row_count} 点，测深 ${item.first_md}～${item.last_md} m`).join('；')
  const metadata=row.source?.parsed_metadata||row.source?.parsedMetadata||{}
  const engineering=row.source?.parsed_engineering||metadata.engineering||{}
  const tables=metadata.tables||metadata.trajectories||metadata.extractions||[]
  const count=Array.isArray(tables)?tables.length:0
  const names={block:'区块',well_group:'井组',well:'井',wellbore:'井眼',oilfield:'油田'}
  const fields=Object.entries(names).filter(([key])=>typeof engineering[key]==='string'&&engineering[key].trim()).map(([key,label])=>`${label}：${engineering[key]}`).join('；')
  return [(row.source?.source_format||metadata.format)&&`格式 ${row.source?.source_format||metadata.format}`,count&&`识别 ${count} 组数据`,fields,row.source?.parse_status==='REVIEW_REQUIRED'?'解析需复核':''].filter(Boolean).join('；')|| (row.status==='FAILED'?row.error:'等待文件解析')
}
function generatedName(node, role, kind, edition=1) {
  const path=String(node?.engineering_path||'').split(' / ').filter(Boolean)
  let owner=node?.wellbore_name || node?.node_name || path.at(-1) || node?.well_name || '工程'
  if(node?.node_type==='WELLBORE'&&node?.well_name&&!owner.toLowerCase().startsWith(node.well_name.toLowerCase()))owner=`${node.well_name}_${owner}`
  const type={ENGINEERING_REPORT:'工程设计',TRAJECTORY_DATA:'测斜数据',PRODUCTION_DATA:'钻井报表',CEMENTING_DATA:'固井数据',WELL_SUMMARY:'完井数据'}[kind==='DESIGN'?'ENGINEERING_REPORT':role]||'工程设计'
  return `${owner.replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_')}_${type}_${edition}`
}
const completed = computed(() => rows.value.filter(r => ['SUCCESS','CONFIRMED'].includes(r.status)))
const pending = computed(() => rows.value.filter(r => r.status !== 'SUCCESS'))
const reviewRows = computed(() => rows.value.filter(r => r.status === 'PARSED' && r.review))
const progress = computed(() => Math.round(100 * rows.value.filter(r => ['PARSED','CONFIRMED','SUCCESS','FAILED'].includes(r.status)).length / Math.max(rows.value.length,1)))
const sizeText = size => size >= 1048576 ? `${(size / 1048576).toFixed(1)} MB` : `${Math.ceil(size / 1024)} KB`
let serial = 0, batchStarted = 0, batchStartedAt = '', parsedReadyAt = 0
function show(node) {
  stagedReview.value = false
  versionTarget.value = null
  selectionOpen.value=false;selectionFiles.value=[];selectedFileCount.value=0
  uploading.value = false
  reviewSaving.value = false
  activeWellGroupId.value = node?.well_group_id || props.wellGroupId
  activeBlockId.value = node?.block_id || props.nodes.find(item => Number(item.well_group_id) === Number(activeWellGroupId.value))?.block_id || null
  if (!activeWellGroupId.value && node?.node_type === 'BLOCK') {
    activeWellGroupId.value = props.nodes.find(item => item.node_type === 'WELL_GROUP' && Number(item.block_id) === Number(node.block_id))?.well_group_id || props.nodes.find(item => item.node_type === 'WELL_GROUP')?.well_group_id || null
  }
  activeScopeType.value = node?.node_type || ''
  activeNodeId.value = node?.node_id || null
  defaultNodeId.value = catalogFileTargetAllowed(node) ? Number(node.node_id) : null
  batchStarted=0;parsedReadyAt=0;rows.value = []; error.value = ''; associationConfirmed.value = false; parseConfirmed.value = false; open.value = true
}
async function showStaged(node, files) {
  show(node);stagedReview.value=true;uploading.value=true
  batchStarted=performance.now();batchStartedAt=new Date().toISOString()
  rows.value=files.filter(isUnconfirmedSource).map(file=>stagedSourceRow(file,++serial,defaultNodeId.value))
  const queue=[...rows.value]
  try {
    await Promise.all(Array.from({length:Math.min(4,queue.length)},async()=>{
      while(queue.length){
        const row=queue.shift()
        try {
          await loadReview(row)
          if(row.reviewData.status==='CONFIRMED'){
            row.status='CONFIRMED';row.parseStatus='CONFIRMED';row.fileState=row.reviewData.confirmed?.file_usage_state||'ACTIVE'
            continue
          }
          const identity=row.reviewData.metadata?.engineering||{}
          row.kind=row.review?.trajectory_kind||identity.trajectory_kind||row.reviewData.metadata?.trajectory_kind||''
          row.role=parsedSourceRole(identity.document_role,row.kind,row.file.name,row.role)
          row.roles=[...new Set([row.role,...(identity.document_roles||row.reviewData.metadata?.document_roles||[])])].filter(role=>props.documentRoles?.[role])
          await initializeMetadata(row)
          row.status='PARSED';row.parseStatus='PARSED'
        }catch(e){row.status='FAILED';row.parseStatus='FAILED';row.error=e.response?.data?.msg||e.message||'解析结果读取失败'}
      }
    }))
    reserveBatchEditions();parsedReadyAt=performance.now()
  }finally{uploading.value=false}
}
async function showVersion(row) {
  try {
    const node=nodeFor(row.node_id)
    if(!node)throw Error('请刷新工程目录后重试')
    const document=await libraryDocument(node.well_group_id,row.document_id)
    show(node);versionTarget.value=document
  } catch(e) { ElMessage.error(e.response?.data?.msg || e.message) }
}
function refreshDisplayName(row) { if (!versionTarget.value) row.displayName = generatedName(nodeFor(row.nodeId), row.role, row.kind, 1) }
function changeTarget(row) { const type = nodeFor(row.nodeId)?.node_type; row.kind = type === 'PLAN' ? 'DESIGN' : type === 'SURVEY' ? 'ACTUAL' : ''; row.error = ''; refreshDisplayName(row) }
function inferRole(file) { const name=file.name.toLowerCase(); if(/测斜|井斜|survey|trajectory|witsml/.test(name))return 'TRAJECTORY_DATA'; if(/固井|cement/.test(name))return 'CEMENTING_DATA'; if(/完井|完井卡片|completion|wellsummary/.test(name))return 'WELL_SUMMARY'; if(/班报|日报|钻井报表|drilling[ _-]*report|daily[ _-]*report/.test(name))return 'PRODUCTION_DATA'; return 'ENGINEERING_REPORT' }
function addFiles(inputFiles) {
  if(!batchStarted){batchStarted=performance.now();batchStartedAt=new Date().toISOString()}
  const files = [...inputFiles].filter(file => file && file.size >= 0 && !file.name.startsWith('.'))
  if(versionTarget.value){if(files.length!==1)return ElMessage.warning('更新文件时请选择一个文件');rows.value=[]}
  const added=[]
  for (const file of files) {
    const relativePath=file.webkitRelativePath||file.name
    if (rows.value.some(r => r.file.name === file.name && r.file.size === file.size && r.file.lastModified === file.lastModified && r.relativePath === relativePath)) continue
    const role=versionTarget.value?.document_role || inferRole(file); const kind=versionTarget.value?.trajectory_kind || ''; const row = { id: ++serial, file, relativePath, displayName: versionTarget.value?.display_name || generatedName(nodeFor(defaultNodeId.value),role,kind,versionTarget.value?.latest_edition_no?Number(versionTarget.value.latest_edition_no)+1:1), nodeId: defaultNodeId.value, role, roles:[role], kind, status: 'PENDING', uploadStatus: 'PENDING', parseStatus: 'PENDING', error: '' }; changeTarget(row);if(versionTarget.value?.trajectory_kind)row.kind=versionTarget.value.trajectory_kind; rows.value.push(row); added.push(rows.value[rows.value.length - 1])
  }
  if(added.length){associationConfirmed.value=false;parseConfirmed.value=false}
  if (!versionTarget.value && added.length) autoParseRows(added)
}
async function selectImportFiles(event) {
  const files=[...(event.target.files||[])]; event.target.value=''
  if (!files.length) return
  if (versionTarget.value) return addFiles(files)
  const previous=selectionOpen.value ? selectionTree.value?.getCheckedKeys(true) || [] : []
  const priorFiles=selectionOpen.value ? selectionFiles.value : []
  const merged=mergeImportFiles(priorFiles,files)
  if (!merged.length) return
  selectionFiles.value=merged
  selectionOpen.value=true
  await nextTick()
  selectionTree.value.setCheckedKeys([...previous,...selectionFiles.value.slice(priorFiles.length).map((_,i)=>'file:'+(i+priorFiles.length))])
  selectionChanged()
}
function selectionChanged() { selectedFileCount.value=selectedImportFiles(selectionFiles.value,selectionTree.value?.getCheckedKeys(true)||[]).length }
function checkAllSelection() { selectionTree.value.setCheckedKeys(selectionFiles.value.map((_,i)=>'file:'+i));selectionChanged() }
function clearSelection() { selectionTree.value.setCheckedKeys([]);selectionChanged() }
function confirmSelection() {
  const files=selectedImportFiles(selectionFiles.value,selectionTree.value.getCheckedKeys(true))
  selectionOpen.value=false;selectionFiles.value=[];selectedFileCount.value=0
  addFiles(files)
}
async function discardRow(row){
  if(!row.source?.staged_new||['SUCCESS','CONFIRMED'].includes(row.status))return
  await discardStagedDocument(Number(row.source.source_well_group_id||row.source.well_group_id||activeWellGroupId.value),row.source.source_id)
  row.source.staged_new=false
}
async function removeRow(row) {
  reviewSaving.value=true;error.value=''
  try{await discardRow(row);rows.value=rows.value.filter(r=>r.id!==row.id);associationConfirmed.value=false;parseConfirmed.value=false}
  catch(e){error.value=e.response?.data?.msg||e.message||'未能移除文件'}
  finally{reviewSaving.value=false}
}
async function autoParseRows(items) {
  error.value=''; uploading.value=true
  const queue=[...items]
  const parseOne=async row=>{
    if (row.status!=='PENDING') return
    const target=parseInvalid(row); if(target){row.error=target;row.status='FAILED';row.uploadStatus='FAILED';row.parseStatus='FAILED';return}
    row.startedAt=performance.now();row.timings={};row.status='UPLOADING'; row.uploadStatus='UPLOADING'; row.parseStatus='PARSING'; row.error=''
    try {
      const node=nodeFor(row.nodeId), storageWellGroupId=node?.well_group_id||activeWellGroupId.value
      if(!storageWellGroupId) throw Error('当前工程范围没有可用的文件存储井组，请先建立井组')
      const requestedRole = row.role
      const awaitingKind = ['TRAJECTORY_DATA','TRAJECTORY_REPORT'].includes(requestedRole) && !row.kind
      // Classification depends on the parsed tables. Stage the source first;
      // the reviewed purpose and kind are submitted by confirmAllInlineReviews.
      // Immutable parser payloads can contain thousands of stations. Keep them
      // outside the table's deep reactive traversal; only editable row fields
      // and the small confirmation form need to drive rendering.
      row.source=markRaw(await uploadSurveySource(storageWellGroupId,row.file,{nodeId:row.nodeId,sourcePath:row.relativePath||row.file.name,documentRole:awaitingKind?'REFERENCE':requestedRole,trajectoryKind:awaitingKind?'':row.kind,deferTrajectory:true},{silentError:true}))
      row.timings={...row.source?.timings,upload_network_ms:performance.now()-row.startedAt};
      const parsedEngineering=row.source?.parsed_engineering||row.source?.parsed_metadata?.engineering||{}
      const parsedKind=parsedEngineering.trajectory_kind||row.source?.parsed_metadata?.trajectory_kind||''
      if(['DESIGN','ACTUAL'].includes(parsedKind) && !['DESIGN','ACTUAL'].includes(row.kind)) row.kind=parsedKind
      const parsedRole=parsedEngineering.document_role||(awaitingKind?requestedRole:row.source?.parsed_metadata?.document_role)||''
      if(parsedRole && Object.prototype.hasOwnProperty.call(props.documentRoles || {},parsedRole)) row.role=parsedRole
      refreshDisplayName(row)
      row.uploadStatus='SUCCESS'
      await loadReview(row)
      if (!['DESIGN','ACTUAL'].includes(row.kind)) {
        const kinds = [...new Set((row.reviewData?.extractions || []).map(item => item.kind).filter(kind => ['DESIGN','ACTUAL'].includes(kind)))]
        if (kinds.length === 1) row.kind = kinds[0]
      }
      row.role=parsedSourceRole(parsedRole,row.kind,row.file.name,row.role);row.roles=[...new Set([row.role,...(row.reviewData?.status==='CONFIRMED'?row.reviewData.confirmed?.document_roles||[]:parsedEngineering.document_roles||row.source?.parsed_metadata?.document_roles||[])])].filter(role=>props.documentRoles?.[role])
      await initializeMetadata(row)
      row.status='PARSED'; row.parseStatus='PARSED'
    } catch(e) { row.status='FAILED';row.uploadStatus='FAILED';row.parseStatus='FAILED';row.error=e.response?.data?.msg||e.message||'解析失败' }
  }
  try {
    // Office/PDF parsing is CPU and I/O heavy. Keep a small bounded worker
    // pool so a folder containing independent wells does not wait for every
    // document serially, while avoiding an unbounded burst against the
    // parser and MySQL.
    const workerCount=Math.min(4,queue.length)
    await Promise.all(Array.from({length:workerCount},async()=>{while(queue.length) await parseOne(queue.shift())}))
    const failed=items.filter(row=>row.status==='FAILED').length
    if(failed)error.value=`本批 ${items.length} 个文件：${items.length-failed} 个解析完成，${failed} 个解析失败。失败原因见下方文件列表。`
    reserveBatchEditions();await nextTick();for(const row of items)if(row.status==='PARSED')row.timings={...row.timings,upload_to_review_render_ms:performance.now()-row.startedAt};parsedReadyAt=performance.now()
  } finally { uploading.value=false }
}
function reviewLocksFor(scope) {
  const value=String(scope||'').toUpperCase()
  return {block:['BLOCK','WELL_GROUP','WELL','WELLBORE'].includes(value),well_group:['WELL_GROUP','WELL','WELLBORE'].includes(value),well:['WELL','WELLBORE'].includes(value),wellbore:value==='WELLBORE'}
}
function datasetOptions(row){return sourceDatasets(row.reviewData)}
function boreOptions(entry){
  const wells=props.nodes.filter(node=>node.node_type==='WELL'&&[node.well_name,node.well_code,node.node_name].includes(entry.well)&&(!entry.well_group||[node.well_group_name,nodeFor(node.parent_id)?.node_name].includes(entry.well_group)))
  const ids=new Set(wells.map(node=>Number(node.well_id)))
  return [...new Set(props.nodes.filter(node=>node.node_type==='WELLBORE'&&ids.has(Number(node.well_id))).map(node=>node.wellbore_name||node.node_name).filter(Boolean))]
}
const categoryNames={basic:'基础信息',targets:'靶区数据',design_nodes:'设计轨道节点',design_details:'设计轨道测点',survey:'实钻轨迹测点',target_points:'实钻入靶记录',formations:'地层数据',bha_runs:'钻具组合',stabilizers:'稳定器',motors:'螺杆数据',bits:'钻头数据',drilling_time:'钻时数据',mud_performance:'钻井液性能',drilling_logs:'钻井日志',borehole_diameters:'井径',drilling_reports:'钻井报表',drilling_activities:'作业记录',business_measurements:'钻井参数数据',trajectories:'轨迹数据'}
function importCategoryOptions(row){
  const review=row?.reviewData||{},metadata=review.metadata||row?.source?.parsed_metadata||{},tables=metadata.engineering_tables||{}
  const datasets=datasetOptions(row), options=[], trajectoryRows=datasets.filter(item=>Number.isInteger(item.extraction_id))
  const sameTrajectory=(key)=>trajectoryRows.some(item=>item.row_count>0&&(key==='survey'&&item.kind==='ACTUAL'||key==='design_details'&&item.kind==='DESIGN'))
  const add=(key,count)=>{if(count>0&&!sameTrajectory(key))options.push({key,label:categoryNames[key]||key,count})}
  if(Array.isArray(review.import_categories)){
    for(const item of review.import_categories)add(item.key,Number(item.count||0))
  }else{
    for(const [key,value] of Object.entries(tables)){
      if(['locators','unit_metadata','source_metadata'].includes(key))continue
      add(key,Array.isArray(value)?value.length:value&&typeof value==='object'&&Object.keys(value).length?1:0)
    }
    add('business_measurements',(metadata.business_measurements?.records||[]).length)
  }
  const trajectoryLabel=trajectoryRows.length===1?trajectoryRows[0].label:categoryNames.trajectories
  if(trajectoryRows.length)options.push({key:'trajectories',label:trajectoryLabel,count:trajectoryRows.reduce((sum,item)=>sum+Number(item.row_count||0),0)})
  return options
}
function multipleDatasets(row){return datasetOptions(row).length>1}
function selectExtractions(row){
  const previous=new Map((row.reviewItems||[]).filter(entry=>entry.selected_extraction_id).map(entry=>[entry.selected_extraction_id,entry]))
  row.reviewItems=(row.extractionIds||[]).map(id=>{
    const table=datasetOptions(row).find(t=>String(t.extraction_id)===String(id))
    if(!table)return null
    if(previous.has(id))return previous.get(id)
    const saved=row.reviewData.confirmed?.associations?.find(a=>a.selected_extraction_id===id)
    const reference={...table.reference,...saved?.reference},form={...row.review}
    if(!row.reviewLocks.well&&reference.well_name)form.well=reference.well_name
    if(!row.reviewLocks.wellbore&&reference.wellbore_name)form.wellbore=reference.wellbore_name
    return {...form,label:table.label,selected_extraction_id:typeof id==='number'?id:undefined,
      measurement_locator:table.measurement_locator||reference.source_log_locator,
      trajectory_kind:table.kind,full_snapshot:!!reference.complete_simulation,
      document_role:table.measurement_locator?'PRODUCTION_DATA':table.kind==='DESIGN'?'ENGINEERING_REPORT':'TRAJECTORY_DATA',
      import_categories:[...(row.importCategories||[])],reference}
  }).filter(Boolean)
  const versions=historySurveys(row)
  if(versions.length&&!versions.some(item=>item.selected_extraction_id===row.currentSurveyId))
    row.currentSurveyId=currentSurvey(row,versions[0])?.selected_extraction_id
}
async function loadReview(row) {
  try {
    const well_group=Number(row.source?.source_well_group_id||row.source?.well_group_id||activeWellGroupId.value)
    const review=await sourceReview(well_group,row.source.source_id,true)
    const p=normalizeSourceIdentity((review?.status==='CONFIRMED'?review.confirmed:review?.proposed)||{}),e=normalizeSourceIdentity(p.engineering||p)
    const linked=review?.associations?.length===1?review.associations[0]:{}
    row.reviewData=markRaw(review)
    const scopeNode=row.existing?nodeFor(review.metadata?.import_scope_node_id)||nodeFor(row.nodeId):null
    if(scopeNode)row.nodeId=Number(scopeNode.node_id)
    const scopeType=scopeNode?.node_type||activeScopeType.value
    row.reviewLocks=reviewLocksFor(scopeType)
    row.review={block:p.block||e.block||e.block_name||linked.block_name||'',well_group:p.well_group||e.well_group||e.well_group_name||linked.well_group_name||'',well:p.well||e.well||linked.well_code||linked.well_name||'',wellbore:p.wellbore||e.wellbore||linked.wellbore_code||linked.wellbore_name||'',neighbor_candidates:[...(p.neighbor_candidates||e.neighbor_candidates||[])],neighbors_edited:false}
    // The selected scope is authoritative, including when the source omits
    // an ancestor or names the well differently. Never lock an empty parser
    // result in place of the actual engineering relationship.
    const fixedNames = (scopeNode?.engineering_path||fixedScopePath.value).split(' / ')
    for (const [index, key] of ['block', 'well_group', 'well', 'wellbore'].entries()) {
      if (row.reviewLocks[key] && fixedNames[index]) row.review[key] = fixedNames[index]
    }
    row.scopeConflict=multipleDatasets(row)?'':catalogBoreConflict(scopeType,e.wellbore||p.wellbore,row.review.wellbore)
    const categoryOptions=importCategoryOptions(row),confirmedCategories=review.confirmed?.import_categories
    row.importCategories=categoryOptions.map(item=>item.key).filter(key=>!Array.isArray(confirmedCategories)||confirmedCategories.includes(key))
    if(multipleDatasets(row)){
      const saved=review.confirmed?.associations||[]
      row.currentSurveyId=saved.find(a=>a.activate_trajectory&&a.reference?.survey_source)?.selected_extraction_id
      const confirmedIds=saved.map(a=>a.selected_extraction_id).filter(value=>value!=null)
      row.extractionIds=confirmedIds.length?confirmedIds:datasetOptions(row).map(item=>item.extraction_id)
      selectExtractions(row)
    }else if(datasetOptions(row).length===1){
      const item=datasetOptions(row)[0]
      row.review.selected_extraction_id=typeof item.extraction_id==='number'?item.extraction_id:undefined
      row.review.measurement_locator=item.measurement_locator||''
      row.review.trajectory_kind=item.kind||''
      row.review.full_snapshot=!!item.reference?.complete_simulation
      if(item.reference?.survey_source){row.review.reference={...item.reference};row.review.label=item.label}
      if(!row.reviewLocks.well&&item.reference?.well_name)row.review.well=item.reference.well_name
      if(!row.reviewLocks.wellbore&&item.reference?.wellbore_name)row.review.wellbore=item.reference.wellbore_name
      if(item.measurement_locator){row.role='PRODUCTION_DATA';row.kind=''}
    }
  } catch(e) { row.error=e.response?.data?.msg||e.message||'解析结果读取失败';throw e }
}
async function confirmAllInlineReviews() {
  if(!associationConfirmed.value||!parseConfirmed.value||!reviewRows.value.length)return
  reviewSaving.value=true;error.value='';const confirmStarted=performance.now()
  try {
    for(const row of reviewRows.value){
      if(multipleDatasets(row)&&!row.reviewItems?.length)throw Error(`${row.file.name}：请选择需要导入的轨迹数据表`)
      const associations=(row.reviewItems||[row.review]).map(f=>{
        const kind=f.trajectory_kind||row.kind||'',role=f.document_role||row.role
        if(f.reference?.survey_source&&row.fileState==='ACTIVE'&&row.importCategories?.includes('trajectories')){
          const ref=f.reference
          if(!ref.north_reference)throw Error(`${row.file.name}：请在“修改”中核对${f.label}的来源指北方向`)
          if(ref.north_reference!=='GRID_NORTH'&&ref.meridian_convergence==null&&!ref.crs)
            throw Error(`${row.file.name}：请在“修改”中填写${f.label}的子午线收敛角`)
          if(ref.north_reference==='MAGNETIC_NORTH'&&ref.magnetic_declination==null)
            throw Error(`${row.file.name}：请在“修改”中填写${f.label}的磁偏角`)
        }
        if(['TRAJECTORY_DATA','TRAJECTORY_REPORT'].includes(role)&&!['DESIGN','ACTUAL'].includes(kind))throw Error(`${row.file.name}：请选择设计方案或实钻测斜`)
        f.import_categories=[...(row.importCategories||[])]
        return sourceConfirmation(row,f,multipleDatasets(row))
      })
      const confirmed=multipleDatasets(row)?{association_confirmed:true,data_parse_confirmed:true,import_categories:[...(row.importCategories||[])],associations}:associations[0]
      const well_group=Number(row.source?.source_well_group_id||row.source?.well_group_id||activeWellGroupId.value)
      const rowConfirmStarted=performance.now();row.source=markRaw({...row.source,...await confirmSourceReview(well_group,row.source.source_id,{status:'CONFIRMED',confirmed,note:row.revisionReason||'文件导入确认'},true)})
      const publications=Array.isArray(row.source.publication)?row.source.publication:[row.source.publication].filter(Boolean)
      row.timings={...row.timings,...row.source.timings,publication_ms:publications.reduce((total,item)=>total+Number(item.publication_ms||0),0),confirmation_network_ms:performance.now()-rowConfirmStarted};row.status='CONFIRMED';row.parseStatus='CONFIRMED'
    }
    await nextTick();localStorage.setItem('drilling.lastImportTimings',JSON.stringify({started_at:batchStartedAt,completed_at:new Date().toISOString(),selection_to_confirmation_ms:performance.now()-batchStarted,confirmation_to_result_ms:performance.now()-confirmStarted,operator_review_ms:parsedReadyAt?confirmStarted-parsedReadyAt:0,rows:rows.value.map(r=>({name:r.file.name,source_id:r.source?.source_id,publication:r.source?.publication,timings:r.timings}))}));
    associationConfirmed.value=false;parseConfirmed.value=false
    ElMessage.success(`已确认 ${completed.value.length} 个文件的工程关联和解析结果`)
    await close()
  } catch(e) { error.value=e.response?.data?.msg||e.message||'确认失败' }
  finally { reviewSaving.value=false }
}
const stateLabels={DRAFT:'草稿',ACTIVE:'启用',FORBIDDEN:'禁用'}
const editOpen=ref(false),editForm=ref(null),editError=ref(''),defaultsLoading=ref(false),parsedData=ref(),reasonOpen=ref(false),reasonText=ref('')
let editedRow=null
const formatForRow=row=>String(row.source?.source_format==='text'?'TXT':row.source?.source_format||(/\.[a-z0-9]+$/i.exec(row.file.name)?.[0].slice(1))||'待识别').toUpperCase()
const rowFileNames=row=>row.displayName
const rowEngineeringPaths=row=>(row.reviewItems||[row.review]).filter(Boolean).map(entry=>[entry.block,entry.well_group,entry.well,entry.wellbore].filter(Boolean).join(' / ')).join('；')||fixedScopePath.value
function showReason(row){reasonText.value=row.revisionReason||'';reasonOpen.value=true}
async function proposal(row,entry,role){return proposeLibraryFile(Number(row.source?.source_well_group_id||row.source?.well_group_id||activeWellGroupId.value),row.nodeId||activeNodeId.value,{sourceId:row.source.source_id,documentRole:role,documentRoles:row.roles||[role],...entry})}
async function initializeMetadata(row){
  const scopeEntry=multipleDatasets(row)?{}:row.review
  const defaults=await proposal(row,scopeEntry,row.role)
  row.displayName=defaults.file_name;row.editionNo=defaults.file_edition_no;row.fileState=initialSourceState(row,defaults);row.revisionReason=defaults.file_revision_reason;row.fileUnchanged=defaults.file_unchanged;row.metadataEdited=false
}
function reserveBatchEditions(){
  const seen=new Set()
  for(const row of rows.value.filter(row=>row.status==='PARSED')){
    if(multipleDatasets(row))continue
    const prefix=rowEngineeringPaths(row)+'|'+row.role
    if(!row.fileUnchanged&&!row.metadataEdited){while(seen.has(prefix+'|'+row.editionNo)){row.editionNo++;row.displayName=row.displayName.replace(/_\d+$/,`_${row.editionNo}`)}}
    seen.add(prefix+'|'+row.editionNo)
  }
}
function editRow(row){editedRow=row;editError.value='';editForm.value={...row,roles:[...(row.roles||[row.role])],review:JSON.parse(JSON.stringify(row.review)),reviewItems:row.reviewItems?JSON.parse(JSON.stringify(row.reviewItems)):undefined,extractionIds:[...(row.extractionIds||[])],importCategories:[...(row.importCategories||[])]};editOpen.value=true}
async function refreshEditedDefaults(){defaultsLoading.value=true;editError.value='';try{await initializeMetadata(editForm.value)}catch(e){editError.value=e.response?.data?.msg||e.message}finally{defaultsLoading.value=false}}
async function editRoleChanged(){const row=editForm.value;row.role=row.roles[0]||'';if(row.role==='TRAJECTORY_DATA')row.kind='ACTUAL';else if(row.role==='ENGINEERING_REPORT')row.kind=(row.reviewData.extractions||[]).some(entry=>entry.kind==='DESIGN')?'DESIGN':'';else row.kind='';await refreshEditedDefaults()}
async function editExtractionsChanged(){selectExtractions(editForm.value);await refreshEditedDefaults()}
function saveEditedRow(){
  const row=editForm.value;editError.value=''
  if(!row.roles?.length){editError.value='请至少选择一种文件用途';return}
  if(!multipleDatasets(row)&&(!row.displayName?.trim()||!Number.isInteger(row.editionNo)||row.editionNo<1)){editError.value='请填写文件名称和正整数版次';return}
  if(multipleDatasets(row)&&!row.reviewItems?.length){editError.value='请选择需要导入的数据';return}
  for(const entry of row.reviewItems||[row.review]){if(!entry.block.trim()||!entry.well_group.trim()||!entry.well.trim()){editError.value='请核对区块、井组和井';return}}
  for(const other of rows.value){if(other.id===row.id||multipleDatasets(other)||multipleDatasets(row)||rowEngineeringPaths(other)!==rowEngineeringPaths(row))continue;if(other.displayName===row.displayName||other.role===row.role&&other.editionNo===row.editionNo){editError.value='同一工程层级的文件名称、文件用途与版次不能重复';return}}
  row.displayName=row.displayName?.trim();Object.assign(editedRow,row);associationConfirmed.value=false;parseConfirmed.value=false;editOpen.value=false
}
function invalid(row) {
  const node = nodeFor(row.nodeId)
  const targetError = catalogUploadError(node, row.role, ['TRAJECTORY_DATA','TRAJECTORY_REPORT'].includes(row.role) ? row.kind : '')
  if (targetError) return targetError
  if (row.displayName?.length > 255 || /[\u0000-\u001f\u007f]/.test(row.displayName || '')) return '系统名称最多255个字符，不能包含控制字符'
  if (row.file.size > 256 * 1024 * 1024) return '单文件不能超过 256 MB'
  return ''
}
function parseInvalid(row) {
  const node = nodeFor(row.nodeId)
  if (!catalogFileTargetAllowed(node)) return '请选择可编辑的区块、井组、井、井眼或资料目录'
  if (row.displayName?.length > 255 || /[\u0000-\u001f\u007f]/.test(row.displayName || '')) return '系统名称最多255个字符，不能包含控制字符'
  if (row.file.size > 256 * 1024 * 1024) return '单文件不能超过 256 MB'
  return ''
}
async function submit() {
  error.value = ''
  for (const row of pending.value) { row.error = invalid(row); if (row.error) error.value = '请修改列表中的关联对象或文件用途后上传' }
  if (error.value) return
  uploading.value = true
  try {
    for (const row of pending.value) {
      row.status = 'UPLOADING'; row.uploadStatus='UPLOADING'; row.parseStatus='PARSING'; row.error = ''
      const node = nodeFor(row.nodeId)
      try {
        const storageWellGroupId = node?.well_group_id || activeWellGroupId.value
        if (!storageWellGroupId) throw Error('当前工程范围没有可用的文件存储井组，请先建立井组')
        row.source = await uploadSurveySource(storageWellGroupId, row.file, { nodeId: row.nodeId, sourcePath: row.relativePath || row.file.name, documentRole: row.role, trajectoryKind: ['TRAJECTORY_DATA','TRAJECTORY_REPORT'].includes(row.role) ? row.kind : '', ...(versionTarget.value ? {documentId:versionTarget.value.document_id,expectedEditionNo:versionTarget.value.latest_edition_no} : {}) })
        row.status = 'SUCCESS'; row.uploadStatus='SUCCESS'; row.parseStatus='CONFIRMED'
      } catch (e) { row.status = 'FAILED'; row.uploadStatus='FAILED'; row.parseStatus='FAILED'; row.error = e.response?.data?.msg || e.message || '导入失败' }
    }
    if (completed.value.length === rows.value.length) {
      ElMessage.success(versionTarget.value ? completed.value[0].source.file_unchanged ? '文件内容已存在，未新增版次' : `已保存第 ${completed.value[0].source.edition_no} 版文件` : `已解析入库 ${completed.value.length} 个文件`)
      // Close and emit immediately so the caller opens the mandatory review
      // form. Waiting for a second “完成” click made parsing appear absent.
      await close()
    } else error.value = '部分文件未导入成功，可修改后继续上传'
  } finally { uploading.value = false }
}
async function close() {
  reviewSaving.value=true;error.value=''
  try{for(const row of rows.value)await discardRow(row)}
  catch(e){error.value=e.response?.data?.msg||e.message||'未能清理未确认文件，请重试';return false}
  finally{reviewSaving.value=false}
  open.value = false
  if (completed.value.length) emit('uploaded', completed.value.map(r => ({ ...r.source, target: nodeFor(r.nodeId) })))
  rows.value=[];editForm.value=null;editedRow=null
  return true
}
async function beforeClose(done) { if (!uploading.value&&!reviewSaving.value&&await close())done() }
defineExpose({ show, showVersion, showStaged })
</script>

<style scoped>
.engineering-path{line-height:1.7;font-weight:600}.scope-description{color:var(--el-text-color-secondary);line-height:1.7}.file-toolbar{display:flex;align-items:center;gap:12px;margin:4px 0 16px}.file-toolbar span,small{font-size:12px;color:var(--el-text-color-secondary)}.row-path{font-size:12px;line-height:1.6;white-space:normal;margin-top:0;color:var(--el-text-color-primary)}.parsed-path{font-size:12px;line-height:1.6;color:var(--el-text-color-secondary);margin-top:4px}.full{width:100%}.error-text{color:var(--el-color-danger);line-height:1.6}.import-error,.import-progress{margin-top:14px}
.version-summary{margin-bottom:18px}.version-summary :deep(.el-descriptions__label){width:110px;white-space:nowrap}.version-summary :deep(.el-descriptions__content){overflow-wrap:anywhere}
.inline-review{margin-top:16px;padding:14px;border:1px solid var(--el-border-color);border-radius:4px;background:var(--el-fill-color-lighter)}.inline-review-title{font-weight:600;color:var(--el-text-color-primary);margin-bottom:10px}.review-scope-tip{margin-bottom:12px}.file-review-row{padding:12px 0;border-top:1px solid var(--el-border-color-lighter)}.file-review-row:first-of-type{border-top:0}.dataset-selection{display:flex;align-items:center;gap:12px;margin-bottom:14px}.dataset-selection>.el-select{flex:1;min-width:0}.file-review-name{font-weight:600;color:var(--el-text-color-primary);margin-bottom:8px;overflow-wrap:anywhere}.inline-review-actions{display:flex;align-items:center;justify-content:flex-end;gap:18px;margin-top:12px;flex-wrap:wrap}.inline-review-actions :deep(.el-checkbox){margin-right:auto}
@media(max-width:600px){.file-toolbar{flex-wrap:wrap}.file-toolbar span{flex:1 1 220px}:deep(.el-form-item__content){flex-wrap:wrap;gap:8px}.target-select{margin-right:0;min-width:0}}
</style>

<style scoped>
.import-selection-tree{max-height:55vh;overflow:auto}.import-selection-tree small{color:var(--el-text-color-secondary)}.file-toolbar{flex-wrap:wrap}
.fixed-scope{display:flex;gap:14px;align-items:flex-start;line-height:1.6;margin-bottom:14px}.fixed-scope>span{white-space:nowrap;color:var(--el-text-color-secondary)}.fixed-scope strong{overflow-wrap:anywhere}.confirmation-checks{display:flex;justify-content:flex-end;gap:20px;flex-wrap:wrap;margin-top:20px;padding-top:14px;border-top:1px solid var(--el-border-color-light)}.confirmation-checks .el-checkbox{margin-right:0}.file-edit-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 18px}.file-edit-form .el-form-item{min-width:0}.file-edit-form .el-select,.file-edit-form .el-input-number{width:100%}.wide-field{grid-column:1/-1}.association-fields{border-top:1px solid var(--el-border-color-light);padding-top:14px}.association-fields h4{margin-top:0;overflow-wrap:anywhere}.reason-content{white-space:pre-wrap;line-height:1.7;overflow-wrap:anywhere}@media(max-width:650px){.file-edit-form{grid-template-columns:1fr}}
</style>
