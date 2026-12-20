#!/usr/bin/env python3
"""导向模式与滑动/复合钻进比例规划命令行一键运行脚本（仅依赖 NumPy）。

用法示例：
1. 默认规划前方 1 个立根（3 根单根 = 27 m）：
    python -m app.tasks.next_control.run_demo

2. 指定长井段逐立根滚动规划（例如 81 m = 3 个立根 = 9 根单根）或自定义 CSV：
    python -m app.tasks.next_control.run_demo --csv sample_data/sample_design_survey.csv --start-md 1648.7 --length 81 --dls 6.0 --max-slide 18
"""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

from .steering_backend import (
    SteeringMpcConfig,
    compute_minimum_curvature,
    interpolate_minimum_curvature,
    predict_steering_mode,
    slide_sheet_to_csv,
)


def load_survey_csv(csv_path: Path, origin: tuple[float, float, float]):
    rows = []
    with csv_path.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for r in reader:
            item = {
                "md": float(r["md"]),
                "inclination": float(r.get("inclination") or r.get("inc")),
                "azimuth": float(r.get("azimuth") or r.get("azi")),
            }
            coords = [r.get(k) for k in ("north", "east", "tvd")]
            if any(coords) and not all(coords):
                raise ValueError(f"CSV 第 {reader.line_num} 行坐标不完整")
            if all(coords):
                item["north"] = float(r["north"])
                item["east"] = float(r["east"])
                item["tvd"] = float(r["tvd"])
            rows.append(item)
    if len(rows) < 2:
        raise ValueError("CSV 至少需要两个测点")
    if any("north" in r for r in rows) and not all("north" in r for r in rows):
        raise ValueError("CSV 每行必须统一提供坐标或统一省略坐标")
    if all("north" in r for r in rows):
        return rows
    stations = compute_minimum_curvature(rows, origin)
    return [s.to_dict() for s in stations]


def build_start_station_on_design(design_rows: list[dict], start_md: float) -> dict:
    mds = [r["md"] for r in design_rows]
    incs = [r["inclination"] for r in design_rows]
    azis = [r["azimuth"] for r in design_rows]
    pos = [[r["north"], r["east"], r["tvd"]] for r in design_rows]
    q_pos, q_inc, q_azi = interpolate_minimum_curvature(mds, incs, azis, pos, [start_md])
    return {
        "md": float(start_md),
        "inclination": round(float(q_inc[0]), 4),
        "azimuth": round(float(q_azi[0]), 4),
        "north": round(float(q_pos[0, 0]), 4),
        "east": round(float(q_pos[0, 1]), 4),
        "tvd": round(float(q_pos[0, 2]), 4),
    }


def single_instructions_to_csv(rows):
    f = io.StringIO()
    f.write(chr(0xfeff))
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow([
        "立根", "单根", "起始MD/m", "结束MD/m", "钻井方式", "单根长/m", "滑动进尺/m",
        "复合进尺/m", "滑动比例", "复合比例", "工具面方位/°", "末端井斜/°", "末端方位/°", "末端三维偏差/m",
    ])
    for row in rows:
        writer.writerow([
            row["stand_index"], row["single_label"], row["start_md"], row["end_md"],
            row["drilling_mode"], row["length_m"], row["slide_length_m"], row["composite_length_m"],
            row["sliding_ratio"], 1.0 - row["sliding_ratio"],
            "" if row.get("toolface_deg") is None else f"{row['toolface_deg']:.1f}",
            f"{row['end_inclination']:.2f}",
            f"{row['end_azimuth']:.2f}",
            f"{row['end_deviation_3d_m']:.4f}",
        ])

    return f.getvalue()


