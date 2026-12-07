export function mergeWorkspaceDraft(previous={},incoming={}){
  if(previous.wellboreId&&incoming.wellboreId&&Number(previous.wellboreId)!==Number(incoming.wellboreId))return {...incoming}
  return {...previous,...incoming,params:{...previous.params,...incoming.params}}
}
export function workspaceLink(location,{wellGroupId,wellboreId,surveyVersionId,recordKey,title,draft}){
  const url=new URL(location)
  for(const [key,value] of Object.entries({wellGroupId,wellboreId,surveyVersionId,planRecordKey:recordKey})){
    if(value!==null&&value!==undefined&&value!=='')url.searchParams.set(key,String(value));else url.searchParams.delete(key)
  }
  if(draft){
    const bytes=new TextEncoder().encode(JSON.stringify({title,params:draft.params,segmentConstraints:draft.segmentConstraints}))
    const encoded=btoa(String.fromCharCode(...bytes)).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')
    url.searchParams.set('workspace','v1.'+encoded)
  }
  return url.toString()
}
export function sharedWorkspace(query){
  const raw=query.workspace
  if(typeof raw!=='string'||raw.length>12000)return null
  try{
    const text=raw.startsWith('v1.')?new TextDecoder().decode(Uint8Array.from(atob(raw.slice(3).replace(/-/g,'+').replace(/_/g,'/')),char=>char.charCodeAt(0))):raw
    const value=JSON.parse(text)
    if(!value||typeof value!=='object'||Array.isArray(value))return null
    const clean=(item,depth=0)=>{
      if(depth>5)return null
      if(item===null||typeof item==='boolean')return item
      if(typeof item==='number')return Number.isFinite(item)?item:null
      if(typeof item==='string')return item.slice(0,256)
      if(Array.isArray(item))return item.slice(0,100).map(child=>clean(child,depth+1))
      if(typeof item==='object')return Object.fromEntries(Object.entries(item).filter(([key])=>!['__proto__','constructor','prototype'].includes(key)).slice(0,100).map(([key,child])=>[key,clean(child,depth+1)]))
      return null
    }
    return {...(typeof value.title==='string'?{title:value.title.slice(0,128)}:{}),params:value.params&&typeof value.params==='object'&&!Array.isArray(value.params)?clean(value.params):{},segmentConstraints:Array.isArray(value.segmentConstraints)?clean(value.segmentConstraints):[]}
  }catch{return null}
}
