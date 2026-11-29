"""权威清单人工行签署核对(契约 §6.11 人工腿第③项 / §6.14 D15)。

被测对象:`scripts/lib/checklists.py`(清单解析 + 作用域派生 + 差集指名)
与 `scripts/lib/commands.py` 的 `_task_human_leg`(把差集接进 `--to Done` 前置检查)。

本模块只读不写仓内制品;所有夹具都在临时目录里造。

红灯证明:把「已签清单人工行」那一行从夹具里删掉,`test_signed_manual_rows_pass`
必然转红(差集非空 ⇒ 指名未签行);把评审人从 `human:` 改成 `agent:`,签署行不再
被承认,`test_agent_signature_does_not_count_as_signed` 必然转红。
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import checklists as checklists_mod  # noqa: E402  (必须在 sys.path 调整之后)
from lib import commands  # noqa: E402
from lib import tasks as tasks_mod  # noqa: E402

#: 一份合成权威清单(形态与 `schema/plan-checklist.md` 同构:头部三行 + 4 列表)。
CHECKLIST_TEXT = """# 权威清单: Plan 层自检清单

> **层码**: PLAN
> **适用路径**: `plan/**`, `schema/plan.md`
> **判据集**: `schema/criteria.json` 的 `layer: "plan"` 判据集(共 25 条)

## 清单条目 (Checklist Items)

