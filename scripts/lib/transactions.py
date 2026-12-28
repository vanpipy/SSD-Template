#!/usr/bin/env python3
"""Append-only transaction records and derived input states.

A transaction lives entirely under ``transaction/``.  One file is one message in
one direction; the numeric index is shared by both directions and is never
reused.  This module only parses and validates records.  ``append_transaction``
is the single write path: it allocates the next index with an exclusive create
and never rewrites an existing file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date as date_cls
from datetime import datetime
from pathlib import Path
from typing import Iterable

from . import taskboard as taskboard_mod

RECORD_NAME_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)-"
    r"(?P<index>\d{2,})-(?P<direction>in|out)\.md$"
)
TRANSACTION_ID_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)$"
)
RECORD_ID_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)-"
    r"(?P<index>\d{2,})-(?P<direction>in|out)$"
)
META_RE = re.compile(r"^>\s+\*\*(?P<key>[^*]+)\*\*\s*[:：]\s*(?P<value>.*?)\s*$")
TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2}|Z)$")
TASK_REF_RE = taskboard_mod.TASK_REF_RE

META_KEYS = ("方向", "类型", "时间", "回复", "引用", "任务", "结果")
KINDS_BY_DIRECTION = {
    "in": ("request", "feedback", "withdraw"),
    "out": ("reply", "need-info", "dispatch", "continue", "close"),
}
STATES = ("Open", "Pending", "Progressing", "Withdrawing", "Closed")
OUTCOMES = ("converted", "answered", "no-change", "rejected", "duplicate", "withdrawn")
TERMINAL_TASK_STATES = ("Done", "Dropped")


class TransactionError(ValueError):
    """A record or history violates the transaction contract."""

    def __init__(self, problems: list[str] | str) -> None:
        if isinstance(problems, str):
            problems = [problems]
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


class TransactionUsageError(TransactionError):
    """The caller supplied an impossible command, not an invalid record."""


@dataclass(frozen=True)
class TransactionRecord:
    path: str
    transaction_id: str
    record_id: str
    date: str
    slug: str
    index: int
    direction: str
    kind: str
    time: str
    reply_to: str | None
    refs: tuple[str, ...]
    tasks: tuple[str, ...]
    outcome: str | None
    body: str


@dataclass(frozen=True)
class TransactionView:
    transaction_id: str
    records: tuple[TransactionRecord, ...]
    state: str
    outcome: str | None
    tasks: tuple[str, ...]

    @property
    def last(self) -> TransactionRecord:
        return self.records[-1]


@dataclass
class ValidationResult:
    enabled: bool
    records: list[TransactionRecord]
    views: dict[str, TransactionView]
    problems: list[str]

    @property
    def ok(self) -> bool:
        return not self.problems


def _split_values(raw: str, label: str, where: str) -> tuple[str, ...]:
    values = [part.strip() for part in re.split(r"[,，]", raw) if part.strip()]
    if not values:
        raise TransactionError(f"{where}: `{label}` 不能为空")
    return tuple(dict.fromkeys(values))


def _parse_date(value: str, where: str) -> str:
    try:
        date_cls.fromisoformat(value)
    except ValueError as exc:
        raise TransactionError(f"{where}: 日期不存在: {value}") from exc
    return value


def _validate_relative_ref(root: Path, ref: str, where: str) -> None:
    if "\\" in ref or ref.startswith("/") or re.match(r"^[A-Za-z]:", ref):
        raise TransactionError(f"{where}: 引用必须是仓库相对 POSIX 路径: {ref}")
    path_part = ref.split("#", 1)[0]
    if not path_part or ".." in path_part.split("/"):
        raise TransactionError(f"{where}: 引用路径非法: {ref}")
    if not (root / path_part).exists():
        raise TransactionError(f"{where}: 引用不存在: {ref}")


def _task_views(root: Path) -> dict:
    try:
        return taskboard_mod.load_repository(root).views
    except (OSError, UnicodeError) as exc:
        raise TransactionError(f"无法读取任务账本: {exc}") from exc


def _validate_task_ref(root: Path, raw: str, where: str) -> None:
    matched = TASK_REF_RE.fullmatch(raw)
    if not matched:
        raise TransactionError(
            f"{where}: 任务引用应为 `task/{{transaction-id}}/T-{{名称}}.md`: {raw}"
        )
    path = root / raw
    if not path.is_file():
        raise TransactionError(f"{where}: 任务不存在: {raw}")
    try:
        record = taskboard_mod.parse_task(root, raw)
    except taskboard_mod.TaskError as exc:
        raise TransactionError([f"{where}: 任务记录无效: {raw}", *exc.problems]) from exc
    if record.transaction_id != matched.group("tx"):
        raise TransactionError(f"{where}: 任务所属事务目录与引用不一致: {raw}")

def parse_record(
    path: Path,
    root: Path,
    *,
    text: str | None = None,
) -> TransactionRecord:
    """Parse one record whose filename already matches ``RECORD_NAME_RE``."""
    rel = path.relative_to(root).as_posix() if path.is_absolute() else path.as_posix()
    matched = RECORD_NAME_RE.fullmatch(path.name)
    if not matched:
        raise TransactionError(
            "记录文件名应为 {YYYY-MM-DD}-{name}-{NN}-{in|out}.md: " + rel
        )
    date = _parse_date(matched.group("date"), rel)
    slug = matched.group("slug")
    index = int(matched.group("index"))
    if index < 1:
        raise TransactionError(f"{rel}: 序号必须 >= 1")
    filename_direction = matched.group("direction")
    transaction_id = f"{date}-{slug}"
    if text is None:
        try:
            # 按字节解码,避免文本模式的通用换行把 CRLF 悄悄归一成 LF。
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeError) as exc:
            raise TransactionError(f"{rel}: 无法读取: {exc}") from exc
    if "\r" in text:
        raise TransactionError(f"{rel}: 只接受 LF 行尾")
    lines = text.split("\n")

    nonempty = [i for i, line in enumerate(lines) if line.strip()]
    if not nonempty or not lines[nonempty[0]].startswith("# "):
        raise TransactionError(f"{rel}: 首行应为一级标题 `# ...`")
    heading_at = first_h2 = None
    for i, line in enumerate(lines):
        if line.startswith("## "):
            first_h2 = i
            break
    if first_h2 is None or lines[first_h2].strip() != "## 内容":
        raise TransactionError(f"{rel}: 缺少 `## 内容` 段")
    heading_at = nonempty[0]
    if first_h2 < heading_at:
        raise TransactionError(f"{rel}: `## 内容` 之前缺少一级标题")

    meta: dict[str, str] = {}
    for i in range(heading_at + 1, first_h2):
        raw = lines[i]
        if not raw.strip():
            continue
        m = META_RE.fullmatch(raw)
        if not m:
            raise TransactionError(f"{rel}:{i + 1}: 头部只允许 `> **字段**: 值` 元数据行")
        key = m.group("key").strip()
        if key not in META_KEYS:
            raise TransactionError(f"{rel}:{i + 1}: 未知字段 `{key}`")
        if key in meta:
            raise TransactionError(f"{rel}:{i + 1}: 字段 `{key}` 重复")
        value = m.group("value").strip()
        if not value:
            raise TransactionError(f"{rel}:{i + 1}: 字段 `{key}` 不能为空")
        meta[key] = value

    for required in ("方向", "类型", "时间"):
        if required not in meta:
            raise TransactionError(f"{rel}: 缺少必填字段 `{required}`")
    direction = meta["方向"]
    if direction not in KINDS_BY_DIRECTION:
        raise TransactionError(f"{rel}: 方向只能是 in 或 out: {direction}")
    if direction != filename_direction:
        raise TransactionError(
            f"{rel}: 文件名方向 `{filename_direction}` 与字段 `{direction}` 不一致"
        )
    kind = meta["类型"]
    if kind not in KINDS_BY_DIRECTION[direction]:
        raise TransactionError(
            f"{rel}: 方向 {direction} 不接受类型 `{kind}`；可选 "
            + " / ".join(KINDS_BY_DIRECTION[direction])
        )
    when = meta["时间"]
    if not TIME_RE.fullmatch(when):
        raise TransactionError(f"{rel}: 时间应为带时区的 ISO-8601（YYYY-MM-DDTHH:MM:SS+08:00）")
    try:
        parsed_time = datetime.fromisoformat(when.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TransactionError(f"{rel}: 时间无效: {when}") from exc
    if parsed_time.tzinfo is None:
        raise TransactionError(f"{rel}: 时间必须带时区: {when}")

    reply_to = meta.get("回复")
    if direction == "out" and reply_to is None:
        raise TransactionError(f"{rel}: out 记录必须用 `回复` 指明所回复的记录")
    if reply_to is not None:
        if not RECORD_ID_RE.fullmatch(reply_to):
            raise TransactionError(f"{rel}: `回复` 应为同 transaction 的记录 id（无 .md）: {reply_to}")

    refs: tuple[str, ...] = ()
    if "引用" in meta:
        refs = _split_values(meta["引用"], "引用", rel)
        for ref in refs:
            _validate_relative_ref(root, ref, rel)

    task_refs: tuple[str, ...] = ()
    if "任务" in meta:
        task_refs = _split_values(meta["任务"], "任务", rel)
        for task_ref in task_refs:
            _validate_task_ref(root, task_ref, rel)
    if task_refs and not (direction == "out" and kind in ("dispatch", "continue")):
        raise TransactionError(
            f"{rel}: `任务` 只允许 out/dispatch 或 out/continue；此记录不应写 `任务`"
        )
    if kind in ("dispatch", "continue") and not task_refs:
        raise TransactionError(f"{rel}: out/{kind} 必须用 `任务` 指向本次派发的任务")

    outcome = meta.get("结果")
    if kind == "close":
        if outcome is None:
            raise TransactionError(f"{rel}: out/close 必须写 `结果`")
        if outcome not in OUTCOMES:
            raise TransactionError(
                f"{rel}: 结果只能是 {' / '.join(OUTCOMES)}: {outcome}"
            )
        if outcome == "converted" and not refs:
            raise TransactionError(f"{rel}: 结果 converted 必须用 `引用` 指向实际制品")
    elif outcome is not None:
        raise TransactionError(f"{rel}: 只有 out/close 可以写 `结果`")
    if task_refs and not (direction == "out" and kind in ("dispatch", "continue")):
        raise TransactionError(
            f"{rel}: 只有 out/dispatch 或 out/continue 可以写 `任务`；任务只能由系统派发纳入事务"
        )

    body = "\n".join(lines[first_h2 + 1 :]).strip()
    if not body:
        raise TransactionError(f"{rel}: `## 内容` 不能为空")

    record_id = path.name[: -len(".md")]
    return TransactionRecord(
        path=rel,
        transaction_id=transaction_id,
        record_id=record_id,
        date=date,
        slug=slug,
        index=index,
        direction=direction,
        kind=kind,
        time=when,
        reply_to=reply_to,
        refs=refs,
        tasks=task_refs,
        outcome=outcome,
        body=body,
    )


def validate_history(
    root: Path,
    records: Iterable[TransactionRecord],
) -> TransactionView:
    """Validate one transaction's ordered history and derive its state."""
    ordered = sorted(records, key=lambda rec: rec.index)
    if not ordered:
        raise TransactionError("transaction 没有记录")
    txid = ordered[0].transaction_id
    problems: list[str] = []
    seen_index: dict[int, TransactionRecord] = {}
    by_id: dict[str, TransactionRecord] = {}
    for rec in ordered:
        if rec.transaction_id != txid:
            problems.append(f"{rec.path}: transaction id `{rec.transaction_id}` 与 `{txid}` 不一致")
        if rec.index in seen_index:
            problems.append(
                f"{rec.path}: 序号 {rec.index} 与 {seen_index[rec.index].path} 重复；序号在 in/out 间共享且不可复用"
            )
        else:
            seen_index[rec.index] = rec
        by_id[rec.record_id] = rec
    if problems:
        raise TransactionError(problems)

    task_views = _task_views(root)
    all_tasks: list[str] = []
    state: str | None = None
    outcome: str | None = None
    for position, rec in enumerate(ordered):
        where = rec.path
        if rec.reply_to is not None:
            target = by_id.get(rec.reply_to)
            if target is None:
                problems.append(f"{where}: `回复` 指向不存在的记录: {rec.reply_to}")
            elif target.index >= rec.index:
                problems.append(
                    f"{where}: `回复` 必须指向序号更小的记录: {rec.reply_to} (#{target.index})"
                )
        if position == 0 and rec.direction == "out":
            problems.append(f"{where}: 第一条记录必须是 in；系统输出不能先于外部输入")
        if rec.direction == "out" and state == "Closed":
            problems.append(f"{where}: 已 Closed 后只能追加 in（重新打开）；不能再写 out")
        if rec.direction == "out" and state == "Withdrawing":
            if rec.kind != "close" or rec.outcome != "withdrawn":
                problems.append(
                    f"{where}: 已 Withdrawing，只允许追加 out/close（结果 withdrawn）"
                )
        if position == 0 and rec.kind == "withdraw":
            problems.append(f"{where}: 第一条记录不能是 withdraw")
        if rec.direction == "in" and rec.kind == "withdraw" and state in ("Closed", "Withdrawing"):
            problems.append(f"{where}: transaction 已 {state}，不能再 withdraw")

        if rec.kind == "close":
            if state == "Withdrawing":
                if rec.outcome != "withdrawn":
                    problems.append(f"{where}: 撤回中的 transaction 只能以 withdrawn 结案")
            elif rec.outcome == "withdrawn":
                problems.append(f"{where}: 只有先追加 in/withdraw 才能以 withdrawn 结案")
            related = list(dict.fromkeys([*all_tasks, *rec.tasks]))
            for task_ref in related:
                task_view = task_views.get(task_ref)
                if task_view is None:
                    problems.append(f"{where}: 关联任务不存在: {task_ref}")
                elif task_view.state not in TERMINAL_TASK_STATES:
                    problems.append(
                        f"{where}: 收口前关联任务必须为 Done 或 Dropped；"
                        f"{task_ref} 当前为 {task_view.state}"
                    )
        all_tasks.extend(rec.tasks)

        if rec.direction == "in":
            if rec.kind == "withdraw":
                state = "Withdrawing"
                outcome = None
            else:
                state = "Open"
                outcome = None
        elif rec.kind in ("reply", "need-info"):
            state = "Pending"
            outcome = None
        elif rec.kind in ("dispatch", "continue"):
            state = "Progressing"
            outcome = None
        elif rec.kind == "close":
            state = "Closed"
            outcome = rec.outcome

    if problems:
        raise TransactionError(problems)
    assert state is not None
    return TransactionView(
        transaction_id=txid,
        records=tuple(ordered),
        state=state,
        outcome=outcome,
        tasks=tuple(dict.fromkeys(all_tasks)),
    )


