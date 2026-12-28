#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""权威清单一致性检查(仓内门禁 · `GATE_SCRIPTS` 第 8 条)。

校验对象:`schema/{prd,tech_design,test_case}-checklist.md` 三份现行权威清单。
Plan 层已退役, 不再有清单可校验; 若仓内出现 plan 层判据, 只作提示、不纳入并集。
判定它们与 `schema/criteria.json` 的层判据集是否逐字一致 —— 判据增删或改写时,
清单若不同提交同步,机器判定与人工签署就会指向两份不同的必填项集合。

判据(任一不满足 ⇒ exit 1 并指名到行):
  1. 三份文件存在;
  2. 头部三行(层码 / 适用路径 / 判据集)存在且非空, 层码与文件对应;
  3. 必填段 `## 清单条目 (Checklist Items)` 与 `## 变更记录 (Change Log)` 存在;
  4. 表头逐字 `| 项 id | 来源 | 要求 | 判定方 |`;
  5. 每行四格全非空(且恰好四格);
  6. 来源 ∈ {判据项, 模板门禁项, 脚本项}; 判定方 ∈ {机器, 人工};
  7. 判定方由来源派生: 判据项/脚本项 ⇒ 机器, 模板门禁项 ⇒ 人工(判定方不可手改);
  8. 判据项 id 集合 == `schema/criteria.json` 对应层 id 集合(逐字相等, 双向);
  9. 判据项 id 不得是 GATE-* 形态;
 10. 判据项行的「要求」列必须与 criteria.json 该 id 的 title 逐字相等;
 11. GATE id 形态 = `GATE-<层码>-<两位序号>`, 层码须等于本文件层码, 层内唯一, 序号不复用;
 12. 人工/脚本行 id 不得是已存在的判据 id(故只能是 GATE-*);
 13. 脚本项行的「要求」列必须引用仓内真实存在的脚本路径;
 14. 变更记录至少 1 条数据行, 首行日期形如 YYYY-MM-DD;
 15. 全局: 三份文件的判据项并集 == criteria.json 全部非 repo 层 id, 两两不相交, repo 层 id 不得出现。

退出码:0 = 通过 / 1 = 存在违规 / 2 = 用法或环境错误(与仓内其它门禁同口径)。
用法:python scripts/check-checklists.py [--root <仓根>] [--json]

本脚本是**独立门禁**:不 import `scripts/lib/` 下任何模块(门禁不反向依赖库),
判据集只读 `schema/criteria.json`(不 glob `schema/*.json`)。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_VIOLATION = 1
EXIT_USAGE = 2

SCRIPT_PATH = "scripts/check-checklists.py"

USAGE = (
    "用法: python scripts/check-checklists.py [--root <仓根>] [--json]\n"
    "  --root <目录>  仓根目录(默认 = 本脚本所在仓的根)\n"
    "  --json         输出 JSON 载荷\n"
    "  --stage        本门禁与阶段无关:阶段相关必填项由 scripts/check-md-schema.py 判定。\n"
    "                 收到 --stage 立即退出 2(不接受,也不回显)。\n"
)

# (层码, 文件名, criteria.json 的 layer 值)
LAYERS: tuple[tuple[str, str, str], ...] = (
    ("PRD", "prd-checklist.md", "prd"),
    ("TD", "tech_design-checklist.md", "td"),
    ("TC", "test_case-checklist.md", "test-case"),
)

SOURCES = ("判据项", "模板门禁项", "脚本项")
JUDGES = ("机器", "人工")
SOURCE_TO_JUDGE = {"判据项": "机器", "脚本项": "机器", "模板门禁项": "人工"}

HEADER_KEYS = ("层码", "适用路径", "判据集")
ITEMS_HEADING = "## 清单条目 (Checklist Items)"
LOG_HEADING = "## 变更记录 (Change Log)"
TABLE_HEADER = "| 项 id | 来源 | 要求 | 判定方 |"

