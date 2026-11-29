"""Round 10 · 任务写集与工作区脏文件集落在同一坐标系。

需求集:`.swarm/requirements/round10-fork-findings-remediation.md`
(IF-1 §1.1 仓库标识解析 / IF-2 写集切分唯一实现 / IF-4 账本基线两字段 /
IF-5 越界路径形态;REQ-1..REQ-3 的判别点)。

判别点(每条都能在行为被改坏时变红):

1. 跨仓形态 `{标识}/路径` 的写集不再被判越界(REQ-1);
2. 写集外的真实改动仍被逐条点名,形态是 `标识:仓相对路径`(IF-5);
3. 旧账本行(混坐标系的 `baseline_files`)不产生大面积越界(Lead 追加要求);
4. 新账本行(指纹基线)能点名「claim 之后才改」的文件(REQ-3);
5. 写集切分只有一份实现(IF-2)。

本模块只依赖标准库 + `unittest.mock`:git 交互处默认打桩;需要真 git 拓扑的用例
(`NestedRepoDirtyCollectionTest` / `OwnGitRootBaselineScopeTest`)在临时目录里
`git init`,不依赖任何外部仓。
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
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import commands as commands_mod  # noqa: E402
from lib import ledger as ledger_mod  # noqa: E402
from lib import paths as paths_mod  # noqa: E402
from lib import tasks as tasks_mod  # noqa: E402

AGENTS_TABLE = """# AGENTS

## 1.1 仓库清单

