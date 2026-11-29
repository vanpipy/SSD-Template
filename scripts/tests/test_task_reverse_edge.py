"""反向边「Change → 对应单元用例」的单元测试(Round 8;契约 §6.13 的 P9 / P10)。

覆盖:反向边载体行的解析(行首粗体可见性)、P9 双向闭环的 4 条子规则、
P10 编号对齐、以及 **opt-in** 兼容(制品内 0 条 `**对应单元用例**` ⇒
P9/P10 完全不生效、旧制品零阻断)。

挂载点也在这里验:`parse_task_table` 是三条 CLI 路径(`task scan` /
`task advance` / `task brief`)共用的解析入口 ⇒ 反向边坏了在那里抛
`TaskError`,由 `lib/commands.py::_task_records` 转 UsageError ⇒ 退出码 2。
"""

from __future__ import annotations

import unittest

from _support import *  # noqa: F401,F403  (把 scripts/ 放进 sys.path)

from lib.tasks import (
    TaskError,
    parse_change_unit_cases,
    parse_task_table,
)

PLAN_PATH = "plan/sample.md"

#: 一致的合成制品:两个 Change、两个用例,正向边(`**断言归属**`)与反向边
#: (`**对应单元用例**`)一一对应且编号对齐(P10)。
BASE_PLAN = """# 样例

## 变更清单 (Changes)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 | 状态 |
|---|---------|------|----------|------|----------|------|------|
| 1 | a.md | 新增 | KD-1 | V-1 | g1 |  | Todo |
| 2 | b.md | 新增 | KD-1 | V-2 | g1 |  | Todo |

### Change #1: `a.md`

- **新增**: 新增文件 `a.md`。

**对应单元用例**: V-1

### Change #2: `b.md`

- **新增**: 新增文件 `b.md`。

**对应单元用例**: V-2

## 验证用例 (Verification)

### V-1: 第一个用例

**场景**: S-1
**覆盖变更**: Change #1
**断言归属**: Change #1

### V-2: 第二个用例

**场景**: S-2
**覆盖变更**: Change #2
**断言归属**: Change #2
"""

#: opt-in 制品:只有正向边,没有一行 `**对应单元用例**`(旧制品形态)。
OPT_IN_PLAN = BASE_PLAN.replace("\n**对应单元用例**: V-1", "").replace(
    "\n**对应单元用例**: V-2", ""
)


#: 编号不对齐(P10):正向边与反向边一起对调 —— `V-1` 归属 `Change #2`、
#: `V-2` 归属 `Change #1`,反向边也照着对调 ⇒ P9① 的双向闭环仍然自洽,
#: 但 P10 的「`V-n` ⇔ `Change #n`」被打破。
SWAPPED_PLAN = """# 样例

## 变更清单 (Changes)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 | 状态 |
|---|---------|------|----------|------|----------|------|------|
| 1 | a.md | 新增 | KD-1 | V-2 | g1 |  | Todo |
| 2 | b.md | 新增 | KD-1 | V-1 | g1 |  | Todo |

### Change #1: `a.md`

- **新增**: 新增文件 `a.md`。

**对应单元用例**: V-2

### Change #2: `b.md`

- **新增**: 新增文件 `b.md`。

**对应单元用例**: V-1

## 验证用例 (Verification)

### V-1: 第一个用例

**场景**: S-1
**覆盖变更**: Change #2
**断言归属**: Change #2

### V-2: 第二个用例

**场景**: S-2
**覆盖变更**: Change #1
**断言归属**: Change #1
"""


def problems_of(text: str) -> list[str]:
    """跑一次反向边解析,返回硬失败列表(不抛)。"""
    try:
        parse_change_unit_cases(text, plan_path=PLAN_PATH)
    except TaskError as exc:
        return list(exc.problems)
    return []


