<template>
  <div class="drilling-response-settings">
    <div class="response-fields">
      <el-form-item label="滑动曲率 K滑动"><QuantityInput quantity="slidingCurvatureDegPer30m" canonical-unit="deg/30m" :model-value="sliding" @update:model-value="$emit('update:sliding', $event)" :min="0" :precision="3" :step=".1" /></el-form-item>
      <el-form-item label="复合曲率 K复合"><QuantityInput quantity="compositeCurvatureDegPer30m" canonical-unit="deg/30m" :model-value="composite" @update:model-value="$emit('update:composite', $event)" :min="0" :precision="3" :step=".1" /></el-form-item>
    </div>
    <p class="response-help">按两种钻进曲率方向一致、进尺线性加权求解。比例为各段滑动与复合进尺占比；目标曲率须在两种响应之间。两种响应相同时采用全复合钻进。</p>
  </div>
</template>
<script setup>
defineProps({sliding:{type:Number,default:6},composite:{type:Number,default:0}})
defineEmits(['update:sliding','update:composite'])
</script>
<style scoped>
.response-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 16px}.response-help{margin:0 0 12px;color:var(--el-text-color-secondary);font-size:12px;line-height:1.6}.response-fields :deep(.el-input-number){width:100%}
</style>
