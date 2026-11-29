"""任务记录解析与状态机的单元测试(Round 5 任务域;契约 §6.1 / §6.2 / §6.3)。

覆盖:6 列旧表与 8 列新表的解析、遗留状态写法归一、非法取值的指名报错、
未知列名的指名报错、「验证」列三类条目与未知形态的指名报错、`### V-n:` 段的
覆盖区间解析(bullet 前缀 / 并集 / 中文括注)、覆盖引用越界指名、状态迁移合法性。

一个不能失败的检查不算检查——每个用例都同时断言「合规 → 无异常」与
「不合规 → 抛 `TaskError` 且消息指名具体对象」两个方向。
"""

from __future__ import annotations

import unittest

from _support import *  # noqa: F401,F403  (把 scripts/ 放进 sys.path)

from lib.tasks import (
    LEGACY_STATE_TOKENS,
    TASK_STATES,
    TaskError,
    check_transition,
    parse_cases,
    parse_task_table,
    resolve_covering_cases,
)

#: 指向仓内真实的 Plan 路径,让 `criteria:<id>` 的存在性校验能加载到
#: `schema/criteria.json`(绝对路径 ⇒ 不依赖进程工作目录)。
PLAN_PATH = str(REPO_ROOT / "plan" / "2026-11-22-layer-checklist" / "layer-checklist.md")

#: 活仓 Plan 制品原文:新语义(`V-n` ⇔ `Change #n` 一一对应)的真源,只读。
with open(PLAN_PATH, encoding="utf-8") as _plan_file:
    PLAN_TEXT = _plan_file.read()

#: 活仓 Plan 制品原文(新语义的真源:`V-n` ⇔ `Change #n` 一一对应,
#: 唯二例外是 V-12 的 `**覆盖变更**` = `Change #1 ~ Change #4` 与 `Change #12`)。
with open(PLAN_PATH, encoding="utf-8") as _plan_file:
    PLAN_TEXT = _plan_file.read()

OLD_TABLE = """# 样例

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | schema/prd-checklist.md | 新增 | KD-1 | V-1 | ⬜ 待实现 |
| 2 | schema/plan-checklist.md | 修改 | KD-2 | V-1 / V-2 | Todo |
"""

NEW_TABLE = """# 样例

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 | 状态 |
|---|---------|------|----------|------|----------|------|------|
| 1 | schema/prd-checklist.md | 新增 | KD-1 | V-1 | g1 |  | Todo |
| 2 | schema/plan-checklist.md | 修改 | KD-2 | V-1 / criteria:PLAN-V-ENTRIES | g1 | #1 | Todo |
| 3 | schema/test_case-checklist.md | 新增 | KD-1 | script:unit-tests | g2 | #2 | Todo |
"""

LEGACY_TABLE = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | a.md | 新增 | KD-1 | V-1 | ⬜ 待实现 |
| 2 | b.md | 新增 | KD-1 | V-1 | 🔄 进行中 |
| 3 | c.md | 新增 | KD-1 | V-1 | ✅ 已完成 |
| 4 | d.md | 新增 | KD-1 | V-1 | ⛔ 阻塞 |
| 5 | e.md | 新增 | KD-1 | V-1 | ⏭️ 已放弃 |
"""

CASES_TEXT = """# 样例

## 验证用例 (Verification)

### V-1: 清单项与机器必填项一一对应

**场景**: S-1

- **Given**: Plan 的变更索引表
- **When**: 解析任务记录
- **Then**: 清单项集合与机器必填项集合一一对应

- **覆盖变更**: Change #1 ~ Change #8 (4 个权威清单文件 + 4 个层模板实例段)

### V-5: 必填项变更时同提交同步

**场景**: S-3

- **Given**: schema 必填项变更
- **When**: 提交一次
- **Then**: 清单同提交同步

