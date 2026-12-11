# 邻井批量导入、坐标归一与轨迹版本管理

## ① 测试数据

- `test_data/formats/`：同一条31测点轨迹的CSV、Excel、制表符TXT、WITSML 1.4.1.1/2.0、LAS、WITS Level 0、Level 1 LIS文件；MD为0～300 m，井斜0～30°，方位10～25°。`COMPASS.csv`、`WELLPLAN.csv`、`LANDMARK.csv`、`DRILLPLAN.csv`为字段预设样例，不能代替厂商专有二进制格式验证。
- `test_data/coordinates/{grid,magnetic,true,feet_rad}.csv`：每份2点，长度100 m，井斜90°。磁北方位90°、磁偏角5°、收敛角2°，归一后的网格北方位93°；真北方位95°、收敛角2°，也归一为93°。英尺/弧度样例与米/度样例等价。
- `test_data/coordinates/settings.json`：米制井口N=1000、E=2000、TVD=0及预期末点。
- `test_data/versions/revision.csv`：31点，只有MD=100 m处井斜由10°改为11°；用于复测替换及下游重新归算。
- 负例：复用真北样例，清空收敛角及投影参考；使用`test_data/transport/quality7.json`的重复、乱序、缺项、181°井斜作为异常输入。不得将这些负例确认成正式轨迹。

## ② 测试环境

- 本项目`realtime-drilling-engineering-system`：待测Vue前端、Java业务服务、Python算法服务。
- Python 3.12及项目`algorithm-server/.venv`：读取CSV、Excel、XML和运行现有pytest；依赖使用`algorithm-server/requirements-dev.txt`。
- OpenJDK 17、Maven、Node.js 22、npm：构建本项目现有服务；MySQL Community Server 8：保存独立测试工程。
- Chromium及内置开发者工具：可见页面操作、Network响应保存、Console错误核对、截图。LibreOffice Community：查看导出的Excel。
- 所有命令的起始工作目录固定为项目根目录，测试过程中不得操作其他项目。测试工程统一命名`TEST_GUIDE_20261211`，使用其独立井组和井眼；不得编辑Volve、鄂尔多斯及已有实验井。

## ③ 实操方法

1. 在终端进入项目并创建统一输出目录：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   mkdir -p test_root/test_data/results/{collision,planning,transport}
   ./deploy/local.sh status
   ```

2. 三服务均显示`RUNNING`时保留现有实例；出现`STOPPED`时先检查`.local-runtime/{algorithm,java,frontend}.log`。全部停止的环境以`./deploy/local.sh start`启动；缺少构建产物时执行`./deploy/local.sh start --build`。启动时交互输入数据库密码，禁止重新初始化现有`ry`库，禁止使用`--seed-test-cases`。
3. 打开`http://127.0.0.1:5173`，使用现有管理员账号登录，人工读取并输入页面当前验证码。进入“基础功能→工程项目管理”，新建测试区块、同名井组、井和主井眼。记录各层ID到`test_data/results/collision/test_ids.csv`，字段为`node_type,id,parent_id,name`。若该名字已存在，核对归属后换为本次时间戳后缀，不复用他人测试工程。
4. 为格式样例分别新建井眼，选择“测斜数据→导入”或“文件→导入文件”，按文件名选择`formats`中的文件；用途选实钻测斜，单位选m/deg，坐标选局部东—北—垂向，网格北，井口(0,0,0)、收敛角0°。预览31行后确认。批量导入时在同一对话框多选CSV、XLSX、TXT、两种XML；逐个核对预览、所属井眼及正式版本，不能只看上传成功提示。
5. 在四个独立井眼导入`coordinates`样例。井口统一按米制(1000,2000,0)保存；`feet_rad`在源文件单位栏选择ft/rad，若导入表单的井口栏随源单位切换，则分别输入1000/0.3048、2000/0.3048、0。磁北填磁偏角5°、收敛角2°；真北填收敛角2°；网格北不重复加角度。导出归算CSV，检查四份末点相同且方位93°。
6. 在负例井眼导入真北数据，清空收敛角及可归算坐标；记录明确拒绝原因，确认没有生成`READY`版本。随后填写收敛角2°再次预览，应得到有效结果。
7. 在格式CSV井眼导入`versions/revision.csv`，选择复测/修订方式并输入“MD100测点复测”作为文件修订原因。核对新版本MD100井斜11°、旧版本10°；比较MD100及之后坐标，MD90及以前不得变化。切换回旧版本再返回新版本，确认版本来源、修订原因及指针均正确。
8. 打开浏览器Network，保存导入、确认、版本详情响应；导出新旧CSV到本章结果目录。完成本模块全部测试后停用本次连接器，删除本次任务、文件和工程节点，按井眼→井→井组→区块顺序执行；删除前核对本次ID。通过只读数据库查询确认对应ID及其版本、测点、来源关联记录为0，不以隐藏或归档算清理完成；被业务依赖阻止时先删除明确列出的本次依赖，禁止关闭外键约束。

## ④ 结果展示

- `test_data/results/collision/import.csv`：`format,file,wellbore_id,source_file_id,survey_version_id,row_count,unit,north_reference,end_north,end_east,end_tvd,status,error`。从预览、正式表格和下载CSV逐项填写。
- `test_data/results/collision/coordinates.csv`：四种基准的归一末点、方位及相对`settings.json`的三维差值。
- `test_data/results/collision/versions.csv`：`md,old_inc,new_inc,old_north,new_north,old_east,new_east,old_tvd,new_tvd`。
- 页面截图及Network导出的HAR放入`test_data/results/collision/import/`；HAR导出前删除Cookie、Authorization和口令字段。清理记录保存为`test_data/results/collision/cleanup.csv`，包含对象类型、本次ID、删除后计数。

## ⑤ 结果分析

