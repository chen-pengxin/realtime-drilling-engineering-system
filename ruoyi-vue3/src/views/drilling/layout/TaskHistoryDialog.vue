<template>
  <ResizableDialog v-model="state.historyOpen.value" :title="title" width="min(1100px,calc(100vw - 32px))" append-to-body>
    <p class="history-context">{{wellLabel || '请选择井眼'}}</p>
    <el-alert v-if="state.historyError.value" :title="state.historyError.value" type="error" :closable="false"><el-button link @click="state.loadHistory()">重试</el-button></el-alert>
    <el-table v-loading="state.historyLoading.value" :data="state.history.value" max-height="520" empty-text="该井眼暂无此类历史任务" @row-dblclick="$emit('view',$event)">
      <el-table-column type="index" label="序号" width="72" :index="index=>(state.historyPage.value-1)*state.historyPageSize+index+1"/>
      <el-table-column prop="title" label="任务" min-width="200"/>
      <el-table-column prop="status" label="状态" min-width="120"><template #default="{row}">{{label(row.status)}}</template></el-table-column>
      <el-table-column prop="created_at" label="时间" min-width="180"/>
      <el-table-column label="操作" width="110"><template #default="{row}"><el-button link type="primary" @click="$emit('view',row)">查看结果</el-button></template></el-table-column>
    </el-table>
    <el-pagination v-if="state.historyTotal.value" :current-page="state.historyPage.value" :page-size="state.historyPageSize" :total="state.historyTotal.value" layout="total, prev, pager, next" @current-change="state.loadHistory({page:$event})"/>
  </ResizableDialog>
</template>
<script setup>
import ResizableDialog from '@/components/ResizableDialog.vue'
import {label} from '@/views/drilling/centers/shared/labels'
defineProps({state:{type:Object,required:true},title:String,wellLabel:String})
defineEmits(['view'])
</script>
<style scoped>.history-context{margin:0 0 12px;color:var(--el-text-color-secondary)}.el-pagination{margin-top:16px;justify-content:flex-end}</style>
