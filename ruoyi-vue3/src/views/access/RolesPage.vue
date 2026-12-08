<template>
  <div class="app-container">
    <h1 class="sr-only">角色与数据权限</h1>
    <el-tabs v-model="activeTab">
      <el-tab-pane label="角色与权限配置" name="roles">
        <el-form :inline="true" v-show="showSearch" label-width="68px">
          <el-form-item label="角色名称">
            <el-input v-model="query.name" placeholder="请输入角色名称" clearable style="width:220px" />
          </el-form-item>
          <el-form-item label="权限字符">
            <el-input v-model="query.key" placeholder="请输入权限字符" clearable style="width:220px" />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="query.status" placeholder="角色状态" clearable style="width:160px">
              <el-option label="正常" value="0" />
              <el-option label="停用" value="1" />
            </el-select>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" icon="Search" @click="load">搜索</el-button>
            <el-button icon="Refresh" @click="resetQuery">重置</el-button>
          </el-form-item>
        </el-form>

        <el-row :gutter="10" class="mb8">
          <el-col :span="1.5">
            <el-button type="primary" plain icon="Plus" @click="open()">新增</el-button>
          </el-col>
          <el-col :span="1.5">
            <el-button type="success" plain icon="Edit" :disabled="selected.length!==1 || selected[0]?.accountTier==='ADMIN'" @click="open(selected[0])">修改</el-button>
          </el-col>
          <el-col :span="1.5">
            <el-button type="danger" plain icon="Delete" :disabled="!selected.length || selected.some(x=>x.builtin)" @click="removeSelected">删除</el-button>
          </el-col>
          <right-toolbar v-model:showSearch="showSearch" @queryTable="load" />
        </el-row>

        <el-table :data="filteredRows" v-loading="loading" @selection-change="selected=$event">
          <el-table-column type="selection" width="52" align="center" />
          <el-table-column prop="roleId" label="编号" width="80" />
          <el-table-column prop="roleName" label="角色名称" min-width="140" show-overflow-tooltip />
          <el-table-column prop="roleKey" label="权限字符" min-width="140" show-overflow-tooltip />
          <el-table-column label="所属等级" width="110">
            <template #default="{row}">{{ tierLabels[row.accountTier] }}</template>
          </el-table-column>
          <el-table-column label="功能范围" min-width="220" show-overflow-tooltip>
            <template #default="{row}">{{ row.allowedModules?.map(x => moduleLabels[x]).join('、') || '未授权' }}</template>
          </el-table-column>
          <el-table-column label="数据范围" min-width="150">
            <template #default="{row}">
              {{ row.accountTier==='ADMIN' ? '全部数据' : row.accountTier==='GUEST' ? '仅演示数据' : (scopeNames.find(x => x.dictValue===row.dataScope)?.dictLabel || scopeLabels[row.dataScope] || '—') }}
            </template>
          </el-table-column>
          <el-table-column label="授权工程节点" min-width="190">
            <template #default="{row}">
              <details v-if="row.accountTier==='ENGINEER' && row.dataScope==='6' && row.nodeKeys?.length">
                <summary>查看 {{ row.nodeKeys.length }} 个授权节点</summary>
                <ul><li v-for="key in row.nodeKeys" :key="key">{{ nodePaths.get(key) || '已失效的工程节点' }}</li></ul>
              </details>
              <span v-else>{{ scopeDescription(row) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="成员" min-width="120" show-overflow-tooltip>
            <template #default="{row}">{{ row.members?.join('、') || '—' }}</template>
          </el-table-column>
          <el-table-column label="状态" width="85" align="center">
            <template #default="{row}">
              <el-switch :model-value="row.status" active-value="0" inactive-value="1" :disabled="row.builtin" @change="value => changeStatus(row, value)" />
            </template>
          </el-table-column>
          <el-table-column label="操作" width="130" align="center" class-name="small-padding fixed-width">
            <template #default="{row}">
              <el-tooltip content="编辑功能与数据权限" placement="top">
                <el-button link type="primary" icon="Edit" aria-label="编辑权限" :disabled="row.accountTier==='ADMIN'" @click="open(row)" />
              </el-tooltip>
              <el-tooltip content="删除" placement="top">
                <el-button link type="primary" icon="Delete" aria-label="删除" :disabled="row.builtin" @click="remove(row)" />
              </el-tooltip>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="井场部门与负责人" name="fields">
        <el-form inline v-show="showSearch">
          <el-form-item label="井场名称">
            <el-input v-model="fieldKeyword" placeholder="请输入井场名称" clearable />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" icon="Search" @click="load">搜索</el-button>
            <el-button icon="Refresh" @click="fieldKeyword='';load()">重置</el-button>
          </el-form-item>
        </el-form>
        <el-row class="mb8"><right-toolbar v-model:showSearch="showSearch" @queryTable="load" /></el-row>
        <el-table :data="filteredFields" v-loading="loading">
          <el-table-column prop="fieldName" label="井场名称" min-width="180" show-overflow-tooltip />
          <el-table-column label="所属部门" min-width="150">
            <template #default="{row}">{{ row.deptName || '未分配' }}</template>
          </el-table-column>
          <el-table-column label="负责人" min-width="150">
            <template #default="{row}">{{ row.ownerName || '未分配' }}</template>
          </el-table-column>
          <el-table-column label="操作" width="130">
            <template #default="{row}">
              <el-button link type="primary" icon="Edit" @click="openField(row)">修改归属</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="用户实际数据范围" name="users" lazy>
        <UserScopePage />
      </el-tab-pane>
    </el-tabs>

    <el-dialog v-model="visible" :title="form.roleId?'编辑角色与数据权限':'新增角色'" width="660px" class="access-dialog" append-to-body :close-on-click-modal="false" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-width="120px">
        <el-form-item label="角色名称" prop="roleName"><el-input v-model="form.roleName" maxlength="30" /></el-form-item>
        <el-form-item label="权限标识" prop="roleKey"><el-input v-model="form.roleKey" :disabled="!!form.roleId" placeholder="如 drilling_observer" maxlength="64" /></el-form-item>
        <el-form-item label="所属等级">
          <el-select v-model="form.accountTier" :disabled="!!form.roleId" @change="form.menuIds=[]">
            <el-option label="工程师" value="ENGINEER" />
            <el-option label="游客" value="GUEST" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="form.status" :disabled="form.builtin">
            <el-radio value="0">正常</el-radio>
            <el-radio value="1">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.remark" type="textarea" maxlength="500" /></el-form-item>

        <template v-if="form.accountTier==='ENGINEER'">
          <el-divider>数据权限范围</el-divider>
          <el-form-item label="数据范围" prop="dataScope">
            <el-select v-model="form.dataScope">
              <el-option v-for="(label,key) in scopeLabels" :key="key" :label="label" :value="key" />
            </el-select>
          </el-form-item>
          <el-form-item v-if="form.dataScope==='6'" label="授权工程范围">
            <ScopePicker v-model="form.nodeKeys" />
          </el-form-item>
          <el-form-item v-if="form.dataScope==='2'" label="自定义部门">
            <el-tree :data="departmentTree" show-checkbox check-strictly node-key="deptId" default-expand-all :default-checked-keys="form.deptIds" :props="{label:'deptName',children:'children'}" @check="(_,state)=>form.deptIds=state.checkedKeys" />
          </el-form-item>
        </template>

        <el-divider>可访问功能模块</el-divider>
        <el-checkbox-group v-model="form.allowedModules">
          <el-checkbox v-for="(name,key) in moduleLabels" :key="key" :value="key">{{ name }}</el-checkbox>
        </el-checkbox-group>

        <template v-if="form.accountTier==='ENGINEER'">
          <el-divider>操作权限</el-divider>
          <div class="access-toolbar">
            <el-button size="small" @click="selectAll(true)">全选操作</el-button>
            <el-button size="small" @click="selectAll(false)">清空</el-button>
          </div>
          <el-tree class="tree-border role-permission-tree" ref="treeRef" :data="permissionTree" node-key="id" show-checkbox default-expand-all :default-checked-keys="form.menuIds" :props="{label:'label',children:'children'}" @check="checked" />
        </template>
        <el-alert v-else title="游客角色只授予模块演示权限，不授予真实井场数据和操作权限。" type="info" :closable="false" style="margin-top:18px" />
      </el-form>
      <template #footer>
        <el-button type="primary" :loading="saving" @click="save">确 定</el-button>
        <el-button @click="visible=false">取 消</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="fieldVisible" title="井场归属设置" width="560px" append-to-body class="access-dialog" :close-on-click-modal="false">
      <el-form :model="fieldForm" label-width="110px">
        <el-form-item label="井场名称">{{ fieldForm.fieldName }}</el-form-item>
        <el-form-item label="所属部门" prop="deptId">
          <el-tree-select v-model="fieldForm.deptId" :data="departmentTree" node-key="deptId" :props="{label:'deptName',children:'children'}" check-strictly clearable :render-after-expand="false" />
        </el-form-item>
        <el-form-item label="负责人" prop="ownerUserId">
          <el-select v-model="fieldForm.ownerUserId" clearable filterable>
            <el-option v-for="u in owners" :key="u.userId" :value="u.userId" :label="`${u.userName}（${u.loginName}）`" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button type="primary" :loading="savingField" @click="saveField">确 定</el-button>
        <el-button @click="fieldVisible=false">取 消</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { reactive, ref, computed, nextTick, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import './access.css'
import request from '@/utils/request'
import { useDisplayDictionary } from '@/views/operations/useDisplayDictionary'
import { accessOptions, listRoles, saveRole, deleteRole } from '@/api/access'
import ScopePicker from './organization/ScopePicker.vue'
import UserScopePage from './organization/UserScopePage.vue'
import { departments, fieldOrganizations, fieldOwners, saveFieldOrganization, scopeLabels, treeRows } from '@/api/organization'
import { moduleLabels, tierLabels } from '@/security/access'

const scopeNames = useDisplayDictionary('scope')
const activeTab = ref('roles')
const showSearch = ref(true)
const selected = ref([])
const query = reactive({ name: '', key: '', status: '' })
const fieldKeyword = ref('')

const rows = ref([])
const fields = ref([])
const depts = ref([])
const owners = ref([])
const hierarchy = ref([])
const options = reactive({ permissions: [], departments: [] })

const loading = ref(false)
const saving = ref(false)
const savingField = ref(false)
const visible = ref(false)
const fieldVisible = ref(false)
const formRef = ref()
const treeRef = ref()
const form = reactive({})
const fieldForm = reactive({})

const nodePaths = computed(() => {
  const paths = new Map()
  for (const row of hierarchy.value) {
    const names = []
    for (const type of ['block', 'field', 'well', 'bore']) {
      if (row[type + 'Id'] == null) break
      names.push(row[type + 'Name'])
      paths.set(type + ':' + row[type + 'Id'], names.join(' / '))
    }
  }
  return paths
})

function scopeDescription(row) {
  if (row.accountTier === 'ADMIN') return '所有启用井场'
  if (row.accountTier === 'GUEST') return '演示数据'
  if (row.dataScope === '2') {
    const allDepts = depts.value.length ? depts.value : options.departments
    return allDepts.filter(d => row.deptIds?.includes(d.deptId)).map(d => d.deptName).join('、') || '未选部门'
  }
  return {
    '1': '所有启用井场',
    '3': '用户所在部门的井场',
    '4': '用户所在部门及下级部门的井场',
    '5': '用户负责或创建的井场',
    '6': '未指定角色节点'
  }[row.dataScope] || '—'
}

const filteredRows = computed(() => rows.value.filter(
  r => (!query.name || r.roleName.includes(query.name)) &&
       (!query.key || r.roleKey.includes(query.key)) &&
       (!query.status || r.status === query.status)
))
const filteredFields = computed(() => fields.value.filter(
  p => !fieldKeyword.value || p.fieldName.includes(fieldKeyword.value)
))

function resetQuery() {
  query.name = ''
  query.key = ''
  query.status = ''
  load()
}

async function changeStatus(row, status) {
  try {
    await saveRole({ ...row, status })
    await load()
  } catch (e) {
    console.error(e)
  }
}

async function removeSelected() {
  try {
    await ElMessageBox.confirm('确认删除选中的角色？', '提示', { type: 'warning' })
    for (const row of selected.value) await deleteRole(row.roleId)
    await load()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') console.error(e)
  }
}

const rules = {
  roleName: [{ required: true, message: '请输入角色名称', trigger: 'blur' }],
  roleKey: [{ required: true, message: '请输入角色权限标识', trigger: 'blur' }]
}

const departmentTree = computed(() => {
  const source = options.departments.length ? options.departments : depts.value
  return treeRows(source).map(function disable(n, blocked = false) {
    const disabled = blocked || n.status !== '0'
    return { ...n, disabled, children: n.children.map(c => disable(c, disabled)) }
  })
})

const groups = {
  block: '区块', field: '井场', well: '井', survey: '测斜数据', config: '工程配置',
  file: '文件', alarm: '报警', prediction: '预测', model: '模型',
  training: '模型更新', train: '训练', anticollision: '防碰', replanning: '再规划'
}

const permissionTree = computed(() => {
  const map = new Map()
  for (const p of options.permissions) {
    const key = p.perms.split(':')[1]
    if (!map.has(key)) map.set(key, { id: `group-${key}`, label: groups[key] || key, children: [] })
    map.get(key).children.push({ id: p.menuId, label: `${p.menuName}（${p.perms}）` })
  }
  return [...map.values()]
})

function checked() {
  form.menuIds = treeRef.value.getCheckedKeys().filter(x => typeof x === 'number')
}

function selectAll(value) {
  treeRef.value.setCheckedKeys(value ? options.permissions.map(x => x.menuId) : [])
  checked()
}

async function load() {
  loading.value = true
  try {
    const [roleRes, deptRes, fieldRes, ownerRes, hierRes] = await Promise.all([
      listRoles(),
      departments().catch(() => ({ data: [] })),
      fieldOrganizations().catch(() => ({ data: [] })),
      fieldOwners().catch(() => ({ data: [] })),
      request({ url: '/api/access/hierarchy' }).catch(() => ({ data: [] }))
    ])
    rows.value = roleRes.data || []
    depts.value = deptRes.data || []
    fields.value = fieldRes.data || []
    owners.value = ownerRes.data || []
    hierarchy.value = hierRes.data || []
  } finally {
    loading.value = false
  }
}

async function open(row) {
  Object.assign(options, (await accessOptions()).data)
  Object.keys(form).forEach(k => delete form[k])
  Object.assign(form, {
    roleName: '', roleKey: '', accountTier: 'ENGINEER', status: '0',
    allowedModules: [], menuIds: [], dataScope: '6', nodeKeys: [], deptIds: [], remark: ''
  }, row ? JSON.parse(JSON.stringify(row)) : {})
  visible.value = true
  await nextTick()
  treeRef.value?.setCheckedKeys(form.menuIds)
}

function openField(row) {
  Object.keys(fieldForm).forEach(k => delete fieldForm[k])
  Object.assign(fieldForm, { ...row })
  fieldVisible.value = true
}

async function save() {
  if (!await formRef.value.validate().catch(() => false)) return
  saving.value = true
  try {
    await saveRole(form)
    visible.value = false
    ElMessage.success('角色与数据权限已保存')
    await load()
  } catch {
    // API interceptor displays the validation error; keep the form open.
  } finally {
    saving.value = false
  }
}

async function saveField() {
  savingField.value = true
  try {
    await saveFieldOrganization(fieldForm)
    fieldVisible.value = false
    ElMessage.success('井场归属已保存')
    await load()
  } catch (e) {
    console.error(e)
  } finally {
    savingField.value = false
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`删除角色 ${row.roleName}？`, '删除角色', { type: 'warning' })
    await deleteRole(row.roleId)
    ElMessage.success('角色已删除')
    await load()
  } catch (e) {
    if (e !== 'cancel' && e !== 'close') console.error(e)
  }
}

onMounted(load)
</script>