def _record_entries(txdir: Path) -> list[Path]:
    return sorted(txdir.rglob("*.md"))


def validate_repository(root: Path) -> ValidationResult:
    """Validate every record under ``transaction/`` (absent directory is allowed)."""
    txdir = root / "transaction"
    if not txdir.is_dir():
        return ValidationResult(False, [], {}, [])
    problems: list[str] = []
    grouped: dict[str, list[TransactionRecord]] = {}
    records: list[TransactionRecord] = []
    for path in _record_entries(txdir):
        rel = path.relative_to(root).as_posix()
        if path.parent == txdir and path.name == "README.md":
            continue
        if path.parent != txdir:
            problems.append(f"{rel}: transaction/ 只允许扁平记录与 README.md，不允许子目录")
            continue
        if not RECORD_NAME_RE.fullmatch(path.name):
            problems.append(rel + ": 文件名应为 {YYYY-MM-DD}-{name}-{NN}-{in|out}.md")
            continue
        try:
            record = parse_record(path, root)
        except TransactionError as exc:
            problems.extend(f"{rel}: {item}" if not item.startswith(rel) else item for item in exc.problems)
            continue
        records.append(record)
        grouped.setdefault(record.transaction_id, []).append(record)

    views: dict[str, TransactionView] = {}
    for txid in sorted(grouped):
        try:
            views[txid] = validate_history(root, grouped[txid])
        except TransactionError as exc:
            problems.extend(exc.problems)
    return ValidationResult(True, records, views, problems)


