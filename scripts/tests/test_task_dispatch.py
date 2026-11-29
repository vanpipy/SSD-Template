"""派发谓词与派发单的单元测试(Round 5 任务域;契约 §6.4 / §6.9)。

覆盖:派发谓词 5 个合取各自的否决理由(短码 + 指名具体对象)、派发单的
排序与 `order` 连续性、同样输入 ⇒ 逐字节相同的派发单、`--max-concurrency`
只影响本轮取几个(被挡下的任务仍然 `dispatchable=true`)、记录字段逐字冻结。

`brief_renderer` 用本文件内的桩(不 import `lib.brief`):B lane 的 brief 模块
尚未落地,桩保证本 lane 的测试自足。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _support import *  # noqa: F401,F403  (把 scripts/ 放进 sys.path)

from lib.criteria import Document, evaluate, load_criteria
from lib.tasks import (
    REASON_CONCURRENCY_LIMIT,
    REASON_DEPENDENCY_NOT_DONE,
    REASON_GROUP_OCCUPIED,
    REASON_LAYER_NOT_READY,
    REASON_STATE_NOT_TODO,
    REASON_WRITE_SET_CONFLICT,
    TaskError,
    build_dispatch_plan,
    criteria_id_space,
    evaluate_dispatchable,
    parse_assertion_ownership,
    parse_cases,
    parse_task_table,
)
from lib.util import sha256_text

PLAN_PATH = "plan/2026-11-22-layer-checklist/layer-checklist.md"

MIXED_TABLE = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 | 状态 |
|---|---------|------|----------|------|----------|------|------|
| 1 | a.md | 新增 | KD-1 | V-1 | g1 |  | Done |
| 2 | b.md | 新增 | KD-1 | V-1 | g1 |  | Todo |
| 3 | c.md | 新增 | KD-1 | V-1 | g2 | #1 | Todo |
| 4 | d.md | 新增 | KD-1 | V-1 | g3 |  | Doing |
| 5 | e.md | 新增 | KD-1 | V-1 | g4 | #2 | Todo |
"""

