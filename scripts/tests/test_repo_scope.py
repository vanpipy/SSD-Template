"""跨层判据(`scope=repo`)的通用测试。

契约 §4.1:`coverage_complete` 支持可选参数 `scope`(`doc` 默认 / `repo`)+ `from_layer` + `to_layer`。
`scope=repo` 的判据是**跨层**不变式:上游层声明的每个 ID,必须被下游层的某个声明经
`via_field` 覆盖。单文档求值做不到,必须把全仓制品集合喂给引擎。

引擎不绑定某个规格层:进程内用例用中性的 `upstream` / `downstream` 层名;
端到端用例证明它能作用于现行已发现制品(PRD 的 S-n 与下游 V-n 声明)。

本模块覆盖三件事:
1. 判据**能失败**:上游声明 S-1/S-2,下游只覆盖 S-1 ⇒ 必须报出 S-2 未覆盖;
2. 判据**能通过**:下游覆盖 S-1/S-2 ⇒ 无违规;
3. **不支持的参数必须显式失败**(报「不支持的 scope」),绝不允许静默通过。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _support import make_criteria, make_repo, read_fixture, run_cli  # noqa: E402  (sys.path 由 _support 注入)

from lib.criteria import (  # noqa: E402
    Criterion,
    CriteriaError,
    Document,
    RepoDocument,
    evaluate_repo,
    load_criteria,
)


CRITERION_ID = "SAMPLE-COVERAGE"


def _criterion(params: dict, layer: str = "downstream") -> Criterion:
    return Criterion(
        id=CRITERION_ID,
        layer=layer,
        title="跨层覆盖",
        kind="coverage_complete",
        params=params,
        blocking=True,
        source="schema/sample.md:1",
    )


def _doc(rel: str, text: str) -> Document:
    return Document(rel=rel, files=[(rel, text.split("\n"))])


REPO_PARAMS = {
    "from_prefix": "S",
    "to_prefix": "V",
    "via_field": "场景",
    "scope": "repo",
    "from_layer": "upstream",
    "to_layer": "downstream",
}


class RepoScopeTests(unittest.TestCase):
    def test_repo_scope_reports_uncovered_scenario(self) -> None:
        """上游声明 S-1/S-2,下游只覆盖 S-1 ⇒ 必须报出 S-2 未覆盖。"""
        docs = [
            RepoDocument(
                "upstream",
                "scope-demo",
                _doc("upstream/scope-demo.md", read_fixture("scope-prd.md")),
            ),
            RepoDocument(
                "downstream",
                "scope-demo",
                _doc("downstream/scope-demo.md", read_fixture("scope-downstream.md")),
            ),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "downstream", docs)

        self.assertFalse(result.passed, "覆盖不全时判据必须失败")
        messages = [item.message for item in result.failures]
        self.assertTrue(
            any("S-2" in message and "无场景覆盖" in message for message in messages),
            f"必须报出 S-2 未覆盖,实际: {messages}",
        )
        self.assertFalse(
            any(message.startswith("S-1 ") for message in messages),
            f"S-1 已被覆盖,不该报它: {messages}",
        )

    def test_repo_scope_passes_when_every_scenario_is_covered(self) -> None:
        """全覆盖 ⇒ 无违规(证明上面那条不是恒失败)。"""
        docs = [
            RepoDocument(
                "upstream",
                "scope-demo",
                _doc("upstream/scope-demo.md", read_fixture("scope-prd.md")),
            ),
            RepoDocument(
                "downstream",
                "scope-demo",
                _doc("downstream/scope-demo.md", read_fixture("scope-downstream-full.md")),
            ),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "downstream", docs)

        self.assertTrue(result.passed, f"全覆盖时判据必须通过: {[i.message for i in result.failures]}")
        self.assertEqual([], result.failures)

    def test_repo_scope_without_context_fails_closed(self) -> None:
        """没有全仓上下文 ⇒ 判失败,不是静默通过。"""
        result = evaluate_repo([_criterion(REPO_PARAMS)], "downstream", None)

        self.assertFalse(result.passed)
        self.assertTrue(
            any("缺少跨层求值上下文" in item.message for item in result.failures),
            f"必须报缺少上下文: {[i.message for i in result.failures]}",
        )

    def test_unsupported_scope_fails_loudly(self) -> None:
        """不支持的 scope 值 ⇒ 显式失败(报「不支持的 scope」),严禁静默通过。"""
        params = dict(REPO_PARAMS)
        params["scope"] = "workspace"
        result = evaluate_repo([_criterion(params)], "downstream", [])

        self.assertFalse(result.passed)
        self.assertTrue(
            any("不支持的 scope" in item.message for item in result.failures),
            f"必须报不支持的 scope: {[i.message for i in result.failures]}",
        )

    def test_repo_scope_needs_from_and_to_layer(self) -> None:
        """缺 from_layer/to_layer ⇒ 显式失败(参数契约 §4.1.1: 抛错,不放行)。"""
        params = {"from_prefix": "S", "to_prefix": "V", "via_field": "场景", "scope": "repo"}
        with self.assertRaises(CriteriaError) as ctx:
            evaluate_repo([_criterion(params)], "downstream", [])
        self.assertIn("from_layer", str(ctx.exception))

    def test_load_rejects_unsupported_scope(self) -> None:
        """加载期就拒绝 scope 写错的判据文件(退出码 2 的来源),不靠运行时兜底。"""
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "criteria.json"
            path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "criteria": [
                            {
                                "id": CRITERION_ID,
                                "layer": "td",
                                "title": "跨层覆盖",
                                "kind": "coverage_complete",
                                "params": {
                                    "from_prefix": "S",
                                    "to_prefix": "V",
                                    "via_field": "场景",
                                    "scope": "workspace",
                                    "from_layer": "upstream",
                                    "to_layer": "downstream",
                                },
                                "blocking": True,
                                "source": "schema/sample.md:1",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            with self.assertRaises(CriteriaError) as caught:
                load_criteria(path)
            self.assertIn("scope 不受支持", str(caught.exception))

    def test_load_rejects_repo_scope_without_layers(self) -> None:
        """scope=repo 但缺层级参数 ⇒ 加载期拒绝。"""
        with tempfile.TemporaryDirectory() as base:
            path = Path(base) / "criteria.json"
            path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "criteria": [
                            {
                                "id": CRITERION_ID,
                                "layer": "td",
                                "title": "跨层覆盖",
                                "kind": "coverage_complete",
                                "params": {
                                    "from_prefix": "S",
                                    "to_prefix": "V",
                                    "via_field": "场景",
                                    "scope": "repo",
                                },
                                "blocking": True,
                                "source": "schema/sample.md:1",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            with self.assertRaises(CriteriaError) as caught:
                load_criteria(path)
            self.assertIn("from_layer", str(caught.exception))

    def test_cli_reports_cross_layer_gap(self) -> None:
        """端到端:`ssdctl criteria <已发现下游制品>` 必须 exit 1 并报出 S-2。

        判据挂在现行 td 层上,证明仓库范围求值经 CLI 发现/收集制品后仍然生效。
        """
        with tempfile.TemporaryDirectory() as base:
            downstream = read_fixture("spec-td-readme.md").rstrip("\n") + (
                "\n\n## 验证用例\n\n### V-1: 第一个场景的验证\n\n**场景**: S-1\n"
            )
            criteria = make_criteria(
                Path(base),
                extra=[
                    {
                        "id": CRITERION_ID,
                        "layer": "td",
                        "title": "跨层覆盖",
                        "kind": "coverage_complete",
                        "params": {
                            "from_prefix": "S",
                            "to_prefix": "V",
                            "via_field": "场景",
                            "scope": "repo",
                            "from_layer": "prd",
                            "to_layer": "td",
                        },
                        "blocking": True,
                        "source": "schema/sample.md:1",
                    }
                ],
            )
            repo = make_repo(
                Path(base),
                files={
                    "prd/2026-11-22/scope-demo.md": read_fixture("scope-prd.md"),
                    "tech_design/2026-11-22-scope-demo/README.md": downstream,
                },
                criteria=criteria,
            )
            completed = run_cli(repo, "criteria", "tech_design/2026-11-22-scope-demo/README.md")

            self.assertEqual(1, completed.returncode, completed.stdout + completed.stderr)
            self.assertIn("S-2 无场景覆盖", completed.stdout)
            self.assertIn(CRITERION_ID, completed.stdout)


REPO_REQUIRE_FIELD_PARAMS = dict(REPO_PARAMS, require_field=True)

UPSTREAM_ONE_SCENARIO = """# 上游文档

