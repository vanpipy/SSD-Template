"""Task records, append-only event replay, authorization and the task gate.

Task files are the durable work definitions. State is never stored in them:
it is derived from the task event ledger and the authorizing transaction.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from lib import commands, taskboard as tb, transactions as tx  # noqa: E402

TX_ID = "2026-12-20-demo"
AT = "2026-12-20T14:05:00+08:00"
CHECKER = SCRIPTS / "check-tasks.py"


class TaskTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="ssd_task_")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        source = self.root / "prd" / "2026-12-20" / "demo.md"
        source.parent.mkdir(parents=True)
        source.write_text("# Demo\n", encoding="utf-8", newline="\n")
        self.source = "prd/2026-12-20/demo.md"

    def write_task(
        self,
        task_id: str = "T-01",
        *,
        transaction_id: str = TX_ID,
        purpose: str = "完成示例工作。",
        depends_on=(),
        inputs=(),
        outputs=(),
        write_set=(),
        source: str | None = None,
        raw_text: str | None = None,
    ) -> str:
        rel = f"task/{transaction_id}/{task_id}.md"
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if raw_text is None:
            lines = [
                f"# {task_id} 完成示例工作",
                "",
                f"> **事务**: {transaction_id}",
                f"> **来源**: {source or self.source}",
                f"> **目的**: {purpose}",
                "> **完成条件**: 交付物符合约定。",
            ]
            for label, values in (
                ("依赖", depends_on),
                ("输入", inputs),
                ("产出", outputs),
                ("写集", write_set),
            ):
                if values:
                    lines.append(f"> **{label}**: " + ", ".join(values))
            raw_text = "\n".join(lines) + "\n"
        path.write_bytes(raw_text.encode("utf-8"))
        return rel

    def authorize(self, *task_refs: str) -> None:
        tx.append_transaction(
            self.root,
            TX_ID,
            direction="in",
            kind="request",
            body="请完成本事务。",
            at=AT,
        )
        tx.append_transaction(
            self.root,
            TX_ID,
            direction="out",
            kind="dispatch",
            body="开始执行。",
            reply_to=f"{TX_ID}-01-in",
            tasks=list(task_refs),
            at=AT,
        )

    def event(self, task_rel: str, event: str, **options):
        options.setdefault("actor", "agent:worker")
        options.setdefault("at", AT)
        return tb.append_event(self.root, task_rel, event, **options)

    def finish(self, task_rel: str, evidence: str = "验收记录") -> None:
        self.event(task_rel, "claim")
        self.event(task_rel, "submit", evidence="候选与验证证据")
        self.event(task_rel, "accept", evidence=evidence)

    def item(self, task_rel: str) -> dict:
        return next(item for item in tb.payload(self.root)["tasks"] if item["task"] == task_rel)

    def ledger_lines(self) -> list[dict]:
        path = self.root / tb.LEDGER_REL
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


class TaskDefinitionTests(TaskTestCase):
    def test_parse_task_metadata_and_digest(self):
        rel = self.write_task(
            write_set=("scripts/a.py, scripts/a.py",),
            inputs=(self.source,),
        )
        record = tb.parse_task(self.root, rel)
        self.assertEqual(record.task_id, "T-01")
        self.assertEqual(record.transaction_id, TX_ID)
        self.assertEqual(record.title, "完成示例工作")
        self.assertEqual(record.purpose, "完成示例工作。")
        self.assertEqual(record.origin, self.source)
        self.assertEqual(record.inputs, (self.source,))
        self.assertEqual(record.write_set, ("scripts/a.py",))
        self.assertEqual(
            record.digest,
            "sha256:" + hashlib.sha256((self.root / rel).read_bytes()).hexdigest(),
        )

    def test_crlf_is_rejected(self):
        rel = self.write_task()
        raw = (self.root / rel).read_bytes()
        (self.root / rel).write_bytes(raw.replace(b"\n", b"\r\n"))
        with self.assertRaisesRegex(tb.TaskError, "只接受 LF"):
            tb.parse_task(self.root, rel)

    def test_invalid_metadata_is_rejected(self):
        rel = self.write_task()
        original = (self.root / rel).read_text(encoding="utf-8")
        rel_path = self.root / rel
        mutations = {
            "status field": original.replace(
                "> **目的**: 完成示例工作。", "> **状态**: Doing\n> **目的**: 完成示例工作。"
            ),
            "duplicate field": original.replace(
                "> **目的**: 完成示例工作。",
                "> **目的**: 完成示例工作。\n> **目的**: 另一个目的。",
            ),
            "wrong transaction": original.replace(f"> **事务**: {TX_ID}", "> **事务**: 2026-12-19-other"),
            "missing source": original.replace(self.source, "prd/2026-12-20/missing.md"),
            "forbidden write set": original
            + "> **写集**: transaction/2026-12-20-demo-01-in.md\n",
            "status write set": original + "> **写集**: .swarm/runtime/task-events.jsonl\n",
            "dependency shape": original + f"> **依赖**: {self.source}\n",
            "prose in header": original.replace(
                "> **完成条件**: 交付物符合约定。",
                "> **完成条件**: 交付物符合约定。\n这不是元数据行。",
            ),
        }
        for label, text in mutations.items():
            with self.subTest(label=label):
                rel_path.write_text(text, encoding="utf-8", newline="\n")
                with self.assertRaises(tb.TaskError):
                    tb.parse_task(self.root, rel)

    def test_task_cannot_declare_itself_as_output(self):
        rel = self.write_task()
        with self.assertRaisesRegex(tb.TaskError, "不能把自己列为产出"):
            self.write_task(raw_text=(self.root / rel).read_text(encoding="utf-8") + f"> **产出**: {rel}\n")
            tb.parse_task(self.root, rel)

    def test_repository_rules_for_dependencies_outputs_and_inputs(self):
        rel = self.write_task("T-01", depends_on=("task/" + TX_ID + "/T-99.md",))
        repo = tb.load_repository(self.root)
        self.assertFalse(repo.ok)
        self.assertTrue(any("依赖不存在" in problem for problem in repo.problems))

        other_tx = "2026-12-21-other"
        rel_a = self.write_task("T-01", depends_on=(f"task/{other_tx}/T-02.md",))
        other = self.write_task("T-02", transaction_id=other_tx)
        repo = tb.load_repository(self.root)
        self.assertFalse(repo.ok)
        self.assertTrue(any("同一任务的依赖必须在同一事务内" in p for p in repo.problems))
        (self.root / rel_a).unlink()
        (self.root / other).unlink()
        (self.root / f"task/{other_tx}").rmdir()

        rel_a = self.write_task("T-01", depends_on=(f"task/{TX_ID}/T-02.md",))
        rel_b = self.write_task("T-02", depends_on=(rel_a,))
        repo = tb.load_repository(self.root)
        self.assertFalse(repo.ok)
        self.assertTrue(any("任务依赖存在环" in problem for problem in repo.problems))
        (self.root / rel_a).unlink()
        (self.root / rel_b).unlink()

        rel_a = self.write_task("T-01", outputs=("prd/generated.md",))
        rel_b = self.write_task("T-02", outputs=("prd/generated.md",))
        repo = tb.load_repository(self.root)
        self.assertTrue(any("同一路径只能有一个产出任务" in problem for problem in repo.problems))
        (self.root / rel_b).unlink()

        rel_b = self.write_task("T-02", inputs=("prd/generated.md",))
        self.assertTrue(tb.load_repository(self.root).ok)
        (self.root / rel_a).unlink()
        repo = tb.load_repository(self.root)
        self.assertTrue(any("输入不存在且无任务声明产出" in problem for problem in repo.problems))

    def test_task_readme_is_not_a_task(self):
        rel = self.write_task()
        (self.root / "task" / "README.md").write_text("# 任务\n", encoding="utf-8", newline="\n")
        repo = tb.load_repository(self.root)
        self.assertTrue(repo.ok, repo.problems)
        self.assertEqual(sorted(repo.views), [rel])

    def test_done_task_keeps_output_owned_after_its_definition_freezes(self):
        produced = "prd/generated.md"
        producer = self.write_task("T-01", outputs=(produced,))
        self.authorize(producer)
        self.finish(producer)
        self.write_task("T-02", outputs=(produced,))
        repo = tb.load_repository(self.root)
        self.assertFalse(repo.ok)
        self.assertTrue(any("同一路径只能有一个" in problem for problem in repo.problems))


class TaskEligibilityTests(TaskTestCase):
    def test_task_is_waiting_until_authorized_by_dispatch(self):
        rel = self.write_task()
        repo, authorized, _ = tb.build_views(self.root)
        self.assertNotIn(rel, authorized)
        reasons = tb.blocked_reasons(rel, repo, authorized)
        self.assertIn("未被任何可推进事务的 dispatch/continue 引用", " ".join(reasons))
        self.assertEqual(tb.display_state(rel, repo, authorized), "Waiting")
        with self.assertRaises(tb.TaskError):
            self.event(rel, "claim")
        self.assertEqual(self.ledger_lines(), [])

        self.authorize(rel)
        item = self.item(rel)
        self.assertTrue(item["dispatchable"])
        self.assertEqual(item["display"], "Ready")
        self.event(rel, "claim")
        item = self.item(rel)
        self.assertFalse(item["dispatchable"])
        self.assertEqual(item["display"], "Doing")
        self.assertEqual(item["attempt"]["number"], 1)
        self.assertEqual(item["attempt"]["status"], "Running")

    def test_dependency_must_be_done_before_claim(self):
        first = self.write_task("T-01")
        second = self.write_task("T-02", depends_on=(first,))
        self.authorize(first, second)
        reasons = self.item(second)["reasons"]
        self.assertTrue(any("依赖未完成" in reason for reason in reasons))
        with self.assertRaises(tb.TaskError):
            self.event(second, "claim")
        self.finish(first)
        self.assertTrue(self.item(second)["dispatchable"])
        self.event(second, "claim")
        self.assertEqual(self.item(second)["display"], "Doing")

    def test_live_task_blocks_overlapping_write_set(self):
        first = self.write_task("T-01", write_set=("scripts/shared.py",))
        second = self.write_task("T-02", write_set=("scripts/shared.py",))
        self.authorize(first, second)
        self.event(first, "claim")
        reasons = self.item(second)["reasons"]
        self.assertTrue(any("写集与进行中的任务冲突" in reason for reason in reasons))
        with self.assertRaises(tb.TaskError):
            self.event(second, "claim")
        self.event(first, "submit", evidence="证据")
        with self.assertRaises(tb.TaskError):
            self.event(second, "claim")
        self.event(first, "accept", evidence="验收")
        self.assertTrue(self.item(second)["dispatchable"])
        self.event(second, "claim")

    def test_missing_input_wait_until_its_producer_is_done(self):
        produced = "prd/generated.md"
        producer = self.write_task("T-01", outputs=(produced,))
        consumer = self.write_task("T-02", inputs=(produced,))
        self.authorize(producer, consumer)
        reasons = self.item(consumer)["reasons"]
        self.assertTrue(any("输入未就绪" in reason for reason in reasons))
        with self.assertRaises(tb.TaskError):
            self.event(consumer, "claim")
        self.finish(producer)
        self.assertTrue(self.item(consumer)["dispatchable"])
        self.event(consumer, "claim")

    def test_dropped_task_releases_output_for_replacement_without_rewriting_history(self):
        produced = "prd/generated.md"
        original = self.write_task("T-01", outputs=(produced,))
        self.authorize(original)
        self.event(original, "claim")
        self.event(original, "drop", reason="改用新的交付任务")
        original_bytes = (self.root / original).read_bytes()
        original_events = self.ledger_lines()

        replacement = self.write_task("T-02", outputs=(produced,))
        repo = tb.load_repository(self.root)
        self.assertTrue(repo.ok, repo.problems)
        self.assertEqual(repo.views[original].state, "Dropped")
        self.assertEqual(self.ledger_lines(), original_events)
        self.assertEqual((self.root / original).read_bytes(), original_bytes)

        tx.append_transaction(
            self.root,
            TX_ID,
            direction="out",
            kind="dispatch",
            body="由替代任务交付原产出。",
            reply_to=f"{TX_ID}-01-in",
            tasks=[replacement],
            at=AT,
        )
        self.assertTrue(self.item(replacement)["dispatchable"])
        self.finish(replacement)
        self.assertEqual(
            [line["event"] for line in self.ledger_lines()],
            ["claim", "drop", "claim", "submit", "accept"],
        )

    def test_dropped_producer_does_not_satisfy_missing_input(self):
        produced = "prd/generated.md"
        producer = self.write_task("T-01", outputs=(produced,))
        consumer = self.write_task("T-02", inputs=(produced,))
        self.authorize(producer, consumer)
        self.event(producer, "drop", reason="取消原产出")

        repo = tb.load_repository(self.root)
        self.assertFalse(repo.ok)
        self.assertTrue(
            any(consumer in p and "输入不存在且无任务声明产出" in p for p in repo.problems),
            repo.problems,
        )
        self.assertTrue(any("输入未就绪" in reason for reason in self.item(consumer)["reasons"]))

        replacement = self.write_task("T-03", outputs=(produced,))
        repo = tb.load_repository(self.root)
        self.assertTrue(repo.ok, repo.problems)
        self.assertFalse(self.item(consumer)["dispatchable"])
        self.assertTrue(any("输入未就绪" in reason for reason in self.item(consumer)["reasons"]))
        tx.append_transaction(
            self.root,
            TX_ID,
            direction="out",
            kind="dispatch",
            body="由新任务补齐缺失产出。",
            reply_to=f"{TX_ID}-01-in",
            tasks=[replacement],
            at=AT,
        )
        self.finish(replacement)
        self.assertTrue(self.item(consumer)["dispatchable"])
        self.event(consumer, "claim")

    def test_blocked_task_cannot_be_claimed_until_unblocked(self):
        rel = self.write_task()
        self.authorize(rel)
        self.event(rel, "block", reason="等待外部环境")
        self.assertEqual(self.item(rel)["display"], "Blocked")
        self.assertFalse(self.item(rel)["dispatchable"])
        with self.assertRaises(tb.TaskError):
            self.event(rel, "claim")
        self.event(rel, "unblock", evidence="环境已恢复")
        self.assertTrue(self.item(rel)["dispatchable"])
        self.event(rel, "claim")
        self.assertEqual(self.item(rel)["display"], "Doing")


class TaskLifecycleTests(TaskTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.rel = self.write_task("T-01", write_set=("docs/out.md",))
        self.authorize(self.rel)

    def test_claim_submit_accept_is_done(self):
        view = self.event(self.rel, "claim")[1]
        self.assertEqual(view.active.status, "Running")
        self.assertEqual(self.item(self.rel)["display"], "Doing")
        view = self.event(self.rel, "submit", evidence="候选 SHA + 验证记录")[1]
        self.assertEqual(view.active.status, "Submitted")
        self.assertEqual(view.active.evidence, "候选 SHA + 验证记录")
        self.assertEqual(self.item(self.rel)["display"], "Reviewing")
        view = self.event(self.rel, "accept", evidence="验收记录")[1]
        self.assertEqual(view.state, "Done")
        self.assertEqual(view.attempts[0].status, "Accepted")
        self.assertEqual(view.attempts[0].evidence, "验收记录")
        item = self.item(self.rel)
        self.assertEqual(item["display"], "Done")
        self.assertFalse(item["dispatchable"])
        self.assertEqual([line["seq"] for line in self.ledger_lines()], [1, 2, 3])
        self.assertEqual(
            [line["event"] for line in self.ledger_lines()],
            ["claim", "submit", "accept"],
        )

    def test_reject_then_retry_creates_a_second_attempt(self):
        self.event(self.rel, "claim")
        self.event(self.rel, "submit", evidence="第一次提交")
        view = self.event(self.rel, "reject", reason="缺少回归证据")[1]
        self.assertEqual(view.state, "Open")
        self.assertIsNone(view.active)
        self.assertEqual(view.attempts[0].status, "Rejected")
        self.assertEqual(view.attempts[0].evidence, "缺少回归证据")
        self.assertEqual(self.item(self.rel)["display"], "Ready")

        view = self.event(self.rel, "claim")[1]
        self.assertEqual(view.active.number, 2)
        self.assertEqual(view.active.status, "Running")
        self.event(self.rel, "submit", evidence="补齐回归证据")
        view = self.event(self.rel, "accept", evidence="验收通过")[1]
        self.assertEqual(view.state, "Done")
        self.assertEqual([a.status for a in view.attempts], ["Rejected", "Accepted"])
        self.assertEqual(len(self.ledger_lines()), 6)

    def test_abandon_allows_new_attempt(self):
        self.event(self.rel, "claim")
        view = self.event(self.rel, "abandon", reason="进程中断")[1]
        self.assertEqual(view.state, "Open")
        self.assertEqual(view.attempts[0].status, "Abandoned")
        view = self.event(self.rel, "claim")[1]
        self.assertEqual(view.active.number, 2)

    def test_illegal_transitions_write_nothing(self):
        self.event(self.rel, "claim")
        before = (self.root / tb.LEDGER_REL).read_bytes()
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "claim")
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "accept", evidence="跳过提交")
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "abandon")
        self.assertEqual((self.root / tb.LEDGER_REL).read_bytes(), before)
        self.event(self.rel, "submit", evidence="证据")
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "submit", evidence="重复提交")
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "abandon", reason="已经提交")
        self.assertEqual(len(self.ledger_lines()), 2)

        self.event(self.rel, "accept", evidence="验收")
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "claim")
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "drop", reason="已验收")
        self.assertEqual(len(self.ledger_lines()), 3)
        self.assertEqual(tb.load_repository(self.root).views[self.rel].state, "Done")

    def test_drop_cancels_live_attempt(self):
        self.event(self.rel, "claim")
        view = self.event(self.rel, "drop", reason="不再需要")[1]
        self.assertEqual(view.state, "Dropped")
        self.assertEqual(view.attempts[0].status, "Cancelled")
        self.assertEqual(view.attempts[0].evidence, "不再需要")
        self.assertIsNone(view.active)
        self.assertFalse(self.item(self.rel)["dispatchable"])

    def test_unblock_requires_an_existing_block(self):
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "unblock", evidence="没有阻塞")
        self.event(self.rel, "block", reason="等待外部环境")
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "block", reason="重复阻塞")
        view = self.event(self.rel, "drop", reason="取消")[1]
        self.assertIsNone(view.blocker)
        self.assertEqual(view.state, "Dropped")

    def test_definition_freezes_after_first_event(self):
        self.event(self.rel, "claim")
        path = self.root / self.rel
        path.write_text(
            path.read_text(encoding="utf-8").replace("完成示例工作。", "执行后改写目的。"),
            encoding="utf-8",
            newline="\n",
        )
        repo = tb.load_repository(self.root)
        self.assertFalse(repo.ok)
        self.assertTrue(any("任务已进入执行后必须冻结" in p for p in repo.problems))
        before = (self.root / tb.LEDGER_REL).read_bytes()
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "submit", evidence="被拒绝")
        self.assertEqual((self.root / tb.LEDGER_REL).read_bytes(), before)

    def test_corrupt_ledger_is_reported_and_blocks_append(self):
        self.event(self.rel, "claim")
        ledger = self.root / tb.LEDGER_REL
        first = ledger.read_text(encoding="utf-8")
        ledger.write_text(first + first, encoding="utf-8", newline="\n")
        repo = tb.load_repository(self.root)
        self.assertFalse(repo.ok)
        self.assertTrue(any("seq 应为连续递增" in p for p in repo.problems))
        before = ledger.read_bytes()
        with self.assertRaises(tb.TaskError):
            self.event(self.rel, "submit", evidence="不会写入")
        self.assertEqual(ledger.read_bytes(), before)

    def test_stale_live_attempt_emits_warning_without_writing(self):
        rel = self.write_task("T-02")
        self.authorize(rel)
        self.event(rel, "claim", at="2020-01-01T00:00:00+00:00")
        repo = tb.load_repository(self.root)
        with mock.patch.dict(os.environ, {"SSD_TASK_STALL_SECONDS": "1"}):
            warnings = tb.stall_warnings(self.root, repo)
        self.assertEqual(len(warnings), 1)
        self.assertIn(rel, warnings[0])
        self.assertIn("超过停滞阈值 1 秒", warnings[0])
        before = (self.root / tb.LEDGER_REL).read_bytes()
        self.assertFalse((self.root / tb.LEDGER_REL).stat().st_size == 0)
        self.assertEqual((self.root / tb.LEDGER_REL).read_bytes(), before)


class TaskCommandTests(TaskTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.rel = self.write_task()
        self.authorize(self.rel)

    def call(self, function, **options):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = function(self.root, SimpleNamespace(**options))
        return code, stdout.getvalue(), stderr.getvalue()

    def checker(self, *args):
        return subprocess.run(
            [sys.executable, str(CHECKER), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def test_scan_list_and_brief_json(self):
        code, out, err = self.call(commands.cmd_task_scan, json=True)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertTrue(data["enabled"])
        self.assertEqual(data["authorized"], [self.rel])
        self.assertEqual(len(data["tasks"]), 1)
        self.assertTrue(data["tasks"][0]["dispatchable"])

        code, out, err = self.call(commands.cmd_task_list, json=False)
        self.assertEqual(code, 0, err)
        self.assertIn("可派发", out)
        self.assertIn(self.rel, out)

        code, out, err = self.call(commands.cmd_task_brief, task_ref=self.rel, json=True)
        self.assertEqual(code, 0, err)
        brief = json.loads(out)
        self.assertEqual(brief["task"], self.rel)
        self.assertEqual(brief["display"], "Ready")
        self.assertTrue(brief["dispatchable"])
        self.assertEqual(brief["record"]["purpose"], "完成示例工作。")
        self.assertIn("## 操作约束", brief["brief"])
        self.assertIn("## 任务记录", brief["brief"])
        self.assertIn("写集（仅 SSD 侧声明）: （未声明 SSD 写集）", brief["brief"])
        self.assertIn("仅用于活动尝试间的保守冲突比较", brief["brief"])
        self.assertIn("不授予外部仓写权限，也不构成工具写保护", brief["brief"])
        self.assertIn("未声明 SSD 写集不等于外部只读", brief["brief"])

        code, out, err = self.call(commands.cmd_task_brief, task_ref="task/2026-12-20-demo/T-404.md", json=True)
        self.assertEqual(code, 1)
        self.assertIn("任务不存在", err)

    def test_task_event_command_usage_and_success(self):
        code, out, err = self.call(
            commands.cmd_task_event,
            task_ref=self.rel,
            task_event="claim",
            actor="worker",
            evidence=None,
            reason=None,
            at=AT,
        )
        self.assertEqual(code, 2)
        self.assertIn("用法错误", err)
        self.assertEqual(self.ledger_lines(), [])

        code, out, err = self.call(
            commands.cmd_task_event,
            task_ref=self.rel,
            task_event="accept",
            actor="agent:worker",
            evidence="提前验收",
            reason=None,
            at=AT,
        )
        self.assertEqual(code, 1)
        self.assertIn("校验失败", err)
        self.assertEqual(self.ledger_lines(), [])

        code, out, err = self.call(
            commands.cmd_task_event,
            task_ref=self.rel,
            task_event="claim",
            actor="agent:worker",
            evidence=None,
            reason=None,
            at=AT,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("已追加任务事件 claim", out)
        self.assertEqual(self.item(self.rel)["display"], "Doing")

    def test_verify_json_and_checker_gate(self):
        code, out, err = self.call(commands.cmd_task_verify, json=True)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertEqual((data["task_count"], data["event_count"]), (1, 0))
        self.assertEqual(data["problems"], [])

        self.event(self.rel, "claim")
        code, out, err = self.call(commands.cmd_task_verify, json=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["event_count"], 1)

        passed = self.checker("--json", "--root", str(self.root))
        self.assertEqual(passed.returncode, 0, passed.stderr)
        payload = json.loads(passed.stdout)
        self.assertEqual(payload["script"], "check-tasks.py")
        self.assertEqual(payload["status"], "pass")
        self.assertEqual((payload["task_count"], payload["event_count"]), (1, 1))

        (self.root / self.rel).write_text(
            (self.root / self.rel).read_text(encoding="utf-8").replace("完成示例工作。", "被改写的定义。"),
            encoding="utf-8",
            newline="\n",
        )
        failed = self.checker("--json", "--root", str(self.root))
        self.assertEqual(failed.returncode, 1)
        payload = json.loads(failed.stdout)
        self.assertEqual(payload["status"], "violation")
        self.assertGreater(payload["error_count"], 0)
        self.assertTrue(any("冻结" in error for error in payload["errors"]))

        usage = self.checker("--stage", "ready")
        self.assertEqual(usage.returncode, 2)

    def test_absent_task_directory_is_disabled_and_passes(self):
        empty = self.root / "empty"
        empty.mkdir()
        repo = tb.load_repository(empty)
        self.assertFalse(repo.enabled)
        self.assertTrue(repo.ok)
        result = self.checker("--json", "--root", str(empty))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["task_count"], 0)
        self.assertEqual(payload["status"], "pass")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
