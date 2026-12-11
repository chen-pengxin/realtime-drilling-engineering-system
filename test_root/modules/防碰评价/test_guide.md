# AC01 邻井建档、批量导入与格式兼容

## ① 测试数据

- 全套共用`test_data/network/wellheads.csv`与`W000.csv`～`W100.csv`。W000为正钻井，W001～W100为邻井。W000及W002～W100各2001点，MD为0～2000 m、间隔1 m；W001为3001点、MD为0～3000 m的垂直障碍井。井口坐标逐井取井口表，不把相同测斜数值误认为空间重合。
- W000为渐增井斜轨迹，井斜0～60°、网格方位359°跨0°至3°；W002～W088为其平移邻井。W089、W100为异深正交水平井；W090～W099为垂直参考井及等级边界邻井。全部在首次建档时导入，后续按章节切换引用。
- `test_data/exchange/W000.txt`、`W000_mwd.csv`、`W000.wits`、`W000.lis`、`W000_witsml141.xml`、`W000_witsml20.xml`均表达W000同一组2001测点，只用于格式核对。Excel文件在第5步由W000.csv另存产生，不另造轨迹。
- `test_data/network/W000_design.csv`为W000相同基线延伸至MD2600的2601点设计轨迹；`W000_revision.csv`仅将MD1000井斜30°改为30.01°。这两份在后续指定步骤使用，不覆盖基线文件。

## ② 测试环境

- `realtime-drilling-engineering-system`已交付实例及授权测试账号：完成页面建档、导入、计算、下载。测试工程与Volve、鄂尔多斯等实验工程分离。
- 免费Chromium浏览器：操作页面，开发者工具Network保存业务请求、响应与错误，截图留证。
- LibreOffice Community Calc：查看输入CSV、另存Excel、建立验收记录。所有章节共用一份运行期记录文件，不为每章新建报告模板。
- 项目已有启动程序`deploy/local.sh`：只在需要启动独立验收实例时使用。本指南不以开发测试程序作为验收入口。

## ③ 实操方法

1. 首次执行时进入项目根目录，准备运行期证据目录并检查实例状态：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   mkdir -p test_root/test_data/results/{AC,PL,IO}
   ./deploy/local.sh status
   ```

   三服务均为RUNNING时使用当前验收实例。独立验收实例全部停止时运行`./deploy/local.sh start`；缺少构建产物时由交付人员按交付安装步骤准备，不重新初始化已有业务库。
2. 打开`http://127.0.0.1:5173`，以授权账号登录，人工填写验证码。进入“基础功能→工程项目管理”，新建区块`YS_执行日期时间`，省份选“陕西省”、授权用户选本次操作者、是否启用选“是”；在区块下新建同名井组。三个模块沿用本次区块和井组；已有本次记录时直接使用，不再次建档。
3. 用Calc打开井口表，逐行在井组下新增W000～W100及对应主井眼。W000选“正钻井”，邻井选已完成钻井状态。编辑各井基础资料，坐标系用局部东—北—垂向，井口纵坐标、横坐标、垂深按表填写，磁偏角和收敛角均0°。记录实际区块、井组、井、井眼ID。
4. 进入“工程参数管理→防碰评价与误差模型”，先保存现用配置到证据目录。仅在独立验收实例设：简化类别、恒定协方差模型、协方差矩阵`diag(9,9,9) m²`、误差椭球长半轴、半径直接求和、k=1、两井井径及附加余量0、三项扫描、步长1 m、手动初筛范围5000 m。保存后回读。工程默认配置影响同实例的新任务，执行期间不得让该实例同时承载正式实验作业。
5. 用Calc打开W000.csv，字符集UTF-8、分隔符逗号、首行列名，核对2001数据行，另存为`test_data/results/AC/W000.xlsx`，工作表名`survey`。不添加标题行或合并单元格。
6. 在测试井组点击“导入文件→选择文件”，一次多选W000.csv～W100.csv，不选井口表、设计表、复测表或初始点子集。逐文件核对工程层级与同名井眼，文件用途选实钻测斜。通过“解析内容”查看MD、井斜、方位映射，确认总数。自动层级匹配缺失时在该行确认页面选择已建的对应井眼，不能默认全部落到W000。
7. 确认每份文件时核对来源：m、deg、网格北、CRS为本实例局部坐标标识、深度基准MSL、高程0、首测点坐标等于井口表，测斜工具填`验收模拟测斜工具`，本版本误差参数沿用第4步。点击“预览差异→确定导入”，记录正式版本号、点数和质量状态；预览前500行不等于只导入500行。
8. 选择W000，在同一个导入窗口多选第5步Excel及`exchange`的TXT、MWD列名CSV、两种WITSML、WITS、LIS，逐一查看2001点及映射。只需确认一份同源数据以检查去重，其余核对解析预览后取消业务确认，保留原基线版本；重复上传不能产生重复测点。WITS/LIS方位按网格北解释，本文件收敛角为0°。没有某格式入口、解析拒绝或字段错位时登记对应格式失败，不改用内部解析函数。
9. 在W000导入W000_design.csv，用途选设计轨迹，确认2601点，记录设计版本。进入再规划“原始方案”，检查分页前后MD连续，页码切换确实改变行。完成规划模块首次50例提交后，再执行会增长实测轨迹的接入章节。
10. 在Calc新建`test_data/results/验收记录.xlsx`。每章主表使用其编号命名，逐点/逐帧等明细另用④指定的附表名；仅主表前10列固定为：`需求编号、用例编号、工程路径、输入文件及版本、配置版本、预期结果、实际结果、判定、证据相对路径、缺陷编号`，后续追加本章测量字段。实际结果只在执行后填写；判定用通过、不通过、未执行、证据不足。Network按本次请求筛选，保存脱敏HAR，删除Cookie、令牌和口令。
11. 三个模块共用本次工程至全部取证结束，不在各章之间删除再导入。结束时停用本次连接器，导出记录；按本次ID清理新增任务、告警、异常、文件及工程层级。当前“删除工程节点”提示为隐藏/归档，不能据此认定物理清理完成；由验收库管理员按本次ID清单物理清理关联记录并返回零残留查询结果，禁止删除其他工程数据。

## ④ 结果展示

执行完成后交付一份汇总工作簿、逐井正式轨道文件及导入原始证据。以下及后续各章的路径均为执行时实际保存位置；指南编写不生成测试结果。开始取证前在文件管理器创建表内父目录；同一轮沿用本目录，不同轮次须先保存旧轮次目录，禁止覆盖原件。

