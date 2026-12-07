import {ref, watch, onScopeDispose} from 'vue'

export function useTaskHistory(wellGroupId, wellboreId, type, fetchPage) {
  const history=ref([]), historyOpen=ref(false), historyLoading=ref(false), historyError=ref('')
  const historyPage=ref(1), historyTotal=ref(0), historyPageSize=20
  let serial=0, disposed=false
  async function loadHistory(options={}) {
    const field=wellGroupId.value, bore=wellboreId.value, run=++serial
    if(options.page&&options.page!==historyPage.value){history.value=[];historyPage.value=options.page}
    const page=historyPage.value
    const valid=()=>!disposed&&run===serial&&field===wellGroupId.value&&bore===wellboreId.value
    historyError.value=''
    if(!field||!bore){history.value=[];historyTotal.value=0;historyLoading.value=false;return []}
    historyLoading.value=true
    try {
      const response=await fetchPage(field,type,bore,{pageNum:page,pageSize:historyPageSize})
      if(!valid())return []
      const data=response?.data||response||{}
      history.value=(data.rows||[]).filter(row=>Number(row.well_group_id)===Number(field)&&Number(row.wellbore_id)===Number(bore)&&row.record_type===type)
      historyTotal.value=Number(data.total)||0
      return history.value
    } catch(error) {
      if(valid()){history.value=[];historyTotal.value=0;historyError.value=error.message||'任务历史读取失败'}
      return []
    } finally {if(valid())historyLoading.value=false}
  }
  async function showHistory(){historyOpen.value=true;await loadHistory({page:1})}
  watch([wellGroupId,wellboreId],()=>{
    serial++;history.value=[];historyTotal.value=0;historyPage.value=1;historyOpen.value=false;historyError.value=''
    loadHistory()
  },{immediate:true,flush:'sync'})
  onScopeDispose(()=>{disposed=true;serial++})
  return {history,historyOpen,historyLoading,historyError,historyPage,historyTotal,historyPageSize,loadHistory,showHistory}
}
