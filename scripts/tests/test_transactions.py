"""Transaction append-only records: parsing, state derivation, CLI and gate.

The tests exercise the real filesystem contract: shared sequence allocation,
exclusive creation, explicit reply links, task closure checks and the JSON
projection consumed by ``ssdctl transaction scan`` / ``check-transactions.py``.
"""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SCRIPTS = Path(__file__).resolve().parents[1]
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from lib import commands, taskboard as tb, transactions as tx  # noqa: E402

REPO = SCRIPTS.parent
CHECKER = SCRIPTS / "check-transactions.py"
TX_ID = "2026-12-20-demo"
AT = "2026-12-20T14:05:00+08:00"


class TransactionTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="ssd_tx_")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        artifact = self.root / "prd" / "2026-12-20" / "demo.md"
        artifact.parent.mkdir(parents=True)
        artifact.write_text("# Demo\n", encoding="utf-8")
        self.artifact_ref = "prd/2026-12-20/demo.md"
        self.task_id = "T-01"

    def task_ref(self, task_id: str = "T-01", transaction_id: str = TX_ID) -> str:
        return f"task/{transaction_id}/{task_id}.md"

    def write_task(
        self,
        task_id: str = "T-01",
        *,
        transaction_id: str = TX_ID,
        depends_on=(),
        outputs=(),
        inputs=(),
        write_set=(),
        source: str | None = None,
    ) -> str:
        rel = self.task_ref(task_id, transaction_id)
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            f"# {task_id} 完成示例工作",
            "",
            f"> **事务**: {transaction_id}",
            f"> **来源**: {source or self.artifact_ref}",
            "> **目的**: 完成示例工作。",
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
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        return rel

    def task_event(self, event: str, task_id: str = "T-01", **options):
        options.setdefault("actor", "agent:worker")
        options.setdefault("at", AT)
        return tb.append_event(self.root, self.task_ref(task_id), event, **options)

    def finish_task(self, task_id: str = "T-01") -> None:
        self.task_event("claim", task_id)
        self.task_event("submit", task_id, evidence="候选 SHA 与验证证据")
        self.task_event("accept", task_id, evidence="验收记录")

    def append(self, direction="in", kind="request", body="外部输入正文", at=AT, **options):
        return tx.append_transaction(
            self.root,
            TX_ID,
            direction=direction,
            kind=kind,
            body=body,
            at=at,
            **options,
        )

    def records(self) -> list[str]:
        directory = self.root / "transaction"
        if not directory.exists():
            return []
        return sorted(path.name for path in directory.glob("*.md"))