共用工作簿用Calc打开或新建后“另存为→Excel 2007–365（.xlsx）”，保存到下表路径。各编号主表A～J列统一为：需求编号（本章ID）、用例编号（单次操作或事件ID）、工程路径（区块/井组/井/井眼及ID）、输入文件及版本（本次实际输入）、配置版本（生效参数记录）、预期结果（判据）、实际结果（实测值或错误）、判定（通过/不通过/未执行/证据不足）、证据相对路径（相对results的文件名及工作表/行号）、缺陷编号（失败项追踪号，无则留空）。数值明细使用下表指定的附表，不占用主表A～J列。

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 文件导入汇总表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC01主表及AC01文件明细表 | 明细每文件一行：格式=实际编码格式；井眼ID=正式归属；文件ID/版本ID=确认导入后的业务编号；输入/正式点数=源行数/正式测点数；最小/最大MD(m)=覆盖范围；MD/I/A最大差(m/°/°)=逐点比较最大绝对差；重复后新增数=第二次确认后增量；状态=已确认或仅预览 | 在“工程项目管理→文件→解析内容”取得预览行数；确认后在对应井眼实钻测斜版本页读取ID、点数、范围。Calc按MD对齐源表与正式下载表，逐列相减取MAX(ABS(差值))，填入明细并在AC01汇总各格式判定。仅预览的格式不填写正式版本ID。 |
| 正式测点CSV | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W000_formal.csv`至`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W100_formal.csv` | MD(m)、井斜(°)、方位(°)为实际落库值；文件对应的版本ID在明细表登记 | 逐井打开本轮正式实钻版本，下载完整轨道表并按井名改为表列文件名。下载为Excel时保留原件，将数据页在Calc另存同名CSV，标注为格式转换件。 |
| 截图及请求日志 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/batch_mapping.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W000_parse.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/W000_versions.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/design_page_01.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/design_page_02.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/import.har` | 依次证明批量归属、字段映射、正式版本、两页原始方案；HAR保留URL、状态码、请求及响应、时间 | 对第6～9步相应页面用系统截图保存PNG；Network勾选保留日志，操作后“保存全部为HAR”，移除Cookie、Authorization、口令再保存。其他格式截图将W000_parse中的parse改为实际格式名，例如W000_witsml20。 |
| 清理数量表及查询原文 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`的AC01清理表；`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC01/cleanup_counts.txt` | 对象类型、测试ID范围、删除前数、删除后残留数、查询时刻；残留数指实际记录，非隐藏数 | 全部测试结束后把本轮ID交验收库管理员；将其执行的限定本轮ID的查询文本及返回数量原样保存TXT，抄入清理表。未取得查询返回值时填未核实。 |

主表应给出已确认文件数、归属正确数、各格式最大字段差、重复新增数与清理残留数，不以“上传成功”代替这些数值。后续各章统一采用上述工作簿保存方式；Network“复制响应”是选中本次业务请求→Response→复制响应→用文本编辑器另存UTF-8 JSON，保留原字段及URL/HTTP状态码，不手写一个成功响应。分页响应须逐页保存；分析表另外注明原字段到表头的映射。没有下载入口或响应缺字段时记录缺失，不把人工整理表写成系统自动导出。

## ⑤ 结果分析

- 101份轨迹逐井正确归属，W001有3001点，其余各2001点；MD、井斜、方位逐列一致，质量可用，才通过批量导入项。仅上传成功、只看预览或行数一致不构成通过。
- Excel、CSV、TXT、WITSML两版本、MWD列名CSV及WITS/LIS分别判定；列名样例只证明该公开字段布局，不代表所有厂商专有文件均通过。
- 同源重复不新增测点、不错误建立新当前版本；设计和实钻用途分离。任一串井、单位错位、漏行或把实验井改为测试井均不通过。

# AC02 井口、方位基准和单位的坐标归一

## ① 测试数据

- 沿用AC01的W000、原基线版本及`test_data/reference/W000_positions.csv`，不重导井网。
- `test_data/exchange/W000_true.csv`为同2001点，源方位=网格方位+2°；`W000_magnetic.csv`为网格方位−3°；`W000_feet_rad.csv`为同一网格轨迹的ft/rad表达。磁偏角5°、收敛角2°，四份归一后应完全一致。
- 负例复用真北文件，在预览中清空收敛角及可归算投影信息，不新增负例文件。

## ② 测试环境

- 同一验收实例、Chromium：核对来源配置、归算预览及业务导出。
- Calc：按MD对齐坐标，计算三维差和方位环绕差，不调用系统坐标归算程序制作参考答案。

## ③ 实操方法

1. 在AC01同一W000井眼打开测斜导入，选择真北文件，导入方式完整导入，来源指北方向真北、单位m/deg、收敛角2°、井口0/0/0、MSL和高程0。点击“预览差异”，保存归一测点响应后取消确认，保持基线不变。
2. 在同一井眼预览磁北文件，填磁北、磁偏角5°、收敛角2°；再预览英尺/弧度文件，填网格北、ft/rad。三次都只预览，不反复切换正式版本。
3. 从Network保存三份预览返回的归算数值，按响应中的MD、井斜、方位、N/E/TVD列复制到AC02逐点表，与独立坐标参考按MD匹配。若预览不提供完整坐标，使用本次W000下专用核对井眼确认这三份数据，各建一次；完成后保留至统一清理，不覆盖主井眼。
4. 在表中计算：位置差`SQRT((N实−N参)^2+(E实−E参)^2+(TVD实−TVD参)^2)`；角差`ABS(MOD(A实−A参+180;360)−180)`。换算后MD须覆盖0～2000 m且仍有2001点。
5. 预览真北负例，清空收敛角且不提供投影坐标。记录拒绝信息与确认按钮状态；恢复2°后同一文件应可正常预览。禁止手填0°把缺失条件变成合法输入。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 逐点归一对照表及数值汇总 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC02主表及AC02逐点表 | 逐点表每种来源每MD一行：来源=true/magnetic/feet_rad；原MD/角度单位=输入声明；归一MD/I/A=m/°/网格方位°；系统N/E/TVD与参考N/E/TVD(m)=同基准坐标；位置差(m)、环绕角差(°)=第4步公式；辅助版本ID=仅在实际确认时填 | 将三份预览响应的完整测点数组分别复制至Calc，与reference/W000_positions.csv按归一MD匹配，按第4步填公式并下拉全部2001点。按来源筛选，用MAX求位置差及角差，在AC02填匹配点数、最大差和拒绝/恢复结果。 |
| 归算原始响应 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/true_preview.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/magnetic_preview.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/feet_rad_preview.json` | 原始测点、归一值、坐标及来源参数；没有的坐标字段标缺失 | 每次点预览后从Network复制本次响应保存；若改用专用核对井眼正式下载，再保存为同目录true_formal.csv、magnetic_formal.csv、feet_rad_formal.csv，并在表中指明替代证据和版本。 |
| 来源及拒绝证据PNG | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/true_source.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/magnetic_source.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/feet_rad_source.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/missing_convergence.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC02/restored_convergence.png` | 来源截图包含单位/北向/收敛角；负例截图包含错误全文、按钮状态；恢复截图含2°及成功预览 | 依次在来源表单、清空收敛角后的预览、恢复后的预览截图保存；表中登记与哪份JSON同一次操作。 |

## ⑤ 结果分析

- 三种来源表达与网格北基线2001点一一匹配、位置差≤0.01 m、方位环绕差≤10⁻⁶°，且源单位保留可追溯，才通过。
- 磁北采用`A网格=A磁+5−2`，真北采用`A网格=A真−2`。重复加角、英尺坐标当米、缺归算条件仍保存为有效数据均不通过。

# AC03 最小曲率轨迹计算精度

## ① 测试数据

- 使用AC01已保存的W000基线2001点及`test_data/reference/W000_positions.csv`；该参考以独立双精度三角公式积分，包含跨0°方位和近垂直段。
- `test_data/reference/commercial_positions.csv`仅有表头，等待同一W000数据、同插值和同坐标基准的外部参考，不能用系统自身导出回填。

## ② 测试环境

- Chromium：从系统取得正式轨迹坐标及版本信息。
- Calc：逐点对齐和差值统计。商业对标使用由参考数据提供方交付的CSV，执行人员不需要购置软件。

## ③ 实操方法

1. 在“工程项目管理”选W000主井眼，打开AC01记录的基线版本，确认最小曲率、网格北、m/deg、原点0/0/0及MSL。下载该版本完整轨道表，存为`test_data/results/AC/AC03/W000_system.csv`。
2. 用Calc打开系统表和独立参考，按MD升序；各应2001行、无重复键。在AC03逐点表中将系统N/E/TVD置于B～D列，参考置于E～G列，A列为共同MD，H2输入`=SQRT((B2-E2)^2+(C2-F2)^2+(D2-G2)^2)`并填充至H2002。用`=MAX(H2:H2002)`取得最大误差，筛选H>0.01取得超限点。
3. 抽核MD0、1、1000、2000及网格方位跨0°前后点，确认没有方向跳变。按独立公式复算一个区间：`β=acos(cosI1 cosI2+sinI1 sinI2 cos(A2−A1))`，输入三角函数前转弧度；`RF=2 tan(β/2)/β`，β趋0时RF=1；三个增量分别为`ΔMD/2×RF×(sinI1 cosA1+sinI2 cosA2)`、对应sinA项、对应cosI项。比较的是完整精度导出值。
4. 从参考提供方取得W000逐点商业参考，同时取得软件版本、插值方法、单位、井口、深度基准、北向及源输入校验和；写入AC03表的参考信息区。导入商业参考CSV，重复第2步，以0.1 m作限值。参考为空或基准不一致时登记证据不足，不填0误差。
5. 将逐点比较表和最大误差保存到AC03，引用下载文件及两个参考来源。无需再次导入原始测斜。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 正式轨迹原件及参数截图 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/W000_system.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/W000_parameters.png` | CSV为MD(m)、N/E/TVD(m)完整精度坐标；截图为井眼、版本、最小曲率、单位、北向及原点 | 第1步在基线版本页下载完整轨道，保留原件；同页来源/计算参数截图。若原生格式非CSV，先保留下载原名，再在Calc转换CSV，不四舍五入。 |
| 独立逐点误差表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC03主表、AC03逐点表 | 附表A=MD；B～D=系统N/E/TVD；E～G=独立参考N/E/TVD；H=三维位置差(m)；I=限值0.01 m；J=H>I；主表记录最大误差、对应MD、超限点数、匹配点数 | 按第2步在AC03逐点表写H列公式，下拉至2002行；MAX(H2:H2002)取最大值，筛选H等于最大值取MD，COUNTIF(H2:H2002;">0.01")取超限数。保存工作簿即可拿到可复算数值。 |
| 商业参考及独立对标表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/commercial_positions.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC03/commercial_source.txt`；工作簿AC03商业对照表 | CSV为提供方同MD坐标；TXT为软件/版本、插值、单位、原点、北向、输入校验和及提供方；对照列与逐点表相同，限值0.1 m | 由参考提供方交付原件，保存原始来源说明；Calc按MD对齐后复用位置差公式，在主表单列商业最大差及超限数。没有参考时不生成填零CSV，主表记证据不足。 |

## ⑤ 结果分析

- 独立双精度参考全部点位置差≤0.01 m；商业同插值参考全部点≤0.1 m，分别判定。平均误差不能抵消单点超限。
- 缺点、重复MD、对齐错误或参考来自同一待测实现时，比较证据无效；没有商业参考不能判商业对标通过。

# AC04 复测替换与多版本轨迹

## ① 测试数据

- 沿用W000基线；`test_data/network/W000_revision.csv`仍为2001点，仅MD1000井斜30°改30.01°，不改变其他源测点。
- 后续规划及连续接入仍以AC01基线为起始版本；本章复测在W000专用“复测核对”井眼进行一次，避免改动主井眼的固定输入。

## ② 测试环境

- Chromium：建立核对井眼、复测预览、版本比较、切换与下载。
- Calc：比较两版源测点和归算坐标；使用AC01相同字段与误差配置。

## ③ 实操方法

1. 在W000下仅新建一次“复测核对”井眼，用W000.csv建立基线；这是隔离版本替换的副本，其他章节不新增同用途井眼。
2. 在该井眼导入W000_revision.csv，方式选“复测修订”，父版本选刚建的基线，起止测深均1000 m，修订说明填“MD1000模拟复测，井斜增加0.01°”。点“预览差异”，应仅列一处源测量修订，并列明下游重算范围。
3. 点“确定导入”，记录新版本和父版本。下载两版轨道表，确认MD≤999的坐标与源测量不变，MD1000及之后按新测量重新归算；新版本仍2001点。
4. 在版本列表分别打开父版和新版，核对测斜工具、来源文件、修订说明、版本关系及表格值。刷新页面再次读取，不以未保存预览代替持久版本。
5. 在新版再次预览相同复测文件，记录无变化复用行为；取消后回到主井眼核对基线版本号和末点MD2000未变。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 两版轨迹及差异响应 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/parent.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/revised.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/revision_preview.json` | CSV含MD/I/A及N/E/TVD；JSON为修订点、父版本和重算范围的原始返回 | 在复测核对井眼分别打开父版/新版下载，重命名parent/revised；确定导入前从Network复制预览响应。版本ID在AC04表关联，不用主井眼版本替代。 |
| 源测量及坐标差异表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC04主表及AC04差异表 | 每MD一行：父/新版ID、父/新I/A、ΔI/ΔA(°)、父/新N/E/TVD(m)、三维差(m)、源测量是否变化；摘要记录总点数、首个/末个坐标变化MD、旧版可读/刷新一致/主井未变 | Calc按MD合并两CSV，相减并筛选非零；独立列出MD999、1000、1001、2000四行。源测量变化数用COUNTIF统计，应只有一处；重算范围同时对照预览响应，不能仅凭非零差推断重算执行范围。 |
| 版本持久化截图 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/version_sources.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/revised_after_refresh.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/main_baseline.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC04/no_change_preview.png` | 含父子关系、来源及修订原因、刷新后值、主井基线版本/MD、再次预览无变化结果 | 第4～5步分别截图；在主表填写各截图对应版本和检查结果。 |

## ⑤ 结果分析

- 仅指定测量被替换、下游归算更新、父版本可读、修订来源完整、主井眼固定输入未变才通过。
- 覆盖原文件、改写旧版、漏重算下游、无变化重复增版或数据串到主井眼均不通过。

# AC05 三项防碰扫描、绕行圆柱和最近距离精度

## ① 测试数据

- 常规使用W000与W001～W050的已有版本；几何对照使用同一井网中W089与W100：异深3 m、正交水平轨迹，最近距离3 m，本井MD37 m、邻井MD42 m；水平面无交点。
- W090与W099为平行垂直井，距离30 m，最近点不唯一。两组均已在AC01导入，不新增文件。
- `test_data/reference/commercial_distances.csv`为外部同插值、同扫描方法与步长的参考输入，当前只有表头。

## ② 测试环境

- Chromium：任务中心防碰评价、三方法明细、图例、图形导出和Network。
- Calc：距离及MD对照，独立几何计算和参考数据差值。

## ③ 实操方法

1. 进入“任务中心→防碰评价”，选W000主井眼，在“参与扫描的邻井”选择W001～W050，点“保存邻井关系”。“扫描设置”选三项扫描、最大扫描点间距1 m，保存任务配置，点“执行防碰扫描”。
2. 打开“防碰详情”，检查50井各三方法的状态，共150条方法记录。分页查看全部，不只看最危险井。分别记录各方法最近距离、本井MD、邻井MD及最小SF；距离最小与SF最小的位置分别保存。
3. 在同一页面依次选最近距离、法面、水平面各执行一次，再恢复三项扫描，核对同一井对结果对应；步长改0.5、2 m各保存并执行，刷新确认值生效，最终恢复1 m。每次结果以任务号区分，沿用相同输入版本。
4. 打开绕行圆柱图，核对50邻井同图、角度与径向刻度、测深标记、风险标识；逐个点W001和W002图例隐藏及恢复，其他井保留。点击一个扫描位置，记录两井MD后在3D查看对应连线；不把包络外壳当绕行圆柱图。
5. 切W089为参考井，仅选W100，按相同设置扫描。最近距离及法面应3 m、MD37/42；水平面应明确无交点。再切W090与W099，距离应30 m；最近点非唯一时不要求固定MD，但两点距离及平行几何须成立。结束后切回W000及50邻井。
6. 在第5步几何井对上取得外部参考，填入商业距离CSV：方法用`closest/normal_plane/horizontal_plane`，步长1 m，附两井版本和插值信息。无交点不填0。按井对+方法+步长一一对应，在AC05计算`ABS(系统距离−参考距离)`。缺参考或有效方法缺行时保留证据不足。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 扫描原始响应 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W000_50_step1.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W000_50_step0p5.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W000_50_step2.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W089_W100.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/W090_W099.json` | 含任务号、输入版本、扫描配置、逐井逐方法状态与距离/SF/双井MD；无交点保留原状态而非0 | 每次任务完成后在防碰详情逐页读取全部邻井，Network复制结果响应。分页时文件名在扩展名前加_page001、_page002，直到总数覆盖50井；单方法任务另存W000_50_closest.json、_normal_plane.json、_horizontal_plane.json。 |
| 方法及几何对照表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC05主表、AC05方法明细、AC05几何对照 | 关联键=任务+参考井版本+邻井版本+方法+步长；状态=完成/无交点/失败；D(m)=该方法最近距；MD本/邻(m)=D对应位置；SF最小及其双MD=另一独立极小位置；参考D/误差(m)=几何或商业参考对照 | 将响应逐井数组展开，再把每井三方法展开成3行，用Calc录入原字段映射。1 m主任务应150行；按井对取有效D的MIN与综合D核对。几何表填理论3 m、30 m及双MD37/42，商业参考仅在提供方交付后填，误差用ABS(系统D−参考D)。摘要给出方法总数、缺行数、最大几何/商业误差。 |
| 绕行圆柱原图及联动证据 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/cylinder.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/cylinder_W001_hidden.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/cylinder_selected_3d.png` | 圆柱图含50井图例、角度/径向/MD刻度；后两图对应隐藏及同一双井MD连线 | 在图内下载或“导出当前图形PNG”保存第一图；操作图例和选点后分别截图。无导出入口时第一图也截图，并在主表写明缺失。 |
| 商业距离参考原件 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/commercial_distances.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC05/commercial_source.txt` | 同井对/方法/步长/版本的D与双MD；说明插值和软件版本 | 从外部参考提供方取得并原样保存，按关联键加入AC05几何对照；无交点留空且保留状态，不生成伪参考数值。 |

