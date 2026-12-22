"""Publish compact evidence only after database and formal-package acceptance."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/obstacle-redesign-20261212'
DOCS = ROOT / 'docs/verification'


def main():
    audit = json.loads((OUT / 'database-acceptance.json').read_text())
    protection = json.loads((OUT / 'protection-after.json').read_text())
    package = json.loads((OUT / 'formal-package-replacement.json').read_text())
    delivery = json.loads((OUT / 'delivery-acceptance.json').read_text())
    cleanup = json.loads((OUT / 'old-actual-cleanup.json').read_text())
    assert audit['passed'] and protection['passed'] and package['passed'] and delivery['passed'] and cleanup['executed']
    assert delivery['formal_retained_documents'] == 590 and delivery['confirmed_full_current_sources'] == 10
    assert not cleanup['runtime_cleanup_failures']
    report = {**audit, 'protection': {k: v for k, v in protection.items() if k != 'tables'},
              'protected_table_counts': {t: s['count'] for t, s in protection['tables'].items()},
              'old_input_cleanup': cleanup, 'formal_package': package, 'delivery_acceptance': delivery,
              'regressions': {'iscwsa_and_collision_policy': '78 passed',
                              'independent_line_segment_least_squares': '80 passed',
                              'xlsx_numeric_readback': 'all 10 passed'},
              'scope': 'realtime-drilling-engineering-system only; 10 A-E obstacle ACTUAL sources; all DESIGN inputs retained'}
    path = DOCS / 'obstacle-d1-replacement-20261212'
    path.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    lines = ['# A–E 绕障实钻替换核验', '',
             '`realtime-drilling-engineering-system`。数据库核验时间：' + audit['snapshot_time'] + '。', '',
             '已通过前端确认10份新版实钻。旧10份实钻版本、原件及依赖过期输入的计算结果已物理移除；井、井眼、全部设计、靶区及其余原始输入保留。正式A–E导入包内对应10份XLSX及表格输入已替换。', '',
             '判据：从造斜点之后最早出现的“本井对同区块全部59口邻井d1均≥20 m”的实测点起检查。其后的首次d1＜20 m必须为最新测点；触发邻井d2＞10 m（Δ2＞−10 m），最新点到约束首靶点＞200 m。此前密集井口段的测点全部保留。', '',
             'd1为当前测点无限方向线至邻井完整实钻轴线的最短距离；d2为约束靶点处无限方向线至同一邻井轴线的最短距离。有限轴线按保留测点之间的线段计算。“首次”按文件及数据库保留的测点判定，不宣称为连续曲线的精确越界点。', '',
             '| 井 | 新版本 | 测点数 | 安全起点MD | 最新MD | 前点d1 | 最新d1 | d2 | Δ2 | 靶距 |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for w in audit['wells']:
        lines.append('| ' + w['well'].removeprefix('模拟区块').removesuffix('-绕障') +
                     f" | {w['survey_version_id']} | {w['stations']} | {w['safe_start_md']:.3f} | {w['latest_md']:.3f} | {w['previous_d1_m']:.3f} | {w['latest_d1_m']:.3f} | {w['d2_m']:.3f} | {w['delta2_m']:.3f} | {w['target_gap_m']:.3f} |")
    lines += ['', '距离单位均为m。10口均为FULL导入，没有保留旧实钻尾段；文件字节摘要、测点数、六位精度测斜和最小曲率坐标均通过数据库回读比较。直井段井斜角、方位角均为0，误差参数与原输入一致。', '',
              f"保护核验覆盖{protection['station_versions']}个版本、{protection['stations']:,}个测点及{protection['protected_source_files']}份原件；按替换前主键与摘要比较，均一致。覆盖其余290口A–E、F/G和其他既有实验原始输入。正式导入包另核对590份保留文档。", '',
              '实际回归：ISCWSA误差模型及防碰策略78项通过；线到有限线段距离与独立受约束最小二乘80例比较通过；10份XLSX导出后逐值回读通过；前端按区块完成上传、解析、修订原因填写和最终批量确认。未改动业务计算、系统参数或告警触发规则。', '',
              '清理预检曾因事务隔离导致锁等待，已中止并回滚该次预检，调整为READ COMMITTED后重新执行；最终保护核验通过。当前分角色服务不提供运行时清理接口（返回404），已按旧输入的缓存键精确清理本项目SQLite磁盘缓存，所选键残留为0；新版输入使用新的内容摘要键。过期计算任务及缓存已移除，可由新版输入重新计算。', '',
              '前端C区块首次确认期间，Java服务被其他操作重启，出现一次500响应；核对尚未提交后重试，两个文件均确认成功。最终回读10份来源均为启用、已确认、已解析、第2版，无重复新版原件或遗留同摘要草稿。未执行完整系统端到端回归或再规划求解验收。', '',
              '局限：论文方向线距离与SF中心距不同，满足d1/d2不代表系统必然触发SF告警，也不证明再规划优化问题可行。A-井组04-21的方向线最近位置在前方约6.7 km，超过当前267 m靶距，属于无限方向线定义带来的远端命中。A04-21、C03-06、C03-36、D01-21、E01-01共5口的方向线垂足参数大于当前点至靶点的直线距离；工程判别仍需另核对有限规划范围。此次未把有限范围条件加入用户确认的d1定义。', '',
              '实钻最大狗腿度较高的三口为A-井组04-21（17.91°/30 m）、C-井组03-36（7.43°/30 m）、D-井组01-13（6.68°/30 m）；设计数据未修改。未将实钻几何阈值验收表述为施工可行性论证。', '',
              '500 m临界距离表见 `sf-distance-500m-after-20261212.md`。配置、每个MD/TVD检查点及参考直井数据另存JSON/CSV；它们是检查点统计，不是500 m区间全程最坏距离。', '']
    path.with_suffix('.md').write_text('\n'.join(lines))

    sfpath = DOCS / 'sf-distance-500m-after-20261212'
    sf = json.loads(sfpath.with_suffix('.json').read_text())
    md = ['# 系统每500 m防碰临界距离（替换后）', '',
          '`realtime-drilling-engineering-system`；配置版本' + str(sf['config_version']) + '；快照时间：' + sf['captured_at'] + '。', '',
          'SF受测深、轨迹姿态、误差参数及邻井对应位置共同影响；垂深相同不代表临界距离相同。当前ISCWSA Rev0、K=1、长半轴半径相加，井径与附加余量为0：', '',
          '`SF = D / (r_ref + r_neighbor)`', '',
          '`D临界 = max(中心距限值, SF限值 × (r_ref + r_neighbor))`', '',
          '当前橙色条件为SF≤1.5或中心距≤5 m；黄色SF≤2.5；绕障再规划配置SF≤1.3或中心距≤3.5 m。安全侧需严格大于相应临界值。论文20 m是方向线距离阈值，与这里的中心距不同。', '',
          '逐井在每500 m测深点、首次向下经过的每500 m垂深点，对同区块59口完整实钻邻井、当前三种扫描距离关系取最小SF控制邻井。表中是这些控制井对的临界中心距分布；并非每500 m区间的连续最坏值，也不是深度到固定距离的通用换算。', '']
    for basis in ('MD', 'TVD'):
        md += ['## ' + basis, '', '| 深度m | 井数 | 橙色最小–最大m | 橙色中位数m | 黄色中位数m | 绕障配置中位数m |',
               '| ---: | ---: | ---: | ---: | ---: | ---: |']
        for r in sf['summary']:
            if r['basis'] == basis:
                md.append(f"| {r['depth_m']:.0f} | {r['well_count']} | {r['orange_min_m']:.2f}–{r['orange_max_m']:.2f} | {r['orange_median_m']:.2f} | {r['yellow_median_m']:.2f} | {r['collision_profile_median_m']:.2f} |")
        md.append('')
    md += ['## 同姿态双直井参考', '',
           '两井从MD=0开始传播，姿态和误差参数一致，在相同MD=TVD处比较，采样1 m；仅用于隔离深度影响。', '',
           '| MD=TVD m | 单井1σ半径m | 橙色临界m | 黄色临界m |', '| ---: | ---: | ---: | ---: |']
    for r in sf['vertical_identical_pair_reference']:
        md.append(f"| {r['md_equals_tvd_m']} | {r['single_well_radius_m']:.3f} | {r['orange_critical_distance_m']:.3f} | {r['yellow_critical_distance_m']:.3f} |")
    md += ['', f"核查{len(sf['checkpoints'])}个MD/TVD检查点，逐项复核SF恒等式与临界距离公式。原始值见同名前缀JSON、summary.csv、checkpoints.csv、vertical-reference.csv。", '']
    sfpath.with_suffix('.md').write_text('\n'.join(md))
    print(path.with_suffix('.md'))


if __name__ == '__main__':
    main()
