import { inject, provide, ref } from 'vue'
import useEngineeringAppearance from '@/store/modules/trajectoryAppearance'
import {emptyTrajectoryStyles, normalizeTrajectoryStyles, resolveTrajectoryStyle, setTrajectoryStyle, resolveGridStyle, normalizeGridStyle} from '@/utils/trajectoryStyles'

const appearanceKey=Symbol('module-trajectory-appearance')
export default function useTrajectoryAppearance(){return inject(appearanceKey,null)||useEngineeringAppearance()}

// Each workspace owns its adjustments. Engineering defaults remain the common
// baseline; editing one module never changes another module's browser settings.
export function provideTrajectoryAppearance(module){
  const base=useEngineeringAppearance(),key=`drilling.module-appearance.${module}`
  const preferences=ref(emptyTrajectoryStyles()),storageError=ref(false)
  try{preferences.value=normalizeTrajectoryStyles(JSON.parse(localStorage.getItem(key)||'null'))}catch{}
  function save(value){preferences.value=value;storageError.value=false;try{localStorage.setItem(key,JSON.stringify(value))}catch{storageError.value=true}}
  const appearance={
    get preferences(){return preferences.value},get engineeringStyles(){return base.engineeringStyles},get storageError(){return storageError.value},
    get gridStyle(){return resolveGridStyle(preferences.value,base.engineeringStyles)},
    styleFor:t=>resolveTrajectoryStyle(preferences.value,t,base.engineeringStyles),
    applyGrid:value=>save({...preferences.value,grid:normalizeGridStyle(value)}),
    apply:options=>save(setTrajectoryStyle(preferences.value,options)),
    resetAll:()=>save(emptyTrajectoryStyles())
  }
  provide(appearanceKey,appearance)
  return appearance
}
