<template>
  <details open class="quantity-units"><summary>量纲与单位</summary>
    <el-form-item label="狗腿度、造斜率与转向率的显示基长（m）"><el-input-number :model-value="modelValue.doglegIntervalM" :min=".0001" :max="10000" :controls="false" @update:model-value="$emit('update:modelValue',{...modelValue,doglegIntervalM:$event})" /></el-form-item>
    <p>默认按30m表示，可改为25m、100m等基长。数值同步换算，不会只改单位文字。计算与存储仍使用米、度和度/30m。</p>
    <el-table :data="rows" border><el-table-column prop="name" label="物理量"/><el-table-column prop="unit" label="系统计算单位"/><el-table-column prop="display" label="显示单位"/></el-table>
  </details>
</template>
<script setup>
import {computed} from 'vue'
const props=defineProps({modelValue:{type:Object,default:()=>({doglegIntervalM:30})}})
defineEmits(['update:modelValue'])
const rows=computed(()=>[{name:'测深、垂深、位移、半径与允许偏差',unit:'m',display:'m'},{name:'井斜、方位、靶面倾角',unit:'°',display:'°'},{name:'狗腿度、造斜率、转向率',unit:'°/30m',display:`°/${props.modelValue.doglegIntervalM}m`},{name:'轨迹曲率',unit:'rad/m',display:'rad/m'},{name:'钻压',unit:'kN',display:'kN'},{name:'机械钻速',unit:'m/h',display:'m/h'},{name:'排量',unit:'L/s',display:'L/s'},{name:'压力',unit:'MPa',display:'MPa'},{name:'温度',unit:'℃',display:'℃'},{name:'转速',unit:'r/min',display:'r/min'},{name:'重力分量',unit:'m/s²',display:'m/s²'},{name:'磁场分量',unit:'nT',display:'nT'}])
</script>
<style scoped>.quantity-units{padding:14px;border:1px solid var(--el-border-color-light)}summary{font-weight:600;margin-bottom:16px}p{line-height:1.7;font-size:13px;color:var(--el-text-color-regular)}</style>
