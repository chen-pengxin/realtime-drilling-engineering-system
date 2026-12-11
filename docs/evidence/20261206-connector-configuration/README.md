# 连接器配置验证记录

项目：`realtime-drilling-engineering-system`。日期：2026-12-06。

配置依据与字段说明：[连接器配置依据与接入方式说明](../../2026-12-06-连接器配置依据与接入方式说明.md)。

## 检查结果

| 检查 | 证据 | 结果 |
| --- | --- | --- |
| 接入配置及收发适配器回归 | [python-tests.txt](python-tests.txt) | 49 项通过，4 条既有生命周期弃用提示 |
| Java 参数与方位基准校验 | [ConnectorReferenceTest.txt](ConnectorReferenceTest.txt) | 7 项通过 |
| Java 凭据存储回归 | [ConnectorCredentialVaultTest.txt](ConnectorCredentialVaultTest.txt) | 2 项通过 |
| Vue 生产构建 | [frontend-build.txt](frontend-build.txt) | 通过 |
| 可见页面配置与交互 | [browser-results.json](browser-results.json) | 11 项检查通过，页面脚本错误 0 条 |
| 运行 JAR、服务健康、临时数据清理 | [verification.json](verification.json) | 构建与运行 JAR 哈希一致，两服务 HTTP 200；8 个隔离测试文件已删除 |
| 网页依据 | [reference-sources.json](reference-sources.json) | 4 个官方网页读取 HTTP 200，保留引用片段 |

浏览器检查仅在“新增连接器”弹窗中切换类型、查看字段、验证时间字段与断线补拉关系，完成后取消关闭。保存业务记录数为 0。

本轮未使用专用 SQL Server 实例，未执行 SQL Server 服务连接与落库联调；当前 ETP 仍为 Store 对象轮询，未实现发布订阅。

## 页面截图

| 页面 | 截图 |
| --- | --- |
| TCP 持续收流 | [tcp.png](tcp.png) |
| 串口持续收流 | [serial.png](serial.png) |
| SQL Server 数据库增量轮询 | [sql-server.png](sql-server.png) |
| SQLite 本机数据库增量轮询 | [sqlite.png](sqlite.png) |
| WITSML 1.4.1.1 HTTP/XML 轮询 | [witsml-http.png](witsml-http.png) |
| WITSML 1.4.1.1 SOAP Store 轮询 | [witsml-soap.png](witsml-soap.png) |
| WITSML 2.0 HTTP/XML 轮询 | [witsml2-http.png](witsml2-http.png) |
| WITSML 2.0 ETP Store 轮询 | [witsml-etp-store.png](witsml-etp-store.png) |
| 通用读取参数说明 | [etp-read-parameters.png](etp-read-parameters.png) |