def main():
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="定向钻井单根/立根导向模式与滑动/复合钻进比例规划程序")
    parser.add_argument("--csv", type=Path, default=base_dir / "sample_data/sample_design_survey.csv", help="参考轨道测斜 CSV 文件路径")
    parser.add_argument("--start-md", type=float, default=1648.7, help="起算井深 MD (m)")
    parser.add_argument("--length", type=float, default=0.0, help="规划进尺 (m)；默认 0 表示仅规划前方 1 个立根，>0 表示长井段逐立根滚动规划")
    parser.add_argument("--single-length", type=float, default=9.0, help="单根钻杆长度 (m)")
    parser.add_argument("--singles-per-stand", type=int, default=3, help="每立根包含单根数")
    parser.add_argument("--dls", type=float, default=6.0, help="螺杆滑动最大造斜率 (°/30m)")
    parser.add_argument("--rotary-dls", type=float, default=0.0, help="复合钻进漂移造斜率 (°/30m)")
    parser.add_argument("--rotary-tf", type=float, default=0.0, help="复合漂移方向 (°)")
    parser.add_argument("--max-slide", type=float, default=27.0, help="单次最大连续滑动进尺上限 (m)")
    parser.add_argument("--weight-inc", type=float, default=5.0, help="姿态与切向跟踪权重")
    parser.add_argument("--weight-slide", type=float, default=0.2, help="滑动钻进抑制权重")
    parser.add_argument("--out-dir", type=Path, default=base_dir / "demo_outputs", help="CSV 与 JSON 结果输出目录")
    parser.add_argument("--origin", nargs=3, type=float, metavar=("N", "E", "TVD"),
                        default=(120.0, 240.0, 1450.0), help="无坐标 CSV 的首测点坐标（m）")
    args = parser.parse_args()
    if not 0 <= args.length <= 10000:
        parser.error("--length 须在 0 到 10000 m 之间，0 表示一个立根")

    origin = tuple(args.origin)
    design_rows = load_survey_csv(args.csv, origin)
    start_station = build_start_station_on_design(design_rows, args.start_md)

    cfg = SteeringMpcConfig(
        forecast_length_m=(args.length or None),
        max_dogleg_deg_per_30m=args.dls,
        rotary_dogleg_deg_per_30m=args.rotary_dls,
        rotary_toolface_deg=args.rotary_tf,
        single_length_m=args.single_length,
        singles_per_stand=args.singles_per_stand,
        max_continuous_slide_m=args.max_slide,
        weight_inclination=args.weight_inc,
        weight_sliding=args.weight_slide,
    )

    result = predict_steering_mode(
        current_station=start_station,
        design_stations_raw=design_rows,
        config=cfg,
        design_origin=origin,
    )
    s = result["summary"]

    print("=" * 92)
    print(f"深度域导向模式与滑动/复合比例规划结果 | {result.get('table_subtitle', '')}")
    print("=" * 92)
    cap = s['max_continuous_slide_limit_m']
    cap_label = f"{cap:g} m" if cap else "不限"
    print(
        f"总规划进尺 : {s['total_length_m']:.2f} m（共 {s['total_singles']} 根单根 / {s['stand_count']} 个立根）\n"
        f"滑动钻进   : {s['slide_length_m']:.2f} m（{s['slide_singles']} 根单根，滑动比例 {s['sliding_ratio']*100:.2f}%）\n"
        f"复合钻进   : {s['composite_length_m']:.2f} m（{s['composite_singles']} 根单根，复合比例 {s['composite_ratio']*100:.2f}%）\n"
        f"约束与偏差 : 最长连续滑动 {s['max_single_slide_m']:.2f} m（上限 {cap_label}） | "
        f"滑动折算狗腿度 {s['effective_dogleg_deg_per_30m']:.2f} °/30m | "
        f"最大三维偏差 {s['max_deviation_3d_m']:.4f} m | 末端三维偏差 {s['final_deviation_3d_m']:.4f} m"
    )

    print("\n【1】逐单根导向模式与工具面指令明细表：")
    print(f"{'单根':<8} {'井段(m)':<14} {'钻井方式':<8} {'单根长(m)':>9} {'工具面(°)':>12} {'末端井斜(°)':>11} {'末端方位(°)':>11} {'末端偏差(m)':>11}")
    print("-" * 92)
    for row in result["single_instructions"]:
        tf = f"{row['toolface_deg']:.1f}" if row.get("toolface_deg") is not None else "—(复合)"
        print(
            f"{row['single_label']:<8} {row['interval_label']:<14} {row['drilling_mode']:<8} "
            f"{row['length_m']:>9.2f} {tf:>12} {row['end_inclination']:>11.2f} "
            f"{row['end_azimuth']:>11.2f} {row['end_deviation_3d_m']:>11.4f}"
        )

    print("\n【2】连续同模式合并表：")
    print(f"{'序号':<6} {'井段(m)':<14} {'钻井方式':<8} {'单根数':>8} {'段长(m)':>10} {'平均工具面(°)':>14}")
    print("-" * 68)
    for row in result["slide_sheet"]:
        tf = f"{row['mean_toolface_deg']:.1f}" if row.get("mean_toolface_deg") is not None else "—(复合)"
        print(
            f"{row['sequence']:<6} {row['interval_label']:<14} {row['drilling_mode']:<8} "
            f"{row['single_count']:>8} {row['length_m']:>10.2f} {tf:>14}"
        )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "steering_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (args.out_dir / "merged_slide_sheet.csv").write_text(
        slide_sheet_to_csv(result["slide_sheet"], include_details=True), encoding="utf-8"
    )

    (args.out_dir / 'single_pipe_instructions.csv').write_text(
        single_instructions_to_csv(result['single_instructions']), encoding='utf-8'
    )

    print(f"\n结果文件已导出至目录: {args.out_dir}")


if __name__ == "__main__":
    main()
