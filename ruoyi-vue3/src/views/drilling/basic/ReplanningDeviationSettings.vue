<template>
 <section class="replanning-deviation-settings">
  <h4>偏离判断</h4>
  <el-table :data="deviationPlanes" border>
   <el-table-column label="参与判断" width="100"><template #default="s"><el-checkbox :model-value="settings.planes[s.row.key].enabled" :aria-label="`使用${s.row.label}偏差判断`" @update:model-value="value=>update(s.row.key,{enabled:value})"/></template></el-table-column>
   <el-table-column prop="label" label="平面" min-width="120"/>
   <el-table-column label="允许偏差" min-width="170"><template #default="s"><QuantityInput :key="`${s.row.key}:${settings.planes[s.row.key].enabled}`" :model-value="settings.planes[s.row.key].thresholdM" quantity="thresholdM" :min="0.001" :max="10000" :disabled="!settings.planes[s.row.key].enabled" @update:model-value="value=>update(s.row.key,{thresholdM:value})"/></template></el-table-column>
  </el-table>
  <p>在已启用的预测范围内，对零长段终点、各单根末端和所选范围终点的预测点，与同测深设计点比较。任一所选平面偏差超过允许值时，触发“偏离”再规划；未勾选的平面不参与判断。</p>
  <p>检查完整预测井段的防碰风险，存在风险时采用“防碰”再规划。两项均未触发时无需再规划；缺少预测、设计或有效防碰结果时等待补齐。</p>
 </section>
</template>
<script setup>
import {computed} from 'vue'
import {deviationPlanes,replanningDeviation} from '@/utils/predictionAssessment'
const props=defineProps({modelValue:{type:Object,required:true}}),emit=defineEmits(['update:modelValue'])
const settings=computed(()=>replanningDeviation(props.modelValue))
function update(key,patch){emit('update:modelValue',{...settings.value,planes:{...settings.value.planes,[key]:{...settings.value.planes[key],...patch}}})}
</script>
<style scoped>.replanning-deviation-settings{min-width:0}h4{margin:16px 0 12px}p{font-size:13px;line-height:1.7;color:var(--el-text-color-secondary)}</style>
