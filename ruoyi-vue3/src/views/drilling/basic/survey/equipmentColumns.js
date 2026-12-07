const text=(key,label,width=145)=>({key,label,width,text:true})
const n=(key,label,width=145)=>({key,label,width})
const group=(label,children)=>({label,children})
export const equipmentLabels={formations:'地层数据',bha_runs:'钻具组合',stabilizers:'稳定器',motors:'螺杆数据',bits:'钻头数据',drilling_time:'钻时数据',mud_performance:'日钻井液性能',drilling_logs:'钻井日志'}
export const toolGroupTabs=[['bha_runs','钻具组合'],['stabilizers','稳定器'],['motors','螺杆数据'],['bits','钻头数据']]
export const equipmentColumns={
 formations:[text('erathem','界',100),text('system','系',110),text('series','统',110),text('formation','组(阶)',120),text('member','段',90),text('submember','亚段',90),n('design_base_md','设计底界测深(m)'),n('design_base_tvd','设计底界垂深(m)'),n('design_vertical_thickness_m','设计垂厚(m)'),n('design_thickness_m','设计层厚(m)'),n('base_md','底界测深(m)'),n('thickness_m','层厚(m)'),n('completion_base_tvd','完井底部垂深(m)'),n('completion_vertical_thickness_m','完井垂厚(m)'),n('logging_base_elevation_m','测井底部海拔(m)'),text('lithology','岩性描述',260)],
 bha_runs:[n('hole_diameter_mm','井眼尺寸(mm)'),text('combination_no','组合编号'),text('plug_drilling','是否钻塞',100),text('combination_type','组合类型'),group('井段(m)',[n('from_md','自(m)'),n('to_md','至(m)')]),n('sensor_offset_m','测斜传感器距钻头(m)',180),n('l1_m','L1(m)'),n('l2_m','L2(m)'),text('purpose','用途',180),text('source_expression','原件组合表达式',320)],
 stabilizers:[group('使用井段(m)',[n('from_md','自(m)'),n('to_md','至(m)')]),text('stabilizer_no','稳定器序号'),text('stabilizer_type','稳定器型式'),text('model','稳定器型号'),n('in_od_mm','下入外径(mm)'),n('out_od_mm','起出外径(mm)'),n('blade_length_m','稳定器棱长(m)'),n('total_length_m','稳定器总长(m)'),n('blade_center_from_bit_m','棱中心距井底高(m)',175)],
 motors:[group('使用井段(m)',[n('from_md','自(m)'),n('to_md','至(m)')]),text('motor_type','类型'),n('outer_diameter_mm','规格(公称外径mm)',180),text('upper_connection','上端连接螺纹'),text('lower_connection','下端连接螺纹'),text('hole_size_in','适用井眼尺寸(in)'),n('total_length_m','总长(m)'),n('bend_angle_deg','弯角(°)'),text('model','型号',220),text('manufacturer','厂家'),text('serial_no','出厂编号'),group('使用时间(h)',[n('drilling_hours','纯钻时间(h)'),n('reaming_hours','划眼时间(h)')]),n('rop','机械钻速(m/h)'),n('in_axial_clearance_mm','下入轴向间隙(mm)',170),n('out_axial_clearance_mm','起出轴向间隙(mm)',170),text('damage','损坏情况'),text('source_specification','原件规格'),text('source_model','原件型号')],
 bits:[n('diameter_mm','尺寸(mm)'),text('bit_type','钻头类别'),text('model','钻头型号'),text('manufacturer','生产厂家'),group('钻进井段(m)',[n('from_md','自(m)'),n('to_md','至(m)')]),text('formation','所钻地层'),n('footage_m','进尺(m)'),n('rop','机械钻速(m/h)'),group('进尺工作时间(h)',[n('total_hours','合计(h)'),n('drilling_hours','纯钻进(h)'),n('trip_hours','起下钻(h)'),n('reaming_hours','扩划眼(h)')]),n('runs','入井次数')],
 drilling_time:[text('formation','层位',160),n('md','测深(m)'),n('tvd','垂深(m)'),n('lag_md','迟到井深(m)'),n('drilling_time','钻时(min/m)'),n('wob','钻压(kN)'),n('rpm','转盘转速(r/min)'),n('standpipe_pressure','立管压力(MPa)'),n('total_pump_speed','总泵速'),n('pump_strokes','泵冲'),n('flow_rate','排量(L/s)'),n('torque','扭矩(kN·m)'),n('bit_diameter_mm','钻头直径(mm)'),n('hook_load','大钩负荷(kN)'),n('rop','机械钻速(m/h)'),text('lithology','岩性',200)],
 mud_performance:[text('mud_system','钻井液体系',200),text('sample_date','取样日期'),text('sample_time','取样时间',110),n('sample_md','取样测深(m)'),text('sample_point','取样地点'),text('formation','层位'),n('temperature_c','出口温度(℃)'),n('mud_density','密度(g/cm³)'),n('funnel_viscosity_s','漏斗黏度(s)'),n('sand_content_pct','含砂量(%)'),n('ph','PH值'),n('rheology_3rpm','3转'),n('rheology_6rpm','6转'),n('rheology_100rpm','100转'),n('rheology_200rpm','200转'),n('rheology_300rpm','300转'),n('rheology_600rpm','600转'),n('fluid_loss_ml','失水(mL)'),n('filter_cake_mm','泥饼(mm)'),n('plastic_viscosity_mpa_s','塑性黏度(mPa·s)'),n('friction_coefficient','摩擦系数')],
 drilling_logs:[text('date','日期'),text('start_time','起始时间',110),text('end_time','结束时间',110),group('作业井段(m)',[n('from_md','自(m)'),n('to_md','至(m)')]),n('hole_depth_md','测深(m)'),n('daily_footage_m','日进尺(m)'),text('bit_specification','钻头规范',200),n('wob','钻压(kN)'),n('rpm','转速(r/min)'),n('flow_rate','排量(L/s)'),n('standpipe_pressure','泵压(MPa)'),n('mud_density','密度(g/cm³)'),n('viscosity','黏度(s)'),n('fluid_loss_ml','失水(mL)'),n('plastic_viscosity_mpa_s','塑性黏度(mPa·s)'),n('survey_md','测斜点测深(m)'),n('azimuth','方位角(°)'),n('inclination','井斜角(°)'),text('crew','值班干部'),text('work_summary','本日主要工作',260),text('drilling_mode','钻进方式',130)]
}
export const trainingDatasetColumns=[text('index','序号',70),n('md','测深(m)'),n('inclination','井斜角(°)'),n('azimuth','方位角(°)'),n('tvd','垂深(m)'),n('north','北坐标(m)'),n('east','东坐标(m)'),n('horizontal_displacement','水平位移(m)'),n('translation_azimuth','平移方位角(°)'),n('apparent_horizontal_length','视平长(m)'),n('toolface_deg','工具面角(°)'),text('drilling_mode','钻进方式',110),text('formation_description','地层描述',180),text('lithology','岩性',120),text('motor_type','螺杆类型',130),n('motor_specification','规格(mm)'),n('motor_bend_angle','弯角(°)'),text('motor_model','型号',180),n('motor_length_m','长度(m)'),n('wob','钻压(kN)'),text('drilling_speed','钻速',110),n('flow_rate','排量(L/s)'),n('standpipe_pressure','泵压(MPa)'),n('mud_density','密度(g/cm³)'),n('funnel_viscosity_s','漏斗黏度(s)'),n('sand_content_pct','含砂量(%)'),n('ph','PH值'),n('rheology_3rpm','3转'),n('rheology_6rpm','6转'),n('rheology_100rpm','100转'),n('rheology_200rpm','200转'),n('rheology_300rpm','300转'),n('rheology_600rpm','600转'),n('fluid_loss_ml','失水(mL)'),n('filter_cake_mm','泥饼(mm)'),n('zero_length_m','零长段距离(m)'),text('cleaning_status','清洗状态',140),text('cleaning_note','清洗说明',260)]
export const componentColumns=[text('name','钻具名称×规格型号',230),n('outer_diameter_mm','外径(mm)'),n('inner_diameter_mm','内径(mm)'),n('length_m','长度(m)'),n('cumulative_length_m','累计长度(m)'),n('cumulative_weight_kn','累计重量(kN)'),text('manufacturer','生产厂家',180)]
export const flatColumns=columns=>columns.flatMap(c=>c.children||[c])

