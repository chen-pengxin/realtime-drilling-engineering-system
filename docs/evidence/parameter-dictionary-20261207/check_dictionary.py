"""Read-only consistency checks for the engineering variable dictionary.

Run from any directory with Python's standard library. This checks documented
declarations and source aliases; it does not execute parsers or query MySQL.
"""
from __future__ import annotations

import ast
import csv
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCUMENT = ROOT / "docs/钻井工程变量与解析字段完整字典.md"
EVIDENCE = ROOT / "docs/evidence/parameter-dictionary-20261207"
EXCLUDED_TABLES = (
    "sys_", "gen_", "drilling_account_", "drilling_role_", "drilling_revoked_",
    "drilling_menu_", "drilling_field_member", "drilling_field_organization",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def tsv(name: str) -> list[dict[str, str]]:
    with (EVIDENCE / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def check() -> list[str]:
    text = DOCUMENT.read_text(encoding="utf-8")
    require("\ufffd" not in text, "文档含有Unicode替换字符")
    blocks, current = [], []
    for line in text.splitlines():
        if line.startswith("| "):
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    require(len(blocks) == 1, f"应当只有一张参数总表，实际{len(blocks)}张")
    rows = [[cell.strip() for cell in line.strip("|").split("|")]
            for line in blocks[0]]
    require(all(len(row) == 10 for row in rows), "总表应当为10列")
    require(rows[0][2:4] == ["唯一中文名称", "唯一英文标识"], "唯一名称表头不符")
    records = rows[2:]
    keys, names, by_key = [], [], {}
    link_count = 0
    contents: dict[Path, list[str]] = {}
    for ordinal, row in enumerate(records, 1):
        require(row[0] == str(ordinal), f"序号不连续：{row[0]}")
        require(all(row), f"第{ordinal}行存在空列")
        name, english = row[2:4]
        require("/" not in name and "／" not in name and "；" not in name,
                f"一个参数列出多个中文名称：{name}")
        require(re.fullmatch(r"`[A-Za-z][A-Za-z_0-9.\[\]]*`", english) is not None,
                f"英文标识不是单个字段或对象路径：{english}")
        key = english[1:-1]
        names.append(name)
        keys.append(key)
        by_key[key] = row
        links = re.findall(r"\[[^\]]+\]\((/[^)]+):(\d+)\)", row[9])
        require(bool(links), f"缺少实现来源：{key}")
        cited_sources = []
        for location, number in links:
            path = Path(location)
            require(path.is_relative_to(ROOT), f"来源超出工作项目：{path}")
            require(path.is_file(), f"来源不存在：{path}")
            if path not in contents:
                contents[path] = path.read_text(encoding="utf-8").splitlines()
            require(1 <= int(number) <= len(contents[path]), f"来源行号无效：{key}")
            cited_sources.append("\n".join(contents[path]))
            link_count += 1
        leaf = key.rsplit(".", 1)[-1].removesuffix("[]")
        actual_paths = re.findall(r"`([^`]+)`", row[9])
        tokens = [leaf] + [path.rsplit(".", 1)[-1] for path in actual_paths
                           if not path.startswith("解析预览列：")]
        require(any(re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", source)
                    for token in tokens for source in cited_sources),
                f"标识及其实际映射均未见于所引来源：{key}")
    require(len(set(keys)) == len(keys), "英文标识重复")
    require(len(set(names)) == len(names), "中文名称重复")
    declared_count = re.search(r"总表共 \*\*(\d+) 行参数\*\*", text)
    require(declared_count is not None and int(declared_count[1]) == len(records),
            "正文的总行数与表格不一致")

    coverage = tsv("coverage.tsv")
    seen = set()
    for item in coverage:
        source = (item["source_kind"], item["source_field"])
        require(source not in seen, f"覆盖清单重复：{source}")
        seen.add(source)
        key = item["dictionary_key"]
        require(key in by_key, f"覆盖清单指向不存在的参数：{key}")
        documented_path = item["source_field"]
        if item["source_kind"] == "engineering_table":
            group, raw = documented_path.split(".", 1)
            documented_path = f"engineering_tables.{group}[].{raw}"
        require("`" + documented_path + "`" in by_key[key][9],
                f"覆盖清单未体现在参数行：{source}")

    schema_file = ROOT / "algorithm-server/app/schemas.py"
    schema = ast.parse(schema_file.read_text(encoding="utf-8"))
    declarations = {
        f"{cls.name}.{field.target.id}"
        for cls in schema.body if isinstance(cls, ast.ClassDef)
        for field in cls.body if isinstance(field, ast.AnnAssign)
        and isinstance(field.target, ast.Name) and field.target.id != "model_config"
    }
    require(declarations == {field for kind, field in seen if kind == "algorithm"},
            "算法直接声明字段与覆盖清单不一致")
    # Read the shared schema as data without importing application modules.
    import json
    equipment = json.loads((ROOT / "ruoyi-vue3/src/views/drilling/basic/survey/engineeringTableSchema.json")
                           .read_text(encoding="utf-8"))
    columns = {f"{group}.{col['key']}"
               for group, items in equipment["columns"].items()
               for top in items for col in top.get("children", [top])}
    require(columns == {field for kind, field in seen if kind == "engineering_table"},
            "共用工程表列与覆盖清单不一致")

    database = tsv("schema-columns.tsv")
    database_columns = {row["table"] + "." + row["column"] for row in database}
    require(len(database_columns) == len(database), "数据库结构清单列重复")
    engineering_columns = {row["table"] + "." + row["column"] for row in database
                           if not row["table"].startswith(EXCLUDED_TABLES)}
    require(engineering_columns == {field for kind, field in seen if kind == "database"},
            "钻井业务数据库列与覆盖清单不一致")

    alias_count = 0
    alias_sources = (
        ("business_fields.py", "FIELDS"), ("business_fields.py", "ENTITY_FIELDS"),
        ("source_documents.py", "ALIASES"), ("survey_io.py", "FIELD_ALIASES"),
    )
    for filename, variable in alias_sources:
        path = ROOT / "algorithm-server/app/adapters" / filename
        tree = ast.parse(path.read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if isinstance(node, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == variable
                         for target in node.targets)]
        require(len(nodes) == 1, f"别名声明缺失或重复：{filename}:{variable}")
        for raw, aliases in ast.literal_eval(nodes[0].value).items():
            key = "target_points.status" if raw == "status" else raw
            require(key in by_key, f"缺少解析字段：{filename}:{raw}")
            present = set(by_key[key][7].split("；"))
            for alias in aliases:
                require(alias in present, f"未记载真实解析名称：{filename}:{raw}:{alias}")
                alias_count += 1
    for key, name, unit in (
        ("md", "测深", "m"), ("inclination", "井斜角", "°"),
        ("azimuth", "方位角", "°"), ("tvd", "垂深", "m"),
        ("north", "北坐标", "m"), ("east", "东坐标", "m"),
        ("sf", "分离系数", "1（无量纲）"),
    ):
        require(by_key[key][2] == name and by_key[key][5] == unit,
                f"核心变量定义不符：{key}")
    counts = Counter(item["source_kind"] for item in coverage)
    return [
        "项目：realtime-drilling-engineering-system",
        f"参数总表：1张；参数行：{len(records)}；每行：10列",
        "字典表内中文名称重复：0；表内英文标识重复：0；序号连续：通过",
        f"来源链接检查：{link_count}条通过，覆盖{len(contents)}个文件",
        f"算法直接声明字段：{counts['algorithm']}项全部对应到总表",
        f"共用工程表列：{counts['engineering_table']}项全部对应到总表",
        f"数据库结构清单：{len({row['table'] for row in database})}表、{len(database)}列",
        f"其中钻井业务及支撑列：{counts['database']}项全部对应到总表",
        f"四组静态解析别名声明：{alias_count}项逐项检查通过",
        "前端内部和后端内部的命名一致性：本脚本不作全量核验；跨层字段映射不作为命名冲突。",
        "本次仅为文档静态一致性核验；未执行解析功能验收、未写入业务数据。",
    ]


if __name__ == "__main__":
    print("\n".join(check()))
