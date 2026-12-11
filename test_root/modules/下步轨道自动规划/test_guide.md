# 五类规划场景覆盖

## ① 测试数据

- `test_data/planning/cases50.json`固定50个用例，增斜BUILD、降斜DROP、扭方位TURN、稳斜微调HOLD、绕障OBSTACLE各10例；`case_id`唯一，不从失败用例中筛选成功子集。
- 起点MD=1000 m、N=E=0、TVD=1000 m；起始井斜30～34.5°、方位20～29°；每例`history`含MD0和1000的实测基线及井口原点，末点与规划起点一致。BUILD终端增斜10°，DROP降斜10°，TURN扭方位10°，HOLD井斜微调0.1°；OBSTACLE增斜20°并在直达弦线附近布置一口邻井。
- 直线—圆弧—直线3段，单段3～600 m，狗腿度≤6°/30m，SF≥1.5、中心距≥5 m、中靶误差≤0.5 m。每例含构造靶点时使用的参考轨迹`target_construction_geometry`，它只用于复核靶点坐标，不作为可行解或系统求解结果。
- `test_data/planning/infeasible.json`为负例：目标(10000,10000,10000)、仅1段且段长≤10 m，不计入50例成功率分母。`box.json`是靶盒附加例，也不计入分母。

## ② 测试环境

- 待测项目`realtime-drilling-engineering-system`，Python虚拟环境和固定wellpath数值引擎；现有`PlanningInput`及`execute_planning`执行实际多算法调度，不替换为预存答案。
- Chromium可见窗口：再规划输入、已提交作业、历史结果和导出操作。
- Python标准库JSON/CSV、NumPy：记录50次首次调用及独立结果审计。运行目录固定本项目根目录。

## ③ 实操方法

