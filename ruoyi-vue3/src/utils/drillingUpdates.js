// Reconnects and heartbeats must not turn unchanged input into new work.
export function snapshotChanges(previous,next) {
  if(!next?.input_revision||!next?.result_revision)return null
  const inputsChanged=previous?.input_revision!==next.input_revision
  const resultsChanged=previous?.result_revision!==next.result_revision
  const configurationChanged=String(previous?.config_version)!==String(next.config_version)
  return inputsChanged||resultsChanged||configurationChanged?{inputsChanged,resultsChanged,configurationChanged,snapshot:next}:null
}

// Coalesce bursts and remember one update arriving during an in-flight read.
export function latestUpdateQueue(read,onError=()=>{}) {
  let running=false,pending=null,closed=false
  async function drain(){
    if(running||closed)return
    running=true
    try{while(pending&&!closed){const update=pending;pending=null;try{await read(update)}catch(error){onError(error)}}}
    finally{running=false}
  }
  return {
    push(update={}){pending={...pending,...update,inputsChanged:!!(pending?.inputsChanged||update.inputsChanged),configurationChanged:!!(pending?.configurationChanged||update.configurationChanged),resultsChanged:!!(pending?.resultsChanged||update.resultsChanged)};return drain()},
    close(){closed=true;pending=null}
  }
}
