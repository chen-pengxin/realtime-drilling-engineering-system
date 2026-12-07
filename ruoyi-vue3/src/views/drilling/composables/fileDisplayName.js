import { ElMessage, ElMessageBox } from 'element-plus'
import request from '@/utils/request'
import { fileDisplayName } from '@/utils/fileNames'

export async function editFileDisplayName(wellGroupId, row, refresh) {
  try {
    const { value } = await ElMessageBox.prompt(`原始文件名：${row.original_name}。文件名称在同一工程层级中不能重复。`, '修改文件名称', {
      inputValue: fileDisplayName(row), inputPlaceholder: '请输入系统内显示的名称', confirmButtonText: '保存', cancelButtonText: '取消',
      inputValidator: value => !!value?.trim() && (value.trim().length <= 255 && !/[\u0000-\u001f\u007f]/.test(value)) || '文件名称不能为空，最多255个字符，不能包含控制字符'
    })
    const ownerWellGroupId = Number(row.source_well_group_id || row.well_group_id || wellGroupId)
    const saved = await request({ url: `/api/drilling/well-groups/${ownerWellGroupId}/files/${row.file_id}/display-name`, method: 'put', data: { documentId: row.document_id || undefined, displayName: value || '', expectedDisplayName: row.display_name ?? null } })
    row.display_name = saved.display_name
    if (refresh) await refresh()
    ElMessage.success('文件名称已更新')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(error.response?.data?.msg || error.message || '保存失败')
  }
}
