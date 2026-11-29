"""Change 级任务域:Plan 的「变更索引」表 → 任务记录 → 派发单。

契约来源:

- `.swarm/requirements/round5-task-dispatch-system.md` §6.1 / §6.2 / §6.3 /
  §6.3.1 / §6.4 / §6.9.1 / §6.9.2
- `.swarm/decisions/2026-11-28-round5-interface-freeze.md` §1(公开面冻结)/
  §2.1 / §6

模块内三条自律:

1. **错误即数据**:每一条指名错误都写清「哪个任务 / 哪一行 / 哪一列 / 当前取值 /
   合法取值集合」,调用方不必二次猜测(全部走 `TaskError.problems`)。
2. **一次真源**:任务状态只有 5 个 token;遗留写法只在入口归一化,表内原文
   保留在 `raw_state`,机器写者只写 `state`。
3. **解析在边界**:表格切分、状态归一、条目形态判定都在入口做完,下游只面对
   `TaskRecord`。

本模块内显式声明的取舍:

- `criteria_items` 保留**完整前缀形态**(`criteria:<id>` / `script:<ref>` /
  `script:<id>@<标识>`)。
  判据项与脚本项同属「机器判定项」,同列存放可逆、无歧义。
- `criteria:<id>` 的**存在性**校验依赖 `schema/criteria.json`;找不到该文件时
  只校验形态(见 `criteria_id_space()`),不静默把未知 id 当成合法。
- 「验证」列的分隔符按 `/`、`,`、`、`、空白切分 —— 形态判定与
  `PLAN-TASK-VERIFY-ENTRY` 判据的取值集合保持一致。
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from .artifacts import REVIEW_HEADING_KEY, section_span
from . import paths as paths_mod
from .util import sha256_text

# --------------------------------------------------------------------------- 常量

#: 任务状态机的 5 个 token(与层状态 4 值是**不同的轴**,不得混用)。
TASK_STATES: tuple[str, ...] = ("Todo", "Doing", "Done", "Blocked", "Dropped")

#: 遗留状态写法 → 同义 token(只在入口归一化)。
LEGACY_STATE_TOKENS: dict[str, str] = {
    "⬜ 待实现": "Todo",
    "🔄 进行中": "Doing",
    "✅ 已完成": "Done",
    "⛔ 阻塞": "Blocked",
    "⏭️ 已放弃": "Dropped",
}

#: 目标态 → 允许的前驱集合(空元组 = 终态)。
ALLOWED_PREDECESSORS: dict[str, tuple[str, ...]] = {
    "Todo": ("Blocked",),
    "Doing": ("Todo",),
    "Done": ("Doing",),
    "Blocked": ("Doing",),
    "Dropped": ("Todo", "Doing", "Blocked"),
}

#: 变更索引表的必填列 / 可选列 / 已知列。
REQUIRED_COLUMNS: tuple[str, ...] = ("#", "文件路径", "类型", "遵循决策", "验证", "状态")
OPTIONAL_COLUMNS: tuple[str, ...] = ("同提交组", "依赖")
KNOWN_COLUMNS: tuple[str, ...] = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

#: 「验证」列里 `script:<ref>` 的白名单(当前只认单元测试集合)。
SCRIPT_WHITELIST: tuple[str, ...] = ("unit-tests",)

#: 工作区根(契约冻结 §3.3:渲染为 `"."`)。
WORKSPACE_ROOT = "."

#: 派发谓词的 5 个 false 分支短码。
REASON_LAYER_NOT_READY = "layer_not_ready"
REASON_STATE_NOT_TODO = "state_not_todo"
REASON_DEPENDENCY_NOT_DONE = "dependency_not_done"
REASON_GROUP_OCCUPIED = "group_occupied"
REASON_WRITE_SET_CONFLICT = "write_set_conflict"
REASON_CONCURRENCY_LIMIT = "concurrency_limit"


# --------------------------------------------------------------------------- 数据结构


class TaskError(Exception):
    """指名错误。`problems` 逐条给出可定位的说明。"""

    def __init__(self, problems: list[str] | str) -> None:
        if isinstance(problems, str):
            problems = [problems]
        self.problems: list[str] = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass(frozen=True)
class TaskRecord:
    """一条 Change 级任务(一行变更索引表 = 一个任务)。"""

    task_id: str
    plan_path: str
    row_no: int
    table_index: int
    file_path: str
    change_type: str
    kd_refs: tuple[str, ...]
    verify_entries: tuple[str, ...]
    covering_cases: tuple[str, ...]
    criteria_items: tuple[str, ...]
    group: str | None
    deps: tuple[int, ...]
    state: str
    raw_state: str


@dataclass(frozen=True)
class CaseInfo:
    """一个 `### V-n:` 验证用例。"""

    id: str
    scenario: str
    given: str
    when: str
    then: str
    cover_changes: tuple[int, ...]


@dataclass(frozen=True)
class DispatchReason:
    """一条可判的否决理由(短码 + 指名文本)。"""

    code: str
    text: str


@dataclass(frozen=True)
class OwnershipReport:
    """断言归属声明的解析结果(契约 §6.13 的 P1~P8)。

    - `owners`: 用例 id → 它归属的 Change 号(升序、去重)。
    - `warnings`: **非阻断**告警(P7 未被任何用例归属的 Change;P2 机器不可见的
      bullet 形态归属行)。告警不进 `TaskError.problems`,调用方自行决定是否展示。
    """

    owners: dict[str, tuple[int, ...]]
    warnings: tuple[str, ...]


# --------------------------------------------------------------------------- 解析工具


_ROW_NUMBER_RE = re.compile(r"^[0-9]+$")
_SEPARATOR_CELL_RE = re.compile(r"^:?-{2,}:?$")
_COVER_RE = re.compile(r"^V-[0-9]+$")
_CRITERIA_RE = re.compile(r"^criteria:([A-Z0-9-]+)$")
#: 判据项里的脚本项形态(IF-3 / REQ-5):
#: `script:<id>` —— A 仓既有形态(行为不变);`script:<id>@<标识>` —— 仓限定形态。
#: `<id>` = `[a-z][a-z0-9-]*`;`<标识>` = §1.1「标识」列的值(如 `A` / `B`)。
#: 非法形态(`script:Bad_ID` / `script:x@y z` / `script:` / `script:x@`)不匹配 ⇒ 指名拒绝。
_SCRIPT_RE = re.compile(r"^script:([a-z][a-z0-9-]*)(?:@([A-Za-z][A-Za-z0-9]*))?$")
_SPLIT_RE = re.compile(r"[/,、\s]+")
_V_HEADING_RE = re.compile(r"^###\s+(V-[0-9]+)\s*[:：]\s*(.*)$")
_ANY_HEADING_RE = re.compile(r"^#{1,6}\s")
_FIELD_RE = re.compile(r"^[-*+]?\s*\*\*(?P<key>[^*]+)\*\*\s*[:：]\s*(?P<value>.*)$")
_COVER_TOKEN_RE = re.compile(r"(?:Change\s*)?#\s*([0-9]+)|(~)")

# 断言归属(契约 §6.13):**行首粗体**字段行,值 = `Change #n` 的逗号分隔列表。
# bullet 前缀的形态对判据引擎不可见 ⇒ 不算声明(见 `parse_assertion_ownership`)。
#: P2:行首粗体的归属行(行首不得有 bullet 前缀)。
_OWNERSHIP_LINE_RE = re.compile(r"^\*\*断言归属\*\*\s*[:：]\s*(?P<value>.*)$")
#: bullet 形态的归属行(机器判据不可见 ⇒ 只告警,不阻断)。
_OWNERSHIP_BULLET_RE = re.compile(r"^[-*+]\s*\*\*断言归属\*\*")
#: P3:单个归属项的形态 —— `Change #n`。
_OWNERSHIP_ITEM_RE = re.compile(r"^Change #([0-9]+)$")
#: P4:`### Change #n:` 标题(层级与判据 `PLAN-CHANGE-ENTRIES` 保持一致)。
_CHANGE_HEADING_RE = re.compile(r"^#{3,4}\s*Change\s*#\s*([0-9]+)\s*[:：]")
#: 标题层级(P1 段边界:`### V-n:` 段到下一个**同级或更高级**标题为止)。
_HEADING_RE = re.compile(r"^(#{1,6})\s")


def parse_script_item(entry: str) -> tuple[str, str | None]:
    """脚本项形态 ⇒ (脚本 id, 仓标识或 None)。

    - `script:<id>` ⇒ `("<id>", None)` —— A 仓既有形态(行为不变)。
    - `script:<id>@<标识>` ⇒ `("<id>", "<标识>")` —— 仓限定形态(IF-3 / REQ-5)。

    形态非法 ⇒ `TaskError`(指名条目与合法形态)。
    """
    matched = _SCRIPT_RE.fullmatch(entry)
    if not matched:
        raise TaskError(
            f"脚本项形态非法: {entry!r}"
            f"(合法形态: script:<id> / script:<id>@<标识>;"
            f"<id> = [a-z][a-z0-9-]*;<标识> = §1.1「标识」列的值)"
        )
    return matched.group(1), matched.group(2)


def _split_row(line: str) -> list[str]:
    """把一行 markdown 表格切成单元格(去掉首尾的 `|` 壳)。非表格行返回空列表。"""
    stripped = line.strip()
    if not stripped.startswith("|"):
        return []
    inner = stripped[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip() for cell in inner.split("|")]


def _is_separator_row(cells: list[str]) -> bool:
    """表格的分隔行(`|---|---|`)不承载数据。"""
    return bool(cells) and all(_SEPARATOR_CELL_RE.fullmatch(cell) for cell in cells)


def _plan_slug(plan_path: str) -> str:
    """Plan 的目录名(任务 id 的中段):`plan/<日期>-<topic>/<topic>.md` → `<日期>-<topic>`。"""
    parts = [part for part in plan_path.replace("\\", "/").split("/") if part]
    if len(parts) >= 2:
        return parts[-2]
    return parts[-1] if parts else "plan"


def _canonical_state(text: str, *, context: str) -> str:
    """把状态取值归一成 5 个 token 之一;非法取值指名报错。"""
    raw = text.strip()
    if raw in TASK_STATES:
        return raw
    if raw in LEGACY_STATE_TOKENS:
        return LEGACY_STATE_TOKENS[raw]
    squashed = re.sub(r"\s+", "", raw)
    for legacy, token in LEGACY_STATE_TOKENS.items():
        if re.sub(r"\s+", "", legacy) == squashed:
            return token
    legal = sorted(set(TASK_STATES) | set(LEGACY_STATE_TOKENS))
    raise TaskError([f"{context}的取值 `{raw}` 非法;合法取值集合 = {legal}"])


def _criteria_id_spaces(
    plan_path: str = "", *, root: str | Path | None = None
) -> tuple[frozenset[str], frozenset[str]] | None:
    """判据 id 空间的**两段**:全局层判据 id 与该 Plan 制品归属的 per-Change 判据 id。

    返回 `(layer_ids, per_change_ids)`;判据文件找不到 / 读坏 ⇒ `None`
    (只校验形态,不校验存在性)。两段分开返回是为了让上层能判**同名冲突**
    (同一个 id 既是层判据、又是该 Plan 的 per-Change 判据 ⇒ 引用它不可判定)。
    """
    from .criteria import CriteriaError, load_criteria

    bases: list[Path] = []
    if root is not None:
        bases.append(Path(root))
    plan = Path(plan_path)
    if plan_path and plan.is_absolute():
        bases.extend(plan.parents)
    cwd = Path.cwd().resolve()
    bases.append(cwd)
    bases.extend(cwd.parents)
    # 本模块所在仓根(`<仓根>/scripts/lib/tasks.py` 的上三级)——
    # 相对路径的 Plan 在「当前目录不是仓根」时也能定位到仓根:
    # per-Change 判据的 `artifact` 字段填的是**仓根相对**路径,
    # 找不到仓根就接不上 per-Change id 空间(契约 §7 C-16)。
    bases.append(Path(__file__).resolve().parent.parent.parent)

    seen: set[Path] = set()
    for base in bases:
        try:
            resolved = Path(base).resolve()
        except OSError:  # noqa: BLE001 - 不可解析的候选目录直接跳过
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        candidate = resolved / "schema" / "criteria.json"
        if not candidate.is_file():
            continue
        try:
            criteria = load_criteria(candidate)
        except (OSError, ValueError, CriteriaError):
            return None
        layer_ids = frozenset(criterion.id for criterion in criteria)
        per_change_ids = _per_change_criterion_ids(
            resolved, _artifact_rel(plan_path, resolved)
        )
        return layer_ids, per_change_ids
    return None


def criteria_id_space(
    plan_path: str = "", *, root: str | Path | None = None
) -> frozenset[str] | None:
    """判据 id 空间:全局层判据 id ∪ 该 Plan 制品归属的 per-Change 判据 id。

    - 全局部分来自 `schema/criteria.json`,走既有公开入口 `lib.criteria.load_criteria`
      (单点真源:同一份判据文件只由判据引擎解析一次)。
    - per-Change 部分来自 `lib.change_criteria.change_criterion_ids(root, artifact_rel)`
      (契约 §7 C-16):**惰性导入** —— 该模块尚未落盘时退化为「不加 per-Change id」,
      两条 lane 无论谁先落盘都能跑。
    - 全局判据文件找不到 / 读坏 ⇒ 返回 `None`(只校验形态,不校验存在性)。
    """
    spaces = _criteria_id_spaces(plan_path, root=root)
    if spaces is None:
        return None
    layer_ids, per_change_ids = spaces
    return layer_ids | per_change_ids


def _artifact_rel(plan_path: str, root: Path) -> str:
    """Plan 制品在仓内的相对路径(per-Change 判据的 `artifact` 字段填的就是它)。

    相对路径先按「相对当前工作目录」解释一次:能折算到仓根就折算成**仓根
    相对**路径;折算不了(路径本来就是仓根相对,而当前目录不在仓根里)就原样
    保留 —— 两种写法都指向同一个仓内相对路径。
    """
    if not plan_path:
        return ""
    plan = Path(plan_path)
    try:
        base = Path(root).resolve()
    except OSError:  # noqa: BLE001 - 仓根不可解析时按原样处理
        base = Path(root)
    if plan.is_absolute():
        try:
            return plan.resolve().relative_to(base).as_posix()
        except ValueError:
            return plan.as_posix()
    try:
        return (Path.cwd() / plan).resolve().relative_to(base).as_posix()
    except (ValueError, OSError):
        return plan.as_posix()


def _per_change_criterion_ids(root: Path, artifact_rel: str) -> frozenset[str]:
    """该 Plan 制品归属的 per-Change 判据 id(模块缺失 ⇒ 空集合)。

    只调用 `lib.change_criteria.change_criterion_ids` 这一个公开函数;该模块
    尚未落盘时惰性导入失败 ⇒ 退化为「不加 per-Change id」。
    """
    if not artifact_rel:
        return frozenset()
    try:
        from .change_criteria import change_criterion_ids
    except ImportError:
        return frozenset()
    try:
        return frozenset(change_criterion_ids(root, artifact_rel))
    except Exception:  # noqa: BLE001 - 该模块的失败不阻断既有路径
        return frozenset()



def _split_entries(text: str) -> tuple[str, ...]:
    """切分「验证」列的条目(`/`、`,`、`、`、空白都是分隔符)。"""
    if not text.strip():
        return ()
    return tuple(part for part in (item.strip() for item in _SPLIT_RE.split(text.strip())) if part)


def _split_kd_refs(text: str) -> tuple[str, ...]:
    if not text.strip():
        return ()
    return tuple(part for part in (item.strip() for item in _SPLIT_RE.split(text.strip())) if part)


def _parse_deps(text: str, *, task_id: str, row_no: int) -> tuple[int, ...]:
    """解析「依赖」列(`#3` / `3` / `#3, #5`)。"""
    deps: list[int] = []
    for token in _split_entries(text):
        raw = token.lstrip("#")
        if not _ROW_NUMBER_RE.fullmatch(raw):
            raise TaskError(
                [
                    f"任务 {task_id}(第 {row_no} 行)的「依赖」列取值 `{token}` 非法;"
                    f"依赖必须是 `#n` 形式的行号"
                ]
            )
        deps.append(int(raw))
    return tuple(deps)


# --------------------------------------------------------------------------- 变更索引表


def _locate_task_table(lines: list[str]) -> tuple[int, list[str]]:
    """定位变更索引表的表头行(同时含 `#` 与 `文件路径` 列的表)。"""
    for index, line in enumerate(lines):
        cells = _split_row(line)
        if not cells or _is_separator_row(cells):
            continue
        if "#" in cells and "文件路径" in cells:
            return index, cells
    raise TaskError(
        [
            "未找到变更索引表:Plan 里没有同时含 `#` 与 `文件路径` 列的表头行"
        ]
    )


def parse_task_table(text: str, *, plan_path: str) -> tuple[TaskRecord, ...]:
    """把 Plan 的变更索引表解析成任务记录。

    - 6 列旧表(`# / 文件路径 / 类型 / 遵循决策 / 验证 / 状态`)与 8 列新表
      (多出 `同提交组` / `依赖`)都能解析;6 列时 `group=None`、`deps=()`。
    - 状态列的 5 个 token 与 5 种遗留写法都能解析,归一后写进 `state`,
      表内原文保留在 `raw_state`。
    - 「验证」列的条目按形态分流:`V-n` → 覆盖用例,`criteria:<id>` → 判据项,
      `script:<id>` / `script:<id>@<标识>` → 脚本项(脚本 id 白名单外拒绝);
      未知形态指名报错。
    """
    lines = text.replace("\r\n", "\n").split("\n")
    header_index, columns = _locate_task_table(lines)

    unknown = [cell for cell in columns if cell and cell not in KNOWN_COLUMNS]
    if unknown:
        raise TaskError(
            [
                f"变更索引表的列名 `{unknown[0]}` 不在已知列集合内"
                f"(已知列: {list(KNOWN_COLUMNS)})"
            ]
        )
    missing = [column for column in REQUIRED_COLUMNS if column not in columns]
    if missing:
        raise TaskError(
            [
                f"变更索引表缺少必填列 `{missing[0]}`(必填列: {list(REQUIRED_COLUMNS)})"
            ]
        )

    position = {name: columns.index(name) for name in columns}
    slug = _plan_slug(plan_path)
    id_space = None
    id_space_loaded = False
    conflict_ids: frozenset[str] = frozenset()

    records: list[TaskRecord] = []
    problems: list[str] = []
    table_index = 0

    for offset in range(header_index + 1, len(lines)):
        cells = _split_row(lines[offset])
        if not cells:
            break
        if _is_separator_row(cells):
            continue
        if len(cells) != len(columns):
            problems.append(
                f"变更索引表第 {offset + 1} 行的列数 {len(cells)} 与表头列数 "
                f"{len(columns)} 不一致"
            )
            continue

        raw_row = cells[position["#"]]
        if not _ROW_NUMBER_RE.fullmatch(raw_row):
            problems.append(
                f"变更索引表第 {offset + 1} 行的 `#` 列取值 `{raw_row}` 不是正整数行号"
            )
            continue
        row_no = int(raw_row)
        task_id = f"T-{slug}-{row_no}"

        file_path = _strip_code(cells[position["文件路径"]])
        change_type = cells[position["类型"]]
        kd_refs = _split_kd_refs(cells[position["遵循决策"]])

        raw_state = cells[position["状态"]]
        try:
            state = _canonical_state(raw_state, context=f"任务 {task_id}(第 {row_no} 行)的「状态」列")
        except TaskError as exc:
            problems.extend(exc.problems)
            continue

        group: str | None = None
        if "同提交组" in position:
            candidate = cells[position["同提交组"]].strip()
            group = candidate or None

        deps: tuple[int, ...] = ()
        if "依赖" in position:
            try:
                deps = _parse_deps(
                    cells[position["依赖"]], task_id=task_id, row_no=row_no
                )
            except TaskError as exc:
                problems.extend(exc.problems)
                continue

        verify_entries = _split_entries(cells[position["验证"]])
        covering_cases: list[str] = []
        criteria_items: list[str] = []
        entry_problems: list[str] = []
        for entry in verify_entries:
            if _COVER_RE.fullmatch(entry):
                covering_cases.append(entry)
                continue
            matched = _CRITERIA_RE.fullmatch(entry)
            if matched:
                if not id_space_loaded:
                    spaces = _criteria_id_spaces(plan_path)
                    if spaces is None:
                        id_space = None
                        conflict_ids = frozenset()
                    else:
                        layer_ids, per_change_ids = spaces
                        id_space = layer_ids | per_change_ids
                        conflict_ids = layer_ids & per_change_ids
                    id_space_loaded = True
                criterion_id = matched.group(1)
                if criterion_id in conflict_ids:
                    entry_problems.append(
                        f"任务 {task_id}(第 {row_no} 行)的「验证」列条目 `{entry}` 引用了"
                        f"同名冲突的判据 id `{criterion_id}`(既是全局层判据 id,"
                        f"又是该 Plan 的 per-Change 判据 id)"
                    )
                    continue
                if id_space is not None and criterion_id not in id_space:
                    entry_problems.append(
                        f"任务 {task_id}(第 {row_no} 行)的「验证」列条目 `{entry}` 引用了"
                        f"不存在的判据 id `{criterion_id}`"
                    )
                    continue
                criteria_items.append(entry)
                continue
            matched = _SCRIPT_RE.fullmatch(entry)
            if matched:
                if matched.group(1) not in SCRIPT_WHITELIST:
                    entry_problems.append(
                        f"任务 {task_id}(第 {row_no} 行)的「验证」列条目 `{entry}` 不在"
                        f"脚本白名单内(白名单: {list(SCRIPT_WHITELIST)})"
                    )
                    continue
                criteria_items.append(entry)
                continue
            entry_problems.append(
                f"任务 {task_id}(第 {row_no} 行)的「验证」列条目 `{entry}` 形态未知"
                f"(合法形态: V-n / criteria:<id> / script:<ref> / script:<id>@<标识>)"
            )
        if entry_problems:
            problems.extend(entry_problems)
            continue

        records.append(
            TaskRecord(
                task_id=task_id,
                plan_path=plan_path,
                row_no=row_no,
                table_index=table_index,
                file_path=file_path,
                change_type=change_type,
                kd_refs=kd_refs,
                verify_entries=verify_entries,
                covering_cases=tuple(covering_cases),
                criteria_items=tuple(criteria_items),
                group=group,
                deps=deps,
                state=state,
                raw_state=raw_state,
            )
        )
        table_index += 1

    # 断言归属校验(契约 §6.13 P1~P8)—— 挂在**现有解析路径**里:
    # `lib/commands.py::_task_records` 先调 `parse_task_table`,并把它抛出的
    # `TaskError` 转成 `UsageError`(⇒ 退出码 2);`task scan` / `task advance` /
    # `task brief` 三条 CLI 路径都经由 `_task_records` ⇒ 共用同一校验。
    # 硬失败并进 `problems`(逐条指名到 文件:行号);告警(P7 反向完备性)只提示、
    # 不阻断 —— 告警走 stderr,机器输出(stdout)不受影响。
    ownership_problems, ownership_warnings, owners = _ownership_findings(
        text, plan_path=plan_path
    )
    problems.extend(ownership_problems)
    for warning in ownership_warnings:
        print(f"! 断言归属告警: {warning}", file=sys.stderr)

    # 反向边「Change → 对应单元用例」校验(契约 §6.13 P9/P10)—— 接在**同一条**
    # 解析路径上(紧跟 `_ownership_findings` 之后):`commands.py::_task_records`
    # 把 `parse_task_table` 抛出的 `TaskError` 转成 `UsageError`(⇒ 退出码 2);
    # `task scan` / `task advance` / `task brief` 三条 CLI 路径都经由
    # `_task_records` ⇒ 共用同一校验。硬失败并进 `problems`(逐条指名到
    # 文件:行号);机器不可见的行只告警、不阻断(告警走 stderr)。
    reverse_problems, reverse_warnings, _reverse_map = _reverse_edge_findings(
        text, plan_path=plan_path, owners=owners
    )
    problems.extend(reverse_problems)
    for warning in reverse_warnings:
        print(f"! 对应单元用例告警: {warning}", file=sys.stderr)

    if problems:
        raise TaskError(problems)
    return tuple(records)


def _strip_code(text: str) -> str:
    """去掉反引号包裹(`` `schema/x.md` `` → `schema/x.md`)。"""
    stripped = text.strip()
    if len(stripped) >= 2 and stripped.startswith("`") and stripped.endswith("`"):
        return stripped[1:-1].strip()
    return stripped


# --------------------------------------------------------------------------- 验证用例


def _parse_cover_changes(text: str) -> tuple[int, ...]:
    """解析 `**覆盖变更**: Change #1 ~ Change #8` 里的 Change 号(闭区间)。"""
    covered: set[int] = set()
    pending: int | None = None
    expect_end = False
    for matched in _COVER_TOKEN_RE.finditer(text):
        if matched.group(2):
            expect_end = True
            continue
        number = int(matched.group(1))
        if expect_end and pending is not None:
            covered.update(range(pending, number + 1))
            pending = None
            expect_end = False
            continue
        covered.add(number)
        pending = number
        expect_end = False
    return tuple(sorted(covered))


def parse_cases(text: str) -> dict[str, CaseInfo]:
    """解析 Plan 的 `### V-n:` 验证用例段。

    取每段的 `**场景**` / `**Given**` / `**When**` / `**Then**` /
    `**覆盖变更**`;`覆盖变更` 的 `Change #x ~ Change #y` 解析成闭区间。
    """
    lines = text.replace("\r\n", "\n").split("\n")
    starts: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines):
        matched = _V_HEADING_RE.match(line)
        if matched:
            starts.append((index, matched.group(1), matched.group(2).strip()))

    cases: dict[str, CaseInfo] = {}
    for order, (start, case_id, title) in enumerate(starts):
        end = len(lines)
        for index in range(start + 1, len(lines)):
            if _ANY_HEADING_RE.match(lines[index]):
                end = index
                break
        body = lines[start + 1 : end]
        scenario = ""
        given = ""
        when = ""
        then = ""
        cover: tuple[int, ...] = ()
        for line in body:
            matched = _FIELD_RE.match(line)
            if not matched:
                continue
            key = matched.group("key").strip()
            value = matched.group("value").strip()
            if key == "场景":
                scenario = value
            elif key == "Given":
                given = value
            elif key == "When":
                when = value
            elif key == "Then":
                then = value
            elif key == "覆盖变更":
                cover = _parse_cover_changes(value)
        if case_id in cases:
            cases[case_id] = CaseInfo(
                id=case_id,
                scenario=scenario,
                given=given,
                when=when,
                then=then,
                cover_changes=cover,
            )
            continue
        cases[case_id] = CaseInfo(
            id=case_id,
            scenario=scenario,
            given=given,
            when=when,
            then=then,
            cover_changes=cover,
        )
    return cases


def resolve_covering_cases(task: TaskRecord, cases: dict[str, CaseInfo]) -> tuple[str, ...]:
    """核对任务的覆盖引用:V-n 必须存在,且它的覆盖区间必须含本任务的行号。"""
    problems: list[str] = []
    for entry in task.covering_cases:
        info = cases.get(entry)
        if info is None:
            problems.append(
                f"任务 {task.task_id}(第 {task.row_no} 行)引用了不存在的验证用例 "
                f"`{entry}`(Plan 的 `## 验证用例 (Verification)` 段里没有 `### {entry}:` 条目)"
            )
            continue
        if task.row_no not in info.cover_changes:
            problems.append(
                f"任务 {task.task_id}(第 {task.row_no} 行)不在验证用例 `{entry}` 的覆盖区间 "
                f"{list(info.cover_changes)} 内"
            )
    if problems:
        raise TaskError(problems)
    return tuple(task.covering_cases)


# --------------------------------------------------------------------------- 断言归属


def _ownership_locator(plan_path: str, line_no: int) -> str:
    """错误定位串:`文件:行号`(没有文件路径时退化成 `第 N 行`)。"""
    if plan_path:
        return f"{plan_path}:{line_no}"
    return f"第 {line_no} 行"


def _v_section_spans(text: str) -> list[tuple[str, int, int]]:
    """`### V-n:` 段的边界(契约 §6.13 P1)。

    返回 `(用例 id, 标题行号, 段结束行号)`;段到下一个**同级或更高级**标题为止
    (`###` 是 3 级 ⇒ 遇到 `##` / `###` / `#` 结束,`####` 不结束)。
    """
    lines = text.splitlines()
    starts: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        matched = _V_HEADING_RE.match(line)
        if matched:
            starts.append((index, matched.group(1)))
    spans: list[tuple[str, int, int]] = []
    for start, case_id in starts:
        end = len(lines)
        for follower in range(start + 1, len(lines)):
            heading = _HEADING_RE.match(lines[follower])
            if heading is not None and len(heading.group(1)) <= 3:
                end = follower
                break
        spans.append((case_id, start, end))
    return spans


def _ownership_findings(
    text: str, *, plan_path: str = ""
) -> tuple[list[str], list[str], dict[str, tuple[int, ...]]]:
    """解析 `### V-n:` 段的「断言归属」声明,返回 `(problems, warnings, owners)`。

    **不抛异常** —— 拆成「不抛」的内部函数,是为了让挂载点(现有解析路径)能把
    **硬失败**并进自己的 `problems` 列表、把**告警**单独带走:告警不阻断。

    规则(契约 §6.13):

    - P1 归属行必须落在某个 `### V-n:` 段内(段到下一个同级或更高级标题为止)。
    - P2 只认**行首粗体**的归属行;bullet 前缀形态对判据引擎不可见 ⇒ 不计入
      声明,只告警。
    - P3 取值按 `,` 切分后**每项先 strip 再**匹配 `Change #n`。
    - P4 被归属的 Change 必须有 `### Change #n:` 标题。
    - P5 被归属的 Change 必须落在该用例的 `**覆盖变更**` 区间内。
    - P6 同一个用例不得重复归属同一个 Change。
    - P7 反向完备性:没被任何用例归属的 Change **只告警**,不阻断。
    - P8 制品级一致性:一旦出现归属行,每个 `### V-n:` 都至少要有一条。
    - **opt-in**:制品内 0 条可见归属行 ⇒ 空 owners、无 problems、无 warnings。
    """
    lines = text.splitlines()
    spans = _v_section_spans(text)
    problems: list[str] = []
    warnings: list[str] = []

    change_numbers: set[int] = set()
    for line in lines:
        matched = _CHANGE_HEADING_RE.match(line)
        if matched:
            change_numbers.add(int(matched.group(1)))

    inside: set[int] = set()
    declared: dict[str, list[tuple[int, list[int]]]] = {}
    for case_id, start, end in spans:
        for index in range(start + 1, end):
            inside.add(index)
            line = lines[index]
            matched = _OWNERSHIP_LINE_RE.match(line)
            if matched is None:
                if _OWNERSHIP_BULLET_RE.match(line):
                    warnings.append(
                        f"{_ownership_locator(plan_path, index + 1)} 的「断言归属」带 bullet 前缀,"
                        "对机器判据不可见(未计入声明)"
                    )
                continue
            numbers: list[int] = []
            for item in matched.group("value").split(","):
                item = item.strip()
                item_matched = _OWNERSHIP_ITEM_RE.fullmatch(item)
                if item_matched is None:
                    problems.append(
                        f"{_ownership_locator(plan_path, index + 1)} 的「断言归属」取值 `{item}` 非法"
                        "(每项必须是 `Change #n` 形态)"
                    )
                    continue
                numbers.append(int(item_matched.group(1)))
            declared.setdefault(case_id, []).append((index + 1, numbers))

    # P1:归属行必须落在某个 `### V-n:` 段内。
    # **只认行首粗体形态** —— 散文里提到「断言归属」不是声明,不构成违规
    # (宽松的全文匹配会把散文误判成违规)。
    for index, line in enumerate(lines):
        if index in inside:
            continue
        if _OWNERSHIP_LINE_RE.match(line) is not None:
            problems.append(
                f"{_ownership_locator(plan_path, index + 1)} 的「断言归属」不在任何 `### V-n:` 段内"
            )
            continue
        if _OWNERSHIP_BULLET_RE.match(line) is not None:
            warnings.append(
                f"{_ownership_locator(plan_path, index + 1)} 的「断言归属」带 bullet 前缀且不在任何 "
                "`### V-n:` 段内,对机器判据不可见(未计入声明)"
            )

    covers: dict[str, tuple[int, ...]] = {}
    for case_id, start, end in spans:
        cover: tuple[int, ...] = ()
        for index in range(start + 1, end):
            matched = _FIELD_RE.match(lines[index])
            if matched and matched.group("key").strip() == "覆盖变更":
                cover = _parse_cover_changes(matched.group("value"))
                break
        covers[case_id] = cover

    owned: set[int] = set()
    for case_id, entries in declared.items():
        seen: dict[int, int] = {}
        cover = covers.get(case_id, ())
        for line_no, numbers in entries:
            for number in numbers:
                if number in seen:
                    problems.append(
                        f"{_ownership_locator(plan_path, line_no)} 的用例 `{case_id}` 重复归属 "
                        f"Change #{number}(第 {seen[number]} 行已归属)"
                    )
                    continue
                seen[number] = line_no
                if number not in change_numbers:
                    problems.append(
                        f"{_ownership_locator(plan_path, line_no)} 的用例 `{case_id}` 归属了不存在的 "
                        f"Change #{number}(Plan 里没有 `### Change #{number}:` 标题)"
                    )
                    continue
                if number not in cover:
                    problems.append(
                        f"{_ownership_locator(plan_path, line_no)} 的用例 `{case_id}` 归属 Change "
                        f"#{number},但 Change #{number} 不在该用例的覆盖区间 {list(cover)} 内"
                    )
                owned.add(number)

    if declared:
        for case_id, _start, _end in spans:
            if not declared.get(case_id):
                problems.append(
                    f"用例 `{case_id}` 没有「断言归属」声明"
                    "(制品内已出现归属行 ⇒ 每个 V-n 至少一条)"
                )
        for number in sorted(change_numbers - owned):
            warnings.append(
                f"Change #{number} 没有被任何验证用例归属(告警,不阻断)"
            )

    owners = {
        case_id: tuple(sorted({number for _line_no, numbers in entries for number in numbers}))
        for case_id, entries in declared.items()
    }
    return problems, warnings, owners


def parse_assertion_ownership(text: str, *, plan_path: str = "") -> OwnershipReport:
    """解析 `### V-n:` 段的「断言归属」声明(契约 §6.13 的 P1~P8)。

    - 归属行形态:`**断言归属**: Change #1, Change #2`(行首粗体、无 bullet 前缀;
      bullet 形态对判据引擎不可见 ⇒ 不计入声明,只告警)。
    - **硬失败**(P3 值非法 / P4 Change 不存在 / P5 不在覆盖区间 / P6 同段重复 /
      P8 有声明但某个 V-n 缺声明 / 归属行落在 V-n 段外)抛 `TaskError`,
      `problems` 逐条指名到 `文件:行号`。
    - **非阻断告警**(P7 未被任何用例归属的 Change;P2 机器不可见的归属行)进
      `warnings`,不进 `problems`。
    - **opt-in**:制品内 0 条可见归属行 ⇒ 返回空 `owners`、不报错(行为与今天一致)。
    """
    problems, warnings, owners = _ownership_findings(text, plan_path=plan_path)
    if problems:
        raise TaskError(problems)
    return OwnershipReport(owners=owners, warnings=tuple(warnings))


#: 人工腿第②项的签名载体行(契约 §6.15):`> **已签断言归属**: Change #3 <- V-1`。
_SIGNED_ASSERTION_RE = re.compile(
    r"^\s*>\s*\*\*已签断言归属\*\*\s*[:：]\s*(?P<value>.*?)\s*$"
)

#: 载体行里的一对「Change 号 ← 用例 id」;分隔符接受 `<-`(规范)与 `→`。
_SIGNED_ASSERTION_PAIR_RE = re.compile(
    r"^Change\s*#\s*(?P<change>[0-9]+)\s*(?:<-|→)\s*(?P<case>V-[0-9]+)$"
)


def _case_id_sort_key(case_id: str) -> tuple[int, str]:
    """用例 id 的升序键:`V-2` 排在 `V-10` 之前(按数字,不是字典序)。"""
    digits = case_id[2:] if case_id.startswith("V-") else ""
    return (int(digits) if digits.isdigit() else 0, case_id)


def parse_signed_assertion_ownership(
    text: str,
) -> tuple[frozenset[tuple[int, str]], tuple[str, ...]]:
    """解析复审段里已签署的「断言归属」载体行 ⇒ (已签集合, 格式问题列表)。

    - 载体形态:`> **已签断言归属**: Change #3 <- V-1`;一行一对,多对以 `,` 分隔;
      分隔符接受 `<-`(规范)与 `→`;每段先 `strip` 再逐字匹配。
    - **只认复审段**内的行(正文里的同名字段行不算)——取段方式照第③项
      `checklists.signed_manual_rows`(`section_span` + `REVIEW_HEADING_KEY`)。
    - **不静默忽略**:格式非法的行逐条返回「未判」问题(带该行去掉前缀后的取值);
      同一条坏行里的合法项仍计入已签集合(合法项本身无歧义)。
    - **不抛异常**:复审段不存在 ⇒ 已签集合为空、问题为空。
    """
    lines = text.replace("\r\n", "\n").split("\n")
    span = section_span(lines, REVIEW_HEADING_KEY)
    body = lines[span[0] : span[1]] if span else []
    signed: set[tuple[int, str]] = set()
    problems: list[str] = []
    for line in body:
        matched = _SIGNED_ASSERTION_RE.match(line)
        if not matched:
            continue
        value = matched.group("value").strip()
        if not value:
            problems.append("人工腿未判:已签断言归属行格式非法()")
            continue
        malformed = False
        for part in value.split(","):
            item = part.strip().strip("`").strip()
            pair = _SIGNED_ASSERTION_PAIR_RE.match(item)
            if not pair:
                malformed = True
                continue
            signed.add((int(pair.group("change")), pair.group("case")))
        if malformed:
            problems.append(f"人工腿未判:已签断言归属行格式非法({value})")
    return frozenset(signed), tuple(problems)


def unsigned_assertion_owners(
    owners: dict[str, tuple[int, ...]],
    signed: frozenset[tuple[int, str]],
    change_no: int,
) -> tuple[str, ...]:
    """该 Change 应签而未签的用例 id(升序)。

    - 应签集合 = `{ case_id : change_no ∈ owners[case_id] }`(`owners` 由契约 §6.13
      的 `**断言归属**:` 声明机器派生,不新增人工填写)。
    - 已签集合按 (Change 号, 用例 id) 二元组比较;复审段署名不是人工时,调用方
      传空集(契约 §6.14 口径①)。
    - **opt-in**:`owners` 为空(制品内 0 条归属声明)⇒ 应签空集 ⇒ 返回空元组
      (不阻塞,与 §6.13 opt-in 一致)。
    """
    expected = [
        case_id for case_id, numbers in owners.items() if change_no in numbers
    ]
    signed_cases = {case_id for number, case_id in signed if number == change_no}
    pending = [case_id for case_id in expected if case_id not in signed_cases]
    return tuple(sorted(pending, key=_case_id_sort_key))


# --------------------------------------------------------------------------- 反向边(Change → 对应单元用例)


#: 反向边载体行(契约 §6.13 P9/P10):`**对应单元用例**: V-1`
#: (行首粗体、无 bullet 前缀 —— 与 `**断言归属**` 同一套可见性规则)。
_REVERSE_EDGE_RE = re.compile(r"^\*\*对应单元用例\*\*\s*[:：]\s*(?P<value>.*?)\s*$")

#: 带 bullet 前缀的反向边行(对机器判据不可见 ⇒ 不计入声明,只告警)。
_REVERSE_EDGE_BULLET_RE = re.compile(r"^[-*+]\s*\*\*对应单元用例\*\*")

#: 反向边取值的合法形态:`V-<数字>`。
_REVERSE_EDGE_VALUE_RE = re.compile(r"^V-[0-9]+$")


def _change_section_spans(text: str) -> list[tuple[int, int, int, int]]:
    """`### Change #n:` 段的边界 ⇒ (Change 号, 标题行号, 段结束行号, 标题层级)。

    段到下一个**同级或更高级**标题为止(与 `_v_section_spans` 同一套口径:
    `###` 段遇 `##` / `###` / `#` 结束,`####` 不结束;`####` 段遇
    `####` / `###` / `##` / `#` 结束)。
    """
    lines = text.splitlines()
    starts: list[tuple[int, int, int]] = []
    for index, line in enumerate(lines):
        matched = _CHANGE_HEADING_RE.match(line)
        if matched:
            level = len(line) - len(line.lstrip("#"))
            starts.append((index, int(matched.group(1)), level))
    spans: list[tuple[int, int, int, int]] = []
    for start, change_no, level in starts:
        end = len(lines)
        for follower in range(start + 1, len(lines)):
            heading = _HEADING_RE.match(lines[follower])
            if heading is not None and len(heading.group(1)) <= level:
                end = follower
                break
        spans.append((change_no, start, end, level))
    return spans


def _reverse_edge_findings(
    text: str,
    *,
    plan_path: str = "",
    owners: dict[str, tuple[int, ...]] | None = None,
) -> tuple[list[str], list[str], dict[int, str]]:
    """解析反向边「Change → 对应单元用例」并做 P9/P10 校验。

    返回 `(problems, warnings, mapping)`:

    - `problems`:硬失败(坏值 / 指向不存在的 Change / 指向不存在的用例 /
      与正向归属不一致 / 孤儿归属 / 同一 Change 被多个用例归属 / 编号不对齐 /
      半声明),逐条指名到 `文件:行号`。
    - `warnings`:机器不可见的行(bullet 前缀)—— 只提示、不阻断。
    - `mapping`:`{Change 号: 用例 id}`。

    **不抛异常** —— 挂载点(`parse_task_table`)把硬失败并进自己的 `problems`,
    由 `commands.py::_task_records` 转 UsageError ⇒ 退出码 2。

    **opt-in**:制品内 0 条**可见**反向边行 ⇒ 空 problems、空 mapping,
    P9/P10 完全不生效(旧制品行为与今天逐字一致、绝不阻断)。

    规则(契约 §6.13):

    - P9① 每个 `### Change #n:` 段恰有一条反向边,且其值 = 该 Change 的正向归属。
    - P9② 每个有「断言归属」声明的用例恰被一个 Change 指向(无孤儿归属)。
    - P9③ 同一个 Change 不得被两个用例归属(正向边自身冲突)。
    - P9④ 坏值 / 指向不存在的 Change / 指向不存在的用例 ⇒ 硬失败并指名原文。
    - P10 归属 `Change #n` 的用例必须恰是 `V-n`(编号对齐)。
    """
    lines = text.splitlines()
    problems: list[str] = []
    warnings: list[str] = []

    spans = _change_section_spans(text)
    section_of: dict[int, int] = {}  # 行号(0 基) → 所属 Change 号(取最内层的段)
    heading_line_of: dict[int, int] = {}  # Change 号 → `### Change #n:` 行号(0 基)
    for change_no, start, end, _level in spans:
        heading_line_of.setdefault(change_no, start)
        for index in range(start + 1, end):
            section_of[index] = change_no

    declarations: list[tuple[int, int | None, str]] = []
    for index, line in enumerate(lines):
        matched = _REVERSE_EDGE_RE.match(line)
        if matched is None:
            if _REVERSE_EDGE_BULLET_RE.match(line):
                warnings.append(
                    f"{_ownership_locator(plan_path, index + 1)} 的「对应单元用例」带 bullet 前缀,"
                    "对机器判据不可见(未计入声明)"
                )
            continue
        declarations.append((index + 1, section_of.get(index), matched.group("value")))

    if not declarations:
        # opt-in:制品内没有可见反向边 ⇒ P9/P10 完全不生效(旧制品零阻断)。
        return problems, warnings, {}

    if owners is None:
        _problems, _warnings, owners = _ownership_findings(text, plan_path=plan_path)

    case_ids = {case_id for case_id, _start, _end in _v_section_spans(text)}

    mapping: dict[int, str] = {}
    declared_changes: set[int] = set()
    line_of: dict[int, int] = {}  # Change 号 → 反向边行号
    for line_no, change_no, value in declarations:
        if change_no is None:
            problems.append(
                f"{_ownership_locator(plan_path, line_no)} 的「对应单元用例」不在任何 "
                "`### Change #n:` 段内(指向了不存在的 Change)"
            )
            continue
        declared_changes.add(change_no)
        if _REVERSE_EDGE_VALUE_RE.fullmatch(value) is None:
            problems.append(
                f"{_ownership_locator(plan_path, line_no)} 的「对应单元用例」取值 `{value}` 非法"
                "(必须是 `V-1` 形态)"
            )
            continue
        case_id = value
        if case_id not in case_ids:
            problems.append(
                f"{_ownership_locator(plan_path, line_no)} 的「对应单元用例」指名了不存在的用例 "
                f"`{case_id}`(Plan 里没有 `### {case_id}:` 条目)"
            )
            continue
        if change_no in mapping:
            problems.append(
                f"{_ownership_locator(plan_path, line_no)} 的 Change #{change_no} 有多条"
                f"「对应单元用例」声明(第 {line_of[change_no]} 行已声明)"
            )
            continue
        mapping[change_no] = case_id
        line_of[change_no] = line_no

    # P9① 每个 Change 段恰有一条反向边(半声明 ⇒ 硬失败并指名缺哪一行)。
    for change_no, start, _end, _level in spans:
        if change_no not in declared_changes:
            problems.append(
                f"{_ownership_locator(plan_path, start + 1)} 的 Change #{change_no} 缺少"
                "「对应单元用例」声明(制品内已出现反向边 ⇒ 每个 Change 都必须有)"
            )

    forward_owner: dict[int, list[str]] = {}
    for case_id, numbers in owners.items():
        for number in numbers:
            forward_owner.setdefault(number, []).append(case_id)

    # P9③ 同一个 Change 不得被两个用例归属(正向边自身冲突)。
    for number in sorted(forward_owner):
        cases = sorted(forward_owner[number])
        if len(cases) > 1:
            problems.append(
                f"Change #{number} 被多个用例归属{cases}(同一个 Change 不得被两个 V-n 归属)"
            )

    # P9① 反向边的值必须等于该 Change 的正向归属。
    for change_no in sorted(mapping):
        case_id = mapping[change_no]
        owners_of = sorted(forward_owner.get(change_no, []))
        if not owners_of:
            problems.append(
                f"{_ownership_locator(plan_path, line_of[change_no])} 的 Change #{change_no} "
                "没有正向归属(没有任何用例的「断言归属」声明它),却有「对应单元用例」声明"
            )
        elif case_id not in owners_of:
            problems.append(
                f"{_ownership_locator(plan_path, line_of[change_no])} 的 Change #{change_no} 的"
                f"「对应单元用例」是 `{case_id}`,但它的正向归属是 {owners_of}"
            )

    # P9② 每个有「断言归属」声明的用例恰被一个 Change 指向(无孤儿归属)。
    pointed: dict[str, list[int]] = {}
    for change_no, case_id in mapping.items():
        pointed.setdefault(case_id, []).append(change_no)
    for case_id in sorted(owners):
        targets = sorted(pointed.get(case_id, []))
        if not targets:
            problems.append(
                f"用例 `{case_id}` 有「断言归属」声明但没有任何 Change 指向它(孤儿归属)"
            )
        elif len(targets) > 1:
            problems.append(
                f"用例 `{case_id}` 被多个 Change 指向{targets}"
                "(每个有归属的用例恰被一个 Change 指向)"
            )

    # P10 编号对齐:归属 `Change #n` 的用例必须恰是 `V-n`。
    for case_id in sorted(owners):
        for number in sorted(owners[case_id]):
            expected = f"V-{number}"
            if case_id == expected:
                continue
            heading = heading_line_of.get(number)
            if heading is None:
                problems.append(
                    f"用例 `{case_id}` 归属 Change #{number},但 P10 要求编号对齐"
                    f"(`{expected}` ⇔ `Change #{number}`)"
                )
            else:
                problems.append(
                    f"{_ownership_locator(plan_path, heading + 1)} 的用例 `{case_id}` 归属 "
                    f"Change #{number},但 P10 要求编号对齐(`{expected}` ⇔ `Change #{number}`)"
                )

    return problems, warnings, mapping


def parse_change_unit_cases(text: str, *, plan_path: str = "") -> dict[int, str]:
    """反向边「Change → 对应单元用例」的读取函数(契约 §6.13 P9/P10)。

    - 载体形态:`**对应单元用例**: V-1`(行首粗体、无 bullet 前缀;与
      `**断言归属**` 同一套可见性规则 —— bullet 前缀对机器判据不可见)。
    - 返回 `{Change 号: 用例 id}`(键 = Change 号,值 = 用例 id)。
    - **硬失败**(坏值 / 指向不存在的 Change / 指向不存在的用例 / 与正向归属不一致 /
      孤儿归属 / 同一 Change 被多个用例归属 / 编号不对齐 / 半声明)抛 `TaskError`,
      `problems` 逐条指名到 `文件:行号`。
    - **opt-in**:制品内 0 条可见反向边行 ⇒ 返回空映射、不报错(旧制品零阻断)。
    """
    _own_problems, _own_warnings, owners = _ownership_findings(
        text, plan_path=plan_path
    )
    problems, _warnings, mapping = _reverse_edge_findings(
        text, plan_path=plan_path, owners=owners
    )
    if problems:
        raise TaskError(problems)
    return mapping


# --------------------------------------------------------------------------- 状态机


def check_transition(current: str, target: str) -> None:
    """状态迁移合法性:目标态的允许前驱集合必须含当前态。"""
    source = _canonical_state(current, context="状态迁移的当前态")
    destination = _canonical_state(target, context="状态迁移的目标态")
    allowed = ALLOWED_PREDECESSORS.get(destination)
    if allowed is None:
        raise TaskError(
            [
                f"状态迁移的目标态 `{destination}` 不在任务状态词表内"
                f"(合法状态: {list(TASK_STATES)})"
            ]
        )
    if source not in allowed:
        raise TaskError(
            [
                f"任务状态迁移非法: 当前态 `{source}` → 目标态 `{destination}`;"
                f"目标态 `{destination}` 的允许前驱集合 = {list(allowed)}"
            ]
        )


# --------------------------------------------------------------------------- 派发谓词


def split_write_set(raw: str) -> tuple[str, ...]:
    """写集切分(IF-2 的公开面;实现住在叶子模块 `lib.paths`)。

    「文件路径」一格里可能写多个路径(`a.py, b.py`);切分口径:
    按 `[,，、;；]` 切分 → 去首尾空白 → 去空项 → **保序去重**。
    `commands.py` 与 `brief.py` 都必须用同一份口径,避免各写一份实现。
    """
    return paths_mod.split_write_set(raw)


def _write_set(task: TaskRecord) -> tuple[str, ...]:
    """任务的写集(切分口径委派 `split_write_set`)。"""
    return split_write_set(task.file_path)


def _by_row(tasks: tuple[TaskRecord, ...]) -> dict[int, TaskRecord]:
    return {task.row_no: task for task in tasks}


def _base_reasons(
    tasks: tuple[TaskRecord, ...],
    task: TaskRecord,
    *,
    layer_state: str,
    occupied_write_sets: tuple[tuple[str, ...], ...],
) -> list[DispatchReason]:
    """派发谓词 5 合取里各分���的否决理由(不含并发上限)。"""
    reasons: list[DispatchReason] = []

    if layer_state != "Ready":
        reasons.append(
            DispatchReason(
                REASON_LAYER_NOT_READY,
                f"层状态为 `{layer_state}`,未到 `Ready`,本任务不派发",
            )
        )

    if task.state != "Todo":
        reasons.append(
            DispatchReason(
                REASON_STATE_NOT_TODO,
                f"任务状态为 `{task.state}`,不是 `Todo`,本任务不派发",
            )
        )

    by_row = _by_row(tasks)
    for dep_row in task.deps:
        dependency = by_row.get(dep_row)
        if dependency is None:
            reasons.append(
                DispatchReason(
                    REASON_DEPENDENCY_NOT_DONE,
                    f"任务 {task.task_id}(第 {task.row_no} 行)的依赖任务(第 {dep_row} 行)"
                    f"在本 Plan 里不存在,无法确认完成",
                )
            )
            continue
        if dependency.state != "Done":
            reasons.append(
                DispatchReason(
                    REASON_DEPENDENCY_NOT_DONE,
                    f"任务 {task.task_id}(第 {task.row_no} 行)的依赖任务 "
                    f"{dependency.task_id}(第 {dependency.row_no} 行)当前状态为 "
                    f"`{dependency.state}`,未到 `Done`",
                )
            )

    if task.group:
        for sibling in tasks:
            if sibling.task_id == task.task_id:
                continue
            if sibling.group == task.group and sibling.state in ("Doing", "Done"):
                reasons.append(
                    DispatchReason(
                        REASON_GROUP_OCCUPIED,
                        f"任务 {task.task_id}(第 {task.row_no} 行)的同提交组 "
                        f"`{task.group}` 已被任务 {sibling.task_id}(第 {sibling.row_no} 行,"
                        f"状态 `{sibling.state}`)占用",
                    )
                )
                break

    write_set = _write_set(task)
    for entry in occupied_write_sets:
        if not entry:
            continue
        occupier = entry[0]
        paths = entry[1:] if len(entry) > 1 else entry
        clash = [path for path in write_set if path in paths]
        if clash:
            reasons.append(
                DispatchReason(
                    REASON_WRITE_SET_CONFLICT,
                    f"任务 {task.task_id}(第 {task.row_no} 行)的写集文件 {clash} "
                    f"已被任务 {occupier} 占用",
                )
            )
            break

    return reasons


def evaluate_dispatchable(
    tasks: tuple[TaskRecord, ...],
    task: TaskRecord,
    *,
    layer_state: str,
    occupied_write_sets: tuple[tuple[str, ...], ...] = (),
    max_concurrency: int | None = None,
) -> tuple[bool, tuple[DispatchReason, ...]]:
    """派发谓词(唯一资格函数)。

    5 个合取:层状态 == `Ready` ∧ 任务状态 == `Todo` ∧ 依赖全 `Done` ∧
    同提交组内无 `Doing`/`Done` 兄弟 ∧ 写集与占用写集不相交。

    `max_concurrency` 只影响**本轮取几个**:被挡下的任务仍然是
    `dispatchable=true`,只是理由里追加一条 `concurrency_limit`。
    """
    reasons = _base_reasons(
        tasks, task, layer_state=layer_state, occupied_write_sets=occupied_write_sets
    )
    dispatchable = not reasons

    if dispatchable and max_concurrency is not None:
        eligible = [
            other
            for other in sorted(tasks, key=lambda item: item.table_index)
            if not _base_reasons(
                tasks,
                other,
                layer_state=layer_state,
                occupied_write_sets=occupied_write_sets,
            )
        ]
        rank = next(
            (index for index, other in enumerate(eligible) if other.task_id == task.task_id),
            None,
        )
        if rank is not None and rank >= max_concurrency:
            reasons.append(
                DispatchReason(
                    REASON_CONCURRENCY_LIMIT,
                    f"本轮并发上限 {max_concurrency},本任务未进入本轮派发单",
                )
            )

    return dispatchable, tuple(reasons)


# --------------------------------------------------------------------------- 派发单


def build_dispatch_plan(
    tasks: tuple[TaskRecord, ...],
    *,
    layer_state: str,
    max_concurrency: int | None = None,
    occupied_write_sets: tuple[tuple[str, ...], ...] = (),
    brief_renderer=None,
) -> tuple[dict, ...]:
    """生成派发单(纯派生视图,**不落盘**)。

    - 排序键 = 表行序(`table_index`)升序;`order` 从 1 连续无空洞。
    - 默认不限流;`max_concurrency` 只影响本轮取几个。
    - 同样输入 ⇒ 逐字节相同的派发单(无时间戳 / 绝对路径 / 随机值)。
    """
    ordered = tuple(sorted(tasks, key=lambda item: item.table_index))
    eligible = [
        task
        for task in ordered
        if evaluate_dispatchable(
            ordered,
            task,
            layer_state=layer_state,
            occupied_write_sets=occupied_write_sets,
        )[0]
    ]
    limit = len(eligible) if max_concurrency is None else max(0, min(len(eligible), max_concurrency))
    taken = eligible[:limit]

    if brief_renderer is None:
        # 延迟导入:brief 由 B lane 提供,模块顶层不得依赖它。
        from lib.brief import render_brief

        brief_renderer = render_brief

    by_row = _by_row(ordered)
    records: list[dict] = []
    for order, task in enumerate(taken, start=1):
        brief = brief_renderer(
            task, plan_path=task.plan_path, workspace_root=WORKSPACE_ROOT
        )
        records.append(
            {
                "task_id": task.task_id,
                "order": order,
                "write_set": list(_write_set(task)),
                "group": task.group,
                "deps": [by_row[dep].task_id for dep in task.deps],
                "workspace_root": WORKSPACE_ROOT,
                "brief": brief,
                "brief_sha256": sha256_text(brief),
                "covering_cases": list(task.covering_cases),
                "criteria_items": list(task.criteria_items),
            }
        )
    return tuple(records)