GATE_RE = re.compile(r"^GATE-([A-Z]+)-(\d{2})$")
SCRIPT_RE = re.compile(r"scripts/[A-Za-z0-9_./-]+\.(?:py|sh)")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEADER_RE = re.compile(r"^> \*\*([^*]+)\*\*:\s*(.*)$")


def _configure_stdio() -> None:
    """固定 stdout/stderr 编码 —— 门禁输出含中文,Windows 控制台默认码页会乱码。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
        except (AttributeError, ValueError):  # pragma: no cover - 老解释器没有 reconfigure
            pass


class Report:
    """违规与提示的收集器 —— 违规进 errors,提示进 notes。"""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.notes: list[str] = []

    def fail(self, msg: str) -> None:
        self.errors.append(msg)

    def note(self, msg: str) -> None:
        self.notes.append(msg)


def split_row(line: str) -> list[str]:
    """把一行 markdown 表格拆成单元格(去掉首尾竖线并逐格 strip)。"""
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def parse_checklist(path: Path) -> dict:
    """解析一份权威清单:头部三行、两个必填段、清单行与变更记录行。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    info: dict = {
        "headers": {},
        "has_items": False,
        "has_log": False,
        "table_header_ok": False,
        "rows": [],
        "log_rows": [],
        "line_count": len(lines),
    }
    section = None
    for lineno, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if line.startswith("## "):
            section = line.strip()
        matched = HEADER_RE.match(line)
        if matched:
            info["headers"].setdefault(matched.group(1).strip(), matched.group(2).strip())
        if line.strip() == ITEMS_HEADING:
            info["has_items"] = True
            continue
        if line.strip() == LOG_HEADING:
            info["has_log"] = True
            continue
        if line.strip() == TABLE_HEADER:
            info["table_header_ok"] = True
            continue
        if not line.startswith("|"):
            continue
        cells = split_row(line)
        if set("".join(cells)) <= set("-: "):
            continue  # 分隔行
        if cells and cells[0] in ("项 id", "日期"):
            continue  # 表头
        if section == ITEMS_HEADING:
            info["rows"].append((lineno, cells))
        elif section == LOG_HEADING:
            info["log_rows"].append(cells)
    return info