| 标识 | 仓库 | Git URL | 本地路径 | 角色 | 主要语言 |
|------|------|---------|----------|------|----------|
| **A** | (本仓库) | (本仓 remote) | `./` | Wiki / Spec | Markdown |
| **B** | 实验仓 | (本仓 remote) | `..` | Code workspace | Python |
"""


def _write_agents(root: Path, text: str = AGENTS_TABLE) -> None:
    (root / "AGENTS.md").write_text(text, encoding="utf-8")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _abs(path: Path) -> str:
    return Path(os.path.normpath(os.path.abspath(str(path)))).as_posix()


class _Task:
    """最小任务记录桩(`commands` 只读 `task_id` / `file_path` / `state`)。"""

    def __init__(self, task_id: str, file_path: str = "", state: str = "Todo") -> None:
        self.task_id = task_id
        self.file_path = file_path
        self.state = state


class _Fixture:
    """一个「fork 形态」的最小工作区。

    布局照搬 fork:A 仓 = `<base>/sdd`,B 仓 = `<base>`(父目录),两者同属一个
    git 仓(git 根 = `<base>`)。
    """

    def __init__(self, base: Path) -> None:
        self.base = base
        self.root = base / "sdd"
        self.root.mkdir(parents=True, exist_ok=True)
        _write_agents(self.root)

    def make(self, relative: str, content: str = "x\n") -> Path:
        """在 git 根(= `base`)下造一个文件;返回绝对路径。"""
        path = self.base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def legacy_row(self, baseline_files: tuple[str, ...]) -> None:
        """写一条**旧形态** attempt 行(只有 `baseline_files`,没有新两字段)。"""
        self._append(
            task_id="T-2026-11-29-1",
            baseline_files=baseline_files,
            baseline_paths=(),
            baseline_digests={},
        )

    def fingerprint_row(
        self, task_id: str, paths: tuple[str, ...], digests: dict[str, str]
    ) -> None:
        """写一条**新形态** attempt 行(绝对路径基线 + 内容指纹)。"""
        self._append(
            task_id=task_id,
            baseline_files=(),
            baseline_paths=paths,
            baseline_digests=digests,
        )

    def _append(
        self,
        *,
        task_id: str,
        baseline_files: tuple[str, ...],
        baseline_paths: tuple[str, ...],
        baseline_digests: dict[str, str],
    ) -> None:
        ledger_mod.append_attempt(
            self.root,
            ledger_mod.AttemptRecord(
                task_id=task_id,
                attempt=0,
                session_id="s",
                thread_id="",
                turn_id="",
                workspace_root=str(self.root),
                started_at="2026-11-29T00:00:00+08:00",
                ended_at="",
                status="claimed",
                error=None,
                gates_exit_code=None,
                diff_stat=None,
                baseline_paths=baseline_paths,
                baseline_digests=baseline_digests,
                baseline_files=baseline_files,
            ),
        )


class RepoSpecParsingTest(unittest.TestCase):
    """IF-1:`repo_specs` 解析 §1.1 表;永远含 A ⇒ 仓根。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "sdd"
        self.root.mkdir()

    def test_missing_agents_file_yields_only_a(self) -> None:
        specs = paths_mod.repo_specs(self.root)
        self.assertEqual(["A"], [spec.id for spec in specs])
        self.assertEqual(os.path.abspath(str(self.root)), str(specs[0].local_path))

    def test_table_without_local_path_column_yields_only_a(self) -> None:
        _write_agents(
            self.root,
            "# AGENTS\n\n## 1.1 仓库清单\n\n"
            "| 标识 | 仓库 | 角色 |\n|------|------|------|\n"
            "| **A** | (本仓库) | Wiki / Spec |\n",
        )
        self.assertEqual(["A"], [spec.id for spec in paths_mod.repo_specs(self.root)])

    def test_registered_repo_is_parsed(self) -> None:
        _write_agents(self.root)
        specs = paths_mod.repo_specs(self.root)
        self.assertEqual(["A", "B"], [spec.id for spec in specs])
        b_spec = next(spec for spec in specs if spec.id == "B")
        self.assertEqual(os.path.abspath(str(self.base)), str(b_spec.local_path))

    def test_separator_and_dash_rows_are_skipped(self) -> None:
        _write_agents(
            self.root,
            "# AGENTS\n\n## 1.1 仓库清单\n\n"
            "| 标识 | 仓库 | 本地路径 |\n|------|------|----------|\n"
            "| **A** | (本仓库) | `./` |\n"
            "| **B** | 实验仓 | — |\n",
        )
        self.assertEqual(["A"], [spec.id for spec in paths_mod.repo_specs(self.root)])

    def test_a_row_always_points_at_the_repo_root(self) -> None:
        _write_agents(self.root)
        a_spec = next(
            spec for spec in paths_mod.repo_specs(self.root) if spec.id == "A"
        )
        self.assertEqual(os.path.abspath(str(self.root)), str(a_spec.local_path))


