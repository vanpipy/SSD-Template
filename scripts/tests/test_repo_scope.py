"""跨层判据(`scope=repo`)的测试。

契约 §4.1:`coverage_complete` 支持可选参数 `scope`(`doc` 默认 / `repo`)+ `from_layer` + `to_layer`。
`scope=repo` 的判据是**跨层**不变式:上游层声明的每个 ID,必须被下游层的某个声明经
`via_field` 覆盖。单文档求值做不到,必须把全仓制品集合喂给引擎。

本模块覆盖三件事:
1. 判据**能失败**:PRD 声明 S-1/S-2,Plan 只覆盖 S-1 ⇒ 必须报出 S-2 未覆盖;
2. 判据**能通过**:Plan 覆盖 S-1/S-2 ⇒ 无违规;
3. **不支持的参数必须显式失败**(报「不支持的 scope」),绝不允许静默通过 ——
   静默通过会把 Plan 的覆盖不变式变成假绿,比缺这条判据更危险。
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


def _criterion(params: dict, layer: str = "plan") -> Criterion:
    return Criterion(
        id="PLAN-COVERAGE-S",
        layer=layer,
        title="跨层覆盖",
        kind="coverage_complete",
        params=params,
        blocking=True,
        source="schema/plan.md:44",
    )


def _doc(rel: str, text: str) -> Document:
    return Document(rel=rel, files=[(rel, text.split("\n"))])


REPO_PARAMS = {
    "from_prefix": "S",
    "to_prefix": "V",
    "via_field": "场景",
    "scope": "repo",
    "from_layer": "prd",
    "to_layer": "plan",
}


class RepoScopeTests(unittest.TestCase):
    def test_repo_scope_reports_uncovered_scenario(self) -> None:
        """PRD 声明 S-1/S-2,Plan 只覆盖 S-1 ⇒ 必须报出 S-2 未覆盖。"""
        docs = [
            RepoDocument("prd", "scope-demo", _doc("prd/scope-demo.md", read_fixture("scope-prd.md"))),
            RepoDocument("plan", "scope-demo", _doc("plan/scope-demo.md", read_fixture("scope-plan.md"))),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "plan", docs)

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
            RepoDocument("prd", "scope-demo", _doc("prd/scope-demo.md", read_fixture("scope-prd.md"))),
            RepoDocument(
                "plan", "scope-demo", _doc("plan/scope-demo.md", read_fixture("scope-plan-full.md"))
            ),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "plan", docs)

        self.assertTrue(result.passed, f"全覆盖时判据必须通过: {[i.message for i in result.failures]}")
        self.assertEqual([], result.failures)

    def test_repo_scope_without_context_fails_closed(self) -> None:
        """没有全仓上下文 ⇒ 判失败,不是静默通过。"""
        result = evaluate_repo([_criterion(REPO_PARAMS)], "plan", None)

        self.assertFalse(result.passed)
        self.assertTrue(
            any("缺少跨层求值上下文" in item.message for item in result.failures),
            f"必须报缺少上下文: {[i.message for i in result.failures]}",
        )

    def test_unsupported_scope_fails_loudly(self) -> None:
        """不支持的 scope 值 ⇒ 显式失败(报「不支持的 scope」),严禁静默通过。"""
        params = dict(REPO_PARAMS)
        params["scope"] = "workspace"
        result = evaluate_repo([_criterion(params)], "plan", [])

        self.assertFalse(result.passed)
        self.assertTrue(
            any("不支持的 scope" in item.message for item in result.failures),
            f"必须报不支持的 scope: {[i.message for i in result.failures]}",
        )

    def test_repo_scope_needs_from_and_to_layer(self) -> None:
        """缺 from_layer/to_layer ⇒ 显式失败(参数契约 §4.1.1: 抛错,不放行)。"""
        params = {"from_prefix": "S", "to_prefix": "V", "via_field": "场景", "scope": "repo"}
        with self.assertRaises(CriteriaError) as ctx:
            evaluate_repo([_criterion(params)], "plan", [])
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
                                "id": "PLAN-COVERAGE-S",
                                "layer": "plan",
                                "title": "跨层覆盖",
                                "kind": "coverage_complete",
                                "params": {
                                    "from_prefix": "S",
                                    "to_prefix": "V",
                                    "via_field": "场景",
                                    "scope": "workspace",
                                    "from_layer": "prd",
                                    "to_layer": "plan",
                                },
                                "blocking": True,
                                "source": "schema/plan.md:44",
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
                                "id": "PLAN-COVERAGE-S",
                                "layer": "plan",
                                "title": "跨层覆盖",
                                "kind": "coverage_complete",
                                "params": {
                                    "from_prefix": "S",
                                    "to_prefix": "V",
                                    "via_field": "场景",
                                    "scope": "repo",
                                },
                                "blocking": True,
                                "source": "schema/plan.md:44",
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
        """端到端:`ssdctl criteria <plan>` 必须 exit 1 并报出 S-2。"""
        with tempfile.TemporaryDirectory() as base:
            repo = make_repo(
                Path(base),
                files={
                    "prd/2026-11-22/scope-demo.md": read_fixture("scope-prd.md"),
                    "plan/2026-11-22-scope-demo/scope-demo.md": read_fixture("scope-plan.md"),
                },
            )
            completed = run_cli(repo, "criteria", "plan/2026-11-22-scope-demo/scope-demo.md")

            self.assertEqual(1, completed.returncode, completed.stdout + completed.stderr)
            self.assertIn("S-2 无场景覆盖", completed.stdout)
            self.assertIn("PLAN-COVERAGE-S", completed.stdout)


REPO_REQUIRE_FIELD_PARAMS = dict(REPO_PARAMS, require_field=True)

PRD_ONE_SCENARIO = """# PRD

