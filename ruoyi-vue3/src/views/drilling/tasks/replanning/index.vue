<template>
  <DrillingPageFrame title="轨迹再规划">
    <el-alert v-if="task.dataError.value" :title="task.dataError.value" type="warning" :closable="false" />
    <el-alert v-if="task.targetNotice.value" :title="task.targetNotice.value" type="info" :closable="false" show-icon />
    <el-alert v-if="processingBlocked" title="该井眼的再规划作业已提交且尚未结束，处理完成前不能重复生成方案。" type="info" :closable="false" />
    <el-alert v-if="processingState?.processing_message" :title="processingState.processing_message" type="warning" :closable="false" />
    <el-alert v-if="task.stageNotice.value" :title="task.stageNotice.value" type="info" :closable="false" />
    <EngineeringWorkspace ref="workspace" task-type="replanning"
      :title="title"
      :well-label="boreLabel"
      :datum="datum"
      :reference-settings="referenceSettings"
      :has-result="!!result" :inputs-loading="task.inputsLoading.value"
      :trajectories="planTrajectories"
      :target-points="task.targetPoints.value"
      :target-mds="task.targetPoints.value.map(p=>Number(p.md))"
      :original-trajectories="originalTrajectories"
      :show-original="true"
      :show-collision-design="true"
      :show-targets="true"
      :show-start-point="false"
      :risk-segments="riskSegments"
      :risk-label="riskLabel"
      :minimum-sf="minimumSf"
      :minimum-centerline-distance="displayResult?.solver_metadata?.minimum_centerline_distance_m ?? displayResult?.constraint_audit?.minimum_centerline_distance_m"
      @save="saveDraft"
      @rename="renameDraft"
      @history="openHistory"
      @export="exportBundle($event?.format||'bundle', $event?.sections)"
      @connection-portal="openConnectionPortal"
      @reference-change="saveReferenceSettings"
      @refresh="task.loadBores"
    >
      <template #input>
        <el-alert v-if="realtimeAlert" title="已从实时防碰预警进入绕障再规划" :description="realtimeAlertDescription" type="warning" show-icon :closable="false" />
        <el-form label-position="top" class="task-form">
          <el-collapse v-model="inputSections">
            <el-collapse-item title="井身信息" name="wellInfo">
              <el-form-item label="井型"><el-radio-group v-model="form.wellType"><el-radio value="VERTICAL">直井</el-radio><el-radio value="DIRECTIONAL">定向井</el-radio></el-radio-group></el-form-item>
            </el-collapse-item>
            <el-collapse-item title="规划起点" name="well">
              <el-form-item label="规划起算点"><el-radio-group v-model="form.startFrom" :disabled="task.referenceKind.value==='DESIGN'"><el-radio value="SURFACE">井口（设计井）</el-radio><el-radio value="LAST_SURVEY">最新测点（正钻井）</el-radio></el-radio-group></el-form-item>
              <div v-if="planningStart" class="start-state"><b>{{ form.startFrom==='SURFACE'?'井口':'最新测点' }} · 测深 {{ num(planningStart.md) }} m</b><span>井斜角 {{ num(planningStart.inclination) }}° · 方位角 {{ num(planningStart.azimuth) }}°</span><small>北坐标 {{ num(planningStart.north) }} · 东坐标 {{ num(planningStart.east) }} · 垂深 {{ num(planningStart.tvd) }}</small></div>
              <div class="field-help">井口起算按目标与约束重新设计；首直井段最小 {{configForm.algorithmDefaults.planning.surfaceDefaults?.initialVerticalMinimumM??300}} m，默认值可在工程参数管理中修改。</div>
            </el-collapse-item>
            <el-collapse-item title="再规划场景" name="scene">
              <el-form-item><el-select v-model="sceneMode" aria-label="再规划场景"><el-option label="自动识别" value="AUTO"/><el-option v-for="s in planningScenes" :key="s.value" :label="s.label" :value="s.value"/></el-select></el-form-item>
              <div class="field-help">{{sceneLabel}}：{{sceneMode==='AUTO'?recognizedScene.reason:'已选择该场景的独立配置'}}</div>
              <div v-if="!surfaceDesign&&trendAssessment?.scene_audit?.planes" class="field-help">Np单根范围终点测深：{{num(trendAssessment.scene_audit.prediction_window?.trend_end_md)}} m，已评价{{trendAssessment.scene_audit.plane_samples?.length||0}}个预测位置。<span v-for="(plane,key) in trendAssessment.scene_audit.planes" :key="key">{{({horizontal:'水平面',vertical:'垂直剖面',normal:'法平面'})[key]}}：{{plane.enabled?`${num(plane.value_m)} m（测深 ${num(plane.md)}）/ 允许 ${plane.threshold_m} m${plane.exceeded?'（超限）':''}`:'未参与'}}；</span></div>
            </el-collapse-item>
            <el-collapse-item title="算法配置" name="solver"><el-form-item label="求解器"><el-select v-model="form.solver" style="width:100%"><el-option v-for="s in solverOptions" :key="s" :label="solverLabel(s)" :value="s" /></el-select></el-form-item>
          <div class="two-fields"><el-form-item label="轨迹段组合"><el-select v-model="nativeTrajectoryMode" style="width:100%"><el-option v-for="mode in trajectoryModes" :key="mode" :label="trajectoryModeLabel(mode)" :value="mode" /></el-select></el-form-item><el-form-item label="轨迹段数"><el-select v-model="nativeSegmentCount" style="width:100%"><el-option v-for="count in segmentCounts" :key="count" :label="`${count} 段（${segmentSequence(count)}）`" :value="count" /></el-select></el-form-item></div>
          <el-form-item label="圆弧段计算模型"><el-select v-model="nativeArcSegmentModel" style="width:100%"><el-option v-for="model in arcSegmentModels" :key="model" :label="arcSegmentModelLabel(model)" :value="model" /></el-select></el-form-item>
          <el-form-item label="最大迭代次数"><el-input-number v-model="form.maxIterations" :min="1" :max="5000" /></el-form-item></el-collapse-item><el-collapse-item title="目标点约束" name="target">
          <el-form-item label="目标来源"><el-radio-group v-model="targetMode"><el-radio-button value="AUTO">前方最近靶点</el-radio-button><el-radio-button value="MANUAL">手动指定</el-radio-button></el-radio-group></el-form-item><el-button v-if="targetMode==='MANUAL'" :disabled="!design?.stations?.length||manualProgressMd==null" @click="designPointPicker.show()">从原始设计选点</el-button><p v-if="selectedDesignPoint&&targetMode==='MANUAL'&&!manualTargetIssue" class="field-help">原始设计 v{{design?.version_no}} · 测深 {{num(selectedDesignPoint.md)}} m</p><p v-if="manualTargetIssue" class="field-help">{{manualTargetIssue}}</p><p v-if="automaticTarget" class="field-help">当前目标：{{automaticTarget.target_name||automaticTarget.name||'设计靶点'}}；距当前测点 {{num(automaticTarget.distance_m)}} m</p><div class="three-fields"><el-form-item label="北坐标"><QuantityInput quantity="north" canonical-unit="m" v-model="form.north" :disabled="!!automaticTarget" :controls="false" /></el-form-item><el-form-item label="东坐标"><QuantityInput quantity="east" canonical-unit="m" v-model="form.east" :disabled="!!automaticTarget" :controls="false" /></el-form-item><el-form-item label="垂深"><QuantityInput quantity="tvd" canonical-unit="m" v-model="form.tvd" :disabled="!!automaticTarget" :controls="false" /></el-form-item></div>
          <el-form-item label="目标容差"><QuantityInput quantity="length" canonical-unit="m" v-model="form.targetTolerance" :min="0.01" :step="0.1" /></el-form-item>
          <p v-if="recognitionTarget?.kind==='CIRCLE'" class="field-help">入靶点为终点切线与靶平面的前向交点；入靶点、轨迹终点与靶点的距离均须小于目标容差。</p><StandardGeometrySettings v-else :model-value="standardOptions" section="target"/><el-checkbox v-model="form.constrainAttitude">约束终端井斜角与方位角</el-checkbox><div v-if="form.constrainAttitude" class="two-fields"><el-form-item label="目标井斜角"><QuantityInput quantity="targetInclination" canonical-unit="deg" v-model="form.targetInclination" :min="0" :max="179.999" /></el-form-item><el-form-item label="目标方位角"><QuantityInput quantity="targetAzimuth" canonical-unit="deg" v-model="form.targetAzimuth" :min="0" :max="359.999" /></el-form-item></div></el-collapse-item><el-collapse-item title="防碰约束" name="neighbors"><el-alert v-if="taskSettings.error.value" :title="taskSettings.error.value" type="error" :closable="false"/><el-form-item label="扫描方法"><el-select v-model="form.scanMethod"><el-option label="三项扫描" value="all"/><el-option label="最近距离扫描" value="closest"/><el-option label="法面扫描" value="normal_plane"/><el-option label="水平面扫描" value="horizontal_plane"/></el-select></el-form-item><StandardGeometrySettings :model-value="standardOptions" section="obstacles"/><el-form-item label="防碰约束"><el-tag type="success">分离系数 + 中心距联合约束</el-tag></el-form-item><div class="two-fields"><el-form-item label="场景 SF 下限"><el-input-number v-model="form.minimumSf" :min="0.01" :step="0.1" /></el-form-item><el-form-item label="场景最小中心距"><QuantityInput quantity="length" canonical-unit="m" v-model="form.centerlineMinDistance" :min="0.1" :step="0.1" /></el-form-item></div><el-button :loading="taskSettings.saving.value" :disabled="!taskSettings.ready.value" @click="saveTaskSettings">保存任务配置</el-button><el-form-item label="参与规划的邻井"><NeighborSelector :well-group-id="wellGroupId" :saving="task.neighborSaving.value" v-model="neighbors" @change="task.loadNeighborDetails" @save="saveNeighbors" @linked="task.loadDetail()" /></el-form-item></el-collapse-item><el-collapse-item title="滑动 / 复合钻进" name="drillingResponse"><DrillingResponseSettings v-model:sliding="form.slidingCurvature" v-model:composite="form.compositeCurvature"/></el-collapse-item><el-collapse-item title="其他工程约束" name="bounds">
          <PlanningRateBounds :values="form" :scene="activeScene" />
          <SegmentConstraints v-model="segmentConstraints" v-model:mode="constraintMode" :trajectory-mode="nativeTrajectoryMode" :count="engineSegmentCount" v-model:min-length="form.minSegmentLength" v-model:max-length="form.maxSegmentLength" v-model:min-dls="form.minDogleg" v-model:max-dls="form.maxDogleg" />
          </el-collapse-item>
        </el-collapse>
          <div v-if="pendingNeighborConfirmation" class="field-help">邻井关系未保存</div><el-button type="primary" :loading="busy" :disabled="processingLoading||processingBlocked||!adjustmentRequired||pendingNeighborConfirmation||!detail||detail.quality_status!=='READY'" style="width:100%;margin-top:12px" @click="solve">生成规划方案</el-button>
        <p v-if="busy && solveStarted" class="field-help" role="status">正在求解，已用 {{ elapsedSeconds }} 秒；最长等待 {{ taskTimeout }} 秒。全部并行时，首个通过校验的算法结果返回后会停止其余算法；若没有可行结果，达到等待上限会终止计算。</p><el-alert v-if="solveError" :title="solveError" type="error" :closable="false" style="margin-top:10px" />
        </el-form>
      </template>
      <template #solutions>
          <el-descriptions :column="1" border class="solution-descriptions">
          <el-descriptions-item label="状态">{{ resultState(displayResult?.status) }}</el-descriptions-item><el-descriptions-item label="收敛状态">{{ displayResult ? (displayResult.solver_converged ? '已收敛' : displayResult.feasible_solution ? '可行但未收敛' : '未得到可行解') : '—' }}</el-descriptions-item><el-descriptions-item label="停止原因">{{ stopReason(displayResult?.stop_reason) }}</el-descriptions-item><el-descriptions-item label="求解器">{{ solverLabel(displayResult?.solver_metadata?.actual_solver || displayResult?.solver || form.solver) }}</el-descriptions-item><el-descriptions-item label="轨迹段组合">{{ trajectoryModeLabel(displayResult?.solver_metadata?.configuration?.trajectory_mode) || '—' }}</el-descriptions-item><el-descriptions-item label="圆弧段计算模型">{{ arcSegmentModelLabel(displayResult?.solver_metadata?.configuration?.arc_segment_model || nativeArcSegmentModel) }}</el-descriptions-item><el-descriptions-item label="轨迹段数">{{ displayResult?.segments?.length || '—' }}</el-descriptions-item><el-descriptions-item label="目标函数">轨迹总长度最小化</el-descriptions-item><el-descriptions-item label="轨迹总长">{{ num(displayResult?.total_length) }} m</el-descriptions-item><el-descriptions-item :label="displayResult?.target_position_audit?.method==='CIRCLE_PLANE_INTERSECTION'?'入靶点误差':'终端误差'">{{ num(displayResult?.target_error) }} m</el-descriptions-item><el-descriptions-item v-if="displayResult?.target_position_audit?.method==='CIRCLE_PLANE_INTERSECTION'" label="终点误差">{{ num(displayResult.target_position_audit.terminal_distance_m) }} m</el-descriptions-item><el-descriptions-item label="最小 SF">{{ num(minimumSf) }}</el-descriptions-item><el-descriptions-item label="最小中心距">{{ num(displayResult?.solver_metadata?.minimum_centerline_distance_m ?? displayResult?.constraint_audit?.minimum_centerline_distance_m) }} m</el-descriptions-item><el-descriptions-item label="本次 K滑动 / K复合">{{num(displayResult?.drilling_response_audit?.sliding_curvature_deg_per_30m)}} / {{num(displayResult?.drilling_response_audit?.composite_curvature_deg_per_30m)}} °/30m</el-descriptions-item><el-descriptions-item label="联合约束">分离系数 + 中心距</el-descriptions-item><el-descriptions-item label="迭代次数">{{ displayResult?.iterations ?? '—' }}</el-descriptions-item><el-descriptions-item label="算法执行耗时">{{ algorithmSeconds == null ? '—' : `${num(algorithmSeconds)} s` }}</el-descriptions-item><el-descriptions-item label="网关总耗时">{{ gatewaySeconds == null ? '—' : `${num(gatewaySeconds)} s` }}</el-descriptions-item><el-descriptions-item label="点击到结果返回">{{ clientSeconds == null ? '—' : `${num(clientSeconds)} s` }}</el-descriptions-item><el-descriptions-item label="约束审计">{{ displayResult ? (displayResult.constraint_violations?.length ? displayResult.constraint_violations.join('；') : displayResult.feasible_solution ? '通过' : '未通过或未完成核验') : '—' }}</el-descriptions-item>
        </el-descriptions>

        <el-divider content-position="left">靶区评价</el-divider>
        <el-table :data="displayResult?.target_evaluations||[]" border empty-text="方案生成后自动计算靶区评价">
          <el-table-column prop="target_name" label="靶区" min-width="150" />
          <el-table-column label="入靶点测深（m）" width="145"><template #default="{row}">{{num(row.entry?.md)}}</template></el-table-column>
          <el-table-column label="入靶点坐标（N/E/TVD，m）" min-width="230"><template #default="{row}">N {{num(row.entry?.north)}} / E {{num(row.entry?.east)}} / TVD {{num(row.entry?.tvd)}}</template></el-table-column>
          <el-table-column label="靶心距（m）" width="120"><template #default="{row}">{{num(row.target_center_distance_m)}}</template></el-table-column>
          <el-table-column label="横向偏差（m）" width="130"><template #default="{row}">{{num(row.target_lateral_offset_m)}}</template></el-table-column>
          <el-table-column label="上下偏差（m）" width="130"><template #default="{row}">{{num(row.target_vertical_offset_m)}}</template></el-table-column>
          <el-table-column label="入靶精度（%）" width="125"><template #default="{row}">{{num(row.circle_accuracy_percent)}}</template></el-table-column>
          <el-table-column label="靶盒中靶概率（%）" width="155"><template #default="{row}">{{row.target_box_probability==null?(row.probability_status==='UNCERTAINTY_UNAVAILABLE'?'缺少轨迹不确定性':'—'):`${(Number(row.target_box_probability)*100).toFixed(2)}%`}}</template></el-table-column>
          <el-table-column label="评价结果" width="115"><template #default="{row}">{{row.status==='ERROR'?'评价失败':row.status==='NO_ENTRY'?'未穿过靶面':row.entered?'已入靶':'未入靶'}}</template></el-table-column>
        </el-table>
        <ReplanningDiagnostics :result="displayResult" />
        <el-collapse class="segment-results"><el-collapse-item v-for="segment in displayResult?.segments||[]" :key="segment.segment" :title="`第 ${segment.segment} 段求解参数`"><el-descriptions :column="1" border size="small"><el-descriptions-item label="段型">{{segmentTypeLabel(segment.type)}}</el-descriptions-item><el-descriptions-item label="段长">{{num(segment.length)}} m</el-descriptions-item><el-descriptions-item label="狗腿度">{{num(segment.dogleg)}} °/30m</el-descriptions-item><el-descriptions-item label="起始工具面角">{{num(segment.start_toolface_deg??segment.toolface)}} °</el-descriptions-item><el-descriptions-item label="滑动 / 复合进尺比例">{{segment.sliding_ratio==null?'—':num(segment.sliding_ratio*100)}}% / {{segment.composite_ratio==null?'—':num(segment.composite_ratio*100)}}%</el-descriptions-item><el-descriptions-item label="滑动 / 复合进尺">{{num(segment.sliding_length_m)}} / {{num(segment.composite_length_m)}} m</el-descriptions-item><el-descriptions-item v-if="segment.drilling_ratio_status==='OUT_OF_RANGE'" label="比例状态">超出响应范围</el-descriptions-item></el-descriptions></el-collapse-item></el-collapse>

      </template>
      <template #collision="viewSettings"><CollisionResults :selection="viewSettings.selection" @scan-select="viewSettings.selectScan($event)" @visibility-change="viewSettings.setHidden($event)" :network="displayResult?.collision_evaluation" :neighbors="neighbors" :trajectories="collisionDesignTrajectories" :hidden="viewSettings.hidden" :grid="viewSettings.grid" :legend="viewSettings.legend" :thresholds="configForm.algorithmDefaults.thresholds" /><el-alert v-if="collisionReviewError" :title="collisionReviewError" type="error" :closable="false"/><el-empty v-if="!displayResult?.collision_evaluation" :description="displayResult?'当前方案未选有效邻井，无防碰扫描结果':'生成方案后显示防碰扫描结果'" /></template>
      <template #table>
        <div class="drilling-toolbar"><el-select v-model="selectedTablePlan" style="width:260px" placeholder="选择求解结果" @change="switchTablePlan"><el-option v-for="item in tablePlanOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select><el-button :disabled="historyResultLoading||!tableDisplayResult?.trajectory?.length" icon="Download" @click="exportTablePlan('csv')">导出 CSV</el-button><el-button :disabled="historyResultLoading||!tableDisplayResult?.trajectory?.length" icon="Download" @click="exportTablePlan('witsml')">导出 WITSML</el-button></div>
        <el-alert v-if="historyResultError&&selectedTablePlan!=='latest'" :title="historyResultError" type="error" :closable="false" />
        <ReplanningDesignTables v-loading="historyResultLoading" :result="tableDisplayResult" :reference="detail?.reference||{}" :target-mds="task.designTargets.value.map(p=>p.md)" />
      </template>
      <template #context>
        <el-descriptions :column="1" border><el-descriptions-item label="工程路径">{{ boreLabel || '—' }}</el-descriptions-item><el-descriptions-item :label="task.referenceKind.value==='DESIGN'?'设计版本':'实钻版本'">{{ currentVersionLabel }}</el-descriptions-item><el-descriptions-item label="最新测深">{{ num(lastSurvey?.md) }} m</el-descriptions-item><el-descriptions-item label="数据时间">{{ lastSurvey?.recorded_at || lastSurvey?.survey_time || '—' }}</el-descriptions-item></el-descriptions>
        <el-tag :type="lastSurvey ? 'success' : 'info'" class="source-tag">{{ lastSurvey ? (task.referenceKind.value==='DESIGN'?'已加载设计轨迹版本':'已加载实钻测斜版本') : '尚未加载测斜版本' }}</el-tag>
      </template>
      <template #original><div class="workspace-scroll original-table"><div class="table-caption">原始轨道设计表{{ design?.version_no ? ` · v${design.version_no}` : '' }}</div><el-table :data="originalRows" max-height="500" empty-text="暂无原始轨道设计表"><el-table-column prop="sequence" label="序号" width="64"/><QuantityColumn prop="md" label="测深（m）" min-width="100"/><QuantityColumn prop="north" label="北坐标（m）" min-width="110"/><QuantityColumn prop="east" label="东坐标（m）" min-width="110"/><QuantityColumn prop="tvd" label="垂深（m）" min-width="100"/><QuantityColumn prop="inclination" label="井斜角（°）" min-width="95"/><QuantityColumn prop="azimuth" label="方位角（°）" min-width="95"/><QuantityColumn prop="dogleg" label="狗腿度（°/30m）" min-width="135"/><el-table-column prop="remark" label="备注" min-width="180"/></el-table><el-pagination v-if="originalTableRows.length>50" v-model:current-page="originalPage" v-model:page-size="originalPageSize" :total="originalTableRows.length" :page-sizes="[50,100,200]" layout="total, sizes, prev, pager, next, jumper" @size-change="originalPage=1" /></div></template>
    </EngineeringWorkspace>
    <TaskHistoryDialog :state="task.historyState" title="再规划任务历史" :well-label="bore?label(bore):''" @view="viewHistory"/>
    <ResizableDialog v-model="historyResultOpen" title="再规划结果" destroy-on-close width="min(1200px, calc(100vw - 24px))" class="drilling-dialog"><div v-loading="historyResultLoading" class="history-result"><el-alert v-if="historyResultError" :title="historyResultError" type="error" :closable="false"/><template v-if="historyResult"><el-descriptions :column="3" border><el-descriptions-item label="任务">{{ historyResultMeta?.title || '轨迹再规划' }}</el-descriptions-item><el-descriptions-item label="状态">{{ resultState(historyResult.status) }}</el-descriptions-item><el-descriptions-item label="算法">{{ solverLabel(historyResult.selected_solver || historyResult.solver) }}</el-descriptions-item><el-descriptions-item label="收敛">{{ historyResult.solver_converged ? '已收敛' : historyResult.feasible_solution ? '可行但未收敛' : '未得到可行解' }}</el-descriptions-item><el-descriptions-item label="轨迹总长">{{ num(historyResult.total_length) }} m</el-descriptions-item><el-descriptions-item :label="historyResult.target_position_audit?.method==='CIRCLE_PLANE_INTERSECTION'?'入靶点误差':'终点误差'">{{ num(historyResult.target_error) }} m</el-descriptions-item><el-descriptions-item v-if="historyResult.target_position_audit?.method==='CIRCLE_PLANE_INTERSECTION'" label="终点误差">{{ num(historyResult.target_position_audit.terminal_distance_m) }} m</el-descriptions-item><el-descriptions-item label="最小 SF">{{ num(historyResult.solver_metadata?.minimum_sf ?? historyResult.minimum_sf) }}</el-descriptions-item><el-descriptions-item label="最小中心距">{{ num(historyResult.solver_metadata?.minimum_centerline_distance_m ?? historyResult.constraint_audit?.minimum_centerline_distance_m) }} m</el-descriptions-item><el-descriptions-item label="迭代次数">{{ historyResult.iterations ?? '—' }}</el-descriptions-item><el-descriptions-item label="停止原因">{{ stopReason(historyResult.stop_reason) }}</el-descriptions-item><el-descriptions-item label="算法耗时">{{ num(historyResult.timing?.execution_total_seconds ?? historyResult.elapsed_seconds) }} s</el-descriptions-item><el-descriptions-item label="网关总耗时">{{ num(historyResult.timing?.gateway_total_seconds) }} s</el-descriptions-item><el-descriptions-item label="约束审计">{{ historyResult.constraint_violations?.length ? historyResult.constraint_violations.join('；') : historyResult.feasible_solution ? '通过' : '未通过或未完成核验' }}</el-descriptions-item></el-descriptions><ReplanningDiagnostics :result="historyResult" /><el-divider content-position="left">靶区评价</el-divider><el-table :data="historyResult.target_evaluations||[]" border empty-text="该方案未保存靶区评价"><el-table-column prop="target_name" label="靶区" min-width="150"/><el-table-column label="入靶点测深（m）" width="145"><template #default="{row}">{{num(row.entry?.md)}}</template></el-table-column><el-table-column label="入靶点坐标（N/E/TVD，m）" min-width="230"><template #default="{row}">N {{num(row.entry?.north)}} / E {{num(row.entry?.east)}} / TVD {{num(row.entry?.tvd)}}</template></el-table-column><el-table-column label="靶心距（m）" width="120"><template #default="{row}">{{num(row.target_center_distance_m)}}</template></el-table-column><el-table-column label="横向偏差（m）" width="130"><template #default="{row}">{{num(row.target_lateral_offset_m)}}</template></el-table-column><el-table-column label="上下偏差（m）" width="130"><template #default="{row}">{{num(row.target_vertical_offset_m)}}</template></el-table-column><el-table-column label="入靶精度（%）" width="125"><template #default="{row}">{{num(row.circle_accuracy_percent)}}</template></el-table-column><el-table-column label="靶盒中靶概率（%）" width="155"><template #default="{row}">{{row.target_box_probability==null?(row.probability_status==='UNCERTAINTY_UNAVAILABLE'?'缺少轨迹不确定性':'—'):`${(Number(row.target_box_probability)*100).toFixed(2)}%`}}</template></el-table-column><el-table-column label="评价结果" width="115"><template #default="{row}">{{row.status==='ERROR'?'评价失败':row.status==='NO_ENTRY'?'未穿过靶面':row.entered?'已入靶':'未入靶'}}</template></el-table-column></el-table><el-divider content-position="left">防碰设计记录</el-divider><template v-if="historyResult.collision_evaluation"><el-descriptions :column="3" border><el-descriptions-item label="评价状态">{{ riskLabels[historyResult.collision_evaluation.operational_risk_level] || label(historyResult.collision_evaluation.status) }}</el-descriptions-item><el-descriptions-item label="邻井数量">{{ historyResult.collision_evaluation.neighbor_count ?? historyResult.collision_evaluation.pairs?.length ?? historyResult.collision_evaluation.results?.length ?? 0 }}</el-descriptions-item><el-descriptions-item label="最小 SF">{{ num(historyResult.collision_evaluation.minimum_sf) }}</el-descriptions-item><el-descriptions-item label="最小中心距">{{ num(historyResult.collision_evaluation.min_distance ?? historyResult.collision_evaluation.minimum_distance) }} m</el-descriptions-item></el-descriptions><el-table :data="historyResult.collision_evaluation.pairs||historyResult.collision_evaluation.results||[]" border size="small" max-height="260"><el-table-column prop="neighbor_well_id" label="邻井" width="90"/><el-table-column prop="operating_risk_level" label="风险" width="90"><template #default="{row}">{{riskLabels[row.operating_risk_level]||label(row.operating_risk_level)}}</template></el-table-column><QuantityColumn prop="min_distance" label="最小中心距（m）"/><el-table-column prop="sf" label="分离系数"/><QuantityColumn prop="reference_md" label="本井测深（m）"/><QuantityColumn prop="neighbor_md" label="邻井测深（m）"/></el-table></template><el-empty v-else description="该历史方案未形成防碰设计结果" :image-size="48"/><el-divider content-position="left">分段参数</el-divider><el-table v-if="historyResult.segments?.length" :data="historyResult.segments" border size="small"><el-table-column prop="segment" label="段号" width="80"/><el-table-column prop="type" label="段型"/><el-table-column prop="length" label="段长（m）"><template #default="{row}">{{ num(row.length ?? row.segment_length) }}</template></el-table-column><QuantityColumn prop="dogleg" label="狗腿度（°/30m）"/><QuantityColumn prop="start_md" label="起始测深（m）"/><QuantityColumn prop="end_md" label="终止测深（m）"/></el-table><el-empty v-else description="暂无分段结果" :image-size="48"/><el-divider content-position="left">轨道设计表</el-divider><ReplanningDesignTables :result="historyResult" :reference="historyResultReference" /></template></div><template #footer><el-button @click="historyResultOpen=false">关闭</el-button><el-button type="primary" :disabled="historyResultLoading||!historyResult?.trajectory?.length" @click="switchHistoryTable">切换轨道表</el-button></template></ResizableDialog>
    <OriginalDesignPointDialog ref="designPointPicker" :design="manualDesign" :progress-md="manualProgressMd" @select="selectDesignPoint"/>
  </DrillingPageFrame>