ALL_ELIGIBLE_TABLE = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 | 状态 |
|---|---------|------|----------|------|----------|------|------|
| 1 | a.md | 新增 | KD-1 | V-1 | g1 |  | Todo |
| 2 | b.md | 新增 | KD-1 | V-1 | g2 |  | Todo |
| 3 | c.md | 新增 | KD-1 | V-1 | g3 |  | Todo |
"""


def stub_brief(task, *, plan_path, workspace_root):
    """B lane 的 `render_brief` 桩(桩只在本测试文件里,不进 `scripts/lib/`)。"""
    return f"BRIEF {task.task_id} plan={plan_path} root={workspace_root}"


class DispatchPredicateTests(unittest.TestCase):
    def setUp(self):
        self.tasks = parse_task_table(MIXED_TABLE, plan_path=PLAN_PATH)
        self.by_row = {task.row_no: task for task in self.tasks}

    def test_all_conjuncts_holding_means_dispatchable(self):
        task = self.by_row[3]
        dispatchable, reasons = evaluate_dispatchable(
            self.tasks, task, layer_state="Ready"
        )
        self.assertTrue(dispatchable)
        self.assertEqual(reasons, ())

    def test_layer_not_ready_is_named(self):
        task = self.by_row[3]
        dispatchable, reasons = evaluate_dispatchable(
            self.tasks, task, layer_state="Draft"
        )
        self.assertFalse(dispatchable)
        self.assertEqual([reason.code for reason in reasons], [REASON_LAYER_NOT_READY])
        self.assertIn("Draft", reasons[0].text)

    def test_state_not_todo_is_named(self):
        task = self.by_row[4]
        dispatchable, reasons = evaluate_dispatchable(
            self.tasks, task, layer_state="Ready"
        )
        self.assertFalse(dispatchable)
        self.assertEqual([reason.code for reason in reasons], [REASON_STATE_NOT_TODO])
        self.assertIn("Doing", reasons[0].text)

    def test_dependency_not_done_names_the_dependency(self):
        task = self.by_row[5]
        dispatchable, reasons = evaluate_dispatchable(
            self.tasks, task, layer_state="Ready"
        )
        self.assertFalse(dispatchable)
        self.assertEqual(
            [reason.code for reason in reasons], [REASON_DEPENDENCY_NOT_DONE]
        )
        self.assertIn("T-2026-11-22-layer-checklist-2", reasons[0].text)
        self.assertIn("Todo", reasons[0].text)

    def test_group_occupied_names_group_and_occupier(self):
        task = self.by_row[2]
        dispatchable, reasons = evaluate_dispatchable(
            self.tasks, task, layer_state="Ready"
        )
        self.assertFalse(dispatchable)
        self.assertEqual([reason.code for reason in reasons], [REASON_GROUP_OCCUPIED])
        self.assertIn("g1", reasons[0].text)
        self.assertIn("T-2026-11-22-layer-checklist-1", reasons[0].text)

    def test_write_set_conflict_names_path_and_occupier(self):
        task = self.by_row[3]
        dispatchable, reasons = evaluate_dispatchable(
            self.tasks,
            task,
            layer_state="Ready",
            occupied_write_sets=(("T-occupier-1", "c.md"),),
        )
        self.assertFalse(dispatchable)
        self.assertEqual(
            [reason.code for reason in reasons], [REASON_WRITE_SET_CONFLICT]
        )
        self.assertIn("c.md", reasons[0].text)
        self.assertIn("T-occupier-1", reasons[0].text)

    def test_each_false_branch_has_its_own_reason_code(self):
        """5 个 false 分支的短码互不相同(可机器判别)。"""
        codes = {
            REASON_LAYER_NOT_READY,
            REASON_STATE_NOT_TODO,
            REASON_DEPENDENCY_NOT_DONE,
            REASON_GROUP_OCCUPIED,
            REASON_WRITE_SET_CONFLICT,
        }
        self.assertEqual(len(codes), 5)


class DispatchPlanTests(unittest.TestCase):
    def setUp(self):
        self.tasks = parse_task_table(ALL_ELIGIBLE_TABLE, plan_path=PLAN_PATH)

    def _plan(self, **kwargs):
        kwargs.setdefault("layer_state", "Ready")
        kwargs.setdefault("brief_renderer", stub_brief)
        return build_dispatch_plan(self.tasks, **kwargs)

    def test_order_is_contiguous_from_one(self):
        plan = self._plan()
        self.assertEqual([record["order"] for record in plan], [1, 2, 3])

    def test_record_fields_are_frozen(self):
        plan = self._plan()
        self.assertEqual(
            set(plan[0]),
            {
                "task_id",
                "order",
                "write_set",
                "group",
                "deps",
                "workspace_root",
                "brief",
                "brief_sha256",
                "covering_cases",
                "criteria_items",
            },
        )
        self.assertEqual(plan[0]["workspace_root"], ".")
        self.assertEqual(plan[0]["write_set"], ["a.md"])
        self.assertEqual(plan[0]["group"], "g1")
        self.assertEqual(plan[0]["deps"], [])
        self.assertEqual(plan[0]["covering_cases"], ["V-1"])

    def test_brief_sha256_matches_the_brief(self):
        plan = self._plan()
        record = plan[0]
        self.assertEqual(record["brief_sha256"], sha256_text(record["brief"]))
        self.assertTrue(record["brief_sha256"].startswith("sha256:"))
        self.assertIn(record["task_id"], record["brief"])

    def test_same_input_yields_byte_identical_plan(self):
        first = json.dumps(self._plan(), ensure_ascii=False, sort_keys=True)
        second = json.dumps(self._plan(), ensure_ascii=False, sort_keys=True)
        self.assertEqual(first, second)

    def test_plan_carries_no_absolute_path_or_timestamp(self):
        dump = json.dumps(self._plan(), ensure_ascii=False)
        self.assertNotIn("D:\\", dump)
        self.assertNotIn(":/", dump)

    def test_max_concurrency_limits_this_round_only(self):
        plan = self._plan(max_concurrency=1)
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["order"], 1)
        self.assertEqual(plan[0]["task_id"], "T-2026-11-22-layer-checklist-1")

    def test_blocked_task_stays_dispatchable_with_limit_reason(self):
        """被并发上限挡下的任务仍然 `dispatchable=true`,只是多一条理由。"""
        task = self.tasks[2]
        dispatchable, reasons = evaluate_dispatchable(
            self.tasks, task, layer_state="Ready", max_concurrency=1
        )
        self.assertTrue(dispatchable)
        self.assertEqual([reason.code for reason in reasons], [REASON_CONCURRENCY_LIMIT])
        self.assertIn("本轮并发上限 1", reasons[0].text)

    def test_plan_is_sorted_by_row_number(self):
        plan = self._plan()
        self.assertEqual(
            [record["task_id"] for record in plan],
            [
                "T-2026-11-22-layer-checklist-1",
                "T-2026-11-22-layer-checklist-2",
                "T-2026-11-22-layer-checklist-3",
            ],
        )


LEGACY_SIX_COLUMN_TABLE = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | schema/prd-checklist.md | 新增 | KD-1 | V-1 | ⬜ 待实现 |
"""


