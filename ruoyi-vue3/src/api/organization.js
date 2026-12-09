import request from '@/utils/request'
const base='/api/operations/organization'
export const departments=()=>request({url:`${base}/departments`})
export const posts=()=>request({url:`${base}/posts`})
export const saveDepartment=data=>request({url:`${base}/departments${data.deptId?`/${data.deptId}`:''}`,method:data.deptId?'put':'post',data})
export const deleteDepartment=id=>request({url:`${base}/departments/${id}`,method:'delete'})
export const savePost=data=>request({url:`${base}/posts${data.postId?`/${data.postId}`:''}`,method:data.postId?'put':'post',data})
export const deletePost=id=>request({url:`${base}/posts/${id}`,method:'delete'})
export const wellGroupOrganizations=()=>request({url:`${base}/well-groups`})
export const wellGroupOwners=()=>request({url:`${base}/owners`})
export const saveWellGroupOrganization=data=>request({url:`${base}/well-groups/${data.wellGroupId}`,method:'put',data})
// Access-management screens still call these "fields" for the legacy UI label.
// Keep the HTTP contract on the canonical well-group model and adapt only the view shape.
export const fieldOrganizations=async()=>{
 const result=await wellGroupOrganizations()
 result.data=(result.data||[]).map(row=>({...row,fieldId:row.wellGroupId,fieldName:row.wellGroupName}))
 return result
}
export const fieldOwners=wellGroupOwners
export const saveFieldOrganization=data=>saveWellGroupOrganization({
 ...data,
 wellGroupId:data.wellGroupId??data.fieldId
})
export const menus=()=>request({url:'/api/operations/menus'})
export const navigation=()=>request({url:'/api/reference/navigation'})
export const saveMenu=data=>request({url:`/api/operations/menus${data.menuId?`/${data.menuId}`:''}`,method:data.menuId?'put':'post',data})
export const deleteMenu=id=>request({url:`/api/operations/menus/${id}`,method:'delete'})
export function treeRows(rows,id='deptId',label='deptName'){
 const map=new Map(rows.map(r=>[r[id],{...r,id:r[id],label:r[label],children:[]}]))
 const roots=[]
 for(const row of map.values()){const parent=map.get(row.parentId);if(parent&&parent!==row)parent.children.push(row);else roots.push(row)}
 return roots
}
export const scopeLabels={'1':'全部井场','2':'自定义部门','3':'本部门','4':'本部门及下级','5':'仅本人','6':'指定工程范围（区块、井场、井或井眼）'}
