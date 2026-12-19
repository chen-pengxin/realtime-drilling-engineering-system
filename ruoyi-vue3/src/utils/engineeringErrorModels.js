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
  sigmaPaM: ['独立位置误差标准差 σₚₐ', 'm'], curveToleranceM: ['轨迹离散弦高误差限 ε', 'm']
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

export function separationFactorParameterKeys(configuration = {}) {
  const keys = ['k', 'referenceDiameterM', 'neighborDiameterM', 'radiiMarginM']
  return effectiveSeparationMethod(configuration) === 'project_rss' ? [...keys, 'sigmaPaM'] : keys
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
export const separationMethodNames={major_axis_sum:'两井位置不确定半径线性叠加',directional_sum:'井间方向投影不确定半径线性叠加',project_rss:'独立位置不确定度平方和开方'}

const toolErrorCategoryOrder = Object.freeze(['systematic','random','global','well','within_pad'])
const toolErrorCategoryLabels = Object.freeze({
  systematic: '系统传播', random: '随机传播', global: '全局相关传播',
  well: '井级相关传播', within_pad: '井组内相关传播', unclassified: '未分类传播'
})
export function groupToolErrorTerms(terms = []) {
  const groups = toolErrorCategoryOrder
    .map(key => ({ key, label: toolErrorCategoryLabels[key], terms: terms.filter(term => term.category === key) }))
    .filter(group => group.terms.length)
  const known = new Set(toolErrorCategoryOrder)
  const unclassified = terms.filter(term => !known.has(term.category))
  if (unclassified.length) groups.push({ key: 'unclassified', label: toolErrorCategoryLabels.unclassified, terms: unclassified })
  return groups
}
export const separationFormulaLocked=(model={})=>(model.radiusMethod||'auto')==='auto'
export function recommendedSeparationMethod(model={}) {
  const kind=model.settings?.uncertainty_model?.type||model.modelVersion||'iscwsa_rev0'
  const radius=(model.radiusMethod||'auto')==='auto'?recommendedRadius(kind):model.radiusMethod
  return radius==='major_axis'?'major_axis_sum':'directional_sum'
}
export function effectiveSeparationMethod(model={}) {
  return separationFormulaLocked(model)?recommendedSeparationMethod(model):(model.sfMethod||recommendedSeparationMethod(model))
}
export function separationFactorDetails(model={}) {
  const radius=model.radiusMethod||'auto'
  const kind=model.settings?.uncertainty_model?.type||model.modelVersion
  const selectedSfMethod=effectiveSeparationMethod(model)
  const method=radius==='auto'?recommendedRadius(kind):radius==='legacy'?(selectedSfMethod==='major_axis_sum'?'major_axis':'pedal_curve'):radius
  const rss=selectedSfMethod==='project_rss',ellipsoid=method==='ellipsoid_distance'
  const distance=model.distanceMethod||'all'
  const interval=ellipsoid?'Dₙ':'D_c'
  const formula=`SF = D / [K × ${rss?'√(r₁² + r₂² + σₚₐ²)':'(r₁ + r₂)'}]`
  const distanceFormula=`D = max(${interval} − (d₁ + d₂)/2 − Sₘ, 0)`
  const selectedDistance={all:'分别执行最近距离、法面和水平面扫描；中心距取最小值，分离系数取最不利值。',closest:'取正钻井测点至邻井轨迹的最近点，计算两点的中心距离。',normal_plane:'取邻井轨迹与正钻井测点法平面的交点；有多个交点时取最近交点。',horizontal_plane:'取邻井轨迹与正钻井测点所在水平面的交点；有多个交点时取最近交点。'}[distance]
  const notes=[selectedDistance||'按所选距离关系配对两井测点。','下标 1 表示正钻井，下标 2 表示邻井；Cᵢ 为 1σ 位置协方差矩阵，K 在分离系数分母中统一使用。']
  if(radius==='auto')notes.push(`各井按轨迹版本的误差模型分别计算 rᵢ；下列半径公式对应当前默认模型${kind?`“${errorModelName(kind)}”`:''}。`)
  if(radius==='legacy')notes.push('历史兼容半径规则按分离系数组合选择长半轴半径或方向投影半径。')
  const parameters=[]
  const add=(symbol,name,unit,meaning,key)=>parameters.push({symbol,name,unit,meaning,value:key===undefined?'逐测点计算':model[key]??'未设置',key})
  add('SF','分离系数','无量纲','有效井间距与两井位置不确定度组合值之比。')
  add('D','有效井间距','m','从所选中心间隔扣除两井半径和井间安全裕度，负值取 0。')
  add('D_c','井眼中心距','m',selectedDistance||'所配对两井测点的中心距离。')
  add('d₁','正钻井井眼直径','m','正钻井井眼的物理直径。','referenceDiameterM')
  add('d₂','邻井井眼直径','m','邻井井眼的物理直径。','neighborDiameterM')
  add('Sₘ','井间安全裕度','m','在井眼物理半径之外预留的井间距离；取 0 时不增加预留距离。','radiiMarginM')
  add('K','不确定度扩展系数','无量纲','两井 1σ 位置不确定度的统一放大倍数。','k')
  const radiusMeaning=radius==='auto'?'按该井轨迹版本绑定的误差模型计算。':`按${radiusMethodNames[radius]||radiusMethodNames.major_axis}计算。`
  add('r₁','正钻井位置不确定半径','m',radiusMeaning+'不等同于井眼物理半径。')
  add('r₂','邻井位置不确定半径','m',radiusMeaning+'不等同于井眼物理半径。')
  add('Cᵢ','位置协方差矩阵','m²','对应测点北向、东向、垂向位置误差的 1σ 协方差；标量半径模型按等效球体处理。')
  if(rss)add('σₚₐ','独立位置误差标准差','m','与两井位置误差独立的附加位置误差，仅参与平方和开方组合。','sigmaPaM')

  // Only fixed mathematical markup is emitted. Configuration values and
  // instrument names remain Vue text bindings in the formula component.
  const mi=s=>`<mi>${s}</mi>`,mo=s=>`<mo>${s}</mo>`,mn=s=>`<mn>${s}</mn>`,row=(...s)=>`<mrow>${s.join('')}</mrow>`
  const sub=(s,i)=>`<msub>${s}${i}</msub>`,sup=(s,i)=>`<msup>${s}${i}</msup>`,sqrt=s=>`<msqrt>${s}</msqrt>`
  const frac=(a,b)=>`<mfrac>${a}${b}</mfrac>`,br=s=>row(mo('('),s,mo(')')),eq=(a,b)=>row(a,mo('='),b)
  const r=i=>sub(mi('r'),mn(i)),c=sub(mi('C'),mi('i')),ri=sub(mi('r'),mi('i'))
  const dc=sub(mi('D'),mi('c')),dn=sub(mi('D'),mi('n')),sm=sub(mi('S'),mi('m')),sigma=sub(mi('σ'),mi('pa'))
  const square=s=>sup(s,mn(2)),vector=s=>`<mi mathvariant="bold">${s}</mi>`,u=vector('u'),n=vector('n'),delta=row(mo('Δ'),vector('x'))
  const transpose=s=>sup(s,mi('T'))
  const combined=rss?sqrt(row(square(r(1)),mo('+'),square(r(2)),mo('+'),square(sigma))):br(row(r(1),mo('+'),r(2)))
  const mathml=s=>`<math xmlns="http://www.w3.org/1998/Math/MathML" display="block">${s}</math>`
  const formulas=[{key:'sf',label:'分离系数',text:formula,mathml:mathml(eq(mi('SF'),frac(mi('D'),row(mi('K'),mo('×'),combined))))},
    {key:'distance',label:'有效井间距',text:distanceFormula,mathml:mathml(eq(mi('D'),row(mi('max'),br(row(ellipsoid?dn:dc,mo('−'),frac(row(sub(mi('d'),mn(1)),mo('+'),sub(mi('d'),mn(2))),mn(2)),mo('−'),sm,mo(','),mn(0))))))}]
  let radiusFormula
  if(method==='major_axis'){
    radiusFormula='rᵢ = √(λₘₐₓ(Cᵢ))'
    formulas.push({key:'radius',label:'长半轴半径',text:radiusFormula,mathml:mathml(eq(ri,sqrt(row(sub(mi('λ'),mi('max')),br(c)))))})
    add('λₘₐₓ(Cᵢ)','位置协方差矩阵最大特征值','m²','其平方根为 1σ 误差椭球的长半轴长度。')
  }else if(method==='ecou'){
    const p=sub(mi('P'),mi('i')),t=sub(vector('t'),mi('i')),v=sub(vector('v'),mi('i')),m=sub(mi('M'),mi('i'))
    radiusFormula='Pᵢ = I − tᵢtᵢᵀ；vᵢ = Pᵢu；Mᵢ = PᵢCᵢPᵢ；rᵢ = 1/√(vᵢᵀMᵢ⁺vᵢ)'
    formulas.push({key:'ecou-plane',label:'法平面投影',text:'Pᵢ = I − tᵢtᵢᵀ；vᵢ = Pᵢu；Mᵢ = PᵢCᵢPᵢ',mathml:mathml(row(eq(p,row(mi('I'),mo('−'),t,transpose(t))),mo(';'),eq(v,row(p,u)),mo(';'),eq(m,row(p,c,p))))},
      {key:'radius',label:'椭圆柱方向半径',text:'rᵢ = 1/√(vᵢᵀMᵢ⁺vᵢ)',mathml:mathml(eq(ri,frac(mn(1),sqrt(row(transpose(v),sup(m,mo('+')),v)))))})
    for(const [symbol,name,unit,meaning] of [['tᵢ','井轨迹单位切向量','无量纲','对应井眼测点处的轨迹方向。'],['I','单位矩阵','无量纲','三阶单位矩阵。'],['Pᵢ','法平面投影矩阵','无量纲','将向量投影到该井轨迹切向量的法平面。'],['vᵢ','井间方向的法平面投影','无量纲','井间单位方向向量 u 在该井法平面内的投影。'],['Mᵢ','法平面位置协方差矩阵','m²','位置协方差矩阵 Cᵢ 在该井法平面内的投影。'],['Mᵢ⁺','法平面协方差矩阵的广义逆','m⁻²','用于计算椭圆截面与井间方向射线的交点。']])add(symbol,name,unit,meaning)
    notes.push('ECoU 公式适用于法平面内的非退化方向；井间方向沿椭圆柱轴线时半径无界，SF 取 0。零方差方向由退化截面的边界处理。')
  }else{
    const axis=ellipsoid?n:u
    radiusFormula=`rᵢ = √(${ellipsoid?'n':'u'}ᵀCᵢ${ellipsoid?'n':'u'})`
    formulas.push({key:'radius',label:'方向支撑半径',text:radiusFormula,mathml:mathml(eq(ri,sqrt(row(transpose(axis),c,axis))))})
  }
  if(ellipsoid){
    const rn=i=>sqrt(row(transpose(n),sub(mi('C'),mn(i)),n))
    const normalBoundary=rss?sqrt(row(square(rn(1)),mo('+'),square(rn(2)),mo('+'),square(sigma))):br(row(rn(1),mo('+'),rn(2)))
    formulas.push({key:'normal',label:'公共分离法线',text:'n = arg max‖n‖=1 [nᵀΔx − K·组合半径(n)]',mathml:mathml(eq(n,row(`<munder><mo>arg max</mo>${row(mo('‖'),n,mo('‖'),mo('='),mn(1))}</munder>`,mo('['),transpose(n),delta,mo('−'),mi('K'),normalBoundary,mo(']'))))},
      {key:'normal-distance',label:'法线方向中心间隔',text:'Dₙ = nᵀΔx',mathml:mathml(eq(dn,row(transpose(n),delta)))})
    add('Dₙ','公共法线方向中心间隔','m','两井中心位移在公共分离法线方向上的投影，用于此方法的距离扣减。')
    add('n','误差椭球公共单位分离法线','无量纲','按所选线性叠加或平方和开方组合求解的分离法线。')
  }
  if(method!=='major_axis'){
    add('Δx','井间中心位移向量','m','邻井配对测点位置减去正钻井测点位置。')
    if(!ellipsoid)add('u','井间单位方向向量','无量纲','u = Δx/‖Δx‖；两井中心重合时由重合边界条件处理。')
    notes.push('上标 T 表示矩阵或向量转置；max(a, 0) 表示 a 与 0 中的较大值。')
  }
  const ci=sub(mi('C'),mi('i')),pi=sub(mi('P'),mi('i')),vi=sub(vector('v'),mi('i')),ti=sub(vector('t'),mi('i')),matrix=sub(mi('M'),mi('i'))
  const symbols={'SF':mi('SF'),'D':mi('D'),'D_c':dc,'Dₙ':dn,'d₁':sub(mi('d'),mn(1)),'d₂':sub(mi('d'),mn(2)),'Sₘ':sm,'K':mi('K'),'r₁':r(1),'r₂':r(2),'Cᵢ':ci,'σₚₐ':sigma,'λₘₐₓ(Cᵢ)':row(sub(mi('λ'),mi('max')),br(ci)),'Δx':delta,'u':u,'n':n,'I':mi('I'),'Pᵢ':pi,'vᵢ':vi,'tᵢ':ti,'Mᵢ':matrix,'Mᵢ⁺':sup(matrix,mo('+'))}
  for(const parameter of parameters)parameter.symbolMathml=mathml(symbols[parameter.symbol])
  const definition=notes.join(' ')
  return {formula,definition,distanceFormula,radiusFormula,formulas,parameters,notes,method,rss}
}