class ShippedPlanCriteriaTests(unittest.TestCase):
    """判据有区分力(B-11):用**仓内真的**判据去判非法取值,判据必须失败并指名。"""

    def _criterion(self, criterion_id):
        criteria = load_criteria(REPO_ROOT / "schema" / "criteria.json")
        for criterion in criteria:
            if criterion.id == criterion_id:
                return criterion
        self.fail(f"schema/criteria.json 里找不到 {criterion_id} 判据")

    def _evaluate(self, criterion_id, text):
        doc = Document(rel="plan.md", files=[("plan.md", text.split("\n"))])
        return evaluate([self._criterion(criterion_id)], doc, "plan")

    def test_state_criterion_fails_on_illegal_value_and_names_it(self):
        self.assertEqual(
            self._evaluate("PLAN-TASK-STATE", LEGACY_SIX_COLUMN_TABLE).failures, []
        )
        broken = LEGACY_SIX_COLUMN_TABLE.replace("⬜ 待实现", "进行中")
        result = self._evaluate("PLAN-TASK-STATE", broken)
        self.assertTrue(result.failures)
        message = result.failures[0].message
        self.assertIn("状态", message)
        self.assertIn("进行中", message)

    def test_verify_entry_criterion_fails_on_unknown_form_and_names_it(self):
        self.assertEqual(
            self._evaluate("PLAN-TASK-VERIFY-ENTRY", LEGACY_SIX_COLUMN_TABLE).failures,
            [],
        )
        broken = LEGACY_SIX_COLUMN_TABLE.replace("| V-1 |", "| V-1x |")
        result = self._evaluate("PLAN-TASK-VERIFY-ENTRY", broken)
        self.assertTrue(result.failures)
        self.assertIn("V-1x", result.failures[0].message)

    def test_columns_criterion_fails_when_header_is_wrong(self):
        broken = LEGACY_SIX_COLUMN_TABLE.replace(
            "| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |",
            "| # | 文件路径 | 类型 | 遵循决策 | 验证 | 负责人 | 状态 |",
        )
        result = self._evaluate("PLAN-TASK-COLUMNS", broken)
        self.assertTrue(result.failures)


class CoverIntervalUnionTests(unittest.TestCase):
    """覆盖区间的并集形态(回归钉住 `_parse_cover_changes` 的 token 扫描语义)。

    活仓制品的新语义是 `V-n` ⇔ `Change #n` 一一对应:每个 V-n 的 `**覆盖变更**`
    只覆盖自己的 Change #n,唯二例外是 V-12 的
    `Change #1 ~ Change #4 (...) 与 Change #12 (...)` —— 闭区间展开为区间,
    区间外的孤立 `#N` token 仍单独计入, 因此是 {1,2,3,4,12}。
    这条用例把该形态钉住:并集必须覆盖 Plan 里的全部 12 个 Change。
    """

    PLAN_FILE = REPO_ROOT / "plan" / "2026-11-22-layer-checklist" / "layer-checklist.md"

    def _plan_text(self) -> str:
        return self.PLAN_FILE.read_text(encoding="utf-8")

    def test_v12_cover_set_is_range_plus_isolated_token(self):
        cases = parse_cases(self._plan_text())
        self.assertEqual((1, 2, 3, 4, 12), cases["V-12"].cover_changes)
        self.assertEqual((1,), cases["V-1"].cover_changes)

    def test_cover_union_covers_every_change_of_the_plan(self):
        text = self._plan_text()
        cases = parse_cases(text)
        union = {number for case in cases.values() for number in case.cover_changes}
        self.assertEqual(set(range(1, 13)), union)

    def test_ownership_owners_match_the_declared_allocation(self):
        report = parse_assertion_ownership(self._plan_text(), plan_path=PLAN_PATH)
        self.assertEqual(
            {f"V-{number}": (number,) for number in range(1, 13)},
            report.owners,
        )

    def test_no_change_is_left_unowned_in_the_real_plan(self):
        """P7 反向完备性(活仓制品):12 个 Change 每个都被某个 V-n 归属 ⇒ 无 P7 告警。

        P7「告警不阻断」的行为本身由 `AssertionOwnershipTests` 的两条夹具用例覆盖
        (`test_p7_unowned_change_is_a_warning_and_does_not_block` /
        `test_p7_warning_does_not_block_the_parse`);这里钉的是**活仓 Plan 的归属完备性**
        —— 新语义下 `V-n` ⇔ `Change #n` 一一对应,每个 Change 恰有一个同名 V-n 归属它,
        所以 12 个 Change 全被归属、P7 无告警。
        """
        report = parse_assertion_ownership(self._plan_text(), plan_path=PLAN_PATH)
        owned = {number for numbers in report.owners.values() for number in numbers}
        self.assertEqual(set(range(1, 13)), owned)
        self.assertEqual((), report.warnings)


