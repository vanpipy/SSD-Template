"""占位符判据的**作用域**测试(Round 10 · REQ-6 / F1)。

要证明的事:

1. 仓库标识写法(`{B}/src/x.py`、`{标识}/path`)**不**被判成模板占位符;
2. 模板占位符字面量(`{topic}`、`{YYYY-MM-DD}`)**仍**被抓,并**指名行**;
3. 显式 `params.regex` 路径行为**不变**(仓库层冲突标记判据
   `REPO-NO-PLACEHOLDER` 走这条路径);
4. 抽不出集合(没有 `schema/**`)⇒ 保守模式,**不得静默放行**;
5. 占位符规则**只有一份实现** —— `scripts/check-md-schema.py` 不再自带正则,
   它调用 `scripts/lib/criteria.py` 的公开 API。

集合的来源:从 `schema/**` 的模板 md 磁盘抽取(不硬编码清单);
`{标识}` 是 `AGENTS.md` §1.1 / §1.2 的**登记槽位**,显式排除。
"""

import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib.criteria import (  # noqa: E402
    PLACEHOLDER_SLOT_EXCLUSIONS,
    Criterion,
    Document,
    contains_placeholder_token,
    evaluate,
    find_placeholder_hits,
    is_placeholder_token,
    template_placeholder_literals,
)

# 模板片段:故意同时含**模板槽位**与**仓库标识槽位**。
TEMPLATE_MD = """# PRD 模板

- [ ] AC-1 {topic}
- **日期**: {YYYY-MM-DD}
- **路径**: {标识}/src/x.py
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _criterion(regex: str | None = None) -> Criterion:
    params = {"regex": regex} if regex else {}
    return Criterion(
        id="TEST-NO-PLACEHOLDER",
        layer="prd",
        title="制品正文不得残留模板占位符",
        kind="no_placeholder",
        params=params,
        blocking=True,
        source="schema/prd.md:1",
    )


class PlaceholderScopeTest(unittest.TestCase):
    """判据引擎侧的作用域行为。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        self.root.mkdir(parents=True, exist_ok=True)
        _write(self.root / "schema" / "prd.md", TEMPLATE_MD)

    def _doc(self, text: str) -> Document:
        return Document(
            rel="draft/2026-11-22/x.md",
            files=[("draft/2026-11-22/x.md", text.split("\n"))],
            root=str(self.root),
        )

    def _failures(self, text: str, regex: str | None = None) -> list:
        result = evaluate([_criterion(regex)], self._doc(text), "prd")
        return list(result.failures)

    def test_repository_identifier_write_is_not_a_placeholder(self) -> None:
        """`{B}/src/x.py` 这种仓库标识写法不是模板占位符 ⇒ 绿。"""
        failures = self._failures("文件路径: {B}/src/textmetrics/core.py\n")
        self.assertEqual([], failures)

    def test_repository_slot_placeholder_is_excluded(self) -> None:
        """`{标识}` 是登记槽位 ⇒ 即便模板里出现也不进集合 ⇒ 绿。"""
        self.assertIn("{标识}", PLACEHOLDER_SLOT_EXCLUSIONS)
        failures = self._failures("文件路径: {标识}/src/x.py\n")
        self.assertEqual([], failures)

    def test_template_placeholder_is_reported_with_line(self) -> None:
        """模板占位符仍被抓,且指名行。"""
        failures = self._failures(
            "文件路径: {B}/src/textmetrics/core.py\n- [ ] AC-1 {topic}\n"
        )
        self.assertEqual(1, len(failures))
        message = failures[0].message
        self.assertIn("残留模板占位符", message)
        self.assertIn("topic", message)
        self.assertEqual(2, failures[0].line)

    def test_explicit_regex_path_is_unchanged(self) -> None:
        """显式 `params.regex` 的老口径与老文案不变。"""
        failures = self._failures("值: {anything}\n", regex=r"\{[^}]+\}")
        self.assertEqual(1, len(failures))
        self.assertIn("残留模板占位符(匹配 `\\{[^}]+\\}`)", failures[0].message)

    def test_conflict_marker_criterion_still_fires(self) -> None:
        """仓库层冲突标记判据(显式 regex)行为不变。"""
        marker = "<" * 7 + " HEAD"
        failures = self._failures(marker + "\n", regex="^(<{7} |>{7} )")
        self.assertEqual(1, len(failures))

    def test_conservative_mode_when_no_schema(self) -> None:
        """抽不出集合 ⇒ 保守模式(任何 `{...}` 都算)且消息说明,不得静默放行。"""
        empty = Path(self._tmp.name) / "empty"
        empty.mkdir(parents=True, exist_ok=True)
        doc = Document(
            rel="draft/2026-11-22/x.md",
            files=[("draft/2026-11-22/x.md", ["值: {whatever}"])],
            root=str(empty),
        )
        result = evaluate([_criterion()], doc, "prd")
        self.assertEqual(1, len(result.failures))
        self.assertIn("保守口径", result.failures[0].message)

    def test_literals_are_listable_and_exclude_slot(self) -> None:
        """集合可逐条列出,且不含登记槽位 `{标识}`。"""
        literals = template_placeholder_literals(self.root)
        self.assertIn("{topic}", literals)
        self.assertIn("{YYYY-MM-DD}", literals)
        self.assertNotIn("{标识}", literals)
        self.assertTrue(sorted(literals))  # 逐条可列

    def test_hits_are_one_based_and_uppercase_form_is_compatible(self) -> None:
        """行号从 1 起;大写形态的槽位(`{TOPIC}`)按兼容规则仍被抓,原文保留。"""
        hits = find_placeholder_hits(self.root, ["首行", "第二行 {TOPIC}"])
        self.assertEqual(1, len(hits))
        number, line, found = hits[0]
        self.assertEqual(2, number)
        self.assertEqual("第二行 {TOPIC}", line)
        self.assertEqual("{TOPIC}", found)

    def test_single_uppercase_letter_is_not_a_placeholder(self) -> None:
        """仓库标识写法 `{B}`(单个大写字母)不是占位符 —— 这正是 F1 的修复点。"""
        self.assertEqual([], find_placeholder_hits(self.root, ["路径: {B}/src/x.py"]))
        self.assertEqual([], self._failures("路径: {B}/src/x.py\n"))

    def test_value_level_helpers(self) -> None:
        """值级判定:整串是槽位 / 值里含槽位。"""
        self.assertTrue(is_placeholder_token("{handle}"))
        self.assertFalse(is_placeholder_token("普通值"))
        self.assertTrue(contains_placeholder_token("值 {PRODUCT} 尾"))
        self.assertFalse(contains_placeholder_token("普通值"))


class SingleImplementationTest(unittest.TestCase):
    """占位符规则只有一份实现。"""

    def test_gate_script_has_no_own_placeholder_regex(self) -> None:
        source = (SCRIPTS_DIR / "check-md-schema.py").read_text(encoding="utf-8")
        self.assertNotIn("PLACEHOLDER_RE = re.compile", source)
        self.assertNotIn("PLACEHOLDER_ANY_RE = re.compile", source)
        self.assertIn("from lib.criteria import", source)

    def test_engine_owns_the_implementation(self) -> None:
        source = (SCRIPTS_DIR / "lib" / "criteria.py").read_text(encoding="utf-8")
        self.assertIn("def template_placeholder_literals(", source)
        self.assertIn("def find_placeholder_hits(", source)
        self.assertIn("PLACEHOLDER_SLOT_EXCLUSIONS", source)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
