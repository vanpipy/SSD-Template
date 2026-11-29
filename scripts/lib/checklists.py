"""权威清单的人工行签署核对(契约 §6.11 人工腿第③项 / §6.14 D15)。

四份权威清单 = `schema/{prd,tech_design,plan,test_case}-checklist.md`,形态:
头部三行(`> **层码**` / `> **适用路径**` / `> **判据集**`)+ 必填段
`## 清单条目 (Checklist Items)`(表头逐字 `| 项 id | 来源 | 要求 | 判定方 |`)。

作用域(D15):某任务的写集路径命中某清单的 `适用路径` ⇒ 该清单进入该任务的
清单作用域;作用域内判定方为「人工」的行,必须在引用该清单的 Plan 制品
`## 复审 (Review)` 段里由**人**逐条签署(载体行 `> **已签清单人工行**: <清单路径>#<项 id>`)。
未被签署的人工行由 `ssdctl task advance --to Done` 逐条指名(契约 §6.11 人工腿第③项)。

本模块只做**读取与判定**,不写任何文件、不改任何状态。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from . import artifacts

# 四份权威清单的仓内相对路径(层码 PRD / TD / PLAN / TC)。
CHECKLIST_RELS: tuple[str, ...] = (
    "schema/prd-checklist.md",
    "schema/tech_design-checklist.md",
    "schema/plan-checklist.md",
    "schema/test_case-checklist.md",
)

JUDGE_MACHINE = "机器"
JUDGE_MANUAL = "人工"

_HEADER_RE = re.compile(r"^\s*>\s*\*\*(?P<key>[^*]+)\*\*\s*[:：]\s*(?P<value>.*?)\s*$")
_TABLE_HEADER_PREFIX = "| 项 id |"
_SIGNED_RE = re.compile(
    r"^\s*>\s*\*\*已签清单人工行\*\*\s*[:：]\s*(?P<value>.*?)\s*$"
)
_SEPARATOR_CELL_RE = re.compile(r"^:?-{3,}:?$")


class ChecklistError(Exception):
    """清单文件形态不合法(头部缺失 / 表格缺列 / 判定方取值非法)。"""

    def __init__(self, rel: str, line: int, message: str) -> None:
        super().__init__(f"{rel}:{line}: {message}")
        self.rel = rel
        self.line = line
        self.message = message


@dataclass(frozen=True)
class ChecklistRow:
    """清单条目的一行。`judge` ∈ {机器, 人工};`line` = 仓内行号(1 起)。"""

    item_id: str
    source: str
    requirement: str
    judge: str
    line: int

    @property
    def is_manual(self) -> bool:
        return self.judge == JUDGE_MANUAL


@dataclass(frozen=True)
class Checklist:
    """一份权威清单。`scopes` = 头部 `适用路径` 声明的 glob 列表。"""

    rel: str
    layer: str
    scopes: tuple[str, ...]
    rows: tuple[ChecklistRow, ...]

    @property
    def manual_rows(self) -> tuple[ChecklistRow, ...]:
        return tuple(row for row in self.rows if row.is_manual)


def _strip_backticks(text: str) -> str:
    stripped = text.strip()
    if len(stripped) >= 2 and stripped.startswith("`") and stripped.endswith("`"):
        return stripped[1:-1].strip()
    return stripped


def _split_cells(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [cell.strip() for cell in body.split("|")]


def _split_scopes(value: str) -> tuple[str, ...]:
    parts = re.split(r"[,，、]", value)
    return tuple(p for p in (_strip_backticks(part) for part in parts) if p)


def parse_checklist(text: str, rel: str) -> Checklist:
    """解析一份权威清单。形态不合法 ⇒ 抛 `ChecklistError`(指名文件与行号)。"""
    lines = text.replace("\r\n", "\n").split("\n")
    header: dict[str, tuple[str, int]] = {}
    for index, line in enumerate(lines, start=1):
        matched = _HEADER_RE.match(line)
        if not matched:
            continue
        key = matched.group("key").strip()
        if key in ("层码", "适用路径", "判据集") and key not in header:
            header[key] = (matched.group("value"), index)
    for key in ("层码", "适用路径"):
        if key not in header:
            raise ChecklistError(rel, 1, f"清单头部缺少 `> **{key}**: 值` 行")
    layer = header["层码"][0].strip()
    scopes = _split_scopes(header["适用路径"][0])

    rows: list[ChecklistRow] = []
    in_table = False
    for index, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not in_table:
            if stripped.startswith(_TABLE_HEADER_PREFIX):
                in_table = True
            continue
        if not stripped.startswith("|"):
            break
        cells = _split_cells(stripped)
        if cells and all(_SEPARATOR_CELL_RE.match(cell) for cell in cells):
            continue
        if len(cells) != 4:
            raise ChecklistError(
                rel, index, f"清单条目行必须 4 格(项 id / 来源 / 要求 / 判定方),实际 {len(cells)} 格"
            )
        item_id, source, requirement, judge = (cell.strip() for cell in cells)
        if not (item_id and source and requirement and judge):
            raise ChecklistError(rel, index, "清单条目行的四格不得为空")
        if judge not in (JUDGE_MACHINE, JUDGE_MANUAL):
            raise ChecklistError(
                rel, index, f"判定方只能是 {JUDGE_MACHINE} / {JUDGE_MANUAL},实际 {judge!r}"
            )
        rows.append(
            ChecklistRow(
                item_id=item_id,
                source=source,
                requirement=requirement,
                judge=judge,
                line=index,
            )
        )
    if not rows:
        raise ChecklistError(rel, 1, "清单没有 `## 清单条目 (Checklist Items)` 数据行")
    return Checklist(rel=rel, layer=layer, scopes=scopes, rows=tuple(rows))


def load_checklists(root: Path) -> tuple[Checklist, ...]:
    """加载仓内存在的权威清单;缺失的清单贡献空集(不阻塞)。"""
    loaded: list[Checklist] = []
    for rel in CHECKLIST_RELS:
        path = root / rel
        if not path.is_file():
            continue
        loaded.append(parse_checklist(path.read_text(encoding="utf-8"), rel))
    return tuple(loaded)


def matches_scope(checklist: Checklist, path: str) -> bool:
    """写集路径是否命中该清单的 `适用路径` 声明。"""
    return any(fnmatchcase(path, pattern) for pattern in checklist.scopes)


def checklists_for_write_set(
    checklists: tuple[Checklist, ...], write_set: tuple[str, ...] | list[str]
) -> tuple[Checklist, ...]:
    """按写集路径逐路径派生清单作用域(D15)。"""
    hit: list[Checklist] = []
    for checklist in checklists:
        if any(matches_scope(checklist, path) for path in write_set):
            hit.append(checklist)
    return tuple(hit)


def is_human_reviewer(reviewer: str) -> bool:
    """复审段 `评审人` 是否为人工署名:非空且不以 `agent:` 开头。

    契约 §6.14:签署人必须是人工 handle(机器署名 `agent:` 不计)。
    `human:<handle>` 与裸 handle 都算人工;空署名不算。
    """
    handle = (reviewer or "").strip()
    return bool(handle) and not handle.startswith("agent:")


def signed_manual_rows(text: str) -> frozenset[tuple[str, str]]:
    """解析 Plan 制品复审段里已签署的清单人工行 ⇒ {(清单路径, 项 id)}。"""
    lines = text.replace("\r\n", "\n").split("\n")
    span = artifacts.section_span(lines, artifacts.REVIEW_HEADING_KEY)
    body = lines[span[0] : span[1]] if span else []
    signed: set[tuple[str, str]] = set()
    for line in body:
        matched = _SIGNED_RE.match(line)
        if not matched:
            continue
        value = matched.group("value").strip()
        rel, sep, item_id = value.partition("#")
        rel = _strip_backticks(rel)
        item_id = _strip_backticks(item_id)
        if sep and rel and item_id:
            signed.add((rel, item_id))
    return frozenset(signed)


def unsigned_manual_rows(
    checklists: tuple[Checklist, ...],
    write_set: tuple[str, ...] | list[str],
    signed: frozenset[tuple[str, str]],
) -> tuple[str, ...]:
    """作用域内尚未被签署的人工行 ⇒ `清单路径#项 id` 列表(逐条可指名)。"""
    pending: list[str] = []
    for checklist in checklists_for_write_set(checklists, write_set):
        for row in checklist.manual_rows:
            if (checklist.rel, row.item_id) not in signed:
                pending.append(f"{checklist.rel}#{row.item_id}")
    return tuple(pending)