class AssertionOwnershipTests(unittest.TestCase):
    """断言归属解析器(契约 §6.13 P1~P8)与它在现有解析路径上的挂载点。

    - P1 归属行必须落在某个 `### V-n:` 段内(段外 ⇒ 硬失败并指名行号);
    - P2 bullet 前缀的归属行对判据引擎不可见 ⇒ 不计入声明,只告警;
    - P3 取值按 `,` 切分后**每项先 strip 再**匹配 `Change #n`(坏值 ⇒ 硬失败并指名);
    - P4 被归属的 Change 必须有 `### Change #n:` 标题(否则硬失败并指名);
    - P5 被归属的 Change 必须落在该用例的 `**覆盖变更**` 区间内(否则硬失败并指名区间);
    - P6 同一个用例不得重复归属同一个 Change(否则硬失败并指名);
    - P7 反向完备性:没被任何用例归属的 Change **只告警,不阻断**;
    - P8 制品级一致性:一旦出现归属行,每个 `### V-n:` 都至少要有一条;
    - **opt-in**:0 条可见归属行的制品 ⇒ 空 owners、无 problems、无 warnings;
    - 挂载点:`parse_task_table` 跑同一套校验 ⇒ `task scan` / `task advance` /
      `task brief` 三条 CLI 路径共用(硬失败走 `TaskError.problems` ⇒ `UsageError`
      ⇒ 退出码 2);
    - per-Change 判据 id 空间:`criteria:CHANGE-PLAN-003` 被接受,
      `criteria:CHANGE-PLAN-999` 被指名拒绝。
    """

    #: 真 Plan 的仓内相对路径 —— per-Change 判据(`schema/change-criteria.json`)的
    #: `artifact` 字段填的就是它,id 空间按这个路径挂接。
    REAL_PLAN_REL = "plan/2026-11-22-layer-checklist/layer-checklist.md"

    BASE_PLAN = """# 样例 Plan

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | docs/alpha.md | 新增 | KD-1 | V-1 | Todo |

## 变更清单 (Changes)

### Change #1: `docs/alpha.md`
**遵循决策**: KD-1

### Change #2: `docs/beta.md`
**遵循决策**: KD-1

### Change #3: `docs/gamma.md`
**遵循决策**: KD-1

### Change #4: `docs/delta.md`
**遵循决策**: KD-1

## 验证用例 (Verification)

### V-1: 覆盖变更 #1 与 #2
**场景**: S-1
**Given**: 样例仓
**When**: 实施变更 #1 与 #2
**Then**: 产出 alpha 与 beta
**断言归属**: Change #1, Change #2
- **覆盖变更**: Change #1 ~ Change #2

### V-2: 覆盖变更 #3
**场景**: S-2
**Given**: 样例仓
**When**: 实施变更 #3
**Then**: 产出 gamma
**断言归属**: Change #3
- **覆盖变更**: Change #3
"""

    CRITERIA_TABLE = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | docs/alpha.md | 新增 | KD-1 | {entry} | Todo |
