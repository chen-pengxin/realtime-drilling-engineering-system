<template>
  <DrillingPageFrame title="实时数据接入" basic-context>
    <el-tabs v-model="managementTab"><el-tab-pane v-for="tab in managementTabs" :key="tab.name" :name="tab.name" :label="tab.label" /></el-tabs>
    <EmbeddedDrilling v-if="managementTab==='connectors'"><ConnectorManager /></EmbeddedDrilling>
    <EmbeddedDrilling v-else-if="managementTab==='quality'"><DataIssueLog /></EmbeddedDrilling>
  </DrillingPageFrame>
</template>
<script setup>
import {defineAsyncComponent} from 'vue'
import DrillingPageFrame from '../layout/DrillingPageFrame.vue'
import EmbeddedDrilling from '../layout/EmbeddedDrilling.vue'
import {useManagementTabs} from '../composables/useManagementTabs'
const ConnectorManager=defineAsyncComponent(()=>import('../centers/connectors/index.vue'))
const DataIssueLog=defineAsyncComponent(()=>import('../centers/quality/index.vue'))
const {tabs:managementTabs,active:managementTab}=useManagementTabs([{name:'connectors',label:'连接器配置'},{name:'quality',label:'数据异常日志'}])
</script>