- 各格式必须得到31个正确测点；每一行MD、井斜、方位与CSV一致，不能仅比较行数。电子多点/MWD字段预设通过只证明对应列映射，未提供的厂商原生格式记“未验证”。
- 四份坐标样例末点差≤0.01 m、归一方位差≤10⁻⁶°；不能重复应用磁偏角或收敛角。非网格北缺少归算条件时必须明确拒绝，不能以0°默认补齐。
- 复测必须形成新版本、保留旧版本及来源；修改点前的结果保持，修改点及下游重新计算。原始上传文件不得被新版本覆盖。
- 异常预览不应形成正式有效点；原实验工程的数据和指针不得改变。新增记录未物理删除时，本章清理项不合格。

# 最小曲率轨迹计算精度

## ① 测试数据

- `test_data/geometry/{curved,vertical,wrap}.csv`各2001点，MD=0～2000 m、1 m间隔；分别覆盖渐增井斜、垂直井和359°跨0°方位边界。
- 同目录`*_reference.csv`为独立双精度三角公式逐段积分结果，含`md,inclination,azimuth,north,east,tvd`；未调用系统数值核。
- `test_data/reference/commercial_positions.csv`只有表头，当前未提供商业软件参考值。实测对标前填入同一输入、同一最小曲率插值下的导出坐标，并在`comparison_settings.json`记录软件、版本、输入哈希、坐标原点、方位基准与单位。禁止用系统导出回填为商业参考。

## ② 测试环境

- 本项目Python虚拟环境：计算当前代码结果并做逐点差值。
- Chromium：核对正式页面导入及下载的轨迹坐标。
- Python标准库`csv,math`：双精度差值与三维欧氏距离；无需商业软件许可证执行比较脚本，商业参考由具备合法使用条件的数据提供方导出。

## ③ 实操方法

1. 执行上一章启动和测试工程准备步骤；本章命令均在项目根目录。
2. 运行当前最小曲率实现与独立参考逐点比较：

   ```bash
   PYTHONPATH=algorithm-server algorithm-server/.venv/bin/python - <<'PY'
   import csv, math
   from pathlib import Path
   from app.shared.trajectory.min_curvature import compute_minimum_curvature
   root=Path('test_root/test_data'); out=root/'results/collision/trajectory_precision.csv'
   out.parent.mkdir(parents=True,exist_ok=True)
   with out.open('w',newline='',encoding='utf-8-sig') as f:
       w=csv.writer(f);w.writerow(['case_id','md','dn','de','dtvd','position_error_m'])
       for name in ['curved','vertical','wrap']:
           rows=list(csv.DictReader((root/f'geometry/{name}.csv').open(encoding='utf-8-sig')))
           refs=list(csv.DictReader((root/f'geometry/{name}_reference.csv').open(encoding='utf-8-sig')))
           got=compute_minimum_curvature(rows);assert len(got)==len(refs)==2001
           for s,r in zip(got,refs):
               assert abs(s.md-float(r['md']))<1e-9
               d=[getattr(s,k)-float(r[k]) for k in ['north','east','tvd']]
               w.writerow([name,s.md,*d,math.sqrt(sum(x*x for x in d))])
   print(out)
   PY
   ```

3. 将三份CSV分别导入独立测试井眼，方法选“最小曲率”，原点(0,0,0)、网格北、m/deg。导出每份归算CSV，与上一步结果逐点比较；不使用页面显示的四舍五入值，核对全部6003行数值，缺行或MD错配直接失败。
4. 对标数据提供方用相同三份输入、相同基准、相同插值导出商业坐标，填写`reference/commercial_positions.csv`；`case_id`必须为`curved/vertical/wrap`，每组2001点。运行以下逐点对照；空参考直接显示未验证，不产生0误差：

   ```bash
   PYTHONPATH=algorithm-server algorithm-server/.venv/bin/python - <<'PY'
   import csv,math
   from pathlib import Path
   from app.shared.trajectory.min_curvature import compute_minimum_curvature
   root=Path('test_root/test_data');out=root/'results/collision';out.mkdir(parents=True,exist_ok=True)
   refs=list(csv.DictReader((root/'reference/commercial_positions.csv').open(encoding='utf-8-sig')))
   if not refs:
       print('未验证：商业坐标参考为空')
   else:
       expected={}
       for name in ['curved','vertical','wrap']:
           rows=list(csv.DictReader((root/f'geometry/{name}.csv').open(encoding='utf-8-sig')))
           for p in compute_minimum_curvature(rows):expected[name,p.md]=p
       lookup={(r['case_id'],float(r['md'])):r for r in refs}
       assert len(refs)==len(lookup)==len(expected)==6003,'参考存在缺行或重复键'
       assert lookup.keys()==expected.keys(),'参考与系统MD集合不一致'
       with (out/'commercial_position_diff.csv').open('w',encoding='utf-8-sig',newline='') as f:
           w=csv.writer(f);w.writerow(['case_id','md','system_n','system_e','system_tvd','reference_n','reference_e','reference_tvd','error_m'])
           for key,p in expected.items():
               ref=[float(lookup[key][k]) for k in ['north','east','tvd']];got=[p.north,p.east,p.tvd]
               assert all(math.isfinite(v) for v in ref+got)
               w.writerow([*key,*got,*ref,math.dist(got,ref)])
       print(out/'commercial_position_diff.csv')
   PY
   ```
5. 保存页面配置截图、原始导出CSV及参考提供信息；按首章清理本次新增井眼及版本。

## ④ 结果展示

- `test_data/results/collision/trajectory_precision.csv`：6003条逐点结果，`dn/de/dtvd`为系统减独立参考，单位m，`position_error_m`为三维差值。
- `test_data/results/collision/commercial_position_diff.csv`：`case_id,md,system_n,system_e,system_tvd,reference_n,reference_e,reference_tvd,error_m`。
- 在同目录保存页面导出及`precision_summary.csv`，字段为`comparison,points,max_error_m,limit_m,missing_keys,verdict`。