</template>
<script setup>
import {trajectoryIdentity} from '@/utils/wellboreHierarchy'
import {liveRequestMessage as readRequestMessage} from '@/utils/liveDrillingSelection'
import {computed,reactive,ref,shallowRef,watch,onBeforeUnmount,onMounted,nextTick} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import request from '@/utils/request'
import {ElMessage,ElMessageBox} from 'element-plus'
import {assessTrajectoryPlan,solveTrajectoryPlan,exportSurvey,exportDrillingReport} from '@/api/drilling'
import {evaluateTargetHit} from '@/api/engineeringLibrary'
import TaskHistoryDialog from '../../layout/TaskHistoryDialog.vue'
import {requireHistoryScope} from '@/utils/taskHistory'
import {taskHistoryDetail,trajectoryVersion} from '@/api/drillingRegistry'
import DrillingPageFrame from '../../layout/DrillingPageFrame.vue'
import EngineeringWorkspace from '../../layout/EngineeringWorkspace.vue'
import StandardGeometrySettings from '../../layout/StandardGeometrySettings.vue'
import DrillingResponseSettings from '@/views/drilling/layout/DrillingResponseSettings.vue'
import SegmentConstraints from '../../layout/SegmentConstraints.vue'
import ReplanningDesignTables from './ReplanningDesignTables.vue'
import ReplanningDiagnostics from './ReplanningDiagnostics.vue'
import {planningStopReason as stopReason,planningResultState as resultState,canPublishPlanningResult} from '@/utils/replanningDiagnostics'
import {segmentBoundsPayload} from '@/utils/segmentConstraints'
import NeighborSelector from '../../layout/NeighborSelector.vue'
import PlanningRateBounds from '../../layout/PlanningRateBounds.vue'
import CollisionResults from '../../layout/CollisionResults.vue'
import {useTaskSettings} from '../../composables/useTaskSettings'
import {useTrajectoryTask} from '../../composables/useTrajectoryTask'
import {setNeighborIncluded} from '@/utils/neighborSelection'
import {surfacePlanningDefaults} from '@/utils/surfacePlanning'
import {segmentRows} from '@/utils/segmentConstraints'
import {normalizeScene,planningScenes,sceneProfiles,changeRateBoundsIssue,recognizePlanningScene,planningTargetRegion,standardObstacleScene,neighborObstacleDomains} from '@/utils/replanningScenarios'
import {upcomingDesignPoint} from '@/utils/designPointSelection'
import {designProgress,nearestUpcomingTarget} from '@/utils/replanningTarget'
import OriginalDesignPointDialog from './OriginalDesignPointDialog.vue'
import {matchesWorkspaceContext,restoreReachableTarget,wellPlanningTarget} from '@/utils/workspaceDraft'
import {registry,engineCatalog} from '@/api/drillingRegistry'
import {downloadBlob} from '@/api/drillingRegistry'
import {reviewSavedPlanCollision} from '@/api/drilling'
import ResizableDialog from '@/components/ResizableDialog.vue'
import {trajectoryColors,riskLabels} from '@/utils/trajectoryColors'
import {versionTableRows} from '@/utils/appendixTables'
import {replanningDesignTables} from '@/utils/replanningTables'
const route=useRoute(),router=useRouter(),task=useTrajectoryTask('replanning'),{wellGroupId,currentWellGroupName,configForm,bores,boreId,bore,versions,versionId,detail,design,neighbors,selectedNeighbors,baseTrajectories,title,result,busy,save,rename,showHistory,historyOpen,history,label,saveNeighbors}=task
const processingState=shallowRef(null),processingLoading=ref(false)
const activeAlarmId=computed(()=>route.query.alarmId&&Number(route.query.wellboreId)===Number(boreId.value)?Number(route.query.alarmId):null)
const processingBlocked=computed(()=>processingState.value?.can_generate===false)
const triggerSceneAudit=computed(()=>{const state=processingState.value;return state?.scene_audit?.scene&&(activeAlarmId.value||Number(state.trigger_survey_version_id)===Number(versionId.value))?state.scene_audit:null})
let processingSerial=0,loadedProcessingResult=''
async function loadProcessing(){
 const field=wellGroupId.value,bore=boreId.value,serial=++processingSerial
 if(!field||!bore){processingState.value=null;processingLoading.value=false;return}
 processingLoading.value=true
 try{
  const state=await request({url:'/api/drilling/centers/alerts/processing',params:{wellGroupId:field,wellboreId:bore,alarmId:activeAlarmId.value||undefined},silentError:true})
  if(serial!==processingSerial||field!==wellGroupId.value||bore!==boreId.value)return
  processingState.value=state
  if(state.processing_state==='DONE'&&activeAlarmId.value&&detail.value&&!task.inputsLoading.value){
   const key=state.processing_record_key||`NO_RESULT:${activeAlarmId.value}`
   if(loadedProcessingResult!==key){
    if(state.processing_record_key){
     const stored=await taskHistoryDetail(field,state.processing_record_key,bore)
     if(serial!==processingSerial||field!==wellGroupId.value||bore!==boreId.value)return
     requireHistoryScope(stored.summary,field,bore,'REPLANNING')
     const record=stored.record||{};result.value={...parseHistoryValue(record.result_json||record.result_summary_json),plan_id:record.plan_id}
     selectedTablePlan.value=state.processing_record_key;tableDisplayResult.value=result.value
    }else if(state.processing_result)result.value=state.processing_result
    loadedProcessingResult=key
   }
   await nextTick();if(workspace.value)workspace.value.leftTab='solutions'
  }
 }catch(e){if(serial===processingSerial){processingState.value=null;solveError.value=e.message||'无法读取再规划处理状态'}}
 finally{if(serial===processingSerial)processingLoading.value=false}
}
watch(()=>[wellGroupId.value,boreId.value,route.query.alarmId],()=>{processingState.value=null;loadedProcessingResult='';loadProcessing()})
watch(()=>[detail.value?.survey_version_id,task.inputsLoading.value],()=>{if(detail.value&&!task.inputsLoading.value)loadProcessing()})
function processingUpdated(event){if(Number(event.detail?.wellGroupId)===Number(wellGroupId.value)&&event.detail?.resultsChanged)loadProcessing()}
onMounted(()=>{loadProcessing();window.addEventListener('drilling-automation-updated',processingUpdated)})
onBeforeUnmount(()=>{processingSerial++;window.removeEventListener('drilling-automation-updated',processingUpdated)})
const standardOptions=reactive({target_position_method:'COORDINATE_CLOSURE',target_plane_inclination_deg:0,target_plane_azimuth_deg:0,target_deviation_limits_m:[.5,.5,.001],collision_scene_method:'PREDICTED_INTERVAL_RISK',obstacle_cylinders:[]})
const sceneMode=ref('AUTO'),sceneDrafts=reactive({})
const planningDefaultsRevision=75
let appliedScene=null,appliedContext=null,applyingScene=false,restoringTaskSettings=false
const workspace=ref(),inputSections=ref(['wellInfo','well','scene','solver','target','neighbors','drillingResponse','bounds']),constraintMode=ref('GLOBAL'),segmentConstraints=ref([]),catalog=ref({algorithms:['SLSQP','trust-constr','COBYLA','COBYQA','SLSQP_ECI','SLSQP_D2ECI'],trajectory_modes:['arc','arc-straight','straight-arc'],segment_counts:[1,2,3,4,5]}),nativeTrajectoryMode=ref('arc-straight'),nativeArcSegmentModel=ref('minimum_curvature'),nativeSegmentCount=ref(3),form=reactive({solver:'ALL',north:0,east:0,tvd:0,targetTolerance:.5,minSegmentLength:3,maxSegmentLength:30,minDogleg:0,maxDogleg:6,slidingCurvature:10,compositeCurvature:1,minInclinationRate:null,maxInclinationRate:null,minAzimuthRate:null,maxAzimuthRate:null,scanMethod:'all',minimumSf:1.5,centerlineMinDistance:5,maxIterations:500,constrainAttitude:false,targetInclination:1,targetAzimuth:0,wellType:'DIRECTIONAL',startFrom:'LAST_SURVEY',rkbElevation:null,depthDatum:'',mdDatum:'',northReference:'GRID_NORTH',gridConvergence:null})
// Geometry and segment count are native engine capabilities, not business
// Geometry modes and segment counts come from the supplied native engine.
const trajectoryModes=computed(()=>catalog.value.trajectory_modes||['arc','arc-straight','straight-arc']),arcSegmentModels=computed(()=>catalog.value.arc_segment_models||['minimum_curvature','constant_toolface']),segmentCounts=computed(()=>catalog.value.segment_counts||[1,2,3,4,5]),engineSegmentCount=computed(()=>Number(nativeSegmentCount.value||3)),solverOptions=computed(()=>['ALL',...(catalog.value.algorithms||['SLSQP','trust-constr','COBYLA','COBYQA','SLSQP_ECI','SLSQP_D2ECI'])].filter((s,i,a)=>a.indexOf(s)===i))
const segmentTypeLabel=value=>({arc:'圆弧',straight:'直线',ARC:'圆弧',STRAIGHT:'直线'}[value]||value||'—')
const solverLabels={ALL:'全部并行',SLSQP:'SLSQP','trust-constr':'trust-constr',COBYLA:'COBYLA',COBYQA:'COBYQA',SLSQP_ECI:'SLSQP-ECI',SLSQP_D2ECI:'SLSQP-D2ECI'}
const solverLabel=value=>solverLabels[value]||value||'—'
const trajectoryModeLabel=mode=>({arc:'圆弧','arc-straight':'圆弧—直线','straight-arc':'直线—圆弧'}[mode]||mode)
const arcSegmentModelLabel=model=>({minimum_curvature:'最小曲率法',constant_toolface:'恒工具面恒曲率空间曲线'}[model]||model)
const segmentSequence=(count)=>{
  const n=Number(count||1)
  if(nativeTrajectoryMode.value==='arc') return Array.from({length:n},()=> '圆弧').join('—')
  const first=nativeTrajectoryMode.value==='straight-arc'?'直线':'圆弧'
  const other=first==='直线'?'圆弧':'直线'
  return Array.from({length:n},(_,index)=>index%2===0?first:other).join('—')
}
const realtimeAlert=computed(()=>String(route.query.alert||'')==='collision'),realtimeAlertDescription=computed(()=>`预测钻头测深 ${route.query.predictedMd||'—'} m，风险邻井 ${route.query.neighborId||'—'}。请确认终点和分段约束后生成方案。`),lastSurvey=computed(()=>detail.value?.stations?.at(-1)),planningStart=computed(()=>{if(task.referenceKind.value==='DESIGN'){const first=detail.value?.stations?.[0];return first?{...first,inclination:0}:null;}if(form.startFrom!=='SURFACE')return lastSurvey.value;const first=detail.value?.stations?.[0]||{};const ref=detail.value?.reference||{};return {md:0,inclination:0,azimuth:first.azimuth||0,north:ref.wellhead_north??ref.origin_north??first.north??0,east:ref.wellhead_east??ref.origin_east??first.east??0,tvd:ref.wellhead_tvd??ref.origin_tvd??first.tvd??0}}),currentVersion=computed(()=>versions.value.find(v=>Number(v.survey_version_id)===Number(versionId.value))),boreLabel=computed(()=>bore.value?label(bore.value):''),datum=computed(()=>detail.value?.reference?.depth_datum||'—'),currentVersionLabel=computed(()=>currentVersion.value?`v${currentVersion.value.version_no} · 测深 ${num(currentVersion.value.max_md)} m`:'—')
const targetMode=ref('AUTO')
const designPointPicker=ref(),selectedDesignPoint=ref(null),latestActual=shallowRef(null)
const activeActualVersion=computed(()=>bore.value?.actual_version_id||versions.value.find(row=>Number(row.is_active)&&row.trajectory_kind!=='DESIGN')?.survey_version_id)
watch(()=>[wellGroupId.value,activeActualVersion.value,detail.value?.survey_version_id],async ([field,current,selected],_,onCleanup)=>{
 latestActual.value=null
 if(!field||!current||!selected||Number(current)===Number(selected))return
 let canceled=false
 onCleanup(()=>{canceled=true})
 try{
  const row=await trajectoryVersion(field,current,selected,{silentError:true,alignStations:true})
  if(!canceled)latestActual.value=row
 }catch{/* The picker stays disabled until progress can be read. */}
},{immediate:true})
const manualDesign=computed(()=>design.value?{...design.value,stations:design.value.aligned_stations||design.value.stations}:null)
const manualProgressMd=computed(()=>{
 const stations=manualDesign.value?.stations||[]
 if(!stations.length||!detail.value)return null
 const current=activeActualVersion.value
 if(!current&&task.referenceKind.value==='DESIGN')return Number(stations[0].md)
 const actual=current&&Number(current)!==Number(detail.value.survey_version_id)?latestActual.value:detail.value
 if(!actual||actual.trajectory_kind==='DESIGN')return null
 return designProgress((actual.aligned_stations||actual.stations)?.at(-1),stations)?.md??null
})
function isCurrentDesignPoint(point){
 return point&&Number(point.survey_version_id)===Number(design.value?.survey_version_id)&&upcomingDesignPoint(manualDesign.value?.stations||[],point.md,manualProgressMd.value)
}
const manualTargetIssue=computed(()=>targetMode.value==='MANUAL'&&selectedDesignPoint.value&&!isCurrentDesignPoint(selectedDesignPoint.value)?'所选设计测点不在当前钻进位置前方，请重新选点':'')
function selectDesignPoint(point){
 const current=isCurrentDesignPoint(point)
 if(!current)return
 point={...current,survey_version_id:point.survey_version_id}

 targetMode.value='MANUAL';selectedDesignPoint.value=point
 for(const key of ['north','east','tvd'])form[key]=point[key]
 if(form.constrainAttitude){form.targetInclination=point.inclination;form.targetAzimuth=point.azimuth}
}
watch(()=>[form.north,form.east,form.tvd],()=>{if(selectedDesignPoint.value&&['north','east','tvd'].some(key=>Number(form[key])!==selectedDesignPoint.value[key]))selectedDesignPoint.value=null})
watch(boreId,()=>{selectedDesignPoint.value=null;targetMode.value='AUTO'})
const automaticTarget=computed(()=>targetMode.value==='AUTO'&&task.designTargetsReady.value&&design.value?.stations?.length?nearestUpcomingTarget(planningStart.value,design.value.stations,task.designTargets.value):null)
const recognitionTarget=computed(()=>selectedDesignPoint.value&&targetMode.value==='MANUAL'?{kind:'POINT',north:form.north,east:form.east,tvd:form.tvd,tolerance:Number(form.targetTolerance)}:planningTargetRegion({...((automaticTarget.value)||{north:form.north,east:form.east,tvd:form.tvd}),tolerance:Number(form.targetTolerance)},task.designTargets.value))
const geometricScene=computed(()=>recognizePlanningScene(planningStart.value,recognitionTarget.value,baseTrajectories.value.filter(t=>t.kind==='NEIGHBOR').map(t=>t.points||[]),form.centerlineMinDistance,realtimeAlert.value))
// Geometry alone cannot certify safety: SF may be unsafe even beyond 5 m.
const trendAssessment=shallowRef(null),trendAssessmentError=ref('')
const surfaceDesign=computed(()=>task.referenceKind.value==='DESIGN'||form.startFrom==='SURFACE')
watch(()=>[boreId.value,task.referenceKind.value],()=>{
 form.startFrom=task.referenceKind.value==='DESIGN'?'SURFACE':'LAST_SURVEY'
},{immediate:true})
const recognizedScene=computed(()=>{
 if(triggerSceneAudit.value)return {...triggerSceneAudit.value,requiresAdjustment:true}
 if(surfaceDesign.value&&standardOptions.collision_scene_method==='SYT_5435_9_3_4'&&planningStart.value)return standardObstacleScene(planningStart.value,{north:form.north,east:form.east,tvd:form.tvd},neighborObstacleDomains(baseTrajectories.value.filter(t=>t.kind==='NEIGHBOR'),form.centerlineMinDistance))
 if(surfaceDesign.value)return {scene:'DEVIATION',requiresAdjustment:true,reason:'从井口按目标与约束重新设计'}
 const audit=trendAssessment.value?.scene_audit
 return audit?{...audit,requiresAdjustment:audit.requires_adjustment}:{scene:'PENDING',requiresAdjustment:false,reason:trendAssessmentError.value||geometricScene.value.reason}
})
let assessmentSerial=0,assessmentTimer,assessmentController
function cancelTrendAssessment(){assessmentSerial++;clearTimeout(assessmentTimer);assessmentController?.abort();trendAssessment.value=null}