"""

    # --- 解析器本身 ---------------------------------------------------------
    def test_valid_declarations_are_parsed_into_owners(self):
        report = parse_assertion_ownership(self.BASE_PLAN, plan_path="plan/sample.md")
        self.assertEqual({"V-1": (1, 2), "V-2": (3,)}, report.owners)

    def test_p3_item_is_stripped_before_matching(self):
        text = self.BASE_PLAN.replace(
            "**断言归属**: Change #1, Change #2",
            "**断言归属**:  Change #1 ,  Change #2  ",
        )
        report = parse_assertion_ownership(text, plan_path="plan/sample.md")
        self.assertEqual({"V-1": (1, 2), "V-2": (3,)}, report.owners)

    def test_p3_bad_value_is_rejected_and_named(self):
        text = self.BASE_PLAN.replace(
            "**断言归属**: Change #1, Change #2",
            "**断言归属**: Change #1, Change #x",
        )
        with self.assertRaises(TaskError) as ctx:
            parse_assertion_ownership(text, plan_path="plan/sample.md")
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("Change #x", joined)
        self.assertIn("非法", joined)
        self.assertIn("plan/sample.md:", joined)

    def test_p4_unknown_change_is_rejected_and_named(self):
        text = self.BASE_PLAN.replace(
            "**断言归属**: Change #3", "**断言归属**: Change #99"
        )
        with self.assertRaises(TaskError) as ctx:
            parse_assertion_ownership(text, plan_path="plan/sample.md")
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("Change #99", joined)
        self.assertIn("不存在的", joined)

    def test_p5_change_outside_cover_is_rejected_and_named(self):
        text = self.BASE_PLAN.replace(
            "**断言归属**: Change #1, Change #2",
            "**断言归属**: Change #1, Change #3",
        )
        with self.assertRaises(TaskError) as ctx:
            parse_assertion_ownership(text, plan_path="plan/sample.md")
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("Change #3", joined)
        self.assertIn("覆盖区间", joined)
        self.assertIn("[1, 2]", joined)

    def test_p6_duplicate_ownership_in_same_case_is_rejected_and_named(self):
        text = self.BASE_PLAN.replace(
            "**断言归属**: Change #1, Change #2",
            "**断言归属**: Change #1\n**断言归属**: Change #1",
        )
        with self.assertRaises(TaskError) as ctx:
            parse_assertion_ownership(text, plan_path="plan/sample.md")
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("重复归属", joined)
        self.assertIn("Change #1", joined)

    def test_p8_case_without_declaration_is_rejected_and_named(self):
        text = self.BASE_PLAN.replace("**断言归属**: Change #3\n", "")
        with self.assertRaises(TaskError) as ctx:
            parse_assertion_ownership(text, plan_path="plan/sample.md")
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("V-2", joined)
        self.assertIn("没有「断言归属」声明", joined)

    def test_p1_ownership_line_outside_case_section_is_rejected_and_named(self):
        text = self.BASE_PLAN.replace(
            "## 验证用例 (Verification)",
            "**断言归属**: Change #1\n\n## 验证用例 (Verification)",
        )
        with self.assertRaises(TaskError) as ctx:
            parse_assertion_ownership(text, plan_path="plan/sample.md")
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("不在任何 `### V-n:` 段内", joined)

    def test_prose_mention_is_not_a_declaration(self):
        """散文里提到「断言归属」不构成违规(只认行首粗体形态)。"""
        text = self.BASE_PLAN.replace(
            "## 验证用例 (Verification)",
            "本节的 **断言归属** 由验证用例承担。\n\n## 验证用例 (Verification)",
        )
        report = parse_assertion_ownership(text, plan_path="plan/sample.md")
        self.assertEqual({"V-1": (1, 2), "V-2": (3,)}, report.owners)

    def test_p7_unowned_change_is_a_warning_and_does_not_block(self):
        report = parse_assertion_ownership(self.BASE_PLAN, plan_path="plan/sample.md")
        joined = " / ".join(report.warnings)
        self.assertIn("Change #4", joined)
        self.assertIn("告警", joined)

    def test_p2_bullet_form_is_invisible_and_only_warns(self):
        text = self.BASE_PLAN.replace("**断言归属**: ", "- **断言归属**: ")
        report = parse_assertion_ownership(text, plan_path="plan/sample.md")
        self.assertEqual({}, report.owners)
        joined = " / ".join(report.warnings)
        self.assertIn("bullet", joined)

    def test_opt_in_zero_declaration_behaves_as_before(self):
        text = "\n".join(
            line for line in self.BASE_PLAN.splitlines() if "**断言归属**" not in line
        )
        report = parse_assertion_ownership(text, plan_path="plan/sample.md")
        self.assertEqual({}, report.owners)
        self.assertEqual((), report.warnings)

    # --- 挂载点 -------------------------------------------------------------
    def test_valid_plan_passes_the_hook(self):
        records = parse_task_table(self.BASE_PLAN, plan_path="plan/sample/sample.md")
        self.assertEqual(1, len(records))

    def test_broken_ownership_blocks_the_parse_and_names_the_line(self):
        text = self.BASE_PLAN.replace(
            "**断言归属**: Change #3", "**断言归属**: Change #99"
        )
        with self.assertRaises(TaskError) as ctx:
            parse_task_table(text, plan_path="plan/sample/sample.md")
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("Change #99", joined)
        self.assertIn("plan/sample/sample.md:", joined)

    def test_p7_warning_does_not_block_the_parse(self):
        records = parse_task_table(self.BASE_PLAN, plan_path="plan/sample/sample.md")
        self.assertEqual(1, len(records))

    # --- per-Change 判据 id 空间(契约 §7 C-16) ----------------------------
    def test_id_space_contains_per_change_ids_for_a_relative_plan_path(self):
        space = criteria_id_space(self.REAL_PLAN_REL)
        self.assertIsNotNone(space, "判据 id 空间没解析出来(仓根没定位到)")
        self.assertIn("CHANGE-PLAN-003", space)

    def test_existing_per_change_criterion_id_is_accepted(self):
        records = parse_task_table(
            self.CRITERIA_TABLE.format(entry="criteria:CHANGE-PLAN-003"),
            plan_path=self.REAL_PLAN_REL,
        )
        self.assertEqual(("criteria:CHANGE-PLAN-003",), records[0].criteria_items)

    def test_unknown_per_change_criterion_id_is_rejected_and_named(self):
        with self.assertRaises(TaskError) as ctx:
            parse_task_table(
                self.CRITERIA_TABLE.format(entry="criteria:CHANGE-PLAN-999"),
                plan_path=self.REAL_PLAN_REL,
            )
        joined = " / ".join(ctx.exception.problems)
        self.assertIn("CHANGE-PLAN-999", joined)
        self.assertIn("不存在的判据 id", joined)

    def test_same_name_id_in_both_id_spaces_is_rejected_and_named(self):
        """同名冲突:同一个 id 既是层判据、又是该 Plan 的 per-Change 判据 ⇒ 不可判定。"""
        criterion = {
            "id": "CHANGE-PLAN-003",
            "layer": "plan",
            "title": "同名冲突夹具",
            "kind": "line_present",
            "params": {"regex": "^x$"},
            "blocking": True,
            "source": "schema/criteria.json:1",
        }
        layer_file = {"version": 1, "criteria": [criterion]}
        change_file = {
            "version": 1,
            "criteria": [
                dict(
                    criterion,
                    artifact="plan/x.md",
                    target_file="schema/x-checklist.md",
                )
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            criteria_path = base / "criteria-conflict.json"
            criteria_path.write_text(
                json.dumps(layer_file, ensure_ascii=False), encoding="utf-8"
            )
            repo = make_repo(base, criteria=criteria_path)
            write_text(
                repo / "schema" / "change-criteria.json",
                json.dumps(change_file, ensure_ascii=False, indent=2) + "\n",
            )
            write_text(repo / "schema" / "x-checklist.md", "x\n")
            write_text(repo / "plan" / "x.md", "# x\n")
            with self.assertRaises(TaskError) as ctx:
                parse_task_table(
                    self.CRITERIA_TABLE.format(entry="criteria:CHANGE-PLAN-003"),
                    plan_path=str(repo / "plan" / "x.md"),
                )
            joined = " / ".join(ctx.exception.problems)
            self.assertIn("CHANGE-PLAN-003", joined)
            self.assertIn("同名冲突", joined)


if __name__ == "__main__":
    unittest.main()
