<template>
  <DrillingPageFrame title="工程项目管理" :show-well_group="false" :basic-context="true">
    <section class="library-page" :data-import-timings="lastImportTimingsJson">
      <div class="library-layout">
        <aside class="library-tree-panel"><div class="tree-title"><span>工程目录</span><el-button text circle icon="Refresh" :loading="loading" aria-label="刷新目录" @click="load" /><el-button v-if="canCreateBlock" link type="primary" icon="Plus" @click="openBlockDialog">区块</el-button><el-input v-model="treeKeyword" size="small" clearable placeholder="搜索名称" prefix-icon="Search" /></div><el-tree ref="treeRef" :data="treeData" node-key="node_id" highlight-current default-expand-all :filter-node-method="filterNode" @node-click="selectNode"><template #default="{ data }"><span class="tree-node"><el-icon><component :is="iconFor(data.node_type)" /></el-icon><span>{{ nodeLabel(data) }}</span></span></template></el-tree><el-empty v-if="!treeData.length && !loading" description="暂无可访问的工程层级" /></aside>
        <main ref="contentRef" class="library-content"><template v-if="selectedNode">
          <div class="content-heading">
            <el-breadcrumb separator="/"><el-breadcrumb-item v-for="item in breadcrumbs" :key="item.node_id">{{ nodeLabel(item) }}</el-breadcrumb-item></el-breadcrumb>
            <div class="node-actions">
              <el-button v-if="canAddNode && selectedNode.node_type!=='WELLBORE'" type="primary" plain icon="Plus" @click="openNodeDialog()">{{ addNodeLabel }}</el-button>
              <el-button v-if="canEditNode && selectedNode.node_type!=='WELLBORE'" icon="Edit" @click="openEditDialog">编辑{{ nodeTypeLabels[selectedNode.node_type] }}</el-button>
              <el-button v-if="canDeleteSelected" type="danger" plain icon="Delete" @click="deleteSelectedNode">删除{{ nodeTypeLabels[selectedNode.node_type] }}</el-button>
            </div>
          </div>
          <div v-if="selectedNode.node_type==='WELLBORE'" class="wellbore-public-meta">
            <el-descriptions :column="publicMetaColumns" border>
              <el-descriptions-item label="名称">{{ nodeLabel(selectedNode) }}</el-descriptions-item>
              <el-descriptions-item label="编码">{{ selectedNode.node_code || selectedNode.wellbore_code || '—' }}</el-descriptions-item>
              <el-descriptions-item label="井眼状态">{{ wellboreStatusLabel(selectedNode) }}</el-descriptions-item>
              <el-descriptions-item label="资料状态">{{ nodeStateLabel(selectedNode.status) }}</el-descriptions-item>
            </el-descriptions>
            <div class="wellbore-public-actions"><el-button v-if="canEditNode" icon="Edit" @click="openEditDialog">编辑井眼</el-button></div>
          </div>
          <el-tabs v-model="activeTab" class="library-tabs" @tab-change="loadContents">
            <el-tab-pane label="基础数据" name="basicData" />
            <el-tab-pane v-if="selectedNode.node_type==='WELLBORE' && access.readData" label="靶区数据" name="targetData" />
            <el-tab-pane v-if="selectedNode.node_type==='WELLBORE' && access.readData" label="设计轨道节点数据" name="designNodes" />
            <el-tab-pane v-if="selectedNode.node_type==='WELLBORE' && access.readData" label="设计轨道详细数据" name="designDetails" />
            <el-tab-pane v-if="selectedNode.node_type==='WELLBORE' && access.readData" label="实际轨迹测斜数据" name="surveyData" />
            <el-tab-pane v-if="selectedNode.node_type==='WELLBORE' && access.readData" label="实钻轨迹入靶数据" name="targetPoints" />
            <el-tab-pane v-for="(label,key) in {formations:'地层数据',tools:'钻具参数',mud_performance:'日钻井液性能',drilling_logs:'钻井日志',drilling_time:'钻时数据',trainingDataset:'模型训练数据生成表',borehole_diameters:'井径'}" :key="key" v-if="selectedNode.node_type==='WELLBORE' && access.readData" :label="label" :name="key" />
            <el-tab-pane v-if="selectedNode.node_type==='WELLBORE' && access.readData" label="轨迹误差参数" name="trajectoryParameters" />
            <el-tab-pane v-if="selectedNode.node_type!=='WELLBORE'" :label="childTabLabel || '下级列表'" name="children" />
            <el-tab-pane v-if="access.readFiles" label="文件管理" name="files" />
          </el-tabs>
          <section v-if="activeTab === 'basicData'" class="content-section">
            <div class="section-toolbar basic-toolbar"><div><el-button v-if="canEditNode" icon="Edit" @click="selectedNode.node_type==='WELLBORE'?editBasic():openEditDialog()">修改</el-button><el-button icon="Refresh" @click="refreshBasic">刷新</el-button></div></div>
            <AppendixTable v-if="selectedNode.node_type==='WELLBORE'" :show-index="false" :rows="[engineeringData.basic||{}]" :columns="basicColumns" :title="appendixTitle('A.1','基础数据')" />
            <el-descriptions v-if="selectedNode.node_type==='WELL'" :column="2" border class="basic-data-summary">
              <el-descriptions-item v-for="item in wellDisplayFields(selectedNode)" :key="item.key" :label="item.label">{{ item.value == null || item.value === '' ? '—' : item.value }}</el-descriptions-item>
            </el-descriptions>
            <el-descriptions v-else :column="2" border class="basic-data-summary">
              <el-descriptions-item v-for="item in catalogDisplayFields(selectedNode)" :key="item.key" :label="item.label">{{ item.value == null || item.value === '' ? '—' : item.value }}</el-descriptions-item>
            </el-descriptions>

          </section>
          <section v-else-if="activeTab === 'children'" class="content-section">
            <div class="section-toolbar basic-toolbar"><div><el-button v-if="canAddNode" type="primary" plain icon="Plus" @click="openNodeDialog">{{ addNodeLabel }}</el-button></div></div>
            <el-table :data="children" v-loading="contentLoading" border @row-click="selectChild"><el-table-column label="名称" min-width="240"><template #default="s"><el-button link type="primary" @click.stop="selectChild(s.row)">{{ nodeLabel(s.row) }}</el-button></template></el-table-column><el-table-column label="类别" width="140"><template #default="s">{{ nodeTypeLabels[s.row.node_type] }}</template></el-table-column><el-table-column v-if="selectedNode.node_type==='WELL'" label="井眼状态" width="120"><template #default="s">{{ wellboreStatusLabel(s.row) }}</template></el-table-column><el-table-column label="资料状态" width="100"><template #default="s">{{ nodeStateLabel(s.row.status) }}</template></el-table-column><el-table-column label="操作" width="100"><template #default="s"><el-button v-if="canDeleteNode(s.row)" link type="danger" @click.stop="deleteNode(s.row)">删除</el-button></template></el-table-column></el-table>
            <el-empty v-if="!children.length&&!contentLoading" description="当前层级暂无下级数据" />
          </section>
          <section v-else-if="activeTab === 'files'" class="content-section">
            <div class="section-toolbar file-toolbar"><el-form class="file-filters" inline @submit.prevent="loadContents"><el-form-item label="名称"><el-input v-model="query.keyword" clearable placeholder="文件名称" /></el-form-item><el-form-item label="用途"><el-select v-model="query.role" clearable placeholder="全部"><el-option v-for="(label,key) in documentRoles" :key="key" :value="key" :label="label" /></el-select></el-form-item><el-button type="primary" icon="Search" @click="search">查询</el-button></el-form><div class="section-actions"><el-button v-if="canUpload" icon="Upload" @click="sourceUpload.show(selectedNode)">导入文件</el-button><el-button v-if="canUpload" type="primary" :disabled="!selectedUnconfirmedFiles.length||fileDeleting" @click="confirmSelectedFiles">确认所选文件<span v-if="selectedUnconfirmedFiles.length">（{{selectedUnconfirmedFiles.length}}）</span></el-button><el-button type="primary" plain icon="Download" :disabled="!fileSelection.length" @click="exportSelectedFiles">导出所选文件</el-button><el-button v-if="catalogNodeWritable(selectedNode)&&hasPermission('drilling:file:remove')" type="danger" plain icon="Delete" :disabled="!fileSelection.length||fileDeleting" :loading="fileDeleting" @click="deleteFiles()">删除所选文件</el-button></div></div>
            <el-table :data="files" v-loading="contentLoading" border @selection-change="fileSelection=$event">
              <el-table-column type="selection" width="48"/>
              <el-table-column label="文件系统名称" min-width="240" show-overflow-tooltip><template #default="s">{{ displayFileName(s.row) }}</template></el-table-column>
              <el-table-column prop="original_name" label="文件上传原名" min-width="240" show-overflow-tooltip />
              <el-table-column label="工程层级" min-width="280" show-overflow-tooltip><template #default="s">{{ s.row.engineering_path || '当前节点' }}</template></el-table-column>
              <el-table-column label="文件用途" width="115"><template #default="s">{{ (s.row.document_roles?.length?s.row.document_roles:[s.row.document_role]).map(role=>documentRoles[role]||'待修正').join('、') }}</template></el-table-column>
              <el-table-column label="文件版次" width="95"><template #default="s">第 {{ s.row.edition_no }} 版</template></el-table-column>
              <el-table-column label="文件修订原因" width="110"><template #default="s"><el-button :icon="View" link type="primary" :aria-label="`查看${displayFileName(s.row)}修订原因`" @click="showFileReason(s.row)" /></template></el-table-column>
              <el-table-column label="文件状态" width="95"><template #default="s">{{ fileStateLabel(displayedFileState(s.row)) }}</template></el-table-column>
              <el-table-column label="确认状态" width="100"><template #default="s"><el-tag :type="isUnconfirmedSource(s.row)?'warning':'success'">{{isUnconfirmedSource(s.row)?'待确认':'已确认'}}</el-tag></template></el-table-column>
              <el-table-column label="文件格式" width="95"><template #default="s">{{ fileFormatLabel(s.row.representation_format) }}</template></el-table-column>
              <el-table-column label="操作" width="165" fixed="right"><template #default="s"><el-dropdown trigger="click" @command="commandFile($event,s.row)"><el-button link type="primary">操作 <el-icon><ArrowDown/></el-icon></el-button><template #dropdown><el-dropdown-menu><el-dropdown-item v-if="canRenameFile(s.row)" command="rename">修改文件名称</el-dropdown-item><el-dropdown-item v-if="s.row.source_id" command="export">导出文件</el-dropdown-item><el-dropdown-item v-if="s.row.source_id" command="preview">文件预览</el-dropdown-item><el-dropdown-item command="status">状态修改</el-dropdown-item></el-dropdown-menu></template></el-dropdown><el-button v-if="canRemoveFile(s.row)" link type="danger" :disabled="fileDeleting" @click="deleteFile(s.row)">删除</el-button></template></el-table-column>
            </el-table>
            <pagination v-model:page="query.pageNum" v-model:limit="query.pageSize" :total="total" @pagination="loadContents" />
          </section>
          <section v-else-if="activeTab === 'targetData'" class="content-section">
            <div class="section-toolbar basic-toolbar"><div><el-button v-if="access.writeData" type="primary" plain icon="Plus" @click="openTargetDialog()">新增靶区</el-button><el-select v-model="targetEvaluationVersionId" clearable placeholder="选择实测版本" style="width:220px"><el-option v-for="v in actualVersions" :key="v.survey_version_id" :value="v.survey_version_id" :label="`实测 v${v.version_no}${Number(v.is_current)?'（当前）':''}`" /></el-select><el-button type="primary" :loading="targetEvaluationLoading" :disabled="!targetRows.length||!targetEvaluationVersionId" @click="evaluateTargets">评价靶区</el-button><el-button @click="showTargetEvaluationHistory">评价历史</el-button><el-button icon="Refresh" @click="loadTargets">刷新</el-button></div></div>
            <AppendixTable :show-title="false" :rows="targetRows" :columns="targetColumns" :notes="appendixNotes.targetData" actions :editable="()=>access.writeData" @edit="openTargetDialog" @delete="row=>commandTarget('delete',row)" />
            <el-table v-if="targetEvaluationRows.length" :data="targetEvaluationRows" border class="version-table"><el-table-column prop="target_name" label="靶区" min-width="160"/><el-table-column label="入靶状态" width="120"><template #default="s">{{s.row.status==='NO_ENTRY'?'未穿过靶面':s.row.entered?'已入靶':'未入靶'}}</template></el-table-column><el-table-column label="入靶测深（m）" width="140"><template #default="s">{{formatStationValue(s.row.entry?.md)}}</template></el-table-column><el-table-column label="靶心距（m）" width="120"><template #default="s">{{formatStationValue(s.row.target_center_distance_m)}}</template></el-table-column><el-table-column label="圆形靶精度（%）" width="145"><template #default="s">{{formatStationValue(s.row.circle_accuracy_percent)}}</template></el-table-column><el-table-column label="靶盒中靶概率（%）" width="155"><template #default="s">{{s.row.target_box_probability==null?(s.row.probability_status==='UNCERTAINTY_UNAVAILABLE'?'缺少轨迹不确定性':'—'):(Number(s.row.target_box_probability)*100).toFixed(2)}}</template></el-table-column></el-table>
          </section>
          <section v-else-if="activeTab === 'targetPoints'" class="content-section">
            <div class="section-toolbar basic-toolbar"><div><el-select v-model="targetPointVersionId" clearable placeholder="选择实测版本" @change="loadTargetPoints"><el-option v-for="v in actualVersions" :key="v.survey_version_id" :value="v.survey_version_id" :label="`实测 v${v.version_no}${Number(v.is_current)?'（当前）':''}`" /></el-select><el-button v-if="canEditActual" icon="Plus" @click="newTargetPoint">新增</el-button><el-button icon="Refresh" @click="loadTargetPoints">刷新</el-button></div></div>
            <AppendixTable :show-title="false" :rows="targetPointRows" :columns="targetPointColumns" :notes="appendixNotes.targetPoints" actions :editable="()=>canEditActual" @edit="editTargetPoint" @delete="deleteTargetPoint" />
          </section>
          <section v-else-if="activeTab === 'trajectoryParameters'" class="content-section">
            <div class="section-toolbar basic-toolbar"><div><el-button icon="Refresh" @click="loadTrajectoryParameters">刷新</el-button></div></div>
            <el-table :data="sharedTrajectoryUncertainty?[sharedTrajectoryUncertainty]:[]" v-loading="contentLoading" border empty-text="井眼误差参数读取中">
              <el-table-column label="配置范围" min-width="220"><template #default>该井眼全部实钻与设计轨迹</template></el-table-column>
              <el-table-column label="不确定性模型" min-width="200"><template #default="s">{{errorModelName(s.row.uncertainty?.model_version)}}</template></el-table-column>
              <el-table-column label="参数状态" width="150"><template #default="s">{{s.row.configured?'井眼已确认':'使用工程默认值'}}</template></el-table-column>
              <el-table-column label="确认时间" min-width="180"><template #default="s">{{s.row.uncertainty?.confirmed_at||'—'}}</template></el-table-column>
              <el-table-column label="操作" width="150"><template #default><el-button v-if="access.writeData" link type="primary" @click="showTrajectoryParameters()">查看与修改</el-button><span v-else>查看</span></template></el-table-column>
            </el-table>
          </section>
          <section v-else-if="['surveyData','designNodes','designDetails'].includes(activeTab)" class="content-section">
            <div class="section-toolbar"><span></span><div class="section-actions"><el-button v-if="canEditInlineTrajectory" icon="Plus" @click="addInlineRow">新增</el-button><el-button v-if="canUpload" icon="Upload" @click="catalogData.startImport(activeTab==='surveyData'?'ACTUAL':'DESIGN','AUTO')">导入</el-button><el-dropdown trigger="click" @command="exportCurrentTrajectory"><el-button icon="Download" :disabled="!inlineDetail">导出<el-icon><ArrowDown/></el-icon></el-button><template #dropdown><el-dropdown-menu><el-dropdown-item v-for="choice in trajectoryDownloadFormats" :key="choice.value" :command="choice.value" :disabled="!inlineDetail||(choice.value==='SOURCE'&&!inlineDetail.source_file_id)">{{ choice.label }}</el-dropdown-item></el-dropdown-menu></template></el-dropdown><el-button icon="View" :disabled="!inlineDetail" @click="showCurrentTrajectoryVisual">可视化</el-button><el-button icon="Refresh" @click="loadContents">刷新</el-button></div></div>
            <AppendixTable :show-title="false" :rows="inlineRows" :columns="trajectoryColumns(activeTab==='surveyData',displayUnits)" :notes="appendixNotes[activeTab]" :calculation="activeTab==='surveyData'" actions :editable="canEditTrajectoryRow" @edit="editTrajectoryRow" @delete="deleteTrajectoryRow" />
            <el-table :data="displayedTrajectoryVersions" v-loading="contentLoading" border class="version-table">
              <el-table-column type="index" label="序号" width="66"/><el-table-column label="井眼" min-width="240"><template #default="s">{{ trajectoryLabel(s.row) }}</template></el-table-column><el-table-column label="数据版本" width="100"><template #default="s">v{{ s.row.version_no }}</template></el-table-column><el-table-column prop="station_count" label="测点数" width="100"/><el-table-column label="最大测深（m）" width="140"><template #default="s">{{ numberText(s.row.max_md) }}</template></el-table-column><el-table-column prop="source_format" label="来源格式" width="110"/><el-table-column label="状态" width="90"><template #default="s">{{ Number(s.row.is_current)?'当前':'历史' }}</template></el-table-column><el-table-column label="操作" width="110"><template #default="s"><el-button v-if="!Number(s.row.is_current)&&canWriteTrajectory(s.row)" link type="primary" @click="activateTrajectory(s.row)">切换版本</el-button></template></el-table-column>
            </el-table>
          </section>
          <TrainingDatasetTable v-else-if="activeTab === 'trainingDataset'" :dataset="trainingDataset" :loading="trainingLoading" @refresh="loadTrainingDataset(true)"/>
          <EngineeringEquipmentTables v-else-if="['formations','tools','mud_performance','drilling_logs','drilling_time','borehole_diameters'].includes(activeTab)" :well-group-id="Number(managementWellGroupId)" :bore-id="Number(selectedNode.wellbore_id)" :category="activeTab" :equipment="engineeringData.equipment" :revision="engineeringData.equipment_revision" :writable="access.writeData" :importable="canUpload" @import="sourceUpload.show(selectedNode)" @saved="engineeringData=$event"/>

        </template><el-empty v-else description="请从左侧选择区块、井组、井或井眼" /></main>
      </div>
    </section>
    <ResizableDialog v-model="targetEvaluationHistoryOpen" title="靶区评价历史" width="min(1050px,calc(100vw - 24px))"><el-table :data="targetEvaluationHistory" v-loading="targetEvaluationHistoryLoading" border><el-table-column prop="created_at" label="评价时间" min-width="170"/><el-table-column prop="record_id" label="记录号" width="100"/><el-table-column label="状态" width="120"><template #default="s">{{s.row.status}}</template></el-table-column><el-table-column label="结果" min-width="150"><template #default="s">{{s.row.evaluation?.target_name||'—'}} · {{s.row.evaluation?.status==='NO_ENTRY'?'未穿过靶面':s.row.evaluation?.entered?'已入靶':'已评价'}}</template></el-table-column><el-table-column label="圆形靶精度（%）" width="150"><template #default="s">{{formatStationValue(s.row.evaluation?.circle_accuracy_percent)}}</template></el-table-column><el-table-column label="靶盒中靶概率（%）" width="160"><template #default="s">{{s.row.evaluation?.target_box_probability==null?(s.row.evaluation?.probability_status==='UNCERTAINTY_UNAVAILABLE'?'缺少轨迹不确定性':'—'):(Number(s.row.evaluation.target_box_probability)*100).toFixed(2)}}</template></el-table-column></el-table><el-empty v-if="!targetEvaluationHistory.length&&!targetEvaluationHistoryLoading" description="暂无靶区评价记录"/><template #footer><el-button @click="targetEvaluationHistoryOpen=false">关闭</el-button></template></ResizableDialog>
    <ResizableDialog v-model="nodeOpen" :title="`新增${nodeTypeLabels[nodeForm.nodeType]}`" width="min(560px, calc(100vw - 32px))" :close-on-click-modal="false">
      <el-form label-width="100px" @submit.prevent="saveNode">
        <el-form-item v-for="item in nodeTarget?.path" :key="item.node_id" :label="`所属${nodeTypeLabels[item.node_type]}`"><span>{{ nodeLabel(item) }}</span></el-form-item>
        <el-form-item :label="nameLabel(nodeForm.nodeType)" required><el-input v-model="nodeForm.name" maxlength="255" /></el-form-item>
        <el-form-item :label="nodeForm.nodeType==='WELL'?'井号':'编码'"><el-input v-model="nodeForm.code" maxlength="128" placeholder="留空时使用名称" /></el-form-item>
        <el-form-item v-if="nodeForm.nodeType==='WELLBORE'" label="分支起始井眼"><WellboreSelect v-model="nodeForm.parentWellboreId" :rows="parentBoreRows" placeholder="主井眼留空" /></el-form-item>
        <el-form-item v-if="nodeForm.nodeType==='WELLBORE'" label="井眼状态"><el-select v-model="nodeForm.engineeringStatus" placeholder="请选择"><el-option v-for="(label,key) in statusLabels" :key="key" :label="label" :value="key" /></el-select></el-form-item>
      </el-form>
      <template #footer><el-button @click="nodeOpen=false">取 消</el-button><el-button type="primary" :loading="saving" @click="saveNode">确 定</el-button></template>
    </ResizableDialog>

    <ResizableDialog v-model="editOpen" :title="`编辑${nodeTypeLabels[editTarget?.node_type] || ''}`" :width="editTarget?.node_type==='WELL'?'min(980px, calc(100vw - 32px))':'min(560px, calc(100vw - 32px))'" :close-on-click-modal="false">
      <el-form label-position="top" :class="{'well-edit-form':editTarget?.node_type==='WELL'}" @submit.prevent="saveEdit">
        <el-form-item label="所属位置" class="edit-location"><span>{{ editLocation }}</span></el-form-item>
        <el-form-item :label="nameLabel(editTarget?.node_type)" required><el-input v-model="editForm.name" maxlength="255" /></el-form-item>
        <el-form-item v-if="editTarget?.node_type==='WELLBORE'" label="编码" required><el-input v-model="editForm.code" maxlength="128" /></el-form-item>
        <template v-if="editTarget?.node_type==='WELL'"><el-form-item label="井型"><el-select v-model="editForm.wellType" style="width:100%"><el-option v-for="item in wellTypeOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item><el-form-item label="井位置"><el-input v-model="editForm.location" maxlength="255" /></el-form-item><el-form-item label="省份"><el-select v-model="editForm.province" filterable clearable style="width:100%"><el-option v-for="item in provinceOptions" :key="item" :label="item" :value="item" /></el-select></el-form-item><el-form-item label="坐标系"><el-select v-model="editForm.coordinateSystem" filterable style="width:100%"><el-option v-for="item in coordinateOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item><el-form-item label="井口横坐标"><QuantityInput quantity="length" canonical-unit="m" v-model="editForm.wellheadE" :controls="false" style="width:100%" /></el-form-item><el-form-item label="井口纵坐标"><QuantityInput quantity="length" canonical-unit="m" v-model="editForm.wellheadN" :controls="false" style="width:100%" /></el-form-item><el-form-item label="井口垂深"><QuantityInput quantity="length" canonical-unit="m" v-model="editForm.wellheadTvd" :controls="false" style="width:100%" /></el-form-item><el-form-item label="磁偏角"><QuantityInput quantity="angle" canonical-unit="deg" v-model="editForm.magneticDeclination" :controls="false" style="width:100%" /></el-form-item><el-form-item label="子午线收敛角"><QuantityInput quantity="angle" canonical-unit="deg" v-model="editForm.meridianConvergence" :controls="false" style="width:100%" /></el-form-item><el-form-item label="作业单位"><el-input v-model="editForm.operatorName" maxlength="128" /></el-form-item><el-form-item label="所属构造"><el-input v-model="editForm.structuralPosition" maxlength="255" /></el-form-item></template>
        <el-form-item v-if="editTarget?.node_type==='WELLBORE'" label="井眼状态"><el-select v-model="editForm.engineeringStatus" placeholder="请选择"><el-option v-for="(label,key) in statusLabels" :key="key" :label="label" :value="key" /></el-select></el-form-item>
        <template v-if="editTarget?.node_type==='WELL'"><el-form-item v-for="item in wellAdditionalFields" :key="item.key" :label="item.numeric?item.label.replace(/[（(].*[）)]$/,''):item.label"><QuantityInput :quantity="item.key" v-if="item.numeric" v-model="editForm.wellMetadata[item.key]" :min="0" :controls="false"/><el-select v-else-if="item.key==='well_category'" v-model="editForm.wellMetadata[item.key]" filterable clearable><el-option v-for="name in wellCategoryOptions" :key="name" :label="name" :value="name"/></el-select><el-input v-else v-model="editForm.wellMetadata[item.key]" maxlength="255"/></el-form-item></template>
        <el-form-item label="资料状态"><el-select v-model="editForm.status"><el-option label="启用" value="ACTIVE" /><el-option label="归档" value="ARCHIVED" /></el-select></el-form-item>
      </el-form>
      <template #footer><el-button @click="editOpen=false">取 消</el-button><el-button type="primary" :loading="saving" @click="saveEdit">保 存</el-button></template>
    </ResizableDialog>

    <ResizableDialog v-model="catalogOpen" :close-on-click-modal="false" :title="`${catalogMode==='create'?'新增':'编辑'}${catalogType==='block'?'区块':'井组'}`" width="min(760px, calc(100vw - 32px))"><el-form :model="catalogForm" label-width="120px" class="catalog-form"><el-form-item v-if="catalogType==='well_group'" label="所属区块"><span>{{ catalogBlockName }}</span></el-form-item><el-row :gutter="18"><el-col :xs="24" :sm="12"><el-form-item :label="catalogType==='block'?'区块编码':'井组编码'" required><el-input v-model="catalogForm.code" :disabled="catalogMode==='edit'" maxlength="64" /></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item :label="catalogType==='block'?'区块名称':'井组名称'" required><el-input v-model="catalogForm.name" maxlength="128" /></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item label="省份" required><el-select v-model="catalogForm.province" filterable style="width:100%"><el-option v-for="item in provinceOptions" :key="item" :label="item" :value="item" /></el-select></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item label="授权用户" required><el-select v-model="catalogForm.authorizedUser" filterable style="width:100%"><el-option v-for="item in userOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item label="施工单位"><el-input v-model="catalogForm.operatorName" maxlength="128" /></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item :label="catalogType==='block'?'区块位置':'井组位置'"><el-input v-model="catalogForm.location" maxlength="255" /></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item label="所属构造"><el-input v-model="catalogForm.structuralPosition" maxlength="255" /></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item label="施工状态"><el-select v-model="catalogForm.constructionStatus" style="width:100%"><el-option label="未完成" value="UNPLANNED"/><el-option label="完成" value="COMPLETED"/></el-select></el-form-item></el-col><el-col :xs="24" :sm="12"><el-form-item label="是否启用"><el-radio-group v-model="catalogForm.enabled"><el-radio value="0">否</el-radio><el-radio value="1">是</el-radio></el-radio-group></el-form-item></el-col><el-col :xs="24"><el-form-item label="说明"><el-input v-model="catalogForm.description" type="textarea" maxlength="500" /></el-form-item></el-col></el-row></el-form><template #footer><el-button @click="catalogOpen=false">取 消</el-button><el-button type="primary" :loading="saving" @click="saveCatalog">确定</el-button></template></ResizableDialog>
    <ResizableDialog v-model="fileHistoryOpen" title="文件版次历史" width="min(820px, calc(100vw - 32px))"><el-table :data="fileHistory" border><el-table-column prop="edition_no" label="版次" width="90" /><el-table-column prop="representation_format" label="格式" width="100" /><el-table-column label="系统名称" min-width="240"><template #default="s">{{ displayFileName(s.row) }}</template></el-table-column><el-table-column prop="original_name" label="原始文件名" min-width="260" show-overflow-tooltip /><el-table-column prop="source_path" label="来源定位" min-width="260" show-overflow-tooltip /><el-table-column prop="create_time" label="登记时间" width="170" /><el-table-column label="操作" width="90"><template #default="s"><el-button link type="primary" @click="download(s.row)">原件</el-button></template></el-table-column></el-table></ResizableDialog>
    <ResizableDialog v-model="targetPointOpen" title="编辑实钻轨迹入靶数据" width="min(620px, calc(100vw - 32px))"><el-form v-if="targetPointEdit" label-width="120px"><el-form-item label="靶点名称"><el-input v-model="targetPointEdit.target_no" /></el-form-item><el-form-item label="测深"><QuantityInput quantity="md" canonical-unit="m" v-model="targetPointEdit.md" :controls="false" /></el-form-item><el-form-item label="井斜角"><QuantityInput quantity="inclination" canonical-unit="deg" v-model="targetPointEdit.inclination" :controls="false" /></el-form-item><el-form-item label="方位角"><QuantityInput quantity="azimuth" canonical-unit="deg" v-model="targetPointEdit.azimuth" :controls="false" /></el-form-item><el-form-item label="垂深"><QuantityInput quantity="tvd" canonical-unit="m" v-model="targetPointEdit.tvd" :controls="false" /></el-form-item><el-form-item v-for="c in targetPointColumns.filter(c=>['closure_distance','closure_azimuth','offset','longitudinal_offset','lateral_offset'].includes(c.key))" :key="c.key" :label="c.label.split('\n')[0]"><QuantityInput :quantity="c.key" v-model="targetPointEdit[c.key]" :controls="false"/></el-form-item><el-form-item label="备注"><el-input v-model="targetPointEdit.remark" type="textarea" maxlength="500" /></el-form-item></el-form><template #footer><el-button @click="targetPointOpen=false">取消</el-button><el-button type="primary" :loading="targetPointSaving" @click="saveTargetPoint">保存</el-button></template></ResizableDialog>
    <ResizableDialog v-model="targetOpen" :title="targetEditId?'编辑靶区':'新增靶区'" width="min(760px, calc(100vw - 32px))"><el-form label-width="160px">
      <el-form-item label="靶点名称" required><el-input v-model="targetForm.name" maxlength="128"/></el-form-item>
      <el-form-item label="靶区形状" required><el-select v-model="targetForm.type"><el-option label="圆形" value="CIRCLE"/><el-option label="球形" value="SPHERE"/><el-option label="盒体" value="BOX"/><el-option label="无约束终止点" value="POINT"/></el-select></el-form-item>
      <el-row :gutter="16"><el-col :sm="12" :xs="24" v-for="(label,key) in {north:'靶心北坐标',east:'靶心东坐标',tvd:'靶心垂深',elevation:'靶心海拔'}" :key="key"><el-form-item :label="label"><QuantityInput :quantity="key" v-model="targetForm[key]" :controls="false"/></el-form-item></el-col></el-row>
      <el-form-item v-if="['CIRCLE','SPHERE'].includes(targetForm.type)" label="靶区半径" required><QuantityInput quantity="radius" canonical-unit="m" v-model="targetForm.radius" :controls="false" :min=".001"/></el-form-item>
      <template v-if="targetForm.type==='BOX'"><el-form-item v-for="(label,key) in {longitudinalTolerance:'纵向允许偏差',lateralTolerance:'横向允许偏差',verticalTolerance:'上下允许偏差'}" :key="key" :label="label" required><QuantityInput quantity="length" v-model="targetForm[key]" :min=".001" :controls="false"/></el-form-item><el-form-item label="纵向轴方位角"><QuantityInput quantity="angle" canonical-unit="deg" v-model="targetForm.axisAzimuth" :controls="false" :min="0" :max="360"/></el-form-item></template>
      <template v-if="targetForm.type==='CIRCLE'"><el-form-item label="靶面倾角"><QuantityInput quantity="angle" canonical-unit="deg" v-model="targetForm.dipAngle" :controls="false" :min="0" :max="90"/></el-form-item><el-form-item label="靶面方位角"><QuantityInput quantity="angle" canonical-unit="deg" v-model="targetForm.dipDirection" :controls="false" :min="0" :max="360"/></el-form-item></template>
      <el-form-item label="说明"><el-input v-model="targetForm.remark" type="textarea" maxlength="500"/></el-form-item></el-form><template #footer><el-button @click="targetOpen=false">取消</el-button><el-button type="primary" :loading="targetSaving" @click="saveTarget">保存</el-button></template></ResizableDialog>
    <ResizableDialog v-model="basicOpen" title="修改基础数据" width="min(760px,calc(100vw - 32px))" :close-on-click-modal="false"><el-form label-width="145px"><el-row :gutter="16"><el-col v-for="c in basicFields" :key="c.key" :span="12"><el-form-item :label="c.label.split('\n')[0]"><el-input v-if="['coordinate_system','depth_datum'].includes(c.key)" v-model="basicForm[c.key]"/><el-select v-else-if="c.key==='north_reference'" v-model="basicForm[c.key]"><el-option label="网格北" value="GRID_NORTH"/><el-option label="真北" value="TRUE_NORTH"/><el-option label="磁北" value="MAGNETIC_NORTH"/></el-select><QuantityInput v-else-if="fieldDimension(c.key)" :quantity="c.key" v-model="basicForm[c.key]"/><el-input v-else v-model="basicForm[c.key]" :controls="false"/></el-form-item></el-col></el-row></el-form><template #footer><el-button @click="basicOpen=false">取消</el-button><el-button type="primary" :loading="rowSaving" @click="saveBasic">保存</el-button></template></ResizableDialog>
    <ResizableDialog v-model="rowOpen" :title="rowIndex<0?'新增测点':'修改测点'" width="min(760px,calc(100vw - 32px))" :close-on-click-modal="false"><el-form label-width="125px"><el-row :gutter="16"><el-col v-for="c in trajectoryColumns(activeTab==='surveyData',displayUnits)" :key="c.key" :span="12"><el-form-item :label="c.label.replaceAll('\n',' ')"><el-input v-if="c.key==='remark'" v-model="rowForm[c.key]"/><el-input-number v-else v-model="rowForm[c.key]" :controls="false" :precision="3"/></el-form-item></el-col></el-row></el-form><template #footer><el-button @click="rowOpen=false">取消</el-button><el-button type="primary" :loading="rowSaving" @click="saveTrajectoryRow">保存</el-button></template></ResizableDialog>
    <ResizableDialog v-model="fileReasonOpen" title="文件修订原因" width="560px"><p style="white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.7">{{fileReason}}</p><template #footer><el-button @click="fileReasonOpen=false">关闭</el-button></template></ResizableDialog>
    <ResizableDialog v-model="fileStatusOpen" title="状态修改" width="420px"><el-select v-model="fileStatus"><el-option v-for="(label,key) in {DRAFT:'草稿',ACTIVE:'启用',FORBIDDEN:'禁用'}" :key="key" :label="label" :value="key"/></el-select><template #footer><el-button @click="fileStatusOpen=false">取消</el-button><el-button type="primary" @click="saveFileStatus">保存</el-button></template></ResizableDialog>
    <CatalogTrajectoryData ref="catalogData" :well-group-id="managementWellGroupId" :node="selectedNode" :table-role="activeTab" :wellbores="trajectoryWellbores" :writable-wellbore-ids="writableWellboreIds" :can-read-files="access.readFiles" :engineering-path="breadcrumbs.filter(n=>['BLOCK','WELL_GROUP','WELL','WELLBORE'].includes(n.node_type)).map(nodeLabel).join(' / ')" :versions="trajectoryVersions" :target-points="targetPointRows" @saved="load" />
    <DocumentContent ref="sourcePreview" :well-group-id="managementWellGroupId" @parsed="loadContents" />
    <SurveyParametersDialog ref="trajectoryParametersDialog" :well-group-id="managementWellGroupId" :current-version-id="currentTrajectoryVersionId" @saved="loadContents" />
    <SourceOriginalPreview ref="sourceOriginalPreview" :well-group-id="managementWellGroupId" />
    <SourceUploadDialog ref="sourceUpload" :nodes="uploadNodes" :well-group-id="managementWellGroupId" :document-roles="documentRoles" @uploaded="sourcesUploaded" />
    <SourceLibrary ref="sourceReviewLibrary" :well-group-id="Number(reviewWellGroupId) || Number(managementWellGroupId)" @select="()=>{}" />
  </DrillingPageFrame>
