"""`scripts/lib/ledger.py` 的契约测试(契约 §6.7,接口冻结 §2.2)。

每条用例都写明**判别点**(旧模型下为什么会红):

1. 账本只追加:连写两次 ⇒ 读回 2 条、顺序 = 追加序,且**第一行逐字不动**
   (契约 §8 B-9)—— 覆写式实现会红。
2. 重放重建视图:同一 `task_id` 多条记录 ⇒ `claimed` / `running` 各只留一条,
   取最新那条(B-9)—— 按条累加会红。
3. attempt 编号:首次 `null`、第 2 次 `1`、第 3 次 `2`,原样存取(契约 §6.7)。
4. `baseline_files`(本次增补):带值写入后逐字读回;不带该字段的记录照旧读得动,
   基线为空;JSON 形态是数组。
5. 坏数据不静默跳过:中间行非法 ⇒ `LedgerError` 并指名行号。
"""

from __future__ import annotations

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from _support import write_text

from lib.ledger import (
    LEDGER_REL_PATH,
    AttemptRecord,
    LedgerError,
    append_attempt,
    ledger_path,
    read_attempts,
    rebuild_views,
)


def make_record(**overrides: object) -> AttemptRecord:
    """一条 attempt 记录(字段顺序照接口冻结 §2.2)。"""
    base: dict[str, object] = {
        "task_id": "T-001",
        "attempt": None,
        "session_id": "th-1-tu-1",
        "thread_id": "th-1",
        "turn_id": "tu-1",
        "workspace_root": "/repo/work",
        "started_at": "2026-11-28T10:00:00+08:00",
        "ended_at": None,
        "status": "claimed",
        "error": None,
        "gates_exit_code": None,
        "diff_stat": None,
    }
    base.update(overrides)
    return AttemptRecord(**base)  # type: ignore[arg-type]


