"""任务记录与任务事件账本（Task records + append-only task event ledger）。

设计要点（契约唯一真源是 WORKFLOW.md，这里只做机器执行）：

- 任务文件（task/{transaction-id}/{task-id}.md）只定义工作：不做状态记录。
- 任务状态与尝试来自追加账本 `.swarm/runtime/task-events.jsonl`，由事件回放派生：
  生命周期只有 Open -> Done（accept）或 Open -> Dropped（drop）；
  重试产生新的 attempt。attempt 状态 Running -> Submitted -> Accepted / Rejected，
  或 Running -> Abandoned / Cancelled；Submitted 在对任务验收前仍占用写集。
- 没有单独的 status 文件；本模块不写任务文件。
- 仅用标准库。
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

TASK_ROOT = "task"
LEDGER_REL = ".swarm/runtime/task-events.jsonl"
LOCK_REL = ".swarm/runtime/task-events.lock"
TASK_REF_RE = re.compile(r"^task/(?P<tx>[^/\s]+)/(?P<task_id>T-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\.md$")
TX_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")
ACTOR_RE = re.compile(r"^(?:agent|human):[A-Za-z0-9._-]+$")
META_RE = re.compile(r"^> \*\*(?P<key>[^*]+)\*\*:\s*(?P<value>.+?)\s*$")
META_KEYS = ("事务", "来源", "目的", "输入", "产出", "完成条件", "依赖", "写集")
REQUIRED_META = ("事务", "来源", "目的", "完成条件")
LIST_META = ("输入", "产出", "依赖", "写集")
EVENTS = ("claim", "submit", "accept", "reject", "abandon", "drop", "block", "unblock")
ATTEMPT_EVENTS = ("claim", "submit", "accept", "reject", "abandon")
LIVE_ATTEMPT = ("Running", "Submitted")
TERMINAL_TASK_STATES = ("Done", "Dropped")
REASON_KEY = {
    "claim": None,
    "submit": "evidence",
    "accept": "evidence",
    "reject": "reason",
    "abandon": "reason",
    "drop": "reason",
    "block": "reason",
    "unblock": "evidence",
}
STALL_DEFAULT_SECONDS = 24 * 3600


class TaskError(ValueError):
    """任务记录或事件账本校验失败（退出码 1）。"""

    def __init__(self, problems: str | list[str]):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("; ".join(self.problems))


class TaskUsageError(TaskError):
    """调用方式错误（退出码 2）。"""


# ---------------------------------------------------------------------------
# 路径与写集
# ---------------------------------------------------------------------------


def is_repo_path(value: str) -> bool:
    if not value or "\\" in value or value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        return False
    return ".." not in value.split("/") and "//" not in value


def _is_glob(value: str) -> bool:
    return any(ch in value for ch in "*?[")


def _literal_prefix(pattern: str) -> str:
    parts: list[str] = []
    for segment in pattern.split("/"):
        if _is_glob(segment):
            break
        parts.append(segment)
    return "/".join(parts)


def write_specs_overlap(left: str, right: str) -> bool:
    """保守判定两条写集是否会写到同一个文件（宁可多报冲突）。"""
    if left == right:
        return True
    a, b = _literal_prefix(left), _literal_prefix(right)
    if not a or not b:
        return True
    if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
        return True
    return False


def write_sets_overlap(left: tuple[str, ...], right: tuple[str, ...]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for a in left:
        for b in right:
            if write_specs_overlap(a, b):
                hits.append((a, b))
    return hits


# ---------------------------------------------------------------------------
# 任务记录
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TaskRecord:
    path: str
    task_id: str
    transaction_id: str
    title: str
    purpose: str
    origin: str
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    done_when: str = ""
    depends_on: tuple[str, ...] = ()
    write_set: tuple[str, ...] = ()
    digest: str = ""


def _split(value: str) -> tuple[str, ...]:
    parts = [part.strip() for part in re.split(r"[,，]", value) if part.strip()]
    return tuple(dict.fromkeys(parts))


def digest_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def parse_task(root: Path, rel: str) -> TaskRecord:
    matched = TASK_REF_RE.fullmatch(rel)
    if not matched:
        raise TaskError(f"{rel}: 任务文件必须位于 task/{{transaction-id}}/T-{{名称}}.md")
    path = root / rel
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise TaskError(f"{rel}: 无法读取: {exc}") from exc
    if "\r" in text:
        raise TaskError(f"{rel}: 只接受 LF 行尾")
    lines = text.split("\n")
    nonempty = [i for i, line in enumerate(lines) if line.strip()]
    if not nonempty or not lines[nonempty[0]].startswith("# "):
        raise TaskError(f"{rel}: 首行应为一级标题 `# ...`")
    heading = lines[nonempty[0]][2:].strip()
    task_id = matched.group("task_id")
    transaction_id = matched.group("tx")
    if not TX_ID_RE.fullmatch(transaction_id):
        raise TaskError(f"{rel}: 所属目录名应为 transaction id（{{YYYY-MM-DD}}-{{name}}）")
    title = heading
    if heading.startswith(task_id):
        title = heading[len(task_id):].strip(" ：:—-") or heading
    if not title:
        raise TaskError(f"{rel}: 标题不能为空")

    try:
        first_h2 = next(i for i, line in enumerate(lines) if line.startswith("## "))
    except StopIteration:
        first_h2 = len(lines)
    meta: dict[str, str] = {}
    for i in range(nonempty[0] + 1, first_h2):
        raw_line = lines[i]
        if not raw_line.strip():
            continue
        m = META_RE.fullmatch(raw_line)
        if not m:
            raise TaskError(f"{rel}:{i + 1}: 头部只允许 `> **字段**: 值` 元数据行")
        key = m.group("key").strip()
        if key not in META_KEYS:
            raise TaskError(f"{rel}:{i + 1}: 未知字段 `{key}`；允许 {', '.join(META_KEYS)}")
        if key in meta:
            raise TaskError(f"{rel}:{i + 1}: 字段 `{key}` 重复")
        value = m.group("value").strip()
        if not value:
            raise TaskError(f"{rel}:{i + 1}: 字段 `{key}` 不能为空")
        meta[key] = value
    for required in REQUIRED_META:
        if required not in meta:
            raise TaskError(f"{rel}: 缺少必填字段 `{required}`")
    if meta["事务"] != transaction_id:
        raise TaskError(
            f"{rel}: `事务` 字段 {meta['事务']} 与目录 {transaction_id} 不一致"
        )
    origin = meta["来源"]
    if not is_repo_path(origin):
        raise TaskError(f"{rel}: `来源` 必须是仓库相对 POSIX 路径: {origin}")
    if not (root / origin).is_file():
        raise TaskError(f"{rel}: `来源` 不存在: {origin}")

    lists: dict[str, tuple[str, ...]] = {}
    for key in LIST_META:
        lists[key] = _split(meta.get(key, ""))
    for key in ("输入", "产出", "依赖"):
        for value in lists[key]:
            if not is_repo_path(value):
                raise TaskError(f"{rel}: `{key}` 条目必须是仓库相对 POSIX 路径: {value}")
    for value in lists["依赖"]:
        if not TASK_REF_RE.fullmatch(value):
            raise TaskError(f"{rel}: `依赖` 只能指向任务文件 task/{{transaction-id}}/T-*.md: {value}")
    for value in lists["写集"]:
        if not is_repo_path(value):
            raise TaskError(f"{rel}: `写集` 条目必须是仓库相对 POSIX 路径/通配: {value}")
        if value.startswith("transaction/") or value.startswith(".swarm/"):
            raise TaskError(f"{rel}: 任务不得把 `{value}` 作为写集（输入记录与事件账本不可由任务改写）")
    for value in lists["产出"]:
        if value == rel:
            raise TaskError(f"{rel}: 任务不能把自己列为产出")

    return TaskRecord(
        path=rel,
        task_id=task_id,
        transaction_id=transaction_id,
        title=title,
        purpose=meta["目的"],
        origin=origin,
        inputs=lists["输入"],
        outputs=lists["产出"],
        done_when=meta["完成条件"],
        depends_on=lists["依赖"],
        write_set=lists["写集"],
        digest=digest_bytes(raw),
    )


# ---------------------------------------------------------------------------
# 事件账本
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TaskEvent:
    seq: int
    at: str
    event: str
    task: str
    actor: str
    attempt: int | None = None
    definition: str = ""
    evidence: str = ""
    reason: str = ""
    raw: dict = field(default_factory=dict, compare=False, hash=False, repr=False)


@dataclass
class Attempt:
    number: int
    status: str
    actor: str = ""
    claimed_at: str = ""
    submitted_at: str = ""
    ended_at: str = ""
    evidence: str = ""


@dataclass
class TaskView:
    record: TaskRecord
    state: str = "Open"
    attempts: list[Attempt] = field(default_factory=list)
    blocker: TaskEvent | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def active(self) -> Attempt | None:
        for attempt in reversed(self.attempts):
            if attempt.status in LIVE_ATTEMPT:
                return attempt
        return None

    @property
    def last_attempt(self) -> Attempt | None:
        return self.attempts[-1] if self.attempts else None


@dataclass
class TaskRepository:
    enabled: bool
    tasks: dict[str, TaskRecord]
    views: dict[str, TaskView]
    events: tuple[TaskEvent, ...]
    problems: list[str]
    root: Path | None = None

    @property
    def ok(self) -> bool:
        return not self.problems


def _parse_event(line: str, where: str, expected_seq: int, ser: int) -> TaskEvent:
    try:
        raw = json.loads(line)
    except json.JSONDecodeError as exc:
        raise TaskError(f"{where}: 不是合法 JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise TaskError(f"{where}: 事件必须是 JSON 对象")
    seq = raw.get("seq")
    if not isinstance(seq, int) or isinstance(seq, bool) or seq != expected_seq:
        raise TaskError(f"{where}: seq 应为连续递增的 {expected_seq}")
    event = raw.get("event")
    if event not in EVENTS:
        raise TaskError(f"{where}: 未知事件 `{event}`")
    task = raw.get("task")
    if not isinstance(task, str) or not TASK_REF_RE.fullmatch(task):
        raise TaskError(f"{where}: `task` 必须是 task/{{transaction-id}}/T-*.md 路径")
    at = raw.get("at")
    if not isinstance(at, str):
        raise TaskError(f"{where}: 缺少 ISO-8601 `at`")
    try:
        parsed = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TaskError(f"{where}: `at` 时间无效: {at}") from exc
    if parsed.tzinfo is None:
        raise TaskError(f"{where}: `at` 必须带时区")
    actor = raw.get("actor")
    if not isinstance(actor, str) or not ACTOR_RE.fullmatch(actor):
        raise TaskError(f"{where}: `actor` 应为 agent:<id> 或 human:<name>")
    attempt = raw.get("attempt")
    if event in ATTEMPT_EVENTS:
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
            raise TaskError(f"{where}: 事件 {event} 需要正整数 `attempt`")
    else:
        attempt = None
    definition = raw.get("definition")
    if not isinstance(definition, str) or not definition.startswith("sha256:"):
        raise TaskError(f"{where}: 缺少任务定义指纹 `definition`")
    evidence = raw.get("evidence", "")
    reason = raw.get("reason", "")
    if not isinstance(evidence, str) or not isinstance(reason, str):
        raise TaskError(f"{where}: `evidence` / `reason` 必须是字符串")
    if event in ("submit", "accept", "unblock") and not evidence.strip():
        raise TaskError(f"{where}: 事件 {event} 需要 `evidence`")
    if event in ("reject", "abandon", "drop", "block") and not reason.strip():
        raise TaskError(f"{where}: 事件 {event} 需要 `reason`")
    return TaskEvent(
        seq=seq,
        at=at,
        event=event,
        task=task,
        actor=actor,
        attempt=attempt,
        definition=definition,
        evidence=evidence.strip(),
        reason=reason.strip(),
        raw=raw,
    )


def read_events(root: Path) -> tuple[list[TaskEvent], list[str]]:
    path = root / LEDGER_REL
    if not path.is_file():
        return [], []
    problems: list[str] = []
    events: list[TaskEvent] = []
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        return [], [f"{LEDGER_REL}: 无法读取: {exc}"]
    for line_no, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        try:
            event = _parse_event(line, f"{LEDGER_REL}:{line_no}", len(events) + 1, line_no)
        except TaskError as exc:
            problems.extend(exc.problems)
            continue
        events.append(event)
    return events, problems


def replay_task(record: TaskRecord, events: list[TaskEvent]) -> TaskView:
    view = TaskView(record=record)
    rel = record.path
    next_number = 1
    for event in events:
        where = f"{LEDGER_REL}#seq={event.seq} ({event.event} {rel})"
        if event.definition != record.digest:
            view.problems.append(
                f"{where}: 任务定义指纹与当前任务文件不一致（任务已进入执行后必须冻结）"
            )
        active = view.active
        if event.event == "claim":
            if view.state != "Open":
                view.problems.append(f"{where}: 任务已处于 {view.state}，不能再 claim")
                continue
            if active is not None:
                view.problems.append(
                    f"{where}: 已有未结束的尝试 #{active.number} ({active.status})，不能再 claim"
                )
                continue
            if event.attempt != next_number:
                view.problems.append(
                    f"{where}: 尝试编号应为 {next_number}，实际为 {event.attempt}"
                )
                continue
            view.attempts.append(
                Attempt(
                    number=event.attempt,
                    status="Running",
                    actor=event.actor,
                    claimed_at=event.at,
                )
            )
            next_number += 1
        elif event.event == "submit":
            if active is None or active.status != "Running":
                view.problems.append(f"{where}: 只有 Running 的尝试可以 submit")
                continue
            if event.attempt != active.number:
                view.problems.append(f"{where}: submit 应指向当前尝试 #{active.number}")
                continue
            active.status = "Submitted"
            active.submitted_at = event.at
            active.evidence = event.evidence
        elif event.event == "accept":
            if active is None or active.status != "Submitted":
                view.problems.append(f"{where}: 只有 Submitted 的尝试可以 accept")
                continue
            if event.attempt != active.number:
                view.problems.append(f"{where}: accept 应指向当前尝试 #{active.number}")
                continue
            active.status = "Accepted"
            active.ended_at = event.at
            active.evidence = event.evidence
            view.state = "Done"
        elif event.event == "reject":
            if active is None or active.status != "Submitted":
                view.problems.append(f"{where}: 只有 Submitted 的尝试可以 reject")
                continue
            if event.attempt != active.number:
                view.problems.append(f"{where}: reject 应指向当前尝试 #{active.number}")
                continue
            active.status = "Rejected"
            active.ended_at = event.at
            active.evidence = event.reason
        elif event.event == "abandon":
            if active is None or active.status != "Running":
                view.problems.append(f"{where}: 只有 Running 的尝试可以 abandon")
                continue
            if event.attempt != active.number:
                view.problems.append(f"{where}: abandon 应指向当前尝试 #{active.number}")
                continue
            active.status = "Abandoned"
            active.ended_at = event.at
            active.evidence = event.reason
        elif event.event == "drop":
            if view.state != "Open":
                view.problems.append(f"{where}: 只有 Open 的任务可以 drop，当前为 {view.state}")
                continue
            if active is not None:
                active.status = "Cancelled"
                active.ended_at = event.at
                active.evidence = event.reason
            view.state = "Dropped"
            view.blocker = None
        elif event.event == "block":
            if view.state != "Open":
                view.problems.append(f"{where}: 只有 Open 的任务可以 block")
                continue
            if view.blocker is not None:
                view.problems.append(f"{where}: 任务已处于阻塞中（seq={view.blocker.seq}）")
                continue
            view.blocker = event
        elif event.event == "unblock":
            if view.blocker is None:
                view.problems.append(f"{where}: 任务当前没有未解除的阻塞，不能 unblock")
                continue
            view.blocker = None
    return view


def load_repository(root: Path) -> TaskRepository:
    """读取 task/ 与事件账本并回放；不依赖 transaction 模块。"""
    taskdir = root / TASK_ROOT
    if not taskdir.is_dir():
        return TaskRepository(False, {}, {}, (), [], root)
    problems: list[str] = []
    tasks: dict[str, TaskRecord] = {}
    for path in sorted(taskdir.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(root).as_posix()
        if path.parent == taskdir and path.name == "README.md":
            continue
        if not path.name.endswith(".md"):
            problems.append(f"{rel}: task/ 下只允许 .md 任务文件与 task/README.md")
            continue
        try:
            record = parse_task(root, rel)
        except TaskError as exc:
            problems.extend(exc.problems)
            continue
        tasks[rel] = record

    for rel, record in tasks.items():
        for dep in record.depends_on:
            other = tasks.get(dep)
            if other is None:
                problems.append(f"{rel}: 依赖不存在: {dep}")
            elif dep == rel:
                problems.append(f"{rel}: 任务不能依赖自己")
            elif other.transaction_id != record.transaction_id:
                problems.append(
                    f"{rel}: 依赖 {dep} 属于事务 {other.transaction_id}；同一任务的依赖必须在同一事务内"
                )

    # 依赖环检测
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(rel: str) -> None:
        if rel in visited:
            return
        if rel in visiting:
            problems.append(f"{rel}: 任务依赖存在环")
            return
        visiting.add(rel)
        for dep in tasks[rel].depends_on:
            if dep in tasks:
                visit(dep)
        visiting.discard(rel)
        visited.add(rel)

    for rel in tasks:
        visit(rel)

    events, event_problems = read_events(root)
    problems.extend(event_problems)
    by_task: dict[str, list[TaskEvent]] = {}
    for event in events:
        if event.task not in tasks:
            problems.append(f"{LEDGER_REL}#seq={event.seq}: 事件指向不存在的任务: {event.task}")
            continue
        by_task.setdefault(event.task, []).append(event)

    views: dict[str, TaskView] = {}
    for rel, record in tasks.items():
        view = replay_task(record, by_task.get(rel, []))
        views[rel] = view
        problems.extend(view.problems)

    # 产出归属与输入来源取决于回放后的任务状态：Dropped 是终态放弃，
    # 不再保留对未交付路径的占用，也不能充当缺失输入的生产者。
    output_owner: dict[str, str] = {}
    for rel, record in tasks.items():
        if views[rel].state == "Dropped":
            continue
        for out in record.outputs:
            if out in output_owner:
                problems.append(
                    f"{rel}: 产出 {out} 已被 {output_owner[out]} 声明；同一路径只能有一个产出任务"
                )
            else:
                output_owner[out] = rel
    for rel, record in tasks.items():
        for value in record.inputs:
            if (root / value).exists():
                continue
            # 允许输入引用尚未产出的文件，只要同一事务内有存续任务声明产出它。
            if not any(
                value in other.outputs
                and other.transaction_id == record.transaction_id
                and views[other.path].state != "Dropped"
                for other in tasks.values()
            ):
                problems.append(f"{rel}: 输入不存在且无任务声明产出: {value}")
    return TaskRepository(True, tasks, views, tuple(events), problems, root)


# ---------------------------------------------------------------------------
# 授权、依赖与可派性
# ---------------------------------------------------------------------------


def authorized_tasks(root: Path, tx_result=None) -> tuple[set[str], list[str]]:
    """transaction 处于可推进状态时，其 dispatch/continue 引用过的任务集合。"""
    if tx_result is None:
        from . import transactions as tx_mod

        tx_result = tx_mod.validate_repository(root)
    authorized: set[str] = set()
    for view in tx_result.views.values():
        if view.state in ("Withdrawing", "Closed"):
            continue
        authorized.update(view.tasks)
    return authorized, list(tx_result.problems)


def blocked_reasons(task_rel: str, repo: TaskRepository, authorized: set[str]) -> list[str]:
    view = repo.views[task_rel]
    record = view.record
    reasons: list[str] = []
    if view.state != "Open":
        reasons.append(f"任务已处于终态 {view.state}")
    active = view.active
    if active is not None:
        reasons.append(f"存在未结束的尝试 #{active.number}（{active.status}）")
    if view.blocker is not None:
        reasons.append(f"阻塞中: {view.blocker.reason}")
    if task_rel not in authorized:
        reasons.append("未被任何可推进事务的 dispatch/continue 引用")
    for dep in record.depends_on:
        other = repo.views.get(dep)
        if other is None:
            reasons.append(f"依赖不存在: {dep}")
        elif other.state != "Done":
            reasons.append(f"依赖未完成: {dep}（{other.state}）")
    for value in record.inputs:
        if (repo.root / value).exists():
            continue
        producers = [
            candidate
            for candidate in repo.views.values()
            if value in candidate.record.outputs
            and candidate.record.transaction_id == record.transaction_id
            and candidate.state != "Dropped"
        ]
        if not any(candidate.state == "Done" for candidate in producers):
            reasons.append(f"输入未就绪: {value}")
    if repo.enabled and view.state == "Open" and active is None:
        for other_rel, other in repo.views.items():
            if other_rel == task_rel or other.active is None:
                continue
            hits = write_sets_overlap(record.write_set, other.record.write_set)
            if hits:
                reasons.append(
                    f"写集与进行中的任务冲突: {other_rel}（尝试 #{other.active.number}）"
                    + f" [{hits[0][0]} ↔ {hits[0][1]}]"
                )
    return reasons


def build_views(root: Path) -> tuple[TaskRepository, set[str], object]:
    """回放账本 + 计算授权；返回 (repo, authorized, tx_result)。"""
    repo = load_repository(root)
    authorized, tx_problems = authorized_tasks(root)
    if tx_problems:
        repo.problems.extend(tx_problems)
    return repo, authorized, None


def display_state(task_rel: str, repo: TaskRepository, authorized: set[str]) -> str:
    view = repo.views[task_rel]
    if view.state != "Open":
        return view.state
    active = view.active
    if active is not None:
        return "Doing" if active.status == "Running" else "Reviewing"
    if view.blocker is not None:
        return "Blocked"
    if not blocked_reasons(task_rel, repo, authorized):
        return "Ready"
    return "Waiting"


def payload(root: Path) -> dict:
    repo, authorized, _ = build_views(root)
    items = []
    for rel in sorted(repo.views):
        view = repo.views[rel]
        active = view.active
        reasons = blocked_reasons(rel, repo, authorized)
        items.append(
            {
                "task": rel,
                "task_id": view.record.task_id,
                "transaction": view.record.transaction_id,
                "title": view.record.title,
                "state": view.state,
                "display": display_state(rel, repo, authorized),
                "dispatchable": view.state == "Open" and not reasons,
                "reasons": reasons,
                "attempt": (
                    {
                        "number": active.number,
                        "status": active.status,
                        "actor": active.actor,
                        "claimed_at": active.claimed_at,
                    }
                    if active
                    else None
                ),
                "attempts": len(view.attempts),
                "blocked": view.blocker is not None,
                "blocker_reason": view.blocker.reason if view.blocker else "",
                "depends_on": list(view.record.depends_on),
                "write_set": list(view.record.write_set),
            }
        )
    return {
        "ok": repo.ok,
        "enabled": repo.enabled,
        "authorized": sorted(authorized),
        "tasks": items,
        "problems": repo.problems,
    }


# ---------------------------------------------------------------------------
# 追加事件（唯一写入口）
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def _lock(root: Path):
    path = root / LOCK_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 5.0
    while True:
        try:
            os.mkdir(path)
            break
        except FileExistsError:
            if time.monotonic() > deadline:
                raise TaskError(f"无法获取任务事件账本锁（可能被并发持有）: {LOCK_REL}")
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            os.rmdir(path)
        except OSError:
            pass


def _now() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _normalize_ref(root: Path, raw: str) -> str:
    value = raw.replace("\\", "/")
    if value.startswith("./"):
        value = value[2:]
    if (root / value).exists():
        try:
            return Path(root / value).resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            pass
    return value


def append_event(
    root: Path,
    raw_task: str,
    event: str,
    *,
    actor: str,
    evidence: str | None = None,
    reason: str | None = None,
    at: str | None = None,
) -> tuple[TaskEvent, TaskView, TaskRepository]:
    """校验并追加一条任务事件；失败不写任何文件。"""
    if event not in EVENTS:
        raise TaskUsageError(f"未知任务事件: {event}")
    if not actor or not ACTOR_RE.fullmatch(actor):
        raise TaskUsageError("--actor 应为 agent:<id> 或 human:<name>")
    if event in ("submit", "accept", "unblock"):
        if not evidence or not evidence.strip():
            raise TaskUsageError(f"{event} 需要 --evidence")
    if event in ("reject", "abandon", "drop", "block"):
        if not reason or not reason.strip():
            raise TaskUsageError(f"{event} 需要 --reason")
    task_rel = _normalize_ref(root, raw_task)
    if not TASK_REF_RE.fullmatch(task_rel):
        raise TaskUsageError("任务引用应为 task/{transaction-id}/T-{名称}.md: " + raw_task)
    if at is not None:
        try:
            parsed = datetime.fromisoformat(at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise TaskUsageError(f"--at 时间无效: {at}") from exc
        if parsed.tzinfo is None:
            raise TaskUsageError("--at 必须带时区")
    when = at or _now()

    with _lock(root):
        repo, authorized, _ = build_views(root)
        if repo.problems:
            raise TaskError(["现有任务定义或事件账本无效，拒绝追加：", *repo.problems])
        if task_rel not in repo.views:
            raise TaskError(f"任务不存在: {task_rel}")
        view = repo.views[task_rel]
        record = view.record
        active = view.active
        if event == "claim":
            reasons = blocked_reasons(task_rel, repo, authorized)
            if reasons:
                raise TaskError(["任务当前不可 claim：", *[f"  - {r}" for r in reasons]])
            attempt_no = active.number if active else (view.attempts[-1].number + 1 if view.attempts else 1)
        elif event in ("submit", "accept", "reject", "abandon"):
            if active is None:
                raise TaskError(f"任务没有未结束的尝试，不能 {event}")
            expected = {"submit": ("Running",), "abandon": ("Running",), "accept": ("Submitted",), "reject": ("Submitted",)}[event]
            if active.status not in expected:
                raise TaskError(f"尝试 #{active.number} 状态为 {active.status}，不能 {event}")
            attempt_no = active.number
        elif event == "drop":
            if view.state != "Open":
                raise TaskError(f"任务已处于 {view.state}，不能 drop")
            attempt_no = None
        elif event == "block":
            if view.state != "Open":
                raise TaskError(f"任务已处于 {view.state}，不能 block")
            if view.blocker is not None:
                raise TaskError("任务已处于阻塞中")
            attempt_no = None
        elif event == "unblock":
            if view.blocker is None:
                raise TaskError("任务当前没有未解除的阻塞")
            attempt_no = None
        else:
            raise TaskUsageError(f"未知任务事件: {event}")

        events, problems = read_events(root)
        if problems:
            raise TaskError(["事件账本无法读取，拒绝追加：", *problems])
        seq = (events[-1].seq if events else 0) + 1
        raw_event: dict = {
            "seq": seq,
            "at": when,
            "event": event,
            "task": task_rel,
            "actor": actor,
            "definition": record.digest,
        }
        if event in ATTEMPT_EVENTS:
            raw_event["attempt"] = attempt_no
        if evidence is not None and evidence.strip():
            raw_event["evidence"] = evidence.strip()
        if reason is not None and reason.strip():
            raw_event["reason"] = reason.strip()
        candidate = _parse_event(json.dumps(raw_event, ensure_ascii=False), f"event#{seq}", seq, 0)
        # 预演：在内存中追加并回放，确认新事件合法且不破坏历史。
        trial = replay_task(record, [*[e for e in events if e.task == task_rel], candidate])
        baseline = view.problems
        new_problems = [p for p in trial.problems if p not in baseline]
        if new_problems:
            raise TaskError(["事件被拒绝（任务状态不允许此转换）：", *new_problems])
        ledger = root / LEDGER_REL
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with ledger.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(raw_event, ensure_ascii=False) + "\n")
        return candidate, trial, repo


def definition_sha(repo: TaskRepository, task_rel: str) -> str:
    return repo.views[task_rel].record.digest


def stall_seconds(default: float = STALL_DEFAULT_SECONDS) -> float:
    raw = os.environ.get("SSD_TASK_STALL_SECONDS")
    if raw:
        try:
            value = float(raw)
            if value > 0:
                return value
        except ValueError:
            pass
    return default


def stall_warnings(root: Path, repo: TaskRepository) -> list[str]:
    """进行中的尝试长期无事件时给出提醒（只读，不改变任何状态）。"""
    limit = stall_seconds()
    now = datetime.now().astimezone()
    last: dict[str, str] = {}
    for event in repo.events:
        last[event.task] = event.at
    warnings: list[str] = []
    for rel, view in sorted(repo.views.items()):
        active = view.active
        if active is None:
            continue
        stamp = last.get(rel)
        if not stamp:
            continue
        try:
            when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            continue
        if now - when > timedelta(seconds=limit):
            warnings.append(
                f"{rel}: 尝试 #{active.number}（{active.status}）自 {stamp} 起无新事件，超过停滞阈值 {int(limit)} 秒"
            )
    return warnings
