<template>
  <div class="rate-bounds">
    <el-form-item v-for="field in fields" :key="field.key" :label="field.label">
      <el-switch :aria-label="`启用${field.label}`" :model-value="values[field.key]!=null"
        @update:model-value="on=>values[field.key]=on?(field.lower?0:defaultChangeRateForScene(scene)):null" />
      <QuantityInput v-if="values[field.key]!=null" v-model="values[field.key]" :aria-label="field.label"
        :quantity="field.key" canonical-unit="deg/30m" :min="field.lower?0:.01" :step=".1" />
    </el-form-item>
    <el-alert v-if="issue" :title="issue" type="error" :closable="false" class="rate-issue" />
    <p class="rate-help">按新增井段内的绝对变化率约束。正的下限会限制相应角度不变的井段；方位角无定义的测段不参与方位角下限校验。</p>
  </div>
</template>
<script setup>
import {computed} from 'vue'
import {defaultChangeRateForScene,changeRateBoundsIssue} from '@/utils/replanningScenarios'
const props=defineProps({values:{type:Object,required:true},scene:String,suffix:{type:String,default:''}})
const issue=computed(()=>changeRateBoundsIssue(props.values,props.suffix))
const fields=computed(()=>Object.entries({Inclination:'井斜角',Azimuth:'方位角'}).flatMap(([angle,label])=>[
  {key:`min${angle}Rate${props.suffix}`,label:`最小${label}变化率`,lower:true},
  {key:`max${angle}Rate${props.suffix}`,label:`最大${label}变化率`,lower:false}
]))
</script>
<style scoped>
.rate-bounds{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));column-gap:16px;grid-column:1/-1}
.rate-issue,.rate-help{grid-column:1/-1}.rate-help{color:var(--el-text-color-secondary);font-size:12px;margin:0 0 12px}
</style>