## ⑤ 结果分析

- 三项均实际执行，综合最近距取有效方法的最小值；方法平面约束不同，不要求三种距离相等。无交点应单列，不能伪造距离或安全结论。
- 几何算例偏差≤0.01 m；外部同插值参考每有效方法偏差≤0.1 m。三个步长实际生效且默认1 m。
- 圆柱图同图图例可控制全部邻井；缺井、静默漏算、双井MD颠倒或用最小SF位置冒充最近距位置均不通过。

# AC06 分离系数公式和不确定性模型配置

## ① 测试数据

- 沿用W090与W099，平行距离30 m；各版本恒定协方差`diag(9,9,9)`，长半轴半径各3 m，k=1时SF=5，k=2时SF=2.5。
- 同一W000与W002用于切换ISCWSA及简化模型。负例为k=0、负误差幅值、非有限值，只在配置输入中尝试，不另造轨迹文件。

## ② 测试环境

- Chromium：工程参数管理、测斜版本误差参数、任务输入与结果。
- Calc：核对同位置D、r1、r2、k及公式；独立计算不调用算法服务。

## ③ 实操方法

1. 打开AC01保存的基线配置，确认半径方法为误差椭球长半轴、SF组合为半径直接相加、k1、井径和余量0；打开W090/W099正式版本，确认协方差参数一致。
2. 在防碰评价选择这两井，三项扫描1 m，保存并执行。Network响应按同一profile位置取得D、两井半径和SF；AC06公式表列B～E依次填D、r1、r2、k，F2输入`=B2/(E2*(C2+D2))`，G列填系统SF，H2输入`=ABS(F2-G2)`。
3. 将k改2保存，回读配置、重新扫描同一井对，检查D与半径未变、SF减半。不能拿上一次缓存结果当本次结果。恢复k1。
4. 保存W000与W002当前版本参数。在工具参数核对页面选择ISCWSA工具误差模型，使用界面提供的完整默认误差项，记录每项幅值和单位；形成独立参数版本后重新扫描。再用简化模型相同轨迹扫描。比较两次实际模型标识、半径和SF，不预设两种模型结果应相等。页面不能形成或选择不同参数版本时登记配置链路缺失，不改数据库绕过。
5. 在输入框尝试k0、负误差幅值及NaN，记录输入阻止或保存拒绝；刷新确认原有效参数未被覆盖。恢复AC01验收配置，记录恢复后的配置版本；不向界面备注写测试过程。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 模型配置及同位置剖面响应 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/model_k1.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/model_k2.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/profile_k1.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/profile_k2.json` | 模型ID/版本、协方差(m²)、半径定义、k；剖面为同一双井位置的D/r1/r2(m)、SF与双MD | 参数保存后刷新，从Network复制回读响应；每个k完成扫描后复制剖面响应。必须有同位置半径，只有全局最小D和最小SF时标证据不齐。 |
| SF公式复核表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC06主表及AC06公式表 | A=本井MD，B=D(m)，C=r1(m)，D=r2(m)，E=k，F=复算SF，G=系统SF，H=绝对差；附模型版本和邻井MD | 用Calc录入同位置数据，F2输入=B2/(E2*(C2+D2))，H2输入=ABS(F2-G2)，逐行下拉。主表列k=1/k=2系统SF、复算SF、最大差、配置回读是否一致，不将示例5/2.5填为实测值。 |
| ISCWSA/简化模型切换原件及对照 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/iscwsa_model.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/iscwsa_profile.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/simplified_model.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/simplified_profile.json`；工作簿AC06模型表 | 模型ID/版本、逐误差项幅值/单位、半径定义、输入轨迹版本、同MD半径/SF；两模型结果不要求相同 | 第4步每次保存参数版本并回读，Network复制模型与扫描剖面响应；Calc按同井对/同MD列两版模型ID、半径和SF，检查实际切换链路和来源。入口缺失或模型ID未变时登记失败，不造参数版本。 |
| 参数拒绝与恢复PNG | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/negative_error.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/nonfinite_error.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/invalid_k.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC06/model_restored.png` | 参数值、校验全文、保存按钮状态以及最终恢复k=1的配置 | 对第③节所列非法配置逐次截图；恢复后刷新截图并核对回读。 |

## ⑤ 结果分析

- 基准公式`SF=D/[k×(r1+r2)]`在同位置数值差≤10⁻⁹，30 m算例SF分别5和2.5；配置修改持久生效才通过。
- ISCWSA或经验模型实际参与不确定半径计算，模型、参数、单位及版本可追溯；只更换页面名称不通过。
- 非法配置未覆盖旧配置。缺半径、缺测量历史或分子分母取自不同MD时不判公式通过。

# AC07 四级风险边界与自定义阈值

## ① 测试数据

- 沿用W090作参考、W091～W099作邻井；距离依次5、5.001、6、6.000006、9、9.000006、15、15.000006、30 m，均为已导入的平行垂直井。
- `test_data/reference/sf_boundaries.csv`列明r1=r2=3、k1的SF和预期等级，覆盖等号及阈值上方10⁻⁶。

## ② 测试环境

- Chromium：参数保存、逐井评价及颜色核对。
- Calc：按SF边界表逐行比对；使用导出完整值，避免页面三位小数掩盖边界。

## ③ 实操方法

1. 确认AC06已恢复基准模型和k1；风险阈值红1、橙1.5、黄2.5、中心距红线5 m。保存并刷新回读。
2. W090选择W091～W099全部9邻井，三项扫描1 m，执行并记录每井方法明细、D、SF、最终等级和两指标等级。与边界表逐行对应。
3. 中心距独立门槛：保持W090/W091，先保留k1和协方差，记录D5直接红；再将红色SF阈值降低到0.1、橙0.2、黄0.3，D5仍应红。将中心距门槛改4.9重新扫描，该井对按SF划分应蓝；恢复中心距5。
4. 自定义SF门槛设红0.8、橙1.2、黄2.0，重新扫描9井，按新值逐行复算等级并刷新回读；再尝试红2、橙1的倒置输入，记录拒绝。恢复默认1/1.5/2.5及中心距5。
5. 切回W000和50邻井，确认后续任务采用恢复配置；本章不重新上传边界井。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 边界分级对照表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC07主表及AC07边界表 | 每井对/配置一行：邻井、D(m)、SF、SF各门槛、中心距门槛(m)、预期等级、实际等级、触发指标、是否一致；触发指标区分SF、D或两者 | 从W090与各边界邻井详情复制实际D/SF/级别；将参数回读门槛填入表，按③节边界含等号规则写Calc IF判定预期等级，与系统等级逐行比较；主表给出默认/自定义/中心距单独触发的样本数及不一致数。 |
| 分级及配置响应 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/default_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/custom_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/distance5_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/distance4p9_results.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/thresholds.json` | 原始每井D/SF/等级/触发原因及生效阈值版本；分页命名加_page001起 | 在默认/自定义及中心距5 m、4.9 m各工况完成后，Network分别复制逐井分级响应；保存前后参数回读响应分别在thresholds文件名前加before_、after_，主表指明与结果任务对应关系。 |
| 非法门槛及恢复截图 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/invalid_thresholds.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC07/default_restored.png` | 倒置门槛拒绝全文及最终恢复配置 | 在参数表单执行③节负例后截图；恢复默认、刷新再截图。不以人工配色代替实际分级响应。 |

## ⑤ 结果分析

- 默认SF≤1红，(1,1.5]橙，(1.5,2.5]黄，>2.5蓝；D≤5直接红，两指标取更危险等级，全部9井正确才通过。
- 自定义门槛实际改变结果、刷新后持久有效、非法顺序拒绝；边界值显示四舍五入但后台判定正确不算缺陷，须依据完整导出值核查。

# AC08 三维风险呈现与栏目内二维联动

## ① 测试数据

- 复用W000及50邻井、AC05已完成结果，包含轨迹、最近井对、SF曲线；使用AC07边界井结果补充红橙黄蓝显示，不新增图形专用数据。
- 规划栏目引用PL01保存的结果；预测与实时大屏引用同一W000接入后的结果。缺少结果时先完成对应业务步骤，不填写模拟通过记录。

## ② 测试环境

- Chromium可见窗口、鼠标、屏幕截图/系统录屏：检查操作响应及文字布局。
- 同一实例的防碰、再规划、预测、实时大屏页面；不跨栏目共享相机状态作为合格要求。

## ③ 实操方法

1. 防碰页打开3D轨迹，核对主井及邻井数量、风险井段着色、最近距离连线与详情值；在SF随井深曲线上点选一处，记录井对及MD，切3D检查标记、聚焦和连线是否落在相应两点。
2. 在3D拖动水平旋转90°，滚轮放大两档，选择平移工具将轨迹移至视窗右侧；切2D投影，检查中心、尺度及剖面方向对应。二维只检查其投影可表达的平移、缩放与剖面方位，不要求产生空间俯仰角。
3. 在2D平移、缩放并选一个测点，切回3D核对选择位置与局部聚焦。点W001图例隐藏，再切2D，确认同一轨迹隐藏；恢复图例后两视图恢复。点“聚焦局部”“复位视图”，检查选中井段和全井网范围。
4. 在防碰详情的SF图、水平投影图与绕行圆柱图重复选点和图例操作，核对同一栏目下的井对、MD和可见性。图中全部邻井可通过图例操作，不使用额外单井抽屉替代全井网。
5. 对再规划、预测、实时大屏各重复第2～3步，分别记录。再返回防碰页，确认其他栏目操作未覆盖防碰自己的视角、选择和显示状态。
6. 在1366×768与1920×1080、浏览器100%缩放下检查标题、轴标、图例、悬浮信息，滚动图例查看全部井名。导出当前图再检查文字边界，不能只看屏幕缩略图。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 各栏目联动操作录屏 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/anticollision_link.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/planning_link.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/prediction_link.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/dashboard_link.mp4` | 录屏同时包含操作动作与同栏目2D/3D响应；需能辨认井名、图例、选点MD、相机变化及其他栏目保持独立 | 用操作系统录屏框住本栏目全部图，依次执行旋转、缩放、平移、显示/隐藏、聚焦和选点后停止保存；系统输出MOV/WebM时保留实际扩展名并在表登记，不仅修改扩展名。 |
| 联动及重叠检查表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC08主表及AC08交互表 | 栏目、分辨率(px)、动作、操作起止视频秒、源图/目标图、选择井/双MD、前后可见性、预期/实际响应、文字重叠位置；未支持动作单列 | 播放四份录屏逐动作登记时间区间，对照2D/3D同一MD与井对；两分辨率逐图检查，汇总动作总数、联动失败数、重叠处数。导图不能替代交互证据。 |
| 两分辨率静态图 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/anticollision_1920x1080.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC08/anticollision_1366x768.png` | 全图文字、图例、刻度及选点标记；规划/预测/大屏同样取图 | 用浏览器窗口设定③节分辨率截图；其他栏目将文件名前缀替换为planning、prediction、dashboard。图内PNG下载另存前缀_export.png，不能代替完整界面截图。 |

## ⑤ 结果分析

- 各栏目内部旋转/投影方向、缩放、平移、隐藏、聚焦和扫描选点保持一致，风险颜色、最近连线及SF位置一致；栏目间状态独立。
- 文字被轴线、图例或其他文字遮挡，选错井对、MD跳错、隐藏失步、图例遗漏或导出布局损坏均不通过。截图存在不能代替操作联动证据。

# AC09 防碰状态报表、日报与图形导出

## ① 测试数据

- 复用AC05 W000的50邻井结果及AC07风险边界结果。日期取实际执行日，时区Asia/Shanghai，不伪造历史任务日期。
- 状态报表取单次任务；日报取当天本测试工程全部有效评价，任务ID从已有历史取得。

## ② 测试环境

- Chromium：业务导出与PDF查看；Calc：Excel逐表检查；系统图片查看器：PNG检查。

## ③ 实操方法

1. 在W000已完成防碰结果记录任务号、版本、最小距离、最小SF、对应两井MD及50邻井。
2. 点“导出→防碰状态报表Excel”，再导出同任务PDF。分别打开，核对工程路径、时间、单位、方法、阈值、各邻井数值与页面相同，分页末尾没有漏井。
3. 点“当日防碰日报Excel/PDF”，记录报告实际覆盖范围。将其中本测试工程任务与历史列表按当天时间范围逐一对账；若报告包含其他工程，停止分发并登记范围缺陷。
4. 切3D、SF曲线、二维扫描及绕行圆柱，逐图用页面或图内下载入口导出PNG。核对井名、坐标单位、风险图例、文字完整及当前可见性。
5. 将AC07边界风险结果导出一次，检查不同颜色与报警级别没有在报告中全部变为安全。将下载原件保存，不通过人工改表修复系统输出。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 系统防碰状态报表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/status.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/status.pdf` | 工程/井眼、任务/版本、报告时间、方法/步长/阈值；各邻井D(m)、SF、对应双MD(m)、等级。以文件实际字段为准，缺列记缺失 | 在同一已完成任务点“导出→防碰状态报表Excel/PDF”，浏览器下载完成后移至此路径；保留系统内容，不人工补列冒充原生字段。 |
| 系统当日日报及边界报表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/daily.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/daily.pdf`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/boundary_status.xlsx` | 日报须有日期范围/工程范围/任务记录；边界报表须保留各等级原色与数值 | “导出→当日防碰日报Excel/PDF”；再打开AC07边界任务导出状态Excel，命名boundary_status。日期范围和任务号在AC09表登记。 |
| 四种图形PNG | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/trajectory_3d.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/sf_curve.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/scan_2d.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC09/cylinder.png` | 轨迹/风险井段及连线；SF—MD；扫描双井MD/距离；绕行圆柱图例/刻度。须保留井名、单位及当前可见性 | 在对应图中用图内下载或“导出当前图形PNG”；没入口只另存同名_screenshot.png并记录导出缺失，不能将截图当原生图形导出。 |
| 导出字段核对表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC09主表及AC09字段表 | 每文件/任务/邻井/字段一行：文件页或单元格、页面值、导出值、数值差、缺失/重叠；摘要为总邻井数、漏行数、最大D/SF差、打不开文件数 | 分别用Calc和PDF阅读器打开原件；从页面详情抄同一任务值，Calc对数值相减并按井ID核对数量；日报按实际日期对历史任务逐一勾稽。 |

## ⑤ 结果分析

- 两种报表各支持Excel/PDF，数值与对应任务/日期范围一致，50邻井完整、版本与来源可追溯、图形可辨读才通过。
- 缺导出入口、空文件、报错、漏井、日期错、跨工程泄露或只有截图没有要求的原生报表均不通过。

# AC10 50邻井评价与100邻井压力规模

## ① 测试数据

- 沿用首次导入的W000及W001～W100，每井≥2000测点。基础工况50邻井，压力工况100邻井，分别对应总井数51和101。
- AC13三维性能用总井数100，即W000加W001～W099；不把100口总井数误称100邻井。

## ② 测试环境

- Chromium及Network：选择完整井网并记录请求/返回；操作系统任务管理器或活动监视器：记录CPU、内存和进程身份。
- Calc：按邻井ID和版本对账。两工况使用同一电脑、三项扫描1 m、相同误差配置。

## ③ 实操方法

1. 在AC01记录中确认101井版本及点数；防碰页参考W000，手动范围5000 m，选择W001～W050并保存邻井关系。
2. 点执行防碰扫描，保持其他约束。记录任务起止、请求中的50邻井ID、方法完成/无交点/失败状态及页面可操作性；检查50井是否均有三方法记录。
3. 只扩展邻井选择至W001～W100，保存并执行。记录100井、每井点数及300条方法状态；自动初筛可减少数值候选段，但必须保留每口井的处理依据，不将过滤井记为扫描完成。
4. 压力计算期间操作表格分页、查看详情及切换2D/3D；记录卡死、请求错误、缺井、内存与恢复情况。完成后回到50邻井设置，核对已有结果仍可读取。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 两规模请求/结果日志 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/50_neighbors.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/100_neighbors.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/50_history.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/100_history.png` | HAR含提交的井ID、输入版本、任务及所有分页结果；历史截图含起止/终态。过滤井保留过滤依据 | 每种规模单独清空Network并保留日志，提交至终态后翻全部结果分页再保存脱敏HAR；历史页截图保存，不仅保留请求成功码。 |
| 逐井规模对账与统计 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC10主表及AC10井表 | 每规模每邻井一行：输入ID/点数/版本、返回ID、三方法状态、过滤依据；主表给邻井50/100、总井51/101、方法150/300、缺井/失败数、端到端秒和资源峰值 | 从HAR请求展开ID列表，与返回逐井方法按ID匹配；点数取AC01正式版本。任务结束减开始得到耗时，按方法状态COUNTIF计数，缺井不得算完成。 |
| 压力期间操作与资源证据 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/scale_interaction.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/resources.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC10/resource_monitor.png` | 录屏含分页、详情、2D/3D切换及资源监视；CSV列采样UTC、组件/PID、RSS(bytes)、CPU(%)、来源截图/视频秒 | 打开操作系统资源监视器定位本项目服务和页面进程，录屏覆盖两次任务；固定1 s刷新并逐秒将读数录入Calc，另存resources.csv。RSS单位MiB时乘1048576，峰值取MAX并注明是1 s采样峰值；缺采样时填未测，不猜峰值。 |

## ⑤ 结果分析

- 50邻井全部纳入评价且每井≥2000点满足基础规模；100邻井压力结果、失败及资源情况单列，不用50井结果替代。
- 静默截断井数或测点、关闭某扫描/约束后才完成、界面失效均不通过。明确无交点是方法结果，服务失败不是。

# AC11 新数据至防碰状态刷新的时效

## ① 测试数据

- 沿用W000与50邻井，数据源为`test_data/stream/increment26100.csv`前60条，MD2001～2060、井斜60°、方位3°，通过IO01连接器接入。
- 50邻井取前30事件，单邻井取后30事件。只在PL01固定基线首次50例完成后推进主井实测；不重导主井来重置时钟。

## ② 测试环境

- 同一实例、ChromiumNetwork/Performance与操作系统含音频录屏；IO01可控源提供接收事件序号和时间。
- Calc：对齐事件与结果版本。所有跨进程时间用同步UTC毫秒；同一浏览器间隔用Performance，不相减不同进程的单调时钟。

## ③ 实操方法

1. 按IO01建立W000增量连接器，先暂停源。防碰页选择50邻井、三项扫描1 m，保存；启用工程自动化总控及防碰阶段，记录轮询、刷新和运行并发配置，不降低业务约束。
2. 先在独立终端显示UTC毫秒时钟，录屏范围同时包含这个小终端和业务页面。以下命令只供执行验收时运行，结束按Ctrl+C：

   ```bash
   cd '/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system'
   python3 -u -c 'import time; exec("while True:\n print(\"\\rUTC epoch ms=\"+str(time.time_ns()//1000000),end=\"\",flush=True)\n time.sleep(0.05)")'
   ```

   录屏至少60 fps并记录实际帧率；时钟约50 ms刷新误差加一帧间隔必须计入判定不确定度。开始Performance记录与屏幕录制，源每10 s发送一条，发前30条。每次从连接器运行记录取得实际到达时间t0；从自动防碰结果取得提交时间t1，画面首次显示该版本/MD的时刻t2。两者分别计算，不能用按钮点击时间代替到达时间。
3. 若系统提供`DATA_RECEIVED_TO_RESULT_COMMIT`计时，核对其起点、终点、完整标志及关联事件；无起点或只有算法耗时时记录缺失，不自行填全网刷新耗时。
4. 停源，只将邻井选择改为W002并保存，继续后30条。保持配置，按同一口径记录。源事件间隔10 s保证前一轮能够单独对应，不把未完成事件覆盖当成功。
5. 分别统计每组30次从数据到达到结果提交、到页面可见的最大值、P50/P95、超限数及无对应结果数。结束后停源，恢复50邻井；保存此时主井MD2060，后续接入从下一有效MD继续。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 原始任务计时及页面时序 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/events.har`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/refresh_trace.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/refresh.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC11/source.jsonl` | HAR含接入与自动结果完整计时；trace含页面时间线；录屏含MD/版本首次可见；源账本为源端发送时间，只作事件关联 | 第2步Network保留日志，Performance开始→发送60事件→停止→保存性能分析为trace；录屏前显示UTC毫秒时钟并与性能记录对齐，记录偏差。源账本复制本次发送程序实际输出至source.jsonl，注明原路径；未产生日志则如实缺失。 |
| 逐事件刷新表及统计 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC11主表及AC11时序表 | 序号/MD/源ID、接入记录/版本/任务ID、邻井数；t0=接收UTC ms、t1=结果提交UTC ms、t2=画面可见UTC ms；提交秒/可见秒；时间基准偏差、精度、完整标志；原始计时域=DATA_RECEIVED_TO_RESULT_COMMIT | 从响应取t0/t1及关联ID；逐帧回放录屏找该MD/版本首次可见，以UTC时钟及trace换算t2，并登记视频秒/trace区间。Calc计算(t1−t0)/1000及(t2−t0)/1000；两组各30行分别用MAX、MEDIAN、排序第29项取P95，COUNTIF计超限，并列缺失/无结果数。缺时点留空，不能填0。 |

报告从AC11主表取得两组最大值、P50/P95、超限数与完整样本数；t2精度或时钟偏差无法支持限值判断时，页面可见指标判证据不足。

## ⑤ 结果分析

- 新点到50邻井全井网状态刷新≤5 s，单邻井≤1 s，逐事件核对；最终以实际状态可见为界，同时单列后台提交耗时。
- 平均值达标不能抵消单次超限。缺事件、缺时点、显示旧版本或只计算算法耗时均不能判本项通过。

# AC12 等级跃变报警、声音与多井追溯

## ① 测试数据

- 使用已建W090与9边界邻井，默认等级见`test_data/reference/sf_boundaries.csv`；使用W000主井和IO01的独立接入井眼验证多井事件。
- 通过本测试实例阈值副本、正常新测点或复用已有边界井产生蓝→黄→橙→红及恢复事件，不修改现有实验工程，不新增人工告警冒充系统触发。

## ② 测试环境

- Chromium、系统扬声器和含系统音频的录屏：验证弹窗与声音。
- “工程参数管理→实时自动化”、实时大屏、告警记录和再规划页面；Calc用于时差及状态核对。

## ③ 实操方法

1. 在独立验收配置开启自动报警，实钻/预测防碰位置对应等级启用弹窗、声音；偏离再规划按其触发条件配置。点大屏“启用声音报警”及参数“试听”，确认系统音量及浏览器音频许可。
2. 对W090的指定边界邻井保存蓝级结果。逐步改变本次阈值使同一实际SF跨至黄、橙、红，每次保存并产生新的有效评价；从评价提交或等级事件取得t级变，录屏取得首次弹窗t窗与首次发声t声，记录事件ID和配置版本。不能以点击保存时刻代表等级判定完成。
3. 使用IO01已建的两个独立接入井眼，各配置一条读取同一工作SQLite源的连接器，绑定各自井眼；先停用这些井眼原有的其他来源，避免混写。两井都启用自动防碰、相同风险阈值与报警动作，点击批量启用。按IO02源发布下一条共同测点，记录两井是否在同一秒形成风险事件；不是同秒的轮次仍保留，另以同一源下一事件取证。轮流切换当前选井，检查两井均弹窗、发声、入记录。扩至3、5井时复用IO01其他独立井眼，各连接器读同一源；每井分别对账。结束后停用临时连接器、恢复各井原协议配置，不重新导入测点。
4. 点击弹窗“已阅”，在告警记录检查“通知状态”变为确认，刷新后保持；自动化“处理状态”应独立保留。类型分别核对预测轨迹防碰、实钻轨迹防碰、偏离再规划；不把乱序等数据异常放入告警记录。
5. 对已启用自动再规划的触发检查：待处理“去处理”进入再规划；排队/运行中显示等待且不能重复生成；完成后“去查看”进入左侧结果方案，并有处理结果与解决完成时间。场景依据应来自触发事件，记录其ID与条件值。
6. 将风险降级和恢复，检查记录更新规则及是否重复轰炸。保存后恢复本测试配置，停用触发源。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 含系统音频录屏 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/alarm_single.mp4`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/alarm_multi.mp4` | 包含UTC毫秒时钟、等级变化、弹窗全文、井眼、首次报警声及多井切换；单井/多井分别取证 | 先按AC11第2步显示UTC毫秒时钟；在允许录制系统输出音频的录屏工具选择系统音频并先试录试听；执行③节后保存，记录实际格式。只有麦克风或无音轨时登记声音证据不足，不能由“声音已开启”文字判发声。 |
| 事件及自动处理原始响应/截图 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/events.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/processing.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/before_read.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/after_read.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/queued.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC12/completed_result.png` | 事件ID、三类告警、实际条件/阈值、动作、来源、通知状态；处理任务/状态/结果/完成时间独立于已阅 | 告警记录按本次井眼过滤，Network复制全部事件分页，分页文件加_page001起；点已阅前后及刷新后截图（刷新图加_after_refresh）；点处理/查看后取处理响应及排队/结果方案截图。 |
| 告警延迟及多井对账表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC12主表及AC12事件表 | 每事件一行：井眼、来源、类型、前后等级、实际值/门槛、动作、t级变/t窗/t声(UTC ms)、弹窗/声音延迟(s)、通知/处理状态、任务/场景来源事件ID、解决时间；增加视频文件/秒、时钟误差 | t级变从评价提交/事件响应取得；回放视频取t窗及音轨首次发声t声，统一UTC后以(t窗−t级变)/1000和(t声−t级变)/1000计算。按2/3/5井分别核对预期井ID与事件数，主表列最大延迟、>1 s数、漏井数、三类型覆盖与重复提交阻止结果。延迟加上时钟刷新/录屏取帧/跨机时钟误差仍≤1 s才可判达标，误差跨过1 s界限时记证据不足。 |

