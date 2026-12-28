"""F9 R-7 / A-13:「旧命令形态残留」规则的**判别性**单测。

规则本体在 `scripts/acceptance/agent-first-acceptance.py` 的 `legacy_command_hits()`:

- 文档里出现 `python scripts/ssdctl.py`,且该行**不在**否定语境里 ⇒ 违规(要报出来);
- 该行在否定语境里(例如「写 `python scripts/ssdctl.py` 会让 agent 在本机第一步就失败」
  —— 这是解释**为什么不能用**,不是教人用)⇒ 豁免,但要在明细里列出来(不静默放过)。

为什么要单测这条规则:它是**验收脚本里的一条断言**,不是库代码;
一旦它的判别方向写反(把真残留放过,或把解释句当残留),验收就失去意义。
所以这里给正例与反例各一条**能失败**的断言:

- 判别方向反了 ⇒ 正例的 `assertTrue(offenders)` 会红;
- 豁免写得太宽 ⇒ 反例的 `assertEqual(offenders, [])` 会红。
"""

from __future__ import annotations

import importlib.util
import io
import shutil
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path

from _support import SCRIPTS_DIR

ACCEPTANCE_PY = SCRIPTS_DIR / "acceptance" / "agent-first-acceptance.py"


def _load_acceptance_module():
    """按文件路径加载验收脚本(文件名带连字符,不能直接 import)。

    模块级会挑 Git Bash;找不到就 SystemExit —— 那时用例 skip,
    而不是假装通过。
    """
    spec = importlib.util.spec_from_file_location("agent_first_acceptance", ACCEPTANCE_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except SystemExit as exc:  # 找不到可用 bash
        raise unittest.SkipTest(f"验收脚本无法加载(缺 bash?): {exc}") from exc
    return module


class LegacyCommandRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.acc = _load_acceptance_module()

    def test_command_usage_is_flagged(self) -> None:
        """真残留(教人照着跑)必须被点名。"""
        text = "调用形态:\n\n```bash\npython scripts/ssdctl.py scan\n```\n"

        offenders, exempted = self.acc.legacy_command_hits(text)

        self.assertTrue(offenders, "把旧命令形态写成可执行命令的行必须被报出来")
        self.assertTrue(any("python scripts/ssdctl.py" in item for item in offenders))
        self.assertEqual(exempted, [], "这行没有否定语境,不该被豁免")

    def test_negative_explanation_is_exempted(self) -> None:
        """解释「为什么不能用」的行必须豁免 —— 否则验收脚本会误报自己的契约文档。"""
        text = (
            "包装器依次尝试候选,全都不行时 exit 2。\n"
            "写 `python scripts/ssdctl.py` 会让 agent 在本机第一步就失败。\n"
        )

        offenders, exempted = self.acc.legacy_command_hits(text)

        self.assertEqual(offenders, [], "否定语境里的说明行不该算残留")
        self.assertEqual(len(exempted), 1, "豁免项要能被数出来(不静默放过)")

    def test_clean_doc_has_no_hits(self) -> None:
        """干净文档(只用新形态)既不违规也不豁免。"""
        text = "统一用 `bash scripts/ssdctl.sh <子命令>`。\n"

        offenders, exempted = self.acc.legacy_command_hits(text)

        self.assertEqual(offenders, [])
        self.assertEqual(exempted, [])

    def test_multiline_prose_explanation_is_exempted(self) -> None:
        """契约文档里那类说明常**跨行** —— 按段落判定才不误报。

        这是实测踩到的形态:`WORKFLOW.md` 里的跨行说明
        把「写 X 会让 agent 在本机第一步就失败」拆成两行,只按单行看会误报。
        """
        text = (
            "包装器依次尝试候选,全都不行时 exit 2 并列出试过的候选,**不静默继续**。\n"
            "写 `python scripts/ssdctl.py` 会让 agent 在本机\n"
            "第一步就失败,进而退回去手改状态行(本轮要禁止的行为)。\n"
        )

        offenders, exempted = self.acc.legacy_command_hits(text)

        self.assertEqual(offenders, [], "跨行的否定语境说明不该算残留")
        self.assertEqual(len(exempted), 1, "豁免项要能被数出来(不静默放过)")

    def test_code_fence_hit_is_always_an_offender(self) -> None:
        """代码块 = 可照抄的指令 ⇒ 块内的命中一律违规(哪怕同一块里有否定词)。"""
        text = (
            "```bash\n"
            "# 不要用 python scripts/ssdctl.py\n"
            "python scripts/ssdctl.py scan\n"
            "```\n"
        )

        offenders, exempted = self.acc.legacy_command_hits(text)

        self.assertEqual(len(offenders), 2, f"代码块内两处命中都应违规: {offenders}")
        self.assertEqual(exempted, [], "代码块内的命中不该被豁免")

    def test_hit_reports_line_number(self) -> None:
        """违规项要带行号 —— 否则报告只能靠人肉找。"""
        text = "第 1 行\n第 2 行\npython scripts/ssdctl.py gate\n"

        offenders, _ = self.acc.legacy_command_hits(text)

        self.assertEqual(len(offenders), 1)
        self.assertTrue(offenders[0].startswith("3:"), f"应报第 3 行,实得 {offenders[0]!r}")


class ActiveFixtureAcceptanceTests(unittest.TestCase):
    """验收探针必须自包含，不能悄悄退回已被删除的试点样例。

    回归背景：A-5 曾复制已删除的 `prd/2026-11-22/layer-checklist.md`，
    默认运行在写路径检查开始前就抛 FileNotFoundError，后续检查全部消失。
    这里在一份**删掉全部业务制品目录**的临时副本上跑真实探针；任何隐式依赖
    真实 PRD/TD/TC 样例的代码都会让本用例失败，而不会影响工作树的档案。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.acc = _load_acceptance_module()

    def _run_probe(self, fn, clone: Path, check_id: str) -> None:
        self.acc.RESULTS.clear()
        output = io.StringIO()
        with redirect_stdout(output):
            fn(clone)
        results = self.acc.RESULTS
        self.assertEqual(
            [item[0] for item in results],
            [check_id],
            f"{check_id} 没有留下唯一结果: {output.getvalue()[-1200:]}",
        )
        self.assertTrue(results[0][1], f"{check_id} 失败: {results[0][2]}")

    def test_real_write_probes_need_no_pilot_artifacts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="acceptance-rules-") as tmp:
            clone = self.acc.copy_repo(Path(tmp) / "repo")
            for layer in ("prd", "tech_design", "test_cases"):
                directory = clone / layer
                if directory.exists():
                    shutil.rmtree(directory)

            probes = (
                ("A-5", self.acc.a5_negative),
                ("A-5t", self.acc.a5t_negative_td),
                ("A-5c", self.acc.a5c_negative_tc),
                ("A-5b", self.acc.a5b_human_actor_guard),
                ("A-5w", self.acc.a5w_failed_write_is_atomic),
                ("A-6", self.acc.a6_advance_writes_the_artifact),
                ("A-6t", self.acc.a6t_advance_td),
                ("A-6c", self.acc.a6c_advance_tc),
                ("A-7", self.acc.a7_human_loop),
                ("A-8", self.acc.a8_dispatch),
                ("A-11", self.acc.a11_stats),
                ("A-12", self.acc.a12_artifact_gate_counterexamples),
            )
            for check_id, probe in probes:
                with self.subTest(check=check_id):
                    self._run_probe(probe, clone, check_id)
        self.assertFalse(Path(tmp).exists(), "临时仓库副本必须在成功后清理")


class CopyRepoTempFallbackTests(unittest.TestCase):
    """系统临时目录落进仓库根时，复制仓库绝不能把副本复制进自身。

    `.venv-win` 的 tempfile.gettempdir() 在本机解析到当前仓库；旧实现
    把副本建在 ROOT 子树里，copytree 随即递归成 WinError 206/3。
    回归用例显式把目的目录放在 ROOT 下，不依赖解释器如何解析 Temp。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.acc = _load_acceptance_module()

    def _assert_core_files(self, clone: Path) -> None:
        for rel in (
            "README.md",
            "WORKFLOW.md",
            "AGENTS.md",
            "schema/prd.md",
            "scripts/ssdctl.py",
            "scripts/ssdctl.sh",
            "scripts/lib/commands.py",
            "scripts/acceptance/agent-first-acceptance.py",
            "scripts/tests/test_acceptance_rules.py",
        ):
            self.assertTrue((clone / rel).is_file(), f"副本缺少真实项目文件: {rel}")
        self.assertEqual(
            list(clone.rglob("agent-first-acceptance.py")),
            [clone / "scripts" / "acceptance" / "agent-first-acceptance.py"],
            "副本中出现第二份验收脚本，说明把自身子树复制进去了",
        )
        self.assertTrue(any((clone / "prd").rglob("*.md")), "副本缺少真实 PRD 制品")

    @staticmethod
    def _project_files(base: Path) -> set[str]:
        ignored = {".git", "__pycache__"}
        prefixes = ("sddfirst-", "acceptance-rules-", "sdd-counterexample-")
        found = set()
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(base)
            if any(part in ignored for part in rel.parts) or path.suffix == ".pyc":
                continue
            if rel.parts[0].startswith(prefixes):
                continue
            found.add(rel.as_posix())
        return found

    def test_repository_root_and_its_ancestor_are_rejected(self) -> None:
        root = self.acc.ROOT.resolve()
        with self.assertRaisesRegex(ValueError, "仓库根自身"):
            self.acc.copy_repo(root)
        with self.assertRaisesRegex(ValueError, "不能包含仓库根"):
            self.acc.copy_repo(root.parent)

    def test_destination_under_root_ignores_transient_scratch_dirs(self) -> None:
        root = self.acc.ROOT.resolve()
        expected = self._project_files(root)
        scratch_paths: list[Path] = []
        with ExitStack() as stack:
            dst_parent = Path(
                stack.enter_context(
                    tempfile.TemporaryDirectory(prefix="acceptance-rules-", dir=root)
                )
            )
            scratch_paths.append(dst_parent)
            for prefix in (
                "sddfirst-decoy-",
                "acceptance-rules-decoy-",
                "sdd-counterexample-decoy-",
            ):
                scratch = Path(
                    stack.enter_context(
                        tempfile.TemporaryDirectory(prefix=prefix, dir=root)
                    )
                )
                scratch_paths.append(scratch)
                (scratch / "transient-marker.txt").write_text("scratch\n", encoding="utf-8")

            clone = self.acc.copy_repo(dst_parent / "repo")

            self.assertEqual(clone.resolve(), (dst_parent / "repo").resolve())
            self._assert_core_files(clone)
            self.assertEqual(self._project_files(clone), expected)
            for scratch in scratch_paths:
                self.assertFalse(
                    (clone / scratch.relative_to(root)).exists(),
                    f"瞬时目录被复制进副本: {scratch.name}",
                )
        for scratch in scratch_paths:
            self.assertFalse(scratch.exists(), f"临时目录未清理: {scratch}")

    def test_unlisted_destination_under_root_is_pruned_without_losing_siblings(self) -> None:
        root = self.acc.ROOT.resolve()
        with tempfile.TemporaryDirectory(prefix="local-descendant-", dir=root) as tmp:
            parent = Path(tmp)
            # 非约定前缀:验证不是只靠通配名单，而是真的把 dst 子树剪掉。
            (parent / "sibling.txt").write_text("real sibling\n", encoding="utf-8")
            clone = self.acc.copy_repo(parent / "repo")

            self._assert_core_files(clone)
            relative_parent = parent.relative_to(root)
            self.assertFalse(
                (clone / relative_parent / "repo").exists(),
                "目的副本的子树被再次复制进了自己",
            )
            self.assertEqual(
                (clone / relative_parent / "sibling.txt").read_text(encoding="utf-8"),
                "real sibling\n",
                "排除目的子树时不应丢掉同目录的真实项目文件",
            )
        self.assertFalse(parent.exists(), "临时目录未清理")


if __name__ == "__main__":
    sys.exit(unittest.main())
