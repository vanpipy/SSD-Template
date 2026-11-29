"""Round 10 · Lane-C:机器腿的**仓限定脚本项**与 claim 时的存量一致性。

需求集:`.swarm/requirements/round10-fork-findings-remediation.md`
(§0 R10-D5 / §1 REQ-5 与 REQ-11 机器侧 / §2 IF-3)。

判别点(每条都能在行为被改坏时变红):

1. `script:<id>@<标识>` 形态可解析,id 与标识各自独立(IF-3 / REQ-5);
2. 非法形态逐条指名拒绝(`script:Bad_ID` / `script:x@y z` / `script:` / `script:x@`);
3. 命令取自 `schema/repo-scripts.json`,**cwd = 该标识登记的本地路径**(REQ-5 check 1);
4. 未声明 ⇒ 指名(标识 + 脚本 id + 已知声明清单),不得回落成 A 仓单测;
5. 退出码传播:该仓命令失败 ⇒ 机器腿红;
6. 「写集命中 `scripts/**` ⇒ 必须有 `script:unit-tests`」按**写集解析后落在哪个仓**判定;
7. claim(`--to Doing`)时:「类型」列 == `新增` ⇒ 目标文件必须不存在(REQ-11 机器侧);
   `修改` 不做存在性判定。

本模块只依赖标准库;git 交互处一律不打桩(用临时目录里的真实文件系统),
任何位置可跑,不写仓内任何文件。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import commands as commands_mod  # noqa: E402
from lib import paths as paths_mod  # noqa: E402
from lib import tasks as tasks_mod  # noqa: E402

AGENTS_TABLE = """# AGENTS

## 1.1 仓库清单

| 标识 | 仓库 | Git URL | 本地路径 | 角色 | 主要语言 |
|------|------|---------|----------|------|----------|
| **A** | (本仓库) | (本仓 remote) | `./` | Wiki / Spec | Markdown |
| **B** | 实验仓 | (本仓 remote) | `b_repo/` | Code workspace | Python |
"""


def _fixture(root: Path, *, agents: str = AGENTS_TABLE) -> Path:
    """造一个最小仓根:A 仓 = root,B 仓 = root/b_repo。"""
    root.mkdir(parents=True, exist_ok=True)
    (root / "AGENTS.md").write_text(agents, encoding="utf-8")
    (root / "b_repo").mkdir(parents=True, exist_ok=True)
    return root


def _write_registry(root: Path, data: dict) -> None:
    path = root / "schema" / "repo-scripts.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


class ScriptItemParsingTests(unittest.TestCase):
    """`script:<id>` / `script:<id>@<标识>` 的形态解析。"""

    def test_plain_form_is_unchanged(self) -> None:
        self.assertEqual(("unit-tests", None), tasks_mod.parse_script_item("script:unit-tests"))

    def test_scoped_form_carries_the_repo_id(self) -> None:
        self.assertEqual(("unit-tests", "B"), tasks_mod.parse_script_item("script:unit-tests@B"))

    def test_illegal_forms_are_named(self) -> None:
        illegal = ("script:Bad_ID", "script:x@y z", "script:", "script:x@", "script:unit-tests@")
        for entry in illegal:
            with self.subTest(entry=entry):
                with self.assertRaises(tasks_mod.TaskError) as caught:
                    tasks_mod.parse_script_item(entry)
                self.assertIn(entry, str(caught.exception))

    def test_task_table_keeps_the_scoped_form(self) -> None:
        text = "\n".join(
            [
                "| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |",
                "|---|----------|------|----------|------|------|",
                "| 1 | `src/x.py` | 新增 | KD-1 | V-1 / script:unit-tests@B | ⬜ 待实现 |",
                "",
            ]
        )
        records = tasks_mod.parse_task_table(text, plan_path="plan/2026-11-29-x/x.md")
        self.assertEqual(1, len(records))
        self.assertIn("script:unit-tests@B", records[0].criteria_items)

    def test_non_whitelisted_id_is_named(self) -> None:
        text = "\n".join(
            [
                "| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |",
                "|---|----------|------|----------|------|------|",
                "| 1 | `src/x.py` | 新增 | KD-1 | V-1 / script:other@B | ⬜ 待实现 |",
                "",
            ]
        )
        with self.assertRaises(tasks_mod.TaskError) as caught:
            tasks_mod.parse_task_table(text, plan_path="plan/2026-11-29-x/x.md")
        self.assertIn("script:other@B", str(caught.exception))


class RepoScriptDeclarationTests(unittest.TestCase):
    """`schema/repo-scripts.json` 的登记与指名。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lane-c-scripts-")
        self.addCleanup(self._tmp.cleanup)
        self.root = _fixture(Path(self._tmp.name))

    def test_declared_command_is_returned(self) -> None:
        _write_registry(self.root, {"B": {"unit-tests": "python -m pytest -q"}})
        command, error = commands_mod._task_repo_script_command(self.root, "B", "unit-tests")
        self.assertEqual("python -m pytest -q", command)
        self.assertEqual("", error)

    def test_undeclared_script_names_repo_id_and_known_list(self) -> None:
        _write_registry(self.root, {"B": {"lint": "ruff check ."}})
        command, error = commands_mod._task_repo_script_command(self.root, "B", "unit-tests")
        self.assertIsNone(command)
        self.assertIn("B", error)
        self.assertIn("unit-tests", error)
        self.assertIn("B.lint", error)

    def test_missing_registry_is_reported_not_silently_empty(self) -> None:
        command, error = commands_mod._task_repo_script_command(self.root, "B", "unit-tests")
        self.assertIsNone(command)
        self.assertIn("B", error)

    def test_invalid_registry_is_named(self) -> None:
        path = self.root / "schema" / "repo-scripts.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{不是 JSON", encoding="utf-8")
        with self.assertRaises(paths_mod.RepoSpecError):
            paths_mod.repo_scripts(self.root)