class TransactionAppendTests(TransactionTestCase):
    def test_absent_directory_is_valid_and_disabled(self):
        result = tx.validate_repository(self.root)
        self.assertFalse(result.enabled)
        self.assertTrue(result.ok)
        self.assertEqual((result.records, result.views), ([], {}))

    def test_first_append_creates_unique_01_in_record(self):
        path, view = self.append(body="  请评估通知合并。\r\n第二行  ")
        self.assertEqual(path.relative_to(self.root).as_posix(), f"transaction/{TX_ID}-01-in.md")
        self.assertEqual(view.state, "Open")
        self.assertIsNone(view.outcome)
        raw = path.read_bytes()
        self.assertNotIn(b"\r", raw)
        text = raw.decode("utf-8")
        self.assertTrue(text.startswith(f"# Transaction {TX_ID} #01 in\n"))
        self.assertIn("> **方向**: in\n", text)
        self.assertIn("> **类型**: request\n", text)
        self.assertIn(f"> **时间**: {AT}\n", text)
        self.assertTrue(text.endswith("## 内容\n\n请评估通知合并。\n第二行\n"))
        self.assertEqual(view.records[0].body, "请评估通知合并。\n第二行")

        result = tx.validate_repository(self.root)
        self.assertTrue(result.enabled)
        self.assertTrue(result.ok, result.problems)
        self.assertEqual(result.views[TX_ID].state, "Open")

    def test_index_is_shared_across_directions_and_reopens_after_close(self):
        self.write_task()
        self.append()
        _, view = self.append("in", "feedback", body="补充：也要覆盖短信。")
        self.assertEqual([r.index for r in view.records], [1, 2])
        self.assertEqual(view.state, "Open")

        _, view = self.append("out", "reply", body="收到，待排期。", reply_to=f"{TX_ID}-02-in")
        self.assertEqual(view.last.index, 3)
        self.assertEqual(view.state, "Pending")

        _, view = self.append("in", "feedback", body="补充：短信模板已确认。")
        self.assertEqual(view.last.index, 4)
        self.assertEqual(view.state, "Open")

        task_ref = self.task_ref()
        _, view = self.append(
            "out", "dispatch", body="开始实现。", reply_to=f"{TX_ID}-04-in", tasks=task_ref
        )
        self.assertEqual(view.last.index, 5)
        self.assertEqual(view.state, "Progressing")
        self.assertEqual(view.tasks, (task_ref,))

        # Task progress does not rewrite the transaction record: the state stays Progressing.
        self.finish_task()
        self.assertEqual(
            tb.load_repository(self.root).views[task_ref].state, "Done"
        )
        self.assertEqual(tx.validate_repository(self.root).views[TX_ID].state, "Progressing")

        _, view = self.append(
            "out",
            "close",
            body="PRD 已就绪。",
            reply_to=f"{TX_ID}-04-in",
            outcome="converted",
            refs=self.artifact_ref,
        )
        self.assertEqual(view.last.index, 6)
        self.assertEqual((view.state, view.outcome), ("Closed", "converted"))
        self.assertEqual(self.records()[-1], f"{TX_ID}-06-out.md")

        _, view = self.append("in", "feedback", body="上线后再看一次。")
        self.assertEqual(view.last.index, 7)
        self.assertEqual((view.state, view.outcome), ("Open", None))

        _, view = self.append("in", "withdraw", body="需求撤回。")
        self.assertEqual(view.last.index, 8)
        self.assertEqual((view.state, view.outcome), ("Withdrawing", None))
        _, view = self.append(
            "out",
            "close",
            body="已确认撤回。",
            reply_to=f"{TX_ID}-08-in",
            outcome="withdrawn",
        )
        self.assertEqual(view.last.index, 9)
        self.assertEqual((view.state, view.outcome), ("Closed", "withdrawn"))
        self.assertEqual(len(self.records()), 9)

    def test_close_and_withdraw_require_all_related_tasks_terminal(self):
        task_ref = self.write_task()
        self.append()
        self.append(
            "out", "dispatch", body="派发。", reply_to=f"{TX_ID}-01-in", tasks=task_ref
        )
        with self.assertRaises(tx.TransactionError) as closing:
            self.append(
                "out",
                "close",
                body="提前收口。",
                reply_to=f"{TX_ID}-01-in",
                outcome="answered",
            )
        self.assertIn("Done 或 Dropped", str(closing.exception))
        self.assertIn("Open", str(closing.exception))

        # Withdrawal is a phase: the transaction waits for its work to be settled.
        _, view = self.append("in", "withdraw", body="提前撤回。")
        self.assertEqual(view.state, "Withdrawing")
        before = self.records()
        with self.assertRaises(tx.TransactionError) as closing_withdrawn:
            self.append(
                "out",
                "close",
                body="撤回完成。",
                reply_to=f"{TX_ID}-03-in",
                outcome="withdrawn",
            )
        self.assertIn("Done 或 Dropped", str(closing_withdrawn.exception))
        self.assertIn("Open", str(closing_withdrawn.exception))
        self.assertEqual(self.records(), before)

        self.task_event("drop", reason="外部撤回，任务取消")
        self.assertEqual(tb.load_repository(self.root).views[task_ref].state, "Dropped")
        _, view = self.append(
            "out",
            "close",
            body="任务已取消，撤回完成。",
            reply_to=f"{TX_ID}-03-in",
            outcome="withdrawn",
        )
        self.assertEqual((view.last.index, view.state, view.outcome), (4, "Closed", "withdrawn"))

    def test_converted_requires_existing_reference_and_close_validates_outcome(self):
        self.append()
        reply_to = f"{TX_ID}-01-in"

        with self.assertRaises(tx.TransactionError) as missing_ref:
            self.append(
                "out", "close", body="已转化。", reply_to=reply_to, outcome="converted"
            )
        self.assertIn("converted", str(missing_ref.exception))
        self.assertEqual(self.records(), [f"{TX_ID}-01-in.md"])

        with self.assertRaises(tx.TransactionError) as absent_ref:
            self.append(
                "out",
                "close",
                body="已转化。",
                reply_to=reply_to,
                outcome="converted",
                refs="prd/2026-12-20/missing.md",
            )
        self.assertIn("引用不存在", str(absent_ref.exception))

        with self.assertRaises(tx.TransactionError) as bad_outcome:
            self.append(
                "out", "close", body="未知结果。", reply_to=reply_to, outcome="done"
            )
        self.assertIn("结果只能是", str(bad_outcome.exception))
        self.assertEqual(self.records(), [f"{TX_ID}-01-in.md"])

        _, view = self.append(
            "out",
            "close",
            body="已转化。",
            reply_to=reply_to,
            outcome="converted",
            refs=self.artifact_ref,
        )
        self.assertEqual((view.state, view.outcome), ("Closed", "converted"))

    def test_non_close_outcomes_and_tasks_are_rejected_atomically(self):
        self.write_task()
        self.append()
        reply_to = f"{TX_ID}-01-in"
        with self.assertRaises(tx.TransactionError) as outcome:
            self.append("out", "reply", body="答复。", reply_to=reply_to, outcome="answered")
        self.assertIn("只有 out/close", str(outcome.exception))
        self.assertEqual(self.records(), [f"{TX_ID}-01-in.md"])

        with self.assertRaises(tx.TransactionError) as taskless:
            self.append("out", "continue", body="继续。", reply_to=reply_to)
        self.assertIn("必须用 `任务`", str(taskless.exception))

        with self.assertRaises(tx.TransactionError) as withdraw_tasks:
            self.append("in", "withdraw", body="撤回。", tasks=self.task_ref())
        self.assertIn("不应写 `任务`", str(withdraw_tasks.exception))
        self.assertEqual(self.records(), [f"{TX_ID}-01-in.md"])

    def test_new_transaction_first_record_and_usage_errors(self):
        with self.assertRaises(tx.TransactionError) as out_first:
            self.append("out", "reply", body="无输入先答复。", reply_to=f"{TX_ID}-01-in")
        self.assertIn("第一条记录必须是 in", str(out_first.exception))

        with self.assertRaises(tx.TransactionError) as withdraw_first:
            self.append("in", "withdraw", body="无输入先撤回。")
        self.assertIn("第一条记录必须是 in/request 或 in/feedback", str(withdraw_first.exception))
        self.assertEqual(self.records(), [])

        cases = [
            ({"direction": "sideways", "kind": "request"}, "只能是 in 或 out"),
            ({"direction": "in", "kind": "close"}, "不接受 --kind close"),
            ({"direction": "in", "kind": "request", "body": " \n\t"}, "内容不能为空"),
            ({"direction": "in", "kind": "request", "at": "2026-12-20T14:05:00"}, "--at 应为带时区"),
        ]
        for overrides, needle in cases:
            with self.subTest(needle=needle), self.assertRaises(tx.TransactionUsageError) as usage:
                self.append(**overrides)
            self.assertIn(needle, str(usage.exception))
        self.assertEqual(self.records(), [])

    def test_explicit_reply_link_must_exist_and_point_backwards(self):
        self.append()
        reply_to = f"{TX_ID}-01-in"
        with self.assertRaises(tx.TransactionError) as missing:
            self.append("out", "reply", body="答复。", reply_to=f"{TX_ID}-00-in")
        self.assertIn("回复", str(missing.exception))
        with self.assertRaises(tx.TransactionError) as no_reply:
            self.append("out", "reply", body="答复。")
        self.assertIn("out 记录必须用 `回复`", str(no_reply.exception))
        self.assertEqual(self.records(), [f"{TX_ID}-01-in.md"])

        path, view = self.append("out", "reply", body="答复。", reply_to=reply_to)
        self.assertEqual(view.state, "Pending")
        _, view = self.append(
            "out", "reply", body="追问。", reply_to=f"{TX_ID}-02-out"
        )
        self.assertEqual((view.last.index, view.state), (3, "Pending"))
        self.assertEqual(len(self.records()), 3)

        from dataclasses import replace

        second = view.records[1]
        forward = replace(second, reply_to=second.record_id)
        with self.assertRaises(tx.TransactionError) as forward_error:
            tx.validate_history(self.root, [view.records[0], forward])
        self.assertIn("必须指向序号更小", str(forward_error.exception))

    def test_closed_transaction_rejects_direct_out_and_withdraw(self):
        self.append()
        _, view = self.append("in", "withdraw", body="撤回。")
        self.assertEqual(view.state, "Withdrawing")
        before = self.records()
        with self.assertRaises(tx.TransactionError) as during_withdrawal:
            self.append(
                "out", "reply", body="迟到的答复。", reply_to=f"{TX_ID}-02-in"
            )
        self.assertIn("Withdrawing", str(during_withdrawal.exception))
        _, view = self.append(
            "out",
            "close",
            body="已确认撤回。",
            reply_to=f"{TX_ID}-02-in",
            outcome="withdrawn",
        )
        self.assertEqual(view.state, "Closed")
        self.assertEqual(view.outcome, "withdrawn")
        before = self.records()

        with self.assertRaises(tx.TransactionError) as after_close:
            self.append(
                "out",
                "reply",
                body="迟到的答复。",
                reply_to=f"{TX_ID}-02-in",
            )
        self.assertIn("已 Closed", str(after_close.exception))
        with self.assertRaises(tx.TransactionError) as withdraw_again:
            self.append("in", "withdraw", body="重复撤回。")
        self.assertIn("已 Closed", str(withdraw_again.exception))
        self.assertEqual(self.records(), before)

    def test_withdrawing_rejects_ordinary_inputs_without_writing(self):
        self.append()
        _, view = self.append("in", "withdraw", body="撤回。")
        self.assertEqual(view.state, "Withdrawing")
        before = {
            path.name: path.read_bytes()
            for path in (self.root / "transaction").glob("*.md")
        }

        for kind in ("request", "feedback"):
            with self.subTest(kind=kind):
                with self.assertRaises(tx.TransactionError) as rejected:
                    self.append("in", kind, body="撤回期间到达的普通输入。")
                self.assertIn("只允许追加 out/close", str(rejected.exception))
                self.assertEqual(
                    {
                        path.name: path.read_bytes()
                        for path in (self.root / "transaction").glob("*.md")
                    },
                    before,
                )

        # A hand-written record that bypasses append is still rejected on replay.
        forged = self.root / "transaction" / f"{TX_ID}-03-in.md"
        forged.write_text(
            before[f"{TX_ID}-02-in.md"].decode("utf-8")
            .replace("#02 in", "#03 in")
            .replace("> **类型**: withdraw", "> **类型**: feedback"),
            encoding="utf-8",
            newline="\n",
        )
        result = tx.validate_repository(self.root)
        self.assertFalse(result.ok)
        self.assertIn("只允许追加 out/close", "\n".join(result.problems))

        # The valid closure still works from the original withdrawal history.
        forged.unlink()
        _, closed = self.append(
            "out",
            "close",
            body="已确认撤回。",
            reply_to=f"{TX_ID}-02-in",
            outcome="withdrawn",
        )
        self.assertEqual((closed.state, closed.outcome), ("Closed", "withdrawn"))

    def test_append_retries_when_the_candidate_index_already_exists(self):
        self.append()
        self.append("out", "reply", body="答复。", reply_to=f"{TX_ID}-01-in")
        original_open = Path.open

        def racing_open(path_self, mode="r", *args, **kwargs):
            if path_self.name == f"{TX_ID}-03-in.md" and mode == "x":
                with original_open(path_self, "x", encoding="utf-8", newline="\n") as stream:
                    stream.write(
                        f"# Transaction {TX_ID} #03 in\n\n"
                        "> **方向**: in\n"
                        "> **类型**: feedback\n"
                        f"> **时间**: {AT}\n\n"
                        "## 内容\n\n并发写入者的记录。\n"
                    )
                raise FileExistsError(str(path_self))
            return original_open(path_self, mode, *args, **kwargs)

        from unittest import mock

        with mock.patch.object(Path, "open", racing_open):
            path, view = self.append("in", "feedback", body="并发重试后仍追加。")
        self.assertEqual(path.name, f"{TX_ID}-04-in.md")
        self.assertEqual(view.last.index, 4)
        self.assertTrue((self.root / "transaction" / f"{TX_ID}-03-in.md").exists())
        self.assertEqual([record.index for record in view.records], [1, 2, 3, 4])
        self.assertEqual(view.state, "Open")


