import test from 'node:test'
import assert from 'node:assert/strict'
import { separationCompatibility, separationValueText, separationFactorDetails, separationFactorParameterKeys, errorParameterRows, errorParameterLabel, separationFormulaNames, sfCalculationMethodNames, separationFormulaLocked, effectiveSeparationMethod, groupToolErrorTerms } from '../src/utils/engineeringErrorModels.js'

const defaults={sfCalculationMethod:'pedal_curve',modelVersion:'iscwsa_rev0',radiusMethod:'auto',distanceMethod:'closest',sfMethod:'major_axis_sum',sfFormulaModel:'sfwpts',k:1,referenceDiameterM:0,neighborDiameterM:0,radiiMarginM:0,sigmaPaM:0}

test('all three published SF formulas are separately named and rendered as equations',()=>{
  const details=separationFactorDetails(defaults)
  assert.deepEqual(details.formulas.map(item=>item.key),['sfs','sfe','sfwpts'])
  assert.equal(new Set(Object.values(separationFormulaNames)).size,3)
  for(const formula of details.formulas){assert.match(formula.mathml,/<mfrac>/);assert.match(formula.mathml,/<math[^>]+>.+<\/math>/)}
  assert.match(details.formulas[0].text,/σ₁ \+ σ₂/)
  assert.match(details.formulas[1].text,/Rᵣ.*Rₒ.*√\(σ₁² \+ σ₂²\)/)
  assert.match(details.formulas[2].text,/Sₘ.*σₚₐ²/)
  assert.equal(details.formulas.find(item=>item.key==='sfwpts').selected,true)
  assert.equal(new Set(Object.keys(sfCalculationMethodNames)).size,6)
  assert.deepEqual(Object.values(sfCalculationMethodNames),['传统分离系数法','中心向量法','垂足线法','定向分离系数法','椭球缩放法','椭球间距法'])
})

test('the six methods each render their compatible recommended formula',()=>{
  const expected={traditional:'sfs',center_vector:'sfwpts',pedal_curve:'sfwpts',oriented:'sfe',ellipsoid_scaling:'sfs',ellipsoid_distance:'sfs'}
  for(const [method,formula] of Object.entries(expected)){
    const details=separationFactorDetails({...defaults,sfCalculationMethod:method,modelVersion:'wdw',sfFormulaModel:'auto'})
    assert.ok(details.notes.some(note=>note.includes(sfCalculationMethodNames[method])))
    assert.deepEqual(details.formulas.filter(item=>item.selected).map(item=>item.key),[formula])
  }
  const oriented=separationFactorDetails({...defaults,sfCalculationMethod:'oriented',sfFormulaModel:'auto'})
  assert.match(oriented.formula,/σᵣₑₗ/)
  assert.ok(oriented.parameters.some(item=>item.symbol==='σᵣₑₗ'))
  assert.ok(!oriented.parameters.some(item=>['σ₁','σ₂'].includes(item.symbol)))
})

test('formula parameters reflect the selected equation and preserve configured zeros',()=>{
  const sfs=separationFactorDetails({...defaults,sfFormulaModel:'sfs'})
  assert.deepEqual(separationFactorParameterKeys({...defaults,sfFormulaModel:'sfs'}),['k'])
  assert.ok(!sfs.parameters.some(item=>['Rᵣ','Sₘ','σₚₐ'].includes(item.symbol)))
  const sfe=separationFactorDetails({...defaults,sfFormulaModel:'sfe',referenceDiameterM:2,neighborDiameterM:4})
  assert.equal(sfe.parameters.find(item=>item.symbol==='Rᵣ').value,1)
  assert.equal(sfe.parameters.find(item=>item.symbol==='Rₒ').value,2)
  assert.ok(!sfe.parameters.some(item=>item.symbol==='σₚₐ'))
  const wpts=separationFactorDetails({...defaults,radiiMarginM:0,sigmaPaM:0})
  assert.equal(wpts.parameters.find(item=>item.symbol==='Sₘ').value,0)
  assert.equal(wpts.parameters.find(item=>item.symbol==='σₚₐ').value,0)
  assert.ok(separationFactorParameterKeys(defaults).includes('sigmaPaM'))
  assert.equal(errorParameterLabel('sigmaPaM'),'前瞻位置不确定度标准差 σₚₐ（m）')
})

test('uncertainty propagation model and radius method are described as separate inputs',()=>{
  const details=separationFactorDetails({...defaults,radiusMethod:'pedal_curve',settings:{uncertainty_model:{type:'constant_covariance'}}})
  assert.match(details.definition,/SFwpts/)
  assert.match(details.definition,/支撑半径/)
  assert.match(details.definition,/恒定协方差模型/)
  assert.ok(details.parameters.find(item=>item.symbol==='σ₁').meaning.includes('垂足线法'))
})