export const motorDiameters=[38,43,45,54,60,65,73,79,86,89,95,100,102,105,120,127,130,135,146,150,159,165,172,175,178,185,197,203,210,216,228,241,244,286,292,305]

// SY/T 5383—2025 表 1；多种连接螺纹保留为可选项。
export const motorConnections=diameter=>{
 const d=Number(diameter)
 if([38,43,45].includes(d))return {upper:['1 REG'],lower:['1 REG'],hole:'2 1/8～3 3/4'}
 if([54,60,65,73].includes(d))return {upper:['1 1/2 REG'],lower:['1 1/2 REG'],hole:[54,60].includes(d)?'2 3/4～3 3/4':'3 3/8～4 3/4'}
 if([79,86].includes(d))return {upper:['2 3/8 REG','2 3/8 PAC'],lower:['2 3/8 REG','2 3/8 PAC'],hole:d===79?'3 3/4～4 3/4':'4 1/4～5 7/8'}
 if(d===89)return {upper:['2 3/8 REG'],lower:['2 3/8 REG'],hole:'4 1/4～5 7/8'}
 if([95,100,102,105].includes(d))return {upper:['2 7/8 REG'],lower:['2 7/8 REG'],hole:'4 1/4～5 7/8'}
 if([120,127,130,135].includes(d))return {upper:['NC38'],lower:['3 1/2 REG'],hole:d<=127?'5 7/8～7 7/8':'6 1/2～7 7/8'}
 if([146,150].includes(d))return {upper:['4 1/2 REG'],lower:['4 1/2 REG'],hole:'7～8 1/2'}
 if([159,165].includes(d))return {upper:['4 1/2 REG','NC50'],lower:['4 1/2 REG'],hole:'7 3/8～8 3/4'}
 if([172,175,178,185].includes(d))return {upper:['NC50'],lower:d<178?['4 1/2 REG']:['4 1/2 REG','6 5/8 REG'],hole:'8 3/8～9 7/8'}
 if([197,203].includes(d))return {upper:['5 1/2 REG','6 5/8 REG'],lower:['6 5/8 REG'],hole:'9 7/8～12 1/4'}
 if([210,216].includes(d))return {upper:['6 5/8 REG'],lower:['6 5/8 REG'],hole:'9 7/8～12 1/4'}
 if([228,241,244].includes(d))return {upper:d===244?['6 5/8 REG','7 5/8 REG']:['6 5/8 REG'],lower:d===244?['6 5/8 REG','7 5/8 REG']:['6 5/8 REG'],hole:'12 1/4～17 1/2'}
 if([286,292,305].includes(d))return {upper:['7 5/8 REG','8 5/8 REG'],lower:['7 5/8 REG','8 5/8 REG'],hole:'14 1/2～26'}
 return {upper:[],lower:[],hole:''}
}
