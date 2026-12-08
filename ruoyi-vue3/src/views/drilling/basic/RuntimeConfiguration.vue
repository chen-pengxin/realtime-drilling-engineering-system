<template>
  <section class="runtime-settings" v-loading="loading">
    <div class="runtime-toolbar">
      <span>系统运行配置 · 修订 {{ state.revision || '—' }}</span>
      <div><el-button @click="refresh(true)" :disabled="saving">刷新配置</el-button><el-button v-if="canEdit" @click="sync" :disabled="saving">重新同步</el-button><el-button v-if="canEdit" type="primary" :loading="saving" @click="save">保存系统运行配置</el-button></div>
    </div>
    <p v-if="values['planning.workers']" class="runtime-help">每个“全部并行”任务最多 {{ values['planning.raceWorkers'] }} 个求解器同时计算；{{ values['planning.workers'] }} 个任务同时运行时最多 {{ values['planning.workers']*values['planning.raceWorkers'] }} 个求解器进程参与计算，仍受再规划接口并发数约束。</p>
    <p class="runtime-help">配置保存于系统参数表。即时参数用于后续请求；计算进程配置等待在途任务结束后应用；队列容量及定时调度周期需重启对应服务。工程参数版本切换不改变系统运行配置。</p>
    <el-alert v-if="pendingCount" type="warning" :closable="false" :title="`有 ${pendingCount} 项配置尚未在全部相关服务生效，请核对下表状态。`"/>
    <el-table :data="state.services || []" size="small" class="service-status">
      <el-table-column label="计算服务" min-width="220"><template #default="{row}">{{ row.roles.map(role=>roleNames[role]||role).join(' / ') }}<div>{{ row.address }}</div></template></el-table-column>
      <el-table-column label="配置同步状态" min-width="240"><template #default="{row}">{{ serviceText(row) }}<div v-if="row.message">{{ row.message }}</div></template></el-table-column>
      <el-table-column prop="revision" label="已接收修订号" width="130"/>
    </el-table>
    <el-collapse v-model="opened">
      <el-collapse-item v-for="group in groups" :key="group" :name="group" :title="group">
        <el-table :data="state.schema.filter(s=>s.group===group)" row-key="key">
          <el-table-column label="参数" min-width="220"><template #default="{row}"><strong>{{ row.label }}</strong><div class="runtime-key">{{ row.key }}</div><p v-if="row.description" class="runtime-help">{{ row.description }}</p></template></el-table-column>
          <el-table-column label="数据库设置值" width="180"><template #default="{row}">
            <el-switch v-if="row.type==='boolean'" v-model="values[row.key]" :disabled="!canEdit" :aria-label="row.label"/>
            <el-input-number v-else v-model="values[row.key]" :min="row.min" :max="row.max" :precision="row.type==='integer'?0:2" :step="row.type==='integer'?1:0.1" :disabled="!canEdit" :aria-label="row.label" controls-position="right" :data-runtime-key="row.key"/>
          </template></el-table-column>
          <el-table-column label="范围 / 初始默认" min-width="150"><template #default="{row}">{{ row.type==='boolean'?'开 / 关':`${row.min}～${row.max} ${row.unit}` }}<div>初始默认：{{ display(row.default) }}</div></template></el-table-column>
          <el-table-column label="生效方式" width="135"><template #default="{row}">{{ effectNames[row.effect] }}</template></el-table-column>
          <el-table-column label="实际生效值" min-width="200"><template #default="{row}"><div v-for="actual in actualValues(row)" :key="actual.name" :class="{pending:!same(actual.value,state.values?.[row.key])}">{{ actual.name }}：{{ display(actual.value) }}<span v-if="!same(actual.value,state.values?.[row.key])">（待生效）</span></div></template></el-table-column>
        </el-table>
      </el-collapse-item>
    </el-collapse>
    <details class="deployment-list"><summary>启动与部署参数</summary><p class="runtime-help">数据库连接、监听端口、存储根目录及服务令牌由部署配置提供。凭据只显示是否配置；这些启动参数需要按部署方式修改并重启，不能通过普通运行参数热切换。</p><el-table :data="state.deployment || []"><el-table-column prop="label" label="参数" min-width="180"/><el-table-column prop="key" label="配置键" min-width="240"/><el-table-column prop="value" label="当前值 / 配置状态" min-width="260"/></el-table></details>
  </section>
