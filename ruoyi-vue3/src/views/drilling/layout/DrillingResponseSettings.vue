<template>
  <div class="drilling-response-settings">
    <div class="response-fields">
      <el-form-item label="滑动曲率 K滑动"><QuantityInput quantity="slidingCurvatureDegPer30m" canonical-unit="deg/30m" :model-value="sliding" @update:model-value="$emit('update:sliding', $event)" :min="0" :precision="3" :step=".1" /></el-form-item>
      <el-form-item label="复合曲率 K复合"><QuantityInput quantity="compositeCurvatureDegPer30m" canonical-unit="deg/30m" :model-value="composite" @update:model-value="$emit('update:composite', $event)" :min="0" :precision="3" :step=".1" /></el-form-item>
    </div>
  </div>
</template>
<script setup>
defineProps({sliding:{type:Number,default:10},composite:{type:Number,default:1}})
defineEmits(['update:sliding','update:composite'])
</script>
<style scoped>
.response-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 16px}.response-fields :deep(.el-input-number){width:100%}
</style>
