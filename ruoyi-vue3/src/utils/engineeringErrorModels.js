export const errorModelNames = Object.freeze({
  iscwsa_rev0: 'ISCWSA Rev.0 协方差模型',
  iscwsa: 'ISCWSA 工具误差模型',
  constant_covariance: '恒定协方差模型',
  constant_isotropic: '恒定各向同性误差模型',
  linear_std: '线性标准差模型',
  random_walk: '随机游走协方差模型',
  tabulated_covariance: '分测深协方差模型',
  md_scalar_radius: '随测深变化的标量半径模型',
  simplified_mwd: '简化随钻测量误差模型（MWD）',
  wdw: 'WdW 协方差传播模型'
})

export const errorModelName = name => errorModelNames[name] || name || '未配置'

// Names and units describe the supplied engine's inputs; numerical values stay
// in their native units and are never rounded or rescaled for confirmation.
export const errorParameterMetadata = Object.freeze({
  uncertainty_model: ['轨道不确定性模型', ''], parameters: ['测量误差参数', ''],
  header: ['测量环境参数', ''], type: ['轨道不确定性模型', ''],
  propagation_basis: ['不确定性传播方法', ''],
  accel_bias_mps2: ['加速度计偏置', 'm/s²'], accel_scale: ['加速度计比例误差', '无量纲'],
  mag_bias_nt: ['磁传感器偏置', 'nT'], mag_scale: ['磁传感器比例误差', '无量纲'],
  sag_deg: ['钻具下垂误差', '°'], misalignment_x_deg: ['X 向安装误差', '°'],
  misalignment_y_deg: ['Y 向安装误差', '°'], amid_constant_deg: ['轴向磁干扰常数误差', '°'],
  amid_direction_deg: ['轴向磁干扰方向误差', '°'], declination_sigma_deg: ['磁偏角标准差', '°'],
  dbh_deg_nt: ['地磁方位误差系数', '°·nT'], dip_sigma_deg: ['磁倾角标准差', '°'],
  total_field_sigma_nt: ['总磁场标准差', 'nT'], depth_random_m: ['随机深度误差', 'm'],
  depth_system_m: ['系统深度误差', 'm'], depth_scale: ['深度比例误差', '无量纲'],
  depth_stretch_per_m: ['深度拉伸系数', '1/m'], b_total_nt: ['总磁场强度', 'nT'],
  dip_deg: ['磁倾角', '°'], declination_deg: ['磁偏角', '°'], gravity: ['重力加速度', 'm/s²'],
  toolface_deg: ['工具面角', '°'], asz_divide_by_gravity: ['轴向加速度计比例误差重力归一化', ''],
  compass_sigma_deg: ['磁罗盘方位标准差', '°'], magnetization_sigma_deg: ['磁化误差标准差', '°'],
  gyro_sigma_deg: ['陀螺方位标准差', '°'], inclination_sigma_deg: ['井斜标准差', '°'],
  depth_scale_sigma: ['深度比例误差标准差', '无量纲'],
  misalignment_sigma_deg: ['安装误差标准差', '°'], magnetization_mean_deg: ['磁化误差均值', '°'],
  quadrature_order: ['数值积分阶数', ''], sigma_m: ['各向同性位置标准差', 'm'],
  cov_nev_m2: ['位置协方差矩阵', 'm²'], start_cov_nev_m2: ['起始位置协方差矩阵', 'm²'],
  correlation: ['位置分量相关系数矩阵', '无量纲'], sigma0_nev_m: ['起始位置标准差', 'm'],
  slope_nev_per_m: ['位置标准差增长率', 'm/m'], q_nev_m2_per_m: ['单位测深方差增量', 'm²/m'],
  depth_origin_m: ['误差增长起算测深', 'm'], md_m: ['协方差控制点测深', 'm'],
  csv_file: ['协方差数据文件', ''], sigma_md_m: ['测深标准差', 'm'],
  sigma_inc_deg: ['井斜测量标准差', '°'], sigma_azi_deg: ['方位测量标准差', '°'],
  md_break_1_m: ['第一分界测深', 'm'], md_break_2_m: ['第二分界测深', 'm'],
  radius_low_m: ['浅部井段不确定半径', 'm'], radius_mid_m: ['基准不确定半径', 'm'],
  slope_after_m2_m: ['半径随测深增长率', 'm/m'],
  tool_error_parameters: ['工具误差项幅值', ''],error_model: ['测量工具误差配置', ''], radius_m: ['井眼物理半径', 'm'],
  tool_model_parameters: ['工具标定参数', ''],gxy_running_speed: ['横向陀螺运行速度','m/h'],gz_running_speed: ['轴向陀螺运行速度','m/h'],xy_static_gyro_end_inc: ['静态陀螺截止井斜','°'],noise_reduction_factor: ['噪声衰减系数','无量纲'],
  latitude: ['纬度', '°'], longitude: ['经度', '°'], altitude: ['海拔高程', 'm'],
  b_total: ['总磁场强度', 'nT'], dip: ['磁倾角', '°'], declination: ['磁偏角', '°'],
  convergence: ['子午线收敛角', '°'], azi_reference: ['方位基准', ''], dp_basis: ['深度误差传播方法', ''],
  G: ['重力加速度', 'm/s²'], earth_rate: ['地球自转角速度', 'rad/h'],
  vertical_inc_limit: ['近垂直井斜界限', 'rad'], grid_scale_factor: ['网格比例因子', '无量纲'],
  vertical_section_azimuth: ['垂直剖面方位角', '°'], deg: ['使用角度制输入', ''],
  depth_unit: ['深度单位', ''], surface_unit: ['地面坐标单位', ''],
  xcl_representation: ['协方差表示方式', ''], tie_on: ['采用接点误差', ''],
  first_station_allowance: ['首测点误差处理', ''],
  k: ['不确定度扩展系数 K', '无量纲'], radiiMarginM: ['井间安全裕度 Sₘ', 'm'],
  referenceDiameterM: ['正钻井井眼直径 d₁', 'm'], neighborDiameterM: ['邻井井眼直径 d₂', 'm'],
  sigmaPaM: ['前瞻位置不确定度标准差 σₚₐ', 'm'], curveToleranceM: ['轨迹离散弦高误差限 ε', 'm']
})