## ⑤ 结果分析

- 每次防碰等级跃变到弹窗、声音均≤1 s，记录可追溯，所有本次并发井事件无丢失才通过；新数据到等级计算的耗时按AC11另判。
- 实际触发条件与处理措施由系统生成；通知确认不等于工程处理完成。只对当前选井提示、已阅无持久变化、数据异常混入报警或重复提交同井未结束任务均不通过。

# AC13 100口井三维帧率、剖视与视图保存

## ① 测试数据

- 复用W000与W001～W099，总计100口井、每井≥2000点；沿用完整轨迹、风险段、最近连线与图例。
- 本章只改变邻井选择、视角及剖面方位，不再次导入数据。

## ② 测试环境

- i5级CPU、16 GB内存、核显办公电脑；记录CPU完整型号、GPU、系统、浏览器版本及硬件加速状态。其他硬件结果单列，不能冒充指定平台。
- Chromium Performance帧轨、屏幕录制；Calc统计帧耗时。窗口1920×1080、缩放100%，关闭无关标签与其他压测。

## ③ 实操方法

1. W000选择99邻井并完成扫描，3D等待首次渲染结束。记录实际可见井数、点数及显示简化配置；保留交互所需完整业务数据与风险标记。
2. 打开Performance开始记录，依次连续旋转20 s、滚轮往返缩放20 s、平移20 s；每种操作独立保存轨迹，重复3轮。记录掉帧和空白，不把静止时帧率纳入平均。
3. 在Performance帧轨选择各20 s活动区间，导出或抄录逐帧时长，计算`fps=1000/帧耗时ms`，统计均值、P95帧耗时、最长连续卡顿及低于20 fps的持续段；50 ms是20 fps的帧预算。操作系统录屏只辅助确认操作区间，不能用视频文件标称帧率代替渲染帧率。
4. 在“视图设置”将垂直剖面方位依次设0°、45°、90°，核对剖面轨迹；再查空间剖切入口。需求中的空间剖视若没有实现，单独登记缺失，不以投影图替代。
5. 设置一个特定视角、缩放和隐藏W001，点“保存”，退出再打开同一任务并刷新，检查视角、显示和剖面设置是否恢复。若保存只保存任务参数，记录视图保存未实现，不凭按钮名称判通过。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 原始浏览器性能文件 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/rotate_r1_trace.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/zoom_r1_trace.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/pan_r1_trace.json` | 每份包含20 s活动区间的逐帧事件；r1为第1轮，r2/r3同命名，共9份；实际导出.json.gz时保留压缩扩展名 | Performance点开始，连续执行对应动作20 s后停止，点“保存性能分析”下载，逐操作逐轮命名。登记选中活动区间的起止时间，排除静止与加载段。 |
| 逐帧明细及帧率统计 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC13主表、AC13帧表、AC13统计表 | 帧表：操作、轮次、trace路径、帧序号、帧起止(ms)、耗时(ms)、fps=1000/耗时；统计：活动秒、帧数、平均fps=1000×帧数/总帧耗时、P95帧耗时、连续>50 ms区间 | 用Performance加载每份trace，在Frames轨读取各帧duration录入Calc；工具能导出帧事件时使用实际导出值并注明字段。按动作/轮次排序耗时，取第CEILING(0.95×帧数;1)项为P95，连续>50 ms帧累加求卡顿时长。主表记录9组及最差组，不用视频帧率。 |
| 硬件/剖视/保存截图 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/hardware.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/view_saved.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/view_reopened.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/section_0.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/section_45.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC13/section_90.png` | 硬件型号/内存/显卡；保存前后同任务、视角、隐藏井与剖面参数；三方位剖视 | 系统信息页截图；第4～5步操作后截图，在主表逐项写视角/缩放/隐藏/剖面恢复结果。空间剖切入口缺失单列，不补造图片。 |

