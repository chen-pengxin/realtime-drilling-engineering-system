# realtime-drilling-engineering-system 文件删除验收

日期：2026-12-11。

## 需求与实现

1. 移除本次误留的上传文件：以系统内导入副本的 SHA256、上传批次与文件 ID 共同核对，物理删除 133 份原件，以及对应 data_file、解析缓存、用途记录。A 85 份、B 28 份、C 20 份。另两份后来上传的文件 2110、2111 保留，准备手动导入的 600 份副本保留。
2. 文件管理支持删除：操作列固定在右侧，直接显示删除按钮，工具栏增加删除所选文件；检查全部所选文件的业务引用后统一确认，部分失败时反馈已删除数量并刷新列表。删除继续受文件权限和工程范围权限限制。
3. 未确认上传：本批新建文件在移除、取消或关闭上传窗口时清理原件与数据库记录；已确认、复用文件不随取消删除。清理失败保留窗口及重试入口，已完成的清理可安全重试。历史轨迹和工程数据引用也阻止暂存清理。

上传解析阶段原先会持久化文件和解析缓存，点击确认才建立井及轨迹，因此会有文件却没有井。本次修复正常取消路径的清理行为。已确认文件的现有归档删除语义保持不变。

## 验证结果

- 清理后：指定 133 个文件的数据库记录、解析缓存、用途记录、物理原件均为 0，见 [清理核验](file-delete-cleanup-20261211.json)。
- 清理前后逐字段摘要一致：169 口井、170 个井眼、318 个轨迹版本、1,102,986 个测点，以及 399 条非本批文件记录。包含 F/G 与现有实验井；未为测试修改其业务数据。
- 后端 41 项测试通过：StagedSourceCleanupTest、EngineeringUsageGuardTest、EngineeringLibraryFilesTest、SourceAutoWellboreImportTest、SourceConstructionStatusImportTest、SourceConfirmationTransactionTest、SourceReviewSummaryTest、SourceInspectionConnectionRetryTest、FileMetadataTest、FilePurposesTest。覆盖原件清理、共享原件、引用保护、创建人限制、路径检查、事务回滚回调、存储失败、重复取消和原有导入逻辑。
- 前端 engineering_catalog.test.mjs、source_import.test.mjs 共 22 项通过。
- Java 打包、Vue 生产构建通过；运行服务加载新 Java 包后健康检查返回 200。
- 可见浏览器使用真实 CatalogPage、SourceUploadDialog 与隔离内存接口验证：单个删除、取消删除、批量删除、部分失败反馈、引用阻止、只读账号不显示删除但保留导出、上传待确认、移除清理、取消清理、失败重试、窗口关闭清理、确认成功保留原件、复用文件取消不删除。接口请求全部由隔离适配器处理，未连接业务数据库；验证结束已关闭页面，内存数据随之销毁。复现入口为 ruoyi-vue3/tests/fixtures/file_cleanup.html。

上述已验证范围未发现功能退化。本次未验证 MinIO 实际服务的端到端删除；远程删除失败与回滚恢复使用存储替身测试。登录会话已过期，未在真实业务页面执行新增上传或删除。强制退出浏览器、刷新标签页等异常中断不属于正常取消清理路径，残留文件可通过文件管理删除。

## 修改范围

文件管理前端及上传窗口、文件删除 API、暂存原件清理服务与上传返回标记、隔离回归用例、精确清理脚本和本验收记录。未改算法、轨迹计算、防碰、再规划实现。