| 项 id | 来源 | 要求 | 判定方 |
|------|------|------|------|
| GATE-PLAN-01 | 模板门禁项 | 复审段四行齐全 | 人工 |
| GATE-PLAN-02 | 模板门禁项 | 变更索引表头逐字 | 人工 |
| PLAN-SECTIONS | 判据项 | Plan 必填段齐全 | 机器 |

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始 |
"""

CHECKLIST_REL = "schema/plan-checklist.md"
PLAN_REL = "plan/2026-11-22-layer-checklist/layer-checklist.md"


def artifact_text(reviewer: str = "human:alice", signed: str = "") -> str:
    """合成一份 Plan 制品:含 `### Change #1` 小节 + `## 复审 (Review)` 段。"""
    return (
        "# Plan\n\n"
        "## 变更清单 (Changes)\n\n"
        "### Change #1: `schema/plan-checklist.md`\n\n"
        "**遵循决策**: KD-1 — 清单本体\n\n"
        "## 复审 (Review)\n\n"
        f"> **评审人**: {reviewer}\n"
        "> **评审日期**: 2026-11-28\n"
        "> **评审结论**: 通过\n"
        "> **评审方式**: 人工介入\n"
        f"{signed}"
        "\n## 变更记录 (Change Log)\n\n"
        "| 日期 | 变更 |\n"
        "|------|------|\n"
        "| 2026-11-28 | 初始 |\n"
    )


def ownership_plan(
    reviewer: str = "human:alice",
    carriers: str = "",
    declarations: bool = True,
) -> str:
    """合成一份带归属声明的 Plan 制品(照现网 Plan 的真实形状)。

    - 三个 Change:#1 / #9 / #12;三个用例各归属其中一个:
      V-1 → #1、V-2 → #9、V-5 → #12 ⇒
      `owners = {V-1: (1,), V-2: (9,), V-5: (12,)}`。
    - ⇒ 应签集合:`#1 → {V-1}`、`#9 → {V-2}`、`#12 → {V-5}`;
      **每条归属声明只产生一条应签**——`**覆盖变更**` 是覆盖边,不参与
      应签派生(Lead m01349 更正:覆盖 / 归属 / 验证列 三条边互不替代)。
    - `carriers` 原样插进复审段(载体行写在那儿);`declarations=False` 制造
      **0 条归属声明**的 opt-in 制品。
    """
    v1 = "**断言归属**: Change #1\n" if declarations else ""
    v2 = "**断言归属**: Change #9\n" if declarations else ""
    v5 = "**断言归属**: Change #12\n" if declarations else ""
    return (
        "# Plan\n\n"
        "## 变更清单 (Changes)\n\n"
        "### Change #1: `schema/plan-checklist.md`\n\n"
        "**遵循决策**: KD-1 — 清单本体\n\n"
        "### Change #9: `prd/2026-11-22/layer-checklist.md`\n\n"
        "**遵循决策**: KD-2 — 产物实例\n\n"
        "### Change #12: `WORKFLOW.md`\n\n"
        "**遵循决策**: KD-5 — 提交卡点\n\n"
        "## 验证用例 (Verification)\n\n"
        "### V-1: 归属 #1\n\n"
        "**场景**: S-1\n\n"
        "**覆盖变更**: Change #1\n\n"
        f"{v1}\n"
        "### V-2: 归属 #9\n\n"
        "**场景**: S-2\n\n"
        "**覆盖变更**: Change #9\n\n"
        f"{v2}\n"
        "### V-5: 归属 #12\n\n"
        "**场景**: S-3\n\n"
        "**覆盖变更**: Change #12\n\n"
        f"{v5}\n"
        "## 复审 (Review)\n\n"
        f"> **评审人**: {reviewer}\n"
        "> **评审日期**: 2026-11-28\n"
        "> **评审结论**: 通过\n"
        "> **评审方式**: 人工介入\n"
        f"{carriers}"
        "\n## 变更记录 (Change Log)\n\n"
        "| 日期 | 变更 |\n"
        "|------|------|\n"
        "| 2026-11-28 | 初始 |\n"
    )


class ChecklistParseTests(unittest.TestCase):
    """清单形态解析。"""

    def test_parses_header_scopes_and_rows(self) -> None:
        checklist = checklists_mod.parse_checklist(CHECKLIST_TEXT, CHECKLIST_REL)
        self.assertEqual("PLAN", checklist.layer)
        self.assertEqual(("plan/**", "schema/plan.md"), checklist.scopes)
        self.assertEqual(3, len(checklist.rows))
        self.assertEqual(
            ("GATE-PLAN-01", "GATE-PLAN-02"),
            tuple(row.item_id for row in checklist.manual_rows),
        )
        self.assertEqual("机器", checklist.rows[2].judge)

    def test_missing_scope_header_is_named(self) -> None:
        broken = CHECKLIST_TEXT.replace(
            "> **适用路径**: `plan/**`, `schema/plan.md`\n", ""
        )
        with self.assertRaises(checklists_mod.ChecklistError) as ctx:
            checklists_mod.parse_checklist(broken, CHECKLIST_REL)
        self.assertIn("适用路径", str(ctx.exception))

    def test_unknown_judge_value_is_rejected(self) -> None:
        broken = CHECKLIST_TEXT.replace("| 人工 |", "| 外星人 |")
        with self.assertRaises(checklists_mod.ChecklistError) as ctx:
            checklists_mod.parse_checklist(broken, CHECKLIST_REL)
        self.assertIn("判定方", str(ctx.exception))

    def test_row_must_have_four_cells(self) -> None:
        broken = CHECKLIST_TEXT.replace(
            "| GATE-PLAN-02 | 模板门禁项 | 变更索引表头逐字 | 人工 |",
            "| GATE-PLAN-02 | 模板门禁项 | 人工 |",
        )
        with self.assertRaises(checklists_mod.ChecklistError):
            checklists_mod.parse_checklist(broken, CHECKLIST_REL)


class ScopeAndDiffTests(unittest.TestCase):
    """作用域派生 + 未签差集。"""

    def setUp(self) -> None:
        self.checklist = checklists_mod.parse_checklist(CHECKLIST_TEXT, CHECKLIST_REL)

    def test_scope_matches_by_glob(self) -> None:
        self.assertTrue(checklists_mod.matches_scope(self.checklist, PLAN_REL))
        self.assertTrue(checklists_mod.matches_scope(self.checklist, "schema/plan.md"))
        self.assertFalse(checklists_mod.matches_scope(self.checklist, "WORKFLOW.md"))

    def test_write_set_derives_scope(self) -> None:
        hit = checklists_mod.checklists_for_write_set((self.checklist,), (PLAN_REL,))
        self.assertEqual(1, len(hit))
        miss = checklists_mod.checklists_for_write_set((self.checklist,), ("WORKFLOW.md",))
        self.assertEqual(0, len(miss))

    def test_unsigned_rows_are_named_one_by_one(self) -> None:
        pending = checklists_mod.unsigned_manual_rows(
            (self.checklist,), (PLAN_REL,), frozenset()
        )
        self.assertEqual(
            (
                "schema/plan-checklist.md#GATE-PLAN-01",
                "schema/plan-checklist.md#GATE-PLAN-02",
            ),
            pending,
        )

    def test_signed_rows_leave_the_pending_set(self) -> None:
        signed = frozenset({(CHECKLIST_REL, "GATE-PLAN-01")})
        pending = checklists_mod.unsigned_manual_rows((self.checklist,), (PLAN_REL,), signed)
        self.assertEqual(("schema/plan-checklist.md#GATE-PLAN-02",), pending)

    def test_human_reviewer_predicate(self) -> None:
        self.assertTrue(checklists_mod.is_human_reviewer("human:alice"))
        self.assertTrue(checklists_mod.is_human_reviewer("alice"))
        self.assertFalse(checklists_mod.is_human_reviewer("agent:plan-author"))
        self.assertFalse(checklists_mod.is_human_reviewer(""))

    def test_signed_rows_only_count_inside_review_section(self) -> None:
        text = artifact_text(
            signed=f"> **已签清单人工行**: {CHECKLIST_REL}#GATE-PLAN-01\n"
        )
        self.assertEqual(
            frozenset({(CHECKLIST_REL, "GATE-PLAN-01")}),
            checklists_mod.signed_manual_rows(text),
        )
        outside = text + f"\n> **已签清单人工行**: {CHECKLIST_REL}#GATE-PLAN-02\n"
        outside_signed = checklists_mod.signed_manual_rows(outside)
        self.assertIn((CHECKLIST_REL, "GATE-PLAN-01"), outside_signed)
        self.assertNotIn((CHECKLIST_REL, "GATE-PLAN-02"), outside_signed)


class HumanLegTests(unittest.TestCase):
    """`_task_human_leg` 把差集接进 `--to Done` 前置检查。"""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "schema").mkdir(parents=True, exist_ok=True)
        (self.root / CHECKLIST_REL).write_text(CHECKLIST_TEXT, encoding="utf-8")

    @staticmethod
    def record(file_path: str = PLAN_REL, row_no: int = 1) -> SimpleNamespace:
        return SimpleNamespace(file_path=file_path, row_no=row_no)

    def test_unsigned_manual_rows_are_named(self) -> None:
        problems = commands._task_human_leg(
            self.root, [], self.record(), artifact_text(), PLAN_REL
        )
        joined = "\n".join(problems)
        self.assertIn("schema/plan-checklist.md#GATE-PLAN-01", joined)
        self.assertIn("schema/plan-checklist.md#GATE-PLAN-02", joined)

    def test_signed_manual_rows_leave_no_problem(self) -> None:
        text = artifact_text(
            signed=(
                f"> **已签清单人工行**: {CHECKLIST_REL}#GATE-PLAN-01\n"
                f"> **已签清单人工行**: {CHECKLIST_REL}#GATE-PLAN-02\n"
            )
        )
        problems = commands._task_human_leg(
            self.root, [], self.record(), text, PLAN_REL
        )
        self.assertEqual([], [p for p in problems if "清单人工行" in p])

    def test_agent_signature_does_not_count_as_signed(self) -> None:
        text = artifact_text(
            reviewer="agent:plan-author",
            signed=f"> **已签清单人工行**: {CHECKLIST_REL}#GATE-PLAN-01\n",
        )
        problems = commands._task_human_leg(
            self.root, [], self.record(), text, PLAN_REL
        )
        joined = "\n".join(problems)
        self.assertIn("不是人工署名", joined)
        # `agent:` 署名 ⇒ 已签集合按空集算 ⇒ 人工行仍然全部未签
        self.assertIn("schema/plan-checklist.md#GATE-PLAN-01", joined)
        self.assertIn("schema/plan-checklist.md#GATE-PLAN-02", joined)

    def test_write_set_outside_any_checklist_yields_no_manual_problem(self) -> None:
        problems = commands._task_human_leg(
            self.root, [], self.record(file_path="WORKFLOW.md"), artifact_text(), PLAN_REL
        )
        self.assertEqual([], [p for p in problems if "清单人工行" in p])


class PerChangeCriterionTests(unittest.TestCase):
    """per-Change 判据空间接进机器腿(契约 §7 C-16)。"""

    def test_change_criterion_resolves_against_its_target_file(self) -> None:
        ok, detail = commands._task_run_criterion(
            REPO_ROOT, REPO_ROOT / PLAN_REL, PLAN_REL, "CHANGE-PLAN-001"
        )
        self.assertTrue(ok, f"CHANGE-PLAN-001 应通过(清单表头行存在): {detail}")

    def test_unknown_criterion_id_is_named(self) -> None:
        ok, detail = commands._task_run_criterion(
            REPO_ROOT, REPO_ROOT / PLAN_REL, PLAN_REL, "CHANGE-PLAN-NOPE"
        )
        self.assertFalse(ok)
        self.assertIn("判据不存在", detail)


class AssertionOwnershipSignatureTests(unittest.TestCase):
    """人工腿第②项:归属断言的独立签名载体(契约 §6.11 人工腿第②项 / §6.15)。

    样例照现网 Plan 的真实形状:**每个 Change 恰好一条应签**
    (`#1 → {V-1}`、`#9 → {V-2}`、`#12 → {V-5}`)——
    应签只按 `**断言归属**` 派生;`**覆盖变更**` 是覆盖边,不参与
    (Lead m01349 更正:覆盖 / 归属 / 验证列 三条边互不替代)。
    """

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "schema").mkdir(parents=True, exist_ok=True)
        (self.root / CHECKLIST_REL).write_text(CHECKLIST_TEXT, encoding="utf-8")

    @staticmethod
    def records() -> list[SimpleNamespace]:
        return [
            SimpleNamespace(file_path=PLAN_REL, row_no=1),
            SimpleNamespace(file_path=PLAN_REL, row_no=9),
            SimpleNamespace(file_path=PLAN_REL, row_no=12),
        ]

    @staticmethod
    def record(row_no: int = 1) -> SimpleNamespace:
        return SimpleNamespace(file_path=PLAN_REL, row_no=row_no)

    def human_leg(self, text: str, row_no: int = 1) -> list[str]:
        return commands._task_human_leg(
            self.root, self.records(), self.record(row_no), text, PLAN_REL
        )

    @staticmethod
    def two_case_variant() -> str:
        """一个 Change 被两个用例归属 ⇒ 应签集合是**两条**(不是单值)。"""
        return ownership_plan().replace(
            "**覆盖变更**: Change #12\n\n**断言归属**: Change #12",
            "**覆盖变更**: Change #1 ~ Change #12\n\n"
            "**断言归属**: Change #1, Change #12",
        )

    def test_signed_pairs_are_parsed_from_review_section(self) -> None:
        text = ownership_plan(
            carriers=(
                "> **已签断言归属**: Change #1 <- V-1\n"
                "> **已签断言归属**: Change #12 <- V-5\n"
            )
        )
        signed, problems = tasks_mod.parse_signed_assertion_ownership(text)
        self.assertEqual(frozenset({(1, "V-1"), (12, "V-5")}), signed)
        self.assertEqual((), problems)

    def test_arrow_separator_and_multiple_pairs_per_line(self) -> None:
        text = ownership_plan(
            carriers="> **已签断言归属**: Change #1 → V-1, Change #12 <- V-5\n"
        )
        signed, problems = tasks_mod.parse_signed_assertion_ownership(text)
        self.assertEqual(frozenset({(1, "V-1"), (12, "V-5")}), signed)
        self.assertEqual((), problems)

    def test_malformed_line_is_named_with_its_raw_text(self) -> None:
        text = ownership_plan(carriers="> **已签断言归属**: Change #1 <- X-1\n")
        signed, problems = tasks_mod.parse_signed_assertion_ownership(text)
        self.assertEqual(frozenset(), signed)
        self.assertEqual(1, len(problems))
        self.assertIn(
            "人工腿未判:已签断言归属行格式非法(Change #1 <- X-1)", problems[0]
        )

    def test_signed_pairs_only_count_inside_review_section(self) -> None:
        text = ownership_plan() + "\n> **已签断言归属**: Change #1 <- V-1\n"
        signed, problems = tasks_mod.parse_signed_assertion_ownership(text)
        self.assertEqual(frozenset(), signed)
        self.assertEqual((), problems)

    def test_unsigned_owners_are_listed_in_ascending_order(self) -> None:
        owners = tasks_mod.parse_assertion_ownership(ownership_plan()).owners
        # 应签只按归属边派生:每个 Change 恰好一条
        self.assertEqual({"V-1": (1,), "V-2": (9,), "V-5": (12,)}, owners)
        self.assertEqual(
            ("V-1",), tasks_mod.unsigned_assertion_owners(owners, frozenset(), 1)
        )
        self.assertEqual(
            ("V-2",), tasks_mod.unsigned_assertion_owners(owners, frozenset(), 9)
        )
        self.assertEqual(
            ("V-5",), tasks_mod.unsigned_assertion_owners(owners, frozenset(), 12)
        )
        self.assertEqual(
            ("V-5",),
            tasks_mod.unsigned_assertion_owners(owners, frozenset({(1, "V-1")}), 12),
        )

    def test_one_change_owned_by_two_cases_lists_both_in_order(self) -> None:
        owners = tasks_mod.parse_assertion_ownership(self.two_case_variant()).owners
        self.assertEqual((1, 12), owners["V-5"])
        self.assertEqual(
            ("V-1", "V-5"),
            tasks_mod.unsigned_assertion_owners(owners, frozenset(), 1),
        )
        joined = "\n".join(self.human_leg(self.two_case_variant(), row_no=1))
        self.assertIn(
            "人工腿未签:Change #1 的单元用例断言未签署 V-1(契约 §6.11 人工腿第②项)",
            joined,
        )
        self.assertIn(
            "人工腿未签:Change #1 的单元用例断言未签署 V-5(契约 §6.11 人工腿第②项)",
            joined,
        )

    def test_opt_in_without_declarations_does_not_block(self) -> None:
        text = ownership_plan(declarations=False)
        owners = tasks_mod.parse_assertion_ownership(text).owners
        self.assertEqual({}, owners)
        self.assertEqual((), tasks_mod.unsigned_assertion_owners(owners, frozenset(), 1))
        problems = self.human_leg(text)
        self.assertEqual([], [p for p in problems if "单元用例断言" in p])

    def test_agent_signature_counts_signed_set_as_empty(self) -> None:
        text = ownership_plan(
            reviewer="agent:plan-author",
            carriers=(
                "> **已签断言归属**: Change #1 <- V-1\n"
                "> **已签断言归属**: Change #12 <- V-5\n"
            ),
        )
        joined = "\n".join(self.human_leg(text))
        self.assertIn("不是人工署名", joined)
        # `agent:` 署名 ⇒ 已签集合按空集算 ⇒ 应签用例仍然全部未签
        self.assertIn(
            "人工腿未签:Change #1 的单元用例断言未签署 V-1(契约 §6.11 人工腿第②项)",
            joined,
        )
        joined12 = "\n".join(self.human_leg(text, row_no=12))
        self.assertIn(
            "人工腿未签:Change #12 的单元用例断言未签署 V-5(契约 §6.11 人工腿第②项)",
            joined12,
        )

    def test_wiring_names_each_unsigned_case(self) -> None:
        text = ownership_plan()
        joined = "\n".join(self.human_leg(text, row_no=1))
        self.assertIn(
            "人工腿未签:Change #1 的单元用例断言未签署 V-1(契约 §6.11 人工腿第②项)",
            joined,
        )
        # 交叉验证:#9 ⇒ {V-2};#12 ⇒ {V-5}
        joined9 = "\n".join(self.human_leg(text, row_no=9))
        self.assertIn(
            "人工腿未签:Change #9 的单元用例断言未签署 V-2(契约 §6.11 人工腿第②项)",
            joined9,
        )
        joined12 = "\n".join(self.human_leg(text, row_no=12))
        self.assertIn(
            "人工腿未签:Change #12 的单元用例断言未签署 V-5(契约 §6.11 人工腿第②项)",
            joined12,
        )

    def test_wiring_clears_when_every_case_is_signed(self) -> None:
        text = ownership_plan(
            carriers=(
                "> **已签断言归属**: Change #1 <- V-1\n"
                "> **已签断言归属**: Change #9 <- V-2\n"
                "> **已签断言归属**: Change #12 <- V-5\n"
            )
        )
        for row_no in (1, 9, 12):
            problems = self.human_leg(text, row_no=row_no)
            self.assertEqual([], [p for p in problems if "单元用例断言" in p])

    def test_unknown_change_and_case_are_named(self) -> None:
        text = ownership_plan(
            carriers=(
                "> **已签断言归属**: Change #3 <- V-1\n"
                "> **已签断言归属**: Change #1 <- V-9\n"
            )
        )
        joined = "\n".join(self.human_leg(text))
        self.assertIn("人工腿未判:已签断言归属行指名了不存在的 Change #3", joined)
        self.assertIn("人工腿未判:已签断言归属行指名了不存在的用例 V-9", joined)

    def test_malformed_carrier_is_reported_by_the_wiring(self) -> None:
        text = ownership_plan(carriers="> **已签断言归属**: Change #1 <- X-1\n")
        joined = "\n".join(self.human_leg(text))
        self.assertIn(
            "人工腿未判:已签断言归属行格式非法(Change #1 <- X-1)", joined
        )


if __name__ == "__main__":
    unittest.main()
