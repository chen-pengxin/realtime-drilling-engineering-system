<template>
 <section v-if="result&&result.status!=='NOT_REQUIRED'" class="planning-diagnostics">
  <el-descriptions v-if="initialization" :column="3" border size="small">
   <el-descriptions-item label="实际初值构建方法">{{initialization.method}}</el-descriptions-item>
   <el-descriptions-item label="初值构建耗时">{{number(initialization.seconds)}} s</el-descriptions-item>
   <el-descriptions-item label="计算随机种子">{{initialization.randomSeed??'—'}}</el-descriptions-item>
   <el-descriptions-item v-if="initialization.closureSeconds!=null" label="方向闭合阶段">{{number(initialization.closureSeconds)}} s</el-descriptions-item>
   <el-descriptions-item v-if="initialization.physicalSeconds!=null" label="物理可行性搜索阶段">{{number(initialization.physicalSeconds)}} s</el-descriptions-item>
   <el-descriptions-item v-if="initialization.reason" label="回退原因">{{initialization.reason}}</el-descriptions-item>
  </el-descriptions>
  <p v-if="result.target_selection" class="solver-message">本次目标：{{result.target_selection.target_name||'设计靶点'}}<template v-if="result.target_selection.target_design_md != null">；设计测深 {{number(result.target_selection.target_design_md)}} m</template><template v-if="result.target_selection.distance_m != null">；距起始测点 {{number(result.target_selection.distance_m)}} m</template></p>
  <p v-if="circleAudit" class="solver-message">圆形靶区：入靶点与靶点距离 {{number(circleAudit.intersection_distance_m)}} m；轨迹终点与靶点距离 {{number(circleAudit.terminal_distance_m)}} m；两项均须小于目标容差 {{number(circleAudit.maximum_distance_m)}} m。<template v-if="circleAudit.entry?.entry">入靶点：北 {{number(circleAudit.entry.entry.north)}} m，东 {{number(circleAudit.entry.entry.east)}} m，垂深 {{number(circleAudit.entry.entry.tvd)}} m。</template><template v-else>无有效前向入靶点。</template></p>
  <el-alert v-if="!result.feasible_solution" :title="candidateTitle" type="warning" :closable="false" show-icon>
   <ul v-if="failures.length"><li v-for="reason in failures" :key="reason">{{reason}}</li></ul>
   <p v-else>约束核验未通过或未完成，暂无详细审计记录。</p>
  </el-alert>
  <p v-if="result.diagnostics?.solver_messages?.length" class="solver-message">求解器终止信息：{{result.diagnostics.solver_messages.join('；')}}</p>
  <el-collapse v-if="constraints.length||algorithms.length">
   <el-collapse-item v-if="constraints.length" title="约束实际值与限值" name="constraints">
    <el-table :data="constraints" border size="small" max-height="360">
     <el-table-column prop="constraint" label="约束" min-width="150"/>
     <el-table-column label="实际值" min-width="100"><template #default="{row}">{{number(row.actual)}} {{row.unit}}</template></el-table-column>
     <el-table-column label="要求" min-width="100"><template #default="{row}">{{row.relation}} {{number(row.limit)}} {{row.unit}}</template></el-table-column>
     <el-table-column label="核验" width="85"><template #default="{row}"><el-tag :type="row.passed?'success':'danger'">{{row.passed?'通过':'未通过'}}</el-tag></template></el-table-column>
    </el-table>
   </el-collapse-item>
   <el-collapse-item v-if="algorithms.length" title="各算法求解结果与原因" name="algorithms">
    <el-table :data="algorithms" border size="small" max-height="420">
     <el-table-column prop="solver" label="算法" width="115"/>
     <el-table-column label="状态" min-width="130"><template #default="{row}">{{planningResultState(row.status)}}</template></el-table-column>
     <el-table-column label="候选轨迹" width="90"><template #default="{row}">{{row.candidate_available?'已返回':'未返回'}}</template></el-table-column>
     <el-table-column label="停止原因及诊断" min-width="260"><template #default="{row}"><div>{{planningStopReason(row.stop_reason)}}</div><div v-for="reason in [...(row.failure_reasons||[]),...(row.solver_messages||[])]" :key="reason">{{reason}}</div></template></el-table-column>
    </el-table>
   </el-collapse-item>
  </el-collapse>
 </section>
</template>
<script setup>
import {computed} from 'vue'
import {planningStopReason,planningResultState,planningFailureReasons,planningInitializationSummary} from '@/utils/replanningDiagnostics'
const props=defineProps({result:Object})
const initialization=computed(()=>planningInitializationSummary(props.result))
const failures=computed(()=>planningFailureReasons(props.result))
const constraints=computed(()=>props.result?.diagnostics?.constraints||props.result?.solver_metadata?.constraint_details||[])
const algorithms=computed(()=>props.result?.diagnostics?.algorithms||[])
const circleAudit=computed(()=>props.result?.target_position_audit?.method==='CIRCLE_PLANE_INTERSECTION'?props.result.target_position_audit:null)
const candidateTitle=computed(()=>props.result?.trajectory?.length?(props.result.verification_complete===false?'已返回中断前候选轨迹，最终核验未完成':'已返回最终候选轨迹，未通过约束核验'):'未生成候选轨迹')
const number=value=>value==null?'—':Number(value).toLocaleString('zh-CN',{maximumFractionDigits:6})
</script>
<style scoped>
.planning-diagnostics{margin:12px 0}.planning-diagnostics ul{margin:8px 0;padding-left:20px;line-height:1.7}.solver-message{overflow-wrap:anywhere;font-size:13px;line-height:1.6;color:var(--el-text-color-regular)}
</style>
