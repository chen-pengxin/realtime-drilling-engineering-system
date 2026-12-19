import test from 'node:test'
import assert from 'node:assert/strict'
import { separationFactorDetails, separationFactorParameterKeys, errorParameterRows, errorParameterLabel, effectiveSeparationMethod, separationFormulaLocked, groupToolErrorTerms, separationMethodNames } from '../src/utils/engineeringErrorModels.js'

const defaults={modelVersion:'iscwsa_rev0',radiusMethod:'auto',distanceMethod:'closest',sfMethod:'major_axis_sum',k:1,referenceDiameterM:0,neighborDiameterM:0,radiiMarginM:0,curveToleranceM:0.01}

test('default formula has a real fraction, bounded square root and named parameters, including zero-valued settings',()=>{
  const details=separationFactorDetails(defaults)
  assert.match(details.formulas[0].mathml,/<mfrac>/)
  assert.match(details.formulas.find(f=>f.key==='radius').mathml,/<msqrt><mrow><msub><mi>λ<\/mi>/)
  for(const key of ['k','referenceDiameterM','neighborDiameterM','radiiMarginM'])assert.ok(details.parameters.some(p=>p.key===key))
  assert.equal(details.parameters.find(p=>p.key==='radiiMarginM').value,0)
  assert.ok(details.parameters.some(p=>p.symbol==='λₘₐₓ(Cᵢ)'&&p.unit==='m²'))
  for(const item of details.parameters)assert.match(item.symbolMathml,/<math[^>]+>.+<\/math>/)
  assert.doesNotMatch(JSON.stringify(details),/undefined|附加净距|工程默认推荐可人工覆盖|λmax/)
})

test('RSS exposes the extra independent standard deviation and does not label square-root-of-sum as RMS',()=>{
  const details=separationFactorDetails({...defaults,radiusMethod:'major_axis',sfMethod:'project_rss',sigmaPaM:1})
  assert.equal(details.rss,true)
  assert.match(details.formulas[0].mathml,/<msqrt>/)
  assert.match(details.formula,/σₚₐ²/)
  assert.ok(details.parameters.some(p=>p.symbol==='σₚₐ'&&p.value===1))
  assert.ok(separationFactorParameterKeys({radiusMethod:'major_axis',sfMethod:'project_rss'}).includes('sigmaPaM'))
  assert.ok(!separationFactorParameterKeys(defaults).includes('sigmaPaM'))
  assert.ok(!separationFactorDetails(defaults).parameters.some(p=>p.symbol==='σₚₐ'))
})

test('distance formula retains both half diameters and safety allowance when configured to zero or nonzero values',()=>{
  for(const radiiMarginM of [0,1]){
    const details=separationFactorDetails({...defaults,referenceDiameterM:2,neighborDiameterM:4,radiiMarginM})
    assert.match(details.distanceFormula,/\(d₁ \+ d₂\)\/2 − Sₘ, 0/)
    assert.equal(details.parameters.find(p=>p.key==='referenceDiameterM').value,2)
    assert.equal(details.parameters.find(p=>p.key==='neighborDiameterM').value,4)
    assert.equal(details.parameters.find(p=>p.key==='radiiMarginM').value,radiiMarginM)
  }
})

test('default radius formula follows the effective model settings and named source-specific model selection',()=>{
  const details=separationFactorDetails({...defaults,settings:{uncertainty_model:{type:'constant_covariance'}}})
  assert.equal(details.method,'pedal_curve')
  assert.match(details.radiusFormula,/uᵀCᵢu/)
  assert.match(details.definition,/各井按轨迹版本/)
  assert.ok(details.parameters.some(p=>p.symbol==='u'))
})

test('ellipsoid method declares the actual normal-projected numerator and its optimization for both denominator choices',()=>{
  for(const sfMethod of ['major_axis_sum','project_rss']){
    const details=separationFactorDetails({...defaults,radiusMethod:'ellipsoid_distance',sfMethod})
    assert.match(details.distanceFormula,/Dₙ/)
    assert.ok(details.formulas.some(f=>f.key==='normal'))
    assert.ok(details.formulas.some(f=>f.key==='normal-distance'))
    for(const symbol of ['Dₙ','n','Δx'])assert.ok(details.parameters.some(p=>p.symbol===symbol))
    const normal=details.formulas.find(f=>f.key==='normal').mathml
    assert.equal(normal.includes('<msqrt><mrow><msup><msqrt>'),sfMethod==='project_rss')
  }
})