export const parameterMeta = key => errorParameterMetadata[key] || [key, '']
export function errorParameterLabel(key) {
  const [name, unit] = parameterMeta(key)
  return unit ? `${name}（${unit}）` : name
}

export const parameterChoices = Object.freeze({
  propagation_basis: { minimum_curvature: '最小曲率法', balanced_tangent: '平衡切线法', midpoint_legacy: '中点法（历史配置）' },
  dp_basis: { min_curve: '最小曲率法', balanced_tangent: '平衡切线法' },
  azi_reference: { true: '真北', grid: '网格北', magnetic: '磁北' },
  depth_unit: { meters: '米' }, surface_unit: { meters: '米' },
  xcl_representation: { nev_direct: '北—东—垂向', dia: '测深—井斜—方位' }
})

export function formatErrorParameter(value, key) {
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (key === 'type') return errorModelName(value)
  return parameterChoices[key]?.[value] ?? (value == null ? '未设置' : String(value))
}

// Only confirm parameters used by the selected native model and SF formula.
// Geometry tolerances, plotting options and inactive model profiles are not
// measurement-error parameters, even when present in an older saved profile.
const modelParameterKeys = Object.freeze({
  iscwsa: [],
  constant_covariance: ['cov_nev_m2'],
  constant_isotropic: ['sigma_m', 'correlation'],
  linear_std: ['sigma0_nev_m', 'slope_nev_per_m', 'depth_origin_m', 'correlation'],
  random_walk: ['sigma0_nev_m', 'q_nev_m2_per_m', 'depth_origin_m', 'correlation'],
  tabulated_covariance: ['csv_file', 'md_m', 'cov_nev_m2'],
  md_scalar_radius: ['md_break_1_m', 'md_break_2_m', 'radius_low_m', 'radius_mid_m', 'slope_after_m2_m'],
  simplified_mwd: ['sigma_md_m', 'sigma_inc_deg', 'sigma_azi_deg', 'depth_origin_m'],
  iscwsa_rev0: ['parameters', 'propagation_basis'],
  wdw: ['parameters', 'propagation_basis', 'quadrature_order']
})

