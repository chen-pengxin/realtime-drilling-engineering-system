<template><div class="standard-constraints"><template v-if="section==='target'">      <el-form-item label="中靶位置约束"><el-select v-model="modelValue.target_position_method"><el-option label="空间坐标闭合（公式39）" value="COORDINATE_CLOSURE"/><el-option label="入靶点位置关系（10.4）" value="TARGET_PLANE_DEVIATIONS"/></el-select></el-form-item>
      <template v-if="modelValue.target_position_method==='TARGET_PLANE_DEVIATIONS'">
       <el-form-item label="靶面法线井斜"><QuantityInput quantity="inclination" canonical-unit="deg" v-model="modelValue.target_plane_inclination_deg" :min="0" :max="180"/></el-form-item>
       <el-form-item label="靶面法线方位"><QuantityInput quantity="azimuth" canonical-unit="deg" v-model="modelValue.target_plane_azimuth_deg" :min="0" :max="360"/></el-form-item>
       <el-form-item v-for="(label,i) in ['纵向允许偏差','横向允许偏差','法向允许偏差']" :key="label" :label="label"><QuantityInput quantity="length" canonical-unit="m" v-model="modelValue.target_deviation_limits_m[i]" :min=".0001"/></el-form-item>
      </template>
</template><template v-else>      <el-form-item label="绕障判别方法"><el-select v-model="modelValue.collision_scene_method"><el-option label="预测井段风险判别" value="PREDICTED_INTERVAL_RISK"/><el-option label="绕障必要性判别（SY/T 5435-2012）" value="SYT_5435_9_3_4"/></el-select></el-form-item>
<div v-if="modelValue.collision_scene_method==='SYT_5435_9_3_4'"><el-button @click="modelValue.obstacle_cylinders.push({name:'障碍域',north:0,east:0,radius_m:5})">添加障碍圆柱</el-button><el-table :data="modelValue.obstacle_cylinders"><el-table-column label="名称"><template #default="{row}"><el-input v-model="row.name"/></template></el-table-column><el-table-column v-for="(label,key) in {north:'北坐标',east:'东坐标',radius_m:'安全绕障半径'}" :key="key" :label="label"><template #default="{row}"><QuantityInput quantity="length" v-model="row[key]"/></template></el-table-column><el-table-column width="70"><template #default="{$index}"><el-button link @click="modelValue.obstacle_cylinders.splice($index,1)">删除</el-button></template></el-table-column></el-table></div></template></div></template>
<script setup>
defineProps({modelValue:{type:Object,required:true},section:{type:String,default:"target"}})
</script>
<style scoped>.standard-constraints{display:contents}</style>
