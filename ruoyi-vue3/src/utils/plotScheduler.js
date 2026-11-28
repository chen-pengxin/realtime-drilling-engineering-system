// One render at a time. Multiple changes during a render request one follow-up.
export function createPlotScheduler(draw,{requestFrame=callback=>requestAnimationFrame(callback),cancelFrame=id=>cancelAnimationFrame(id),onError=()=>{}}={}){
  let frame=null,running=false,pending=false,disposed=false
  function request(){
    if(disposed)return
    pending=true
    if(running||frame!==null)return
    frame=requestFrame(flush)
  }
  async function flush(){
    frame=null
    if(disposed||running||!pending)return
    pending=false;running=true
    try{await draw()}catch(error){if(!disposed)onError(error)}
    finally{running=false;if(pending&&!disposed)request()}
  }
  function dispose(){disposed=true;pending=false;if(frame!==null)cancelFrame(frame);frame=null}
  return {request,dispose}
}
