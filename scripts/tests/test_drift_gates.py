"""Contract drift gates for task definitions, transactions and the CLI.

The tests compare both sides of each contract instead of freezing a rendered view:
schema template fields against parser constants, the CLI against the single command
table in AGENTS.md §3.6. Plan 已退役, 不再有模板/制品/判据漂移项。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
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


class RetiredPlanDerivedViewTest(unittest.TestCase):
    """退役 Plan 不再进入派生统计与 deep 学习台账语料。"""

    def _run(self, script: str, *args: str) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["NO_COLOR"] = "1"
        env["PYTHONUTF8"] = "1"
        return subprocess.run(
            [sys.executable, str(SCRIPTS / script), *args],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def test_sync_stats_counts_and_renders_only_active_layers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            active = {
                "prd/2026-01-01/alpha.md": "> **状态**: Draft\n",
                "tech_design/2026-01-01-alpha/README.md": "> **状态**: Ready\n",
                "test_cases/2026-01-01/alpha.md": "| **状态** | Implemented |\n",
            }
            # 退役层故意留一份旧式制品:若统计器仍认 plan/,总数与渲染都会露馅。
            retired = "plan/2026-01-01-alpha/alpha.md"
            active[retired] = "> **状态**: Deprecated\n"
            for rel, text in active.items():
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
            readme = root / "README.md"
            readme.write_text(
                "# 演示仓\n\n<!-- prd-stats:begin -->\n"
                "| Layer 4 | Plan | 1 | Deprecated 1 |\n"
                "<!-- prd-stats:end -->\n",
                encoding="utf-8",
                newline="\n",
            )

            written = self._run("sync-stats.py", "--root", str(root))
            self.assertEqual(written.returncode, 0, written.stdout + written.stderr)
            self.assertIn("PRD 1 / TD 1 / Test 1", written.stdout)
            self.assertNotIn("plan", written.stdout.lower())
            rendered = readme.read_text(encoding="utf-8")
            for row in ("| PRD | 1 |", "| Tech Design | 1 |", "| Test Case | 1 |"):
                self.assertIn(row, rendered)
            self.assertNotIn("Plan", rendered)
            self.assertNotIn("Layer 3", rendered)

            checked = self._run(
                "sync-stats.py", "--json", "--check", "--root", str(root)
            )
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            payload = json.loads(checked.stdout)
            self.assertEqual(payload["status"], "pass")
            self.assertEqual(
                payload["counts"],
                {"prd": 1, "tech_design": 1, "test": 1, "matrix_edges": 0},
            )
            self.assertNotIn("plan", payload["counts"])
            without_root = {k: v for k, v in payload.items() if k != "root"}
            self.assertNotIn("Plan", json.dumps(without_root, ensure_ascii=False))

    def test_deep_scan_ignores_retired_plan_corpus(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            active = root / "prd" / "2026-01-01" / "alpha.md"
            active.parent.mkdir(parents=True)
            active.write_text("# Alpha\n", encoding="utf-8", newline="\n")
            retired = root / "plan" / "2026-01-01-alpha" / "alpha.md"
            retired.parent.mkdir(parents=True)
            retired.write_text("# 退役计划\n", encoding="utf-8", newline="\n")

            result = self._run(
                "deep-scan.py",
                "--root",
                str(root),
                "--fingerprint-mode",
                "worktree",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("corpus_dirs=prd\n", result.stdout)
            self.assertNotIn("plan", result.stdout.lower())
            inventory = (root / "deep" / "INDEX.md").read_text(encoding="utf-8")
            self.assertIn("prd/2026-01-01/alpha.md", inventory)
            self.assertNotIn("plan/", inventory)
            self.assertNotIn("| Plan |", inventory)


if __name__ == "__main__":
    unittest.main()
