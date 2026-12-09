// One render at a time. Multiple changes during a render request one follow-up.
export function createPlotScheduler(draw,{requestFrame=callback=>requestAnimationFrame(callback),cancelFrame=id=>cancelAnimationFrame(id),onError=()=>{}}={}){
  let frame=null,running=false,pending=false,disposed=false
  const waiters=[]
  function settle(){if(disposed||(!running&&!pending&&frame===null))while(waiters.length)waiters.shift()()}
  function whenIdle(){return disposed||(!running&&!pending&&frame===null)?Promise.resolve():new Promise(resolve=>waiters.push(resolve))}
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
    finally{running=false;if(pending&&!disposed)request();settle()}
  }
  function dispose(){disposed=true;pending=false;if(frame!==null)cancelFrame(frame);frame=null;settle()}
  return {request,whenIdle,dispose}
}
