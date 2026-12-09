<template>
  <div class="geomagnetic-fields">
    <el-form-item label="计算方式"><el-tag>本地离线计算</el-tag></el-form-item>
    <el-form-item label="地磁模型"><el-select :model-value="modelValue.model" @update:model-value="update('model',$event)"><el-option label="按参考日期自动选择" value="auto"/><el-option label="世界地磁模型（WMM）" value="wmm"/><el-option label="国际地磁参考场（IGRF）" value="igrf"/></el-select></el-form-item>
    <el-form-item label="缓存有效期（秒，0 表示不缓存）"><el-input-number :model-value="modelValue.cacheTtlSeconds" :min="0" :max="31536000" :step="60" @update:model-value="update('cacheTtlSeconds',$event)"/></el-form-item>
  </div>
</template>
<script setup>
const props=defineProps({modelValue:{type:Object,required:true}}),emit=defineEmits(['update:modelValue'])
function update(key,value){emit('update:modelValue',{...props.modelValue,[key]:value})}
</script>
<style scoped>.geomagnetic-fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 16px}.geomagnetic-fields :deep(.el-input-number),.geomagnetic-fields :deep(.el-select){width:100%}.service-address{grid-column:1/-1}@media(max-width:1100px){.geomagnetic-fields{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:650px){.geomagnetic-fields{grid-template-columns:1fr}}</style>