## 场景 (Scenarios)

### 场景: S-1 正常路径

- 正常路径
"""

PLAN_ONE_CASE_WITH_SCENE = """# Plan

## 验证用例 (Verification)

### V-1: 正常路径

**场景**: S-1
"""

# V-1 的声明位保留,但它自己**没有** `**场景**:` 行(反例)。
PLAN_ONE_CASE_WITHOUT_SCENE = """# Plan

## 验证用例 (Verification)

### V-1: 正常路径

**断言归属**: Change #1
"""


class RepoScopeRequireFieldTests(unittest.TestCase):
    """跨层求值路径上的 `require_field`(repo scope)。

    to 侧 = Plan 制品;每个 `V-n` 声明必须自带一条 `**场景**:` 行。
    """

    def _docs(self, plan_text: str) -> list[RepoDocument]:
        return [
            RepoDocument("prd", "scope-demo", _doc("prd/scope-demo.md", PRD_ONE_SCENARIO)),
            RepoDocument("plan", "scope-demo", _doc("plan/scope-demo.md", plan_text)),
        ]

    def test_repo_scope_require_field_passes_when_every_case_has_a_scene_line(self):
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "plan",
            self._docs(PLAN_ONE_CASE_WITH_SCENE),
        )
        self.assertTrue(
            result.passed,
            f"每个 V 都有场景行 ⇒ 必须通过: {[i.message for i in result.failures]}",
        )

    def test_repo_scope_require_field_fails_and_names_the_case(self):
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "plan",
            self._docs(PLAN_ONE_CASE_WITHOUT_SCENE),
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
        self.assertEqual("plan/scope-demo.md", violation.rel)
        expected_line = PLAN_ONE_CASE_WITHOUT_SCENE.split("\n").index("### V-1: 正常路径") + 1
        self.assertEqual(expected_line, violation.line)
        self.assertIn(f"plan/scope-demo.md:{expected_line}", violation.message)

    def test_repo_scope_without_require_field_keeps_the_old_behaviour(self):
        """`require_field` 不出现 ⇒ 跨层行为与旧实现一致(不新增「缺少」违规)。"""
        result = evaluate_repo(
            [_criterion(REPO_PARAMS)], "plan", self._docs(PLAN_ONE_CASE_WITHOUT_SCENE)
        )
        messages = [item.message for item in result.failures]
        self.assertFalse(
            any("缺少" in message for message in messages),
            f"不要求字段行时不得报「缺少」: {messages}",
        )


class RepoScopeRequireFieldIsolationTests(unittest.TestCase):
    """`require_field` 在跨层路径上的两个真实缺陷(看板 task-50)。

    缺陷 1:无同 topic 的上游 PRD 时,V 侧检查整段跳过 ⇒ 该 Plan 真空通过。
    缺陷 2:owners 跨候选制品取并集 ⇒ 同 topic 另一份 Plan 的场景行掩盖本制品的缺失。
    """

    GOOD_REL = "plan/2026-01-01-scope-demo/scope-demo.md"
    BAD_REL = "plan/2026-02-01-scope-demo/scope-demo.md"
    ORPHAN_REL = "plan/2026-01-01-probe/probe.md"

    def _same_topic_docs(self, good_text: str, bad_text: str) -> list[RepoDocument]:
        return [
            RepoDocument("prd", "scope-demo", _doc("prd/scope-demo.md", PRD_ONE_SCENARIO)),
            RepoDocument("plan", "scope-demo", _doc(self.GOOD_REL, good_text)),
            RepoDocument("plan", "scope-demo", _doc(self.BAD_REL, bad_text)),
        ]

    def test_sibling_plan_cannot_mask_the_missing_scene_line(self) -> None:
        """AC1:同 topic 两份 Plan,只有一份缺场景行 ⇒ 只指名那一份。"""
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "plan",
            self._same_topic_docs(PLAN_ONE_CASE_WITH_SCENE, PLAN_ONE_CASE_WITHOUT_SCENE),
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
        expected_line = PLAN_ONE_CASE_WITHOUT_SCENE.split("\n").index("### V-1: 正常路径") + 1
        self.assertEqual(expected_line, violation.line)
        self.assertIn(f"{self.BAD_REL}:{expected_line}", violation.message)
        self.assertTrue(
            all(self.GOOD_REL not in item.message for item in result.failures),
            f"另一份制品不得被点名: {[i.message for i in result.failures]}",
        )

    def test_plan_without_same_topic_prd_is_still_checked(self) -> None:
        """AC2:没有同 topic 上游 PRD 的 Plan 不得真空通过。"""
        docs = [
            RepoDocument("plan", "probe", _doc(self.ORPHAN_REL, PLAN_ONE_CASE_WITHOUT_SCENE)),
        ]
        result = evaluate_repo([_criterion(REPO_REQUIRE_FIELD_PARAMS)], "plan", docs)
        hits = [item for item in result.failures if "缺少" in item.message]
        self.assertEqual(
            1,
            len(hits),
            f"无上游 PRD 时 V 侧检查也必须执行: {[i.message for i in result.failures]}",
        )
        violation = hits[0]
        self.assertIn("V-1", violation.message)
        self.assertEqual(self.ORPHAN_REL, violation.rel)
        expected_line = PLAN_ONE_CASE_WITHOUT_SCENE.split("\n").index("### V-1: 正常路径") + 1
        self.assertEqual(expected_line, violation.line)
        self.assertIn(f"{self.ORPHAN_REL}:{expected_line}", violation.message)

    def test_every_plan_with_a_scene_line_passes(self) -> None:
        """AC3:正例 —— 所有 V-n 都有场景行 ⇒ 通过。"""
        result = evaluate_repo(
            [_criterion(REPO_REQUIRE_FIELD_PARAMS)],
            "plan",
            self._same_topic_docs(PLAN_ONE_CASE_WITH_SCENE, PLAN_ONE_CASE_WITH_SCENE),
        )
        self.assertTrue(
            result.passed,
            f"所有 V 都有场景行 ⇒ 必须通过: {[i.message for i in result.failures]}",
        )

    def test_scene_coverage_on_the_from_side_is_unchanged(self) -> None:
        """R4:S 侧覆盖语义零回归 —— 没有 Plan 声明场景时仍报「S-1 无场景覆盖」。"""
        docs = [
            RepoDocument("prd", "scope-demo", _doc("prd/scope-demo.md", PRD_ONE_SCENARIO)),
            RepoDocument(
                "plan", "scope-demo", _doc("plan/scope-demo.md", PLAN_ONE_CASE_WITHOUT_SCENE)
            ),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "plan", docs)
        messages = [item.message for item in result.failures]
        self.assertTrue(
            any("S-1 无场景覆盖" in message for message in messages),
            f"S 侧覆盖语义不得回归: {messages}",
        )

    def test_orphan_plan_without_require_field_is_not_flagged(self) -> None:
        """R5:`require_field` 缺席 ⇒ 行为逐字不变(不报「缺少」)。"""
        docs = [
            RepoDocument("plan", "probe", _doc(self.ORPHAN_REL, PLAN_ONE_CASE_WITHOUT_SCENE)),
        ]
        result = evaluate_repo([_criterion(REPO_PARAMS)], "plan", docs)
        messages = [item.message for item in result.failures]
        self.assertFalse(
            any("缺少" in message for message in messages),
            f"不要求字段行时不得报「缺少」: {messages}",
        )

    def test_cli_reports_the_orphan_plan_missing_its_scene_line(self) -> None:
        """AC2 的端到端版:`ssdctl criteria <plan>` 必须点名缺场景行的 V-n。"""
        with tempfile.TemporaryDirectory() as base:
            criteria = make_criteria(
                Path(base),
                drop={"PLAN-COVERAGE-S"},
                extra=[
                    {
                        "id": "PLAN-COVERAGE-S",
                        "layer": "plan",
                        "title": "跨层覆盖",
                        "kind": "coverage_complete",
                        "params": dict(REPO_REQUIRE_FIELD_PARAMS),
                        "blocking": True,
                        "source": "schema/plan.md:44",
                    }
                ],
            )
            repo = make_repo(
                Path(base),
                files={self.ORPHAN_REL: PLAN_ONE_CASE_WITHOUT_SCENE},
                criteria=criteria,
            )
            completed = run_cli(repo, "criteria", self.ORPHAN_REL)
            self.assertIn(
                "V-1 缺少 `**场景**:` 行",
                completed.stdout,
                f"CLI 必须点名缺场景行的 V-n: {completed.stdout}{completed.stderr}",
            )


if __name__ == "__main__":
    unittest.main()