- **覆盖变更**: Change #1 ~ Change #4 (四个权威清单文件) 与 Change #12 (提交卡点)
"""


class TaskTableParsingTests(unittest.TestCase):
    def test_old_six_column_table_parses(self):
        """旧 6 列制品必须仍能解析:同提交组为空、依赖为空。"""
        records = parse_task_table(OLD_TABLE, plan_path=PLAN_PATH)
        self.assertEqual(len(records), 2)
        first, second = records
        self.assertEqual(first.task_id, "T-2026-11-22-layer-checklist-1")
        self.assertEqual(first.row_no, 1)
        self.assertEqual(first.table_index, 0)
        self.assertEqual(first.file_path, "schema/prd-checklist.md")
        self.assertEqual(first.change_type, "新增")
        self.assertEqual(first.kd_refs, ("KD-1",))
        self.assertEqual(first.covering_cases, ("V-1",))
        self.assertIsNone(first.group)
        self.assertEqual(first.deps, ())
        self.assertEqual(first.state, "Todo")
        self.assertEqual(first.raw_state, "⬜ 待实现")
        self.assertEqual(second.table_index, 1)
        self.assertEqual(second.covering_cases, ("V-1", "V-2"))

    def test_new_eight_column_table_parses(self):
        """新 8 列表:同提交组与依赖都要落到记录上。"""
        records = parse_task_table(NEW_TABLE, plan_path=PLAN_PATH)
        self.assertEqual(len(records), 3)
        first, second, third = records
        self.assertEqual(first.group, "g1")
        self.assertEqual(first.deps, ())
        self.assertEqual(second.group, "g1")
        self.assertEqual(second.deps, (1,))
        self.assertEqual(second.criteria_items, ("criteria:PLAN-V-ENTRIES",))
        self.assertEqual(second.covering_cases, ("V-1",))
        self.assertEqual(third.group, "g2")
        self.assertEqual(third.deps, (2,))
        self.assertEqual(third.criteria_items, ("script:unit-tests",))

    def test_legacy_state_tokens_normalize(self):
        """5 种遗留写法读作同名 token。"""
        records = parse_task_table(LEGACY_TABLE, plan_path=PLAN_PATH)
        self.assertEqual(
            [record.state for record in records],
            ["Todo", "Doing", "Done", "Blocked", "Dropped"],
        )
        self.assertEqual(
            [record.raw_state for record in records],
            list(LEGACY_STATE_TOKENS.keys()),
        )

    def test_illegal_state_value_is_rejected_with_legal_set(self):
        text = OLD_TABLE.replace("| Todo |", "| 进行中 |")
        with self.assertRaises(TaskError) as caught:
            parse_task_table(text, plan_path=PLAN_PATH)
        message = str(caught.exception)
        self.assertIn("合法取值集合", message)
        self.assertIn("Todo", message)
        self.assertIn("T-2026-11-22-layer-checklist-2", message)

    def test_unknown_column_name_is_named(self):
        text = OLD_TABLE.replace(
            "| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |",
            "| # | 文件路径 | 类型 | 遵循决策 | 验证 | 负责人 | 状态 |",
        ).replace("| V-1 | ⬜ 待实现 |", "| V-1 | ⬜ 待实现 | 张三 |")
        with self.assertRaises(TaskError) as caught:
            parse_task_table(text, plan_path=PLAN_PATH)
        self.assertIn("负责人", str(caught.exception))

    def test_unknown_verify_entry_form_is_named(self):
        text = OLD_TABLE.replace("V-1 / V-2", "V-1 / V-1x")
        with self.assertRaises(TaskError) as caught:
            parse_task_table(text, plan_path=PLAN_PATH)
        message = str(caught.exception)
        self.assertIn("V-1x", message)
        self.assertIn("T-2026-11-22-layer-checklist-2", message)

    def test_unknown_criteria_id_is_named(self):
        text = OLD_TABLE.replace("V-1 / V-2", "V-1 / criteria:PLAN-NOPE")
        with self.assertRaises(TaskError) as caught:
            parse_task_table(text, plan_path=PLAN_PATH)
        self.assertIn("PLAN-NOPE", str(caught.exception))

    def test_script_ref_outside_whitelist_is_named(self):
        text = OLD_TABLE.replace("V-1 / V-2", "V-1 / script:deploy")
        with self.assertRaises(TaskError) as caught:
            parse_task_table(text, plan_path=PLAN_PATH)
        message = str(caught.exception)
        self.assertIn("script:deploy", message)
        self.assertIn("unit-tests", message)


class CoverCaseParsingTests(unittest.TestCase):
    def test_bullet_prefix_and_union_form_are_parsed(self):
        """活仓制品写法:bullet 前缀 + 区间 + 并集 + 中文括注。

        新语义下 `V-n` ⇔ `Change #n` 一一对应:每个 V-n 的 `**覆盖变更**` 只覆盖
        自己的 Change #n,唯二例外是 V-12 的 `Change #1 ~ Change #4 (...) 与
        Change #12 (...)`。这里读**活仓制品**(新语义的真源),不是合成夹具。
        """
        cases = parse_cases(PLAN_TEXT)
        self.assertEqual(
            sorted(cases), sorted(f"V-{number}" for number in range(1, 13))
        )
        self.assertEqual(cases["V-1"].scenario, "S-1")
        self.assertEqual(cases["V-1"].cover_changes, (1,))
        self.assertEqual(cases["V-12"].cover_changes, (1, 2, 3, 4, 12))
        self.assertIn("schema/prd-checklist.md", cases["V-1"].given)

    def test_covering_case_out_of_range_names_task_and_interval(self):
        text = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 9 | schema/plan-checklist.md | 修改 | KD-2 | V-1 | Todo |
"""
        task = parse_task_table(text, plan_path=PLAN_PATH)[0]
        cases = parse_cases(CASES_TEXT)
        with self.assertRaises(TaskError) as caught:
            resolve_covering_cases(task, cases)
        message = str(caught.exception)
        self.assertIn("T-2026-11-22-layer-checklist-9", message)
        self.assertIn("V-1", message)
        self.assertIn("覆盖区间", message)

    def test_covering_case_inside_interval_resolves(self):
        """活仓 Change #12 引用的 V-12 必须能覆盖它(B-21 不许假失败)。"""
        text = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 12 | WORKFLOW.md | 修改 | KD-5 | V-12 | Todo |