def check_file(
    root: Path,
    code: str,
    filename: str,
    layer: str,
    criteria_by_layer: dict[str, dict[str, str]],
    all_ids: set[str],
    rep: Report,
) -> dict:
    """检查一份权威清单,返回该文件的摘要;违规逐条记入 rep。"""
    path = root / "schema" / filename
    rel = f"schema/{filename}"
    if not path.is_file():
        rep.fail(f"{rel}: 文件不存在")
        return {"layer": layer, "code": code, "exists": False}

    info = parse_checklist(path)
    rep.note(
        f"{rel}: {info['line_count']} 行, 清单行 {len(info['rows'])}, 变更记录行 {len(info['log_rows'])}"
    )

    for key in HEADER_KEYS:
        if not info["headers"].get(key, ""):
            rep.fail(f"{rel}: 头部行 `> **{key}**:` 缺失或为空")
    if info["headers"].get("层码") and info["headers"]["层码"] != code:
        rep.fail(f"{rel}: 层码 = {info['headers']['层码']!r}, 应为 {code!r}")
    if not info["has_items"]:
        rep.fail(f"{rel}: 缺必填段 `{ITEMS_HEADING}`")
    if not info["has_log"]:
        rep.fail(f"{rel}: 缺必填段 `{LOG_HEADING}`")
    if not info["table_header_ok"]:
        rep.fail(f"{rel}: 表头未逐字出现 `{TABLE_HEADER}`")
    if not info["log_rows"]:
        rep.fail(f"{rel}: 变更记录段没有数据行")
    elif not DATE_RE.match(info["log_rows"][0][0]):
        rep.fail(
            f"{rel}: 变更记录首行日期 = {info['log_rows'][0][0]!r}, 应形如 YYYY-MM-DD"
        )

    layer_titles = criteria_by_layer.get(layer, {})
    layer_ids = set(layer_titles)
    seen_gate: dict[str, int] = {}
    got_criteria: set[str] = set()
    counts = {"判据项": 0, "模板门禁项": 0, "脚本项": 0}

    for lineno, cells in info["rows"]:
        where = f"{rel}:{lineno} 清单行"
        if len(cells) != 4:
            rep.fail(
                f"{where}: 清单表必须是四格(项 id / 来源 / 要求 / 判定方), 实际 {len(cells)} 格"
            )
            continue
        item_id, source, requirement, judge = cells
        where = f"{where} `{item_id}`"
        if not all(cells):
            rep.fail(f"{where}: 四格必须全非空")
            continue
        if source not in SOURCES:
            rep.fail(f"{where}: 来源 = {source!r}, 不在 {SOURCES}")
            continue
        if judge not in JUDGES:
            rep.fail(f"{where}: 判定方 = {judge!r}, 不在 {JUDGES}")
            continue
        expected = SOURCE_TO_JUDGE[source]
        if judge != expected:
            rep.fail(
                f"{where}: 判定方 = {judge!r}, 与来源 {source!r} 派生的 {expected!r} 不符"
                "(判定方由来源派生, 不可手改)"
            )
        counts[source] += 1

        if source == "判据项":
            got_criteria.add(item_id)
            if GATE_RE.match(item_id):
                rep.fail(f"{where}: 判据项 id 不得是 GATE-* 形态")
            if item_id not in layer_ids:
                rep.fail(f"{where}: 判据项 id 不在 criteria.json 的 layer={layer!r} 判据集内")
            else:
                title = layer_titles[item_id]
                if requirement != title:
                    rep.fail(
                        f"{where}: 「要求」列与 criteria.json 的 title 不逐字相等\n"
                        f"      清单: {requirement}\n"
                        f"      判据: {title}"
                    )
        else:
            matched = GATE_RE.match(item_id)
            if not matched:
                rep.fail(f"{where}: {source} 的 id 必须是 `GATE-<层码>-<两位序号>` 形态")
            else:
                if matched.group(1) != code:
                    rep.fail(
                        f"{where}: GATE 层码 = {matched.group(1)!r}, 应为本文件层码 {code!r}"
                    )
                if item_id in seen_gate:
                    rep.fail(
                        f"{where}: GATE id 重复(层内唯一, 序号不复用);"
                        f"首次出现于 {rel}:{seen_gate[item_id]}"
                    )
                seen_gate[item_id] = lineno
                if item_id in all_ids:
                    rep.fail(f"{where}: 人工/脚本行 id 不得是已存在的判据 id(判据 id 原样只归判据项)")
            if source == "脚本项":
                refs = SCRIPT_RE.findall(requirement)
                if not refs:
                    rep.fail(f"{where}: 脚本项的「要求」列必须引用仓内脚本路径(形如 scripts/xxx.py)")
                for ref in refs:
                    if not (root / ref).is_file():
                        rep.fail(f"{where}: 引用的脚本不存在: {ref}")

    missing = layer_ids - got_criteria
    extra = got_criteria - layer_ids
    if missing:
        rep.fail(
            f"{rel}: 判据项缺 {len(missing)} 条(判据集有而清单无): {', '.join(sorted(missing))}"
        )
    if extra:
        rep.fail(
            f"{rel}: 判据项多 {len(extra)} 条(清单有而判据集无): {', '.join(sorted(extra))}"
        )

    return {
        "layer": layer,
        "code": code,
        "exists": True,
        "rows": len(info["rows"]),
        "counts": counts,
        "criteria_ids": sorted(got_criteria),
        "gate_ids": sorted(seen_gate),
        "line_count": info["line_count"],
    }