## ⑤ 结果分析

- 与独立双精度参考的所有点位置偏差≤0.01 m才通过；单点超限即不合格，不用平均误差代替最大误差。
- 商业参考有效且基准一致时，所有对标点偏差≤0.1 m才通过商业对标项。表头空文件、不同插值、缺单位或缺原点均记“未验证”，不得填写0误差或通过。
- 垂直段必须N=E=0、TVD=MD；跨0°方位不得产生方向突跳。代码结果通过而页面导出不一致时，轨迹链路不合格。

# 三项防碰扫描、最近距离精度与扫描步长

## ① 测试数据

- `test_data/scans/analytic.json`含2个可解析几何算例：正交水平直线垂向间隔3 m，最近点本井MD37 m/邻井MD42 m；平行垂直井间隔10 m，最近点非唯一。
- `test_data/network/W000.csv`及`W001.csv`：各2001点，用于1、0.5、2 m扫描步长切换。
- `test_data/reference/commercial_distances.csv`为待填商业参考表，字段包含扫描方法及两井MD。负例为正交不同垂深轨迹无水平面交点，不得生成虚假交点。

## ② 测试环境

- 本项目Python虚拟环境及`scan_pair`：运行三个扫描方法和汇总。
- Chromium：防碰评价、再规划防碰设计中的二维扫描图和绕行圆柱图；开发者工具保存请求、响应。
- Python标准库：按相同方法比较商业参考。

## ③ 实操方法

1. 启动本项目并准备独立测试工程；运行解析几何复核：

   ```bash
   PYTHONPATH=algorithm-server algorithm-server/.venv/bin/python - <<'PY'
   import json,os
   from pathlib import Path
   from app.shared.trajectory.min_curvature import compute_minimum_curvature
   from app.tasks.anticollision.evaluation import scan_pair,ErrorModelConfig
   root=Path('test_root/test_data');out=root/'results/collision';out.mkdir(parents=True,exist_ok=True)
   os.environ['DRILLING_SCAN_CACHE']=str(out/'analytic-cache.sqlite')
   results=[]
   for c in json.loads((root/'scans/analytic.json').read_text()):
       a=compute_minimum_curvature(c['reference'],c['reference_origin'])
       b=compute_minimum_curvature(c['neighbor'],c['neighbor_origin'])
       for step in [1,.5,2]:
           r=scan_pair(a,b,step=step,error_model=ErrorModelConfig(distance_method='all')).to_dict()
           results.append({'case_id':c['case_id'],'step_m':step,'expected':c,'result':r})
   (out/'analytic_scans.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
   print(out/'analytic_scans.json')
   PY
   ```

2. 在“任务中心→防碰评价”选择本次正钻井及全部本次邻井，打开“扫描设置”。首次未修改时记录默认最大扫描点间距和扫描方法，应为1 m与“三项扫描”。保存任务配置并执行扫描。
3. 分别将扫描方法设为最近距离、法面、水平面，执行并保存结果；再设“三项扫描”执行。按同一邻井、同一本井MD核对三方法明细、方法状态和汇总，不能用最小SF所在MD代替最近距离所在MD。
4. 切换步长0.5、2 m各执行一次，刷新页面验证保存值。检查实际计算配置与明细间距，不能只检查输入框。
5. 将解析几何对应轨迹通过测斜导入到新井眼，井口用JSON中的原点，比较页面最近点和导出值。平行井最近点不唯一时检查距离与几何位置，不强制相同MD。
6. 在“防碰详情”和再规划结果“防碰设计”打开绕行圆柱图，检查同一图中所有邻井轨迹、深度、角度/径向刻度、风险标识与图例。点击图例隐藏及恢复邻井，图中其他邻井必须保留。无需抽屉选择单口井才能查看。
7. 商业软件参考使用同一插值及1 m步长，逐方法导出最近距离及两井MD到`reference/commercial_distances.csv`；`method`固定`closest/normal_plane/horizontal_plane`。无交点方法不填距离，另记录其无交点状态；有效方法使用以下命令比对：

   ```bash
   algorithm-server/.venv/bin/python - <<'PY'
   import csv,json,math
   from pathlib import Path
   root=Path('test_root/test_data');out=root/'results/collision'
   refs=list(csv.DictReader((root/'reference/commercial_distances.csv').open(encoding='utf-8-sig')))
   if not refs:
       print('未验证：商业扫描参考为空')
   else:
       actual={}
       for r in json.loads((out/'analytic_scans.json').read_text()):
           if r['step_m']!=1:continue
           for m in r['result']['scan_methods']:
               if m['status']=='COMPLETED':actual[r['case_id'],m['method']]=m
       lookup={(r['case_id'],r['method']):r for r in refs if r['min_distance_m'].strip()}
       assert len(lookup)==sum(bool(r['min_distance_m'].strip()) for r in refs),'商业参考重复键'
       assert lookup.keys()==actual.keys(),'有效井对/扫描方法缺失或不一致'
       with (out/'scan_comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
           w=csv.writer(f);w.writerow(['case_id','method','step_m','min_distance_m','reference_distance_m','error_m','reference_md','neighbor_md','status'])
           for key,m in actual.items():
               ref=float(lookup[key]['min_distance_m']);assert math.isfinite(ref)
               w.writerow([*key,1,m['min_distance'],ref,abs(m['min_distance']-ref),m['reference_md'],m['neighbor_md'],m['status']])
       print(out/'scan_comparison.csv')
   PY
   ```

   对正交井核对两井MD37/42；平行井最近点不唯一，距离通过后检查两点几何，不强制MD相同。