const allSfFormulas=['sfs','sfe','sfwpts']
const pedalDefaultModels=['iscwsa','wdw','constant_covariance','tabulated_covariance','constant_isotropic','linear_std','random_walk','simplified_mwd']
const fallbackSfDefaults={
  covariance_models:[...pedalDefaultModels,'iscwsa_rev0'],scalar_models:['md_scalar_radius'],requires_covariance:['oriented'],
  method_by_model:Object.fromEntries(pedalDefaultModels.map(model=>[model,'pedal_curve'])),default_method:'traditional',
  formulas_by_method:{traditional:['sfs'],center_vector:allSfFormulas,pedal_curve:allSfFormulas,oriented:['sfe'],ellipsoid_scaling:['sfs'],ellipsoid_distance:['sfs']},
  formula_by_method:{traditional:'sfs',oriented:'sfe',ellipsoid_scaling:'sfs',ellipsoid_distance:'sfs'},covariance_formula:'sfwpts',default_formula:'sfs'
}
export function separationCompatibility(model={}, catalog){
  const policy=catalog?.formulas_by_method?catalog:fallbackSfDefaults
  const kind=model.settings?.uncertainty_model?.type||model.modelVersion
  const method=!model.sfCalculationMethod||model.sfCalculationMethod==='auto'?policy.method_by_model[kind]||policy.default_method:model.sfCalculationMethod
  const formula=!model.sfFormulaModel||model.sfFormulaModel==='auto'?policy.formula_by_method[method]||(policy.covariance_models.includes(kind)?policy.covariance_formula:policy.default_formula):model.sfFormulaModel
  const formulas=policy.formulas_by_method[method]||[]
  const methods=Object.keys(policy.formulas_by_method).filter(key=>!policy.scalar_models.includes(kind)||!policy.requires_covariance.includes(key))
  return {method,formula,methods,formulas,valid:methods.includes(method)&&formulas.includes(formula)}
}
export function resolveSeparationDefaults(model={}, recommendations){
  const {method,formula}=separationCompatibility(model,recommendations)
  return {...model,sfCalculationMethod:method,sfFormulaModel:formula}
}

export function separationValueText(sf,status){
  if(status==='ELLIPSOIDS_OVERLAP')return '不适用（椭球相交）'
  if(status==='ELLIPSOIDS_TOUCH')return '1.000（椭球相切）'
  if(status==='UNBOUNDED')return '∞'
  return sf==null?'—':Number(sf).toFixed(3)
}

export function separationFactorParameterKeys(configuration = {}) {
  const formula=resolveSeparationDefaults(configuration).sfFormulaModel
  const keys=['k']
  if(['sfe','sfwpts'].includes(formula))keys.push('referenceDiameterM','neighborDiameterM')
  if(formula==='sfwpts')keys.push('radiiMarginM','sigmaPaM')
  return keys
}

export function errorParameterRows(configuration = {}) {
  const rows = []
  const axes = ['北坐标', '东坐标', '垂深']
  function append(key, value, section) {
    const [label, unit] = parameterMeta(key)
    const add = (suffix, v) => rows.push({ key, label: label + suffix, value: formatErrorParameter(v, key), unit, section })
    if (Array.isArray(value)) {
      if (Array.isArray(value[0]?.[0])) {
        value.forEach((matrix, i) => matrix.forEach((row, r) => row.forEach((v, c) => add(` · 控制点 ${i + 1} · ${axes[r]} / ${axes[c]}`, v))))
      } else if (Array.isArray(value[0])) {
        value.forEach((row, r) => row.forEach((v, c) => add(` · ${axes[r] || r + 1} / ${axes[c] || c + 1}`, v)))
      } else value.forEach((v, i) => add(` · ${key === 'md_m' ? `控制点 ${i + 1}` : axes[i] || i + 1}`, v))
    } else if (value && typeof value === 'object') {
      Object.entries(value).forEach(([nestedKey, v]) => append(nestedKey, v, label))
    } else add('', value)
  }
  const settings = configuration.settings || {}
  const spec = settings.uncertainty_model || {}
  const kind = spec.type || configuration.modelVersion
  const evaluationKeys = separationFactorParameterKeys(configuration)
  if (evaluationKeys.includes('k') && configuration.k !== undefined) append('k', configuration.k, '评价参数')
  for (const key of modelParameterKeys[kind] || []) {
    if (kind === 'tabulated_covariance' && spec.csv_file && key !== 'csv_file') continue
    if (kind === 'wdw' && key === 'quadrature_order' && spec.propagation_basis === 'midpoint_legacy') continue
    if (spec[key] !== undefined) append(key, spec[key], '误差模型参数')
  }
  if (kind === 'iscwsa') {
    if (settings.error_model !== undefined) append('error_model', settings.error_model, '测量工具误差配置')
    if(settings.tool_error_parameters)append('tool_error_parameters',settings.tool_error_parameters,'工具误差项幅值')
    if(settings.tool_model_parameters)append('tool_model_parameters',settings.tool_model_parameters,'工具标定参数')
    for (const [key, value] of Object.entries(settings.header || {})) {
      if (!['vertical_section_azimuth', 'xcl_representation'].includes(key)) append(key, value, '测量环境参数')
    }
  }
  if (['iscwsa', 'iscwsa_rev0', 'wdw'].includes(kind) && settings.start_cov_nev_m2 !== undefined) {
    append('start_cov_nev_m2', settings.start_cov_nev_m2, '初始条件')
  }
  for (const key of evaluationKeys.filter(key => key !== 'k')) {
    if (configuration[key] !== undefined) append(key, configuration[key], '分离系数公式参数')
  }
  return rows
}