</template>
<script setup>
import {wellboreStates, selectionStatus, wellboreStatusLabel} from '@/utils/engineeringSelection'
import {isUnconfirmedSource,displayedFileState} from '@/utils/stagedSources'
import EngineeringEquipmentTables from './survey/EngineeringEquipmentTables.vue'
import {useDrillingContext as useUnitContext} from '../composables/useDrillingContext'
import {canonicalTrajectoryRates,canonicalQuantity,displayQuantity,fieldDimension} from '@/utils/engineeringUnits'
const {configForm:quantityConfiguration}=useUnitContext()
const displayUnits=computed(()=>quantityConfiguration.algorithmDefaults.quantityUnits||{doglegIntervalM:30})
import {targetGeometry} from '@/utils/targetRegions'
import {computed,nextTick,onMounted,reactive,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import {useElementSize} from '@vueuse/core'
import {ElMessage,ElMessageBox} from 'element-plus'
import {View} from '@element-plus/icons-vue'
import useUserStore from '@/store/modules/user'
import {catalogTree,libraryNode,createLibraryNode,updateLibraryNode,archiveLibraryNode,libraryDeleteImpact,libraryDocumentHistory,updateLibraryFileStatus,listTargets,createTarget,updateTarget,archiveTarget,listTrajectoryTargetPoints,updateTrajectoryTargetPoint,archiveTrajectoryTargetPoint,exportLibraryFiles,evaluateTargetHit} from '@/api/engineeringLibrary'
import { fileDisplayName } from '@/utils/fileNames'
import { catalogPath, catalogCreationTarget, catalogTypeLabels, catalogAccess, catalogNodeWritable } from '@/utils/engineeringCatalog'
import { editFileDisplayName } from '../composables/fileDisplayName'
import {downloadSourceOriginal,downloadBlob,exportTrajectorySource,activateTrajectoryVersion,trajectoryVersion,boreTrajectoryUncertainty,saveTrajectoryStations,taskHistory,taskHistoryDetail} from '@/api/drillingRegistry'
import {createDrillingBlock,updateDrillingBlock,createDrillingWellGroup,updateDrillingWellGroup,archiveDrillingBlock,archiveDrillingWellGroup} from '@/api/drillingWellGroup'
import DrillingPageFrame from '../layout/DrillingPageFrame.vue'
import ResizableDialog from '@/components/ResizableDialog.vue'
import WellboreSelect from '../layout/WellboreSelect.vue'
import CatalogTrajectoryData from './survey/CatalogTrajectoryData.vue'
import DocumentContent from './survey/DocumentContent.vue'
import AppendixTable from './survey/AppendixTable.vue'
import {basicColumns,targetColumns,trajectoryColumns,targetPointColumns,appendixNotes,standardRows,versionTableRows,sortMd} from '@/utils/appendixTables'
import {engineeringTableData,engineeringTrainingDataset,generateEngineeringTrainingDataset,saveEngineeringBasic,engineeringFileImpact,deleteEngineeringDocument,createTrajectoryTargetPoint} from '@/api/engineeringLibrary'
import TrainingDatasetTable from './survey/TrainingDatasetTable.vue'
import SourceOriginalPreview from './survey/SourceOriginalPreview.vue'
import SourceUploadDialog from './survey/SourceUploadDialog.vue'
import SourceLibrary from './survey/SourceLibrary.vue'
import SurveyParametersDialog from './survey/SurveyParametersDialog.vue'
import {errorModelName} from '@/utils/engineeringErrorModels'
import { listAccounts } from '@/api/access'
const catalogData=ref(),trajectoryParametersDialog=ref(),sharedTrajectoryUncertainty=ref(null),sourcePreview=ref(),sourceOriginalPreview=ref(),sourceUpload=ref(),sourceReviewLibrary=ref(),reviewWellGroupId=ref(null),route=useRoute()
const nodeTarget=ref(null),editTarget=ref(null),catalogTarget=ref(null),targetOpen=ref(false),filesOpen=ref(false),targetEditId=ref(null),targetLoading=ref(false),targetSaving=ref(false),targetRows=ref([]),targetPointRows=ref([]),targetPointLoading=ref(false),targetPointVersionId=ref(null),targetPointOpen=ref(false),targetPointSaving=ref(false),targetPointEdit=ref(null),targetForm=reactive({name:'',type:'CIRCLE',elevation:null,north:null,east:null,tvd:null,closureDistance:null,closureAzimuth:null,radius:null,longitudinalTolerance:null,lateralTolerance:null,verticalTolerance:null,axisAzimuth:0,dipAngle:0,dipDirection:0,remark:''})
const targetEvaluationVersionId=ref(null),targetEvaluationRows=ref([]),targetEvaluationLoading=ref(false),targetEvaluationHistoryOpen=ref(false),targetEvaluationHistory=ref([]),targetEvaluationHistoryLoading=ref(false)
const statusLabels=Object.fromEntries(wellboreStates.map(state=>[state.value,state.label]))
const catalogConstructionLabels={UNPLANNED:'未完成',COMPLETED:'完成',PLANNED:'已规划',DRILLING:'正在钻进',SUSPENDED:'暂停'}
const emptyCatalogForm=()=>({code:'',name:'',province:'',authorizedUser:'',location:'',operatorName:'',structuralPosition:'',constructionStatus:'UNPLANNED',enabled:'1',description:''})
const provinceOptions=['北京市','天津市','河北省','山西省','内蒙古自治区','辽宁省','吉林省','黑龙江省','上海市','江苏省','浙江省','安徽省','福建省','江西省','山东省','河南省','湖北省','湖南省','广东省','广西壮族自治区','海南省','重庆市','四川省','贵州省','云南省','西藏自治区','陕西省','甘肃省','青海省','宁夏回族自治区','新疆维吾尔自治区','香港特别行政区','澳门特别行政区','台湾省']
const coordinateOptions=[{label:'2000国家大地坐标系',value:'CGCS2000'},{label:'WGS-84坐标系',value:'WGS84'},{label:'西安80坐标系',value:'XIAN80'},{label:'北京54坐标系',value:'BEIJING54'},{label:'局部东—北—垂向坐标',value:'LOCAL_ENU'}]
const wellTypeOptions=[{label:'直井',value:'VERTICAL'},{label:'定向井',value:'DIRECTIONAL'}]
const wellCategoryOptions=computed(()=>[...new Set(['探井','评价井','开发井','开发评价井','注入井','观察井','试验井',...nodes.value.map(node=>node.well_metadata?.well_category),editForm.wellMetadata?.well_category].filter(Boolean))])

import {useDrillingContext} from '../composables/useDrillingContext'
const {wellGroups,wellGroupId,loadWellGroups}=useDrillingContext(),user=useUserStore(),loading=ref(false),contentLoading=ref(false),treeRef=ref(),treeKeyword=ref(''),activeTab=ref(route.query.tab||'basicData'),selectedNode=ref(null),nodes=ref([]),files=ref([]),fileSelection=ref([]),children=ref([]),trajectoryVersions=ref([]),inlineDetail=ref(null),fileHistory=ref([]),total=ref(0),query=reactive({pageNum:1,pageSize:20,keyword:'',role:'',trajectoryKind:'',sort:'date',order:'desc'}),nodeOpen=ref(false),editOpen=ref(false),catalogOpen=ref(false),fileHistoryOpen=ref(false),saving=ref(false),catalogMode=ref('create'),catalogType=ref('well_group'),catalogForm=reactive(emptyCatalogForm()),nodeForm=reactive({nodeType:'WELL',name:'',code:'',parentId:null,wellGroupId:null,parentWellboreId:null,entityKind:'WELL',engineeringStatus:''}),editForm=reactive({name:'',code:'',status:'ACTIVE',expectedVersion:1,wellType:'',location:'',province:'',coordinateSystem:'LOCAL_ENU',wellheadN:null,wellheadE:null,wellheadTvd:null,magneticDeclination:null,meridianConvergence:null,operatorName:'',structuralPosition:''}),userOptions=ref([])
const stationColumns=[['md','测深（m）'],['inclination','井斜角（°）'],['azimuth','方位角（°）'],['tvd','垂深（m）'],['north','北坐标 N/S（m）'],['east','东坐标 E/W（m）'],['closure_distance','水平位移/闭合距（m）'],['closure_azimuth','水平位移方位/闭合方位角（°）'],['horizontal_length','水平长度/视平长（m）'],['dogleg','狗腿度（°/30m）'],['curvature','轨迹曲率（rad/m）'],['remark','备注']]
const sortedInlineStations=computed(()=>[...(inlineDetail.value?.stations||[])].sort((a,b)=>Number(a.md)-Number(b.md)))
const contentRef=ref();const {width:contentWidth}=useElementSize(contentRef);const publicMetaColumns=computed(()=>contentWidth.value>1100?4:contentWidth.value>650?2:1)
const lastImportTimingsJson=ref('')
const engineeringData=ref({basic:{}}),trainingDataset=ref({status:'',rows:[],total:0}),trainingLoading=ref(false),basicOpen=ref(false),basicForm=reactive({}),rowOpen=ref(false),rowForm=reactive({}),rowIndex=ref(-1),rowSaving=ref(false),fileStatusOpen=ref(false),fileStatusRow=ref(null),fileStatus=ref('ACTIVE')
const basicFields=basicColumns.flatMap(c=>c.children)
const canEditActual=computed(()=>access.value.writeData&&['DRILLING','SUSPENDED'].includes(selectedNode.value?.engineering_status))
const inlineRows=computed(()=>{
 const role=activeTab.value,data=engineeringData.value,detail=inlineDetail.value
 if(!detail)return []
 const targetMds=(role==='surveyData'?targetPointRows.value:targetRows.value).map(row=>row.md).filter(md=>md!=null)
 if(role==='designNodes'){const points=detail.stations||[];const explicit=points.filter(r=>r.is_key_node||(()=>{try{return JSON.parse(r.raw_json||'{}').is_key_node}catch{return false}})());return standardRows(data.design_nodes?.length?data.design_nodes:explicit.length?explicit:points.filter((_,i)=>i===0||i===points.length-1),detail.reference,data.design_nodes?.length?data.nodes_are_offsets!==false:false,{targetMds,units:displayUnits.value})}
 if(role==='surveyData')return versionTableRows(detail.stations||[],data.survey||[],detail.reference,{targetMds,units:displayUnits.value})
 if(role==='designDetails')return versionTableRows(detail.stations||[],data.design_details||[],detail.reference,{targetMds,units:displayUnits.value})
 return standardRows(detail.stations||[],detail.reference,false,{units:displayUnits.value})
})
function appendixTitle(code,label){const name=engineeringData.value.well_name||selectedNode.value?.well_name||nodePath(selectedNode.value).find(n=>n.node_type==='WELL')?.node_name||'';return `表 ${code}  ${name}井${label}`.replace('井井','井')}
function canEditTrajectoryRow(row){if(!canEditInlineTrajectory.value)return false;return activeTab.value==='surveyData'||!['DRILLING','SUSPENDED'].includes(selectedNode.value?.engineering_status)||Number(canonicalQuantity(row.md,'md',displayUnits.value))>Number(engineeringData.value.drilled_md||0)}
function editTrajectoryRow(row,index){if(!canEditTrajectoryRow(row))return;rowIndex.value=index;for(const k of Object.keys(rowForm))delete rowForm[k];Object.assign(rowForm,row);rowOpen.value=true}
function addInlineRow(){const last=inlineRows.value.at(-1)||{};editTrajectoryRow({...last,md:Math.max(Number(last.md||0),Number(displayQuantity(engineeringData.value.drilled_md||0,'md',displayUnits.value)))+Number(displayQuantity(30,'md',displayUnits.value)),remark:''},-1)}
async function persistTrajectoryRows(rows){
 rows=rows.map(row=>canonicalTrajectoryRates(row,displayUnits.value))
 const sorted=sortMd(rows),ref=inlineDetail.value.reference||{},n0=Number(ref.wellhead_north??ref.source_reference?.wellhead_north??ref.origin_north??0),e0=Number(ref.wellhead_east??ref.source_reference?.wellhead_east??ref.origin_east??0)
 const stations=sorted.map(r=>({...r,north:r.north==null?null:Number(r.north)+n0,east:r.east==null?null:Number(r.east)+e0}))
 await saveTrajectoryStations(managementWellGroupId.value,inlineDetail.value.survey_version_id,stations,'表格修订',{tableRole:activeTab.value,expectedCurrentVersionId:inlineDetail.value.survey_version_id})
 await loadContents()
}
async function saveTrajectoryRow(){if(rowSaving.value)return;if(!canEditTrajectoryRow(rowForm))return ElMessage.warning('该点已钻，不能修改设计数据');rowSaving.value=true;try{const rows=inlineRows.value.map(r=>({...r}));if(rowIndex.value<0)rows.push({...rowForm});else rows[rowIndex.value]={...rowForm};await persistTrajectoryRows(rows);rowOpen.value=false;ElMessage.success('已保存新数据版本')}catch(e){ElMessage.error(message(e))}finally{rowSaving.value=false}}
async function deleteTrajectoryRow(row,index){if(!canEditTrajectoryRow(row))return;try{await ElMessageBox.confirm(`删除测深 ${row.md} m 的测点并生成新版本？`,'删除测点',{type:'warning'});await persistTrajectoryRows(inlineRows.value.filter((_,i)=>i!==index));ElMessage.success('测点已删除')}catch(e){if(!['cancel','close'].includes(e))ElMessage.error(message(e))}}
function editBasic(){for(const k of Object.keys(basicForm))delete basicForm[k];Object.assign(basicForm,engineeringData.value.basic);basicOpen.value=true}
async function saveBasic(){rowSaving.value=true;try{await saveEngineeringBasic(managementWellGroupId.value,selectedNode.value.wellbore_id,{...basicForm});basicOpen.value=false;await loadContents();ElMessage.success('基础数据已保存')}catch(e){ElMessage.error(message(e))}finally{rowSaving.value=false}}
async function refreshBasic(){const id=selectedNode.value.node_id;nodes.value=await catalogTree();selectedNode.value=nodes.value.find(n=>Number(n.node_id)===Number(id))||selectedNode.value;await loadContents()}
async function saveTargetPointRecord(row,payload){return row.target_point_id?updateTrajectoryTargetPoint(managementWellGroupId.value,selectedNode.value.wellbore_id,row.target_point_id,payload):createTrajectoryTargetPoint(managementWellGroupId.value,selectedNode.value.wellbore_id,payload)}
function newTargetPoint(){targetPointEdit.value={target_no:'',md:null,inclination:null,azimuth:null,tvd:null,north:null,east:null,remark:''};targetPointOpen.value=true}
const parentBoreRows=computed(()=>{
  return nodes.value.filter(n=>n.node_type==='WELLBORE'&&Number(n.well_id)===Number(nodeTarget.value?.path.find(item=>item.node_type==='WELL')?.well_id)).map(n=>{
    const lineage=catalogPath(n,nodes.value)
    const ancestor=type=>lineage.find(item=>(item.scope_type||item.node_type)===type)
    const block=ancestor('BLOCK'),well_group=ancestor('WELL_GROUP'),well=ancestor('WELL')
    return {...n,block_id:block?.block_id,block_name:block?.node_name,well_group_id:well_group?.well_group_id,well_group_name:well_group?.node_name,well_name:well?.well_name||well?.node_name,well_code:well?.well_code||well?.node_code,wellbore_name:n.wellbore_name||n.node_name,wellbore_code:n.wellbore_code||n.node_code}
  })
})
const nodeTypeLabels=catalogTypeLabels
const documentRoles={ENGINEERING_REPORT:'工程设计',TRAJECTORY_DATA:'测斜数据',PRODUCTION_DATA:'钻井报表',WELL_SUMMARY:'完井数据',CEMENTING_DATA:'固井数据'}
const legacyDocumentRoleLabels={TRAJECTORY_REPORT:'测斜数据',REFERENCE:'参考资料',ARCHIVE:'归档资料'}
// 工程树只表达真实工程层级：区块→井组→井→井眼。
// 设计方案、实测测斜和文件属于井眼的数据页，不作为树节点重复展示。
const childTypes=computed(()=>({BLOCK:['WELL_GROUP'],WELL_GROUP:['WELL'],WELL:['WELLBORE'],WELLBORE:[],PLAN:[],SURVEY:[],INBOX:[]}[selectedNode.value?.node_type]||[]))
const childTabLabel=computed(()=>({BLOCK:'井组列表',WELL_GROUP:'井列表',WELL:'井眼列表',WELLBORE:''}[selectedNode.value?.node_type]||''))
const permissions=computed(()=>user.permissions||[]),hasPermission=key=>permissions.value.includes('*:*:*')||permissions.value.includes(key)
const fileDeleting=ref(false)
const canRemoveFile=row=>catalogNodeWritable(selectedNode.value)&&hasPermission('drilling:file:remove')&&Number(row.source_well_group_id||managementWellGroupId.value)>0
const managementWellGroupId=computed(()=>Number(selectedNode.value?.well_group_id)||Number(nodes.value.find(n=>n.node_type==='WELL_GROUP'&&Number(n.block_id)===Number(selectedNode.value?.block_id))?.well_group_id)||null)
const canCreateBlock=computed(()=>hasPermission('drilling:block:add'))
const canEditNode=computed(()=>catalogNodeWritable(selectedNode.value)&&hasPermission({BLOCK:'drilling:block:edit',WELL_GROUP:'drilling:wellGroup:edit'}[selectedNode.value.node_type]||'drilling:well:edit'))
const canAddNode=computed(()=>childTypes.value.length>0&&catalogNodeWritable(selectedNode.value)&&hasPermission(selectedNode.value?.node_type==='BLOCK'?'drilling:wellGroup:add':'drilling:well:add'))
const addNodeLabel=computed(()=>({BLOCK:'新增井组',WELL_GROUP:'新增井',WELL:'新增井眼',WELLBORE:'添加资料'}[selectedNode.value?.node_type]||''))
const access=computed(()=>catalogAccess(selectedNode.value,permissions.value))
const canDeleteSelected=computed(()=>!!selectedNode.value&&catalogNodeWritable(selectedNode.value)&&hasPermission(selectedNode.value.node_type==='BLOCK'?'drilling:block:remove':selectedNode.value.node_type==='WELL_GROUP'?'drilling:wellGroup:remove':'drilling:well:remove'))
const canDeleteNode=row=>Number(row?.node_id)>0&&catalogNodeWritable(row)&&hasPermission('drilling:well:remove')
const displayedTrajectoryVersions=computed(()=>{const rows=activeTab.value==='surveyData'?trajectoryVersions.value.filter(row=>row.trajectory_kind==='ACTUAL'):trajectoryVersions.value.filter(row=>row.trajectory_kind==='DESIGN');return [...rows].sort((a,b)=>Number(b.is_current)-Number(a.is_current)||Number(b.source_review_status==='CONFIRMED')-Number(a.source_review_status==='CONFIRMED')||Number(b.quality_status==='READY')-Number(a.quality_status==='READY')||Number(b.version_no||0)-Number(a.version_no||0))})
const actualVersions=computed(()=>trajectoryVersions.value.filter(row=>row.trajectory_kind==='ACTUAL').sort((a,b)=>Number(b.is_current)-Number(a.is_current)||Number(b.version_no||0)-Number(a.version_no||0)))
const currentTrajectoryVersionId=computed(()=>trajectoryVersions.value.find(row=>Number(row.is_current))?.survey_version_id||null)
const canAttach=computed(()=>!!managementWellGroupId.value&&access.value.attach)
// A block can be selected before its first well_group is created. Keep the import
// entry visible at that level so the user gets an explicit association message
// instead of silently losing the operation button.
const canUpload=computed(()=>access.value.upload)
const selectedUnconfirmedFiles=computed(()=>fileSelection.value.filter(isUnconfirmedSource))
async function confirmSelectedFiles(){
  if(!selectedUnconfirmedFiles.value.length)return
  await sourceUpload.value.showStaged(selectedNode.value,selectedUnconfirmedFiles.value)
}
const writableWellboreIds=computed(()=>access.value.writeData?nodes.value.filter(n=>n.node_type==='WELLBORE'&&Number(n.well_group_id)===managementWellGroupId.value&&catalogNodeWritable(n)).map(n=>Number(n.wellbore_id)):[])
function canWriteTrajectory(row){return access.value.writeData&&writableWellboreIds.value.includes(Number(row.wellbore_id))}
function canUploadFileVersion(row){return catalogNodeWritable(selectedNode.value)&&catalogAccess(nodes.value.find(n=>Number(n.node_id)===Number(row.node_id)),permissions.value).upload}
function canRenameFile(row){return catalogNodeWritable(selectedNode.value)&&catalogAccess(nodes.value.find(n=>Number(n.node_id)===Number(row.node_id)),permissions.value).renameFile&&Number(row.source_well_group_id||managementWellGroupId.value)===managementWellGroupId.value}
const canLinkData=computed(()=>['PLAN','SURVEY'].includes(selectedNode.value?.node_type)&&trajectoryVersions.value.some(v=>v.trajectory_kind===(selectedNode.value.node_type==='PLAN'?'DESIGN':'ACTUAL')))
const editLocation=computed(()=>editTarget.value?nodePath(editTarget.value).slice(0,-1).map(nodeLabel).join(' / '):'')
const catalogBlockName=computed(()=>catalogTarget.value?.path.find(item=>item.node_type==='BLOCK')?.node_name||'')
const nameLabel=type=>({WELL:'井名',WELLBORE:'井眼名称',PLAN:'方案名称',SURVEY:'测斜资料名称',INBOX:'资料名称'}[type]||'名称')
const nodeStateLabel=value=>({ACTIVE:'启用',ARCHIVED:'已归档'}[value]||'—')
const parseStateLabel=value=>({PARSED:'已解析',REVIEW_REQUIRED:'待核对',FAILED:'解析失败',PENDING:'待解析',PARSING:'解析中'}[value]||'—')
function nodeLabel(node){
  const type=node?.node_type
  if(type==='WELL')return cleanSourceText(node.well_name||node.node_name)||`井 ${cleanSourceText(node.well_code||node.node_code)||'未命名'}`
  if(type==='WELLBORE'){
    const bore=cleanSourceText(node.wellbore_name||node.wellbore_code||node.node_name||node.node_code)
    return bore||'主井眼'
  }
  if(type==='PLAN')return cleanSourceText(node.node_name)||'设计方案'
  if(type==='SURVEY')return cleanSourceText(node.node_name)||'实钻测斜资料'
  if(type==='INBOX'&&['项目级资料','工程资料'].includes(node.node_name))return '井组资料'
  return cleanSourceText(node?.node_name)||nodeTypeLabels[type]||'工程节点'
}
function catalogDisplayFields(node){
  if(!node||!['BLOCK','WELL_GROUP'].includes(node.node_type))return []
  const well_group=node.node_type==='BLOCK'
  const value=(key,fallback='')=>node[key] ?? fallback
  return [
    {key:'name',label:well_group?'区块名称':'井组名称',value:nodeLabel(node)},
    {key:'code',label:well_group?'区块编码':'井组编码',value:node.node_code},
    {key:'province',label:'省份',value:value('province')},
    {key:'authorized_user',label:'授权用户',value:value('authorized_user')},
    {key:'operator_name',label:'施工单位',value:value('operator_name')},
    {key:'location',label:well_group?'区块位置':'井组位置',value:value('location')},
    {key:'structural_position',label:'所属构造',value:value('structural_position')},
    {key:'construction_status',label:'施工状态',value:catalogConstructionLabels[value('construction_status','UNPLANNED')]||value('construction_status')},
    {key:'enabled',label:'是否启用',value:String(value('enabled','1'))==='1'?'是':'否'},
    {key:'description',label:'说明',value:value('description')},
    {key:'status',label:'资料状态',value:nodeStateLabel(node.status)}
  ]
}
function wellDisplayFields(node){
  const value=(key,fallback='')=>node?.[key] ?? fallback
  const metadata=node?.well_metadata||{}
  return [
    {key:'name',label:'井名',value:nodeLabel(node)},
    {key:'code',label:'井号',value:node?.well_code||node?.node_code},
    {key:'well_type',label:'井型',value:value('well_type')},
    ...wellAdditionalFields.map(item=>({key:item.key,label:item.label,value:metadata[item.key]})),
    {key:'location',label:'井位置',value:value('well_location')||value('location')},
    {key:'province',label:'省份',value:metadata.province},
    {key:'coordinate_system',label:'井位坐标系',value:metadata.coordinate_system},
    {key:'wellhead_n',label:'井口纵坐标（m）',value:value('wellhead_n')},
    {key:'wellhead_e',label:'井口横坐标（m）',value:value('wellhead_e')},
    {key:'wellhead_tvd',label:'井口垂深（m）',value:value('wellhead_tvd')},
    {key:'magnetic_declination',label:'磁偏角（°）',value:value('magnetic_declination')},
    {key:'meridian_convergence',label:'子午线收敛角（°）',value:value('meridian_convergence')},
    {key:'operator_name',label:'作业单位',value:value('well_operator_name')||value('operator_name')},
    {key:'structural_position',label:'所属构造',value:value('well_structural_position')||value('structural_position')},
    {key:'well_status',label:'施工状态',value:wellboreStatusLabel({engineering_status:node?.well_status})},
    {key:'status',label:'资料状态',value:nodeStateLabel(node?.status)}
  ]
}
const wellAdditionalFields=[{key:'project_name',label:'项目名称'},{key:'engineer',label:'工程师'},{key:'well_category',label:'井别'},{key:'formation',label:'目的层位'},{key:'design_depth_m',label:'设计测深（m）',numeric:true},{key:'actual_depth_m',label:'实际测深（m）',numeric:true}]
const hiddenSourceRoots=['采气二厂煤岩气完井资料+设计（11口）','采气二厂煤岩气完井资料+设计(11口)','Volve数据集','well_control_iscwsa'];
function cleanSourceText(value){let text=String(value||'');for(const root of hiddenSourceRoots)text=text.replaceAll(root,'');text=text.replace(/^[/\\]+/,'').replaceAll('\\','/');return text}
const displayFileName=fileDisplayName
function displaySourcePath(row){const value=cleanSourceText(row?.source_path||'');return value.split('/').pop()||'来源文件'}
function trajectoryLabel(row){return [row?.block_name,row?.well_group_name,row?.well_name,row?.wellbore_name].map(cleanSourceText).filter(Boolean).join(' / ')||humanNodeLabel(row?.wellbore_name||row?.wellbore_code)}
function humanNodeLabel(value){return cleanSourceText(value)||'井眼'}
const treeData=computed(()=>{const visible=nodes.value.filter(n=>!['PLAN','SURVEY','INBOX'].includes(n.node_type));const rows=visible.map(n=>({...n,children:[]}));const map=new Map(rows.map(n=>[Number(n.node_id),n]));const roots=[];rows.forEach(n=>{if(n.parent_id&&Number(n.parent_id)!==Number(n.node_id)&&map.has(Number(n.parent_id)))map.get(Number(n.parent_id)).children.push(n);else roots.push(n)});return roots})
function nodePath(node){return catalogPath(node,nodes.value)}
const trajectoryWellbores=computed(()=>nodes.value.filter(n=>n.node_type==='WELLBORE').map(n=>{
  const path=nodePath(n),block=path.find(p=>p.node_type==='BLOCK'),well_group=path.find(p=>p.node_type==='WELL_GROUP'),well=path.find(p=>p.node_type==='WELL')
  return {...n,block_id:block?.block_id,block_name:block?nodeLabel(block):'',well_group_name:well_group?nodeLabel(well_group):'',well_name:well?nodeLabel(well):'',wellbore_name:nodeLabel(n)}
}))
const breadcrumbs=computed(()=>nodePath(selectedNode.value));const message=e=>e?.response?.data?.msg||e?.message||'操作失败'
async function loadOptions(){
  try{
    const response=await listAccounts({pageNum:1,pageSize:100,status:'0'})
    userOptions.value=(response?.rows||[]).map(item=>({value:item.loginName,label:item.userName?`${item.userName}（${item.loginName}）`:item.loginName})).filter(item=>item.value)
  }catch{userOptions.value=[]}
}
watch(treeKeyword,v=>treeRef.value?.filter(v));onMounted(()=>{loadOptions();load()})
function iconFor(type){return {BLOCK:'MapLocation',WELL_GROUP:'Location',INBOX:'Folder',WELL:'OfficeBuilding',WELLBORE:'Connection',PLAN:'Document',SURVEY:'Tickets'}[type]||'Document'}function filterNode(v,d){return !v||`${d.node_name} ${d.node_code||''}`.toLowerCase().includes(v.toLowerCase())}
async function load(){loading.value=true;try{if(!wellGroups.value.length)await loadWellGroups({basicOnly:true});nodes.value=await catalogTree()||[];const visibleNodes=nodes.value.filter(n=>!['PLAN','SURVEY','INBOX'].includes(n.node_type));const active=wellGroups.value.find(p=>Number(p.well_group_id)===Number(wellGroupId.value));const current=visibleNodes.find(n=>Number(n.node_id)===Number(selectedNode.value?.node_id))||visibleNodes.find(n=>n.scope_type==='WELL_GROUP'&&Number(n.well_group_id)===Number(active?.well_group_id))||visibleNodes.find(n=>n.scope_type==='WELL_GROUP')||visibleNodes[0];if(current){selectedNode.value=current;if(!['basicData','targetData','designNodes','designDetails','surveyData','targetPoints','trajectoryParameters','files','children','formations','tools','mud_performance','drilling_logs','drilling_time','trainingDataset','borehole_diameters'].includes(activeTab.value))activeTab.value='basicData';await loadContents()}else{selectedNode.value=null;files.value=[];children.value=[];trajectoryVersions.value=[]}}catch(e){ElMessage.error(message(e))}finally{loading.value=false}}
let contentsRequest=0
async function loadContents(){
 const ticket=++contentsRequest,n=selectedNode.value;if(!n)return
 contentLoading.value=true;inlineDetail.value=null;sharedTrajectoryUncertainty.value=null;engineeringData.value={basic:{}};trainingRequest++;trainingLoading.value=false;trainingDataset.value={status:'',rows:[],total:0};total.value=0;fileSelection.value=[]
 try{
  if(n.node_type==='BLOCK'){
   children.value=nodes.value.filter(x=>Number(x.parent_id)===Number(n.node_id));files.value=[];trajectoryVersions.value=[]
   if(!managementWellGroupId.value){contentLoading.value=false;return}
  }
  const p=Number(n.well_group_id)||Number(managementWellGroupId.value);if(!p)return
  const r=await libraryNode(p,n.node_id,query);if(ticket!==contentsRequest)return
  files.value=r.files||[];fileSelection.value=[];children.value=nodes.value.filter(x=>Number(x.parent_id)===Number(n.node_id)&&childTypes.value.includes(x.node_type));trajectoryVersions.value=r.trajectoryVersions||[];total.value=r.total||0
  if(n.node_type==='WELLBORE'){
   const kind=activeTab.value==='surveyData'?'ACTUAL':(['designNodes','designDetails'].includes(activeTab.value)?'DESIGN':'')
   const current=trajectoryVersions.value.filter(x=>x.trajectory_kind===kind).sort((a,b)=>Number(b.is_current)-Number(a.is_current)||Number(b.version_no)-Number(a.version_no))[0]
   const [data,detail,uncertainty]=await Promise.all([engineeringTableData(p,n.wellbore_id,current?.survey_version_id),current?trajectoryVersion(p,current.survey_version_id):null,activeTab.value==='trajectoryParameters'?boreTrajectoryUncertainty(p,n.wellbore_id):null]);if(ticket!==contentsRequest)return
   engineeringData.value=data;inlineDetail.value=detail;sharedTrajectoryUncertainty.value=uncertainty
   if(activeTab.value==='trainingDataset')await loadTrainingDataset()
   if(['targetData','designNodes','designDetails'].includes(activeTab.value))await loadTargets()
   if(['targetPoints','surveyData'].includes(activeTab.value))await loadTargetPoints()
  }
 }catch(e){if(ticket===contentsRequest)ElMessage.error(message(e))}finally{if(ticket===contentsRequest)contentLoading.value=false}
}
let trainingRequest=0
async function loadTrainingDataset(generate=false){
 const p=managementWellGroupId.value,b=selectedNode.value?.wellbore_id;if(!p||!b)return
 const ticket=++trainingRequest;trainingLoading.value=true
 const current=()=>ticket===trainingRequest&&Number(b)===Number(selectedNode.value?.wellbore_id)
 try{const data=await (generate?generateEngineeringTrainingDataset:engineeringTrainingDataset)(p,b);if(current())trainingDataset.value=data||{status:'INSUFFICIENT_SURVEY',rows:[],total:0}}
 catch(e){if(current()){trainingDataset.value={status:'ERROR',rows:[],total:0};ElMessage.error(message(e))}}
 finally{if(current())trainingLoading.value=false}
}
function search(){query.pageNum=1;loadContents()}
let targetRequest=0,targetPointRequest=0
async function evaluateTargets(){
 const field=Number(managementWellGroupId.value),bore=Number(selectedNode.value?.wellbore_id),version=Number(targetEvaluationVersionId.value)
 if(!field||!bore||!version)return ElMessage.warning('请选择实测轨迹版本')
 targetEvaluationLoading.value=true;targetEvaluationRows.value=[]
 try{for(const target of targetRows.value.filter(row=>['CIRCLE','SPHERE','BOX','RECTANGLE'].includes(String(row.target_type).toUpperCase()))){const result=await evaluateTargetHit({well_group_id:field,wellbore_id:bore,survey_version_id:version,target_id:Number(target.target_id)});targetEvaluationRows.value.push({...result,target_name:target.target_name})}if(!targetEvaluationRows.value.length)ElMessage.warning('当前靶区没有支持评价的圆形靶或矩形靶');else ElMessage.success('靶区评价完成，结果已写入历史')}catch(e){ElMessage.error(message(e))}finally{targetEvaluationLoading.value=false}
}
function parseJsonValue(value){if(typeof value!=='string')return value||{};try{return JSON.parse(value)}catch{return {}}}
async function showTargetEvaluationHistory(){targetEvaluationHistoryOpen.value=true;targetEvaluationHistoryLoading.value=true;targetEvaluationHistory.value=[];try{const response=await taskHistory(Number(managementWellGroupId.value),'TARGET_HIT',Number(selectedNode.value?.wellbore_id),{pageNum:1,pageSize:50});const rows=(response?.data||response||{}).rows||[];const detailed=await Promise.all(rows.map(async row=>{try{const detail=await taskHistoryDetail(Number(managementWellGroupId.value),`TARGET_HIT:${row.record_id}`,Number(selectedNode.value?.wellbore_id));const snapshot=Array.isArray(detail?.snapshot)?detail.snapshot[0]:detail?.snapshot;return {...row,evaluation:parseJsonValue(snapshot?.result_json)}}catch{return row}}));targetEvaluationHistory.value=detailed}catch(e){ElMessage.error(message(e))}finally{targetEvaluationHistoryLoading.value=false}}
async function loadTargets(){const p=managementWellGroupId.value,b=selectedNode.value?.wellbore_id;if(!p||!b)return;const request=++targetRequest;targetLoading.value=true;try{const rows=await listTargets(p,b);if(request===targetRequest&&b===selectedNode.value?.wellbore_id)targetRows.value=rows||[]}catch(e){if(b===selectedNode.value?.wellbore_id){targetRows.value=[];ElMessage.error(message(e))}}finally{if(request===targetRequest)targetLoading.value=false}}
async function loadTargetPoints(){const p=managementWellGroupId.value,b=selectedNode.value?.wellbore_id;if(!p||!b)return;const request=++targetPointRequest;targetPointLoading.value=true;try{if(!actualVersions.value.some(v=>Number(v.survey_version_id)===Number(targetPointVersionId.value)))targetPointVersionId.value=actualVersions.value.find(v=>Number(v.is_current))?.survey_version_id||actualVersions.value[0]?.survey_version_id||null;const version=targetPointVersionId.value,rows=version?await listTrajectoryTargetPoints(p,b,version):[];if(request===targetPointRequest&&b===selectedNode.value?.wellbore_id)targetPointRows.value=rows||[]}catch(e){if(b===selectedNode.value?.wellbore_id){targetPointRows.value=[];ElMessage.error(message(e))}}finally{if(request===targetPointRequest)targetPointLoading.value=false}}

function formatStationValue(value){if(value==null||value==='')return '—';if(typeof value==='string'&&!/^[-+]?\d+(\.\d+)?$/.test(value))return value;const n=Number(value);return Number.isFinite(n)?n.toFixed(3):String(value)}
const canEditInlineTrajectory=computed(()=>{if(!inlineDetail.value||!selectedNode.value?.wellbore_id)return false;const status=selectedNode.value.engineering_status;const allowed=inlineDetail.value.trajectory_kind==='ACTUAL'?['DRILLING','SUSPENDED'].includes(status):['UNPLANNED','PLANNED','DRILLING','SUSPENDED'].includes(status);return canWriteTrajectory({wellbore_id:selectedNode.value.wellbore_id})&&allowed})
const trajectoryDownloadFormats=[{value:'SOURCE',label:'原格式'},{value:'csv',label:'CSV'},{value:'xlsx',label:'Excel'},{value:'witsml141',label:'WITSML 1.4.1.1'},{value:'witsml20',label:'WITSML 2.0'},{value:'las',label:'LAS 2.0'},{value:'sqlite',label:'SQLite'},{value:'sqlserver',label:'SQL Server'},{value:'wits0',label:'WITS Level 0'},{value:'wits1',label:'WITS Level 1（LIS）'},{value:'wbp',label:'COMPASS / Landmark WBP'},{value:'csv:COMPASS',label:'COMPASS CSV'},{value:'csv:DRILLPLAN',label:'DRILLPLAN CSV'},{value:'csv:LANDMARK',label:'LANDMARK CSV'},{value:'csv:WELLPLAN',label:'WellPlan CSV'}]
async function exportCurrentTrajectory(choice='SOURCE'){const row=displayedTrajectoryVersions.value.find(v=>Number(v.survey_version_id)===Number(inlineDetail.value?.survey_version_id))||displayedTrajectoryVersions.value.find(v=>Number(v.is_current))||displayedTrajectoryVersions.value[0];if(row){const role=inlineDetail.value?.reference?.engineering_table_role||'SOURCE';const [format,schema='CANONICAL']=String(choice).split(':');await exportSource(row,'PATCHED',format,schema)}}
function showCurrentTrajectoryVisual(){const row=displayedTrajectoryVersions.value.find(v=>Number(v.is_current))||displayedTrajectoryVersions.value[0];if(row)catalogData.value?.show(row,{visualOnly:true})}
async function openWellboreFiles(){filesOpen.value=true;const previous=activeTab.value;activeTab.value='files';await loadContents();activeTab.value=previous}
function showFiles(){filesOpen.value=true}
function editTargetPoint(row){targetPointEdit.value={...row};targetPointOpen.value=true}
async function saveTargetPoint(){if(!targetPointEdit.value)return;targetPointSaving.value=true;try{await saveTargetPointRecord(targetPointEdit.value,{versionId:targetPointVersionId.value,targetNo:targetPointEdit.value.target_no,md:targetPointEdit.value.md,inclination:targetPointEdit.value.inclination,azimuth:targetPointEdit.value.azimuth,tvd:targetPointEdit.value.tvd,north:targetPointEdit.value.north,east:targetPointEdit.value.east,closure_distance:targetPointEdit.value.closure_distance,closure_azimuth:targetPointEdit.value.closure_azimuth,offset:targetPointEdit.value.offset,longitudinal_offset:targetPointEdit.value.longitudinal_offset,lateral_offset:targetPointEdit.value.lateral_offset,remark:targetPointEdit.value.remark});targetPointOpen.value=false;await loadTargetPoints();ElMessage.success('入靶数据已保存')}catch(e){ElMessage.error(message(e))}finally{targetPointSaving.value=false}}
async function deleteTargetPoint(row){try{await ElMessageBox.confirm(`确定删除入靶数据“${row.target_no}”？`,'删除入靶数据',{type:'warning'});await archiveTrajectoryTargetPoint(managementWellGroupId.value,selectedNode.value.wellbore_id,row.target_point_id,targetPointVersionId.value);await loadTargetPoints();ElMessage.success('入靶数据已删除')}catch(e){if(e!=='cancel')ElMessage.error(message(e))}}
function geometryObject(row){let value=row?.geometry;try{if(typeof value==='string')value=JSON.parse(value)}catch{value={}};return value||{}}
function targetNumber(value){return value==null||value===''?null:Number(value)}
function openTargetDialog(row=null){const g=geometryObject(row),shape={...g,...g.geometry,...(typeof g.shape==='object'?g.shape:{})},t=typeof row?.tolerance==='string'?JSON.parse(row.tolerance||'{}'):row?.tolerance||{};const raw=String(shape.type||g.shape||row?.target_type||'CIRCLE').toUpperCase();const type=/BOX|RECT|盒|长方体/.test(raw)?'BOX':/SPHERE|球/.test(raw)?'SPHERE':/无约束|POINT/.test(raw)?'POINT':raw==='ELLIPSE'?null:'CIRCLE';targetEditId.value=row?.target_id||null;Object.assign(targetForm,{name:row?.target_name||'',type,elevation:targetNumber(g.elevation),north:targetNumber(g.north),east:targetNumber(g.east),tvd:targetNumber(g.tvd),radius:targetNumber(shape.radius_m??shape.radius??t.radius),longitudinalTolerance:targetNumber(shape.longitudinal_tolerance_m??(shape.length_m??shape.length)/2),lateralTolerance:targetNumber(shape.lateral_tolerance_m??(shape.width_m??shape.width)/2),verticalTolerance:targetNumber(shape.vertical_tolerance_m??(shape.height_m??shape.height)/2),axisAzimuth:Number(shape.axis_azimuth_deg||0),dipAngle:Number(shape.dip_angle||0),dipDirection:Number(shape.dip_direction||0),remark:g.remark||''});targetOpen.value=true}
async function saveTarget(){if(!targetForm.name.trim())return ElMessage.warning('请输入靶区名称');let geometry;try{geometry=targetGeometry(targetForm)}catch(e){return ElMessage.warning(e.message)}const tolerance=targetForm.type==='BOX'?{longitudinal_tolerance_m:targetForm.longitudinalTolerance,lateral_tolerance_m:targetForm.lateralTolerance,vertical_tolerance_m:targetForm.verticalTolerance}:targetForm.type==='POINT'?{}:{radius:targetForm.radius};targetSaving.value=true;try{const body={name:targetForm.name.trim(),type:targetForm.type,geometry,tolerance};if(targetEditId.value)await updateTarget(managementWellGroupId.value,targetEditId.value,body);else await createTarget(managementWellGroupId.value,selectedNode.value.wellbore_id,body);targetOpen.value=false;await loadTargets();ElMessage.success('靶区数据已保存')}catch(e){ElMessage.error(message(e))}finally{targetSaving.value=false}}
async function commandTarget(command,row){if(command==='edit')return openTargetDialog(row);if(command==='delete'){try{await ElMessageBox.confirm(`确定删除“${row.target_name}”？`,'删除靶区',{type:'warning'});await archiveTarget(managementWellGroupId.value,row.target_id);await loadTargets();ElMessage.success('靶区已删除')}catch(e){if(e!=='cancel')ElMessage.error(message(e))}}}
async function commandTrajectory(command,row){if(command==='data'||command==='visual')return showTrajectoryVersion(row);if(command==='original')return exportSource(row,'ORIGINAL');if(command==='source')return exportSource(row,'PATCHED');if(command==='current')return activateTrajectory(row);if(command==='edit')return catalogData.value?.openDesignEditor(row)}
function commandFile(command,row){if(command==='rename')return editFileDisplayName(managementWellGroupId.value,row,loadContents);if(command==='export')return download(row);if(command==='preview')return showSourceContent(row);if(command==='status')return changeFileStatus(row);if(command==='delete')return deleteFile(row)}
async function exportSelectedFiles(){
  const rows=fileSelection.value.filter(row=>row?.source_id)
  if(!rows.length)return ElMessage.warning('请先选择要导出的文件')
  if(rows.length===1)return download(rows[0])
  if(!managementWellGroupId.value||!selectedNode.value?.node_id)return ElMessage.error('当前工程层级缺少可用井组，无法批量导出')
  try{
    const blob=await exportLibraryFiles(managementWellGroupId.value,selectedNode.value.node_id,rows.map(row=>row.source_id))
    const levelName=String(nodeLabel(selectedNode.value)||'工程项目').replace(/[\\/:*?"<>|]/g,'_').trim()||'工程项目'
    downloadBlob(blob,`${levelName}_工程资料.zip`)
  }catch(e){ElMessage.error(message(e))}
}
async function changeFileStatus(row){fileStatusRow.value=row;fileStatus.value=row.file_usage_state||'ACTIVE';fileStatusOpen.value=true}
async function saveFileStatus(){try{const impact=await engineeringFileImpact(managementWellGroupId.value,fileStatusRow.value.document_id,fileStatusRow.value.document_file_id);if(fileStatus.value!=='ACTIVE'&&impact.blocked){await ElMessageBox.alert(impact.reason,'无法修改状态',{type:'warning'});return}await updateLibraryFileStatus(managementWellGroupId.value,fileStatusRow.value.document_id,fileStatus.value,fileStatusRow.value.document_file_id);fileStatusOpen.value=false;await loadContents();ElMessage.success('文件状态已修改')}catch(e){ElMessage.error(message(e))}}
async function deleteFile(row){return deleteFiles([row])}
async function deleteFiles(selected=fileSelection.value){
  if(fileDeleting.value)return
  const rows=[...selected].map(row=>({...row,deleteGroup:Number(row.source_well_group_id||managementWellGroupId.value)}));if(!rows.length)return
  const nodeId=selectedNode.value?.node_id
  fileDeleting.value=true
  let deleted=0
  try{
    for(const row of rows){
      if(!canRemoveFile(row))throw Error('没有文件删除权限')
      const group=row.deleteGroup
      const impact=await engineeringFileImpact(group,row.document_id,row.document_file_id)
      if(impact.blocked){await ElMessageBox.alert(`${displayFileName(row)}：${impact.reason}`,'无法删除文件',{type:'warning'});return}
    }
    await ElMessageBox.confirm(rows.length===1?`删除“${displayFileName(rows[0])}”第${rows[0].edition_no}版？`:`删除所选 ${rows.length} 个文件？`,'删除文件',{type:'warning'})
    for(const row of rows){await deleteEngineeringDocument(row.deleteGroup,row.document_id,row.document_file_id);deleted++}
    ElMessage.success(`已删除 ${deleted} 个文件`)
  }catch(e){if(!['cancel','close'].includes(e))ElMessage.error(`${deleted?`已删除 ${deleted} 个文件；`:''}${message(e)}`)}
  finally{
    fileDeleting.value=false
    if(deleted&&selectedNode.value?.node_id===nodeId){fileSelection.value=[];query.pageNum=1;await loadContents()}
  }
}
async function selectNode(n){
  selectedNode.value=n;fileSelection.value=[];query.pageNum=1;query.keyword='';query.role='';query.trajectoryKind='';targetPointVersionId.value=null;targetPointRows.value=[]
  activeTab.value=['BLOCK','WELL_GROUP','WELL','WELLBORE'].includes(n.node_type)?'basicData':'files'
  files.value=[];children.value=[];trajectoryVersions.value=[]
  await nextTick();treeRef.value?.setCurrentKey(n.node_id)
  await loadContents()
}
function selectChild(row){return selectNode(nodes.value.find(n=>Number(n.node_id)===Number(row.node_id))||row)}
function openNodeDialog(type){
  try{
    const target=catalogCreationTarget(selectedNode.value,nodes.value,typeof type==='string'?type:childTypes.value[0])
    if(target.nodeType==='WELL_GROUP'){
      catalogTarget.value=target;catalogMode.value='create';catalogType.value='well_group'
      Object.assign(catalogForm,emptyCatalogForm());catalogOpen.value=true;return
    }
    nodeTarget.value=target
    Object.assign(nodeForm,{nodeType:target.nodeType,name:'',code:'',parentId:target.parentId,wellGroupId:target.wellGroupId,parentWellboreId:null,entityKind:'WELL',engineeringStatus:''})
    nodeOpen.value=true
  }catch(e){ElMessage.warning(message(e))}
}
function openBlockDialog(){catalogTarget.value=null;catalogMode.value='create';catalogType.value='block';Object.assign(catalogForm,emptyCatalogForm());catalogOpen.value=true}
async function saveNode(){
  if(saving.value)return
  if(nodeForm.nodeType==='WELLBORE'&&!statusLabels[nodeForm.engineeringStatus])return ElMessage.warning('请选择井眼状态')
  if(!nodeForm.name.trim())return ElMessage.warning(`请输入${nameLabel(nodeForm.nodeType)}`)
  const target=nodeTarget.value
  if(!target?.wellGroupId||!target.parentId)return ElMessage.warning('请重新选择所属工程目录')
  saving.value=true
  try{
    const payload={...nodeForm,name:nodeForm.name.trim(),wellGroupId:target.wellGroupId,parentId:target.parentId,nodeType:target.nodeType}
    if(target.nodeType!=='WELLBORE')delete payload.engineeringStatus
    const created=await createLibraryNode(target.wellGroupId,payload)
    nodeOpen.value=false;await load();const row=nodes.value.find(n=>Number(n.node_id)===Number(created.node_id));if(row)await selectNode(row)
    ElMessage.success(`${nodeTypeLabels[target.nodeType]}已新增`)
  }catch(e){ElMessage.error(message(e))}finally{saving.value=false}
}
function openEditDialog(){
  const n=selectedNode.value;if(!n)return
  if(['BLOCK','WELL_GROUP'].includes(n.node_type)){
    catalogTarget.value={node:{...n},path:nodePath(n).map(item=>({...item}))};catalogMode.value='edit';catalogType.value=n.node_type==='BLOCK'?'block':'well_group'
    Object.assign(catalogForm,{...emptyCatalogForm(),code:n.node_code||'',name:n.node_name||'',province:n.province||'',authorizedUser:n.authorized_user||'',location:n.location||'',operatorName:n.operator_name||'',structuralPosition:n.structural_position||'',constructionStatus:n.construction_status||'UNPLANNED',enabled:n.enabled==null?'1':String(n.enabled),description:n.description||''});catalogOpen.value=true;return
  }
  editTarget.value={...n};Object.assign(editForm,{wellMetadata:{...(n.well_metadata||{})},name:nodeLabel(n),code:n.node_code||n.wellbore_code||'',status:n.status,expectedVersion:n.row_version,engineeringStatus:statusLabels[selectionStatus(n)]?selectionStatus(n):'',wellType:n.well_type||'',location:n.well_location||n.location||'',province:n.well_metadata?.province||'',coordinateSystem:n.well_metadata?.coordinate_system||'LOCAL_ENU',wellheadN:n.wellhead_n??null,wellheadE:n.wellhead_e??null,wellheadTvd:n.wellhead_tvd??null,magneticDeclination:n.magnetic_declination??null,meridianConvergence:n.meridian_convergence??null,operatorName:n.well_operator_name||n.operator_name||'',structuralPosition:n.well_structural_position||n.structural_position||''});editOpen.value=true
}
async function saveEdit(){
  if(saving.value||!editTarget.value)return
  if(editTarget.value.node_type==='WELLBORE'&&!statusLabels[editForm.engineeringStatus])return ElMessage.warning('请选择井眼状态')
  if(!editForm.name.trim())return ElMessage.warning('请输入名称')
  saving.value=true
  try{
    const target=editTarget.value
    let payload
    if(target.node_type==='WELL'){
      payload={wellMetadata:editForm.wellMetadata,name:editForm.name,status:editForm.status,expectedVersion:editForm.expectedVersion,wellType:editForm.wellType,location:editForm.location,province:editForm.province,coordinateSystem:editForm.coordinateSystem,wellheadN:editForm.wellheadN,wellheadE:editForm.wellheadE,wellheadTvd:editForm.wellheadTvd,magneticDeclination:editForm.magneticDeclination,meridianConvergence:editForm.meridianConvergence,operatorName:editForm.operatorName,structuralPosition:editForm.structuralPosition}
    }else{
      const {engineeringStatus,code,...rest}=editForm
      payload=rest
      if(target.node_type==='WELLBORE')payload.code=code
      if(target.node_type==='WELLBORE')payload.engineeringStatus=engineeringStatus
    }
    const {engineeringStatus,code}=editForm
    if(target.node_type==='WELLBORE'&&!code?.trim())return ElMessage.warning('请输入井眼编码')
    await updateLibraryNode(target.well_group_id,target.node_id,payload);editOpen.value=false;await load();ElMessage.success('已保存')
  }catch(e){ElMessage.error(message(e))}finally{saving.value=false}
}
async function saveCatalog(){
  if(saving.value)return
  const required=[['code','编码'],['name',catalogType.value==='block'?'区块名称':'井组名称'],['province','省份'],['authorizedUser','授权用户']]
  const missing=required.find(([key])=>String(catalogForm[key]??'').trim()==='')
  if(missing)return ElMessage.warning(`请填写${missing[1]}`)
  saving.value=true
  try{
    const target=catalogTarget.value,n=target?.node
    const payload={location:catalogForm.location,operatorName:catalogForm.operatorName,structuralPosition:catalogForm.structuralPosition,description:catalogForm.description,province:catalogForm.province,authorizedUser:catalogForm.authorizedUser,constructionStatus:catalogForm.constructionStatus,enabled:catalogForm.enabled}
    if(catalogMode.value==='create'){
      if(catalogType.value==='block')await createDrillingBlock({blockCode:catalogForm.code,blockName:catalogForm.name,...payload})
      else {if(!target?.blockId)throw new Error('请先选择所属区块');await createDrillingWellGroup({blockId:target.blockId,wellGroupCode:catalogForm.code,wellGroupName:catalogForm.name,...payload})}
    }else if(catalogType.value==='block')await updateDrillingBlock(n.block_id,{blockName:catalogForm.name,...payload})
    else await updateDrillingWellGroup(n.well_group_id,{wellGroupName:catalogForm.name,...payload})
    catalogOpen.value=false;await loadWellGroups({basicOnly:true});await load();ElMessage.success('已保存')
  }catch(e){ElMessage.error(message(e))}finally{saving.value=false}
}
async function deleteNode(row){
  if(!canDeleteNode(row))return
  try{const impact=await libraryDeleteImpact(Number(row.well_group_id),Number(row.node_id));if(impact.blocked)throw new Error(impact.blockReason||'该工程节点禁止删除');await ElMessageBox.confirm(`删除“${nodeLabel(row)}”将隐藏 ${impact.descendantCount||0} 个下级节点、${impact.wellCount||0} 口井及其文件、轨迹和关联数据；原始文件仍保留在归档中。是否继续？`,'删除工程节点',{type:'warning',confirmButtonText:'删除',cancelButtonText:'取消'});await archiveLibraryNode(Number(row.well_group_id),Number(row.node_id));await load();ElMessage.success('工程节点已删除')}catch(e){if(e!=='cancel')ElMessage.error(message(e))}
}
async function deleteSelectedNode(){
  const n=selectedNode.value;if(!n)return
  try{
    let impact={descendantCount:0,wellCount:0,blocked:false,blockReason:''};if(n.node_type==='WELLBORE'||n.node_type==='WELL'||n.node_type==='PLAN'||n.node_type==='SURVEY')impact=await libraryDeleteImpact(Number(n.well_group_id),Number(n.node_id));if(impact.blocked)throw new Error(impact.blockReason);await ElMessageBox.confirm(`删除“${nodeLabel(n)}”将隐藏 ${impact.descendantCount||0} 个下级节点、${impact.wellCount||0} 口井及其文件、轨迹和关联数据；原始文件仍保留在归档中。是否继续？`,'删除工程项目',{type:'warning',confirmButtonText:'删除',cancelButtonText:'取消'})
    if(n.node_type==='BLOCK')await archiveDrillingBlock(n.block_id)
    else if(n.node_type==='WELL_GROUP')await archiveDrillingWellGroup(n.well_group_id)
    else await archiveLibraryNode(Number(n.well_group_id),Number(n.node_id))
    selectedNode.value=null;await loadWellGroups({basicOnly:true});await load();ElMessage.success('工程项目已删除')
  }catch(e){if(e!=='cancel')ElMessage.error(message(e))}
}
const uploadNodes=computed(()=>nodes.value.map(node=>({...node,label:nodeLabel(node),engineering_path:nodePath(node).map(nodeLabel).join(' / ')})))
async function sourcesUploaded(rows){
  if(!rows.length)return
  const target=rows[0].target
  const targetWellGroupId=Number(rows[0].source_well_group_id || rows[0].well_group_id || target?.well_group_id || managementWellGroupId.value || wellGroupId.value)
  nodes.value=await catalogTree()||[]
  selectedNode.value=nodes.value.find(n=>Number(n.node_id)===Number(target?.node_id))||target
  activeTab.value='files';query.pageNum=1;query.keyword=''
  await loadContents();reviewWellGroupId.value=targetWellGroupId;await nextTick();try{const key='drilling.lastImportTimings',timing=JSON.parse(localStorage.getItem(key)||'null');if(timing?.completed_at){timing.data_refresh_render_ms=Date.now()-new Date(timing.completed_at).getTime();timing.selection_to_data_display_ms=Date.now()-new Date(timing.started_at).getTime();lastImportTimingsJson.value=JSON.stringify(timing);localStorage.setItem(key,lastImportTimingsJson.value)}}catch(_){}
}
async function showFileHistory(row){try{fileHistory.value=await libraryDocumentHistory(managementWellGroupId.value,row.document_id)||[];fileHistoryOpen.value=true}catch(e){ElMessage.error(message(e))}}




function fileStateLabel(value){return {DRAFT:'草稿',ACTIVE:'启用',FORBIDDEN:'禁用',HISTORICAL:'历史版本',WITHDRAWN:'已撤回',UNASSIGNED:'未指定'}[value]||'—'}
const fileFormatLabel=value=>({text:'TXT',xml:'XML',witsml:'WITSML',edm:'EDM XML'}[value]||String(value||'—').toUpperCase())
const fileReasonOpen=ref(false),fileReason=ref('')
function showFileReason(row){fileReason.value=row.file_revision_reason||'未记录修订原因';fileReasonOpen.value=true}
function trajectoryKindLabel(value){return {DESIGN:'设计轨道',ACTUAL:'实钻测斜'}[value]||'—'}
function phaseLabel(value){return {PLAN:'设计',DESIGN:'设计',ACTUAL:'实钻',PROTOTYPE:'方案草稿',DOCUMENT:'工程资料'}[value]||value||'—'}
function numberText(value){return value==null?'—':Number(value).toFixed(2)}
function showTrajectoryVersion(row){catalogData.value.show(row)}
function showTrajectoryParameters(){const bore=Number(selectedNode.value?.wellbore_id);if(bore)trajectoryParametersDialog.value?.show(bore,currentTrajectoryVersionId.value)}
async function loadTrajectoryParameters(){await loadContents()}
function canPatchSource(row){const name=String(row.original_name||'').toLowerCase();return /\.(xlsx|xlsm|xls|docx|csv|tsv|txt|asc|dat|mwd|survey|xml|witsml)$/.test(name)||!name.includes('.')}
function trajectoryExportName(row){const original=String(row.original_name||'trajectory');const dot=original.lastIndexOf('.');const suffix=dot>0&&dot<original.length-1?original.slice(dot):'';const well=String(row.well_name||row.wellbore_name||row.wellbore_code||'井眼').replace(/[\\/:*?"<>|]/g,'_');const type=row.trajectory_kind==='DESIGN'?'设计方案':'实测测斜';return `${well}_${type}_${row.version_no||1}${suffix}`}
async function exportSource(row,mode,format='SOURCE',schema='CANONICAL'){try{const blob=await exportTrajectorySource(managementWellGroupId.value,row.survey_version_id,mode,activeTab.value,format,schema);const extension={csv:'csv',xlsx:'xlsx',witsml141:'xml',witsml20:'xml',las:'las',sqlite:'sqlite',sqlserver:'sql',wits0:'wits',wits1:'lis',wbp:'wbp'}[format];const original=trajectoryExportName(row);const name=extension?`${String(row.well_name||selectedNode.value?.well_name||row.wellbore_name||'井').replace(/[\\/:*?"<>|]/g,'_')}_${row.trajectory_kind==='DESIGN'?'设计方案':'实测测斜'}_${row.version_no||1}.${extension}`:original;downloadBlob(blob,name)}catch(e){ElMessage.error(message(e))}}
function showSourceContent(row){sourceOriginalPreview.value?.show(row)}
async function activateTrajectory(row){
  if(!canWriteTrajectory(row))return
  const targetWellGroupId=managementWellGroupId.value,versionId=row.survey_version_id
  const previous=trajectoryVersions.value.find(v=>Number(v.wellbore_id)===Number(row.wellbore_id)&&v.trajectory_kind===row.trajectory_kind&&Number(v.is_current))?.survey_version_id||null
  try{
    await ElMessageBox.confirm(`将 v${row.version_no} 设为该井眼的当前${row.trajectory_kind==='DESIGN'?'设计':'实测'}版本？`,'版本发布确认')
    await activateTrajectoryVersion(targetWellGroupId,versionId,previous)
    await loadContents();ElMessage.success('当前数据版本已更新')
  }catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(message(e))}
}
async function download(row){try{downloadBlob(await downloadSourceOriginal(row.source_well_group_id||managementWellGroupId.value,row.source_id),row.original_name)}catch(e){ElMessage.error(message(e))}}
</script>
<style scoped>
.well-edit-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));column-gap:24px}.well-edit-form .edit-location{grid-column:1/-1}.well-edit-form :deep(.el-input-number),.well-edit-form :deep(.el-select){width:100%}
.inline-trajectory-table{margin:0 0 18px;border:1px solid var(--el-border-color-light);padding:10px;background:var(--el-bg-color)}.inline-table-title{font-size:13px;font-weight:600;color:var(--el-text-color-primary);margin-bottom:8px}
.library-page{min-height:650px}.library-layout{display:grid;grid-template-columns:280px minmax(0,1fr);min-height:620px;border:1px solid var(--el-border-color-light);background:var(--el-bg-color)}
.library-tree-panel{border-right:1px solid var(--el-border-color-light);padding:14px;overflow:auto;max-height:max(480px,calc(100vh - 190px))}
.tree-title{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:12px;color:var(--el-text-color-primary);font-weight:600}.tree-title>span{white-space:nowrap}.tree-title .el-input{flex-basis:100%}
.tree-node{display:flex;align-items:center;gap:6px;min-width:0;font-size:13px}.tree-node>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.library-content{padding:18px;min-width:0;overflow-x:hidden}.content-heading{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:16px;min-width:0}.content-heading :deep(.el-breadcrumb){line-height:1.8;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.content-heading :deep(.el-breadcrumb__item){float:none;display:inline}
.basic-data-summary{margin-bottom:18px}.basic-data-title{margin:18px 0 10px;color:var(--el-text-color-primary);font-size:14px}
.wellbore-public-meta{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:12px;margin:0 0 12px}.wellbore-public-meta :deep(.el-descriptions){min-width:0}.wellbore-public-meta :deep(.el-descriptions__label){white-space:nowrap}.wellbore-public-meta :deep(.el-descriptions__content){word-break:break-word}.wellbore-public-actions{display:flex;gap:8px;white-space:nowrap}.wellbore-public-actions .el-button{min-width:112px}
.node-actions{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;flex-shrink:0}.library-tabs{margin-bottom:12px;min-width:0;overflow:visible}.library-tabs :deep(.el-tabs__nav-wrap){overflow-x:auto;overflow-y:hidden}.library-tabs :deep(.el-tabs__nav){min-width:max-content}.library-tabs :deep(.el-tabs__item){height:42px;padding:0 14px;font-size:14px;white-space:nowrap}.content-section{min-width:0;overflow-x:auto}.content-section :deep(.appendix-table){min-width:760px}.content-section :deep(.el-table){min-width:760px}
.dataset-status{margin-left:16px;color:var(--el-text-color-secondary);font-size:13px}
.attachment-location{margin-bottom:16px;line-height:1.7;color:var(--el-text-color-regular)}
.section-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px;min-width:0}.section-toolbar .el-form{margin-bottom:0}.section-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap}.basic-toolbar{justify-content:flex-end}.file-toolbar{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start}.file-filters{display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0}.file-filters :deep(.el-form-item){margin:0}.file-filters :deep(.el-input){width:240px}.file-filters :deep(.el-select){width:150px}.library-content :deep(.el-table){width:100%}.library-content :deep(.el-table th){background:var(--el-fill-color-light);font-weight:600}.library-content :deep(.el-table th),.library-content :deep(.el-table td){padding:8px 10px}.library-content :deep(.el-button){min-height:32px}.library-content :deep(.el-table .el-button){min-height:28px;padding:4px 6px}
@media(max-width:1200px){.file-toolbar{grid-template-columns:1fr}.file-toolbar .section-actions{justify-content:flex-start;padding-top:4px}}
@media(max-width:1100px){.content-heading,.section-toolbar{align-items:flex-start;flex-wrap:wrap}.section-actions{padding-bottom:4px}.wellbore-public-meta{grid-template-columns:1fr}.wellbore-public-actions{justify-content:flex-start}}
@media(max-width:900px){.library-layout{grid-template-columns:1fr}.library-tree-panel{max-height:260px;border-right:0;border-bottom:1px solid var(--el-border-color-light)}.library-content{padding:12px}.node-actions{justify-content:flex-start}.file-filters :deep(.el-input){width:min(100%,260px)}.file-filters :deep(.el-form-item){max-width:100%}.content-section :deep(.appendix-table),.content-section :deep(.el-table){min-width:680px}}
@media(max-width:600px){.library-content{padding:10px}.content-heading{gap:8px}.content-heading :deep(.el-breadcrumb){white-space:normal;overflow:visible}.file-filters{width:100%}.file-filters :deep(.el-form-item){width:100%}.file-filters :deep(.el-input),.file-filters :deep(.el-select){width:100%}.section-actions .el-button{flex:1}.wellbore-public-actions .el-button{width:100%}}
</style>
