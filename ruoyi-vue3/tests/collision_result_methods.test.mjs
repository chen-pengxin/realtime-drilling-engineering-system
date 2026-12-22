import test from 'node:test'
import assert from 'node:assert/strict'
import {collisionResultMethods,collisionResultMethodLabel} from '../src/utils/collisionResultMethods.js'

test('historic live summary reads effective choices from saved pairs before the input snapshot',()=>{
 const model={distance_method:'all',sf_calculation_method:'oriented',sf_formula_model:'sfe'}
 const network={sf_policy_version:'recorded',results:[{error_model:model,distance_method:'closest',profile_blocks:[]}] }
 const result=collisionResultMethods(network,{distance_method:'closest',sf_calculation_method:'traditional',sf_formula_model:'sfs'})
 assert.deepEqual(result.methods,model)
 assert.match(collisionResultMethodLabel(network,result,'sf_formula_model'),/定向变体/)
})

test('summary overrides pairs; conflicting historical policies are not stamped with a single method',()=>{
 const network={distance_method:'all',results:[{error_model:{sf_calculation_method:'oriented'}},{error_model:{sf_calculation_method:'traditional'}}]}
 const result=collisionResultMethods(network,{sf_calculation_method:'traditional',sf_formula_model:'sfs'})
 assert.deepEqual(result.methods,{distance_method:'all',sf_formula_model:'sfs'})
 assert.equal(collisionResultMethodLabel(network,result,'sf_calculation_method'),'随井对变化')
})

test('legacy rows establish distance evidence, but cannot establish SF policy',()=>{
 const network={distance_method:'auto',results:[{}]}
 const pairs=[{profile:[{distance_method:'closest'}]}]
 const applied={distance_method:'auto',sf_method:'major_axis_sum',sf_formula_model:'auto'}
 const partial=collisionResultMethods(network,applied,pairs)
 assert.equal(collisionResultMethodLabel(network,partial,'distance_method'),'已记录：最近距离')
 assert.equal(collisionResultMethodLabel(network,partial,'sf_formula_model'),'历史配置无法核验')
 pairs[0].profile.push({distance_method:'horizontal_plane'})
 const multiple=collisionResultMethods(network,applied,pairs)
 assert.deepEqual(multiple.methods,{distance_method:'all'})
})

test('older single-pair results use their saved effective error model',()=>{
 const error_model={distance_method:'normal_plane',sf_calculation_method:'pedal_curve',sf_formula_model:'sfwpts'}
 const network={neighbor_survey_version_id:902,error_model}
 assert.deepEqual(collisionResultMethods(network).methods,error_model)
})
