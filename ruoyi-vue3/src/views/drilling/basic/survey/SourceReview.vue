<template>
  <ResizableDialog v-model="open" title="来源资料确认" width="860px" append-to-body :close-on-click-modal="false">
    <el-alert type="info" :closable="false" class="mb16">新导入资料需要核对工程归属、坐标基准和邻井关系；确认后才能生成轨迹版本或用于防碰评价。</el-alert>
    <el-form v-loading="loading" label-width="120px" @submit.prevent>
      <el-row :gutter="16">
        <el-col :sm="12" :xs="24"><el-form-item label="原始文件名">{{ source?.original_name || review?.source_path }}</el-form-item></el-col>
        <el-col :sm="12" :xs="24"><el-form-item label="确认状态"><el-tag :type="review?.status==='CONFIRMED'?'success':'warning'">{{ review?.status==='CONFIRMED'?'已确认':'需确认' }}</el-tag></el-form-item></el-col>
        <el-col v-if="review?.associations?.length" :span="24"><el-form-item label="已关联层级"><div><div v-for="association in review.associations" :key="`${association.node_id}-${association.document_role}-${association.trajectory_kind}`">{{ association.engineering_path }}</div></div></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="资料范围"><el-select v-model="form.document_scope" class="full"><el-option value="WELL" label="井/井眼资料"/><el-option value="WELL_GROUP" label="井组级资料"/></el-select></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="区块"><el-input v-model="form.block" maxlength="128" :disabled="lockBlock" placeholder="自动解析，可修改" /></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="井组 / 井组"><el-input v-model="form.well_group" maxlength="128" :disabled="lockWellGroup" placeholder="自动解析，可修改" /></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="归属井" :required="form.document_scope!=='WELL_GROUP'"><el-input v-model="form.well" maxlength="128" :disabled="form.document_scope==='WELL_GROUP'||lockWell" /></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="井眼"><el-input v-model="form.wellbore" maxlength="128" :disabled="lockWellbore" /></el-form-item></el-col>
        <el-col :sm="12" :xs="24"><el-form-item label="构造位置"><el-input v-model="form.structural_position" /></el-form-item></el-col>
        <el-col :sm="12" :xs="24"><el-form-item label="气田 / 开发区"><el-input v-model="form.oilfield" /></el-form-item></el-col>
        <el-col :span="24"><el-form-item label="行政位置"><el-input v-model="form.location" /></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="坐标参考系 CRS"><el-input v-model="form.crs" placeholder="未在原件明确时留空" /></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="坐标基准名称"><el-input v-model="form.coordinate_datum_name" placeholder="例如 北京54" /></el-form-item></el-col>
        <el-col :sm="8" :xs="24"><el-form-item label="深度基准"><el-input v-model="form.depth_datum" placeholder="例如 KB / MSL" /></el-form-item></el-col>
        <el-col :sm="12" :xs="24"><el-form-item label="首点北坐标"><el-input-number v-model="form.origin_north" :controls="false" :precision="6" class="full" /></el-form-item></el-col>
        <el-col :sm="12" :xs="24"><el-form-item label="首点东坐标"><el-input-number v-model="form.origin_east" :controls="false" :precision="6" class="full" /></el-form-item></el-col>
        <el-col :span="24">
          <el-collapse class="evidence-collapse">
            <el-collapse-item title="查看自动解析证据（只读）" name="evidence">
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="资料用途">{{review?.metadata?.engineering?.document_purpose||review?.metadata?.engineering?.document_role||'未识别'}}</el-descriptions-item>
                <el-descriptions-item label="来源阶段">{{review?.metadata?.engineering?.phase||'未识别'}}</el-descriptions-item>
                <el-descriptions-item label="盆地">{{review?.metadata?.engineering?.basin||'—'}}</el-descriptions-item>
                <el-descriptions-item label="构造位置">{{review?.metadata?.engineering?.structural_position||'—'}}</el-descriptions-item>
                <el-descriptions-item label="开发区块">{{review?.metadata?.engineering?.block||'—'}}</el-descriptions-item>
                <el-descriptions-item label="目标点">{{review?.metadata?.engineering?.target_metadata||'—'}}</el-descriptions-item>
                <el-descriptions-item label="解析诊断" :span="2">{{diagnosticText}}</el-descriptions-item>
              </el-descriptions>
              <el-table v-if="review?.metadata?.engineering_table_coverage?.length" :data="review.metadata.engineering_table_coverage" border size="small" max-height="260" class="coverage-table">
                <el-table-column prop="source_locator" label="来源定位" min-width="170"/>
                <el-table-column label="数据类别" min-width="130"><template #default="{row}">{{equipmentLabels[row.group]||row.group}}</template></el-table-column>
                <el-table-column prop="records" label="提取记录数" width="100"/>
                <el-table-column label="核对状态" width="120"><template #default="{row}"><el-tag :type="row.status==='REVIEW_REQUIRED'?'warning':'info'">{{({EXTRACTED:'已提取',EMPTY:'原表无数值',REVIEW_REQUIRED:'需核对'})[row.status]||row.status}}</el-tag></template></el-table-column>
              </el-table>
            </el-collapse-item>
          </el-collapse>
        </el-col>
        <el-col :span="24">
          <el-form-item label="邻井候选关系">
            <div class="neighbor-box">
              <WellboreSelect v-model="neighborIds" :rows="review?.neighbor_options||[]" multiple />
              <el-input v-model="form.neighborText" type="textarea" :rows="2" placeholder="也可手工编辑井号；只能填写当前工程目录中的井或井眼" />
              <el-alert v-if="review?.unresolved_neighbor_candidates?.length" type="warning" :closable="false" class="neighbor-warning">
                未映射候选：{{review.unresolved_neighbor_candidates.join('、')}}。请删除这些名称，或先在工程目录中关联对应井眼后再确认。
              </el-alert>
            </div>
          </el-form-item>
        </el-col>
        <el-col :span="24" v-if="review?.extractions?.length">
          <el-form-item label="解析到的测斜表">
            <el-table :data="review.extractions" border size="small" max-height="180">
              <el-table-column label="测斜来源" min-width="155"><template #default="s">{{ s.row.reference?.survey_source_label || '—' }}</template></el-table-column>
              <el-table-column prop="locator" label="来源定位" min-width="200" show-overflow-tooltip />
              <el-table-column prop="kind" label="类型" width="90" />
              <el-table-column prop="row_count" label="测点数" width="80" />
              <el-table-column prop="first_md" label="起始测深" width="100" />
              <el-table-column prop="last_md" label="末点测深" width="100" />
              <el-table-column prop="import_status" label="使用状态" width="100" />
            </el-table>
            <div class="mapping-tip">测点表的表头、数据范围和列映射可在“字段映射”中修改；来源原件和已生成版本不会被覆盖。</div>
          </el-form-item>
        </el-col>
        <el-col :span="24"><el-form-item label="人工确认说明"><el-input v-model="note" type="textarea" :rows="2" maxlength="500" show-word-limit placeholder="填写依据文件、核对人和需要保留的冲突说明" /></el-form-item></el-col>
        <el-col :span="24"><el-form-item label="确认结果" required><el-checkbox v-model="form.associationConfirmed">确认关联层级正确</el-checkbox><el-checkbox v-model="form.parseConfirmed">确认数据解析正确</el-checkbox><span class="confirm-tip">两个确认框都勾选后才能确认</span></el-form-item></el-col>
      </el-row>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template #footer><el-button @click="open=false">取 消</el-button><el-button type="primary" :loading="saving" :disabled="loading || !form.associationConfirmed || !form.parseConfirmed" @click="confirm">确认解析结果并允许使用</el-button></template>
  </ResizableDialog>
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import WellboreSelect from '@/views/drilling/layout/WellboreSelect.vue'
import {computed,reactive,ref} from 'vue'
import {equipmentLabels} from './equipmentColumns'
import {sourceReview,confirmSourceReview} from '@/api/drillingRegistry'
import {normalizeSourceIdentity,reviewScopeIdentity,parsedSourceRole} from '@/utils/sourceImport'
const props=defineProps({wellGroupId:Number,deferTrajectory:Boolean}),emit=defineEmits(['confirmed'])
const diagnosticText=computed(()=>{const raw=review.value?.diagnostics_json||source.value?.diagnostics_json;try{const rows=typeof raw==='string'?JSON.parse(raw):raw;return Array.isArray(rows)&&rows.length?rows.map(v=>v.message||v.code).join('；'):'无'}catch{return raw||'无'}})
const sourceWellGroupId=computed(()=>Number(source.value?.source_well_group_id || source.value?.well_group_id) || props.wellGroupId)
const scopeType=computed(()=>String(review.value?.metadata?.import_scope_type||'').toUpperCase())
const lockBlock=computed(()=>['BLOCK','WELL_GROUP','WELL','WELLBORE'].includes(scopeType.value))
const lockWellGroup=computed(()=>['WELL_GROUP','WELL','WELLBORE'].includes(scopeType.value))
const lockWell=computed(()=>['WELL','WELLBORE'].includes(scopeType.value))
const lockWellbore=computed(()=>scopeType.value==='WELLBORE')
const open=ref(false),loading=ref(false),saving=ref(false),error=ref(''),source=ref(),review=ref(),note=ref('')
const form=reactive({document_scope:'WELL',block:'',well_group:'',well:'',wellbore:'',structural_position:'',oilfield:'',location:'',crs:'',coordinate_datum_name:'',depth_datum:'',origin_north:null,origin_east:null,neighborText:'',neighborSelections:[],associationConfirmed:false,parseConfirmed:false})
function value(...keys){const proposed=normalizeSourceIdentity(review.value?.proposed||{});for(const k of keys){const v=proposed[k];if(v!=null&&v!=='')return v}return ''}
function neighborCode(row){return row.wellbore_code||row.well_code}
function reset(){const p=normalizeSourceIdentity((review.value?.status==='CONFIRMED'?review.value.confirmed:review.value?.proposed)||{});const e=normalizeSourceIdentity(p.engineering||p);const r=p.reference||{};const linked=review.value?.associations?.length===1?review.value.associations[0]:reviewScopeIdentity(review.value);const candidates=p.neighbor_candidates||e.neighbor_candidates||value('neighbor_candidates')||[];const codes=new Set((Array.isArray(candidates)?candidates:[]).map(String));const suggested=(review.value?.neighbor_options||[]).filter(x=>x.suggested||codes.has(neighborCode(x))).map(neighborCode);Object.assign(form,{document_scope:p.document_scope||'WELL',block:p.block||e.block||e.block_name||value('block','block_name')||linked.block_name||'',well_group:p.well_group||e.well_group||e.well_group_name||value('well_group','well_group_name')||linked.well_group_name||'',well:p.well||e.well||value('well')||linked.well_code||linked.well_name||'',wellbore:p.wellbore||e.wellbore||value('wellbore')||linked.wellbore_code||linked.wellbore_name||'',structural_position:e.structural_position||value('structural_position'),oilfield:e.oilfield||value('oilfield'),location:e.location||value('location'),crs:r.crs||p.crs||'',coordinate_datum_name:r.coordinate_datum_name||e.coordinate_datum_name||value('coordinate_datum_name'),depth_datum:r.depth_datum||p.depth_datum||'',origin_north:r.origin_north??e.wellhead_north??e.origin_north??null,origin_east:r.origin_east??e.wellhead_east??e.origin_east??null,neighborSelections:[...new Set(suggested)],neighborText:[...new Set(suggested)].join(','),associationConfirmed:review.value?.status==='CONFIRMED'||p.association_confirmed===true,parseConfirmed:review.value?.status==='CONFIRMED'||p.data_parse_confirmed===true})}
const neighborIds=computed({get:()=>(review.value?.neighbor_options||[]).filter(r=>form.neighborSelections.includes(neighborCode(r))).map(r=>Number(r.wellbore_id)),set:ids=>{form.neighborSelections=(review.value?.neighbor_options||[]).filter(r=>ids.includes(Number(r.wellbore_id))).map(neighborCode);syncNeighborText()}})
function syncNeighborText(){form.neighborText=form.neighborSelections.join(',')}
async function show(row){source.value=row;open.value=true;loading.value=true;error.value='';try{review.value=await sourceReview(sourceWellGroupId.value,row.source_id);reset()}catch(e){error.value=e.response?.data?.msg||e.message}finally{loading.value=false}}
async function confirm(){if(!form.associationConfirmed||!form.parseConfirmed){error.value='请先勾选两个确认框';return}if(form.document_scope!=='WELL_GROUP'&&!form.well.trim()){error.value='请确认归属井；井组级资料请选择“井组级资料”并填写确认依据';return}saving.value=true;error.value='';try{const neighbors=form.neighborText.split(/[,，\s]+/).map(x=>x.trim()).filter(Boolean);const confirmed={...(props.deferTrajectory?{defer_trajectory:true}:{}),document_role:parsedSourceRole(review.value?.metadata?.document_role,review.value?.metadata?.trajectory_kind,source.value?.original_name),trajectory_kind:review.value?.metadata?.trajectory_kind,association_confirmed:true,data_parse_confirmed:true,document_scope:form.document_scope,block:form.block.trim(),well_group:form.well_group.trim(),well:form.well.trim(),wellbore:form.wellbore.trim(),engineering:{block:form.block.trim(),well_group:form.well_group.trim(),well:form.well.trim(),wellbore:form.wellbore.trim(),structural_position:form.structural_position,oilfield:form.oilfield,location:form.location,coordinate_datum_name:form.coordinate_datum_name,neighbor_candidates:neighbors},reference:{crs:form.crs||undefined,coordinate_datum_name:form.coordinate_datum_name||undefined,depth_datum:form.depth_datum||undefined,origin_north:form.origin_north,origin_east:form.origin_east},neighbor_candidates:neighbors};review.value=await confirmSourceReview(sourceWellGroupId.value,source.value.source_id,{status:'CONFIRMED',confirmed,note:note.value});emit('confirmed',review.value);open.value=false}catch(e){error.value=e.response?.data?.msg||e.message}finally{saving.value=false}}
defineExpose({show})
</script>
<style scoped>.coverage-table{margin-top:12px}.full{width:100%}.mb16{margin-bottom:16px}.confirm-tip{margin-left:10px;color:var(--el-text-color-secondary);font-size:12px}.evidence-collapse{width:100%;margin:2px 0 12px}.neighbor-box{width:100%;display:grid;gap:8px}.neighbor-box :deep(.el-checkbox-group){display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 12px;max-height:130px;overflow:auto}.neighbor-box :deep(.el-checkbox){margin-right:0}.suggested{font-size:12px;color:var(--el-color-primary)}.neighbor-warning{margin-top:4px}.mapping-tip{font-size:12px;color:var(--el-text-color-secondary);line-height:1.5;margin-top:6px}</style>