test('ECoU documents projection, pseudoinverse and axial unboundedness instead of a generic ellipsoid formula',()=>{
  const details=separationFactorDetails({...defaults,radiusMethod:'ecou'})
  for(const symbol of ['tᵢ','I','Pᵢ','vᵢ','Mᵢ','Mᵢ⁺','u'])assert.ok(details.parameters.some(p=>p.symbol===symbol))
  assert.match(details.radiusFormula,/Mᵢ⁺/)
  assert.match(details.definition,/半径无界，SF 取 0/)
})

test('normal-plane and horizontal-plane pairing descriptions follow the actual intersection calculation',()=>{
  assert.match(separationFactorDetails({...defaults,distanceMethod:'normal_plane'}).parameters.find(p=>p.symbol==='D_c').meaning,/法平面.*交点/)
  assert.match(separationFactorDetails({...defaults,distanceMethod:'horizontal_plane'}).parameters.find(p=>p.symbol==='D_c').meaning,/水平面.*交点/)
})

test('rendering does not mutate numerical settings and configuration text cannot enter mathematical markup',()=>{
  const model={...defaults,modelVersion:'<img src=x onerror=alert(1)>'},original=structuredClone(model)
  const details=separationFactorDetails(model)
  assert.deepEqual(model,original)
  assert.ok(details.formulas.every(f=>!f.mathml.includes('<img')))
  const rows=errorParameterRows({...defaults,radiusMethod:'major_axis',sfMethod:'project_rss',sigmaPaM:2})
  for(const key of separationFactorParameterKeys({radiusMethod:'major_axis',sfMethod:'project_rss'}))assert.ok(rows.some(r=>r.key===key))
  assert.equal(errorParameterLabel('curveToleranceM'),'轨迹离散弦高误差限 ε（m）')
})

test('model-controlled formula is locked and normalizes a conflicting historical choice consistently',()=>{
  for(const [kind,expected] of [['iscwsa_rev0','major_axis_sum'],['md_scalar_radius','major_axis_sum'],['iscwsa','directional_sum'],['wdw','directional_sum'],['constant_covariance','directional_sum']]){
    const model={...defaults,modelVersion:kind,sfMethod:'project_rss'}
    assert.equal(separationFormulaLocked(model),true)
    assert.equal(effectiveSeparationMethod(model),expected)
    assert.equal(separationFactorDetails(model).rss,false)
    assert.ok(!separationFactorParameterKeys(model).includes('sigmaPaM'))
    assert.equal(model.sfMethod,'project_rss')
  }
  assert.equal(separationFormulaLocked({...defaults,radiusMethod:'pedal_curve'}),false)
  assert.equal(effectiveSeparationMethod({...defaults,radiusMethod:'pedal_curve',sfMethod:'project_rss'}),'project_rss')
})

test('all three SF combinations have distinct names and legacy radius display follows its selected combination',()=>{
  assert.notEqual(separationFactorDetails({...defaults,radiusMethod:'pedal_curve',sfMethod:'major_axis_sum'}).radiusFormula,'rᵢ = √(λₘₐₓ(Cᵢ))')
  assert.equal(new Set(Object.values(separationMethodNames)).size,3)
  const legacyMajor=separationFactorDetails({...defaults,radiusMethod:'legacy',sfMethod:'major_axis_sum'})
  const legacyDirectional=separationFactorDetails({...defaults,radiusMethod:'legacy',sfMethod:'directional_sum'})
  assert.match(legacyMajor.radiusFormula,/λₘₐₓ/)
  assert.match(legacyDirectional.radiusFormula,/uᵀCᵢu/)
  assert.equal(effectiveSeparationMethod({...defaults,radiusMethod:'pedal_curve',sfMethod:'directional_sum'}),'directional_sum')
})

test('tool-error groups preserve every term and visibly isolate unsupported propagation categories',()=>{
  const terms=['systematic','random','global','well','within_pad','future_class'].map((category,index)=>({code:`E${index}`,category}))
  const groups=groupToolErrorTerms(terms)
  assert.deepEqual(groups.map(group=>group.key),['systematic','random','global','well','within_pad','unclassified'])
  assert.deepEqual(groups.flatMap(group=>group.terms.map(term=>term.code)),terms.map(term=>term.code))
  assert.equal(groups.at(-1).label,'未分类传播')
})