8. 保存记录并按首章清理本次业务数据；仅删除`analytic-cache.sqlite`及其同名-wal/-shm缓存文件，不删除其他扫描缓存。

## ④ 结果展示

- `test_data/results/collision/analytic_scans.json`：每算例每步长的`min_distance,reference_md,neighbor_md,scan_methods,profile`完整数值。
- `test_data/results/collision/scan_comparison.csv`：`case_id,method,step_m,min_distance_m,reference_distance_m,error_m,reference_md,neighbor_md,status`。
- `test_data/results/collision/cylinder/`：防碰详情、再规划防碰设计、图例隐藏及恢复截图；HAR中的请求配置和返回方法状态同时保留。

## ⑤ 结果分析

- 正交算例最近距离为3 m、两井最近MD为37/42 m，误差≤0.01 m；无水平面交点必须明确标记无交点，不能填写0距离或安全结果。
- 三项扫描均执行；综合最近距离取已完成方法中的最小距离，SF取对应评价范围的最不利值，并分别保留其MD。三方法的平面约束不同，不要求每种距离相等。
- 商业参考每一有效井对、每方法距离偏差≤0.1 m才通过该对标项；未提供商业数据记“未验证”。
- 默认1 m且用户修改后实际生效；图例须能控制同图全部邻井。任一方法被静默跳过、步长只改显示或绕行圆柱缺邻井时不合格。

# 分离系数公式与误差模型配置

## ① 测试数据

- `test_data/scans/sf_boundaries.csv`共9条：D=5～30 m，r1=r2=3 m，k=1，包含SF恰为1、1.5、2.5及各阈值上方10⁻⁶边界。
- `test_data/scans/analytic.json`平行井10 m算例，用于固定协方差半径和ISCWSA配置切换。
- 异常配置k=0、负半径、NaN、红橙黄阈值倒置；只在本次独立配置中提交。

## ② 测试环境

- 本项目Python虚拟环境：`test_collision_policy.py`、`test_iscwsa_model.py`及标准库公式计算。
- Chromium：“工程参数管理”、防碰评价任务配置、测斜版本误差参数详情。

## ③ 实操方法

