<template>
  <section class="automation-trigger-settings">
    <details open class="parameter-group" id="automationGeneral">
      <summary>自动总体控制</summary>
      <div class="field-grid">
        <el-form-item label="启用工程闭环自动处理"><el-switch v-model="policy.enabled"/></el-form-item>
        <el-form-item label="失败最多重试次数"><el-input-number v-model="policy.maxRetries" :min="0" :max="20" :precision="0"/></el-form-item>
        <el-form-item label="触发事件" class="wide"><el-checkbox-group v-model="policy.triggerEvents"><el-checkbox value="VERSION_CHANGED">正式版本变化</el-checkbox><el-checkbox value="SCOPE_CHANGED">工程关系或邻井选择变化</el-checkbox><el-checkbox value="STARTUP">自动补全初始化</el-checkbox></el-checkbox-group></el-form-item>
      </div>
      <p>总控用于数据发布后的防碰、预测、训练和再规划调度。各阶段参数在对应分栏设置，连接器启停在实时数据接入中设置。</p>
    </details>

    <details class="parameter-group" id="automationIngestion">
      <summary>自动数据实时接入</summary>
      <p class="section-link"><router-link to="/drilling/basic/realtime-data?tab=connectors">配置实时数据连接器</router-link></p>
      <p>接口协议、连接信息和启停按连接器管理。以下设置控制正式数据发布后的自动防碰与修订处理。</p>
      <div class="field-grid">
        <el-form-item label="新数据发布后自动防碰"><el-switch v-model="policy.collisionEnabled"/></el-form-item>
        <el-form-item label="复测或数据修订后自动重算"><el-switch v-model="policy.recalculateOnRevision"/></el-form-item>
        <el-form-item label="数据合并时间窗"><QuantityInput quantity="time" canonical-unit="ms" v-model="policy.eventBatchWindowMs" :min="0" :max="5000" :precision="0"/></el-form-item>
        <el-form-item label="最少新增测点（个）"><el-input-number v-model="policy.collisionMinimumNewSamples" :min="1" :max="10000" :precision="0"/></el-form-item>
        <el-form-item label="最少新增进尺"><QuantityInput quantity="collisionMinimumAdvanceM" canonical-unit="m" v-model="policy.collisionMinimumAdvanceM" :min="0" :max="10000" :precision="2"/></el-form-item>
        <el-form-item label="最短防碰处理间隔"><QuantityInput quantity="collisionMinimumIntervalSeconds" canonical-unit="s" v-model="policy.collisionMinimumIntervalSeconds" :min="0" :max="3600" :precision="1"/></el-form-item>
      </div>
      <p>新增测点、进尺和时间间隔同时满足后触发防碰处理；邻井数据和已启用的工程关系变化按对应事件处理。保存配置不触发历史重算。</p>
    </details>

    <details :open="$route.query.tab==='4'" class="parameter-group" id="automationPrediction">
      <summary>自动轨迹预测</summary>
      <h4>预测触发条件</h4>
      <div class="field-grid">
        <el-form-item label="启用自动轨迹预测"><el-switch v-model="policy.predictionEnabled"/></el-form-item>
        <el-form-item label="最少新增测点（个）"><el-input-number v-model="policy.predictionMinimumNewSamples" :min="1" :max="10000" :precision="0"/></el-form-item>
        <el-form-item label="最少新增进尺"><QuantityInput quantity="predictionMinimumAdvanceM" canonical-unit="m" v-model="policy.predictionMinimumAdvanceM" :min="0" :max="10000" :precision="2"/></el-form-item>
        <el-form-item label="最短预测处理间隔"><QuantityInput quantity="predictionMinimumIntervalSeconds" canonical-unit="s" v-model="policy.predictionMinimumIntervalSeconds" :min="0" :max="3600" :precision="1"/></el-form-item>
      </div>
      <h4>预测模型</h4>
      <div class="field-grid">
        <el-form-item label="预测模型来源"><router-link to="/drilling/tasks/prediction/models">模型仓库</router-link></el-form-item>
        <el-form-item label="预测模型"><el-select :model-value="selectedModelKey" @update:model-value="chooseModel" filterable placeholder="请选择模型仓库版本"><el-option v-for="model in models.filter(m=>!m.runtime_version||m.is_active)" :key="model.model_version_id" :label="`${model.model_name} · ${model.runtime_version||'v'+model.version_no}`" :value="String(model.model_version_id)"/></el-select></el-form-item>
        <el-form-item v-if="!builtinModel" label="姿态推理模板"><el-select v-model="prediction.templateRuntimePath" clearable filterable placeholder="请选择推理适配器"><el-option v-for="template in templates" :key="template.template_id" :label="template.template_name" :value="template.runtime_path"/></el-select></el-form-item>
        <el-form-item label="推理设备"><el-select v-model="prediction.device" :disabled="builtinModel"><el-option label="自动" value="auto"/><el-option label="中央处理器" value="cpu"/><el-option label="图形处理器0" value="cuda:0"/></el-select></el-form-item>
        <el-form-item label="预测推理时限"><QuantityInput quantity="timeoutSeconds" canonical-unit="s" v-model="prediction.timeoutSeconds" :min="1" :max="300"/></el-form-item>
        <el-form-item label="模型异常处理"><el-tag>不生成预测点，仅评价实测轨迹</el-tag></el-form-item>
      </div>
      <el-alert v-if="!builtinModel && (!models.length || !templates.length)" title="训练模型或推理模板尚未登记" type="info" :closable="false">请在模型仓库登记模型与推理适配器。</el-alert>
      <PredictionRangeSettings v-model="prediction"/>
      <h4>增量训练（全局）</h4>
      <div class="field-grid">
        <el-form-item label="允许自动训练调度"><el-switch v-model="policy.trainingEnabled"/></el-form-item>
        <el-form-item label="启用模型增量训练"><el-switch v-model="prediction.autoIncrementalTraining" :disabled="!policy.trainingEnabled"/></el-form-item>
        <el-form-item label="验证通过后自动切换"><el-switch :model-value="prediction.autoActivate!==false" @update:model-value="prediction.autoActivate=$event"/></el-form-item>
        <el-form-item label="训练所需新增测点"><el-input :model-value="String(prediction.minimumNewSamples??10000)" inputmode="numeric" @update:model-value="setMinimumNewSamples"/><span class="field-help">请输入大于 1 的整数</span></el-form-item>
        <el-form-item v-if="!builtinModel" label="历史复测触发修订训练"><el-switch :model-value="prediction.trainOnRevision!==false" @update:model-value="prediction.trainOnRevision=$event"/></el-form-item>
        <el-form-item label="训练检查间隔"><QuantityInput quantity="trainingIntervalSeconds" canonical-unit="s" v-model="prediction.trainingIntervalSeconds" :min="10" :max="86400"/></el-form-item>
      </div>
      <p>训练成功后保存独立模型版本；验证未通过的版本保留为候选版本。</p>
      <details v-if="!builtinModel" class="parameter-group"><summary>自定义模型训练数据源</summary><slot name="custom-training-source"/></details>
    </details>

    <details class="parameter-group" id="automationAlarm">
      <summary>自动报警</summary>
      <div class="field-grid">
        <el-form-item label="报警声音"><el-select v-model="prediction.alarmTone"><el-option label="三声高音" value="TRIPLE"/><el-option label="双声中音" value="DOUBLE"/><el-option label="单声低音" value="LOW"/></el-select><el-button class="sound-preview" @click="previewAlarm">试听</el-button></el-form-item>
        <el-form-item label="报警评价范围" class="wide"><div><div class="alarm-position-options"><el-checkbox v-for="position in availableAlarmPositions" :key="position.value" :model-value="selectedPositions.includes(position.value)" @update:model-value="checked=>selectPosition(position.value,checked)">{{position.label}}<span class="alarm-distance">{{positionDistance(position.value)}}</span></el-checkbox></div><p>可选位置受启用的预测范围限制。选择较远位置时自动包含前面的全部位置和中间井段；取消某位置时同时取消更远位置。全部取消后不生成新的防碰报警。</p></div></el-form-item>
        <el-form-item label="最低报警等级"><el-select v-model="policy.alarmMinimumLevel"><el-option label="黄色及以上" value="YELLOW"/><el-option label="橙色及以上" value="ORANGE"/><el-option label="红色" value="RED"/></el-select></el-form-item>
        <el-form-item label="Nₚ 段绕障提醒 SF 阈值（严格小于）"><el-input-number v-model="policy.alarmNpSfThreshold" :min=".01" :max="100" :step=".1" :precision="3"/></el-form-item>
        <el-form-item v-if="selectedPositions.length" label="报警动作" class="wide">
          <div class="alarm-actions">
            <el-radio-group v-model="actionLevel" aria-label="报警动作等级" size="small">
              <el-radio-button v-for="level in eligibleLevels" :key="level" :value="level">{{levelLabels[level]}}</el-radio-button>
            </el-radio-group>
            <el-table :data="alarmRuleRows" border size="small" row-key="position">
              <el-table-column label="测点位置" min-width="110"><template #default="{row}">{{positionLabel(row.position)}}</template></el-table-column>
              <el-table-column label="弹窗提醒" width="88"><template #default="{row}"><el-switch :aria-label="`${positionLabel(row.position)}弹窗提醒`" :model-value="row.popup" @update:model-value="v=>setAlarmRule(row,'popup',v)"/></template></el-table-column>
              <el-table-column label="声音提醒" width="88"><template #default="{row}"><el-switch :aria-label="`${positionLabel(row.position)}声音提醒`" :model-value="row.sound" @update:model-value="v=>setAlarmRule(row,'sound',v)"/></template></el-table-column>
              <el-table-column label="提醒内容" min-width="180"><template #default="{row}"><el-input :aria-label="`${positionLabel(row.position)}提醒内容`" :model-value="row.message" maxlength="500" show-word-limit placeholder="留空使用系统报警内容" @update:model-value="v=>setAlarmRule(row,'message',v)"/></template></el-table-column>
            </el-table>
          </div>
        </el-form-item>
        <el-form-item label="提示的等级变化" class="wide"><el-checkbox-group v-model="policy.alarmTransitions"><el-checkbox value="INITIAL">首次风险</el-checkbox><el-checkbox value="UPGRADE">风险升级</el-checkbox><el-checkbox value="DOWNGRADE">风险降级</el-checkbox><el-checkbox value="RESOLVED">风险解除</el-checkbox></el-checkbox-group></el-form-item>
        <el-form-item label="追加数据时风险升级结果有效时限"><QuantityInput quantity="maximumResultAgeSeconds" canonical-unit="s" v-model="policy.maximumResultAgeSeconds" :min="0" :max="60" :precision="1"/></el-form-item>
      </div>
      <p>此时限仅允许使用追加测点前仍有效的风险升级结果；修订、参数变化和邻井变化均不适用，也不能用旧结果解除风险。0 表示禁用。</p>
      <p>各位置的长度在“自动轨迹预测”中配置。</p>
      <p>常规报警等级由工程防碰阈值判定；降级和解除按变化前的等级判断是否达到最低报警等级。Nₚ 段绕障提醒阈值独立于再规划阈值。</p>
    </details>

    <details class="parameter-group" id="automationReplanning">
      <summary>自动轨道再规划</summary>
      <el-form-item label="启用自动再规划"><el-switch v-model="policy.replanningEnabled"/></el-form-item>
      <div v-if="policy.replanningEnabled">
        <h4>自动再规划触发条件</h4><h4>通用配置</h4>
        <div class="field-grid">
          <el-form-item label="连续风险命中次数"><el-input-number v-model="policy.replanningConsecutiveResults" :min="1" :max="100" :precision="0"/></el-form-item>
          <el-form-item label="最短再规划间隔"><QuantityInput quantity="replanningCooldownSeconds" canonical-unit="s" v-model="policy.replanningCooldownSeconds" :min="0" :max="86400" :precision="0"/></el-form-item>
          <el-form-item label="风险来源" class="wide"><el-checkbox-group v-model="policy.replanningSources"><el-checkbox value="ACTUAL">实钻防碰</el-checkbox><el-checkbox value="PREDICTED">预测轨迹偏离与防碰</el-checkbox></el-checkbox-group></el-form-item>
        </div>
        <div class="field-grid">
          <el-form-item label="预测轨迹再规划范围"><el-tag>Nₚ 段（钻头位置至 Nₚ 终点）</el-tag></el-form-item>
          <el-form-item label="预测 Nₚ 再规划 SF 阈值（严格小于）"><el-input-number v-model="policy.replanningNpSfThreshold" :min=".01" :max="100" :step=".1" :precision="3"/></el-form-item>
          <el-form-item label="实测轨迹再规划SF下限（严格小于）"><el-input-number v-model="policy.replanningSfThreshold" :min=".01" :max="100" :step=".1" :precision="3"/></el-form-item>
          <el-form-item label="实测轨迹再规划中心距上限（小于等于）"><QuantityInput quantity="length" canonical-unit="m" v-model="policy.replanningCenterDistanceM" :min=".01" :max="1000" :precision="2"/></el-form-item>
          <el-form-item label="触发方式"><el-select v-model="policy.replanningTriggerMode"><el-option label="首次越限，恢复安全后重新判定" value="FIRST_CROSSING"/><el-option label="每次满足条件" value="LEVEL"/></el-select></el-form-item>
          <el-form-item label="启用预测轨迹偏离再规划"><el-switch v-model="policy.replanningDeviationEnabled"/></el-form-item>
        </div>
        <p>预测轨迹在 Nₚ 段首次满足 SF 严格小于上方独立阈值时触发再规划；再规划提示只弹窗，不播放声音。中心距不单独触发预测再规划。实测轨迹再规划沿用实测 SF 和中心距条件。若同一风险另行触发防碰报警，该报警仍按上方防碰阈值和报警规则执行弹窗及声音提醒。</p>
      </div>
      <p>保存自动规划结果和防碰设计记录；正式设计由人工确认。</p>
    </details>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import {ElMessage} from 'element-plus'