class ReverseEdgeParsingTests(unittest.TestCase):
    """反向边的读取与 P9 / P10 校验。"""

    def test_consistent_plan_passes(self):
        mapping = parse_change_unit_cases(BASE_PLAN, plan_path=PLAN_PATH)
        self.assertEqual(mapping, {1: "V-1", 2: "V-2"})

    def test_bad_value_is_named(self):
        text = BASE_PLAN.replace("**对应单元用例**: V-2", "**对应单元用例**: V-x")
        problems = problems_of(text)
        self.assertTrue(
            any("V-x" in problem and "非法" in problem for problem in problems),
            problems,
        )
        self.assertTrue(
            any(problem.startswith(f"{PLAN_PATH}:") for problem in problems), problems
        )

    def test_row_outside_change_section_names_missing_change(self):
        text = BASE_PLAN.replace(
            "### Change #1: `a.md`",
            "**对应单元用例**: V-1\n\n### Change #1: `a.md`",
        )
        problems = problems_of(text)
        self.assertTrue(
            any(
                "指向了不存在的 Change" in problem and "不在任何" in problem
                for problem in problems
            ),
            problems,
        )

    def test_unknown_case_is_named(self):
        text = BASE_PLAN.replace("**对应单元用例**: V-2", "**对应单元用例**: V-9")
        problems = problems_of(text)
        self.assertTrue(
            any("V-9" in problem and "不存在的用例" in problem for problem in problems),
            problems,
        )

    def test_mismatch_with_forward_owner_is_named(self):
        text = BASE_PLAN.replace("**对应单元用例**: V-2", "**对应单元用例**: V-1")
        problems = problems_of(text)
        self.assertTrue(
            any("正向归属" in problem for problem in problems), problems
        )

    def test_orphan_ownership_is_named(self):
        text = BASE_PLAN.replace("\n**对应单元用例**: V-2", "")
        problems = problems_of(text)
        self.assertTrue(
            any("孤儿归属" in problem for problem in problems), problems
        )

    def test_same_change_owned_by_two_cases_is_named(self):
        text = BASE_PLAN.replace(
            "**覆盖变更**: Change #2\n**断言归属**: Change #2",
            "**覆盖变更**: Change #1 ~ Change #2\n**断言归属**: Change #1, Change #2",
        )
        problems = problems_of(text)
        self.assertTrue(
            any("被多个用例归属" in problem for problem in problems), problems
        )

    def test_numbering_mismatch_is_named(self):
        # 正向边与反向边一起对调 ⇒ P9① 仍然自洽,但 P10 的编号对齐被打破。
        problems = problems_of(SWAPPED_PLAN)
        self.assertTrue(
            any("P10 要求编号对齐" in problem for problem in problems), problems
        )

    def test_half_declared_change_is_named(self):
        text = BASE_PLAN.replace("\n**对应单元用例**: V-2", "")
        problems = problems_of(text)
        self.assertTrue(
            any(
                "Change #2 缺少" in problem and "「对应单元用例」声明" in problem
                for problem in problems
            ),
            problems,
        )

    def test_duplicate_reverse_rows_are_named(self):
        text = BASE_PLAN.replace(
            "**对应单元用例**: V-2\n\n## 验证用例",
            "**对应单元用例**: V-2\n**对应单元用例**: V-2\n\n## 验证用例",
        )
        problems = problems_of(text)
        self.assertTrue(
            any("有多条" in problem for problem in problems), problems
        )

    def test_opt_in_artifact_is_never_blocked(self):
        """0 条 `**对应单元用例**` ⇒ P9/P10 完全不生效(旧制品零阻断)。"""
        self.assertNotIn("**对应单元用例**", OPT_IN_PLAN)
        self.assertEqual(problems_of(OPT_IN_PLAN), [])
        self.assertEqual(parse_change_unit_cases(OPT_IN_PLAN, plan_path=PLAN_PATH), {})


class MountPointTests(unittest.TestCase):
    """挂载点:`parse_task_table`(三条 CLI 路径共用的解析入口)。"""

    def test_parse_task_table_accepts_consistent_plan(self):
        records = parse_task_table(BASE_PLAN, plan_path=PLAN_PATH)
        self.assertEqual([record.row_no for record in records], [1, 2])

    def test_parse_task_table_blocks_broken_reverse_edge(self):
        text = BASE_PLAN.replace("**对应单元用例**: V-2", "**对应单元用例**: V-x")
        with self.assertRaises(TaskError) as ctx:
            parse_task_table(text, plan_path=PLAN_PATH)
        problems = list(ctx.exception.problems)
        self.assertTrue(
            any("V-x" in problem and "非法" in problem for problem in problems),
            problems,
        )
        self.assertTrue(
            any(f"{PLAN_PATH}:" in problem for problem in problems), problems
        )

    def test_parse_task_table_accepts_opt_in_artifact(self):
        records = parse_task_table(OPT_IN_PLAN, plan_path=PLAN_PATH)
        self.assertEqual([record.row_no for record in records], [1, 2])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
