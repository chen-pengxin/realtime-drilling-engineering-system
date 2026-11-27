<template>
  <details open class="parameter-group">
    <summary>自动处理与数据触发条件</summary>
    <div class="field-grid">
      <el-form-item label="启用后台自动闭环"><el-switch v-model="policy.enabled" /></el-form-item>
      <el-form-item label="新数据自动防碰评价"><el-switch v-model="policy.collisionEnabled" /></el-form-item>
      <el-form-item label="新数据自动姿态预测"><el-switch v-model="policy.predictionEnabled" /></el-form-item>
      <el-form-item label="允许后台自动增量训练"><el-switch v-model="policy.trainingEnabled" /></el-form-item>
      <el-form-item label="历史复测或数据修订自动重算"><el-switch v-model="policy.recalculateOnRevision" /></el-form-item>
      <el-form-item label="触发事件" class="wide"><el-checkbox-group v-model="policy.triggerEvents"><el-checkbox value="VERSION_CHANGED">正式版本变化</el-checkbox><el-checkbox value="CONFIG_CHANGED">工程参数更新</el-checkbox><el-checkbox value="SCOPE_CHANGED">工程关系或邻井选择变化</el-checkbox><el-checkbox value="STARTUP">启动补偿</el-checkbox></el-checkbox-group></el-form-item>
      <el-form-item label="数据事件合并窗口（毫秒）"><el-input-number v-model="policy.eventBatchWindowMs" :min="0" :max="5000" :precision="0" /></el-form-item>
      <el-form-item label="保守升级报警最大输入滞后（秒）"><el-input-number v-model="policy.maximumResultAgeSeconds" :min="0" :max="60" :precision="1" /></el-form-item>
      <el-form-item label="失败最多重试次数"><el-input-number v-model="policy.maxRetries" :min="0" :max="20" :precision="0" /></el-form-item>
    </div>
    <div v-for="stage in stages" :key="stage.key" class="trigger-stage">
      <h4>{{ stage.label }}数据门槛</h4><div class="field-grid">
        <el-form-item label="最少新增测点（个）"><el-input-number v-model="policy[stage.key+'MinimumNewSamples']" :min="1" :max="10000" :precision="0" /></el-form-item>
        <el-form-item label="最少新增井深（m）"><el-input-number v-model="policy[stage.key+'MinimumAdvanceM']" :min="0" :max="10000" :precision="2" /></el-form-item>
        <el-form-item label="最短处理间隔（秒）"><el-input-number v-model="policy[stage.key+'MinimumIntervalSeconds']" :min="0" :max="3600" :precision="1" /></el-form-item>
      </div>
    </div>
    <p>新增测点数、井深和间隔同时满足后处理；邻井更新与已启用的参数、关系变化单独触发。仅正钻井、正式可用数据和已确认工程参数参与自动决策。</p>
    <el-button @click="$emit('training')">配置增量训练触发条件</el-button>
  </details>
  <details open class="parameter-group">
    <summary>自动再规划触发条件</summary><div class="field-grid">
      <el-form-item label="启用自动再规划"><el-switch v-model="policy.replanningEnabled" /></el-form-item>
      <el-form-item label="触发方式"><el-select v-model="policy.replanningTriggerMode"><el-option label="达到配置等级" value="LEVEL" /><el-option label="升级达到配置等级" value="UPGRADE" /></el-select></el-form-item>
      <el-form-item label="最低风险等级"><el-select v-model="policy.replanningMinimumLevel"><el-option label="黄色及以上" value="YELLOW" /><el-option label="橙色及以上" value="ORANGE" /><el-option label="红色" value="RED" /></el-select></el-form-item>
      <el-form-item label="连续风险命中次数"><el-input-number v-model="policy.replanningConsecutiveResults" :min="1" :max="100" :precision="0" /></el-form-item>
      <el-form-item label="最短再规划间隔（秒）"><el-input-number v-model="policy.replanningCooldownSeconds" :min="0" :max="86400" :precision="0" /></el-form-item>
      <el-form-item label="风险来源"><el-checkbox-group v-model="policy.replanningSources"><el-checkbox value="ACTUAL">实钻防碰</el-checkbox><el-checkbox value="PREDICTED">预测井段防碰</el-checkbox></el-checkbox-group></el-form-item>
    </div><p>自动保存候选方案和设计防碰记录；正式设计启用仍由人工决定。</p>
  </details>
  <details open class="parameter-group">
    <summary>报警触发条件</summary><div class="field-grid">
      <el-form-item label="报警来源"><el-checkbox-group v-model="policy.alarmSources"><el-checkbox value="ACTUAL">实钻防碰</el-checkbox><el-checkbox value="PREDICTED">预测井段防碰</el-checkbox></el-checkbox-group></el-form-item>
      <el-form-item label="提示的等级变化" class="wide"><el-checkbox-group v-model="policy.alarmTransitions"><el-checkbox value="INITIAL">首次风险</el-checkbox><el-checkbox value="UPGRADE">风险升级</el-checkbox><el-checkbox value="DOWNGRADE">风险降级</el-checkbox><el-checkbox value="RESOLVED">风险解除</el-checkbox></el-checkbox-group></el-form-item>
    </div><p>最低报警等级、声音和弹窗开关在下方配置；降级和解除按变化前的等级判断门槛。通知按用户保存在后台，分页查看和刷新不会截断未读记录。</p>
  </details>
</template>
<script setup>
import { computed } from 'vue'
const props=defineProps({modelValue:{type:Object,required:true}})
const emit=defineEmits(['update:modelValue','training'])
const policy=computed({get:()=>props.modelValue,set:value=>emit('update:modelValue',value)})
const stages=[{key:'collision',label:'实钻防碰'},{key:'prediction',label:'姿态预测'}]
</script>
<style scoped>
.parameter-group{border:1px solid var(--el-border-color-light);border-radius:4px;padding:0 14px;margin-bottom:12px}.parameter-group>summary{padding:12px 0;cursor:pointer;font-weight:600}.parameter-group[open]>summary{border-bottom:1px solid var(--el-border-color-lighter);margin-bottom:12px}.field-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:0 16px}.field-grid :deep(.el-select),.field-grid :deep(.el-input-number){width:100%}.wide{grid-column:1/-1}.trigger-stage h4{margin:12px 0}.parameter-group p{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary)}.parameter-group>.el-button{margin-bottom:14px}
</style>