## 场景 (Scenarios)

### 场景: S-1 正常路径

- 正常路径
"""

DOWNSTREAM_ONE_CASE_WITH_SCENE = """# 下游验证文档

## 验证用例

### V-1: 正常路径

**场景**: S-1
"""

# V-1 的声明位保留,但它自己**没有** `**场景**:` 行(反例)。
DOWNSTREAM_ONE_CASE_WITHOUT_SCENE = """# 下游验证文档

## 验证用例

### V-1: 正常路径

**断言归属**: Change #1
"""


class RepoScopeRequireFieldTests(unittest.TestCase):
    """跨层求值路径上的 `require_field`(repo scope)。

    下游制品的每个 `V-n` 声明必须自带一条 `**场景**:` 行。
    """

    def _docs(self, downstream_text: str) -> list[RepoDocument]:
        return [
            RepoDocument(
                "upstream",
                "scope-demo",
                _doc("upstream/scope-demo.md", UPSTREAM_ONE_SCENARIO),
            ),
            RepoDocument(
                "downstream",
                "scope-demo",
                _doc("downstream/scope-demo.md", downstream_text),
            ),
        ]

    def test_repo_scope_require_field_passes_when_every_case_has_a_scene_line(self):
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "downstream",
            self._docs(DOWNSTREAM_ONE_CASE_WITH_SCENE),
        )
        self.assertTrue(
            result.passed,
            f"每个 V 都有场景行 ⇒ 必须通过: {[i.message for i in result.failures]}",
        )

    def test_repo_scope_require_field_fails_and_names_the_case(self):
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "downstream",
            self._docs(DOWNSTREAM_ONE_CASE_WITHOUT_SCENE),
        )
        self.assertFalse(result.passed, "V-1 没有 `**场景**:` 行 ⇒ 必须失败")
        hits = [
            item
            for item in result.failures
            if "V-1" in item.message and "缺少" in item.message
        ]
        self.assertTrue(
            hits,
            f"必须报出 V-1 缺少场景行: {[i.message for i in result.failures]}",
        )
        violation = hits[0]
        self.assertEqual("downstream/scope-demo.md", violation.rel)
        expected_line = DOWNSTREAM_ONE_CASE_WITHOUT_SCENE.split("\n").index("### V-1: 正常路径") + 1
        self.assertEqual(expected_line, violation.line)
        self.assertIn(f"downstream/scope-demo.md:{expected_line}", violation.message)

    def test_repo_scope_without_require_field_keeps_the_old_behaviour(self):
        """`require_field` 不出现 ⇒ 跨层行为与旧实现一致(不新增「缺少」违规)。"""
        result = evaluate_repo(
            [_criterion(REPO_PARAMS)],
            "downstream",
            self._docs(DOWNSTREAM_ONE_CASE_WITHOUT_SCENE),
        )
        messages = [item.message for item in result.failures]
        self.assertFalse(
            any("缺少" in message for message in messages),
            f"不要求字段行时不得报「缺少」: {messages}",
        )


class RepoScopeRequireFieldIsolationTests(unittest.TestCase):
    """`require_field` 在跨层路径上的两个真实缺陷。

    缺陷 1:无同 topic 的上游文档时,下游侧检查整段跳过 ⇒ 该下游制品真空通过。
    缺陷 2:owners 跨候选制品取并集 ⇒ 同 topic 另一份下游制品的场景行掩盖本制品的缺失。
    """

    GOOD_REL = "downstream/2026-01-01-scope-demo/report.md"
    BAD_REL = "downstream/2026-02-01-scope-demo/report.md"
    ORPHAN_REL = "downstream/2026-01-01-probe/report.md"

    def _same_topic_docs(self, good_text: str, bad_text: str) -> list[RepoDocument]:
        return [
            RepoDocument(
                "upstream",
                "scope-demo",
                _doc("upstream/scope-demo.md", UPSTREAM_ONE_SCENARIO),
            ),
            RepoDocument("downstream", "scope-demo", _doc(self.GOOD_REL, good_text)),
            RepoDocument("downstream", "scope-demo", _doc(self.BAD_REL, bad_text)),
        ]

    def test_sibling_downstream_cannot_mask_the_missing_scene_line(self) -> None:
        """同 topic 两份下游制品,只有一份缺场景行 ⇒ 只指名那一份。"""
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "downstream",
            self._same_topic_docs(DOWNSTREAM_ONE_CASE_WITH_SCENE, DOWNSTREAM_ONE_CASE_WITHOUT_SCENE),
        )
        hits = [item for item in result.failures if "缺少" in item.message]
        self.assertEqual(
            1,
            len(hits),
            f"必须**只**报出缺场景行的那一份: {[i.message for i in result.failures]}",
        )
        violation = hits[0]
        self.assertIn("V-1", violation.message)
        self.assertEqual(self.BAD_REL, violation.rel)
        expected_line = DOWNSTREAM_ONE_CASE_WITHOUT_SCENE.split("\n").index("### V-1: 正常路径") + 1
        self.assertEqual(expected_line, violation.line)
        self.assertIn(f"{self.BAD_REL}:{expected_line}", violation.message)
        self.assertTrue(
            all(self.GOOD_REL not in item.message for item in result.failures),
            f"另一份制品不得被点名: {[i.message for i in result.failures]}",
        )

    def test_downstream_without_same_topic_upstream_is_still_checked(self) -> None:
        """没有同 topic 上游文档的下游制品不得真空通过。"""
        docs = [
            RepoDocument("downstream", "probe", _doc(self.ORPHAN_REL, DOWNSTREAM_ONE_CASE_WITHOUT_SCENE)),
        ]
        result = evaluate_repo([_criterion(REPO_REQUIRE_FIELD_PARAMS)], "downstream", docs)
        hits = [item for item in result.failures if "缺少" in item.message]
        self.assertEqual(
            1,
            len(hits),
            f"无上游时下游侧检查也必须执行: {[i.message for i in result.failures]}",
        )
        violation = hits[0]
        self.assertIn("V-1", violation.message)
        self.assertEqual(self.ORPHAN_REL, violation.rel)
        expected_line = DOWNSTREAM_ONE_CASE_WITHOUT_SCENE.split("\n").index("### V-1: 正常路径") + 1
        self.assertEqual(expected_line, violation.line)
        self.assertIn(f"{self.ORPHAN_REL}:{expected_line}", violation.message)

    def test_every_downstream_with_a_scene_line_passes(self) -> None:
        """正例 —— 所有 V-n 都有场景行 ⇒ 通过。"""
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "downstream",
            self._same_topic_docs(DOWNSTREAM_ONE_CASE_WITH_SCENE, DOWNSTREAM_ONE_CASE_WITH_SCENE),
        )
        self.assertTrue(
            result.passed,
            f"所有 V 都有场景行 ⇒ 必须通过: {[i.message for i in result.failures]}",
        )

    def test_scene_coverage_on_the_from_side_is_unchanged(self) -> None:
        """S 侧覆盖语义零回归 —— 没有下游声明场景时仍报「S-1 无场景覆盖」。"""
        docs = [
            RepoDocument(
                "upstream",
                "scope-demo",
                _doc("upstream/scope-demo.md", UPSTREAM_ONE_SCENARIO),
            ),
            RepoDocument(
                "downstream",
                "scope-demo",
                _doc("downstream/scope-demo.md", DOWNSTREAM_ONE_CASE_WITHOUT_SCENE),
            ),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "downstream", docs)
        messages = [item.message for item in result.failures]
        self.assertTrue(
            any("S-1 无场景覆盖" in message for message in messages),
            f"S 侧覆盖语义不得回归: {messages}",
        )

    def test_orphan_without_require_field_is_not_flagged(self) -> None:
        """`require_field` 缺席 ⇒ 行为逐字不变(不报「缺少」)。"""
        docs = [
            RepoDocument("downstream", "probe", _doc(self.ORPHAN_REL, DOWNSTREAM_ONE_CASE_WITHOUT_SCENE)),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "downstream", docs)
        messages = [item.message for item in result.failures]
        self.assertFalse(
            any("缺少" in message for message in messages),
            f"不要求字段行时不得报「缺少」: {messages}",
        )

    def test_cli_reports_orphan_artifact_missing_its_scene_line(self) -> None:
        """端到端:`ssdctl criteria <td>` 必须点名缺场景行的 V-n(无同 topic 上游也要查)。"""
        orphan_rel = "tech_design/2026-11-22-probe/README.md"
        with tempfile.TemporaryDirectory() as base:
            orphan = read_fixture("spec-td-readme.md").rstrip("\n") + (
                "\n\n## 验证用例\n\n### V-1: 正常路径\n\n**断言归属**: Change #1\n"
            )
            criteria = make_criteria(
                Path(base),
                extra=[
                    {
                        "id": CRITERION_ID,
                        "layer": "td",
                        "title": "跨层覆盖",
                        "kind": "coverage_complete",
                        "params": {
                            "from_prefix": "S",
                            "to_prefix": "V",
                            "via_field": "场景",
                            "scope": "repo",
                            "from_layer": "prd",
                            "to_layer": "td",
                            "require_field": True,
                        },
                        "blocking": True,
                        "source": "schema/sample.md:1",
                    }
                ],
            )
            repo = make_repo(
                Path(base),
                files={orphan_rel: orphan},
                criteria=criteria,
            )
            completed = run_cli(repo, "criteria", orphan_rel)
            self.assertEqual(1, completed.returncode, completed.stdout + completed.stderr)
            self.assertIn(
                "V-1 缺少 `**场景**:` 行",
                completed.stdout,
                f"CLI 必须点名缺场景行的 V-n: {completed.stdout}{completed.stderr}",
            )


if __name__ == "__main__":
    unittest.main()