1. 在项目根目录执行`./deploy/local.sh status`，三服务均为RUNNING后打开`http://127.0.0.1:5173`登录。在“工程项目管理”新建本次独立测试工程`TEST_GUIDE_PLAN_20261211`并记录ID；禁止使用或修改已有实验井。创建起点实测版本时用MD0和1000的同姿态测点，将起点原点设为`(−1000 sin(I)cos(A),−1000 sin(I)sin(A),1000−1000 cos(I))`，使MD1000正好到达用例起点；每个不同起始姿态使用独立井眼。
2. 先读取50例并校验数量、场景数量、唯一ID和参数。将`target_construction_geometry`按独立最小曲率公式复算，确认靶点坐标及单位；检查测量历史与规划起点一致，并记录绕障约束。参考轨迹不要求满足障碍约束，不作为已知可行答案。如发现字段、单位或起点不一致，记录数据无效并修复后整套重新运行；合法输入求解失败须保留，不能删除失败例抬高成功率。
3. 在未同时运行其他数值压测的终端执行完整50例。该命令只运行数值调度并写本地结果，不调用业务保存接口：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   PYTHONPATH=algorithm-server algorithm-server/.venv/bin/python - <<'PY'
   import csv,json,os,time
   from pathlib import Path
   from app.schemas import PlanningInput
   from app.tasks.replanning.execution import execute_planning,close_planning_workers
   root=Path('test_root/test_data');out=root/'results/planning/first_attempt'
   out.mkdir(parents=True,exist_ok=True)
   assert not (out/'summary.csv').exists(),'结果目录已有记录；先保存本轮编号，不覆盖首次结果'
   os.environ['DRILLING_SCAN_CACHE']=str(out/'scan-cache.sqlite')
   cases=json.loads((root/'planning/cases50.json').read_text())
   assert len(cases)==50 and len({c['case_id'] for c in cases})==50
   records=[]
   try:
       for c in cases:
           data={k:v for k,v in c.items() if k not in ['case_id','scene','target_construction_geometry']}
           q=PlanningInput.model_validate(data);started=time.perf_counter();error=''
           try:r=execute_planning(q)
           except Exception as e:r={'status':'ERROR','feasible_solution':False};error=type(e).__name__
           seconds=time.perf_counter()-started
           (out/f"{c['case_id']}.json").write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str))
           records.append(dict(case_id=c['case_id'],scene=c['scene'],attempt=1,
               status=r.get('status'),feasible=bool(r.get('feasible_solution')),
               converged=bool(r.get('solver_converged')),elapsed_s=seconds,
               target_error_m=r.get('target_error'),error=error))
           with (out/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
               w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)
           print(c['case_id'],r.get('status'),round(seconds,3),flush=True)
   finally:close_planning_workers()
   PY
   ```

4. 在可见再规划页面分别执行五类各第一例。选择对应实钻井眼末点，输入JSON目标和终端姿态，段式直线—圆弧、总段数3、圆弧模型最小曲率、最大狗腿6、段长3～600、SF1.5、中心距5、扫描“三项扫描”；求解器选全部并行，保持30 s系统等待配置，记录实际配置。绕障例先在同一测试井组导入其`obstacles`，保存参与邻井。
5. 页面若按自动识别归为“偏离/防碰”等运行分类，记录实际识别依据；验收的五类按起终姿态和绕障约束实际覆盖判断，不能只核对场景下拉选项。自动告警触发的任务应复用触发时的场景结果，不能因再次识别额外等待。
6. 每例只提交一次；内部全部并行的多个数值求解器属于一次作业，不计多次人工尝试。手动改种子、重试、改目标所得结果另列，不替换首次结果。
7. 提交同井眼第二次作业测试排队/运行阻止；原任务结束后再次提交应允许，同时提交另一井眼也应允许。保存请求状态及任务关联。
8. 将数值结果按下一章逐例审计；计成功率时仅使用首次可行且全部约束及中靶通过的结果。停用本次自动任务，删除本次告警、规划、输入快照及工程层级，核对本次ID的关联行数为0。

## ④ 结果展示

- `test_data/results/planning/first_attempt/summary.csv`：50条首次结果；同目录每个`case_id.json`是该次真实返回结果，保留失败和超时。
- `test_data/results/planning/browser_cases.csv`：`case_id,wellbore_id,plan_id,scene_basis,submitted_at,status,feasible,queue_duplicate_blocked,running_duplicate_blocked,after_complete_allowed`。
- `success_rate.csv`：每类及总体的`total,success,failed,timeout,infeasible,invalid_data,success_rate`；配置、页面结果及脱敏响应放入`browser/`。

## ⑤ 结果分析

- 五类均有真实输入和首次运行结果；每类10例、总计50例。有效测试集不足50例则本指标未完成。
- 场景判据检查实际轨迹：增斜、降斜分别为终端井斜相对起点增加/减小10°，扭方位为终端方位变化10°，稳斜微调为井斜变化0.1°；绕障例必须有真实邻井并通过防碰约束，不能只显示“绕障”标签。
- 同井眼作业提交后至结束前禁止再次提交，包含排队；完成后允许，其他井眼不被同一把锁阻塞。任一不符记功能失败。

# 不少于50个用例的一次规划成功率

## ① 测试数据

- `test_data/planning/cases50.json`固定50例，五类各10例；使用“五类规划场景覆盖”章节产生的同一批`test_data/results/planning/first_attempt/`首次结果，不额外重跑以替换失败例。
- `test_data/planning/infeasible.json`及`box.json`是附加测试，不混入分母；异常或错误输入须先修复后重新执行完整冻结集。

## ② 测试环境

- 本项目Python标准库JSON/CSV；当前数值结果和“狗腿度、造斜率与全邻井防碰约束满足率”“0.5米中靶精度与靶盒中靶概率”两章独立审计。
- Chromium用于核对首次任务和历史记录，不通过再次点击生成来替换首次状态。

## ③ 实操方法

1. 冻结50例文件，计算SHA-256；执行首章唯一一次完整运行并保留全部50份输出，失败和超时也必须有记录。
2. 完成后续两章审计，为每例在`test_data/results/planning/success_audit.csv`登记`case_id,constraints_pass,target_pass`，布尔值只能为`true/false`。没有轨迹、缺邻井或未完成复核均填false，不能空白。
3. 运行下列统计，缺结果或重复ID会直接失败：

   ```bash
   algorithm-server/.venv/bin/python - <<'PY'
   import csv,json,hashlib
   from pathlib import Path
   root=Path('test_root/test_data');source=root/'planning/cases50.json'
   cases=json.loads(source.read_text());out=root/'results/planning'
   rows=list(csv.DictReader((out/'first_attempt/summary.csv').open(encoding='utf-8-sig')))
   audit=list(csv.DictReader((out/'success_audit.csv').open(encoding='utf-8-sig')))
   ids={c['case_id'] for c in cases}
   assert len(cases)==len(rows)==len(audit)==50 and len(ids)==50
   assert {r['case_id'] for r in rows}=={r['case_id'] for r in audit}==ids
   assert len({r['case_id'] for r in rows})==len({r['case_id'] for r in audit})==50
   checks={r['case_id']:r for r in audit};records=[]
   for scene in ['BUILD','DROP','TURN','HOLD','OBSTACLE','ALL']:
       group=[r for r in rows if scene=='ALL' or r['scene']==scene];success=0
       for r in group:
           a=checks[r['case_id']]
           assert a['constraints_pass'] in ['true','false'] and a['target_pass'] in ['true','false']
           ok=(r['attempt']=='1' and r['feasible'].lower()=='true'
               and r['status'] in ['SUCCESS','FEASIBLE_NOT_CONVERGED']
               and a['constraints_pass']=='true' and a['target_pass']=='true')
           success+=int(ok)
       records.append([scene,len(group),success,len(group)-success,success/len(group)*100])
   with (out/'success_rate.csv').open('w',encoding='utf-8-sig',newline='') as f:
       w=csv.writer(f);w.writerow(['scene','total','success','non_success','success_rate_pct']);w.writerows(records)
   print('input_sha256',hashlib.sha256(source.read_bytes()).hexdigest());print(records)
   PY
   ```

4. 单独列出失败、超时、无可行解及未收敛可行例，附首次原因与审计值；重新求解的结果使用新轮次文件，保留原统计。
5. 页面历史核对首轮任务ID，不使用预存案例答案。保存统计与输入哈希，删除本次任务关联。

## ④ 结果展示

- `test_data/results/planning/success_audit.csv`为逐例独立约束与中靶审计；`success_rate.csv`为五类和总计的次数/百分比。
- `first_attempt/`保留50份真实输出及首次汇总；输入SHA-256写入`test_data/results/planning/input_sha256.txt`。

## ⑤ 结果分析

- 总集≥50例、覆盖五类、首轮至少48/50例可行且约束与中靶全部通过，才满足≥95%。本集50例，47例成功为94%，判失败。
- `FEASIBLE_NOT_CONVERGED`须工程审计通过才计可行成功，并单列其未收敛状态；无轨迹、无解、超时、失败及未审计例计非成功。
- 缺例、删失败例、改种子后覆盖首次结果、用只调用场景识别的请求计成功均不合格。

# 狗腿度、造斜率与全邻井防碰约束满足率

## ① 测试数据

- `test_data/planning/cases50.json`全部50例和本次`first_attempt`真实输出；每例最大狗腿、井斜角变化率及方位角变化率均为6°/30m，绕障例需对全部输入邻井审计。
- `test_data/planning/infeasible.json`不可达目标；附加负例将最小段长设601、最大设600，用于输入拒绝，不能启动求解。
- 边界复核使用接近6°/30m的两测点、359°跨0°方位和正负造斜率；建模约束与复算符号必须区分。

## ② 测试环境

- 本项目Python虚拟环境、NumPy/SciPy；本项目最终三项扫描作为第二条安全复核链。
- Python标准库三角公式独立复算区间狗腿；Chromium核对页面约束、审计、无解说明和备选方案。

## ③ 实操方法

1. 完成上一章50例运行，逐例加载输出`trajectory`和`segments`。记录目标约束及每口障碍井的ID/版本，禁止只审计最危险一口。
2. 运行独立区间审计并输出逐段值：

   ```bash
   PYTHONPATH=algorithm-server algorithm-server/.venv/bin/python - <<'PY'
   import csv,json,math
   from pathlib import Path
   root=Path('test_root/test_data');out=root/'results/planning';records=[]
   for c in json.loads((root/'planning/cases50.json').read_text()):
       r=json.loads((out/'first_attempt'/f"{c['case_id']}.json").read_text())
       points=r.get('trajectory') or []
       for a,b in zip(points,points[1:]):
           length=b['md']-a['md'];assert length>0,'返回轨迹MD不递增'
           def direction(p):
               i,z=map(math.radians,[p['inclination'],p['azimuth']])
               return [math.sin(i)*math.cos(z),math.sin(i)*math.sin(z),math.cos(i)]
           u,v=direction(a),direction(b)
           cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
           beta=math.atan2(math.sqrt(sum(x*x for x in cross)),sum(x*y for x,y in zip(u,v)))
           dls=math.degrees(beta)*30/length
           build=(b['inclination']-a['inclination'])*30/length
           turn=((b['azimuth']-a['azimuth']+180)%360-180)*30/length
           records.append([c['case_id'],a['md'],b['md'],dls,build,turn,dls<=6+1e-6])
   with (out/'interval_constraints.csv').open('w',encoding='utf-8-sig',newline='') as f:
       w=csv.writer(f);w.writerow(['case_id','from_md','to_md','dls_deg30m','build_deg30m','turn_deg30m','dls_pass']);w.writerows(records)
   print(out/'interval_constraints.csv')
   PY
   ```

3. 对各段检查`length`在本例边界内，并检查`abs(build)≤6`、`abs(turn)≤6`。降斜为负号，不能只检查`build≤6`放过过大负值。对输入启用的工具面变化上限一并核对。
4. 对每条可行结果从规划起点MD起，以1 m、三项扫描与每口输入邻井完整复核，核对误差模型、k、SF下限、中心距下限及测量历史与原求解一致。保存每井最小SF、最小中心距和对应两井MD；无交点方法明确记录，任何失败井对使防碰审计不通过。
5. 在页面执行不可达负例，保存无解原因、违反约束名称、最接近可行的备选及其未满足项。若没有备选，记该项缺失；不能把不安全备选显示成可行方案。执行段长倒置负例，确认输入层阻止。
6. 刷新保存结果，检查审计、邻井版本和约束仍与原任务一致；删除本次测试任务及副本配置。

## ④ 结果展示

- `test_data/results/planning/interval_constraints.csv`逐区间狗腿、造斜率、扭方位率。
- `constraint_audit.csv`：`case_id,plan_id,segment,length,min_length,max_length,dls,build_rate,neighbor_id,neighbor_version,min_sf,sf_limit,min_distance,distance_limit,pass`；单井数据按井对单独行记录。
- `infeasible/`保存无解响应、原因截图、备选轨道及残余违反量；`case_constraint_summary.csv`保存每例全部约束通过与否。

## ⑤ 结果分析

- 对所有被标记可行的输出，狗腿、造斜率范围、段长及全邻井防碰必须100%满足；数值比较容差只允许10⁻⁶的浮点误差，不放宽工程门槛。
- 无可行解必须明确原因并给最接近可行备选及未满足项；没有原因、没有备选或把违反约束结果标为可行均不合格。
- 输出无轨迹、失败井对、缺邻井、历史段混入规划段SF最小值、复算不一致均不能记通过。无解样例正确拒绝是容错通过，不计一次规划成功。

# 单次规划10秒时效

## ① 测试数据

- `test_data/planning/cases50.json`50例首次执行及页面五例；沿用同一输入、全部邻井和约束。
- 冷启动、预热后及后台实时防碰并发三种工况各独立编号；不能用简化段数、删除邻井、关闭约束的数据替代。

## ② 测试环境

- 本项目实际求解器调度；Python`time.perf_counter`、系统算法计时、Java网关总耗时和ChromiumNetwork/Performance。
- 记录CPU、内存、实际数值进程并发配置、求解器、随机种子、迭代/函数上限；不在运行中暗改资源。

## ③ 实操方法

1. 运行首章命令，保留首次`elapsed_s`和每例结果中的算法实际耗时；记录系统等待上限30 s及所有生效求解参数。验收门槛仍为10 s，不把上限30 s解释成指标。
2. 在页面五类各第一例，提交前开启Network和Performance，分别记录点击提交、服务器接收、数值开始、最终约束复核结束、结果保存、页面结果可见时刻。
3. 计算`数值执行+最终工程校验`的单次计算耗时，同时单列排队时间、网关总耗时和点击到可见耗时。自动触发场景还单列触发到计算开始等待；已有场景识别结果应直接复用。
4. 首次冷启动、预热后各测一轮；再开启本次测试井50邻井实时防碰，重复五个规划例。保留超时和429等资源拒绝，不只挑最快成功例。
5. 记录全部并行实际启动的进程数量以及停止其他求解器时间。执行中同井眼第二次提交应被阻止；不要把重复请求排队造成的慢样本混作正常首次输入。
6. 保存三层计时和原始性能记录，清理新增任务。

## ④ 结果展示

- `test_data/results/planning/timing.csv`：`case_id,load,run,solver,parallel_processes,queue_s,numerical_s,verification_s,computation_s,gateway_s,client_visible_s,status,feasible,limit_s,pass`。
- `timing/`保存脱敏HAR、Performance、求解配置及服务计时；每工况输出次数、最大值、P50/P95和超10 s次数。

## ⑤ 结果分析

- 每次规划计算含最终约束校验≤10 s，且输出经约束审计才算满足时效。超时返回、快速失败或10 s内仅有未校验中间曲线均不合格。
- 算法时效、排队及端到端分别列示，不能拿算法内核耗时代替用户完整等待。平均≤10 s不抵消单次超限。
- 本项目当前默认等待30 s只说明可配置行为，不构成10 s验收证据；真实结果超过10 s即按附件判不合格。

# 0.5米中靶精度与靶盒中靶概率

## ① 测试数据

- `test_data/planning/cases50.json`全部点靶，无地层干扰，目标三坐标与首次输出逐例比较。
- `test_data/planning/box.json`为BOX-01，靶盒纵向/横向容差各5 m、垂向3 m、轴向20°；使用与BUILD-01相同名义目标及姿态。
- 附加边界：末点偏离0.4999、0.5、0.5001 m的审计输入，只用于判断界限，不能冒充实际规划输出。概率复核随机种子固定20261211、样本量100000。

## ② 测试环境

- 本项目数值输出、Chromium规划结果与报告；Python标准库和NumPy用于独立坐标积分与Monte Carlo概率校验。
- 终端位置协方差必须取本次误差模型传播结果，单位m²；不能任意假设协方差后声称验证了系统中靶概率。

## ③ 实操方法

1. 完成50例首次执行，用每个输出轨道的MD/井斜/方位从本例起点独立重新积分；采用防碰模块精度章的最小曲率双精度公式，禁止直接读取返回`target_error`作为唯一证据。
2. 计算末点与设计靶心`e=sqrt((N-Nt)²+(E-Et)²+(TVD-TVDt)²)`；同时核对独立积分末点与返回末点差≤0.01 m。原始末点和四舍五入展示值分别保存。
3. 在页面对BOX-01新建靶盒，输入5/5/3 m允许偏差、轴向20°，执行规划，查看返回及报告是否包含中靶概率、误差模型、置信口径和终端协方差。若字段不存在，登记“未输出中靶概率”，不能只凭末点在盒内判概率项通过。
4. 若系统提供均值μ和协方差Σ，校验Σ对称且半正定，单位m²；固定NumPy种子20261211，从`N(μ,Σ)`采100000点，按轴向20°旋转到盒体坐标，再判断`|纵向|≤5、|横向|≤5、|垂向|≤3`。倾斜靶盒还必须应用其倾角/倾向，不能只旋转水平轴。
5. `p_ref=中盒点数/100000`，标准误差`se=sqrt(p_ref*(1-p_ref)/100000)`；保存系统概率及`abs(p_system-p_ref)`。若系统概率来自不同分布/置信口径，先记录并统一假设后比较，不比较不相同的概率定义。
6. 运行0.5 m边界判定：0.4999/0.5应通过、0.5001不通过；页面使用未舍入数值。导出轨迹、概率与配置并清理本次靶盒和任务。

## ④ 结果展示

- `test_data/results/planning/target_error.csv`：`case_id,target_n,target_e,target_tvd,recomputed_n,recomputed_e,recomputed_tvd,returned_error_m,recomputed_error_m,reintegration_diff_m,pass`。
- `target_probability.csv`：`case_id,mean_n,mean_e,mean_tvd,covariance_source,shape,seed,samples,p_system,p_reference,se,absolute_diff,method_present,pass`。
- `targets/`保存系统轨迹、靶盒参数、终端协方差与实际报告。

## ⑤ 结果分析

- 每条可行轨道独立复算中靶误差≤0.5 m；任一超限不合格。不能用分轴各≤0.5 m替代三维距离≤0.5 m。
- 靶盒必须输出有明确定义、在[0,1]内的概率。相同高斯假设下与100000次独立Monte Carlo参考差≤`max(3se,0.005)`；无概率、无误差依据或以1/0代替概率均不合格。
- 此项只证明给定无地层干扰及误差模型假设下的精度/概率，不把名义中靶距离解释成现场必然命中。

# 分段轨道表与设计软件交换文件

## ① 测试数据

- 使用`test_data/planning/cases50.json`五类各第一例的真实可行输出，包含直线、圆弧、方位变化与绕障。
- `test_data/formats/{COMPASS,WELLPLAN,LANDMARK,DRILLPLAN}.csv`为支持字段命名的参考预设；不当作商业软件实际导入成功凭据。
- 滑动/复合响应固定K滑=10、K复=1°/30m；包含零曲率直线段及曲率在两响应之间的段，超出可实现区间时应明确标记。

## ② 测试环境

- Chromium再规划结果和轨道设计表下载；LibreOffice Community查看表格；Python现有标准交换读回函数。
- 免费CSV/XML检查器由Python承担；主流设计软件兼容性以数据接收方实际导入回执核对，不要求为编写指南购买软件。

## ③ 实操方法

1. 页面打开五类真实结果，确认任务ID、井眼、版本及配置；记录段数。打开每段参数与轨道设计表，核对段长、起终MD、井斜、方位、狗腿、工具面、滑动和复合比例及进尺。
2. 设置K滑10/K复1并保存本次配置，生成相同输入的新方案；检查可实现段`K目标=p×10+(1-p)×1`、比例和为1、各比例在[0,1]，进尺和为段长。超出响应范围的段应标注，不能裁成0或1伪装可实现。
3. 最小曲率圆弧段核对起始工具面及沿段派生工具面，不能把“起始工具面角”错误写成全段恒定。恒工具面模型另按其模型定义核对，不混用两类模型结果。
4. 点击“导出CSV”“导出WITSML”，同时导出包含分段参数的工程设计报告。直接保存系统下载，不手工补列后称输出完备。
5. 使用项目`app.adapters.standard_exchange.import_data`逐文件读回CSV/XML，比较点数、MD、井斜、方位与原任务；XML执行`validate_xml`。核对长度m、角度deg、方位基准、井口和测深基准不丢失。
6. 将交换文件及上述基准信息交由数据接收方按实际COMPASS/WellPlan等导入，获取原始导入日志及坐标导出；使用相同最小曲率与原点比较坐标。没有实际回执时只判标准交换读回，不判主流软件兼容性通过。
7. 原始方案超过50点时检查分页、切换历史方案与导出全量数据一致；运行中不能重复生成，完成后按钮可用。清理本次任务及文件关联。

## ④ 结果展示

- `test_data/results/planning/exports/`保存CSV、WITSML、系统报告、接收方导入日志和读回表。
- `segment_output.csv`：`case_id,segment,type,length,start_md,end_md,start_inc,end_inc,start_azi,end_azi,dls,start_toolface,sliding_ratio,composite_ratio,sliding_m,composite_m,response_status,fields_complete`。
- `exchange.csv`：`case_id,format,points,units,north_reference,schema_valid,roundtrip_pass,vendor_import_evidence,vendor_import_pass`。

## ⑤ 结果分析

- 必需分段字段齐全、值与真实方案一致，滑动/复合比例有响应依据且范围有效；任何必需字段缺失即不合格，不能只导出几何轨迹代替分段表。
- CSV/XML能读回、WITSML结构有效、数值与原结果在导出精度内一致；主流软件兼容性必须有真实导入回执，缺回执记“未验证”。
- 分页只影响显示，不得丢导出数据；工具面模型标注与计算一致，不得把最小曲率法的派生工具面当恒值。
