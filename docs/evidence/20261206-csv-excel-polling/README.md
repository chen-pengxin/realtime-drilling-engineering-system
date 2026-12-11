# CSV／Excel 文件轮询验证

项目：`realtime-drilling-engineering-system`。日期：2026-12-06。

支持服务器授权目录和 HTTP(S) 文件列表；现有工程项目管理中的离线文件导入保留。

## 自动化检查

Python 检查覆盖：CSV 追加、断点分页、进程游标序列化、未变化文件跳过解析、Excel 文件重写追加、坏文件恢复、历史修订阻断、滚动快照、新文件发现、文件匹配、删除源文件后的游标清理、轮询公平性、目录授权、符号链接、编码和单位、HTTP 认证与 ETag、分页未完成时禁止 304 跳过、并发 HTTP 读取、指定 Excel 工作表、非法行保留到接入隔离、内存边界、内部读取接口，以及原有上传文件读取和离线文档回归。

Java 检查覆盖：文件来源与地址校验、历史离线配置与持续来源区分，以及既有方位基准和凭据回归。

| 验证 | 结果 | 证据 |
| --- | --- | --- |
| Python 回归 | 85 项通过 | [python-tests.txt](python-tests.txt) |
| Java 回归 | 11 项通过：配置 9 项、凭据 2 项 | [ConnectorReferenceTest.txt](ConnectorReferenceTest.txt)、[ConnectorCredentialVaultTest.txt](ConnectorCredentialVaultTest.txt) |
| 前端构建 | 生产构建通过 | [frontend-build.txt](frontend-build.txt) |
| 可见浏览器 | 5 项通过，页面脚本错误 0 条 | [browser-results.json](browser-results.json) |
| 运行算法服务 | CSV／Excel × 目录／HTTP，共 12 次调用通过；另验证 3 次格式等价与真实修订的处理 | [live-service-results.json](live-service-results.json) |
| 服务版本与临时数据清理 | 运行 JAR 与构建哈希一致、健康检查通过、临时文件已删除 | [verification.json](verification.json) |

页面截图：[CSV 目录](csv-directory.png)、[CSV HTTP](csv-http.png)、[Excel HTTP](excel-http.png)、[原有离线导入](offline-import-unchanged.png)。

结果与截图在本目录保存。浏览器检查仅操作新增配置和原有文件导入弹窗，未向业务数据库保存测试记录。真实运行的算法服务使用项目内独立临时文件验证读取与续读，未调用实钻入库接口；测试源文件在验证完成后物理删除。

本次没有执行真实井眼从连接器保存到轨迹版本落库的完整业务验收，避免修改现有实验井数据。持续接入仍要求井眼已有实钻基线，并遵守原有实钻质量与版本规则。
