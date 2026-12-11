import {inject,provide,shallowRef} from 'vue'

const key=Symbol('trajectory-view-link')

// Each workspace owns its state. No chart state crosses task/page boundaries.
export function provideTrajectoryLink({reuse=false}={}){
 const parent=inject(key,null)
 if(reuse&&parent)return parent
 const state=shallowRef(null)
 const link={state,publish:message=>{state.value={...message,revision:(state.value?.revision||0)+1}}}
 provide(key,link)
 return link
}
export function useTrajectoryLink(){return inject(key,null)}