1. 在独立测试井组记录原配置，检查默认k=1及误差模型、半径算法、SF公式。保存完整配置截图和参数响应，不能只抄下拉标签。
2. 运行公式及模型回归：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   (cd algorithm-server && .venv/bin/python -m pytest tests/test_collision_policy.py tests/test_iscwsa_model.py -q --junitxml=../test_root/test_data/results/collision/sf-junit.xml)
   ```

3. 逐条复算边界CSV并生成公式对照：

   ```bash
   algorithm-server/.venv/bin/python - <<'PY'
   import csv
   from pathlib import Path
   root=Path('test_root/test_data');out=root/'results/collision/sf_formula.csv';out.parent.mkdir(parents=True,exist_ok=True)
   rows=list(csv.DictReader((root/'scans/sf_boundaries.csv').open(encoding='utf-8-sig')))
   with out.open('w',encoding='utf-8-sig',newline='') as f:
       w=csv.writer(f);w.writerow(['D','r1','r2','k','expected_sf','actual_sf','absolute_error','formula','model_version'])
       for r in rows:
           d,r1,r2,k=[float(r[n]) for n in ['distance_m','reference_radius_m','neighbor_radius_m','k']]
           assert k>0 and r1+r2>0
           actual=d/(k*(r1+r2));expected=float(r['expected_sf'])
           w.writerow([d,r1,r2,k,expected,actual,abs(actual-expected),'D/[k*(r1+r2)]','fixed-radius'])
           assert abs(actual-expected)<=1e-9
   print(out)
   PY
   ```

   此脚本核对固定半径基准公式，系统实现由第2步测试及第4步页面结果另行核对。固定协方差测试设`cov_nev_m2=diag(9,9,9)`、半径算法为主轴和、井径及附加余量均为0；禁止拿扣除井径后的净间距冒充本章D。
4. 在页面保存本次k=2配置后重新扫描平行井；同一D、r1、r2下SF应为k=1的一半。刷新页面并重新打开任务，核对配置与结果快照一致。
5. 切换ISCWSA与系统可选经验误差模型，核对实际请求及结果中的模型名称、半径来源、单位、测量工具参数。若使用方向半径或额外余量，另列其公式与结果，不混入本章基准公式。
6. 提交k=0、负半径及非有限值，记录拒绝响应，确认未覆盖有效配置。完成后恢复本次配置并清理测试记录。

## ④ 结果展示

- `test_data/results/collision/sf_formula.csv`：`D,r1,r2,k,expected_sf,actual_sf,absolute_error,formula,model_version`。
- `sf-junit.xml`：逐用例通过、失败、跳过；配置截图和已脱敏响应存入`test_data/results/collision/sf/`。

## ⑤ 结果分析

- 基准公式必须为`SF=D/[k×(r1+r2)]`，数值差≤10⁻⁹；分子、两半径、k须来自同一个测深位置和同一公式，不能把全轨迹最小距离与另一位置半径拼接。
- ISCWSA或经验模型必须实际参与半径计算；配置改变应导致相应输出变化且保留任务快照。仅界面标签变化不合格。
- 非法参数被拒绝且旧有效配置可继续计算。模型缺测量历史时明确提示，不把未知半径当0。

# 四级风险划分与自定义阈值

## ① 测试数据

- `test_data/scans/sf_boundaries.csv`9个边界算例，D≤5 m优先红色。
- 自定义阈值使用红SF=1.2、橙SF=1.8、黄SF=3.0、绝对中心距=7 m；负例红SF=2、橙SF=1。

## ② 测试环境

- 本项目Python`risk_level`函数及Chromium工程参数、防碰页面。
- Python标准库CSV：保存预期与实际等级对照。

## ③ 实操方法

1. 进入本项目独立测试工程，记录默认阈值后执行：

   ```bash
   PYTHONPATH=algorithm-server algorithm-server/.venv/bin/python - <<'PY'
   import csv
   from pathlib import Path
   from app.tasks.anticollision.evaluation import risk_level,CollisionThresholds
   root=Path('test_root/test_data');out=root/'results/collision/grades.csv'
   out.parent.mkdir(parents=True,exist_ok=True)
   with out.open('w',newline='',encoding='utf-8-sig') as f:
       w=csv.writer(f);w.writerow(['D','SF','expected','actual'])
       for r in csv.DictReader((root/'scans/sf_boundaries.csv').open(encoding='utf-8-sig')):
           d=float(r['distance_m']);sf=float(r['expected_sf'])
           w.writerow([d,sf,r['expected_level'],risk_level(d,sf,CollisionThresholds())])
   print(out)
   PY
   ```

2. 页面核对SF≤1红、(1,1.5]橙、(1.5,2.5]黄、>2.5蓝；中心距≤5 m直接红。核对井对表、风险井段、图例颜色及告警等级一致。
3. 保存自定义阈值1.2/1.8/3.0/7，刷新后扫描相同输入，记录实际请求阈值和改变后的等级；再换回默认阈值并重复扫描。
4. 提交倒置阈值，应出现明确校验错误；检查保存前配置不变。关闭并重开当前页面，验证最后有效配置恢复。
5. 导出对照表，清理独立测试配置及其任务。

## ④ 结果展示

- `test_data/results/collision/grades.csv`：9条默认等级对照。
- `test_data/results/collision/custom_grades.csv`：`task_id,D,SF,red_sf,orange_sf,yellow_sf,red_distance,expected,actual`；配置保存与拒绝响应、风险颜色截图放入`grades/`。

## ⑤ 结果分析

- 全部边界与预期相符且不少于四级；恰等于阈值时归入风险较高一级，中心距优先规则有效。
- 所有阈值可保存并进入后端计算，不得只改变图例。无效配置不得保存。默认及自定义任一边界错误即不合格。

# 井组三维呈现、二维扫描与栏目内联动

## ① 测试数据

- `test_data/network/W000.csv`为正钻井，`W001.csv`～`W050.csv`为50口邻井，各2001点；井口见`network/wellheads.csv`，全部在500 m范围内。
- `test_data/scans/analytic.json`包含3 m危险距离用于检查风险着色与最近点连线。
- `test_data/planning/cases50.json`的`BUILD-01`和`OBSTACLE-01`用于规划结果联动；预测页使用独立测试井眼的已登记真实模型结果，无模型时记相应测试未执行。

## ② 测试环境

- Chromium可见窗口、内置截图及Console；本项目实时大屏、防碰、预测、再规划四个栏目。
- 本项目Plotly轨迹图与系统“保存视图/恢复视图”，不安装额外绘图工具。

## ③ 实操方法

1. 按首章导入方式建立本次51口井，逐井填写`wellheads.csv`坐标，W000设为正钻，其余为已完井；只在该测试井组配置全部50口邻井并保存。执行三项扫描形成结果。
2. 在防碰页面打开3D轨迹、2D投影、防碰详情，逐一检查本井/邻井轨迹、风险井段、最近距离连线、两井MD、SF随深度曲线、绕行圆柱图。移动鼠标到最近点，核对图中坐标与井对表对应同一井眼/版本。
3. 在一个栏目内依次完成：3D水平旋转90°、缩放到约2倍、平移一个视窗宽度的1/4；切到2D观察投影方位、范围和中心。再从2D缩放、平移，切回3D核对对应中心与范围。二维没有独立的空间俯仰角，核对其由三维方位驱动的投影，不要求二维模拟不存在的维度。
4. 点击W010图例隐藏，再显示；双击W020图例聚焦后恢复全部。检查该栏目各视图的隐藏集合和聚焦井眼同步，不能只同步按钮而图中仍显示。
5. 点击二维扫描井段或SF点，观察三维聚焦点、最近连线与深度标记；从三维点击测点再检查二维选择。切换参考井眼后旧选择应清除。
6. 对实时大屏、预测展示、再规划各重复步骤3～5。在不同栏目分别选择不同井眼并设置不同隐藏集合；返回前一栏目，确认后一个栏目的操作未覆盖前一个栏目设置。
7. 在1920×1080、1366×768及1280×720窗口检查图例、刻度、井名、悬浮提示；滚动及缩放后不得出现持续遮挡。导出图像再检查导出尺寸下的文字重叠。
8. 每个操作前后截图，记录未加载模型、缺规划结果等前置不足；清理本次工程。

## ④ 结果展示

- `test_data/results/collision/linkage.csv`：`module,source_view,operation,wellbore_id,expected_target,observed_target,visibility_match,focus_match,pass,error`。
- 操作前后截图放入`test_data/results/collision/linkage/`；各栏目Console错误另存文本，同一次操作用相同编号关联。

## ⑤ 结果分析

- 四个栏目分别满足旋转对应投影、缩放、平移、显隐和聚焦联动；栏目之间设置互不覆盖。任何一个栏目未测均不能声称全部联动通过。
- 最近点、风险段及SF点必须对应同一井眼、版本和MD；无数据或无模型导致无法执行记“未验证”，不能用空图通过。
- 图例一次操作控制同图轨迹，全部邻井可同图查看。文字持续重叠、风险色与数值不一致、错误井眼聚焦或新Console异常均不合格。

# 防碰状态报表、日报与图形导出

## ① 测试数据

- 本次51井网络及解析几何危险井对；报告应包含安全与危险样例。
- 日报日期选本次实际触发告警的Asia/Shanghai日期，并在同一测试工程增加另一日期的记录用于日期隔离；不得改现有告警时间。

## ② 测试环境

- Chromium：实际业务页面下载；LibreOffice Community：Excel逐表查看；Chromium PDF查看器：逐页检查PDF；Python`openpyxl`：核对数值和行数。

## ③ 实操方法

1. 打开本项目防碰任务，核对井组、参考井眼、版本、邻井数量和任务ID后，导出防碰状态报表Excel/PDF。
2. 打开实时大屏“告警记录”，按本次井组、井眼和测试日期筛选；使用日报导出入口选择相同日期，分别下载Excel/PDF。若当前页面没有所需格式入口，记录为缺失，不用手工转换冒充系统输出。
3. 在3D、两张2D投影、SF曲线、绕行圆柱图分别导出图形。保留图例、轴名、单位、风险颜色、完整井名。
4. 打开每个Excel工作表和每一页PDF，逐井对照页面D、SF、风险等级、最近点两井MD、版本及时间。检查日报只含目标日期及目标工程数据。
5. 记录文件大小、页数、工作表名、明细行数。重新下载同一任务，数值应一致；测试后删除本次业务报告关联，保留本地测试输出。

## ④ 结果展示

- `test_data/results/collision/exports/`保存系统直接下载的`.xlsx/.pdf/.png/.svg`，文件名包含任务ID和日期。
- `exports.csv`：`task_id,report_type,format,path,bytes,pages_or_sheets,expected_pairs,actual_pairs,value_match,date_scope_match,layout_pass`。

## ⑤ 结果分析

- 状态报表和日报均须提供要求的Excel/PDF，图形可导出且能正常打开；缺格式、空白页或文件损坏不合格。
- 井对数、D、SF、等级、两井MD及时间与同一保存任务一致，不能从另一个当前任务拼接。PDF无缺字/截断/重叠；日报不混入其他工程或其他日期。

# 50口邻井评价规模与100口压力上限

## ① 测试数据

- `test_data/network/W000.csv`加`W001.csv`～`W100.csv`：1口正钻井、100口邻井，每口2001测点，MD0～2000 m、1 m间隔，井斜0～60°、方位跨0°，全部井口偏移≤70 m。
- 阶段一使用W001～W050；阶段二使用W001～W100，不得用50次重复同一邻井ID替代50口井。

## ② 测试环境

- 当前本项目三服务、MySQL、Chromium；Python`psutil`及浏览器任务管理器记录资源。
- 使用目标办公电脑时记录CPU完整型号、内存、显卡、OS、浏览器版本；其他硬件结果单独标注，不代替指定办公电脑结论。

## ③ 实操方法

1. 按首章在独立工程导入101条轨迹及井口坐标。导出轨迹数量核对表，确认每版本2001点；保存正钻井和邻井ID映射。
2. 防碰页面选择W000，保存W001～W050为全部参与邻井；默认三项扫描、1 m步长，不取消误差传播、中心距、SF或业务校验。执行一次冷扫描，再执行三次重复扫描。
3. 保存每次任务响应，检查`neighbor_count`、实际井对列表、失败井对及粗筛数量。50口应全部被考虑；被粗筛的井对必须有可靠下界及原因，不能静默消失。
4. 增加W051～W100，重复一次冷扫描和三次热扫描。每次期间浏览器执行切换井对、滚动、打开详情；记录HTTP失败、超时、Console和服务日志。
5. 记录三服务及子进程峰值RSS、CPU、结果字节数和耗时。保存100口井图形供帧率章节复用。
6. 停止本次任务，按首章清理全部新增业务记录；核对无孤立测点或任务关联。

## ④ 结果展示

- `test_data/results/collision/scale.csv`：`neighbors,stations_per_well,run,cold_or_warm,considered_pairs,scanned_pairs,screened_pairs,failed_pairs,status,elapsed_s,peak_rss_bytes,http_error`。
- 每次完整响应和资源采样放入`scale/`，不得只保存页面汇总截图。

## ⑤ 结果分析

- 50口和100口都以互异井眼/版本参与，每口≥2000点；所有应评价井对完成或提供有效保守排除依据，失败井对=0。不能减少采样、关闭方法或跳过约束换取通过。
- 50口规模为必达，100口为压力上限验证。两种规模分别判定；本章记录耗时，实时性依下一章完整链路判定。

# 新测点至全井网与单邻井刷新的实时性

## ① 测试数据

- 本次51井网络，50口邻井各2001点；`test_data/network/increment.csv`60个连续新点，MD2001～2060 m。
- 单邻井阶段只选W001；全网阶段选W001～W050，每阶段10次有效新测点，不能重放同一MD命中去重作为刷新性能。

## ② 测试环境

- 本项目实时连接器、自动防碰、Chromium Performance/Network、系统已保存的端到端计时。
- Python单调时钟与浏览器`performance.now()`用于各自进程内计时；跨进程使用已同步的UTC时间并记录偏差，不能直接相减两个独立单调时钟。

## ③ 实操方法

1. 使用接口模块“接口类型与双向读写”章节的文件增量源，连接器只绑定本次W000；1 s轮询、每批500条、网格北、m/deg。打开后台实钻防碰、自动更新；保留三项扫描、1 m及全部50口邻井。
2. Chromium开发者工具开启Preserve log；录制Performance，记录事件接收、新版本提交、后台扫描完成、页面结果更新及实际绘制。先预热一次，不计入10次样本。
3. 每隔10 s向本次源文件追加一个`increment.csv`测点。记录`source_event_id`、接收时间`received_at`、版本ID、任务ID与页面可见完成时间。上一点未完成时仍保留其等待和超时，不删除慢样本。
4. 以系统接收数据时刻为起点、全部50口邻井的当前有效状态及图表可见刷新为终点。系统“结果提交”计时另外记录，不能冒充已完成绘制。若事件源时间未可靠同步，端到端时间标记不可用。
5. 改为单邻井配置并用后续10个新点重复；完成后恢复本次50口配置。记录冷启动、热缓存、后台同时运行规划三种负载分别结果，不能合并平均掩盖慢样本。
6. 导出Performance记录、HAR及服务计时。关闭本次源、停用连接器并清理业务记录。

## ④ 结果展示

- `test_data/results/collision/refresh.csv`：`run,event_id,neighbor_count,load,received_at,committed_at,scan_completed_at,visible_at,backend_s,receive_to_visible_s,timing_valid,task_id,version_id`。
- `refresh/`保存Performance JSON、脱敏HAR及页面计时截图；统计每组`count,p50,p95,max,over_limit_count`。

## ⑤ 结果分析

- 50口邻井每次接收至全网状态刷新≤5 s；单邻井每次≤1 s。每组10次全部满足，超限次数0才通过；平均值达标不能抵消单次超限。
- 新版本须对应本次新点且全部参与邻井完成评价；`INCOMPLETE/LAGGING`、历史结果或只更新汇总数字不算完成。
- 缺可对齐起止时间、仅算法耗时或替身计时不能证明本项，记“未验证”。

# 等级跃变报警、声音与多井告警追溯

## ① 测试数据

- `test_data/scans/sf_boundaries.csv`覆盖蓝→黄→橙→红及解除边界；在独立测试工程建立两个井组，每组两口正钻井和各自邻井，数据来源限定本次合成轨迹。
- `test_data/planning/cases50.json`的绕障及偏离场景用来触发预测防碰、实钻防碰、偏离再规划三种告警；缺模型时预测告警单独记未验证。

## ② 测试环境

- Chromium可见页面、音频输出设备、内置Performance及系统录屏，音量固定50%，首次点击页面启用声音。
- 本项目SSE通知、告警记录及自动化处理；MySQL只读核对告警和关联任务ID。

## ③ 实操方法

1. 为本次工程开启弹窗、声音和自动再规划，记录触发等级和偏离阈值。禁止修改正式工程参数；本章只改变测试配置或测试轨迹。
2. 一边录制Performance和系统音频，一边按边界由安全向危险注入新测点。以等级在后台有效提交的时间为起点，记录弹窗实际出现与声音实际开始时间。每种跃变重复10次，保存告警ID、井组和井眼ID。
3. 两井组四口井交错触发，随后在1 s内同时触发两井。页面不必切到对应井眼，逐条核对各井告警均弹窗、响铃并保存，不能只通知当前所选井眼。
4. 检查告警记录的内容、井眼、类型、等级、触发动作、来源、实际条件、通知状态、时间和操作；条件及处理措施应由系统产生。点击弹窗“已阅”，确认对应通知状态变为确认，其他告警保持原状态。
5. 触发自动再规划后检查处理状态待处理→正在处理→已处理，记录结果任务及完成时间。排队和运行期间同一井眼再次生成规划应被阻止；其他井眼仍可提交。已完成或未处理时允许新提交。
6. 点击待处理“去处理”进入对应再规划输入页面；已处理“去查看”进入对应结果方案。确认新结果审查与旧告警正确关联。注入恢复安全的数据，核对解除记录和原报警仍可追溯。
7. 导出告警及处理记录，清理本次井组、任务、告警和来源关联。

## ④ 结果展示

- `test_data/results/collision/alarms.csv`：`alarm_id,group_id,wellbore_id,type,old_level,new_level,triggered_at,popup_at,sound_at,popup_ms,sound_ms,notification_status,processing_status,plan_id,resolved_at`。
- `alarms/`保存实际弹窗、已阅前后、处理跳转、录屏与音轨、脱敏通知事件和任务响应。

## ⑤ 结果分析

- 每次等级跃变至实际提示≤1000 ms；弹窗和声音均存在且可追溯，不用服务端发事件耗时替代实际提示耗时。
- 多井跨场景不漏报、不串井、不重复处理同一运行作业；“已阅”只确认对应通知，不代表风险解决或自动任务完成。
- 系统生成实际触发条件与处理信息；手工填写、缺告警记录、运行中重复提交成功、已完成仍被旧锁阻止均不合格。

# 100口井三维操作帧率、剖视与视图保存

## ① 测试数据

- `test_data/network/W000.csv`加W001～W099，共100口可见轨迹、每口2001点；评价规模100邻井阶段为101口图形，帧率章节固定选择100口并记录实际数量。
- 保留风险着色、图例、测点及最近距离连线，不关闭这些功能来提高帧率。

## ② 测试环境

- i5级CPU、16 GB内存、核显办公电脑；记录完整CPU型号、核显型号、驱动、显示分辨率与浏览器版本。
- Chromium Performance Frames轨道、浏览器任务管理器；1920×1080、缩放100%，硬件加速状态记录。
- 本项目“2D投影/视图设置/保存视图/恢复视图”。

## ③ 实操方法

1. 在指定电脑启动本项目，加载100口轨迹后等待30 s，确认数据全部绘制、无后台下载未完成。
2. Performance开启截图和Frames，录制连续旋转30 s，再录制缩放30 s、平移30 s。每种操作重复3轮，固定相同窗口、图例和轨迹数量；导出全部记录。
3. 对每轮每个连续1 s窗口统计呈现帧数，输出最小值及平均值；排除录制前后空闲，只保留操作窗口，不删掉中间停顿。同步核对Console错误及WebGL context lost。
4. 切到2D投影，在视图设置中更改剖面方位0°、45°、90°，核对对应剖面坐标。若需求中的剖视指空间裁切剖切，另外检查是否有实际裁切入口；仅投影不能冒充空间裁切。
5. 设置三维相机、二维范围、隐藏W010，点击保存视图；改变视角、显隐及范围，刷新页面后点击恢复视图。对照保存前后相机、范围、隐藏集合以及图形下载。
6. 导出图片并检查井名/刻度/图例无重叠，完成后清理本次业务记录。

## ④ 结果展示

- `test_data/results/collision/fps.csv`：`run,operation,window_start_s,window_end_s,presented_frames,fps,visible_wells,webgl_error`。
- `fps/`保存9份Performance记录、硬件信息、保存/恢复视图截图；`view_restore.csv`记录相机、轴范围和隐藏集合。

## ⑤ 结果分析

- 指定办公电脑、100口井、每种操作每个有效1 s窗口≥20 fps；最低帧率不足或持续卡死不合格，平均值不能代替下限。
- 投影剖面方位与结果一致、视图保存后可恢复。若无空间剖切而验收要求空间裁切，应明确记缺失，不以投影通过代替。
- 在其他硬件测得的帧率只对该硬件有效；未运行指定电脑测试记“未验证”。

# 连续72小时运行与24小时内存增长

## ① 测试数据

- 使用接口模块“连续72小时运行”章节的数据流和全部资源采样，两个模块共用一次实际72 h运行；输入为`test_data/transport/valid10000.jsonl`循环生成带新事件ID、新MD和当前时间的记录。
- 防碰固定50口邻井、每井至少2001点，1 m三项扫描；稳定阶段每10 s一个新测点，连续25920次，保留所有功能校验。

## ② 测试环境

- 本项目所有服务、Chromium长开页面、MySQL、Python`psutil`；对应监测命令和采集字段见接口模块同名章节。
- 关闭系统自动睡眠，保留服务运行日志，不通过定时重启降低内存增长。

## ③ 实操方法

1. 按接口模块“连续72小时运行”建立统一运行记录，先预热30 min，再同时记录防碰与接入基线；记录防碰参与井数量和真实扫描配置。
2. 每10 s送入一个新测点；自动防碰开启，页面自动刷新开启。每小时在页面依次执行查看井对、打开SF曲线、切换2D/3D、图例隐藏恢复、导出当前报表并记心跳。
3. 每分钟采样进程树RSS、CPU、数据库连接、页面JS堆及WebGL状态；每小时检查最新事件是否有对应当前扫描结果及完成状态。出现失败立即保留日志，测试继续记录但本轮判失败，不用重启后接续时间凑72 h。
4. 分别核对0～24、24～48、48～72 h端点RSS，并检查每个滑动24 h窗口；后台子进程用全部当前子进程RSS求和，不只看主进程。
5. 72 h结束停止数据源、停用本次连接器，导出防碰任务和异常信息；关闭服务前完成物理清理及零残留核对。

## ④ 结果展示

- 共用`test_data/results/transport/soak_resources.csv`和`soak_events.csv`；本模块输出`test_data/results/collision/soak_checks.csv`，字段`time,event_id,version_id,collision_task_id,neighbor_count,status,ui_action,ui_pass,error`。
- `soak_summary.csv`列`component,start,end,duration_h,rss_start,rss_end,growth_24h_pct,crashes,function_failures,verdict`。

## ⑤ 结果分析

- 实际持续≥72 h、无崩溃和功能失效；每个组件和合计RSS的24 h增长率`(end-start)/start×100%≤5%`。不以一次短测线性外推。
- 进程重启、功能心跳失败、扫描漏更新或任一24 h窗口超限均不合格。采样缺失或运行不足72 h记“未完成”，不能引用历史短测为本次通过。

# 浏览器软件形态与交付物完整性

## ① 测试数据

- 本项目当前源码、实际构建产物、部署文件和用户手册；`test_data/network/W000.csv`用于安装后最小业务操作。
- 待核文件：`ruoyi-java/ruoyi-admin/target/ruoyi-admin.jar`、`ruoyi-vue3/dist/`、`algorithm-server/vendor/`、`deploy/`、`README.md`及实际交付用户手册。未提供的交付文件不得登记为存在。

## ② 测试环境

- OpenJDK 17、Maven、Node.js/npm、Python、MySQL Community、Chromium；Python`hashlib`核验交付校验和。
- 只在本项目内构建，安装验证使用本项目明确的测试配置，不操作其他项目。

## ③ 实操方法

1. 对当前本项目源码执行`git status --short`，记录待交付版本及未提交变更；不把本地运行目录或凭据纳入交付。
2. 运行`(cd ruoyi-vue3 && npm run build:prod)`及`(cd ruoyi-java && mvn -pl ruoyi-admin -am package -DskipTests=false)`；算法侧执行`algorithm-server/.venv/bin/python -m compileall -q algorithm-server/app`。保存命令退出码及日志。
3. 检查JAR、前端静态文件、固定数值wheel、数据库初始化文件、安装/启动脚本、用户手册是否实际可打开；逐项计算SHA-256并登记。
4. 按用户手册在测试配置启动浏览器客户端和服务器，完成登录→导入W000→查看轨迹→一次防碰→导出。检查手册中的菜单及命令与当前版本相符。
5. 附件“浏览器系统（C/S架构）”按浏览器客户端与服务端实际部署核对，登记实际为B/S的技术形态；不能仅因文字命名差异省略源码、可执行程序、安装包或用户手册审查。

## ④ 结果展示

- `test_data/results/collision/delivery.csv`：`requirement,item,path,exists,sha256,build_exit,install_step,result`。
- `delivery/`保存构建日志、安装启动日志、最小业务操作截图与用户手册核对结果。

## ⑤ 结果分析

- 源码、可执行程序、安装包、用户手册四类均实际存在、可用且相互对应才通过；脚本存在不自动等于安装包已交付。
- 浏览器可完成真实业务链，构建成功但不能登录、计算或导出不合格。任何交付物未提供记缺失；架构实况如实登记，不改写附件要求。