test('formula selection is not silently changed by propagation model or radius method',()=>{
  for(const modelVersion of ['iscwsa_rev0','md_scalar_radius','iscwsa','wdw','constant_covariance']){
    for(const radiusMethod of ['auto','major_axis','pedal_curve']){
      const model={...defaults,modelVersion,radiusMethod,sfFormulaModel:'sfe'}
      assert.equal(separationFormulaLocked(model),false)
      assert.equal(effectiveSeparationMethod(model),'major_axis_sum')
      assert.equal(separationFactorDetails(model).formulas.find(item=>item.key==='sfe').selected,true)
      assert.deepEqual(separationFactorParameterKeys(model),['k','referenceDiameterM','neighborDiameterM'])
    }
  }
})

test('rendering does not mutate settings and model text cannot enter mathematical markup',()=>{
  const model={...defaults,modelVersion:'<img src=x onerror=alert(1)>'},original=structuredClone(model)
  const details=separationFactorDetails(model)
  assert.deepEqual(model,original)
  assert.ok(details.formulas.every(formula=>!formula.mathml.includes('<img')))
  const rows=errorParameterRows({...defaults,sfFormulaModel:'sfwpts',sigmaPaM:2})
  for(const key of separationFactorParameterKeys(defaults))assert.ok(rows.some(row=>row.key===key))
  assert.equal(errorParameterLabel('curveToleranceM'),'轨迹离散弦高误差限 ε（m）')
})

test('only authoritative ISCWSA propagation categories are grouped; absent categories stay explicit',()=>{
  const terms=['systematic','random','global','well','within_pad','future_class'].map((category,index)=>({code:`E${index}`,category}))
  const groups=groupToolErrorTerms(terms)
  assert.deepEqual(groups.map(group=>group.key),['systematic','random','global','well','within_pad','unclassified'])
  assert.deepEqual(groups.flatMap(group=>group.terms.map(term=>term.code)),terms.map(term=>term.code))
  assert.equal(groups.at(-1).label,'未分类传播')
})

test('tool-error rows fill missing bilingual names and normalize source classification aliases',()=>{
  const groups=groupToolErrorTerms([
    {code:'DECR',propagation:'Random Error'},
    {code:'DRFR',category:'RANDOM'},
    {code:'DSTG',propagation:'Global Error'},
    {code:'MBXY-TI1S',propagation:'Systematic Error'}
  ])
  assert.deepEqual(groups.map(group=>group.key),['systematic','random','global'])
  const rows=groups.flatMap(group=>group.terms)
  assert.ok(rows.every(row=>row.name_zh.trim()&&row.name_en.trim()))
  assert.match(rows.find(row=>row.code==='DECR').name_zh,/磁偏角误差/)
  assert.match(rows.find(row=>row.code==='DECR').name_en,/Magnetic-declination error/)
  assert.match(rows.find(row=>row.code==='DSTG').name_zh,/钻杆测深拉伸误差/)
})


test('authoritative well and within-pad propagation classes remain separately classified',()=>{
  const groups=groupToolErrorTerms([
    {code:'WELL-1',propagation:'well'},
    {code:'PAD-1',propagation:'within_pad'},
    {code:'UNKNOWN-1'}
  ])
  assert.deepEqual(groups.map(group=>group.key),['well','within_pad','unclassified'])
  assert.deepEqual(groups.map(group=>group.label),['井内相关误差','井场内相关误差','未分类传播'])
  assert.deepEqual(groups.flatMap(group=>group.terms.map(term=>term.code)),['WELL-1','PAD-1','UNKNOWN-1'])
})

test('ISCWSA names can fall back from codes, but propagation classes are never guessed from codes',()=>{
  const groups=groupToolErrorTerms(['DECR','DRFR','DSFS','DSTG','MBXY-TI1S','MBZ','MSXY-TI1S'].map(code=>({code})))
  const byCode=Object.fromEntries(groups.flatMap(group=>group.terms.map(term=>[term.code,{...term,group:group.key}])))
  assert.deepEqual(Object.keys(byCode),['DECR','DRFR','DSFS','DSTG','MBXY-TI1S','MBZ','MSXY-TI1S'])
  assert.ok(Object.values(byCode).every(term=>term.group==='unclassified'))
  assert.ok(Object.values(byCode).every(term=>term.name_zh&&term.name_en))
})

test('incompatible selections and overlap are explicit',()=>{
  assert.equal(separationCompatibility({...defaults,sfCalculationMethod:'traditional',sfFormulaModel:'sfwpts'}).valid,false)
  assert.deepEqual(separationCompatibility({...defaults,sfCalculationMethod:'ellipsoid_distance',sfFormulaModel:'auto'}).formulas,['sfs'])
  assert.ok(!separationCompatibility({modelVersion:'md_scalar_radius'}).methods.includes('oriented'))
  assert.match(separationValueText(null,'ELLIPSOIDS_OVERLAP'),/不适用/)
  assert.match(separationValueText(1.,'ELLIPSOIDS_TOUCH'),/相切/)
  assert.equal(separationValueText(null,'UNBOUNDED'),'∞')
})