def _format_time(value: str | None) -> str:
    if value is None:
        return datetime.now().astimezone().replace(microsecond=0).isoformat()
    if not TIME_RE.fullmatch(value):
        raise TransactionUsageError("--at 应为带时区的 ISO-8601（YYYY-MM-DDTHH:MM:SS+08:00）")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TransactionUsageError(f"--at 时间无效: {value}") from exc
    if parsed.tzinfo is None:
        raise TransactionUsageError("--at 必须带时区")
    return value


def _split_option(raw: str | None) -> tuple[str, ...]:
    if raw is None:
        return ()
    return tuple(part.strip() for part in re.split(r"[,，]", raw) if part.strip())


def append_transaction(
    root: Path,
    transaction_id: str,
    *,
    direction: str,
    kind: str,
    body: str,
    reply_to: str | None = None,
    refs: str | tuple[str, ...] | None = None,
    tasks: str | tuple[str, ...] | None = None,
    outcome: str | None = None,
    at: str | None = None,
) -> tuple[Path, TransactionView]:
    """Append one validated record using O_EXCL; never modifies old records."""
    id_match = TRANSACTION_ID_RE.fullmatch(transaction_id)
    if not id_match:
        raise TransactionUsageError(
            "transaction id 应为 `{YYYY-MM-DD}-{小写连字符名}`: " + transaction_id
        )
    _parse_date(id_match.group("date"), "transaction id")
    if direction not in KINDS_BY_DIRECTION:
        raise TransactionUsageError("--direction 只能是 in 或 out")
    if kind not in KINDS_BY_DIRECTION[direction]:
        raise TransactionUsageError(
            f"方向 {direction} 不接受 --kind {kind}；可选 "
            + " / ".join(KINDS_BY_DIRECTION[direction])
        )
    if not body or not body.strip():
        raise TransactionUsageError("记录内容不能为空（--text 或标准输入）")
    normalized_body = body.replace("\r\n", "\n").replace("\r", "\n").strip()
    when = _format_time(at)
    refs_tuple = _split_option(refs) if isinstance(refs, str) or refs is None else tuple(refs)
    tasks_tuple = _split_option(tasks) if isinstance(tasks, str) or tasks is None else tuple(tasks)
    if reply_to == "":
        reply_to = None
    if outcome == "":
        outcome = None

    txdir = root / "transaction"
    txdir.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        result = validate_repository(root)
        if result.problems:
            raise TransactionError(["现有 transaction 无效，拒绝追加：", *result.problems])
        existing = result.views.get(transaction_id)
        if existing is None:
            if direction != "in" or kind not in ("request", "feedback"):
                raise TransactionError("新 transaction 的第一条记录必须是 in/request 或 in/feedback")
            index = 1
        else:
            index = max(rec.index for rec in existing.records) + 1
        filename = f"{transaction_id}-{index:02d}-{direction}.md"
        path = txdir / filename
        rel_path = path.relative_to(root)
        meta_lines = [
            f"> **方向**: {direction}",
            f"> **类型**: {kind}",
            f"> **时间**: {when}",
        ]
        if reply_to:
            meta_lines.append(f"> **回复**: {reply_to}")
        if refs_tuple:
            meta_lines.append(f"> **引用**: {', '.join(refs_tuple)}")
        if tasks_tuple:
            meta_lines.append(f"> **任务**: {', '.join(tasks_tuple)}")
        if outcome:
            meta_lines.append(f"> **结果**: {outcome}")
        text = (
            f"# Transaction {transaction_id} #{index:02d} {direction}\n\n"
            + "\n".join(meta_lines)
            + "\n\n## 内容\n\n"
            + normalized_body
            + "\n"
        )
        candidate = parse_record(rel_path, root, text=text)
        combined = [*(existing.records if existing else ()), candidate]
        new_view = validate_history(root, combined)
        _validate_dispatch_transition(root, existing, new_view)
        try:
            stream = path.open("x", encoding="utf-8", newline="\n")
        except FileExistsError:
            continue
        try:
            stream.write(text)
        except BaseException:
            stream.close()
            path.unlink(missing_ok=True)
            raise
        stream.close()
        return path, new_view
    raise TransactionError("无法分配序号：并发追加持续冲突，请重试")


