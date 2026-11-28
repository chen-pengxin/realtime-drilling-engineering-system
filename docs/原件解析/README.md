# 本批原件解析说明索引

这些文件分别对应用户提供的 15 份原件。所有 Markdown 文件使用 UTF-8 编码，解析结果来自当前 `realtime-drilling-engineering-system` 解析器。

- [01_F-2_标准测斜报告_rev2_PLAN.md](01_F-2_标准测斜报告_rev2_PLAN.md)：`Standard Survey Report_Volve F_F-2_F-2_F-2 rev#2 STGAL 151015_PLAN.pdf`
- [02_F-2_注入井最大方案_PROTOTYPE.md](02_F-2_注入井最大方案_PROTOTYPE.md)：`Volve F_F-2_F-2_F-2 Injector Max,MZ DRAFT FOR COST,211108_PROTOTYPE`
- [03_F-2_注入井最可能方案_PROTOTYPE.md](03_F-2_注入井最可能方案_PROTOTYPE.md)：`Volve F_F-2_F-2_F-2 Injector Most DRAFT FOR COST ,MZ,211108_PROTOTYPE`
- [04_F-2_生产井最大方案_PROTOTYPE.md](04_F-2_生产井最大方案_PROTOTYPE.md)：`Volve F_F-2_F-2_F-2 Producer Max DRAFT FOR COST,MZ,211108_PROTOTYPE`
- [05_F-2_生产井最可能方案_PROTOTYPE.md](05_F-2_生产井最可能方案_PROTOTYPE.md)：`Volve F_F-2_F-2_F-2 Producer Most DRAFT FOR COST,MZ,211108_PROTOTYPE`
- [06_F-2_Rev00方案_PROTOTYPE.md](06_F-2_Rev00方案_PROTOTYPE.md)：`Volve F_F-2_F-2_F-2 Rev #00 LS150806_PROTOTYPE`
- [07_F-2_rev1方案_PROTOTYPE.md](07_F-2_rev1方案_PROTOTYPE.md)：`Volve F_F-2_F-2_F-2 rev#1 STGAL 141015_PROTOTYPE`
- [08_F-2_rev2方案_PLAN.md](08_F-2_rev2方案_PLAN.md)：`Volve F_F-2_F-2_F-2 rev#2 STGAL 151015_PLAN`
- [09_F-2_注入方案170907_PROTOTYPE.md](09_F-2_注入方案170907_PROTOTYPE.md)：`Volve F_F-2_F-2_F2 Injector 170907_PROTOTYPE`
- [10_F-2_井级汇总报告.md](10_F-2_井级汇总报告.md)：`Well Summary F-2.pdf`
- [11_F-11B_标准测斜报告_rev0_PLAN.md](11_F-11B_标准测斜报告_rev0_PLAN.md)：`Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN.pdf`
- [12_F-11B_标准测斜报告_ACTUAL.md](12_F-11B_标准测斜报告_ACTUAL.md)：`Standard Survey Report_Volve F_F-11_159-F-11 B_159-F-11 B_ACTUAL.pdf`
- [13_F-11B_rev0方案_PLAN.md](13_F-11B_rev0方案_PLAN.md)：`Volve F_F-11_159-F-11 B_159-F-11 B IOR DG3 rev0_PLAN`
- [14_F-11B_ACTUAL文本.md](14_F-11B_ACTUAL文本.md)：`Volve F_F-11_159-F-11 B_159-F-11 B_ACTUAL`
- [15_F-1多井EOW报告.md](15_F-1多井EOW报告.md)：`MUD_LOG_REPORT_15-9-F-1_15-9-F-1 A_15-9-F-1 B.pdf`

## 统一版本管理规则

- 设计与实钻按轨迹类别分开登记。`_PROTOTYPE` 为设计草稿，`_PLAN` 为设计方案，`_ACTUAL` 为实钻版本。
- 版本唯一性同时参考工程层级、文件用途、业务版次和 SHA-256；文件名不同但内容相同不重复入库。
- 解析成功不等于正式发布。人工确认层级和数据后，文件版次、轨迹版本与当前指针在同一事务中提交。
- 井级汇总资料和多井资料不自动绑定单个井眼。多井资料必须逐文件人工确认。