export const radiusMethodNames={auto:'按各井误差模型确定',legacy:'历史兼容半径规则',pedal_curve:'垂足曲线法',ellipsoid_distance:'误差椭球最小距离法',ecou:'不确定椭圆柱法（ECoU）',major_axis:'误差椭球长半轴（简化式）'}
export const distanceMethodNames={all:'三项扫描',closest:'最近距离',normal_plane:'法平面距离',horizontal_plane:'水平面距离'}
export const modelCategory=name=>['iscwsa','wdw'].includes(name)?'standard':'simplified'
export const recommendedRadius=name=>['iscwsa_rev0','md_scalar_radius'].includes(name)?'major_axis':'pedal_curve'
export const separationMethodNames={major_axis_sum:'位置不确定半径线性叠加（项目现行公式）',directional_sum:'井间方向投影半径线性叠加（项目现行公式）',project_rss:'井间方向投影半径平方和开方（项目现行公式）'}

const toolErrorCategoryOrder = Object.freeze(['systematic','random','global','well','within_pad'])
const toolErrorCategoryLabels = Object.freeze({
  systematic: '系统误差', random: '随机误差', global: '全局误差',
  well: '井内相关误差', within_pad: '井场内相关误差',
  unclassified: '未分类传播'
})
const toolErrorCategoryAliases = Object.freeze({
  systematic:'systematic',systematic_error:'systematic',systematicerror:'systematic',
  random:'random',random_error:'random',randomerror:'random',
  global:'global',global_error:'global',globalerror:'global',
  well:'well',well_error:'well',wellerror:'well',
  within_pad:'within_pad',withinpad:'within_pad',within_pad_error:'within_pad'
})
function canonicalToolErrorCategory(term) {
  const raw=term?.category??term?.propagation??term?.error_type??term?.type
  const key=String(raw??'').trim().toLowerCase().replace(/[\s-]+/g,'_')
  if(toolErrorCategoryAliases[key])return toolErrorCategoryAliases[key]
  return 'unclassified'
}
function fallbackToolErrorNames(code='') {
  const key=String(code).toUpperCase()
  let en='ISCWSA survey-tool error term',zh='ISCWSA测斜工具误差项'
  if(/^AB(I)?(XY|Z)/.test(key)){en='Accelerometer bias';zh='加速度计偏置'}
  else if(/^AS(I)?(XY|Z)/.test(key)){en='Accelerometer scale-factor error';zh='加速度计比例因子误差'}
  else if(/^MB(I)?(XY|Z)/.test(key)){en='Magnetometer bias';zh='磁力计偏置'}
  else if(/^MS(I)?(XY|Z)/.test(key)){en='Magnetometer scale-factor error';zh='磁力计比例因子误差'}
  else if(key.startsWith('DBH')){en='Magnetic-declination error related to Earth-field horizontal component';zh='与地磁场水平分量相关的磁偏角误差'}
  else if(key.startsWith('DEC')){en='Magnetic-declination error';zh='磁偏角误差'}
  else if(key.startsWith('MDI')){en='Magnetic dip-angle error';zh='地磁倾角误差'}
  else if(key.startsWith('MFI')){en='Total magnetic-field error';zh='地磁场总强度误差'}
  else if(key==='DRFR'){en='Random measured-depth error';zh='随机测深误差'}
  else if(key==='DRFS'){en='Systematic depth-reference error';zh='系统测深基准误差'}
  else if(key.startsWith('DSF')){en='Depth scale-factor error';zh='测深比例因子误差'}
  else if(key==='DSTG'){en='Drillpipe depth-stretch error';zh='钻杆测深拉伸误差'}
  else if(key==='DSTS'){en='Wireline depth-stretch error';zh='电缆测深拉伸误差'}
  else if(key.startsWith('GXY')){en='Transverse gyro error';zh='横向陀螺误差'}
  else if(key.startsWith('GZ')){en='Axial gyro error';zh='轴向陀螺误差'}
  else if(key.startsWith('ROT-')){en='Rotating-survey-tool sensor error';zh='旋转测斜工具传感器误差'}
  else if(key.startsWith('XYM')){en='XY sensor misalignment error';zh='XY传感器安装失准误差'}
  else if(key==='AMIL'||key==='AMIC'||key==='AMID'){en='Axial magnetic-interference error';zh='轴向磁干扰误差'}
  else if(key==='SAG'||key==='SAGE'){en='BHA sag error';zh='底部钻具组合下垂误差'}
  else if(key==='XCLA'){en='XCL azimuth error term';zh='XCL方位误差项'}
  else if(key==='XCLH'){en='XCL high-side error term';zh='XCL高边误差项'}
  else if(key==='CNA'){en='Linear-cone azimuth error term';zh='线性锥体方位误差项'}
  else if(key==='CNI'){en='Linear-cone inclination error term';zh='线性锥体井斜误差项'}
  else if(key.startsWith('AZ')){en='Azimuth error term';zh='方位误差项'}
  else if(key==='EXT-REF'){en='External azimuth-reference error';zh='外部方位基准误差'}
  return {name_en:`${en} (${code})`,name_zh:`${zh}（${code}）`}
}
export function normalizeToolErrorTerms(terms=[]) {
  return terms.map(term=>{
    const code=String(term?.code??term?.name??'').trim()
    const fallback=fallbackToolErrorNames(code)
    return {...term,code,
      name_en:String(term?.name_en??term?.english_name??term?.professional_name_en??'').trim()||fallback.name_en,
      name_zh:String(term?.name_zh??term?.chinese_name??term?.professional_name_zh??'').trim()||fallback.name_zh,
      category:canonicalToolErrorCategory(term)}
  })
}
export function groupToolErrorTerms(terms = []) {
  const normalized=normalizeToolErrorTerms(terms)
  const groups = toolErrorCategoryOrder
    .map(key => ({ key, label: toolErrorCategoryLabels[key], terms: normalized.filter(term => term.category === key) }))
    .filter(group => group.terms.length)
  const unclassified = normalized.filter(term => term.category === 'unclassified')
  if (unclassified.length) groups.push({ key: 'unclassified', label: toolErrorCategoryLabels.unclassified, terms: unclassified })
  return groups
}
export const separationFormulaLocked=()=>false
export function recommendedSeparationMethod(model={}) { return model.sfMethod||'major_axis_sum' }
export function effectiveSeparationMethod(model={}) {
  return separationFormulaLocked(model)?recommendedSeparationMethod(model):(model.sfMethod||recommendedSeparationMethod(model))
}
export const separationFormulaNames=Object.freeze({
  sfs:'SFs：一般比值模型',
  sfe:'SFe：井眼半径修正模型（Equinor）',
  sfwpts:'SFwpts：WPTS/ISCWSA 模型'
})
export const sfCalculationMethodNames=Object.freeze({
  traditional:'传统分离系数法',
  center_vector:'中心向量法',
  pedal_curve:'垂足线法',
  oriented:'定向分离系数法',
  ellipsoid_scaling:'椭球缩放法',
  ellipsoid_distance:'椭球间距法'
})
export const sfCalculationMethodDescriptions=Object.freeze({
  traditional:'使用两井井轴法平面误差椭圆的长半轴。',
  center_vector:'沿两井中心连线求误差椭球的径向边界。',
  pedal_curve:'沿两井中心连线求误差椭球的支撑半径。',
  oriented:'在两井测量误差独立的假设下，沿井间中心连线求合成误差椭球的径向半径。',
  ellipsoid_scaling:'求两井误差椭球达到临界分离时的缩放系数；椭球相交时仍计算缩放系数。',
  ellipsoid_distance:'计算两井误差椭球间的最短距离；相切时 SF 为 1，相交时 SF 不适用。'
})