import {alarmLevels,alarmPositions,alarmSelection,toggleAlarmPosition} from '@/utils/alarmScope'
import {predictionDistances} from '@/utils/predictionAssessment'
import {displayQuantity,displayUnit,unitLabel} from '@/utils/engineeringUnits'
import {useDrillingContext} from '@/views/drilling/composables/useDrillingContext'
import PredictionRangeSettings from './PredictionRangeSettings.vue'
import ReplanningDeviationSettings from './ReplanningDeviationSettings.vue'
import {enableCollisionAlarmSound,playCollisionAlarm} from '@/utils/realtimeCollision'
const props=defineProps({modelValue:{type:Object,required:true},prediction:{type:Object,required:true},planning:{type:Object,required:true},models:{type:Array,default:()=>[]},templates:{type:Array,default:()=>[]}})
const emit=defineEmits(['update:modelValue','update:prediction','update:planning'])
const policy=computed({get:()=>props.modelValue,set:value=>emit('update:modelValue',value)})
const prediction=computed({get:()=>props.prediction,set:value=>emit('update:prediction',value)})
const planning=computed({get:()=>props.planning,set:value=>emit('update:planning',value)})
const {configForm}=useDrillingContext()
const selectedPositions=computed(()=>alarmSelection(policy.value))
const enabledWindows=computed(()=>prediction.value.trajectoryAssessment?.enabledWindows||['ZERO','NC','NP'])
const availableAlarmPositions=computed(()=>{const enabled=enabledWindows.value;const max=enabled.includes('NP')?3:enabled.includes('NC')?2:1;return alarmPositions.slice(0,max+1)})
const eligibleLevels=computed(()=>alarmLevels.slice(Math.max(0,alarmLevels.indexOf(policy.value.alarmMinimumLevel))))
const actionLevel=ref(eligibleLevels.value[0])
watch(eligibleLevels,levels=>{if(!levels.includes(actionLevel.value))actionLevel.value=levels[0]})
const alarmRuleRows=computed(()=>{const visible=new Set(availableAlarmPositions.value.map(p=>p.value));return (policy.value.alarmRules||[]).filter(row=>row.level===actionLevel.value&&visible.has(row.position)&&selectedPositions.value.includes(row.position))})
const positionLabels={MEASURED:'当前测点',BIT:'N₀ 零长段',NC:'N꜀ 段轨迹',NP:'Nₚ 段趋势'}
const levelLabels={YELLOW:'黄色',ORANGE:'橙色',RED:'红色'}
watch(()=>props.modelValue.alarmRules,rules=>{if(Array.isArray(rules)&&rules.length)return;const alarmRules=alarmPositions.flatMap(position=>alarmLevels.map(level=>({position:position.value,level,popup:true,sound:true,autoReplan:level!=='YELLOW',message:''})));policy.value={...policy.value,alarmRules}},{immediate:true})
watch(availableAlarmPositions,positions=>{const maximum=positions.at(-1)?.value;if(!maximum)return;const selected=selectedPositions.value;const last=selected.at(-1);if(last&&!positions.some(position=>position.value===last)){policy.value={...policy.value,alarmPositions:positions.map(position=>position.value),alarmSources:['ACTUAL','PREDICTED']}}},{immediate:true})
function selectPosition(position,checked){policy.value=toggleAlarmPosition(policy.value,position,checked)}
function setAlarmRule(row,key,value){policy.value={...policy.value,alarmRules:(policy.value.alarmRules||[]).map(item=>item.position===row.position&&item.level===row.level?{...item,[key]:value}:item)}}
function positionLabel(value){return positionLabels[value]||value}
async function previewAlarm(){try{if(!await enableCollisionAlarmSound())throw Error('当前浏览器不支持声音报警');if(playCollisionAlarm(prediction.value.alarmTone||'TRIPLE')===false)throw Error('请检查浏览器音频权限')}catch(e){ElMessage.warning(e.message||'请检查浏览器音频权限')}}
function positionDistance(position){if(position==='MEASURED')return '最新有效测点';const d=predictionDistances(prediction.value),value=d.zero+(position==='NC'?d.control:position==='NP'?d.trend:0),units=configForm.algorithmDefaults.quantityUnits;return `测点前方 ${Number(displayQuantity(value,'length',units).toPrecision(8))} ${unitLabel(displayUnit('length',units))}` }
const selectedModelKey=computed(()=>builtinModel.value?String(props.models.find(m=>m.model_source==='ATTITUDE_V1'&&m.is_active)?.model_version_id||''):String(prediction.value.modelVersionId||''))
function chooseModel(key){const row=props.models.find(m=>String(m.model_version_id)===key);if(!row)return;if(row.runtime_version){prediction.value.modelSource='ATTITUDE_V1';prediction.value.modelVersionId=null}else{prediction.value.modelSource='CUSTOM';prediction.value.modelVersionId=row.model_version_id}}
function setMinimumNewSamples(value){if(/^\d*$/.test(value))prediction.value={...prediction.value,minimumNewSamples:value}}
const builtinModel=computed(()=>prediction.value.modelSource==='ATTITUDE_V1')
</script>
<style scoped>
.alarm-actions{display:grid;gap:8px;min-width:0;width:100%}.alarm-position-options{display:flex;flex-wrap:wrap;gap:6px 24px}.alarm-distance{margin-left:8px;color:var(--el-text-color-secondary);font-size:12px}.automation-trigger-settings{min-width:0}.parameter-group{border:1px solid var(--el-border-color-light);border-radius:4px;padding:0 14px;margin-bottom:12px;min-width:0}.parameter-group>summary{padding:12px 0;cursor:pointer;font-weight:600;line-height:1.5}.parameter-group[open]>summary{border-bottom:1px solid var(--el-border-color-lighter);margin-bottom:12px}.field-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:0 16px}.field-grid :deep(.el-select),.field-grid :deep(.el-input-number){width:100%}.field-grid :deep(.el-form-item){min-width:0}.field-grid :deep(.el-checkbox-group){display:flex;flex-wrap:wrap;gap:0 18px}.field-grid :deep(.el-checkbox){margin-right:0;max-width:100%;height:auto;min-height:32px}.field-grid :deep(.el-checkbox__label){white-space:normal;line-height:1.5}.field-grid :deep(.el-tag){height:auto;white-space:normal;line-height:1.6}.wide{grid-column:1/-1}.parameter-group h4{margin:14px 0 12px;font-size:14px;color:var(--el-text-color-primary)}.parameter-group p{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary)}.parameter-group>.el-button{margin-bottom:14px}.section-link{margin-top:0}
</style>