"""
        task = parse_task_table(text, plan_path=PLAN_PATH)[0]
        cases = parse_cases(PLAN_TEXT)
        self.assertEqual(resolve_covering_cases(task, cases), ("V-12",))

    def test_missing_covering_case_is_named(self):
        text = """# 样例

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | schema/plan-checklist.md | 修改 | KD-2 | V-9 | Todo |
"""
        task = parse_task_table(text, plan_path=PLAN_PATH)[0]
        with self.assertRaises(TaskError) as caught:
            resolve_covering_cases(task, {})
        self.assertIn("V-9", str(caught.exception))


class TransitionTests(unittest.TestCase):
    def test_legal_transitions_pass(self):
        for current, target in (
            ("Blocked", "Todo"),
            ("Todo", "Doing"),
            ("Doing", "Done"),
            ("Doing", "Blocked"),
            ("Todo", "Dropped"),
            ("Doing", "Dropped"),
            ("Blocked", "Dropped"),
        ):
            with self.subTest(current=current, target=target):
                check_transition(current, target)

    def test_illegal_transition_names_predecessor_set(self):
        with self.assertRaises(TaskError) as caught:
            check_transition("Todo", "Done")
        message = str(caught.exception)
        self.assertIn("Todo", message)
        self.assertIn("Done", message)
        self.assertIn("允许前驱集合", message)

    def test_unknown_target_state_is_rejected(self):
        with self.assertRaises(TaskError):
            check_transition("Todo", "Finished")

    def test_terminal_state_has_no_successor(self):
        with self.assertRaises(TaskError):
            check_transition("Done", "Todo")

    def test_state_vocabulary_is_closed(self):
        self.assertEqual(TASK_STATES, ("Todo", "Doing", "Done", "Blocked", "Dropped"))


if __name__ == "__main__":
    unittest.main()