export function separationFactorDetails(model={}) {
  model=resolveSeparationDefaults(model)
  const formulaModel=model.sfFormulaModel
  const kind=model.settings?.uncertainty_model?.type||model.modelVersion
  const formulaSpecs=[
    {key:'sfs',label:'SFs',text:'SFs = D / [K(σ₁ + σ₂)]',html:'<mrow><msub><mi>SF</mi><mi>s</mi></msub><mo>=</mo><mfrac><mi>D</mi><mrow><mi>K</mi><mo>(</mo><msub><mi>σ</mi><mn>1</mn></msub><mo>+</mo><msub><mi>σ</mi><mn>2</mn></msub><mo>)</mo></mrow></mfrac></mrow>'},
    {key:'sfe',label:'SFe',text:'SFe = (D − Rᵣ − Rₒ) / [K√(σ₁² + σ₂²)]',html:'<mrow><msub><mi>SF</mi><mi>e</mi></msub><mo>=</mo><mfrac><mrow><mi>D</mi><mo>−</mo><msub><mi>R</mi><mi>r</mi></msub><mo>−</mo><msub><mi>R</mi><mi>o</mi></msub></mrow><mrow><mi>K</mi><msqrt><msup><msub><mi>σ</mi><mn>1</mn></msub><mn>2</mn></msup><mo>+</mo><msup><msub><mi>σ</mi><mn>2</mn></msub><mn>2</mn></msup></msqrt></mrow></mfrac></mrow>'},
    {key:'sfwpts',label:'SFwpts',text:'SFwpts = (D − Rᵣ − Rₒ − Sₘ) / [K√(σ₁² + σ₂² + σₚₐ²)]',html:'<mrow><msub><mi>SF</mi><mi>wpts</mi></msub><mo>=</mo><mfrac><mrow><mi>D</mi><mo>−</mo><msub><mi>R</mi><mi>r</mi></msub><mo>−</mo><msub><mi>R</mi><mi>o</mi></msub><mo>−</mo><msub><mi>S</mi><mi>m</mi></msub></mrow><mrow><mi>K</mi><msqrt><msup><msub><mi>σ</mi><mn>1</mn></msub><mn>2</mn></msup><mo>+</mo><msup><msub><mi>σ</mi><mn>2</mn></msub><mn>2</mn></msup><mo>+</mo><msup><msub><mi>σ</mi><mi>pa</mi></msub><mn>2</mn></msup></msqrt></mrow></mfrac></mrow>'}
  ]
  const mathml=body=>`<math xmlns="http://www.w3.org/1998/Math/MathML" display="block">${body}</math>`
  const method=model.sfCalculationMethod
  if(method==='oriented'){
    formulaSpecs[1].text='SFe = (D − Rᵣ − Rₒ) / (Kσᵣₑₗ)'
    formulaSpecs[1].html='<mrow><msub><mi>SF</mi><mi>e</mi></msub><mo>=</mo><mfrac><mrow><mi>D</mi><mo>−</mo><msub><mi>R</mi><mi>r</mi></msub><mo>−</mo><msub><mi>R</mi><mi>o</mi></msub></mrow><mrow><mi>K</mi><msub><mi>σ</mi><mi>rel</mi></msub></mrow></mfrac></mrow>'
  }
  const formulas=formulaSpecs.map(item=>({key:item.key,label:item.label,text:item.text,mathml:mathml(item.html),selected:item.key===formulaModel}))
  const rows=[]
  const add=(symbol,name,unit,meaning,key,value)=>rows.push({symbol,name,unit,meaning,key,value:key?model[key]??'未设置':value})
  const contact=['ellipsoid_scaling','ellipsoid_distance'].includes(method)
  add('D',contact?'中心连线的投影长度':'两井中心距','m',contact?'两井配对点连线在临界接触公法线方向上的投影。':'两条井眼轨迹配对点之间的中心距。')
  add('K','不确定度扩展系数','无量纲','统一放大位置不确定半径的系数。','k')
  const calculationMethod=model.sfCalculationMethod||'traditional'
  const radiusMeaning={
    traditional:'两井各自位置协方差在井轴法平面上的投影误差椭圆长半轴。',
    center_vector:'中心向量法；分别求两井误差椭球沿井间中心方向的射线交点半径。',
    pedal_curve:'垂足线法；分别求两井误差椭球沿井间中心方向的支撑半径。',
    oriented:'定向分离系数法；由两井协方差合成相对位置协方差，再沿井间方向计算径向不确定度。',
    ellipsoid_scaling:'椭球缩放法；取临界接触公法线方向的支撑半径。标量模型使用等半径球。',
    ellipsoid_distance:'椭球间距法；椭球间距为对应 K 下的最短表面距离；SF 使用临界接触公法线方向的支撑半径。'
  }
  const radiusDefinition=radiusMeaning[calculationMethod]||radiusMeaning.traditional
  if(method==='oriented')add('σᵣₑₗ','合成径向位置不确定度','m','沿中心连线求合成误差椭球的径向半径，两井测量误差按独立处理。',null,'逐测点计算')
  else {
    add('σ₁','正钻井位置不确定半径','m',`${radiusDefinition} 正钻井误差传播模型单独配置。`,null,'逐测点计算')
    add('σ₂','邻井位置不确定半径','m',`${radiusDefinition} 邻井误差传播模型单独配置。`,null,'逐测点计算')
  }
  if(['sfe','sfwpts'].includes(formulaModel)){
    add('Rᵣ','正钻井井眼物理半径','m','按正钻井配对测深读取实测井径。表中数值为缺测备用直径的一半。',null,Number(model.referenceDiameterM||0)/2)
    add('Rₒ','邻井井眼物理半径','m','按邻井配对测深读取实测井径。表中数值为缺测备用直径的一半。',null,Number(model.neighborDiameterM||0)/2)
  }
  if(formulaModel==='sfwpts'){
    add('Sₘ','井间安全裕度','m','在扣除两井物理半径后额外预留的距离。','radiiMarginM')
    add('σₚₐ','前瞻位置不确定度标准差','m','WPTS 公式中的前瞻位置不确定度项。','sigmaPaM')
  }
  const symbols={'σᵣₑₗ':'<msub><mi>σ</mi><mi>rel</mi></msub>',D:'<mi>D</mi>',K:'<mi>K</mi>','σ₁':'<msub><mi>σ</mi><mn>1</mn></msub>','σ₂':'<msub><mi>σ</mi><mn>2</mn></msub>','Rᵣ':'<msub><mi>R</mi><mi>r</mi></msub>','Rₒ':'<msub><mi>R</mi><mi>o</mi></msub>','Sₘ':'<msub><mi>S</mi><mi>m</mi></msub>','σₚₐ':'<msub><mi>σ</mi><mi>pa</mi></msub>'}
  rows.forEach(item=>item.symbolMathml=mathml(symbols[item.symbol]||`<mi>${item.symbol}</mi>`))
  const notes=[`分离系数计算方法：${sfCalculationMethodNames[calculationMethod]||sfCalculationMethodNames.traditional}。${sfCalculationMethodDescriptions[calculationMethod]||sfCalculationMethodDescriptions.traditional}`,`公式模型：${method==='oriented'&&formulaModel==='sfe'?'SFe：井眼半径修正模型（定向变体）':separationFormulaNames[formulaModel]||separationFormulaNames.sfwpts}。`,`半径计算规则：${radiusMeaning[calculationMethod]||radiusMeaning.traditional} 位置协方差由所选轨迹误差传播模型计算。`]
  if(kind)notes.push(`轨迹误差传播模型：${errorModelName(kind)}。`)
  return {formula:formulas.find(item=>item.selected)?.text,definition:notes.join(' '),formulas,parameters:rows,notes,method,rss:['sfe','sfwpts'].includes(formulaModel)}
}