const activeScene=computed(()=>sceneMode.value==='AUTO'?recognizedScene.value.scene:sceneMode.value)
const sceneLabel=computed(()=>planningScenes.find(s=>s.value===activeScene.value)?.label||(activeScene.value==='NO_ADJUSTMENT'?'无需再规划':'等待数据'))
const profiles=computed(()=>sceneProfiles(configForm.algorithmDefaults.planning))
const activePlanning=computed(()=>profiles.value[activeScene.value]||configForm.algorithmDefaults.planning)
const adjustmentRequired=computed(()=>task.targetEligible.value&&planningScenes.some(s=>s.value===activeScene.value))
const sceneContext=computed(()=>`${boreId.value||''}:${versionId.value||''}:${design.value?.survey_version_id||''}`)
const pendingNeighborConfirmation=computed(()=>neighbors.value.some(n=>n.selection_dirty))
const referenceSettings=computed(()=>({rkbElevation:form.rkbElevation,depthDatum:form.depthDatum||datum.value,mdDatum:form.mdDatum,northReference:form.northReference||'GRID_NORTH',gridConvergence:form.gridConvergence}))
const collisionReviewError=ref('')
const displayResult=result
const tableDisplayResult=shallowRef(null),selectedTablePlan=ref('latest'),historyResultOpen=ref(false),historyResultLoading=ref(false),historyResultError=ref(''),historyResult=shallowRef(null),historyResultReference=ref({}),historyResultMeta=ref(null),historyResultKey=ref('')
const riskSegments=computed(()=>displayResult.value?.collision_evaluation?.risk_segments||[]),riskLabel=computed(()=>displayResult.value?.collision_evaluation?.operational_risk_level||(displayResult.value?(displayResult.value.feasible_solution?'BLUE':'YELLOW'):'未评价')),minimumSf=computed(()=>displayResult.value?.collision_evaluation?.minimum_sf??displayResult.value?.solver_metadata?.minimum_sf??displayResult.value?.minimum_sf??null)
const originalTrajectories=computed(()=>baseTrajectories.value.filter(t=>t.kind==='DESIGN'||t.kind==='ACTUAL'||t.id!=='planned'))
const planTrajectories=computed(()=>(result.value?.trajectory?.length?[...baseTrajectories.value,{...trajectoryIdentity(task.bore.value),id:'planned',label:result.value.feasible_solution?'再规划方案':'再规划候选轨迹',kind:'PLANNED',targetPoints:task.designTargets.value,points:result.value.trajectory,key_mds:(result.value.segments||[]).flatMap(s=>[s.start_md,s.end_md]),color:trajectoryColors.PLANNED}]:baseTrajectories.value))
const collisionDesignTrajectories=computed(()=>planTrajectories.value.filter(t=>t.kind==='PLANNED'||t.kind==='NEIGHBOR'))
const visibleHistory=computed(()=>history.value.filter(x=>String(x.record_key||'').startsWith('REPLANNING:')&&boreId.value&&Number(x.wellbore_id)===Number(boreId.value)))
const tablePlanOptions=computed(()=>[{value:'latest',label:'最新求解结果'},...visibleHistory.value.map(x=>({value:x.record_key,label:`${x.title||`任务 #${x.record_id}`} · ${resultState(x.status)}`}))])

const originalPage=ref(1),originalPageSize=ref(50)
const originalTableRows=computed(()=>versionTableRows(design.value?.stations||[],design.value?.reference?.design_nodes||[],design.value?.reference||{},{targetMds:task.designTargets.value.map(p=>p.md)}))
const originalRows=computed(()=>originalTableRows.value.slice((originalPage.value-1)*originalPageSize.value,originalPage.value*originalPageSize.value).map((r,i)=>({sequence:(originalPage.value-1)*originalPageSize.value+i+1,remark:r.remark,md:num(r.md),north:num(r.north),east:num(r.east),tvd:num(r.tvd),inclination:num(r.inclination),azimuth:num(r.azimuth),dogleg:num(r.dogleg_deg_per_30m??r.dogleg)})))
watch(design,()=>{originalPage.value=1})

function num(v){return v!==null&&v!==undefined&&v!==''&&Number.isFinite(Number(v))?Number(v).toFixed(2):'—'}
function boundsPayload(){return constraintMode.value==='GLOBAL'?[]:segmentBoundsPayload(nativeTrajectoryMode.value,engineSegmentCount.value,segmentConstraints.value)}
function parseHistoryValue(value){if(typeof value!=='string')return value;try{return JSON.parse(value)}catch{return null}}
async function openHistory(){await showHistory()}
let historyLoadSerial=0
watch(historyResultOpen,open=>{if(!open){historyLoadSerial++;historyResultLoading.value=false}},{flush:'sync'})
async function loadHistoryResult(row,open=true){
  if(!row?.record_key||!wellGroupId.value)return
  const load=++historyLoadSerial,field=wellGroupId.value,bore=task.boreId.value
  const valid=()=>load===historyLoadSerial&&field===wellGroupId.value&&bore===task.boreId.value
  historyResultLoading.value=true;historyResultError.value='';historyResultKey.value=row.record_key;historyResultMeta.value=row;if(!open)tableDisplayResult.value=null
  if(open){historyResult.value=null;historyOpen.value=false;historyResultOpen.value=true}
  try{
    const stored=await taskHistoryDetail(field,row.record_key,bore)
    if(!valid())return
    requireHistoryScope(stored.summary,field,bore,'REPLANNING')
    const record=stored?.record||{},data=parseHistoryValue(record.result_json||record.result_summary_json)
    if(!data||typeof data!=='object')throw Error('此任务没有保存可展示的轨道结果')
    const collisionSnapshot=stored?.collisionDesign?.[0]
    if(!data.collision_evaluation&&collisionSnapshot?.result_json){
      const savedCollision=parseHistoryValue(collisionSnapshot.result_json)
      if(savedCollision?.pairs?.length||savedCollision?.results?.length)data.collision_evaluation=savedCollision
    }
    if(!valid())return
    historyResult.value={...data,plan_id:record.plan_id};if(open){
      historyResultReference.value={}
      try{const source=await trajectoryVersion(field,record.current_survey_version_id);if(valid())historyResultReference.value=source.reference||{}}catch(e){if(valid())historyResultError.value='历史输入轨迹读取失败：'+(e.message||'请稍后重试')}
      if(!valid())return
    }
    if(!open){if((!result.value||!result.value.collision_evaluation?.results?.length)&&Number(record.current_survey_version_id||detail.value?.survey_version_id)===Number(versionId.value))result.value=historyResult.value;tableDisplayResult.value=historyResult.value;selectedTablePlan.value=row.record_key}
    if(open){historyOpen.value=false;historyResultOpen.value=true}
  }catch(e){if(!valid())return;historyResultError.value=e.message||'历史结果读取失败';if(open)historyResultOpen.value=true}
  finally{if(valid())historyResultLoading.value=false}
}
async function viewHistory(row){await loadHistoryResult(row,true)}
function switchHistoryTable(){historyResultOpen.value=false;selectedTablePlan.value=historyResultKey.value;tableDisplayResult.value=historyResult.value;if(workspace.value)workspace.value.view='table'}
async function switchTablePlan(key){if(key==='latest'){historyLoadSerial++;historyResultLoading.value=false;historyResultError.value='';historyResultKey.value='';tableDisplayResult.value=result.value;return}const row=history.value.find(item=>String(item.record_key)===String(key));if(row)await loadHistoryResult(row,false)}
function exportTablePlan(format='csv'){const value=tableDisplayResult.value;if(!value?.trajectory?.length)return;exportSurvey({well_group_id:wellGroupId.value,stations:value.trajectory,format}).then(blob=>downloadBlob(blob,`trajectory-plan-${selectedTablePlan.value}.${format}`)).catch(e=>ElMessage.error(e.message||'导出失败'))}
async function restoreHistory(row){await loadHistoryResult(row,true)}
const solveError=ref(''),solveStarted=ref(0),elapsedSeconds=ref(0),clientSeconds=ref(null)
const taskTimeout=computed(()=>Number(activePlanning.value?.realtimeBudgetSeconds||activePlanning.value?.taskTimeoutSeconds||30))
let solveSerial=0,solveController,elapsedTimer
function abandonSolve(){clientSeconds.value=null;elapsedSeconds.value=0;solveSerial++;solveController?.abort();clearInterval(elapsedTimer);if(solveStarted.value)busy.value=false;solveStarted.value=0;solveError.value=''}
watch(()=>[wellGroupId.value,boreId.value,versionId.value,task.targetEligible.value,form.startFrom],abandonSolve)
watch(()=>[wellGroupId.value,boreId.value,versionId.value],()=>{historyLoadSerial++;selectedTablePlan.value='latest';tableDisplayResult.value=null;historyResultLoading.value=false;historyResultError.value='';historyResultOpen.value=false;historyResult.value=null})
onBeforeUnmount(()=>{abandonSolve();historyLoadSerial++})
function planningPayload(){
    const planning=activePlanning.value||{}
    const obstacles=selectedNeighbors.value.map(n=>({well_id:n.well_id,survey_version_id:n.survey_version_id}))
    const nativeOptions={...(planning.nativeOptions||{}),...deepCopy(standardOptions),trajectory_mode:nativeTrajectoryMode.value,arc_segment_model:nativeArcSegmentModel.value,n_segments:Number(engineSegmentCount.value)}
    const payload={well_group_id:wellGroupId.value,well_id:detail.value.well_id,current_survey_version_id:versionId.value,alarm_id:activeAlarmId.value||undefined,
      start_md:Number(planningStart.value?.md??0),start_north:Number(planningStart.value?.north??0),start_east:Number(planningStart.value?.east??0),start_tvd:Number(planningStart.value?.tvd??0),start_inclination:Number(planningStart.value?.inclination??0),start_azimuth:Number(planningStart.value?.azimuth??0),target_id:automaticTarget.value?.target_id||undefined,target:{kind:'POINT',north:Number(form.north),east:Number(form.east),tvd:Number(form.tvd),tolerance_north:Number(form.targetTolerance),tolerance_east:Number(form.targetTolerance),tolerance_tvd:Number(form.targetTolerance)},
      min_inclination_rate_deg_per_30m:form.minInclinationRate??null,min_azimuth_rate_deg_per_30m:form.minAzimuthRate??null,
      max_inclination_rate_deg_per_30m:form.maxInclinationRate??null,max_azimuth_rate_deg_per_30m:form.maxAzimuthRate??null,solver:form.solver,constraint_mode:constraintMode.value,
      sliding_curvature_deg_per_30m:form.slidingCurvature,composite_curvature_deg_per_30m:form.compositeCurvature,
      max_toolface_change_deg:Number(planning.maxToolfaceChangeDeg??180),minimum_sf:Number(form.minimumSf),target_tolerance_m:Number(form.targetTolerance),
      target_inclination:form.constrainAttitude?form.targetInclination:null,target_azimuth:form.constrainAttitude?form.targetAzimuth:null,
      error_model:{distance_method:form.scanMethod},collision_constraint:'SEPARATION_FACTOR_AND_CENTER_DISTANCE',centerline_min_distance_m:Number(form.centerlineMinDistance),max_iterations:Number(form.maxIterations),segment_bounds:boundsPayload(),
      native_options:{...nativeOptions,target_selection:automaticTarget.value?{policy:'NEAREST_UPCOMING_CONSTRAINED',target_id:automaticTarget.value.target_id,target_name:automaticTarget.value.target_name||automaticTarget.value.name,target_design_md:automaticTarget.value.target_design_md,progress_md:automaticTarget.value.progress_md,distance_m:automaticTarget.value.distance_m}:selectedDesignPoint.value&&targetMode.value==='MANUAL'?{policy:'MANUAL_ORIGINAL_DESIGN_POINT',survey_version_id:selectedDesignPoint.value.survey_version_id,target_design_md:selectedDesignPoint.value.md}:undefined,planning_scene:activeScene.value,scene_selection:sceneMode.value,target_inclination_tolerance_deg:form.constrainAttitude?(planning.targetConstraints?.inclinationToleranceDeg??.5):179.9,target_azimuth_tolerance_deg:form.constrainAttitude?(planning.targetConstraints?.azimuthToleranceDeg??.5):180,well_type:form.wellType,start_from:form.startFrom,reference_settings:{rkb_elevation_m:form.rkbElevation,depth_datum:form.depthDatum,md_datum:form.mdDatum,north_reference:form.northReference,grid_convergence_deg:form.gridConvergence}},obstacle_versions:obstacles}
    if(constraintMode.value==='GLOBAL')Object.assign(payload,{max_dogleg_deg_per_30m:Number(form.maxDogleg),min_dogleg_deg_per_30m:Number(form.minDogleg),min_segment_length:Number(form.minSegmentLength),max_segment_length:Number(form.maxSegmentLength)})
    return payload
}
const assessmentInputKey=computed(()=>JSON.stringify([targetMode.value,selectedDesignPoint.value?.md,manualTargetIssue.value,task.designTargetsReady.value,!!automaticTarget.value,triggerSceneAudit.value,processingLoading.value,surfaceDesign.value,task.targetEligible.value,!!task.historySnapshot.value,wellGroupId.value,versionId.value,detail.value?.quality_status,task.inputsLoading.value,pendingNeighborConfirmation.value,selectedNeighbors.value.map(n=>[n.well_id,n.survey_version_id]),recognitionTarget.value,planningStart.value,geometricScene.value,referenceSettings.value,standardOptions,form.targetTolerance,form.minimumSf,form.centerlineMinDistance,form.scanMethod,configForm.algorithmDefaults.prediction,configForm.algorithmDefaults.planning.deviation,configForm.algorithmDefaults.errorModel,configForm.algorithmDefaults.thresholds]))
watch(assessmentInputKey,()=>{
  cancelTrendAssessment();trendAssessmentError.value=''
  if(triggerSceneAudit.value||processingLoading.value||activeAlarmId.value&&!processingState.value||surfaceDesign.value||task.inputsLoading.value||!task.targetEligible.value||task.historySnapshot.value||!detail.value||!versionId.value||!planningStart.value||pendingNeighborConfirmation.value||manualTargetIssue.value||targetMode.value==='AUTO'&&!automaticTarget.value)return
  const serial=assessmentSerial
  assessmentTimer=setTimeout(async()=>{
    assessmentController=new AbortController()
    try{
      const payload=planningPayload();payload.target={...payload.target,...Object.fromEntries(['north','east','tvd'].map(k=>[k,Number(recognitionTarget.value[k])]))}
      delete payload.native_options.planning_scene
      payload.native_options.scene_selection='AUTO'
      const response=await assessTrajectoryPlan(payload,assessmentController.signal)
      if(serial===assessmentSerial)trendAssessment.value=response
    }catch(e){if(serial===assessmentSerial&&e.code!=='ERR_CANCELED')trendAssessmentError.value=readRequestMessage(e,'预测终点偏离及预测井段防碰评价未完成')}
  },350)
},{deep:true,flush:'post'})
onBeforeUnmount(cancelTrendAssessment)
async function evaluatePlannedTargets(plan,field,bore,request){
  const targets=(task.designTargets.value||[]).filter(target=>{
    const raw=target.geometry?.shape
    const shape=String((raw&&typeof raw==='object'?raw.type:raw)||target.shape||target.target_type||'').toUpperCase()
    return ['CIRCLE','SPHERE','BOX','RECTANGLE'].includes(shape)||/圆|球|盒|矩形|长方体/.test(shape)
  })
  if(!targets.length){plan.target_evaluations=[];return}
  const settled=await Promise.all(targets.map(async target=>{
    try{
      const evaluation=await evaluateTargetHit({well_group_id:field,wellbore_id:bore,target_id:Number(target.target_id),plan_id:plan.plan_id,design_stations:plan.trajectory})
      return {ok:true,row:{...evaluation,target_name:target.target_name}}
    }catch(error){return {ok:false,target_name:target.target_name,message:error.message||'评价失败'}}
  }))
  const rows=settled.filter(item=>item.ok).map(item=>item.row)
  const failures=settled.filter(item=>!item.ok)
  if(request===solveSerial&&field===wellGroupId.value&&Number(bore)===Number(task.boreId.value)){
    plan.target_evaluations=rows
    result.value={...plan,target_evaluations:rows}
    if(failures.length)ElMessage.warning(`${failures.length} 个靶区未完成评价：${failures.map(item=>`${item.target_name}（${item.message}）`).join('；')}`)
  }
}

async function solve(){
  if(busy.value||processingLoading.value||processingBlocked.value)return
  if(manualTargetIssue.value){solveError.value=manualTargetIssue.value;return}
  const rateIssue=changeRateBoundsIssue(form)
  if(rateIssue){solveError.value=rateIssue;return}
  if([form.slidingCurvature,form.compositeCurvature].some(v=>typeof v!=='number'||!Number.isFinite(v)||v<0)){solveError.value='K滑动和K复合必须为非负有限数';return}
  const inputIssue=task.inputIssue()
  if(inputIssue){ElMessage.warning(inputIssue);return}
  if(targetMode.value==='AUTO'&&(!task.designTargetsReady.value||!design.value?.stations?.length)){ElMessage.warning(task.dataError.value||'请等待设计轨迹与靶区加载完成');return}
  if(!adjustmentRequired.value){ElMessage.info(recognizedScene.value.reason);return}
  if(pendingNeighborConfirmation.value){ElMessage.warning('请先保存确认所选邻井关系');return}
  if(!detail.value||!versionId.value){ElMessage.warning('请选择已复核的轨迹版本');return}
  if(targetMode.value==='AUTO'&&task.referenceKind.value!=='DESIGN'&&form.startFrom!=='SURFACE'&&!automaticTarget.value){ElMessage.warning('当前实钻进度前方没有可用的受约束设计靶点');return}
  applyUpcomingTarget()
  if(!form.north&&!form.east&&!form.tvd){ElMessage.warning('请配置轨迹终点');return}
  const request=++solveSerial,field=wellGroupId.value,version=versionId.value,clientStarted=performance.now()
  solveController=new AbortController();busy.value=true;solveError.value='';clientSeconds.value=null;solveStarted.value=Date.now();elapsedSeconds.value=0
  elapsedTimer=setInterval(()=>{elapsedSeconds.value=Math.floor((Date.now()-solveStarted.value)/1000)},1000)
  try{
    const payload=planningPayload()
    const obstacles=payload.obstacle_versions
    const response=await solveTrajectoryPlan(payload,solveController.signal,taskTimeout.value)
    if(request!==solveSerial||field!==wellGroupId.value||version!==versionId.value)return
    if(response.status==='NOT_REQUIRED'){result.value=null;tableDisplayResult.value=null;ElMessage.info(response.message||'当前趋势无需再规划');return}
    result.value=response
    if(response.status!=='FAILED'&&response.trajectory?.length)await evaluatePlannedTargets(response,field,task.boreId.value,request)
    if(request!==solveSerial||field!==wellGroupId.value||version!==versionId.value)return
    if(response.status==='FAILED')solveError.value=response.constraint_violations?.join('；')||'求解未完成，请检查目标及约束'
    tableDisplayResult.value=response
    selectedTablePlan.value='latest'
    clientSeconds.value=(performance.now()-clientStarted)/1000
    // Results already have a durable task record. Save only the small input
    // draft; a second large workspace write must not keep the solve spinner on.
    save({...sceneDraftPayload(),params:{...form,scene_mode:sceneMode.value,constraint_mode:constraintMode.value,engine_trajectory_mode:nativeTrajectoryMode.value,engine_arc_segment_model:nativeArcSegmentModel.value,engine_segment_count:engineSegmentCount.value},segmentConstraints:segmentConstraints.value,inputVersions:[versionId.value,...obstacles.map(x=>x.survey_version_id)]}).catch(()=>ElMessage.warning('规划结果已保存到任务历史，工作区草稿保存失败'))
    const message=result.value.status==='SUCCESS'?'规划方案已收敛':result.value.status==='FEASIBLE_NOT_CONVERGED'?'已得到可行方案，但算法未收敛':'方案未通过约束审计，请复核结果'
    ElMessage[result.value.status==='SUCCESS'?'success':result.value.status==='FEASIBLE_NOT_CONVERGED'?'warning':'error'](message)
  }catch(e){if(request===solveSerial&&e.code!=='ERR_CANCELED')solveError.value=e.message||'规划失败'}finally{if(request===solveSerial){clearInterval(elapsedTimer);solveStarted.value=0;busy.value=false}}
}
const algorithmSeconds=computed(()=>displayResult.value?.timing?.execution_total_seconds??displayResult.value?.elapsed_seconds??null)
const gatewaySeconds=computed(()=>displayResult.value?.timing?.gateway_total_seconds??null)
watch(result,value=>{if(selectedTablePlan.value==='latest')tableDisplayResult.value=value},{immediate:true})
const publishing=ref(false)
function savedPlanId(){if(selectedTablePlan.value!=='latest')return Number(String(selectedTablePlan.value).split(':')[1]);return result.value?.plan_id}
async function saveDraft(){
 if(publishing.value)return;
 const id=savedPlanId();if(!id||!canPublishPlanningResult(tableDisplayResult.value)){ElMessage.warning('请先生成或查看一份可行的计算结果');return}
 try{await ElMessageBox.confirm('确认将此次计算结果作为当前井眼的设计方案，保存为新的设计轨迹版本？','保存设计方案',{confirmButtonText:'确认保存',cancelButtonText:'取消',type:'warning'});publishing.value=true;
 const saved=await registry(wellGroupId.value,`/plans/${id}/publish-design`,'post',{expectedDesignVersionId:design.value?.survey_version_id||null});
 ElMessage.success(`设计方案已保存为 v${saved.version_no}`);await task.loadDetail()
 }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||'设计方案保存失败')}finally{publishing.value=false}
}

async function saveReferenceSettings(value){
 Object.assign(form,{rkbElevation:value.rkbElevation,depthDatum:value.depthDatum,mdDatum:value.mdDatum,northReference:value.northReference,gridConvergence:value.gridConvergence})
 try{await save({...sceneDraftPayload(),params:{...form,scene_mode:sceneMode.value,constraint_mode:constraintMode.value,engine_trajectory_mode:nativeTrajectoryMode.value,engine_arc_segment_model:nativeArcSegmentModel.value,engine_segment_count:engineSegmentCount.value},segmentConstraints:segmentConstraints.value})}catch(e){ElMessage.error(e.message||'参考设置保存失败')}
}
function openConnectionPortal(){router.push({path:'/drilling/basic/realtime-data',query:{tab:'connectors',wellGroupId:wellGroupId.value,returnTo:'replanning'}})}
async function renameDraft(){const id=savedPlanId();if(!id){ElMessage.warning('请先选择已保存的计算结果');return}try{const {value}=await ElMessageBox.prompt('请输入设计方案名称','重命名设计方案',{inputValue:result.value?.design_name||title.value,inputValidator:v=>!!v.trim()&&v.trim().length<=128||'名称为1～128字'});await registry(wellGroupId.value,`/plans/${id}/name`,'put',{name:value.trim()});if(result.value)result.value={...result.value,design_name:value.trim()};title.value=value.trim();await task.loadHistory();ElMessage.success('设计方案名称已修改')}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||'重命名失败')}}
async function exportBundle(format='bundle',sections){
 const report=workspace.value?.view==='table'?tableDisplayResult.value:result.value
 if(!report){ElMessage.warning('请先生成规划方案，再执行导出');return}
 try{
  if(['witsml','csv'].includes(format)){const b=await exportSurvey({well_group_id:wellGroupId.value,stations:report.trajectory||[],format});downloadBlob(b,`trajectory-plan.${format}`)}
  else{
   const tables=replanningDesignTables(report,{reference:detail.value?.reference||{},targetMds:task.designTargets.value.map(point=>point.md)})
   const b=await exportDrillingReport({well_group_id:wellGroupId.value,title:title.value||'轨迹再规划方案',format,payload:{...report,report_scope:'TRAJECTORY_PLANNING_REPORT',planning_profile:tables.profile,planning_details:tables.details,reference:detail.value?.reference||{},report_sections:sections,input_versions:[versionId.value,...selectedNeighbors.value.map(n=>n.survey_version_id)]}})
   const name=(bore.value?.well_name||'井眼').replace(/[\/:*?"<>|]/g,'_')
   downloadBlob(b,`${name}_工程设计_再规划.${format==='bundle'?'zip':format}`);ElMessage.success('报告已生成并开始下载')
  }
 }catch(e){ElMessage.error(e.message||'导出失败')}
}

const sceneFields=['solver','north','east','tvd','targetTolerance','minSegmentLength','maxSegmentLength','minDogleg','maxDogleg','slidingCurvature','compositeCurvature','minInclinationRate','maxInclinationRate','minAzimuthRate','maxAzimuthRate','scanMethod','minimumSf','centerlineMinDistance','maxIterations','constrainAttitude','targetInclination','targetAzimuth']
const deepCopy=value=>JSON.parse(JSON.stringify(value))
const rateFields=['minInclinationRate','maxInclinationRate','minAzimuthRate','maxAzimuthRate']
const rateDefaults=p=>Object.fromEntries(rateFields.map(key=>[key,p[`${key}DegPer30m`]??null]))
function captureScene(){return {standardOptions:deepCopy(standardOptions),form:Object.fromEntries(sceneFields.map(k=>[k,form[k]])),constraintMode:constraintMode.value,segmentConstraints:deepCopy(segmentConstraints.value),mode:nativeTrajectoryMode.value,arc:nativeArcSegmentModel.value,count:nativeSegmentCount.value}}
function sceneDraftPayload(){return {sceneContext:sceneContext.value,designSurveyVersionId:design.value?.survey_version_id||null,targetSelection:{mode:targetMode.value,designPoint:selectedDesignPoint.value},planningDefaultsRevision,sceneDrafts:{...deepCopy(sceneDrafts),...(adjustmentRequired.value?{[activeScene.value]:captureScene()}:{})}}}
function planningStartForDraft(source={}){
 const stations=detail.value?.stations||[],reference=detail.value?.reference||{}
 if(task.referenceKind.value==='DESIGN')return stations[0]?{...stations[0],inclination:0}:null
 const startFrom=source.startFrom||source.start_from||source.form?.startFrom||task.workspaceDraft.value?.params?.startFrom||form.startFrom
 if(startFrom!=='SURFACE')return stations.at(-1)||null
 const first=stations[0]||{}
 return {north:reference.wellhead_north??reference.origin_north??first.north,east:reference.wellhead_east??reference.origin_east??first.east,tvd:reference.wellhead_tvd??reference.origin_tvd??first.tvd}
}
function planningPathBudget(bounds,source,profile){
 const mode=source.constraintMode||source.constraint_mode||profile.constraintMode||'GLOBAL'
 if(mode==='PER_SEGMENT'&&Array.isArray(bounds)&&bounds.length){
  const total=bounds.reduce((sum,row)=>sum+Math.max(0,Number(row.maxLength??row.max_length)||0),0)
  if(total>0)return total
 }
 const maxLength=Number(source.maxSegmentLength??source.max_segment_length??source.form?.maxSegmentLength??profile.maxSegmentLength??form.maxSegmentLength)
 const count=Number(source.count??source.engine_segment_count??profile.nativeOptions?.n_segments??nativeSegmentCount.value??3)
 return maxLength*count
}
function repairDraftTarget(values,bounds,source,scene){
 if(targetMode.value==='MANUAL')return {value:{...values},corrected:false,distance:null}
 const profile=profiles.value[scene]||activePlanning.value||{}
 const endpoint=automaticTarget.value||{}
 const target=wellPlanningTarget(endpoint,profile.target||{})
 const fallback={north:target.north??endpoint.north,east:target.east??endpoint.east,tvd:target.tvd??endpoint.tvd,targetInclination:target.inclination??endpoint.inclination,targetAzimuth:target.azimuth??endpoint.azimuth}
 const start=planningStartForDraft(source),budget=planningPathBudget(bounds,source,profile)
 const hasPoint=point=>['north','east','tvd'].every(axis=>point?.[axis]!==null&&point?.[axis]!==undefined&&Number.isFinite(Number(point[axis])))
 if(!hasPoint(start)||!hasPoint(fallback)||!Number.isFinite(budget)||budget<=0)return {value:{...values},corrected:false,distance:null}
 if(automaticTarget.value)return {value:{...values,...fallback},corrected:['north','east','tvd','targetInclination','targetAzimuth'].some(k=>values[k]!==fallback[k]),distance:automaticTarget.value.distance_m}
 return restoreReachableTarget(values,start,budget,fallback)
}
// A scenario may propose available neighbors. Persisted manual relationships
// are shared by both tasks and always take precedence over scene defaults.
function applyNeighborPreset(){
  if(task.neighborSaving.value||activePlanning.value?.neighborMode!=='ALL_ASSOCIATED')return
  let changed=false
  for(const row of neighbors.value){
    if(row.usable&&!row.included&&!row.selection_dirty&&row.relationship_source==='AVAILABLE'){
      setNeighborIncluded(row,true);changed=true
    }
  }
  if(changed)task.loadNeighborDetails()
}
function applyScene(){
  const p=activePlanning.value;if(!p)return
  const manualTarget=targetMode.value==='MANUAL'?Object.fromEntries(['north','east','tvd','targetInclination','targetAzimuth'].map(key=>[key,form[key]])):null
  applyingScene=true
  const initializeOptions=appliedContext!==sceneContext.value||!appliedScene
  if(appliedContext!==sceneContext.value){for(const k of Object.keys(sceneDrafts))delete sceneDrafts[k];appliedScene=null;appliedContext=sceneContext.value}
  if(!adjustmentRequired.value){applyingScene=false;return}
  if(appliedScene&&appliedScene!==activeScene.value)sceneDrafts[appliedScene]=captureScene()
  appliedScene=activeScene.value
  const saved=sceneDrafts[appliedScene]
  Object.assign(form,rateDefaults(p))
  if(saved){form.slidingCurvature=p.slidingCurvatureDegPer30m??10;form.compositeCurvature=p.compositeCurvatureDegPer30m??1;if(initializeOptions)Object.assign(standardOptions,deepCopy(saved.standardOptions||standardOptions));Object.assign(form,deepCopy(saved.form));constraintMode.value=saved.constraintMode;segmentConstraints.value=deepCopy(saved.segmentConstraints);nativeTrajectoryMode.value=saved.mode;nativeArcSegmentModel.value=saved.arc;nativeSegmentCount.value=saved.count}
  else{
    if(initializeOptions)for(const key of Object.keys(standardOptions))if(p.nativeOptions?.[key]!==undefined)standardOptions[key]=deepCopy(p.nativeOptions[key])
    const target=wellPlanningTarget(automaticTarget.value,p.target||{})
    Object.assign(form,{solver:p.solver||'ALL',minSegmentLength:p.minSegmentLength??3,maxSegmentLength:p.maxSegmentLength??30,minDogleg:p.minDoglegDegPer30m??0,maxDogleg:p.maxDoglegDegPer30m??6,slidingCurvature:p.slidingCurvatureDegPer30m??10,compositeCurvature:p.compositeCurvatureDegPer30m??1,constrainAttitude:p.targetConstraints?.constrainAttitude??false,scanMethod:configForm.algorithmDefaults.errorModel.distanceMethod||'all',minimumSf:p.minimumSf??1.5,centerlineMinDistance:p.nativeOptions?.centerline_min_distance_m??5,targetTolerance:p.targetToleranceM??.5,maxIterations:p.maxIterations??500,north:target.north??0,east:target.east??0,tvd:target.tvd??0,targetInclination:target.inclination??1,targetAzimuth:target.azimuth??0})
    constraintMode.value=p.constraintMode||'GLOBAL';nativeTrajectoryMode.value=p.nativeOptions?.trajectory_mode||'arc-straight';nativeArcSegmentModel.value=p.nativeOptions?.arc_segment_model||'minimum_curvature';nativeSegmentCount.value=Number(p.nativeOptions?.n_segments||3);segmentConstraints.value=deepCopy(p.segmentBounds||[])
  }
  if(!saved)applySurfaceDefaults()
  restoreTaskSettings()
  if(manualTarget)Object.assign(form,manualTarget)
  applyingScene=false
}
const persistentFormFields=sceneFields.filter(key=>!['north','east','tvd','targetInclination','targetAzimuth'].includes(key))
const settingsScene=ref('DEVIATION')
watch([wellGroupId,boreId],()=>{settingsScene.value='DEVIATION'},{flush:'sync'})
watch(activeScene,scene=>{if(planningScenes.some(s=>s.value===scene))settingsScene.value=scene},{immediate:true,flush:'sync'})
const taskSettings=useTaskSettings('replanning',{wellGroupId,boreId,scene:settingsScene,defaults:computed(()=>{
 const p=profiles.value[settingsScene.value]||activePlanning.value
 return {form:{solver:p.solver||'ALL',scanMethod:configForm.algorithmDefaults.errorModel.distanceMethod||'all',minimumSf:p.minimumSf??1.5,centerlineMinDistance:p.nativeOptions?.centerline_min_distance_m??5,targetTolerance:p.targetToleranceM??.5,minSegmentLength:p.minSegmentLength??3,maxSegmentLength:p.maxSegmentLength??30,minDogleg:p.minDoglegDegPer30m??0,maxDogleg:p.maxDoglegDegPer30m??6,slidingCurvature:p.slidingCurvatureDegPer30m??10,compositeCurvature:p.compositeCurvatureDegPer30m??1,...rateDefaults(p),maxIterations:p.maxIterations??500,constrainAttitude:p.targetConstraints?.constrainAttitude??false}}
})})
function restoreTaskSettings(){
 if(!taskSettings.ready.value)return
 restoringTaskSettings=true
 Object.assign(form,taskSettings.settings.value.form)
 const saved=taskSettings.settings.value
 if(saved.constraintMode)constraintMode.value=saved.constraintMode
 if(saved.segmentConstraints)segmentConstraints.value=deepCopy(saved.segmentConstraints)
 if(saved.mode)nativeTrajectoryMode.value=saved.mode
 if(saved.arc)nativeArcSegmentModel.value=saved.arc
 if(saved.count)nativeSegmentCount.value=saved.count
 if(saved.standardOptions)Object.assign(standardOptions,deepCopy(saved.standardOptions))
 restoringTaskSettings=false
}
watch(taskSettings.ready,ready=>{if(ready)restoreTaskSettings()},{flush:'sync'})
function captureTaskSettings(){return {form:Object.fromEntries(persistentFormFields.map(key=>[key,form[key]])),constraintMode:constraintMode.value,segmentConstraints:deepCopy(segmentConstraints.value),mode:nativeTrajectoryMode.value,arc:nativeArcSegmentModel.value,count:nativeSegmentCount.value,standardOptions:deepCopy(standardOptions)}}
watch(()=>JSON.stringify(captureTaskSettings()),()=>{
 if(taskSettings.ready.value&&!applyingScene&&!restoringTaskSettings&&!changeRateBoundsIssue(form))taskSettings.settings.value=captureTaskSettings()
},{flush:'sync'})
async function saveTaskSettings(){const issue=changeRateBoundsIssue(form);if(issue){ElMessage.warning(issue);return}try{taskSettings.settings.value=captureTaskSettings();await taskSettings.save();ElMessage.success('任务配置已保存')}catch(e){ElMessage.error(e.message)}}
watch([activeScene,profiles,sceneContext],applyScene,{immediate:true,flush:'sync'})

watch([neighbors,()=>activePlanning.value?.neighborMode],applyNeighborPreset)
function applySurfaceDefaults(){
 if(taskSettings.ready.value&&taskSettings.settings.value.segmentConstraints)return
 if(task.referenceKind.value==='DESIGN')form.startFrom='SURFACE'
 if(task.inputsLoading.value||!detail.value||task.historySnapshot.value||(task.referenceKind.value!=='DESIGN'&&form.startFrom!=='SURFACE'))return
 const defaults=configForm.algorithmDefaults.planning.surfaceDefaults
 if(!defaults||defaults.enabled===false||sceneDrafts[activeScene.value])return
 const selected=surfacePlanningDefaults(defaults,recognitionTarget.value.kind)
 nativeTrajectoryMode.value=selected.mode;nativeSegmentCount.value=selected.count
 form.maxSegmentLength=defaults.maxSegmentLengthM
 segmentConstraints.value=segmentRows(selected.mode,selected.count,{minLength:form.minSegmentLength,maxLength:form.maxSegmentLength,minDls:form.minDogleg,maxDls:form.maxDogleg},segmentConstraints.value)
 if(defaults.initialVerticalEnabled!==false&&selected.mode==='straight-arc'&&segmentConstraints.value.length){
  const first=segmentConstraints.value[0]
  first.minLength=Math.max(Number(first.minLength||form.minSegmentLength),Number(defaults.initialVerticalMinimumM))
  first.minDls=0;first.maxDls=0
 }
}
watch(()=>[task.referenceKind.value,detail.value?.survey_version_id,versionId.value,task.inputsLoading.value,activeScene.value,form.startFrom,recognitionTarget.value.kind,JSON.stringify(configForm.algorithmDefaults.planning.surfaceDefaults)],applySurfaceDefaults,{flush:'post'})
function applyUpcomingTarget(){
 if(task.historySnapshot.value||!automaticTarget.value)return
 const target=automaticTarget.value
 Object.assign(form,{north:target.north,east:target.east,tvd:target.tvd,targetInclination:target.inclination??1,targetAzimuth:target.azimuth??0})
}
watch(automaticTarget,applyUpcomingTarget,{flush:'post'})
watch(trajectoryModes,rows=>{if(!rows.includes(nativeTrajectoryMode.value))nativeTrajectoryMode.value=rows[0]},{immediate:true})
watch(segmentCounts,rows=>{if(!rows.includes(nativeSegmentCount.value))nativeSegmentCount.value=rows[0]},{immediate:true})
watch(arcSegmentModels,rows=>{if(!rows.includes(nativeArcSegmentModel.value))nativeArcSegmentModel.value=rows[0]},{immediate:true})
watch(task.workspaceDraft,d=>{
  // The workspace row is shared by every well in a group. Only restore inputs
  // when both its bore and survey version match the selected planning context.
  if(!matchesWorkspaceContext(d,boreId.value,versionId.value,design.value?.survey_version_id))return
  if(d.targetSelection){
    targetMode.value=d.targetSelection.mode==='MANUAL'?'MANUAL':'AUTO'
    selectedDesignPoint.value=targetMode.value==='MANUAL'?d.targetSelection.designPoint||null:null
  }
  let repairedTarget=false,correctedParams=null,correctedSceneDrafts=null
  const legacyDefaults=Number(d.planningDefaultsRevision||0)<planningDefaultsRevision
  if(d.scene_mode)sceneMode.value=d.scene_mode==='TREND'?'AUTO':normalizeScene(d.scene_mode)
  if(d.params?.scene_mode)sceneMode.value=d.params.scene_mode==='TREND'?'AUTO':normalizeScene(d.params.scene_mode)
  const legacySceneContext=`${boreId.value||''}:${versionId.value||''}`
  const matchesSceneContext=d.sceneContext===sceneContext.value||(!d.designSurveyVersionId&&d.sceneContext===legacySceneContext)
  if(d?.sceneDrafts&&matchesSceneContext){
    const drafts=deepCopy(d.sceneDrafts)
    for(const [scene,saved] of Object.entries(drafts)){
      if(!saved?.form)continue
      const repaired=repairDraftTarget(saved.form,saved.segmentConstraints,saved,scene)
      if(repaired.corrected){saved.form=repaired.value;repairedTarget=true}
    }
    if(repairedTarget)correctedSceneDrafts=drafts
    if(legacyDefaults){
      for(const [scene,saved] of Object.entries(drafts)){
        const profile=profiles.value[scene]
        if(!profile||!saved)continue
        saved.form=saved.form||{}
        saved.form.solver=profile.solver||'ALL'
        saved.mode=profile.nativeOptions?.trajectory_mode||'arc-straight'
        saved.arc=profile.nativeOptions?.arc_segment_model||'minimum_curvature'
        saved.count=Number(profile.nativeOptions?.n_segments||3)
      }
    }
    for(const draft of Object.values(drafts))if(draft)delete draft.neighbors
    Object.assign(sceneDrafts,drafts)
  }
  if(d.params){
    const repaired=repairDraftTarget(d.params,d.segmentConstraints,d.params,activeScene.value)
    const params=repaired.corrected?repaired.value:d.params
    if(repaired.corrected)correctedParams=params
    repairedTarget=repairedTarget||repaired.corrected
    Object.assign(form,Object.fromEntries(Object.entries(params).filter(([key])=>!persistentFormFields.includes(key))))
    constraintMode.value=params.constraint_mode||constraintMode.value
    nativeTrajectoryMode.value=params.engine_trajectory_mode||nativeTrajectoryMode.value
    nativeArcSegmentModel.value=params.engine_arc_segment_model||nativeArcSegmentModel.value
    nativeSegmentCount.value=Number(params.engine_segment_count||nativeSegmentCount.value)
    if(legacyDefaults&&!taskSettings.ready.value){
      const profile=activePlanning.value||configForm.algorithmDefaults.planning
      form.solver=profile.solver||'ALL'
      nativeTrajectoryMode.value=profile.nativeOptions?.trajectory_mode||'arc-straight'
      nativeArcSegmentModel.value=profile.nativeOptions?.arc_segment_model||'minimum_curvature'
      nativeSegmentCount.value=Number(profile.nativeOptions?.n_segments||3)
    }
  }
  if(d?.segmentConstraints)segmentConstraints.value=d.segmentConstraints
  if(task.referenceKind.value==='DESIGN')form.startFrom='SURFACE'
  if(legacyDefaults)applyScene()
  restoreTaskSettings()
  if(isCurrentDesignPoint(selectedDesignPoint.value))selectDesignPoint(selectedDesignPoint.value)
  else if(selectedDesignPoint.value)Object.assign(form,Object.fromEntries(['north','east','tvd'].map(key=>[key,selectedDesignPoint.value[key]])))
  if(repairedTarget){
    const correctedPayload={...d,...(correctedParams?{params:correctedParams}:{}),...(correctedSceneDrafts?{sceneDrafts:correctedSceneDrafts}:{})}
    registry(wellGroupId.value,'/workspace/replanning','put',{title:title.value,payload:correctedPayload})
      .then(()=>ElMessage.warning('已更新工作区规划目标并保存'))
      .catch(()=>ElMessage.error('规划目标已更新，但工作区写回失败'))
  }
},{deep:true})

watch(()=>[detail.value?.survey_version_id,visibleHistory.value.map(x=>x.record_key).join(',')],async()=>{if(activeAlarmId.value||!detail.value||result.value||historyResultLoading.value||historyOpen.value||historyResultOpen.value||!visibleHistory.value.length)return;await loadHistoryResult(visibleHistory.value.find(row=>row.record_key===route.query.planRecordKey)||visibleHistory.value[0],false)})
async function retryHistoryCollision(event){if(activeAlarmId.value||Number(event.detail?.wellGroupId)!==Number(wellGroupId.value)||busy.value||historyResultLoading.value||historyOpen.value||historyResultOpen.value||result.value?.collision_evaluation?.results?.length)return;const row=visibleHistory.value.find(r=>r.record_key===selectedTablePlan.value)||visibleHistory.value[0];if(row)await loadHistoryResult(row,false)}
async function refreshAutomaticHistory(event){
  if(Number(event.detail?.wellGroupId)!==Number(wellGroupId.value)||busy.value||!event.detail?.resultsChanged)return
  try{await task.loadHistory();if(!activeAlarmId.value&&!result.value&&!historyResultLoading.value&&!historyOpen.value&&!historyResultOpen.value&&visibleHistory.value.length)await loadHistoryResult(visibleHistory.value[0],false)}catch{ElMessage.warning('自动规划记录暂时无法读取，请刷新重试')}
}
onMounted(()=>{window.addEventListener('drilling-engine-confirmed',retryHistoryCollision);window.addEventListener('drilling-automation-updated',refreshAutomaticHistory)})
onBeforeUnmount(()=>{window.removeEventListener('drilling-engine-confirmed',retryHistoryCollision);window.removeEventListener('drilling-automation-updated',refreshAutomaticHistory)})
watch(()=>catalog.value.algorithms,rows=>{if(rows?.length&&!solverOptions.value.includes(form.solver))form.solver=rows[0]},{immediate:true});engineCatalog().then(v=>catalog.value=v).catch(()=>{})
</script>
<style scoped>
.segment-bound{padding:8px;border:1px solid var(--el-border-color-light);margin-bottom:10px}.workspace-wrapper{min-width:0}.task-form{padding:8px 0}.task-form :deep(.el-form-item){margin-bottom:12px}.task-form :deep(.el-form-item__label){height:auto;line-height:1.5;white-space:normal}.three-fields,.two-fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px}.two-fields{grid-template-columns:repeat(2,minmax(0,1fr))}.three-fields :deep(.el-input-number),.two-fields :deep(.el-input-number){width:100%}.section-title{font-weight:600;color:var(--el-text-color-primary);border-top:1px solid var(--el-border-color-light);padding-top:10px;margin:6px 0 8px}.field-help{font-size:11px;color:var(--el-text-color-secondary);margin-top:3px}.start-state{display:grid;gap:4px;padding:9px;margin-bottom:10px;border:1px solid var(--el-border-color-light);background:var(--el-fill-color-light);font-size:12px;color:var(--el-text-color-regular)}.start-state b{color:var(--el-text-color-primary)}.source-tag{margin-top:12px}.solution-descriptions :deep(.el-descriptions__content),.solution-descriptions :deep(.el-descriptions__label){word-break:break-word}@media(max-width:700px){.three-fields,.two-fields{grid-template-columns:1fr}}
.algorithm-runs{margin-top:12px}.history-result{min-height:420px}.history-result :deep(.el-table){margin-bottom:12px}.original-table{height:100%}.table-caption{padding:8px 0;font-weight:600;color:var(--el-text-color-primary)}.survey-program-meta{display:flex;gap:16px;flex-wrap:wrap;margin:0 0 10px;color:var(--el-text-color-secondary);font-size:12px}.survey-program-page{min-width:760px;padding:4px}.survey-program-page :deep(.el-descriptions){margin-bottom:16px}.survey-program-page :deep(.el-descriptions__title){font-size:14px}.survey-program-page :deep(.el-table){margin-bottom:12px}
</style>