class RepoScriptExecutionTests(unittest.TestCase):
    """命令在**该标识登记的本地路径**里执行,退出码传播。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lane-c-exec-")
        self.addCleanup(self._tmp.cleanup)
        self.root = _fixture(Path(self._tmp.name))

    def _runner(self, body: str) -> Path:
        script = self.root / "runner.py"
        script.write_text(body, encoding="utf-8")
        return script

    def test_command_runs_in_the_repo_local_path(self) -> None:
        marker = self.root / "b_repo" / "cwd.txt"
        script = self._runner(
            "import os, pathlib, sys\n"
            "pathlib.Path(sys.argv[1]).write_text(os.getcwd(), encoding='utf-8')\n"
        )
        command = f'"{sys.executable}" "{script}" "{marker}"'
        code, detail = commands_mod._task_run_repo_script(self.root, "B", command)
        self.assertEqual(0, code, detail)
        self.assertTrue(marker.is_file(), "该仓命令没有在 B 仓的本地路径里执行")
        self.assertIn("b_repo", marker.read_text(encoding="utf-8").replace("\\", "/"))

    def test_exit_code_is_propagated(self) -> None:
        script = self._runner("import sys\nsys.exit(3)\n")
        command = f'"{sys.executable}" "{script}"'
        code, _detail = commands_mod._task_run_repo_script(self.root, "B", command)
        self.assertEqual(3, code)

    def test_missing_repo_path_is_named(self) -> None:
        agents = AGENTS_TABLE.replace("`b_repo/`", "`not_there/`")
        _fixture(self.root, agents=agents)
        code, detail = commands_mod._task_run_repo_script(
            self.root, "B", f'"{sys.executable}" -V'
        )
        self.assertNotEqual(0, code)
        self.assertIn("B", detail)


class UnitTestsRequirementTests(unittest.TestCase):
    """「写集命中 scripts/** ⇒ 必须有 script:unit-tests」按仓判定。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lane-c-require-")
        self.addCleanup(self._tmp.cleanup)
        self.root = _fixture(Path(self._tmp.name))

    def test_cross_repo_write_set_does_not_require_a_repo_unit_tests(self) -> None:
        problems = commands_mod._task_unit_tests_requirement(
            self.root, ["V-1"], ("{B}/src/textmetrics/core.py",)
        )
        self.assertEqual([], problems)

    def test_a_repo_scripts_write_set_requires_unit_tests(self) -> None:
        problems = commands_mod._task_unit_tests_requirement(
            self.root, ["V-1"], ("scripts/lib/x.py",)
        )
        self.assertEqual(1, len(problems))
        self.assertIn("script:unit-tests", problems[0])

    def test_a_repo_scripts_write_set_is_satisfied_by_the_item(self) -> None:
        problems = commands_mod._task_unit_tests_requirement(
            self.root, ["V-1", "script:unit-tests"], ("scripts/lib/x.py",)
        )
        self.assertEqual([], problems)


class ClaimExistenceTests(unittest.TestCase):
    """claim(`--to Doing`)时:「类型」列 == `新增` ⇒ 目标文件必须不存在(REQ-11 机器侧)。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lane-c-claim-")
        self.addCleanup(self._tmp.cleanup)
        self.root = _fixture(Path(self._tmp.name))

    def _record(self, file_path: str, change_type: str):
        return SimpleNamespace(
            task_id="T-2026-11-29-x-1",
            row_no=3,
            file_path=file_path,
            change_type=change_type,
        )

    def test_new_type_with_existing_target_is_named(self) -> None:
        (self.root / "schema").mkdir(parents=True, exist_ok=True)
        (self.root / "schema" / "x.md").write_text("x\n", encoding="utf-8")
        problems = commands_mod._task_claim_problems(
            self.root, self._record("schema/x.md", "新增")
        )
        self.assertEqual(1, len(problems))
        message = problems[0]
        self.assertIn("T-2026-11-29-x-1", message)
        self.assertIn("#3", message)
        self.assertIn("A:schema/x.md", message)
        self.assertIn("已存在", message)

    def test_modify_type_has_no_existence_problem(self) -> None:
        (self.root / "schema").mkdir(parents=True, exist_ok=True)
        (self.root / "schema" / "x.md").write_text("x\n", encoding="utf-8")
        problems = commands_mod._task_claim_problems(
            self.root, self._record("schema/x.md", "修改")
        )
        self.assertEqual([], problems)

    def test_new_type_with_absent_target_is_allowed(self) -> None:
        problems = commands_mod._task_claim_problems(
            self.root, self._record("schema/new.md", "新增")
        )
        self.assertEqual([], problems)

    def test_cross_repo_target_is_judged_in_that_repo(self) -> None:
        (self.root / "b_repo" / "core.py").write_text("x\n", encoding="utf-8")
        problems = commands_mod._task_claim_problems(
            self.root, self._record("{B}/core.py", "新增")
        )
        self.assertEqual(1, len(problems))
        self.assertIn("B:core.py", problems[0])


class UndeclaredScriptMachineLegTests(unittest.TestCase):
    """未声明的仓限定脚本项 ⇒ 机器腿红并指名(标识 + 脚本 id + 已知声明清单)。

    复验指出:这个分支此前没有单测能触达 ⇒ 「未声明 ⇒ 指名」与「不得回落成 A 仓单测」
    两条都没有机器证据。这里用 `_task_run_unit_tests` 的替身证明**没有回落**。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lane-c-undeclared-")
        self.addCleanup(self._tmp.cleanup)
        self.root = _fixture(Path(self._tmp.name))
        _write_registry(self.root, {"B": {"lint": "ruff check ."}})

    def _record(self):
        return SimpleNamespace(
            task_id="T-2026-11-29-x-1",
            row_no=1,
            file_path="{B}/src/x.py",
            criteria_items=("script:unit-tests@B",),
        )

    def test_undeclared_script_makes_the_machine_leg_red_and_names_the_registry(self) -> None:
        fallback_calls: list[str] = []

        def _record_fallback(root: Path):
            fallback_calls.append(str(root))
            return 0, ""

        with mock.patch.object(
            commands_mod, "_task_run_unit_tests", side_effect=_record_fallback
        ), mock.patch.object(
            commands_mod, "_task_gate_exit_code", return_value=(0, "")
        ):
            problems = commands_mod._task_machine_leg(
                self.root,
                [self._record()],
                self._record(),
                self.root / "plan.md",
                "plan.md",
            )
        self.assertTrue(problems, "未声明的仓限定脚本项没有让机器腿变红")
        message = "\n".join(problems)
        self.assertIn("B", message)
        self.assertIn("unit-tests", message)
        self.assertIn("B.lint", message)
        self.assertIn("未声明", message)
        self.assertEqual(
            [],
            fallback_calls,
            "未声明的仓限定脚本项回落成了 A 仓单测(契约 §6.11 / IF-3 禁止回落)",
        )

    def test_failed_command_reports_cwd_command_and_output(self) -> None:
        script = self.root / "boom.py"
        script.write_text(
            "import sys\nsys.stderr.write('boom\\n')\nsys.exit(3)\n", encoding="utf-8"
        )
        command = f'"{sys.executable}" "{script}"'
        code, detail = commands_mod._task_run_repo_script(
            self.root, "B", command, "unit-tests"
        )
        self.assertEqual(3, code)
        self.assertIn("unit-tests@B", detail)
        self.assertIn("退出码 3", detail)
        self.assertIn("cwd=", detail)
        self.assertIn("b_repo", detail.replace("\\", "/"))
        self.assertIn("命令=", detail)
        self.assertIn("boom", detail)
        self.assertIn("stderr(前5行)=", detail)


class FailureOutputBlockTests(unittest.TestCase):
    """失败消息里的 stdout / stderr 段落:空 ⇒ `(空)`;超 5 行 ⇒ 截断并标总行数。"""

    def test_empty_output_is_marked_as_empty(self) -> None:
        self.assertEqual("(空)", commands_mod._task_output_block(""))
        self.assertEqual("(空)", commands_mod._task_output_block("\n"))

    def test_short_output_is_kept_verbatim(self) -> None:
        self.assertEqual("a\nb", commands_mod._task_output_block("a\nb"))

    def test_long_output_is_truncated_with_the_total_line_count(self) -> None:
        text = "\n".join(f"line{index}" for index in range(1, 8))
        block = commands_mod._task_output_block(text)
        self.assertIn("line1", block)
        self.assertIn("line5", block)
        self.assertNotIn("line6", block)
        self.assertIn("…(共 7 行)", block)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