class TransactionValidationTests(TransactionTestCase):
    def test_duplicate_index_and_reused_index_are_rejected(self):
        first_path, _ = self.append()
        record = tx.parse_record(first_path, self.root)
        from dataclasses import replace

        duplicate = replace(
            record,
            path=f"transaction/{TX_ID}-01-out.md",
            record_id=f"{TX_ID}-01-out",
            direction="out",
            kind="reply",
            reply_to=record.record_id,
        )
        with self.assertRaises(tx.TransactionError) as duplicate_error:
            tx.validate_history(self.root, [record, duplicate])
        self.assertIn("重复", str(duplicate_error.exception))

        # A gap is legal; the next append fills max(index)+1, never a hole.
        path = self.root / "transaction" / f"{TX_ID}-03-in.md"
        path.write_text(
            first_path.read_text(encoding="utf-8").replace("#01 in", "#03 in"),
            encoding="utf-8",
            newline="\n",
        )
        result = tx.validate_repository(self.root)
        self.assertTrue(result.ok, result.problems)
        self.assertEqual(result.views[TX_ID].last.index, 3)
        new_path, view = self.append("in", "feedback", body="跳到 04。")
        self.assertEqual(new_path.name, f"{TX_ID}-04-in.md")
        self.assertEqual([r.index for r in view.records], [1, 3, 4])

    def test_repository_gate_reports_bad_names_nested_files_and_bad_records(self):
        directory = self.root / "transaction"
        directory.mkdir()
        (directory / "README.md").write_text("# 说明\n", encoding="utf-8", newline="\n")
        (directory / "loose.md").write_text("# 名字不对\n", encoding="utf-8", newline="\n")
        nested = directory / "nested"
        nested.mkdir()
        (nested / f"{TX_ID}-01-in.md").write_text("# nested\n", encoding="utf-8")
        (directory / f"{TX_ID}-03-in.md").write_text("没有标题\n", encoding="utf-8", newline="\n")

        result = tx.validate_repository(self.root)
        self.assertTrue(result.enabled)
        self.assertFalse(result.ok)
        joined = "\n".join(result.problems)
        self.assertIn("loose.md: 文件名应为", joined)
        self.assertIn("不允许子目录", joined)
        self.assertIn("首行应为一级标题", joined)

    def test_parse_rejects_line_endings_metadata_and_body_errors(self):
        valid = (
            f"# Transaction {TX_ID} #01 in\n\n"
            "> **方向**: in\n> **类型**: request\n"
            f"> **时间**: {AT}\n\n## 内容\n\n正文。\n"
        )
        path = self.root / "transaction" / f"{TX_ID}-01-in.md"
        path.parent.mkdir()
        mutations = {
            "CRLF": (valid.replace("\n", "\r\n"), "LF 行尾"),
            "未知字段": (valid.replace("> **类型**: request", "> **类型**: request\n> **优先级**: 高"), "未知字段"),
            "字段重复": (valid.replace("> **类型**: request", "> **类型**: request\n> **类型**: feedback"), "字段 `类型` 重复"),
            "缺内容段": (valid.replace("## 内容\n\n正文。\n", "正文。\n"), "缺少 `## 内容`"),
            "空正文": (valid.replace("正文。\n", "\n"), "`## 内容` 不能为空"),
            "时间缺时区": (valid.replace(AT, "2026-12-20T14:05:00"), "带时区"),
            "方向与后缀不符": (valid.replace("> **方向**: in", "> **方向**: out"), "不一致"),
            "错误类型": (valid.replace("request", "close"), "不接受类型"),
        }
        for label, (text, needle) in mutations.items():
            with self.subTest(label=label):
                path.write_text(text, encoding="utf-8", newline="")
                with self.assertRaises(tx.TransactionError) as error:
                    tx.parse_record(path, self.root)
                self.assertIn(needle, str(error.exception))

    def test_task_reference_shape_plan_and_membership_are_validated(self):
        self.write_task()
        other = self.write_task(transaction_id="2026-12-21-other")
        self.append()
        base = dict(direction="out", kind="continue", body="继续。", reply_to=f"{TX_ID}-01-in")
        for task_ref, needle in [
            ("plan/missing.md#T-demo-1", "任务引用应为"),
            (self.task_ref("T-missing"), "任务不存在"),
            (f"task/{TX_ID}/bad.md", "任务引用应为"),
            (other, "不属于本事务"),
        ]:
            with self.subTest(task_ref=task_ref), self.assertRaises(tx.TransactionError) as error:
                self.append(tasks=task_ref, **base)
            self.assertIn(needle, str(error.exception))
        self.assertEqual(self.records(), [f"{TX_ID}-01-in.md"])

    def test_references_must_be_existing_repo_relative_posix_paths(self):
        self.append()
        base = dict(
            direction="out", kind="reply", body="答复。", reply_to=f"{TX_ID}-01-in"
        )
        for ref, needle in [
            ("../outside.md", "引用路径非法"),
            ("/absolute.md", "仓库相对 POSIX 路径"),
            ("C:\\temp\\x.md", "仓库相对 POSIX 路径"),
            ("missing/file.md", "引用不存在"),
        ]:
            with self.subTest(ref=ref), self.assertRaises(tx.TransactionError) as error:
                self.append(refs=ref, **base)
            self.assertIn(needle, str(error.exception))