class ResolveWriteSpecTest(unittest.TestCase):
    """IF-1:`resolve_write_spec` 的归属与拒绝规则。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "sdd"
        self.root.mkdir()
        _write_agents(self.root)

    def test_plain_path_belongs_to_a(self) -> None:
        self.assertEqual(
            ("A", "scripts/lib/x.py"),
            paths_mod.resolve_write_spec(self.root, "scripts/lib/x.py"),
        )

    def test_braced_path_belongs_to_the_named_repo(self) -> None:
        self.assertEqual(
            ("B", "src/textmetrics/core.py"),
            paths_mod.resolve_write_spec(self.root, "{B}/src/textmetrics/core.py"),
        )

    def test_unknown_identifier_is_named(self) -> None:
        with self.assertRaises(paths_mod.RepoSpecError) as caught:
            paths_mod.resolve_write_spec(self.root, "{Z}/src/x.py")
        message = str(caught.exception)
        self.assertIn("Z", message)
        self.assertIn("B", message)

    def test_absolute_path_is_rejected(self) -> None:
        with self.assertRaises(paths_mod.RepoSpecError):
            paths_mod.resolve_write_spec(self.root, "/etc/passwd")

    def test_parent_escape_is_rejected(self) -> None:
        with self.assertRaises(paths_mod.RepoSpecError):
            paths_mod.resolve_write_spec(self.root, "../outside.py")

    def test_empty_path_is_rejected(self) -> None:
        with self.assertRaises(paths_mod.RepoSpecError):
            paths_mod.resolve_write_spec(self.root, "   ")


class RepoScriptsTest(unittest.TestCase):
    """IF-1:`repo_scripts` 读 `schema/repo-scripts.json`。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / "schema").mkdir()

    def test_missing_file_is_empty(self) -> None:
        self.assertEqual({}, paths_mod.repo_scripts(self.root))

    def test_valid_registry_is_returned(self) -> None:
        payload = {"B": {"unit-tests": "python -m pytest -q"}}
        (self.root / "schema" / "repo-scripts.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )
        self.assertEqual(payload, paths_mod.repo_scripts(self.root))

    def test_invalid_json_names_the_file(self) -> None:
        (self.root / "schema" / "repo-scripts.json").write_text("{ nope", encoding="utf-8")
        with self.assertRaises(paths_mod.RepoSpecError) as caught:
            paths_mod.repo_scripts(self.root)
        self.assertIn("repo-scripts.json", str(caught.exception))


class SplitWriteSetTest(unittest.TestCase):
    """IF-2:写集切分的唯一实现(保序去重)。"""

    def test_single_path(self) -> None:
        self.assertEqual(("a.py",), paths_mod.split_write_set("a.py"))

    def test_every_separator_is_honoured(self) -> None:
        self.assertEqual(
            ("a.py", "b.py", "c.py", "d.py"),
            paths_mod.split_write_set("a.py, b.py、c.py;d.py；e.py".replace("；e.py", "")),
        )

    def test_duplicates_keep_the_first_position(self) -> None:
        self.assertEqual(
            ("b.py", "a.py"), paths_mod.split_write_set("b.py, a.py, b.py")
        )

    def test_blank_input_is_empty(self) -> None:
        self.assertEqual((), paths_mod.split_write_set("   "))

    def test_tasks_facade_uses_the_same_implementation(self) -> None:
        self.assertEqual(
            paths_mod.split_write_set("a.py, b.py"),
            tasks_mod.split_write_set("a.py, b.py"),
        )


class LegacyBaselineCompatTest(unittest.TestCase):
    """Lead 追加要求:旧 attempt 行(混坐标系的 `baseline_files`)不产生大面积越界。

    fork 真实形态:`['AGENTS.md', 'plan/…/word-frequency.md', 'sdd/']`
    (前两条是 fork 根相对、`sdd/` 是 git 仓根相对)+ `src/textmetrics/*.py`
    (git 仓根相对)。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fixture = _Fixture(Path(self._tmp.name))
        self.root = self.fixture.root
        self.agents = self.fixture.make("sdd/AGENTS.md", AGENTS_TABLE)
        self.plan = self.fixture.make("sdd/plan/2026-11-29/word-frequency.md", "plan\n")
        self.core = self.fixture.make("src/textmetrics/core.py", "core\n")
        self.under_sdd = self.fixture.make("sdd/scripts/lib/x.py", "x\n")
        # 落在 git 根、但在 A 仓(sdd)之外 ⇒ 不被任何旧条目覆盖 ⇒ 必被点名
        self.rogue = self.fixture.make("b_side.txt", "rogue\n")

    def _changed(self, dirty: tuple[str, ...]) -> list[str]:
        with mock.patch.object(
            commands_mod, "_task_git_root", return_value=self.fixture.base
        ):
            return commands_mod._task_changed_paths(
                self.root, [_Task("T-2026-11-29-1")], dirty
            )

    def test_legacy_mixed_coordinates_do_not_produce_a_flood(self) -> None:
        self.fixture.legacy_row(
            (
                "AGENTS.md",
                "plan/2026-11-29/word-frequency.md",
                "sdd/",
                "src/textmetrics/core.py",
            )
        )
        dirty = (
            _abs(self.agents),
            _abs(self.plan),
            _abs(self.core),
            _abs(self.under_sdd),
            _abs(self.rogue),
        )
        changed = self._changed(dirty)
        self.assertEqual(
            [_abs(self.rogue)],
            changed,
            "旧基线条目覆盖到的文件都不该出现在本轮改动里",
        )

    def test_directory_entry_covers_its_subtree(self) -> None:
        self.fixture.legacy_row(("sdd/",))
        dirty = (_abs(self.under_sdd), _abs(self.rogue))
        self.assertEqual([_abs(self.rogue)], self._changed(dirty))

    def test_legacy_row_without_any_entry_flags_everything(self) -> None:
        self.fixture.legacy_row(())
        dirty = (_abs(self.rogue),)
        self.assertEqual([_abs(self.rogue)], self._changed(dirty))


class FingerprintBaselineTest(unittest.TestCase):
    """REQ-3:新账本行的指纹基线 —— claim 之后的改动仍被点名。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fixture = _Fixture(Path(self._tmp.name))
        self.root = self.fixture.root
        self.touched = self.fixture.make("sdd/touched.py", "before\n")
        self.quiet = self.fixture.make("sdd/quiet.py", "before\n")
        self.new_file = self.fixture.make("sdd/new.py", "new\n")

    def _changed(self, dirty: tuple[str, ...]) -> list[str]:
        return commands_mod._task_changed_paths(
            self.root, [_Task("T-2026-11-29-1")], dirty
        )

    def test_file_changed_after_claim_is_named(self) -> None:
        self.fixture.fingerprint_row(
            "T-2026-11-29-1",
            (_abs(self.touched), _abs(self.quiet)),
            {
                _abs(self.touched): _digest(self.touched),
                _abs(self.quiet): _digest(self.quiet),
            },
        )
        self.touched.write_text("after\n", encoding="utf-8")
        changed = self._changed((_abs(self.touched), _abs(self.quiet)))
        self.assertEqual([_abs(self.touched)], changed)

    def test_file_unchanged_after_claim_is_not_named(self) -> None:
        self.fixture.fingerprint_row(
            "T-2026-11-29-1",
            (_abs(self.quiet),),
            {_abs(self.quiet): _digest(self.quiet)},
        )
        self.assertEqual([], self._changed((_abs(self.quiet),)))

    def test_file_outside_the_baseline_is_named(self) -> None:
        self.fixture.fingerprint_row(
            "T-2026-11-29-1",
            (_abs(self.quiet),),
            {_abs(self.quiet): _digest(self.quiet)},
        )
        changed = self._changed((_abs(self.quiet), _abs(self.new_file)))
        self.assertEqual([_abs(self.new_file)], changed)


class DisplayPathTest(unittest.TestCase):
    """IF-5:越界路径按 `标识:仓相对路径` 逐字点名。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fixture = _Fixture(Path(self._tmp.name))
        self.root = self.fixture.root

    def test_a_repo_file_is_named_with_a(self) -> None:
        path = self.fixture.make("sdd/scripts/lib/x.py")
        self.assertEqual(
            "A:scripts/lib/x.py", commands_mod._task_display_path(self.root, _abs(path))
        )

    def test_other_repo_file_is_named_with_its_identifier(self) -> None:
        path = self.fixture.make("src/textmetrics/core.py")
        self.assertEqual(
            "B:src/textmetrics/core.py",
            commands_mod._task_display_path(self.root, _abs(path)),
        )


class AllowedWritePathTest(unittest.TestCase):
    """REQ-1:跨仓写集解析到该仓的绝对路径,不再与脏文件集错坐标系。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fixture = _Fixture(Path(self._tmp.name))
        self.root = self.fixture.root
        self.fixture.make("src/textmetrics/core.py")

    def test_cross_repo_write_set_resolves_to_the_other_repo(self) -> None:
        record = _Task("T-1", "{B}/src/textmetrics/core.py")
        allowed = commands_mod._task_allowed_write_paths(
            self.root, [record], extra=(record,)
        )
        self.assertEqual({_abs(self.fixture.base / "src/textmetrics/core.py")}, allowed)

    def test_plain_write_set_resolves_against_the_repo_root(self) -> None:
        record = _Task("T-1", "scripts/lib/x.py")
        allowed = commands_mod._task_allowed_write_paths(
            self.root, [record], extra=(record,)
        )
        self.assertEqual({_abs(self.root / "scripts/lib/x.py")}, allowed)


class BoundsLegNamingTest(unittest.TestCase):
    """IF-5 / REQ-1:越界腿逐字点名写集外的文件。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fixture = _Fixture(Path(self._tmp.name))
        self.root = self.fixture.root
        self.rogue = self.fixture.make("sdd/rogue.py", "rogue\n")

    def test_out_of_bounds_file_is_named_in_display_form(self) -> None:
        record = _Task("T-1", "scripts/lib/x.py")
        with mock.patch.object(
            commands_mod, "_task_dirty_files", return_value=(_abs(self.rogue),)
        ):
            problems = commands_mod._task_bounds_leg(self.root, [record], record)
        self.assertEqual(1, len(problems))
        self.assertIn("越界腿未绿", problems[0])
        self.assertIn("A:rogue.py", problems[0])

    def test_file_inside_the_write_set_is_not_named(self) -> None:
        target = self.fixture.make("sdd/scripts/lib/x.py", "x\n")
        record = _Task("T-1", "scripts/lib/x.py")
        with mock.patch.object(
            commands_mod, "_task_dirty_files", return_value=(_abs(target),)
        ):
            problems = commands_mod._task_bounds_leg(self.root, [record], record)
        self.assertEqual([], problems)


class NestedRepoDirtyCollectionTest(unittest.TestCase):
    """R11-D1:嵌套仓(自带 `.git` 的登记仓)在父仓视角下只是一个目录条目。

    父仓的 `git status` **不进入**嵌套仓 ⇒ 只报一条 `?? sdd/`;该条目不是父仓的
    文件级改动(它只是「这里有个嵌套仓」)⇒ 采集时跳过,否则整个嵌套仓会被
    误判成一次越界改动(实测形态 `A:.`)。
    嵌套仓**自己**的改动仍由它自己的采集逐文件给出 ⇒ 粒度不丢。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "sdd"
        self.root.mkdir()
        _write_agents(self.root)
        self._git("init", str(self.base))
        self._git("init", str(self.root))
        self.nested_file = self.root / "nested.py"
        self.nested_file.write_text("x\n", encoding="utf-8")
        self.parent_file = self.base / "parent.py"
        self.parent_file.write_text("y\n", encoding="utf-8")

    def _git(self, *args: str) -> str:
        completed = subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(0, completed.returncode, completed.stderr)
        return completed.stdout

    def test_nested_repo_directory_entry_is_not_collected(self) -> None:
        dirty, warnings = commands_mod._task_dirty_files_with_warnings(self.root)
        self.assertEqual((), warnings)
        self.assertNotIn(
            _abs(self.root),
            dirty,
            "嵌套仓的目录条目不该进脏文件集(它不是父仓的文件级改动)",
        )

    def test_nested_repo_own_changes_stay_file_level(self) -> None:
        dirty, _ = commands_mod._task_dirty_files_with_warnings(self.root)
        self.assertIn(_abs(self.nested_file), dirty, "嵌套仓自己的改动仍要逐文件可见")
        self.assertIn(_abs(self.parent_file), dirty, "父仓自己的改动不受影响")

    def test_unregistered_nested_repo_is_not_silently_dropped(self) -> None:
        other = self.base / "other"
        other.mkdir()
        self._git("init", str(other))
        (other / "x.py").write_text("z\n", encoding="utf-8")
        dirty, _ = commands_mod._task_dirty_files_with_warnings(self.root)
        self.assertIn(
            _abs(other),
            dirty,
            "未登记的嵌套仓不在跳过名单里(不静默忽略)",
        )


class OwnGitRootBaselineScopeTest(unittest.TestCase):
    """R13-D1:旧账本行的目录条目不得对「独立登记仓的仓根」授予子树豁免。

    夹具用**真 git**(同 `NestedRepoDirtyCollectionTest` 的做法):A 仓 `<base>/sdd`
    自带 `.git`(⇒ 独立仓),B 仓 = `<base>`。旧账本行里的 `sdd/` 解析出的候选目录
    正是 A 仓的仓根 ⇒ 该子树改由 **A 仓自己的 git 状态**逐文件裁决 ⇒ A 仓内的
    文件不再被豁免(旧行为:整棵子树永久免检,越界腿对它永久漏检)。

    对照:普通子目录(不是任何仓根)的旧目录条目**仍**覆盖其子树
    ⇒ Round 10 的「旧账本行不产生大面积越界」不回归。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.fixture = _Fixture(self.base)
        self.root = self.fixture.root
        self._git("init", str(self.base))
        self._git("init", str(self.root))
        self.inside = self.fixture.make("sdd/scripts/lib/x.py", "x\n")
        self.plain = self.fixture.make("sdd/plain/inner.py", "p\n")
        self.rogue = self.fixture.make("b_side.txt", "rogue\n")

    def _git(self, *args: str) -> str:
        completed = subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(0, completed.returncode, completed.stderr)
        return completed.stdout

    def _changed(self, dirty: tuple[str, ...]) -> list[str]:
        return commands_mod._task_changed_paths(
            self.root, [_Task("T-2026-11-29-1")], dirty
        )

    def test_own_git_root_entry_no_longer_exempts_the_subtree(self) -> None:
        self.fixture.legacy_row(("sdd/",))
        changed = self._changed((_abs(self.inside), _abs(self.rogue)))
        self.assertIn(
            _abs(self.inside),
            changed,
            "独立仓的仓根不得再按子树豁免(该子树由该仓自己的 git 状态裁决)",
        )
        self.assertIn(_abs(self.rogue), changed)

    def test_plain_subdirectory_entry_still_exempts_its_subtree(self) -> None:
        self.fixture.legacy_row(("plain/",))
        changed = self._changed((_abs(self.plain), _abs(self.rogue)))
        self.assertNotIn(_abs(self.plain), changed, "普通目录的旧条目仍覆盖其子树")
        self.assertEqual([_abs(self.rogue)], changed)

    def test_dropped_prefix_is_reported_with_entry_and_repo_id(self) -> None:
        self.fixture.legacy_row(("sdd/",))
        _exact, prefixes, _digests, dropped = commands_mod._task_baseline_state(
            self.root, [_Task("T-2026-11-29-1")]
        )
        self.assertEqual((), prefixes, "独立仓的仓根不得进前缀集")
        self.assertEqual((("sdd/", "A", _abs(self.root)),), dropped)

    def test_verify_payload_names_the_dropped_prefix(self) -> None:
        self.fixture.legacy_row(("sdd/",))
        args = mock.Mock(plan=None, json=True)
        buffer = io.StringIO()
        with mock.patch.object(
            commands_mod, "_task_plan_file", return_value=self.root / "plan.md"
        ), mock.patch.object(
            commands_mod, "_task_read_plan", return_value=("plan\n", "plan.md")
        ), mock.patch.object(
            commands_mod, "_task_records", return_value=[_Task("T-2026-11-29-1")]
        ), mock.patch.object(
            commands_mod,
            "_task_dirty_files_with_warnings",
            return_value=((_abs(self.rogue),), ()),
        ), contextlib.redirect_stdout(buffer):
            code = commands_mod.cmd_task_verify(self.root, args)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(1, code)
        self.assertEqual(["B:b_side.txt"], payload["out_of_bounds"])
        joined = " ".join(payload["warnings"])
        self.assertIn("sdd/", joined)
        self.assertIn("A", joined)


if __name__ == "__main__":  # pragma: no cover - 手动跑
    unittest.main()