## ⑤ 结果分析

- 指定硬件100口井旋转、缩放、平移各有效区间帧率≥20 fps；持续低于20 fps或操作失效不通过，平均值不能掩盖连续卡顿。
- 剖视与视图持久保存分别判定；缺入口、刷新丢视角或通过隐藏大部分井才达帧率不能判通过。

# AC14 连续72小时运行与内存增长

## ① 测试数据

- 复用W000与50邻井、`test_data/stream/increment26100.csv`；10 s一个新点，180点预热30 min，余25920点覆盖正式72 h。
- 与接口模块IO02共用同一次连续运行、源账本和资源采样；防碰额外核对全井网结果、报警及导出功能，不另起一轮72 h测试。

## ② 测试环境

- 同一验收实例、浏览器常开防碰/实时大屏、系统供电并关闭自动睡眠；IO02规定的资源监测工具与时钟同步。
- 记录算法、Java、前端及本页面渲染进程身份与RSS；72 h期间不部署、重启或改约束。

## ③ 实操方法

1. 按IO02建立连续源和资源记录，主井使用尚未接入过的下一条MD；开始时记录50邻井版本、三项扫描1 m和所有生效配置。
2. 预热30 min后在同一记录内标记正式t0。每小时查防碰最新任务，确认源端新点、正式版本、50井结果及页面MD持续推进；记录无交点、失败和计时，不只看进程存活。
3. 每6 h在不停止接入的条件下操作3D旋转、2D选点、图例、历史和报表下载各一次。每个24 h边界记录RSS及资源身份，按IO02的同一规则计算滑动24 h和三个整段增长率。
4. 正式满72 h后，导出全部自动任务清单和测试工程当日日报，按源事件、版本、任务完成对账；检查掉线、异常隔离和报警是否造成防碰调度停滞。
5. 停用源并导出证据，按AC01本次ID清单统一物理清理测试记录，恢复验收实例配置。中途重启则本轮中断，重新开始时使用新运行编号，不能拼接时长。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 每小时业务心跳及72 h汇总 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC14主表及AC14小时表 | 每小时一行含h0/h72边界：UTC、源最新MD、正式MD/版本、任务号、50井完成/无交点/失败数、页面MD、交互/导出结果、异常与证据路径；摘要为正式持续小时、心跳缺次、任务缺失/失败、内存增长 | 按③节每小时打开对应页面，填实际值，不能事后默认全部正常；每6 h操作项写成功/错误。h72时按事件/版本与任务列表连接，统计源事件数、有正式版本数、有有效结果数及缺失数。 |
| 自动任务分页及最后日报 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/tasks_page001.json`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/final_daily.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/h00.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC14/h72.png` | JSON为本轮自动任务历史原始记录；Excel为结束当日日报；截图为起终版本/MD/任务状态 | 历史页筛本轮工程与时间，逐页Network复制响应，文件序号递增至末页；结束时用日报导出入口下载；每小时截图按h00～h72命名，6 h导出按report_h06.xlsx等保存。 |
| 共用资源与源日志原件引用 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/resources.csv`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/IO/IO02/SOAK_本次实际日期时间_source.jsonl`；工作簿IO02内存表 | 同一轮RSS(bytes)、PID/出生时刻及源事件/phase；运行号替换为实际TEST_RUN，不能使用不同轮次 | 不再启动72 h运行；直接在AC14证据列引用IO02原路径与行号/时间区间。24 h及滑动增长取IO02内存表已计算值，在AC14列明引用窗口与组件。 |