class LedgerPathTest(unittest.TestCase):
    """契约 §6.7 的账本位置。"""

    def test_ledger_path_follows_the_contract(self) -> None:
        root = Path("/repo")
        self.assertEqual(".swarm/runtime/tasks/attempts.jsonl", LEDGER_REL_PATH)
        self.assertEqual(
            Path("/repo/.swarm/runtime/tasks/attempts.jsonl"), ledger_path(root)
        )

    def test_reading_a_missing_ledger_returns_no_records(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual((), read_attempts(Path(tmp)))

    def test_append_creates_the_ledger_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            append_attempt(root, make_record())
            self.assertTrue(ledger_path(root).exists())


class LedgerAppendOnlyTest(unittest.TestCase):
    """契约 §8 B-9:append-only。"""

    def test_two_appends_are_read_back_in_order_and_keep_earlier_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = make_record(attempt=None, status="claimed")
            second = make_record(attempt=1, status="running")
            append_attempt(root, first)
            after_first = ledger_path(root).read_bytes()
            append_attempt(root, second)
            after_second = ledger_path(root).read_bytes()

            self.assertTrue(after_second.startswith(after_first))
            records = read_attempts(root)
            self.assertEqual(2, len(records))
            self.assertEqual(first.task_id, records[0].task_id)
            self.assertEqual("claimed", records[0].status)
            self.assertEqual(second.attempt, records[1].attempt)
            self.assertEqual("running", records[1].status)

    def test_attempt_numbering_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for attempt in (None, 1, 2):
                append_attempt(root, make_record(attempt=attempt))
            records = read_attempts(root)
            self.assertEqual([None, 1, 2], [item.attempt for item in records])

    def test_a_truncated_last_line_is_treated_as_a_crash_tail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            append_attempt(root, make_record())
            path = ledger_path(root)
            with path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write('{"task_id": "T-002", "att')
            records = read_attempts(root)
            self.assertEqual(1, len(records))
            self.assertEqual("T-001", records[0].task_id)

    def test_a_broken_middle_line_raises_and_names_the_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = ledger_path(root)
            path.parent.mkdir(parents=True, exist_ok=True)
            good = json.dumps(
                {
                    "task_id": "T-001",
                    "attempt": None,
                    "session_id": "th-1-tu-1",
                    "thread_id": "th-1",
                    "turn_id": "tu-1",
                    "workspace_root": "/repo/work",
                    "started_at": "2026-11-28T10:00:00+08:00",
                    "ended_at": None,
                    "status": "claimed",
                    "error": None,
                    "gates_exit_code": None,
                    "diff_stat": None,
                }
            )
            write_text(path, good + "\nnot json\n" + good + "\n")
            with self.assertRaises(LedgerError) as ctx:
                read_attempts(root)
            self.assertIn("2", str(ctx.exception))


class LedgerViewTest(unittest.TestCase):
    """契约 §8 B-9:重放重建视图不重复计入。"""

    def test_each_task_id_appears_at_most_once_per_view(self) -> None:
        records = (
            make_record(task_id="T-001", status="claimed"),
            make_record(task_id="T-001", status="running"),
            make_record(task_id="T-002", status="running"),
            make_record(task_id="T-002", status="succeeded"),
            make_record(task_id="T-003", status="claimed"),
        )
        claimed, running = rebuild_views(records)
        self.assertEqual({"T-001", "T-003"}, set(claimed))
        self.assertEqual({"T-001"}, set(running))
        # 取最新一条:T-001 的最新记录是 running 那条
        self.assertEqual("running", claimed["T-001"].status)
        # 已终结的任务两个视图都不在(槽位已释放)
        self.assertNotIn("T-002", claimed)
        self.assertNotIn("T-002", running)

    def test_a_succeeded_attempt_releases_the_slot(self) -> None:
        claimed, running = rebuild_views((make_record(status="succeeded"),))
        self.assertEqual({}, claimed)
        self.assertEqual({}, running)

    def test_an_unknown_status_keeps_the_slot(self) -> None:
        claimed, running = rebuild_views((make_record(status="weird"),))
        self.assertIn("T-001", claimed)
        self.assertNotIn("T-001", running)


class LedgerBaselineFilesTest(unittest.TestCase):
    """本次增补的 `baseline_files` 字段。"""

    def test_baseline_files_round_trips_verbatim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline = ("README.md", "prd/2026-11-22/layer-checklist.md")
            append_attempt(root, make_record(baseline_files=baseline))
            records = read_attempts(root)
            self.assertEqual(1, len(records))
            self.assertEqual(baseline, records[0].baseline_files)
            self.assertIsInstance(records[0].baseline_files, tuple)

    def test_baseline_files_is_written_as_a_json_array(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            append_attempt(root, make_record(baseline_files=("README.md",)))
            payload = json.loads(ledger_path(root).read_text(encoding="utf-8").strip())
            self.assertIsInstance(payload["baseline_files"], list)
            self.assertEqual(["README.md"], payload["baseline_files"])

    def test_a_record_without_the_field_reads_back_with_an_empty_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            append_attempt(root, make_record())
            records = read_attempts(root)
            self.assertEqual((), records[0].baseline_files)

    def test_a_json_line_without_the_field_reads_back_with_an_empty_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = ledger_path(root)
            path.parent.mkdir(parents=True, exist_ok=True)
            write_text(
                path,
                json.dumps(
                    {
                        "task_id": "T-001",
                        "attempt": None,
                        "session_id": "th-1-tu-1",
                        "thread_id": "th-1",
                        "turn_id": "tu-1",
                        "workspace_root": "/repo/work",
                        "started_at": "2026-11-28T10:00:00+08:00",
                        "ended_at": None,
                        "status": "claimed",
                        "error": None,
                        "gates_exit_code": None,
                        "diff_stat": None,
                    }
                )
                + "\n",
            )
            records = read_attempts(root)
            self.assertEqual(1, len(records))
            self.assertEqual((), records[0].baseline_files)

    def test_baseline_files_is_the_last_field_and_has_a_default(self) -> None:
        fields = list(AttemptRecord.__dataclass_fields__)
        self.assertEqual("baseline_files", fields[-1])
        self.assertEqual((), AttemptRecord.__dataclass_fields__["baseline_files"].default)

    def test_the_record_is_frozen(self) -> None:
        record = make_record()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            record.status = "running"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
