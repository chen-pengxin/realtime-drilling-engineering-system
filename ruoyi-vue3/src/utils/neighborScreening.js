export const neighborScreeningMethods = Object.freeze([
  { value: 'aabb2d', label: '水平面轴对齐包围盒（AABB）' },
  { value: 'aabb3d', label: '三维轴对齐包围盒（AABB）' },
  { value: 'obb3d', label: '三维有向包围盒（OBB）' },
  { value: 'capsule3d', label: '三维胶囊包络' }
])
export const neighborScreeningName = value => neighborScreeningMethods.find(item => item.value === value)?.label || value
