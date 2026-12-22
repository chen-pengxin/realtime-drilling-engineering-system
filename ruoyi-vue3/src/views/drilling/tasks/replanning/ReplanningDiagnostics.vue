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
  <el-descriptions v-if="result.target_selection" :column="3" border size="small" class="target-selection">
   <el-descriptions-item label="本次目标">{{result.target_selection.target_name||'设计靶点'}}</el-descriptions-item>
   <el-descriptions-item v-if="result.target_selection.target_design_md != null" label="设计测深">{{number(result.target_selection.target_design_md)}} m</el-descriptions-item>
   <el-descriptions-item v-if="result.target_selection.distance_m != null" label="距起始测点">{{number(result.target_selection.distance_m)}} m</el-descriptions-item>
  </el-descriptions>
  <el-descriptions v-if="targetAudit" :column="3" border size="small" class="target-audit">
   <el-descriptions-item label="目标位置核验">{{targetAuditLabel}}</el-descriptions-item>
   <el-descriptions-item label="入靶点与靶心距离">{{number(targetAudit.intersection_distance_m ?? targetAudit.entry_distance_m)}} m</el-descriptions-item>
   <el-descriptions-item label="轨迹终点与靶心距离">{{number(targetAudit.terminal_distance_m)}} m</el-descriptions-item>
   <el-descriptions-item label="目标容差">{{number(targetAudit.maximum_distance_m)}} m</el-descriptions-item>
   <el-descriptions-item label="入靶点坐标">{{coordinates(targetAudit.entry)}}</el-descriptions-item>
   <el-descriptions-item label="核验结果"><el-tag :type="targetAudit.passed?'success':'danger'">{{targetAudit.passed?'通过':'未通过'}}</el-tag></el-descriptions-item>
  </el-descriptions>
  <el-alert v-if="!result.feasible_solution" :title="candidateTitle" type="warning" :closable="false" show-icon>
   <ul v-if="failures.length"><li v-for="reason in failures" :key="reason">{{reason}}</li></ul>
   <p v-else>约束核验未通过或未完成，暂无详细审计记录。</p>
  </el-alert>
  <p v-if="solverMessages.length" class="solver-message">求解状态：{{solverMessages.join('；')}}</p>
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
const targetAudit=computed(()=>props.result?.target_position_audit||null)
const targetAuditLabel=computed(()=>targetAudit.value?.method==='CIRCLE_PLANE_INTERSECTION'?'圆形靶窗靶平面交点':'目标位置核验')
const solverMessages=computed(()=>[...(props.result?.diagnostics?.solver_messages||[])].map(solverMessageLabel))
const candidateTitle=computed(()=>props.result?.trajectory?.length?(props.result.verification_complete===false?'已返回中断前候选轨迹，最终核验未完成':'已返回最终候选轨迹，未通过约束核验'):'未生成候选轨迹')
const number=value=>value==null?'—':Number(value).toLocaleString('zh-CN',{maximumFractionDigits:6})
const coordinates=entry=>{
 const values=[entry?.north,entry?.east,entry?.tvd].map(value=>value==null?'—':`${number(value)} m`)
 return values.some(value=>value!=='—')?`北 ${values[0]}；东 ${values[1]}；垂深 ${values[2]}`:'—'
}
function solverMessageLabel(value){
 const labels={projected_gradient_tolerance:'投影梯度达到容差',step_tolerance:'步长达到容差',function_tolerance:'目标函数变化达到容差',iteration_limit:'达到迭代次数上限',maxiter:'达到迭代次数上限'}
 return labels[String(value||'').toLowerCase()]||value
}
</script>
<style scoped>
.planning-diagnostics{margin:12px 0}.planning-diagnostics ul{margin:8px 0;padding-left:20px;line-height:1.7}.solver-message{overflow-wrap:anywhere;font-size:13px;line-height:1.6;color:var(--el-text-color-regular)}.target-selection,.target-audit{margin:10px 0}
</style>
