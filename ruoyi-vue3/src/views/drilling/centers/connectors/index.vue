<template>
  <el-alert title="连接器支持持续收流及增量轮询，包括持续更新的 CSV、Excel 文件；固定文件的批量导入请在工程项目管理中进行。" type="info" :closable="false" show-icon style="margin-bottom:12px"/>
  <CenterList ref="list" title="连接器管理" module="connectors" across-groups :scope-params="scopeParams" :show-well="false" :types="options(kinds)" :statuses="options(['DISABLED','ENABLED','CONNECTED','RECONNECTING','ERROR'])" :action-width="210" @reset="scopeValue=null">
    <template #search><el-form-item label="工程范围"><el-cascader v-model="scopeValue" :options="scopeOptions" :props="{checkStrictly:true,emitPath:false}" clearable filterable placeholder="全部区块 / 井组 / 井 / 井眼" :loading="scopeLoading" style="width:320px" /></el-form-item></template>
    <template #toolbar="{selected,wellGroupId,reload}">
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:connectors:save']" type="primary" plain icon="Plus" :disabled="!wellGroupId" @click="open(null,wellGroupId)">新增</el-button></el-col>
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:connectors:save']" type="success" plain icon="VideoPlay" :disabled="!selected.length||busy||selected.some(isOfflineFile)" @click="state('enable',selected,wellGroupId,reload)">批量启用</el-button></el-col>
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:connectors:save']" type="danger" plain icon="VideoPause" :disabled="!selected.length||busy" @click="state('disable',selected,wellGroupId,reload)">批量停用</el-button></el-col>
      <el-col :span="1.5"><el-button v-hasPermi="['drilling:connectors:run']" plain icon="Refresh" :disabled="!selected.length||busy||selected.some(isOfflineFile)" :loading="busy" @click="poll(selected,wellGroupId,reload)">立即读取</el-button></el-col>
    </template>
    <el-table-column prop="title" label="连接器名称" min-width="170" />
    <el-table-column prop="record_type" label="类型" min-width="160"><template #default="{row}">{{ label(row.record_type) }}<el-tag v-if="isOfflineFile(row)" size="small" type="info">离线</el-tag></template></el-table-column>
    <el-table-column prop="block_name" label="区块" min-width="130" />
    <el-table-column prop="well_group_name" label="井组" min-width="160" />
    <el-table-column prop="well_name" label="井名" min-width="120" />
    <el-table-column prop="wellbore_name" label="井眼" min-width="150" />
    <el-table-column prop="endpoint_uri" label="接入地址" min-width="230" show-overflow-tooltip><template #default="{row}">{{row.endpoint_uri||(row.record_type==='SQL_SERVER'?'由 ODBC 凭据指定':'—')}}</template></el-table-column>
    <el-table-column label="接口凭据" width="110"><template #default="{row}"><el-tag :type="row.credential_configured?'success':'info'">{{row.credential_configured?'已配置':(['WITS_TCP','SERIAL','SQLITE'].includes(row.record_type)||(['CSV','EXCEL'].includes(row.record_type)&&row.file_source_mode!=='HTTP'))?'无需令牌':'未配置'}}</el-tag></template></el-table-column>
    <el-table-column prop="status" label="状态" min-width="120" sortable="custom"><template #default="{row}"><el-tag :type="statusType(row.status)">{{ label(row.status) }}</el-tag></template></el-table-column>
    <el-table-column prop="last_heartbeat" label="最后心跳" min-width="174" sortable="custom"><template #default="{row}">{{ formatTime(row.last_heartbeat) }}</template></el-table-column>
    <el-table-column prop="last_error" label="最近错误" min-width="220" show-overflow-tooltip />
    <template #actions="{row,wellGroupId,reload}"><el-button link type="primary" @click="show(row,wellGroupId)">详情</el-button><el-button v-hasPermi="['drilling:connectors:save']" link type="primary" :disabled="row.status!=='DISABLED'||isOfflineFile(row)" @click="open(row,wellGroupId)">修改</el-button><el-button v-hasPermi="['drilling:connectors:save']" link :type="row.status==='DISABLED'?'success':'danger'" :disabled="busy||(row.status==='DISABLED'&&isOfflineFile(row))" @click="state(row.status==='DISABLED'?'enable':'disable',[row],wellGroupId,reload)">{{ row.status==='DISABLED'?'启用':'停用' }}</el-button></template>
  </CenterList>
  <ResizableDialog v-model="visible" :title="form.id?'修改连接器':'新增连接器'" width="760px" class="drilling-dialog" :close-on-click-modal="false" @closed="accessToken='';form.credential='';form.credentialRef=''">
    <el-form ref="formRef" :model="form" :rules="rules" label-width="140px" v-loading="formLoading">
      <el-form-item label="连接器名称" prop="name"><el-input v-model="form.name" maxlength="128" /></el-form-item>
      <el-form-item label="模拟钻头配置"><el-button @click="openSimulator">从模拟钻头读取</el-button><div class="connection-help">按钻头名称选择实际接口参数，所属井与井眼保留当前选择；确认保存后生效。</div></el-form-item>
      <el-form-item label="类型" prop="type"><el-select v-model="form.type" @change="onTypeChange"><el-option v-for="x in options(kinds)" :key="x.value" :value="x.value" :label="x.label" /></el-select></el-form-item>
      <el-form-item label="所属井组" required><el-select v-model="wellGroupId" filterable :disabled="!!form.id" @change="changeFormGroup"><el-option v-for="group in wellGroups" :key="group.well_group_id" :value="Number(group.well_group_id)" :label="`${group.block_name} / ${group.well_group_name}`" /></el-select></el-form-item>
      <el-form-item v-if="isFilePolling" label="文件来源"><el-select v-model="form.config.fileSourceMode"><el-option label="服务器目录" value="DIRECTORY"/><el-option label="HTTP(S) 文件列表" value="HTTP"/></el-select></el-form-item>
      <el-form-item label="接入方式"><div><el-tag>{{ guidance.mode }}</el-tag><div class="connection-help">{{ guidance.address }}</div></div></el-form-item>
      <el-form-item label="所属井" prop="wellId"><el-select v-model="form.wellId" filterable><el-option v-for="w in wells" :key="w.well_id" :value="w.well_id" :label="w.well_name" /></el-select></el-form-item>
      <el-form-item label="接入井眼" prop="config.wellboreId"><WellboreSelect v-model="form.config.wellboreId" :rows="wellbores" @change="form.wellId=wellbores.find(b=>Number(b.wellbore_id)===Number($event))?.well_id" /></el-form-item>
      <el-form-item v-if="form.type!=='SQL_SERVER'&&!(isFilePolling&&form.config.fileSourceMode==='HTTP')" :label="guidance.endpointLabel" prop="endpoint"><el-input v-model="form.endpoint" :placeholder="guidance.placeholder" maxlength="512" /></el-form-item>
      <template v-if="isFilePolling">
        <el-form-item v-if="form.config.fileSourceMode==='HTTP'" label="文件地址列表" prop="config.fileUrls"><el-input v-model="fileUrlsText" type="textarea" :rows="4" placeholder="每行一个 HTTP(S) 文件地址，最多 50 个"/><div class="connection-help">支持无后缀接口；Excel 无后缀接口按 xlsx 读取。各地址应使用同一认证方式。</div></el-form-item>
        <el-form-item v-else label="文件匹配规则"><el-input v-model="form.config.filePattern" maxlength="128" placeholder="可选，例如 F51_*.csv；留空按文件类型筛选"/><div class="connection-help">仅扫描当前目录，最多 50 个文件，不递归子目录。目录须在算法服务 DRILLING_FILE_SOURCE_ROOT 授权范围内，未配置时使用 TRAIN_DATA_ROOT。</div></el-form-item>
        <el-form-item v-if="form.type==='CSV'" label="文件编码"><el-select v-model="form.config.csvEncoding"><el-option label="UTF-8" value="utf-8-sig"/><el-option label="GB18030 / GBK" value="gb18030"/></el-select></el-form-item>
        <el-form-item v-else label="工作表名称"><el-input v-model="form.config.sheetName" maxlength="128" placeholder="可选；存在多个测斜表时必须指定"/></el-form-item>
        <el-form-item label="文件轮询说明"><div class="connection-help">每轮最多并行检查 4 个文件，循环覆盖全部来源；单文件上限 8 MiB，单文件最多 100000 行，Excel 解压后上限 32 MiB。未变化文件跳过解析，新测点增量接入；历史测点修订会停止该文件推进并报告异常。源文件写入失败或解析失败时，下轮自动重试。</div></el-form-item>
      </template>
      <el-form-item v-if="isHttpCredential" label="接口认证方式"><el-radio-group v-model="authenticationMode"><el-radio value="BEARER">访问令牌</el-radio><el-radio value="HEADER">完整认证请求头</el-radio></el-radio-group></el-form-item>
      <el-form-item v-if="isHttpCredential&&authenticationMode==='BEARER'" label="数据接口访问令牌"><el-input v-model="accessToken" type="password" autocomplete="new-password" show-password maxlength="2000" :placeholder="form.credentialConfigured?'已配置；留空保留原凭据':'填写数据接口要求的令牌，不含 Bearer 前缀'"/><div class="connection-help">保存时自动生成 Bearer 认证请求头并加密存储。此处用于数据接口，不是模拟器管理服务令牌。</div></el-form-item>
      <el-form-item v-if="needsCredential&&(!isHttpCredential||authenticationMode==='HEADER')" :label="guidance.credentialLabel"><el-input v-model="form.credential" type="password" autocomplete="new-password" show-password :placeholder="form.credentialConfigured?'已配置；留空保留原凭据':guidance.credentialPlaceholder" maxlength="2048" /><div class="connection-help">{{ guidance.credentialHelp }} 输入后加密保存；与环境变量引用二选一。</div></el-form-item>
      <el-form-item v-if="needsCredential" label="凭据环境变量"><el-input v-model="form.credentialRef" :placeholder="form.credentialConfigured?'已配置；留空保留原引用':form.type==='SQL_SERVER'?'env:DRILLING_SQLSERVER_CONNECTION':'env:DRILLING_SOURCE_PASSWORD'" maxlength="104" /><div class="connection-help">引用 Java 服务进程的环境变量，值的格式与上方凭据相同。</div><el-checkbox v-if="form.credentialConfigured" v-model="form.clearCredential">清除原凭据</el-checkbox></el-form-item>
      <el-form-item v-if="form.type.startsWith('WITSML')" label="连接协议"><el-select v-model="form.config.witsmlProtocol"><el-option label="HTTP/XML（轮询）" value="XML_HTTP"/><el-option v-if="form.type==='WITSML_1_4_1'" label="Store SOAP（轮询）" value="SOAP"/><el-option v-if="form.type==='WITSML_2_0'" label="ETP 1.2 Store（轮询）" value="ETP12"/></el-select></el-form-item>
      <el-form-item v-if="form.type==='WITSML_2_0'&&form.config.witsmlProtocol==='ETP12'" label="轨迹对象URI"><el-input v-model="form.config.objectUri" maxlength="512" /></el-form-item>
      <template v-if="form.type==='WITSML_1_4_1'&&form.config.witsmlProtocol==='SOAP'"><el-form-item label="井标识"><el-input v-model="form.config.wellUid" maxlength="128"/></el-form-item><el-form-item label="井眼标识"><el-input v-model="form.config.wellboreUid" maxlength="128"/></el-form-item></template>
      <el-form-item v-if="form.type.startsWith('WITSML')&&form.config.witsmlProtocol!=='ETP12'" label="轨迹标识"><el-input v-model="form.config.trajectoryUid" :placeholder="form.config.witsmlProtocol==='SOAP'?'填写源端轨迹唯一标识':'仅包含一条轨迹时可留空'" maxlength="128" /></el-form-item>
      <template v-if="['SQL_SERVER','SQLITE'].includes(form.type)">
        <el-form-item label="数据表" prop="config.table"><el-input v-model="form.config.table" :maxlength="form.type==='SQL_SERVER'?129:64" /></el-form-item>
        <el-form-item label="测深字段"><el-input v-model="form.config.mdColumn" maxlength="64" /></el-form-item><el-form-item label="井斜角字段"><el-input v-model="form.config.incColumn" maxlength="64" /></el-form-item><el-form-item label="方位角字段"><el-input v-model="form.config.aziColumn" maxlength="64" /></el-form-item>
        <el-form-item label="时间字段"><el-input v-model="form.config.timestampColumn" placeholder="可选，用于断线补拉" maxlength="64" /></el-form-item>
        <el-form-item label="断线补拉"><el-checkbox v-model="form.config.backfillOnReconnect" :disabled="!String(form.config.timestampColumn||'').trim()">按时间字段补拉缺失时段</el-checkbox><div class="connection-help">需填写源表时间字段，并由源端保留断线期间的记录。</div></el-form-item>
      </template>
      <template v-if="form.type==='WITS_TCP'||(form.type==='SERIAL'&&form.config.wireFormat!=='WITS1')">
        <el-form-item label="测深项码"><el-input v-model="form.config.witsItems.md" maxlength="4" /><div class="connection-help">默认 0708：记录 07 的第 08 项，为测点测深；与发送端项码一致。</div></el-form-item>
        <el-form-item label="井斜角项码"><el-input v-model="form.config.witsItems.inclination" maxlength="4" /></el-form-item>
        <el-form-item label="方位角项码"><el-input v-model="form.config.witsItems.azimuth" maxlength="4" /><div class="connection-help">默认 0713 为井斜角、0715 为校正方位角；方位基准按源端校正目标确认。</div></el-form-item>
      </template>
      <template v-if="['WITS_TCP','SERIAL','SQLITE','SQL_SERVER','CSV','EXCEL'].includes(form.type)">
        <el-form-item label="长度单位"><el-select v-model="form.config.lengthUnit"><el-option label="米" value="m"/><el-option label="英尺" value="ft"/></el-select></el-form-item>
        <el-form-item label="角度单位"><el-select v-model="form.config.angleUnit"><el-option label="度" value="deg"/><el-option label="弧度" value="rad" :disabled="form.type==='SERIAL'&&form.config.wireFormat==='WITS1'"/></el-select></el-form-item>
      </template>
      <el-form-item v-if="form.type==='SERIAL'" label="波特率"><el-input-number v-model="form.config.baudrate" :min="1200" :max="921600" /></el-form-item>
      <el-form-item :label="form.type.startsWith('WITSML')?'缺省方位基准':'接入方位基准'"><el-select v-model="form.config.northReference"><el-option label="网格北" value="GRID_NORTH"/><el-option label="真北" value="TRUE_NORTH"/><el-option label="磁北" value="MAGNETIC_NORTH"/></el-select><div class="connection-help">{{ form.type.startsWith('WITSML')?'优先采用轨迹对象中的 aziRef；源对象未提供时使用此配置。':'按发送端方位基准配置；校正方位不必然等于真北。' }}</div></el-form-item>
      <el-form-item label="轮询间隔"><QuantityInput quantity="time" canonical-unit="s" v-model="form.config.pollSeconds" :min="1" :max="3600" /></el-form-item><el-form-item label="读取超时"><QuantityInput quantity="timeoutSeconds" canonical-unit="s" v-model="form.config.timeoutSeconds" :min="1" :max="5" /></el-form-item><el-form-item label="每次读取条数"><el-input-number v-model="form.config.batchSize" :min="1" :max="2000" /></el-form-item><el-form-item label="乱序窗口"><QuantityInput quantity="length" canonical-unit="m" v-model="form.config.reorderWindow" :min="0" :max="100" :precision="1" /></el-form-item>
      <el-form-item label="读取参数说明"><div class="connection-help">间隔默认 1 s：流式连接按此周期提取已收到的记录，不重复建立连接；轮询来源按此周期读取更新。超时默认 5 s；每批默认 500 条，最多 2000 条。乱序窗口默认 3 m，按测深处理，不是等待秒数；井深回退的乱序测点自动隔离并标注，不写入正式轨迹。</div></el-form-item>
    </el-form><template #footer><el-button @click="visible=false">取消</el-button><el-button type="primary" :loading="saving" @click="save">确定</el-button></template>
  </ResizableDialog>
  <ResizableDialog v-model="simulatorVisible" title="读取模拟钻头配置" width="850px" :close-on-click-modal="false" @closed="simulatorToken='';simulatorRows=[]">
    <el-form label-width="160px"><el-form-item label="模拟器管理服务"><el-input v-model="simulatorAddress" placeholder="http://127.0.0.1:18800"/></el-form-item><el-form-item label="管理服务访问令牌"><el-input v-model="simulatorToken" type="password" autocomplete="new-password" show-password placeholder="填写模拟器首页相同的管理服务令牌；未启用认证时可留空"/><div class="connection-help">仅本次读取使用，不保存到连接器，也不会用作数据接口凭据。</div></el-form-item><el-form-item><el-button type="primary" :loading="simulatorLoading" @click="readSimulator">读取配置</el-button></el-form-item></el-form>
    <el-table :data="simulatorRows" max-height="360"><el-table-column prop="name" label="钻头名称" min-width="160"/><el-table-column label="接口类型" min-width="150"><template #default="{row}">{{label(row.type)}}</template></el-table-column><el-table-column prop="endpoint" label="实际接入地址" min-width="220" show-overflow-tooltip/><el-table-column label="操作" width="90"><template #default="{row}"><el-button link type="primary" :disabled="!row.ready" @click="applySimulator(row)">带入配置</el-button></template></el-table-column></el-table>
    <el-alert v-for="row in simulatorRows.filter(x=>x.warning)" :key="row.bitId" :title="row.name+'：'+row.warning" type="warning" :closable="false" style="margin-top:8px"/>
  </ResizableDialog>
  <ResizableDialog :model-value="!!detail" title="连接器详情" width="1000px" class="drilling-dialog" @update:model-value="value=>{if(!value)detail=null}" @close="detail=null"><template v-if="detail"><RecordDetails :value="detail"/><h3>运行日志</h3><RecordDetails :value="runRows"/><pagination :total="runTotal" v-model:page="runPage" v-model:limit="runSize" :page-sizes="[10,20,50,100]" @pagination="loadRuns"/></template></ResizableDialog>
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import WellboreSelect from '@/views/drilling/layout/WellboreSelect.vue'
import {computed,onMounted,onUnmounted,ref,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {centerAction,centerGet,connectorRuns} from '@/api/drillingCenters'
import {listWellbores} from '@/api/drillingRegistry'
import {listWells} from '@/api/drillingWellGroup'
import {catalogTree} from '@/api/engineeringLibrary'
import {connectorScopeOptions,connectorScopeParams,connectorGroups} from './connectorScope'
import {useDrillingContext} from '../../composables/useDrillingContext'
import CenterList from '../shared/CenterList.vue'
import RecordDetails from '../shared/RecordDetails.vue'
import {label,options,statusType,formatTime} from '../shared/labels'
import {connectorGuidance} from './connectorGuidance'
import {simulatorSettings} from '@/api/drillingCenters'
import {applySenderSettings,credentialForSave} from './simulatorSettings'
const kinds=['WITS_TCP','SERIAL','WITSML_1_4_1','WITSML_2_0','SQL_SERVER','SQLITE','CSV','EXCEL']
const isOfflineFile=row=>['CSV','EXCEL'].includes(row.record_type)&&!['DIRECTORY','HTTP'].includes(row.file_source_mode)
const {wellGroups}=useDrillingContext(),wells=ref([]),list=ref(),formRef=ref(),visible=ref(false),saving=ref(false),busy=ref(false),formLoading=ref(false),detail=ref(null),wellbores=ref([]),wellGroupId=ref()
const scopeValue=ref(null),scopeNodes=ref([]),scopeLoading=ref(false)
const scopeOptions=computed(()=>connectorScopeOptions(scopeNodes.value)),scopeParams=computed(()=>connectorScopeParams(scopeValue.value))
onMounted(async()=>{scopeLoading.value=true;try{scopeNodes.value=await catalogTree()||[]}catch{ElMessage.error('工程范围读取失败，请刷新重试')}finally{scopeLoading.value=false}})
const defaults=()=>({id:null,name:'',type:'WITS_TCP',wellId:null,endpoint:'',credential:'',credentialRef:'',clearCredential:false,config:{wellboreId:null,pollSeconds:1,timeoutSeconds:5,batchSize:500,reorderWindow:3,baudrate:9600,table:'',mdColumn:'md',incColumn:'inclination',aziColumn:'azimuth',timestampColumn:'',backfillOnReconnect:false,fileSourceMode:'DIRECTORY',fileUrls:[],filePattern:'',csvEncoding:'utf-8-sig',sheetName:'',trajectoryUid:'',wellUid:'',wellboreUid:'',witsmlProtocol:'XML_HTTP',objectUri:'',wireFormat:'WITS0',northReference:'TRUE_NORTH',witsItems:{md:'0708',inclination:'0713',azimuth:'0715'},lengthUnit:'m',angleUnit:'deg'}})
const authenticationMode=ref('BEARER'),accessToken=ref('')
const isHttpCredential=computed(()=>form.value.type.startsWith('WITSML')||(isFilePolling.value&&form.value.config.fileSourceMode==='HTTP'))
const simulatorVisible=ref(false),simulatorAddress=ref('http://127.0.0.1:18800'),simulatorToken=ref(''),simulatorRows=ref([]),simulatorLoading=ref(false)
function openSimulator(){simulatorRows.value=[];simulatorVisible.value=true}
async function readSimulator(){simulatorLoading.value=true;try{const r=await simulatorSettings(wellGroupId.value,{address:simulatorAddress.value,token:simulatorToken.value});simulatorRows.value=r.rows;if(!r.rows.length)ElMessage.info('模拟器尚未配置钻头')}finally{simulatorLoading.value=false}}
async function applySimulator(row){if(form.value.id&&form.value.name!==row.name){try{await ElMessageBox.confirm(`当前连接器为“${form.value.name}”，所选钻头为“${row.name}”，确认替换接口参数？`,'核对钻头名称',{type:'warning'})}catch{return}}form.value=applySenderSettings(form.value,row);accessToken.value='';simulatorVisible.value=false;ElMessage.success('接口参数已带入，请核对接入井眼和数据接口凭据后保存')}
const form=ref(defaults()),required={required:true,message:'请填写或选择此项',trigger:'change'},rules={name:[required],type:[required],wellId:[required],endpoint:[required],'config.wellboreId':[required],'config.fileUrls':[required],'config.table':[required]}
const isFilePolling=computed(()=>['CSV','EXCEL'].includes(form.value.type))
const needsCredential=computed(()=>form.value.type==='SQL_SERVER'||form.value.type.startsWith('WITSML')||(isFilePolling.value&&form.value.config.fileSourceMode==='HTTP'))
const fileUrlsText=computed({get:()=>Array.isArray(form.value.config.fileUrls)?form.value.config.fileUrls.join('\n'):'',set:value=>{form.value.config.fileUrls=value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)}})
const guidance=computed(()=>connectorGuidance(form.value.type,form.value.config.witsmlProtocol,form.value.config.fileSourceMode))
watch(()=>form.value.config.timestampColumn,value=>{if(!String(value||'').trim())form.value.config.backfillOnReconnect=false})
let groupRevision=0,openRevision=0
async function changeFormGroup(id){const revision=++groupRevision;form.value.wellId=null;form.value.config.wellboreId=null;wells.value=[];wellbores.value=[];formLoading.value=true;try{const [wellRows,boreRows]=await Promise.all([listWells(id),listWellbores(id)]);if(revision!==groupRevision)return false;wells.value=wellRows;wellbores.value=boreRows;return true}finally{if(revision===groupRevision)formLoading.value=false}}
async function open(row,id){const revision=++openRevision;wellGroupId.value=row?.well_group_id||id;form.value=defaults();authenticationMode.value='BEARER';accessToken.value='';visible.value=true;formLoading.value=true;try{if(!await changeFormGroup(wellGroupId.value)||revision!==openRevision||!visible.value)return;if(row){const r=await centerGet('connectors',wellGroupId.value,row.record_key);if(revision!==openRevision||!visible.value)return;form.value={...defaults(),id:r.connector_id,name:r.connector_name,type:r.connector_type,wellId:r.well_id,endpoint:r.endpoint_uri||'',credentialConfigured:r.credentialConfigured,credentialRef:'',config:{...defaults().config,...r.config}}}}finally{if(revision===openRevision)formLoading.value=false}}
function onTypeChange(type){form.value.clearCredential=!!form.value.credentialConfigured;accessToken.value='';form.value.credential='';form.value.credentialRef='';form.value.config.witsmlProtocol='XML_HTTP';form.value.config.wireFormat=type==='SERIAL'?'WITS1':'WITS0';form.value.config.northReference=['SERIAL','WITS_TCP'].includes(type)?'TRUE_NORTH':'GRID_NORTH'}
async function save(){if(!await formRef.value.validate().catch(()=>false))return;let payload;try{payload=credentialForSave(form.value,isHttpCredential.value?authenticationMode.value:'HEADER',accessToken.value)}catch(error){ElMessage.warning(error.message);return}saving.value=true;try{await centerAction('connectors',wellGroupId.value,'',payload);visible.value=false;accessToken.value='';form.value.credential='';ElMessage.success('连接器已保存');await list.value.load()}finally{saving.value=false}}
async function state(action,rows,id,reload){try{await ElMessageBox.confirm(`确认${action==='enable'?'启用':'停用'}所选 ${rows.length} 个连接器？`,'操作确认',{type:'warning'});busy.value=true;for(const [group,ids] of connectorGroups(rows,id))await centerAction('connectors',group,'state',{action,ids});ElMessage.success('状态已更新');await reload()}catch(e){if(!['cancel','close'].includes(e))console.error(e)}finally{busy.value=false}}
async function poll(rows,id,reload){busy.value=true;try{const results=[];for(const [group,ids] of connectorGroups(rows,id)){const r=await centerAction('connectors',group,'poll',{ids});results.push(...r.results)}const failures=results.filter(x=>!['SUCCESS','OBSERVING','NO_DATA'].includes(x.outcome));if(failures.length)ElMessage.warning(`${failures.length} 个连接器未完成读取，请查看状态及接入记录`);else ElMessage.success('读取完成');await reload()}finally{busy.value=false}}
const runRows=ref([]),runTotal=ref(0),runPage=ref(1),runSize=ref(20),runScope=ref(null)
async function loadRuns(){const scope=runScope.value;if(!scope)return;const page=await connectorRuns(scope.field,scope.id,{pageNum:runPage.value,pageSize:runSize.value});if(runScope.value!==scope)return;runRows.value=page.rows;runTotal.value=page.total}
async function show(row,id){runScope.value={field:id,id:row.record_key};runPage.value=1;runRows.value=[];runTotal.value=0;const data=await centerGet('connectors',id,row.record_key);delete data.runs;detail.value=data;await loadRuns()}
// Refresh operational state without clearing selections while the user is preparing a batch.
const timer=setInterval(()=>{if(!visible.value&&!busy.value&&!list.value?.selected?.length)list.value?.load()},30000)
onUnmounted(()=>clearInterval(timer))
</script>
<style scoped>
.connection-help{width:100%;font-size:12px;color:var(--el-text-color-secondary);line-height:1.7;margin-top:4px;overflow-wrap:anywhere}
</style>
