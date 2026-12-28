"""Contract drift gates for task definitions, transactions, Plan and the CLI.

The tests compare both sides of each contract instead of freezing a rendered view:
schema template fields against parser constants, the CLI against the single command
table in AGENTS.md §3.6, and Plan templates/artifacts against the active criteria.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ssdctl  # noqa: E402
from lib import taskboard, transactions  # noqa: E402


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def _template_fields(relative: str) -> tuple[str, ...]:
    """Return blockquote metadata keys in the first fenced Markdown template."""
    in_template = False
    fields: list[str] = []
    for line in _read(relative).splitlines():
        if line.startswith("```"):
            if in_template:
                break
            in_template = line.strip() == "```markdown"
            continue
        if in_template:
            match = re.match(r"^> \*\*([^*]+)\*\*:", line)
            if match:
                fields.append(match.group(1))
    return tuple(fields)


def _subparsers(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action.choices
    raise AssertionError(f"parser has no subcommands: {parser.prog}")


def _documented_commands(text: str) -> tuple[set[str], dict[str, set[str]]]:
    top: set[str] = set()
    nested: dict[str, set[str]] = {"task": set(), "transaction": set()}
    for line in text.splitlines():
        match = re.match(r"bash scripts/ssdctl\.sh\s+(.+)", line)
        if not match:
            continue
        tokens = match.group(1).split()
        head = tokens[0]
        if head in nested:
            top.add(head)
            # `task claim|submit|...` documents alternatives on one line.
            nested[head].update(tokens[1].split("|"))
        else:
            top.add(head)
    return top, nested


def _index_table_shape(relative: str) -> tuple[tuple[str, ...], list[tuple[str, ...]]]:
    lines = _read(relative).splitlines()
    for index, line in enumerate(lines):
        if line.startswith("| # |"):
            header = tuple(cell.strip() for cell in line.strip().strip("|").split("|"))
            rows: list[tuple[str, ...]] = []
            for row in lines[index + 1 :]:
                if not row.startswith("|"):
                    break
                cells = tuple(cell.strip() for cell in row.strip().strip("|").split("|"))
                if not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                    rows.append(cells)
            return header, rows
    raise AssertionError(f"{relative}: 找不到变更索引表头")


class ContractDriftTest(unittest.TestCase):
    def test_task_schema_template_matches_taskboard_meta(self) -> None:
        self.assertEqual(_template_fields("schema/task.md"), taskboard.META_KEYS)
        self.assertNotIn("状态", taskboard.META_KEYS)

    def test_transaction_schema_template_matches_transaction_meta(self) -> None:
        self.assertEqual(_template_fields("schema/transaction.md"), transactions.META_KEYS)

    def test_agents_command_table_matches_cli(self) -> None:
        documented_top, documented_nested = _documented_commands(_read("AGENTS.md"))
        choices = _subparsers(ssdctl.build_parser())
        self.assertEqual(documented_top, set(choices))
        for family, documented in documented_nested.items():
            self.assertEqual(documented, set(_subparsers(choices[family])))

    def test_workflow_points_to_command_table_without_copying_shell_commands(self) -> None:
        workflow = _read("WORKFLOW.md")
        self.assertIn("AGENTS.md §3.6", workflow)
        copied = [
            line
            for line in workflow.splitlines()
            if re.search(r"bash scripts/ssdctl\.sh\s+(task|transaction)\b", line)
        ]
        self.assertEqual([], copied, "WORKFLOW.md 不得复制 AGENTS.md §3.6 的命令清单")

    def test_plan_template_has_no_task_status_column(self) -> None:
        criteria = {
            item["id"]: item
            for item in json.loads(_read("schema/criteria.json"))["criteria"]
        }
        columns = criteria["PLAN-TASK-COLUMNS"]["params"]["regex"]
        absent = criteria["PLAN-TASK-STATE"]["params"]["regex"]
        lines = _read("schema/plan.md").splitlines()
        self.assertTrue(any(re.search(columns, line) for line in lines))
        self.assertEqual([], [line for line in lines if re.search(absent, line)])
        header, rows = _index_table_shape("schema/plan.md")
        self.assertEqual(7, len(header))
        self.assertNotIn("状态", header)
        self.assertTrue(rows)
        self.assertTrue(all(len(row) == len(header) for row in rows))

    def test_plan_checklists_match_criteria_titles(self) -> None:
        criteria = {
            item["id"]: item["title"]
            for item in json.loads(_read("schema/criteria.json"))["criteria"]
            if item["layer"] == "plan"
        }
        listed: dict[str, str] = {}
        for line in _read("schema/plan-checklist.md").splitlines():
            match = re.match(r"^\| (PLAN-[A-Z0-9-]+) \| 判据项 \| (.+?) \| 机器 \|$", line)
            if match:
                listed[match.group(1)] = match.group(2)
        self.assertEqual(criteria, listed)

    def test_sample_plan_indexes_follow_template_without_status_column(self) -> None:
        for path in sorted((REPO_ROOT / "plan").glob("*/**/*.md")):
            relative = path.relative_to(REPO_ROOT).as_posix()
            if "变更索引" not in path.read_text(encoding="utf-8"):
                continue
            with self.subTest(plan=relative):
                header, rows = _index_table_shape(relative)
                self.assertEqual(
                    ("#", "文件路径", "类型", "遵循决策", "验证", "同提交组", "依赖"),
                    header,
                )
                self.assertTrue(rows)
                self.assertTrue(all(len(row) == len(header) for row in rows))

    def test_active_contracts_do_not_reference_removed_task_engine(self) -> None:
        removed = (
            "scripts/lib/tasks.py",
            "scripts/lib/brief.py",
            "scripts/lib/ledger.py",
            "scripts/lib/checklists.py",
            "scripts/lib/change_criteria.py",
            "scripts/sync-prd.py",
            "dispatch-plan",
            "task advance --to Done",
        )
        documents = (
            "AGENTS.md",
            "WORKFLOW.md",
            "README.md",
            "schema/plan.md",
            "schema/plan-checklist.md",
            "schema/task.md",
            "schema/transaction.md",
            "task/README.md",
            "transaction/README.md",
        )
        for document in documents:
            text = _read(document)
            for token in removed:
                with self.subTest(document=document, token=token):
                    self.assertNotIn(token, text)


if __name__ == "__main__":
    unittest.main()