def load_criteria(root: Path) -> dict[str, dict[str, str]]:
    """读 `schema/criteria.json`,返回 {layer: {id: title}}。

    判据集只认这一个文件 —— 不 glob `schema/*.json`,免得把别的 json 误当判据集。
    """
    criteria_path = root / "schema" / "criteria.json"
    if not criteria_path.is_file():
        raise FileNotFoundError(f"找不到判据集: {criteria_path}")
    data = json.loads(criteria_path.read_text(encoding="utf-8"))
    criteria = data.get("criteria")
    if not isinstance(criteria, list):
        raise ValueError(f"{criteria_path} 的 criteria 字段不是列表")
    by_layer: dict[str, dict[str, str]] = {}
    for item in criteria:
        by_layer.setdefault(item["layer"], {})[item["id"]] = item["title"]
    return by_layer


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args_list = list(sys.argv[1:] if argv is None else argv)
    if any(arg == "--stage" or arg.startswith("--stage=") for arg in args_list):
        print(
            f"{SCRIPT_PATH}: 本门禁与阶段无关;--stage 只对 scripts/check-md-schema.py 有效",
            file=sys.stderr,
        )
        return EXIT_USAGE

    parser = argparse.ArgumentParser(prog=SCRIPT_PATH, usage=USAGE, add_help=True)
    parser.add_argument("--root", default=None, help="仓根目录(默认 = 本脚本所在仓的根)")
    parser.add_argument("--json", action="store_true", help="输出 JSON 载荷")
    args = parser.parse_args(args_list)

    here = Path(__file__).resolve().parent
    root = Path(args.root).resolve() if args.root else here.parent
    if not root.is_dir():
        print(f"FAIL: 仓根目录不存在: {root}", file=sys.stderr)
        return EXIT_USAGE

    try:
        criteria_by_layer = load_criteria(root)
    except (OSError, ValueError, KeyError) as exc:
        print(f"FAIL: 判据集不可用: {exc}", file=sys.stderr)
        return EXIT_USAGE

    all_ids: set[str] = set()
    for titles in criteria_by_layer.values():
        all_ids.update(titles)

    rep = Report()
    results = []
    seen_global: dict[str, str] = {}
    for code, filename, layer in LAYERS:
        result = check_file(root, code, filename, layer, criteria_by_layer, all_ids, rep)
        results.append(result)
        for item_id in result.get("criteria_ids", []):
            if item_id in seen_global:
                rep.fail(
                    f"{filename}: 判据项 {item_id} 与 {seen_global[item_id]} 重复"
                    "(三份清单两两不相交)"
                )
            seen_global[item_id] = filename

    known_layers = {layer for _code, _filename, layer in LAYERS}
    extra_layers = sorted(set(criteria_by_layer) - known_layers - {"repo"})
    if extra_layers:
        rep.note(
            "注意: criteria.json 含三份清单之外的层 "
            f"{', '.join(extra_layers)}(本门禁只覆盖三份清单对应的层, 未判违规)"
        )

    non_repo = set().union(*[set(criteria_by_layer.get(layer, {})) for _c, _f, layer in LAYERS])
    repo_ids = set(criteria_by_layer.get("repo", {}))
    union = set().union(*[set(r.get("criteria_ids", [])) for r in results]) if results else set()
    if union != non_repo:
        only_criteria = non_repo - union
        only_checklist = union - non_repo
        if only_criteria:
            rep.fail(f"全局: 判据集里没有进任何清单的 id: {', '.join(sorted(only_criteria))}")
        if only_checklist:
            rep.fail(f"全局: 清单里有但判据集没有的 id: {', '.join(sorted(only_checklist))}")
    leaked = repo_ids & union
    if leaked:
        rep.fail(f"全局: repo 层判据不得出现在层清单里: {', '.join(sorted(leaked))}")

    payload = {
        "root": str(root),
        "script": SCRIPT_PATH,
        "files": results,
        "errors": rep.errors,
        "notes": rep.notes,
        "ok": not rep.errors,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for note in rep.notes:
            print(f"info  {note}")
        for err in rep.errors:
            print(f"FAIL  {err}")
        print(f"{'PASS' if not rep.errors else 'FAIL'}: {len(results)} 份清单, {len(rep.errors)} 项不合格")
    return EXIT_OK if not rep.errors else EXIT_VIOLATION


if __name__ == "__main__":
    sys.exit(main())