## ⑤ 结果分析

- 实际连续≥72 h、无崩溃与功能失效、各组件及总RSS每24 h增长≤5%，且50邻井自动计算和交互持续有效才通过。
- 短测外推、进程重启、仅RSS达标但任务停滞、缺资源或功能采样均不能判通过。

# AC15 浏览器软件形态与交付物完整性

## ① 测试数据

- 复用本次W000任务和已导出报表；交付方提供的源码、可执行程序、安装包、用户手册作为审查对象，原件只读。
- 安装验证使用独立空验收实例及同一W000数据子集，不对现有实验库执行初始化。

## ② 测试环境

- Chromium、免费OpenJDK/Node.js/Python运行时、MySQL Community，版本按交付手册；系统文件管理器和命令行核对文件与校验和。
- 不要求执行人员运行源码单元测试来证明交付可用。

## ③ 实操方法

1. 在AC15登记四类交付物的实际文件名、路径、版本、文件大小、提供者和校验和；缺任何一类先记录缺失，不用现有开发目录代替安装包。
2. 在独立验收环境按手册逐步安装，记录依赖版本、配置入口、启动/停止命令和浏览器地址。手册要求的数据库初始化只对该空库执行。
3. 用浏览器登录，按AC01操作导入W000及W002，执行一次三项防碰，打开结果并导出Excel/PDF；记录手册步骤是否能完成、报错位置及安装产物版本。
4. 验证浏览器与业务/计算服务的部署关系，登记实际访问地址和端口、是否需要额外桌面客户端。附件“浏览器系统（C/S）”按实际浏览器访问形态记录，不自行将未交付的桌面客户端写为已具备。
5. 按手册停止并再次启动该独立实例，检查保存的任务和数据可读；结束后销毁本次独立验收实例及空库中的测试记录，不影响原服务。