def _validate_dispatch_transition(
    root: Path, existing: TransactionView | None, new_view: TransactionView
) -> None:
    """针对“此刻追加”的派发规则：终态任务不再派发，依赖在本次派发内闭合。

    这些规则不能放进 validate_history：历史里的 dispatch 记录引用到的任务，
    今天当然可能已经 Done。它们只在追加派发记录时检查。
    """
    candidate = new_view.records[-1]
    if candidate.direction == "out" and candidate.kind in ("dispatch", "continue"):
        if existing is not None and existing.state in ("Withdrawing", "Closed"):
            raise TransactionError(
                [f"{candidate.path}: transaction 已 {existing.state}，不能再派发或继续任务"]
            )
        task_repo = taskboard_mod.load_repository(root)
        if task_repo.problems:
            raise TransactionError(["任务定义或事件账本无效，拒绝派发：", *task_repo.problems])
        already = set(existing.tasks) if existing is not None else set()
        batch = list(candidate.tasks)
        problems: list[str] = []
        for task_ref in batch:
            view = task_repo.views.get(task_ref)
            if view is None:
                problems.append(f"{candidate.path}: 任务不存在: {task_ref}")
                continue
            if view.state in TERMINAL_TASK_STATES:
                problems.append(
                    f"{candidate.path}: 任务已处于终态 {view.state}，不能再作为待做工作派发: {task_ref}"
                )
            if view.record.transaction_id != new_view.transaction_id:
                problems.append(f"{candidate.path}: 任务不属于本事务: {task_ref}")
            for dep in view.record.depends_on:
                dep_view = task_repo.views.get(dep)
                if dep_view is None or dep_view.record.transaction_id != new_view.transaction_id:
                    problems.append(f"{candidate.path}: 依赖必须属于同一事务: {task_ref} -> {dep}")
                elif dep_view.state == "Dropped":
                    problems.append(f"{candidate.path}: 依赖已 Dropped，任务无法完成: {task_ref} -> {dep}")
                elif dep_view.state != "Done" and dep not in batch and dep not in already:
                    problems.append(
                        f"{candidate.path}: {task_ref} 的依赖 {dep} 尚未完成，也未纳入本事务的派发"
                    )
        if problems:
            raise TransactionError(problems)
