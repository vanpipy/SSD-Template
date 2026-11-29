"""attempt 账本:派发尝试的追加式流水(契约 §6.7,接口冻结 §2.2)。

账本回答两个问题:**谁占着派发槽位**、**这一轮改了什么**。它是仓内的运行期事实,
路径固定在 `.swarm/runtime/tasks/attempts.jsonl`(gitignored),**只追加**:既有行
逐字不动,新行往后接。

**为什么要 append-only**:崩溃后重放要能重建视图(契约 §8 B-9)。可改写的账本在
崩溃后无法区分「这一行是历史」还是「这一行被改过」;只追加的账本重放即真相。

**本模块只存与取,不采集**:基线文件集由 `scripts/lib/commands.py` 在
`task advance --to Doing` 成立的那一刻采集,随记录写进来;`ledger.py` 不去问
git、不去扫工作区。

**字段**(`AttemptRecord`):前 12 个字段照接口冻结 §2.2;最后一个
`baseline_files` 是本次增补(Lead 在契约 §6.7 与冻结 §2 同步登记):

- `baseline_files`:attempt **起始时刻**工作区里已经处于「已修改或未跟踪」状态的
  仓库相对路径集合(正斜杠、相对仓库根、已排序去重)。`task verify` 用它当基线:
  当前脏文件集合 **减去** 基线集合 = 本轮实际改动文件集;再减去「已派任务声明
  写集并集」= 越界文件集。没有它,共享工作区里先于本轮就存在的脏文件会让
  `task verify` 永远误报。缺省 `()` = 空基线(旧记录照旧读得动)。

**status 取值**:接口冻结 §2.2 的 `claimed / running / succeeded / failed` 为准。
契约 §6.7 另写了 `Succeeded|Failed|TimedOut|Blocked|Dropped`;两套不一致(Lead
尚未裁决),本模块**只做形态归一**(大小写不敏感),不把两者混成一套语义。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "AttemptRecord",
    "LEDGER_REL_PATH",
    "LedgerError",
    "append_attempt",
    "ledger_path",
    "read_attempts",
    "rebuild_views",
]

#: 账本在仓库里的相对路径(契约 §6.7)。
LEDGER_REL_PATH = ".swarm/runtime/tasks/attempts.jsonl"

#: 未终结的 attempt 状态:任务仍占着派发槽位。
_OPEN_STATUSES = frozenset({"claimed", "running"})

#: 终结状态(接口冻结 §2.2 + 契约 §6.7 的拼法,只做形态归一)。
_TERMINAL_STATUSES = frozenset(
    {"succeeded", "failed", "timedout", "blocked", "dropped"}
)

#: 执行中的状态。
_RUNNING_STATUS = "running"

#: 一行记录里必须出现的字段(缺字段 ⇒ 该行不是本格式,不能猜)。
_REQUIRED_FIELDS = (
    "task_id",
    "attempt",
    "session_id",
    "thread_id",
    "turn_id",
    "workspace_root",
    "started_at",
    "ended_at",
    "status",
    "error",
    "gates_exit_code",
    "diff_stat",
)


class LedgerError(Exception):
    """账本读写失败(坏行 / 缺字段 / 非法记录类型)。"""


@dataclass(frozen=True)
class AttemptRecord:
    """一次派发尝试的记录。

    `baseline_files` 是最后一个字段、带默认值 ⇒ 任何未带它构造的记录都能读回。

    Round 10 / IF-4:新增两个基线字段,**插在 `baseline_files` 之前**(既有测试
    钉住 `baseline_files` 仍是最后一个字段)。

    - `baseline_paths`:claim 时刻的脏文件集(**绝对路径**、正斜杠、已排序);
      坐标系与工作区脏文件集统一(R10-D2),跨仓写入也记在这里。
    - `baseline_digests`:绝对路径 → 内容 sha256;读不到内容的文件记 `None`。
      它把「早于 claim 的改动」与「claim 之后的改动」区分开(F12 / REQ-3)。

    **向后兼容**:旧 attempt 行没有这两个键 ⇒ 退化为旧 `baseline_files` 语义
    (相对路径按当前仓根解释),行为与今天一致。
    """

    task_id: str
    attempt: int | None
    session_id: str
    thread_id: str
    turn_id: str
    workspace_root: str
    started_at: str
    ended_at: str | None
    status: str
    error: str | None
    gates_exit_code: int | None
    diff_stat: str | None
    baseline_paths: tuple[str, ...] = ()
    baseline_digests: dict[str, str | None] = field(default_factory=dict)
    baseline_files: tuple[str, ...] = ()


def ledger_path(root: Path) -> Path:
    """账本在 `root` 下的绝对位置。"""
    return Path(root) / LEDGER_REL_PATH


def _to_payload(record: AttemptRecord) -> dict[str, Any]:
    """记录 → 一行 JSON 的载荷(基线字段写成 JSON 数组 / 对象)。"""
    return {
        "task_id": record.task_id,
        "attempt": record.attempt,
        "session_id": record.session_id,
        "thread_id": record.thread_id,
        "turn_id": record.turn_id,
        "workspace_root": record.workspace_root,
        "started_at": record.started_at,
        "ended_at": record.ended_at,
        "status": record.status,
        "error": record.error,
        "gates_exit_code": record.gates_exit_code,
        "diff_stat": record.diff_stat,
        "baseline_paths": list(record.baseline_paths),
        "baseline_digests": dict(record.baseline_digests),
        "baseline_files": list(record.baseline_files),
    }


def _from_payload(payload: Any, path: Path, line_no: int) -> AttemptRecord:
    """一行 JSON → 记录。`baseline_files` 缺省 = 空基线。"""
    if not isinstance(payload, dict):
        raise LedgerError(f"账本第 {line_no} 行不是 JSON 对象: {path}")
    missing = [name for name in _REQUIRED_FIELDS if name not in payload]
    if missing:
        raise LedgerError(
            f"账本第 {line_no} 行缺字段: {', '.join(missing)} ({path})"
        )

    attempt = payload["attempt"]
    if attempt is not None and not isinstance(attempt, int):
        raise LedgerError(
            f"账本第 {line_no} 行的 attempt 既不是整数也不是 null: {path}"
        )

    baseline = payload.get("baseline_files", ())
    if baseline is None:
        baseline = ()
    if not isinstance(baseline, (list, tuple)):
        raise LedgerError(
            f"账本第 {line_no} 行的 baseline_files 不是数组: {path}"
        )

    # Round 10 / IF-4:新基线字段(绝对路径 + 内容指纹)。旧行缺这两个键 ⇒
    # 退化为旧 `baseline_files` 语义(相对路径按当前仓根解释),行为与今天一致。
    baseline_paths = payload.get("baseline_paths", ())
    if baseline_paths is None:
        baseline_paths = ()
    if not isinstance(baseline_paths, (list, tuple)):
        raise LedgerError(
            f"账本第 {line_no} 行的 baseline_paths 不是数组: {path}"
        )

    baseline_digests = payload.get("baseline_digests", {})
    if baseline_digests is None:
        baseline_digests = {}
    if not isinstance(baseline_digests, dict):
        raise LedgerError(
            f"账本第 {line_no} 行的 baseline_digests 不是对象: {path}"
        )

    gates_exit_code = payload["gates_exit_code"]
    if gates_exit_code is not None and not isinstance(gates_exit_code, int):
        raise LedgerError(
            f"账本第 {line_no} 行的 gates_exit_code 既不是整数也不是 null: {path}"
        )

    return AttemptRecord(
        task_id=str(payload["task_id"]),
        attempt=attempt,
        session_id=str(payload["session_id"]),
        thread_id=str(payload["thread_id"]),
        turn_id=str(payload["turn_id"]),
        workspace_root=str(payload["workspace_root"]),
        started_at=str(payload["started_at"]),
        ended_at=payload["ended_at"],
        status=str(payload["status"]),
        error=payload["error"],
        gates_exit_code=gates_exit_code,
        diff_stat=payload["diff_stat"],
        baseline_paths=tuple(str(item) for item in baseline_paths),
        baseline_digests={
            str(key): (None if value is None else str(value))
            for key, value in baseline_digests.items()
        },
        baseline_files=tuple(str(item) for item in baseline),
    )


def append_attempt(root: Path, record: AttemptRecord) -> None:
    """把一条 attempt 追加到账本末尾。

    append-only:既有行逐字不动(以追加模式打开,只写一行 JSON + 换行)。
    """
    if not isinstance(record, AttemptRecord):
        raise LedgerError(
            f"append_attempt 只接受 AttemptRecord,收到: {type(record).__name__}"
        )
    path = ledger_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(_to_payload(record), ensure_ascii=False, sort_keys=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")


def read_attempts(root: Path) -> tuple[AttemptRecord, ...]:
    """读回全部 attempt,顺序 = 追加顺序。

    崩溃恢复:最后一行若是写了一半(非法 JSON),按**崩溃尾巴**丢弃,前序记录照常
    读出;中间行非法 ⇒ `LedgerError`(数据被破坏,不能静默跳过)。
    """
    path = ledger_path(root)
    if not path.exists():
        return ()
    raw = path.read_text(encoding="utf-8")
    lines = raw.split("\n")
    if lines and lines[-1] == "":
        lines.pop()

    records: list[AttemptRecord] = []
    total = len(lines)
    for line_no, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            if line_no == total:
                break  # 崩溃尾巴:写到一半被打断
            raise LedgerError(
                f"账本第 {line_no} 行不是合法 JSON: {path} ({exc.msg})"
            ) from exc
        records.append(_from_payload(payload, path, line_no))
    return tuple(records)


def rebuild_views(
    records: tuple[AttemptRecord, ...]
) -> tuple[dict[str, AttemptRecord], dict[str, AttemptRecord]]:
    """从账本重建两个视图。

    每个 `task_id` 在每个视图里**最多出现一次**,取该 task_id **最新**的一条记录
    (追加序里最后出现的那条)—— 崩溃后重放不会重复计入(契约 §8 B-9)。

    - `claimed`:仍占着派发槽位的任务(最新记录未终结)。`running` 也在其中:它同样
      占着槽位。未知的 status 按「仍占槽」处理(保守:宁可重复占用也不漏占用)。
    - `running`:最新记录是 `running` 的任务(正在执行)。

    已终结(`succeeded` / `failed` / `timedout` / `blocked` / `dropped`)的任务
    两个视图都不在 —— 槽位已释放。
    """
    latest: dict[str, AttemptRecord] = {}
    for record in records:
        latest[record.task_id] = record

    claimed: dict[str, AttemptRecord] = {}
    running: dict[str, AttemptRecord] = {}
    for task_id, record in latest.items():
        status = record.status.strip().lower()
        if status not in _TERMINAL_STATUSES:
            claimed[task_id] = record
        if status == _RUNNING_STATUS:
            running[task_id] = record
    return claimed, running