</template>
<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import request from '@/utils/request'
import { checkPermi } from '@/utils/permission'
const editRevision=ref(null)
const state=ref({schema:[],services:[],values:{}}),values=ref({}),loading=ref(false),saving=ref(false),opened=ref(['再规划计算进程','计算服务请求并发'])
const canEdit=computed(()=>checkPermi(['system:config:edit']))
const groups=computed(()=>[...new Set(state.value.schema.map(s=>s.group))])
const roleNames={parsing:'文件解析',connector:'实时接入',prediction:'姿态预测',training:'模型训练',planning:'轨迹再规划',collision:'防碰评价'}
const effectNames={hot:'后续请求生效',idle:'计算空闲后生效',restart:'对应服务重启生效'}
const same=(a,b)=>a!==undefined&&JSON.stringify(a)===JSON.stringify(b)
const display=value=>value===undefined?'未取得':typeof value==='boolean'?(value?'开':'关'):value
function actualValues(spec){return spec.target==='backend'?[{name:'业务后端',value:state.value.backendValues?.[spec.key]}]:(state.value.services||[]).map((s,i)=>({name:`计算服务 ${i+1}`,value:s.values?.[spec.key]}))}
const pendingCount=computed(()=>state.value.schema.filter(s=>!actualValues(s).length||actualValues(s).some(a=>!same(a.value,state.value.values?.[s.key]))).length)
const serviceText=s=>s.status==='CONNECTED'?(s.restartKeys?.length?'已同步，部分参数待重启':'已同步'):s.status==='WAITING_IDLE'?'等待计算空闲':s.status==='OFFLINE'?'服务不可达':'同步失败'
function mergeNewSettings(){if(!Object.keys(values.value).length)editRevision.value=state.value.revision;for(const [key,value] of Object.entries(state.value.values||{}))if(!(key in values.value))values.value[key]=value}
async function refresh(reload=false){loading.value=true;try{state.value=await request({url:'/api/drilling/runtime-config'});if(reload)values.value={};mergeNewSettings()}catch(e){ElMessage.error(e.message||'读取系统运行配置失败')}finally{loading.value=false}}
async function save(){saving.value=true;try{state.value=await request({url:'/api/drilling/runtime-config',method:'put',data:{revision:editRevision.value,values:values.value},timeout:60000});values.value={...state.value.values};editRevision.value=state.value.revision;ElMessage.success('系统运行配置已保存，请核对实际生效值')}catch(e){ElMessage.error(e.message||'系统运行配置保存失败')}finally{saving.value=false}}
async function sync(){saving.value=true;try{state.value=await request({url:'/api/drilling/runtime-config/sync',method:'post',timeout:60000})}catch(e){ElMessage.error(e.message||'配置同步失败')}finally{saving.value=false}}
let timer
onMounted(async()=>{await refresh();timer=setInterval(async()=>{if(saving.value||loading.value)return;try{state.value=await request({url:'/api/drilling/runtime-config'});mergeNewSettings()}catch{}},10000)})
onUnmounted(()=>clearInterval(timer))
</script>
<style scoped>
.runtime-toolbar{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;font-weight:600;margin-bottom:12px}.runtime-help{font-size:12px;line-height:1.6;color:var(--el-text-color-secondary);margin:8px 0}.runtime-key{font-family:monospace;font-size:12px;color:var(--el-text-color-secondary)}.pending{color:var(--el-color-warning-dark-2)}.service-status{margin:12px 0}.deployment-list{margin-top:20px}.deployment-list summary{cursor:pointer;font-weight:600}.runtime-settings :deep(.el-input-number){width:155px}
</style>