## ④ 结果展示

| 结果形式 | 结果文件完整路径 | 字段说明/画面内容 | 怎么拿到结果 |
| --- | --- | --- | --- |
| 交付物及安装核对表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/验收记录.xlsx`，AC15主表及AC15交付表 | 类别=源码/可执行/安装包/手册；实际绝对路径、文件名、版本、大小(bytes)、SHA-256、提供者；安装步骤/预期/实际、失败位置、服务地址/端口、重启后可读 | 对提供方实际文件在文件管理器查看属性；终端在本项目目录对单个文件运行shasum -a 256 '实际项目内路径'，将返回值复制表中；目录用提供方包件或文件清单校验，不编造单个目录哈希。按手册逐项登记。 |
| 安装及启动日志TXT | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/install_terminal.txt`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/restart_terminal.txt` | 原始命令、开始/结束时间、退出码、错误及服务启动状态；排除口令和密钥 | 独立验收环境执行手册命令后，终端选择本次完整输出→复制→文本编辑器保存UTF-8 TXT；每条另记退出码。安装含凭据时只保存脱敏副本。重启过程同法保存，不运行开发测试替代安装。 |
| 浏览器业务及原生报表 | `/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/login.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/scan_result.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/after_restart.png`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/installed_status.xlsx`、`/Users/ermoon/study/bupt/项目/realtime-drilling-engineering-system/test_root/test_data/results/AC/AC15/installed_status.pdf` | 登录工程、W000/W002三扫描结果、重启后同一持久任务，以及同任务报表 | 第3～5步截图；在安装实例已完成任务用状态报表Excel/PDF入口下载，主表登记安装包版本、任务ID与3种方法状态。报告给出交付缺项数、手册失败步骤数、业务/重启核对结果。 |

## ⑤ 结果分析

- 四类交付物完整，手册在独立环境可完成安装、启动、登录、导入、扫描、导出与重启读取，才通过交付审查。
- 仅开发机能运行、缺安装包或手册步骤不可复现均不通过；未进行独立安装时记未执行。