class TransactionCommandTests(TransactionTestCase):
    def run_append(self, **overrides):
        values = dict(
            transaction_id=TX_ID,
            direction="in",
            kind="request",
            reply_to=None,
            refs=None,
            tasks=None,
            outcome=None,
            text="外部输入正文",
            at=AT,
        )
        values.update(overrides)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = commands.cmd_transaction_append(self.root, SimpleNamespace(**values))
        return code, out.getvalue(), err.getvalue()

    def run_scan(self, json_mode=True):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = commands.cmd_transaction_scan(self.root, SimpleNamespace(json=json_mode))
        return code, out.getvalue(), err.getvalue()

    def test_append_and_scan_exit_codes_and_json_projection(self):
        code, stdout, _ = self.run_scan()
        self.assertEqual(code, 0)
        payload = json.loads(stdout)
        self.assertEqual((payload["ok"], payload["enabled"]), (True, False))
        self.assertEqual(payload["transactions"], [])

        code, stdout, stderr = self.run_append()
        self.assertEqual(code, 0, stderr)
        self.assertIn(f"transaction/{TX_ID}-01-in.md", stdout)
        self.assertIn("Open", stdout)

        code, stdout, stderr = self.run_append(direction="in", kind="close")
        self.assertEqual(code, 2)
        self.assertIn("用法错误", stderr)
        self.assertEqual(len(self.records()), 1)

        code, stdout, stderr = self.run_append(
            direction="out", kind="reply", text="答复。", reply_to=f"{TX_ID}-01-in"
        )
        self.assertEqual(code, 0, stderr)

        code, stdout, _ = self.run_scan()
        self.assertEqual(code, 0)
        payload = json.loads(stdout)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["enabled"])
        self.assertEqual(payload["problems"], [])
        item = payload["transactions"][0]
        self.assertEqual(item["id"], TX_ID)
        self.assertEqual(item["state"], "Pending")
        self.assertIsNone(item["outcome"])
        self.assertEqual(item["record_count"], 2)
        self.assertEqual(item["last_record"], f"{TX_ID}-02-out")
        self.assertEqual(item["tasks"], [])
        self.assertEqual(payload["transactions"], sorted(payload["transactions"], key=lambda x: x["id"]))

        code, stdout, _ = self.run_scan(json_mode=False)
        self.assertEqual(code, 0)
        self.assertIn(f"{TX_ID}  Pending", stdout)

    def test_append_exit_1_has_no_partial_write_and_scan_reports_corruption(self):
        self.run_append()
        before = self.records()
        code, _, stderr = self.run_append(
            direction="out",
            kind="close",
            outcome="converted",
            reply_to=f"{TX_ID}-01-in",
            text="空引用。",
            at=AT,
        )
        self.assertEqual(code, 1)
        self.assertIn("记录未写入", stderr)
        self.assertIn("converted", stderr)
        self.assertEqual(self.records(), before)

        (self.root / "transaction" / "bad.md").write_text("oops\n", encoding="utf-8")
        code, stdout, stderr = self.run_scan()
        self.assertEqual(code, 1)
        payload = json.loads(stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["transactions"][0]["state"], "Open")
        self.assertIn("bad.md", stderr)

    def test_check_transactions_cli_json_status_and_counts(self):
        def run_checker():
            return subprocess.run(
                [sys.executable, str(CHECKER), "--root", str(self.root), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

        completed = run_checker()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(
            {k: payload[k] for k in ("script", "status", "exit_code", "error_count", "transaction_count", "record_count")},
            {
                "script": "check-transactions.py",
                "status": "pass",
                "exit_code": 0,
                "error_count": 0,
                "transaction_count": 0,
                "record_count": 0,
            },
        )

        self.append()
        self.append("out", "reply", body="答复。", reply_to=f"{TX_ID}-01-in")
        completed = run_checker()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual((payload["transaction_count"], payload["record_count"]), (1, 2))

        bad = self.root / "transaction" / f"{TX_ID}-03-in.md"
        bad.write_text("bad\n", encoding="utf-8")
        completed = run_checker()
        self.assertEqual(completed.returncode, 1)
        payload = json.loads(completed.stdout)
        self.assertEqual((payload["status"], payload["exit_code"]), ("violation", 1))
        self.assertEqual(payload["error_count"], len(payload["errors"]))
        self.assertGreaterEqual(payload["error_count"], 1)

    def test_check_transactions_cli_usage_errors_exit_2(self):
        for extra in (["--root", str(self.root / "missing")], ["--unknown"], ["--stage", "ready"]):
            with self.subTest(extra=extra):
                completed = subprocess.run(
                    [sys.executable, str(CHECKER), *extra],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                self.assertEqual(completed.returncode, 2, completed.stdout)


if __name__ == "__main__":
    unittest.main()
