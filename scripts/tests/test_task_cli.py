"""`ssdctl task` 子命令的 CLI 面测试(Round 5 任务域;契约 §6.8 / §8 验收要点)。

覆盖:
- B-1  `task scan --json` 列全部任务,字段逐字等于冻结 §3.4 的形状;
- B-2  非法状态值被拒并列出合法状态集合;
- B-3  非法状态迁移被拒;
- B-7  `--to Done` 只改「状态」一个单元格,其余列逐字不变;
- B-12 两次 `dispatch-plan --json` 逐字节相同、`order` 从 1 连续、`--max-concurrency 1` 时长度恰 1;
- B-13 派发单 ⊆ 资格集;被上限挡下者仍 `dispatchable=true` 且 reason 指名「本轮并发上限 N」;
- B-14 brief 两次逐字节相同、含 7 项;注入未定义变量 ⇒ exit≠0 且指名变量名;
- B-15 派发单内联 `brief_sha256` == `task brief` 的;
- B-16 改写集外的文件 ⇒ `task verify` exit≠0 且指名该文件;撤销后 exit 0;
- B-19 三合取逐腿可证伪(机器腿红 / 人工腿未签 / 越界,三种拒绝理由各不相同);
- B-20 现网 12 个 Change 全是散文判据 ⇒ `--to Done` 必被拒且理由指向人工腿未签;
- B-22 拒绝理由里不得出现「V-1 未通过」(V-n 是层门禁语汇,不是任务判据);
- B-23 层门禁与任务门禁各自留证(任务门禁不触发层门禁)。
- B-21 「验证」列的 `V-n` 覆盖引用必须落在该用例的 `**覆盖变更**` 区间内;
      不自洽 ⇒ `task scan` / `task advance` 都 exit≠0 且指名任务、`V-n` 与区间;
- 冻结 §3.4 的任务对象形状 = 10 键(含 `covering_cases`);`group` 没有同提交组时是
      `null`(不是空串);写集冲突的理由指名**占用者 task_id**;
- attempt 序号按账本行递增:同一任务依次 `null`、`1`、`2`……(契约 §6.7 / 冻结 §2.2)。

只读面(B-1/B-2/B-3/B-12/B-13/B-14/B-15)跑在**真仓**上(不写任何文件);
写面(B-7/B-16/B-19/B-20/B-22)跑在临时仓上(靠 `make_repo` 造)。
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from _support import REPO_ROOT, make_repo, run_cli  # noqa: E402  (sys.path 由 _support 注入)

from lib import brief as brief_mod  # noqa: E402
from lib import commands  # noqa: E402

REAL_PLAN_REL = "plan/2026-11-22-layer-checklist/layer-checklist.md"
REAL_TASK_ID = "T-2026-11-22-layer-checklist-1"
REAL_TASK_COUNT = 12

SAMPLE_PLAN_REL = "plan/2026-11-22-sample/sample.md"
SAMPLE_TASK_ID = "T-2026-11-22-sample-1"

SAMPLE_PLAN_TEMPLATE = """# 样例 Plan

> **状态**: Ready
> **状态主体**: agent:plan-author
> **状态时间**: 2026-11-27T09:00:00+08:00
> **状态依据**: criteria:PLAN-SECTIONS
> **来源 PRD**: [../../prd/2026-11-22-sample/sample.md](../../prd/2026-11-22-sample/sample.md)

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | docs/alpha.md | 新增 | KD-1 | V-1 | Todo |
| 2 | scripts/lib/beta.py | 新增 | KD-1 | criteria:PLAN-SECTIONS, script:unit-tests | Todo |
| 3 | docs/gamma.md | 新增 | KD-1 | script:unit-tests | Todo |

## 变更清单 (Changes)

### Change #1: `docs/alpha.md`
**遵循决策**: KD-1
**变更描述**: 新增 alpha 文档。
**策略约束**: 只能改 alpha 自己的文件。
**验证**: V-1

### Change #2: `scripts/lib/beta.py`
**遵循决策**: KD-1
**变更描述**: 新增 beta 模块。
**策略约束**: 只能改 beta 自己的文件。
**验证**: criteria:PLAN-SECTIONS, script:unit-tests

### Change #3: `docs/gamma.md`
**遵循决策**: KD-1
**变更描述**: 新增 gamma 文档。
**策略约束**: 只能改 gamma 自己的文件。
**验证**: script:unit-tests

## 验证用例 (Verification)

### V-1: 样例用例覆盖变更 #1
**场景**: S-1
**Given**: 样例仓库
**When**: 执行变更 #1
**Then**: 产出 alpha 文档
- **覆盖变更**: Change #1

## 复审 (Review)

> **评审人**: __REVIEWER__
> **评审日期**: 2026-11-27
> **评审结论**: 通过
> **评审方式**: 人工介入
"""

SCAN_TASK_FIELDS = {
    "task_id",
    "row_no",
    "write_set",
    "group",
    "deps",
    "state",
    "raw_state",
    "covering_cases",
    "dispatchable",
    "reasons",
}

DISPATCH_ORDER_FIELDS = {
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
}


def sample_plan(reviewer: str = "human:alice") -> str:
    return SAMPLE_PLAN_TEMPLATE.replace("__REVIEWER__", reviewer)


_TASK_STATE_TOKEN = "⬜ 待实现"


def _reset_task_states(text: str) -> str:
    """把变更索引表的状态格归一为「待实现」(变更记录等其他表格不动)。

    活仓里的任务状态会随一次合法 advance 变化;任务状态是这些用例的**输入**,
    不是被测结论 ⇒ 依赖固定初态的用例必须先归一,否则一次合法 advance 就让 CI 红。
    """
    out = []
    in_index = False
    for raw in text.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        ending = raw[len(line):]
        if line.lstrip().startswith("|") and "| # |" in line and "文件路径" in line:
            in_index = True
        elif in_index and not line.lstrip().startswith("|"):
            in_index = False
        if in_index and line.lstrip().startswith("|"):
            cells = line.split("|")
            if len(cells) >= 4 and cells[1].strip().isdigit():
                cells[-2] = f" {_TASK_STATE_TOKEN} "
                line = "|".join(cells)
        out.append(line + ending)
    return "".join(out)


def real_plan(reset_task_states: bool = False) -> str:
    """真 Plan 正文;`reset_task_states=True` ⇒ 变更索引表的状态格归一为「待实现」。"""
    text = (REPO_ROOT / REAL_PLAN_REL).read_text(encoding="utf-8")
    return _reset_task_states(text) if reset_task_states else text


def inconsistent_plan() -> str:
    """样例 Plan 的变体:`V-1` 只覆盖 `Change #2` ⇒ 任务 1 的覆盖引用不自洽。"""
    return sample_plan().replace(
        "- **覆盖变更**: Change #1", "- **覆盖变更**: Change #2"
    )


GROUPED_PLAN_REL = "plan/2026-11-22-grouped/grouped.md"

GROUPED_PLAN_TEMPLATE = """# 样例 Plan(8 列)

> **状态**: Ready
> **状态主体**: agent:plan-author
> **状态时间**: 2026-11-27T09:00:00+08:00
> **状态依据**: criteria:PLAN-SECTIONS

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 | 状态 |
|---|---------|------|----------|------|----------|------|------|
| 1 | docs/alpha.md | 新增 | KD-1 | V-1 | g1 |  | Todo |

## 变更清单 (Changes)

### Change #1: `docs/alpha.md`
**遵循决策**: KD-1
**变更描述**: 新增 alpha 文档。
**策略约束**: 只能改 alpha 自己的文件。
**验证**: V-1

## 验证用例 (Verification)

### V-1: 样例用例覆盖变更 #1
**场景**: S-1
**Given**: 样例仓库
**When**: 执行变更 #1
**Then**: 产出 alpha 文档
- **覆盖变更**: Change #1
"""

CONFLICT_PLAN_REL = "plan/2026-11-22-conflict/conflict.md"

CONFLICT_PLAN_TEMPLATE = """# 样例 Plan(写集冲突)

> **状态**: Ready
> **状态主体**: agent:plan-author
> **状态时间**: 2026-11-27T09:00:00+08:00
> **状态依据**: criteria:PLAN-SECTIONS

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | docs/shared.md | 新增 | KD-1 | criteria:PLAN-SECTIONS | Doing |
| 2 | docs/shared.md | 修改 | KD-1 | criteria:PLAN-SECTIONS | Todo |

## 变更清单 (Changes)

### Change #1: `docs/shared.md`
**遵循决策**: KD-1
**变更描述**: 新增 shared 文档。
**策略约束**: 只能改 shared 自己的文件。
**验证**: criteria:PLAN-SECTIONS

### Change #2: `docs/shared.md`
**遵循决策**: KD-1
**变更描述**: 修改 shared 文档。
**策略约束**: 只能改 shared 自己的文件。
**验证**: criteria:PLAN-SECTIONS
"""


def green_machine_leg():
    """把机器腿的三处外部依赖(层门禁 / 单测 / 单条判据)换成绿的桩。"""
    return mock.patch.multiple(
        commands,
        _task_gate_exit_code=mock.Mock(return_value=(commands.EXIT_OK, "")),
        _task_run_unit_tests=mock.Mock(return_value=(commands.EXIT_OK, "")),
        _task_run_criterion=mock.Mock(return_value=(True, "")),
    )


class TaskCliTestCase(unittest.TestCase):
    """共用的临时仓与进程内调用助手。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def make_sample_repo(self, *, reviewer: str = "human:alice") -> Path:
        return make_repo(self.tmp, {SAMPLE_PLAN_REL: sample_plan(reviewer)})

    def make_real_repo(self) -> Path:
        """真 Plan 的临时副本;任务状态归一 ⇒ 用例不依赖活仓的当前任务状态。"""
        return make_repo(self.tmp, {REAL_PLAN_REL: real_plan(reset_task_states=True)})

    def call(self, func, repo: Path, **kwargs):
        """进程内调一个 `cmd_task_*`,返回 (退出码, stdout, stderr)。"""
        args = SimpleNamespace(**kwargs)
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                code = func(repo, args)
            except commands.UsageError as exc:
                code = commands.EXIT_USAGE
                print(f"✗ 用法错误: {exc}", file=stderr)
        return code, stdout.getvalue(), stderr.getvalue()

    def advance(self, repo: Path, task_id: str, **kwargs) -> tuple[int, str, str]:
        payload = {
            "plan": SAMPLE_PLAN_REL,
            "task_id": task_id,
            "to": "Todo",
            "actor": "agent:test",
            "evidence": None,
            "attempt": None,
            "session": None,
            "dry_run": False,
        }
        payload.update(kwargs)
        return self.call(commands.cmd_task_advance, repo, **payload)

    def verify(self, repo: Path, **kwargs) -> tuple[int, str, str]:
        payload = {"plan": SAMPLE_PLAN_REL, "json": False}
        payload.update(kwargs)
        return self.call(commands.cmd_task_verify, repo, **payload)

    def plan_text(self, repo: Path, rel: str = SAMPLE_PLAN_REL) -> str:
        return (repo / rel).read_text(encoding="utf-8")


class ScanJsonTests(TaskCliTestCase):
    """B-1:`task scan --json` 列全部任务。"""

    def test_scan_json_lists_every_task_with_the_frozen_fields(self):
        completed = run_cli(REPO_ROOT, "task", "scan", "--plan", REAL_PLAN_REL, "--json")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(set(payload), {"plan", "layer_state", "tasks"})
        self.assertEqual(payload["plan"], REAL_PLAN_REL)
        self.assertEqual(payload["layer_state"], "Ready")
        self.assertEqual(len(payload["tasks"]), REAL_TASK_COUNT)
        for row in payload["tasks"]:
            self.assertEqual(set(row), SCAN_TASK_FIELDS)
            self.assertTrue(row["task_id"].startswith("T-2026-11-22-layer-checklist-"))
            # 状态格会被合法的 `task advance` 改写 ⇒ 这里断言**取值域**,
            # 不断言活仓的当前值(精确值断言跑在临时样例仓上,见 SampleScanShapeTests)。
            self.assertIn(row["state"], {"Todo", "Doing", "Done", "Blocked", "Dropped"})
            self.assertTrue(row["raw_state"])
            self.assertTrue(row["write_set"])
            self.assertIsInstance(row["reasons"], list)
            self.assertIsInstance(row["dispatchable"], bool)
            self.assertIsInstance(row["covering_cases"], list)
        first = next(row for row in payload["tasks"] if row["task_id"] == REAL_TASK_ID)
        # 活仓任务 #1 的「验证」列 = `V-1 / V-12 / criteria:CHANGE-PLAN-001`
        # ⇒ V-1 是应签用例、V-12 只是覆盖引用,两者都必须出现在 covering_cases 里。
        self.assertTrue(
            {"V-1", "V-12"}.issubset(set(first["covering_cases"])), first["covering_cases"]
        )

    def test_scan_is_read_only(self):
        before = (REPO_ROOT / REAL_PLAN_REL).read_bytes()
        run_cli(REPO_ROOT, "task", "scan", "--plan", REAL_PLAN_REL, "--json")
        run_cli(REPO_ROOT, "task", "list", "--plan", REAL_PLAN_REL, "--json")
        self.assertEqual((REPO_ROOT / REAL_PLAN_REL).read_bytes(), before)

    def test_list_json_carries_the_same_rows(self):
        scan = json.loads(run_cli(REPO_ROOT, "task", "scan", "--plan", REAL_PLAN_REL, "--json").stdout)
        listed = json.loads(run_cli(REPO_ROOT, "task", "list", "--plan", REAL_PLAN_REL, "--json").stdout)
        self.assertEqual(scan, listed)


class AdvanceUsageTests(TaskCliTestCase):
    """B-2 / B-3:非法状态值与非法迁移被拒,且不写文件。"""

    def test_illegal_state_value_is_rejected_and_lists_the_legal_set(self):
        before = (REPO_ROOT / REAL_PLAN_REL).read_bytes()
        completed = run_cli(
            REPO_ROOT, "task", "advance", REAL_PLAN_REL, REAL_TASK_ID, "--to", "Bogus"
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("Todo", completed.stderr)
        self.assertIn("Doing", completed.stderr)
        self.assertIn("Done", completed.stderr)
        self.assertIn("Blocked", completed.stderr)
        self.assertIn("Dropped", completed.stderr)
        self.assertEqual((REPO_ROOT / REAL_PLAN_REL).read_bytes(), before)

    def test_illegal_transition_is_rejected(self):
        before = (REPO_ROOT / REAL_PLAN_REL).read_bytes()
        completed = run_cli(
            REPO_ROOT,
            "task",
            "advance",
            REAL_PLAN_REL,
            REAL_TASK_ID,
            "--to",
            "Done",
            "--evidence",
            "PR-1",
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual((REPO_ROOT / REAL_PLAN_REL).read_bytes(), before)

    def test_done_requires_evidence(self):
        before = (REPO_ROOT / REAL_PLAN_REL).read_bytes()
        completed = run_cli(
            REPO_ROOT, "task", "advance", REAL_PLAN_REL, REAL_TASK_ID, "--to", "Done"
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("--evidence", completed.stderr)
        self.assertEqual((REPO_ROOT / REAL_PLAN_REL).read_bytes(), before)

    def test_unknown_task_id_is_rejected_and_names_the_known_ids(self):
        completed = run_cli(
            REPO_ROOT, "task", "advance", REAL_PLAN_REL, "T-nope-1", "--to", "Doing"
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("T-nope-1", completed.stderr)
        self.assertIn(REAL_TASK_ID, completed.stderr)


class DispatchPlanTests(TaskCliTestCase):
    """B-12 / B-13 / B-15:派发单。"""

    def test_two_dispatch_plans_are_byte_identical(self):
        first = run_cli(REPO_ROOT, "task", "dispatch-plan", REAL_PLAN_REL, "--json")
        second = run_cli(REPO_ROOT, "task", "dispatch-plan", REAL_PLAN_REL, "--json")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)

    def test_order_is_contiguous_from_one(self):
        payload = json.loads(
            run_cli(REPO_ROOT, "task", "dispatch-plan", REAL_PLAN_REL, "--json").stdout
        )
        self.assertEqual(set(payload), {"plan", "layer_state", "order"})
        numbers = [row["order"] for row in payload["order"]]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        for row in payload["order"]:
            self.assertEqual(set(row), DISPATCH_ORDER_FIELDS)
            self.assertEqual(row["workspace_root"], ".")

    def test_max_concurrency_one_yields_exactly_one_task(self):
        payload = json.loads(
            run_cli(
                REPO_ROOT,
                "task",
                "dispatch-plan",
                REAL_PLAN_REL,
                "--max-concurrency",
                "1",
                "--json",
            ).stdout
        )
        self.assertEqual(len(payload["order"]), 1)
        self.assertEqual(payload["order"][0]["order"], 1)

    def test_dispatch_plan_is_a_subset_of_the_eligible_set(self):
        scan = json.loads(run_cli(REPO_ROOT, "task", "scan", "--plan", REAL_PLAN_REL, "--json").stdout)
        eligible = {row["task_id"] for row in scan["tasks"] if row["dispatchable"]}
        plan = json.loads(
            run_cli(REPO_ROOT, "task", "dispatch-plan", REAL_PLAN_REL, "--json").stdout
        )
        selected = {row["task_id"] for row in plan["order"]}
        self.assertTrue(selected)
        self.assertTrue(selected <= eligible, f"{selected - eligible} 不在资格集内")

    def test_capped_task_stays_dispatchable_and_names_the_cap(self):
        scan = json.loads(run_cli(REPO_ROOT, "task", "scan", "--plan", REAL_PLAN_REL, "--json").stdout)
        eligible = [row for row in scan["tasks"] if row["dispatchable"]]
        self.assertGreaterEqual(len(eligible), 2, "资格集不足 2 个任务,无法验证并发上限")
        capped = eligible[1]["task_id"]
        self.assertTrue(eligible[1]["dispatchable"])
        completed = run_cli(
            REPO_ROOT, "task", "dispatch-plan", REAL_PLAN_REL, "--max-concurrency", "1"
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("本轮并发上限 1", completed.stdout)
        self.assertIn(capped, completed.stdout)

    def test_inline_brief_sha256_matches_the_brief_command(self):
        plan = json.loads(
            run_cli(REPO_ROOT, "task", "dispatch-plan", REAL_PLAN_REL, "--json").stdout
        )
        self.assertTrue(plan["order"], "资格集为空,无法比对派发单")
        first = plan["order"][0]
        brief = json.loads(
            run_cli(REPO_ROOT, "task", "brief", REAL_PLAN_REL, first["task_id"], "--json").stdout
        )
        self.assertEqual(first["brief_sha256"], brief["brief_sha256"])
        self.assertEqual(first["brief"], brief["brief"])


class BriefTests(TaskCliTestCase):
    """B-14:brief 的确定性与严格变量。"""

    def test_brief_is_byte_identical_across_calls(self):
        first = run_cli(REPO_ROOT, "task", "brief", REAL_PLAN_REL, REAL_TASK_ID)
        second = run_cli(REPO_ROOT, "task", "brief", REAL_PLAN_REL, REAL_TASK_ID)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)

    def test_brief_carries_all_seven_sections(self):
        payload = json.loads(
            run_cli(REPO_ROOT, "task", "brief", REAL_PLAN_REL, REAL_TASK_ID, "--json").stdout
        )
        self.assertEqual(len(brief_mod.SECTION_HEADINGS), 7)
        for heading in brief_mod.SECTION_HEADINGS:
            self.assertIn(heading, payload["brief"])

    def test_template_engine_names_an_undefined_variable(self):
        with self.assertRaises(brief_mod.BriefError) as ctx:
            brief_mod.render_template("{{ nope }}", {"task_id": "T-1"})
        self.assertIn("nope", " ".join(ctx.exception.problems))

    def test_cli_fails_and_names_an_undefined_variable(self):
        repo = self.make_sample_repo()
        with mock.patch.object(
            brief_mod,
            "render_template",
            side_effect=brief_mod.BriefError(["模板引用了未提供的变量: nope"]),
        ):
            code, _out, err = self.call(
                commands.cmd_task_brief,
                repo,
                plan=SAMPLE_PLAN_REL,
                task_id=SAMPLE_TASK_ID,
                attempt=None,
                json=False,
            )
        self.assertNotEqual(code, 0)
        self.assertIn("nope", err)


class DoneConjunctionTests(TaskCliTestCase):
    """B-7 / B-19 / B-20 / B-22:`--to Done` 的三合取。"""

    def test_done_changes_only_the_state_cell(self):
        repo = self.make_sample_repo()
        with green_machine_leg():
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
            self.assertEqual(code, 0, err)
            before = self.plan_text(repo)
            code, _out, err = self.advance(
                repo, SAMPLE_TASK_ID, to="Done", evidence="PR-1"
            )
            self.assertEqual(code, 0, err)
        after = self.plan_text(repo)
        self.assertNotEqual(before, after)
        before_lines = before.splitlines()
        after_lines = after.splitlines()
        self.assertEqual(len(before_lines), len(after_lines))
        diff = [i for i, (a, b) in enumerate(zip(before_lines, after_lines)) if a != b]
        self.assertEqual(len(diff), 1, f"应只有 1 行变化,实际 {diff}")
        old_cells = [c.strip() for c in before_lines[diff[0]].strip().strip("|").split("|")]
        new_cells = [c.strip() for c in after_lines[diff[0]].strip().strip("|").split("|")]
        self.assertEqual(len(old_cells), len(new_cells))
        changed = [i for i, (a, b) in enumerate(zip(old_cells, new_cells)) if a != b]
        self.assertEqual(changed, [5], "应只有「状态」列变化")
        self.assertEqual(old_cells[5], "Doing")
        self.assertEqual(new_cells[5], "Done")

    def test_machine_leg_failure_is_named_and_nothing_is_written(self):
        repo = self.make_sample_repo()
        with green_machine_leg():
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
            self.assertEqual(code, 0, err)
        before = self.plan_text(repo)
        with mock.patch.object(
            commands, "_task_gate_exit_code", return_value=(commands.EXIT_FAIL, "门禁红")
        ):
            code, _out, err = self.advance(
                repo, SAMPLE_TASK_ID, to="Done", evidence="PR-1"
            )
        self.assertNotEqual(code, 0)
        self.assertIn("机器腿", err)
        self.assertNotIn("人工腿", err)
        self.assertNotIn("越界腿", err)
        self.assertEqual(self.plan_text(repo), before, "状态格不得被写")

    def test_scripts_write_set_without_unit_tests_is_refused(self):
        """B-18:写集命中 `scripts/**` 而判据项集缺 `script:unit-tests` ⇒ 拒绝并指名。"""
        text = sample_plan().replace(
            "| 2 | scripts/lib/beta.py | 新增 | KD-1 | criteria:PLAN-SECTIONS, script:unit-tests | Todo |",
            "| 2 | scripts/lib/beta.py | 新增 | KD-1 | criteria:PLAN-SECTIONS | Todo |",
        )
        repo = make_repo(self.tmp, {SAMPLE_PLAN_REL: text})
        task_id = "T-2026-11-22-sample-2"
        with green_machine_leg():
            code, _out, err = self.advance(repo, task_id, to="Doing")
            self.assertEqual(code, 0, err)
            before = self.plan_text(repo)
            code, _out, err = self.advance(repo, task_id, to="Done", evidence="PR-1")
        self.assertNotEqual(code, 0)
        self.assertIn("script:unit-tests", err)
        self.assertIn("机器腿", err)
        self.assertEqual(self.plan_text(repo), before, "状态格不得被写")

    def test_human_leg_failure_is_named_and_nothing_is_written(self):
        repo = self.make_sample_repo(reviewer="agent:plan-author")
        with green_machine_leg():
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
            self.assertEqual(code, 0, err)
        before = self.plan_text(repo)
        with green_machine_leg():
            code, _out, err = self.advance(
                repo, SAMPLE_TASK_ID, to="Done", evidence="PR-1"
            )
        self.assertNotEqual(code, 0)
        self.assertIn("人工腿", err)
        self.assertNotIn("机器腿", err)
        self.assertNotIn("越界腿", err)
        self.assertEqual(self.plan_text(repo), before, "状态格不得被写")

    def test_bounds_leg_failure_is_named_and_nothing_is_written(self):
        repo = self.make_sample_repo()
        with green_machine_leg():
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
            self.assertEqual(code, 0, err)
        before = self.plan_text(repo)
        with green_machine_leg(), mock.patch.object(
            commands, "_task_dirty_files", return_value=("scripts/lib/rogue.py",)
        ):
            code, _out, err = self.advance(
                repo, SAMPLE_TASK_ID, to="Done", evidence="PR-1"
            )
        self.assertNotEqual(code, 0)
        self.assertIn("越界腿", err)
        self.assertNotIn("机器腿", err)
        self.assertNotIn("人工腿", err)
        self.assertEqual(self.plan_text(repo), before, "状态格不得被写")

    def test_real_plan_tasks_cannot_reach_done_without_a_human_signature(self):
        repo = self.make_real_repo()
        with green_machine_leg():
            code, _out, err = self.advance(
                repo, REAL_TASK_ID, to="Doing", plan=REAL_PLAN_REL
            )
            self.assertEqual(code, 0, err)
            code, _out, err = self.advance(
                repo, REAL_TASK_ID, to="Done", evidence="PR-1", plan=REAL_PLAN_REL
            )
        self.assertNotEqual(code, 0)
        self.assertIn("人工腿", err)
        self.assertNotIn("机器腿", err)
        self.assertNotIn("越界腿", err)

    def test_rejection_reason_never_blames_a_layer_verification_case(self):
        repo = self.make_real_repo()
        with green_machine_leg():
            code, _out, err = self.advance(
                repo, REAL_TASK_ID, to="Doing", plan=REAL_PLAN_REL
            )
            self.assertEqual(code, 0, err)
            code, _out, err = self.advance(
                repo, REAL_TASK_ID, to="Done", evidence="PR-1", plan=REAL_PLAN_REL
            )
        self.assertNotEqual(code, 0)
        # 人工腿第②项(契约 §6.15)会指名「哪个用例的断言**未签署**」——
        # 那是**人工签名缺失**,不是「用例未通过」;本用例守的是后者。
        self.assertIsNone(re.search(r"V-\d+\s*未通过", err), err)
        # 拒绝理由里出现的用例 id 只允许以「未签署」形态被指名,不得被当成失格用例。
        for mentioned in sorted(set(re.findall(r"V-\d+", err))):
            self.assertIn(
                f"的单元用例断言未签署 {mentioned}",
                err,
                f"用例 {mentioned} 只允许以「未签署」形态被指名",
            )


class VerifyBoundsTests(TaskCliTestCase):
    """B-16 / B-23:越界检出与门禁留证。"""

    def test_verify_names_the_out_of_bounds_file_and_passes_after_revert(self):
        repo = self.make_sample_repo()
        with green_machine_leg():
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
            self.assertEqual(code, 0, err)
        with mock.patch.object(
            commands,
            "_task_dirty_files_with_warnings",
            return_value=(("scripts/lib/rogue.py",), ()),
        ):
            code, _out, err = self.verify(repo)
        self.assertNotEqual(code, 0)
        self.assertIn("scripts/lib/rogue.py", err)
        with mock.patch.object(
            commands, "_task_dirty_files_with_warnings", return_value=((), ())
        ):
            code, _out, err = self.verify(repo)
        self.assertEqual(code, 0, err)

    def test_task_gate_does_not_trigger_the_layer_gate(self):
        repo = self.make_sample_repo()
        with mock.patch.object(
            commands,
            "_task_gate_exit_code",
            side_effect=AssertionError("任务门禁不应触发层门禁"),
        ):
            code, _out, err = self.verify(repo)
        self.assertEqual(code, 0, err)

    def test_task_gate_payload_is_not_the_layer_gate_payload(self):
        completed = run_cli(REPO_ROOT, "task", "verify", "--plan", REAL_PLAN_REL, "--json")
        payload = json.loads(completed.stdout)
        for key in ("plan", "baseline", "changed", "allowed_write_sets", "out_of_bounds"):
            self.assertIn(key, payload)
        for key in ("gates", "criteria", "artifacts"):
            self.assertNotIn(key, payload)


class CoveringConsistencyTests(TaskCliTestCase):
    """B-21:「验证」列的 `V-n` 覆盖引用必须落在该用例的 `**覆盖变更**` 区间内。

    判别点:旧模型里 CLI 从不做这项交叉核对 ⇒ 不自洽的 Plan 照样 scan 成功。
    """

    def test_scan_and_advance_reject_an_inconsistent_covering_reference(self):
        repo = make_repo(self.tmp, {SAMPLE_PLAN_REL: inconsistent_plan()})
        code, _out, err = self.call(
            commands.cmd_task_scan, repo, plan=SAMPLE_PLAN_REL, json=True
        )
        self.assertNotEqual(code, 0)
        self.assertIn(SAMPLE_TASK_ID, err)
        self.assertIn("V-1", err)
        self.assertIn("覆盖区间", err)
        self.assertIn("[2]", err)
        code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
        self.assertNotEqual(code, 0)
        self.assertIn(SAMPLE_TASK_ID, err)
        self.assertIn("V-1", err)
        self.assertIn("[2]", err)


class SampleScanShapeTests(TaskCliTestCase):
    """冻结 §3.4 的 10 键形状 + `group` 的 null/字符串 + scan 的字节确定性。

    跑在**临时样例仓**上 ⇒ 精确断言不受活仓状态影响。
    """

    def test_sample_scan_lists_the_frozen_ten_fields(self):
        repo = self.make_sample_repo()
        code, out, err = self.call(
            commands.cmd_task_scan, repo, plan=SAMPLE_PLAN_REL, json=True
        )
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(len(payload["tasks"]), 3)
        for row in payload["tasks"]:
            self.assertEqual(set(row), SCAN_TASK_FIELDS)
            self.assertEqual(row["state"], "Todo")
            self.assertEqual(row["raw_state"], "Todo")
            self.assertIsNone(row["group"], "6 列制品没有同提交组 ⇒ group 必须是 null")
            self.assertIsInstance(row["covering_cases"], list)
        first = payload["tasks"][0]
        self.assertEqual(first["covering_cases"], ["V-1"])

    def test_two_scans_are_byte_identical(self):
        repo = self.make_sample_repo()
        first = self.call(commands.cmd_task_scan, repo, plan=SAMPLE_PLAN_REL, json=True)[1]
        second = self.call(commands.cmd_task_scan, repo, plan=SAMPLE_PLAN_REL, json=True)[1]
        self.assertEqual(first, second)

    def test_group_is_a_string_when_the_plan_has_the_group_column(self):
        repo = make_repo(self.tmp, {GROUPED_PLAN_REL: GROUPED_PLAN_TEMPLATE})
        code, out, err = self.call(
            commands.cmd_task_scan, repo, plan=GROUPED_PLAN_REL, json=True
        )
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["tasks"][0]["group"], "g1")
        self.assertEqual(payload["tasks"][0]["covering_cases"], ["V-1"])


class WriteSetConflictTests(TaskCliTestCase):
    """写集冲突的理由必须指名**占用者 task_id**(不是路径)。"""

    def test_conflict_reason_names_the_occupier_task_id(self):
        repo = make_repo(self.tmp, {CONFLICT_PLAN_REL: CONFLICT_PLAN_TEMPLATE})
        code, out, err = self.call(
            commands.cmd_task_scan, repo, plan=CONFLICT_PLAN_REL, json=True
        )
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        occupier, blocked = payload["tasks"][0], payload["tasks"][1]
        self.assertEqual(occupier["state"], "Doing")
        self.assertEqual(blocked["state"], "Todo")
        codes = [item["code"] for item in blocked["reasons"]]
        self.assertIn("write_set_conflict", codes)
        reasons = " ".join(item["text"] for item in blocked["reasons"])
        self.assertIn(occupier["task_id"], reasons)
        self.assertIn("docs/shared.md", reasons)


class BriefJudgementSideTests(TaskCliTestCase):
    """覆盖引用(`V-n`)**没有判定方**;只有判据项 / 脚本项才是机器判定方。"""

    def test_covering_reference_has_no_judgement_side(self):
        repo = self.make_sample_repo()
        code, out, err = self.call(
            commands.cmd_task_brief,
            repo,
            plan=SAMPLE_PLAN_REL,
            task_id=SAMPLE_TASK_ID,
            attempt=None,
            json=True,
        )
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertIn("`V-1` — 判定方: 无", payload["brief"])
        self.assertNotIn("判定方: 人工", payload["brief"])


class AttemptNumberingTests(TaskCliTestCase):
    """attempt 序号按账本行递增:同一任务依次 `null`、`1`、`2`……"""

    def test_attempt_numbers_increase_per_ledger_row(self):
        repo = self.make_sample_repo()
        for target in ("Doing", "Blocked", "Todo", "Doing"):
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to=target)
            self.assertEqual(code, 0, err)
        ledger = repo / ".swarm" / "runtime" / "tasks" / "attempts.jsonl"
        self.assertTrue(ledger.is_file(), ledger)
        rows = [
            json.loads(line)
            for line in ledger.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual([row["task_id"] for row in rows], [SAMPLE_TASK_ID] * 3)
        self.assertEqual([row["attempt"] for row in rows], [None, 1, 2])


class BriefReviewMaterialCliTests(TaskCliTestCase):
    """REQ-1 / REQ-2 / REQ-3 / REQ-6:复核素材内联 + 覆盖/应签分组(端到端)。

    判别点:活仓任务 #1 的验证列 = `V-1 / V-12 / criteria:CHANGE-PLAN-001`,
    其中 **V-1 是应签**(断言归属 Change #1)、**V-12 是纯覆盖**(归属 Change #12,
    只是 `**覆盖变更**` 区间触及 Change #1)
    —— 把覆盖引用当素材 ⇒ V-12 的原文漏进素材区 ⇒ 红。
    """

    def test_real_plan_brief_inlines_the_signed_case_only(self):
        payload = json.loads(
            run_cli(REPO_ROOT, "task", "brief", REAL_PLAN_REL, REAL_TASK_ID, "--json").stdout
        )
        text = payload["brief"]
        # 应签用例 V-1 的 Then 原文逐字内联(复核者不跳转 Plan 也能看到断言原文)
        self.assertIn("判据项 id 集合逐字相等", text)
        # 纯覆盖引用 V-12 的 Then 原文**不得**出现在素材区
        self.assertNotIn("权威清单文件的项数", text)
        # 两类判定方措辞不同
        self.assertIn("`V-1` — 判定方: 人(复核素材,原文见 4.3)", text)
        self.assertIn("`V-12` — 判定方: 无(", text)

    def test_real_plan_brief_marks_the_signed_case_with_its_change_no(self):
        payload = json.loads(
            run_cli(REPO_ROOT, "task", "brief", REAL_PLAN_REL, REAL_TASK_ID, "--json").stdout
        )
        text = payload["brief"]
        self.assertIn("`V-1` — 复核素材(本 Change #1 的应签单元用例)", text)

    def test_sample_plan_without_ownership_renders_no_material(self):
        repo = self.make_sample_repo()
        code, out, err = self.call(
            commands.cmd_task_brief,
            repo,
            plan=SAMPLE_PLAN_REL,
            task_id=SAMPLE_TASK_ID,
            attempt=None,
            json=True,
        )
        self.assertEqual(code, 0, err)
        text = json.loads(out)["brief"]
        body = text.split("### 4.3", 1)[1].split("\n## ", 1)[0]
        self.assertIn("(无)", body)
        self.assertNotIn("判定方: 人(", text)
        self.assertIn("`V-1` — 判定方: 无(", text)


def _ledger_rows(repo: Path) -> list[dict]:
    """读 attempt 账本的所有行(JSONL);账本不存在 ⇒ 空列表。"""
    path = Path(repo) / commands.ledger_mod.LEDGER_REL_PATH
    if not path.is_file():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _task_state(repo: Path, task_id: str) -> str:
    """读任务的当前状态(走只读的 `task scan --json`)。"""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = commands.cmd_task_scan(
            repo, SimpleNamespace(plan=SAMPLE_PLAN_REL, json=True)
        )
    if code != 0:
        return ""
    for row in json.loads(buffer.getvalue())["tasks"]:
        if row["task_id"] == task_id:
            return row["state"]
    return ""


class TaskAdvanceWriteSafetyTests(TaskCliTestCase):
    """S1/S4(任务侧):写盘前重读比对 + 账本先写 + 原子落盘(契约 §6.12)。

    判别点:旧实现「先写状态格、后写账本、整文件覆盖」——
    ① 校验期间被并发改动的 Plan 被静默覆盖(没有快照 ⇒ 不可检出);
    ② 账本写失败时状态格已写 ⇒ 终态卡死(`Done` 不可再迁移,只能手改 Plan);
    ③ 写盘不是原子替换 ⇒ 进程在中途被杀会留半截文件。
    """

    def test_atomic_write_replaces_the_file_and_leaves_no_temporary_behind(self):
        """原子替换:内容换成新的,且不留 `.tmp-` 临时文件。"""
        target = Path(self.tmp) / "atomic.txt"
        target.write_bytes(b"old")
        commands._atomic_write_bytes(target, b"new")
        self.assertEqual(target.read_bytes(), b"new")
        leftovers = [item.name for item in Path(self.tmp).iterdir() if ".tmp-" in item.name]
        self.assertEqual(leftovers, [])

    def test_concurrent_edit_during_validation_refuses_the_write(self):
        """校验期间改了 Plan ⇒ 拒绝写入(退出码非 0、账本零行、状态格未推进)。"""
        repo = self.make_sample_repo()
        plan_path = Path(repo) / SAMPLE_PLAN_REL
        original = self.plan_text(repo, SAMPLE_PLAN_REL)

        def mutate(*_args, **_kwargs):
            plan_path.write_text(original + "\n<!-- 并发改动 -->\n", encoding="utf-8")
            return []

        with mock.patch.object(commands, "_task_claim_problems", side_effect=mutate):
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")

        self.assertNotEqual(code, 0)
        self.assertIn("快照漂移", err)
        self.assertIn(SAMPLE_PLAN_REL, err)
        self.assertIn("账本未写", err)
        self.assertEqual(_ledger_rows(repo), [], "拒绝写入时账本必须零行")
        self.assertIn("<!-- 并发改动 -->", self.plan_text(repo, SAMPLE_PLAN_REL))
        self.assertEqual(_task_state(repo, SAMPLE_TASK_ID), "Todo")

    def test_state_cell_write_failure_keeps_the_ledger_row_and_names_the_retry(self):
        """状态格写失败 ⇒ 账本已在(缺行不可补写),且消息指名「重跑续上」。"""
        repo = self.make_sample_repo()
        with green_machine_leg(), mock.patch.object(
            commands, "_atomic_write_bytes", side_effect=OSError("disk full")
        ):
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")

        self.assertNotEqual(code, 0)
        self.assertIn("attempt 已入账本", err)
        self.assertIn("状态格未写", err)
        rows = _ledger_rows(repo)
        self.assertEqual(len(rows), 1, "账本先写 ⇒ 状态格写失败时账本也应有 1 行")
        self.assertEqual(_task_state(repo, SAMPLE_TASK_ID), "Todo")

    def test_ledger_failure_leaves_the_state_cell_untouched(self):
        """账本写失败 ⇒ 状态格**不写**(半写防护):缺行不可补,缺格可续。"""
        repo = self.make_sample_repo()
        with green_machine_leg(), mock.patch.object(
            commands.ledger_mod,
            "append_attempt",
            side_effect=commands.ledger_mod.LedgerError("boom"),
        ):
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")

        self.assertNotEqual(code, 0)
        self.assertIn("状态格未写", err)
        self.assertEqual(_ledger_rows(repo), [])
        self.assertEqual(_task_state(repo, SAMPLE_TASK_ID), "Todo")


class TaskStallReconcileTests(TaskCliTestCase):
    """S2:停滞检测 + `task reconcile` 回收(契约 §6.8 的回收面)。

    判别点:旧实现没有停滞检测(停在 `Doing` 的任务永远占槽、无人回收),
    也没有回收面(状态格唯一写者之外没有第二条回收路径)。
    """

    OLD_STAMP = "2020-01-01T00:00:00+00:00"

    def make_stalled_repo(self) -> Path:
        """造一个「停在 `Doing` 且账本静默很久」的仓。"""
        repo = self.make_sample_repo()
        with green_machine_leg():
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
            self.assertEqual(code, 0, err)
        path = Path(repo) / commands.ledger_mod.LEDGER_REL_PATH
        rows = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        rows[-1]["started_at"] = self.OLD_STAMP
        rows[-1]["ended_at"] = ""
        path.write_text(
            "".join(
                json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows
            ),
            encoding="utf-8",
        )
        return repo

    def reconcile(self, repo: Path, **kwargs) -> tuple[int, str, str]:
        payload = {
            "plan": SAMPLE_PLAN_REL,
            "timeout": 60,
            "reclaim": False,
            "actor": None,
            "session": None,
            "dry_run": False,
            "json": True,
        }
        payload.update(kwargs)
        return self.call(commands.cmd_task_reconcile, repo, **payload)

    def task_state(self, repo: Path, task_id: str = SAMPLE_TASK_ID) -> str:
        return _task_state(repo, task_id)

    def test_stalled_task_is_detected_and_named(self):
        repo = self.make_stalled_repo()
        code, out, err = self.reconcile(repo)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(len(payload["stalled"]), 1)
        item = payload["stalled"][0]
        self.assertEqual(item["task_id"], SAMPLE_TASK_ID)
        self.assertEqual(item["ledger_status"], "claimed")
        self.assertEqual(item["last_activity"], self.OLD_STAMP)
        self.assertGreater(item["idle_seconds"], 60)
        self.assertIn("docs/alpha.md", item["write_set"])
        self.assertTrue(item["evidence"].startswith("stalled:"))

    def test_listing_mode_writes_nothing(self):
        repo = self.make_stalled_repo()
        before = self.plan_text(repo, SAMPLE_PLAN_REL)
        code, out, err = self.reconcile(repo)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["reclaimed"], [])
        self.assertEqual(self.plan_text(repo, SAMPLE_PLAN_REL), before)
        self.assertEqual(self.task_state(repo), "Doing")

    def test_fresh_claim_is_not_reported_as_stalled(self):
        repo = self.make_sample_repo()
        with green_machine_leg():
            code, _out, err = self.advance(repo, SAMPLE_TASK_ID, to="Doing")
            self.assertEqual(code, 0, err)
        code, out, err = self.reconcile(repo, timeout=3600)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["stalled"], [])

    def test_verify_payload_keys_are_unchanged_and_carry_the_stall_warning(self):
        repo = self.make_stalled_repo()
        code, out, err = self.verify(repo, json=True)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(
            set(payload),
            {
                "plan",
                "baseline",
                "changed",
                "allowed_write_sets",
                "out_of_bounds",
                "ok",
                "warnings",
            },
        )
        self.assertTrue(any(SAMPLE_TASK_ID in item for item in payload["warnings"]))

    def test_reclaim_moves_the_task_to_blocked_and_carries_the_baseline(self):
        repo = self.make_stalled_repo()
        before = _ledger_rows(repo)
        code, out, err = self.reconcile(repo, reclaim=True)
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["reclaimed"], [SAMPLE_TASK_ID])
        self.assertEqual(self.task_state(repo), "Blocked")
        rows = _ledger_rows(repo)
        self.assertEqual(len(rows), len(before) + 1)
        last = rows[-1]
        self.assertIn("stalled:", last["error"])
        self.assertEqual(last["status"], "failed")
        self.assertEqual(last["baseline_paths"], before[-1]["baseline_paths"])
        self.assertEqual(last["baseline_files"], before[-1]["baseline_files"])

    def test_reclaim_does_not_swallow_an_out_of_bounds_dirty_file(self):
        """判别点(决策 D5):回收若重采当前脏文件集,回收期间新增的越界改动会被
        悄悄豁免进基线 ⇒ 越界腿对它永久失明。沿用原基线 ⇒ 越界判定不变。"""
        repo = self.make_stalled_repo()
        with mock.patch.object(
            commands,
            "_task_dirty_files_with_warnings",
            return_value=(("scripts/lib/rogue.py",), ()),
        ):
            code, _out, err = self.reconcile(repo, reclaim=True)
            self.assertEqual(code, 0, err)
            code, out, err = self.verify(repo, json=True)
        self.assertNotEqual(code, 0)
        self.assertIn("scripts/lib/rogue.py", out + err)

    def test_reclaim_goes_through_task_advance(self):
        """回收必须走 `task advance` 同一条写路径(状态格唯一写者不变)。"""
        repo = self.make_stalled_repo()
        seen: list[tuple] = []
        real = commands.cmd_task_advance

        def spy(root, args, **kwargs):
            seen.append(
                (args.task_id, args.to, args.evidence, kwargs.get("baseline_source"))
            )
            return real(root, args, **kwargs)

        with mock.patch.object(commands, "cmd_task_advance", side_effect=spy):
            code, _out, err = self.reconcile(repo, reclaim=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(seen), 1)
        task_id, target, evidence, source = seen[0]
        self.assertEqual(task_id, SAMPLE_TASK_ID)
        self.assertEqual(target, "Blocked")
        self.assertTrue(evidence.startswith("stalled:"))
        self.assertIsNotNone(source)

    def test_invalid_timeout_is_a_usage_error(self):
        repo = self.make_sample_repo()
        code, _out, err = self.reconcile(repo, timeout=-5)
        self.assertEqual(code, commands.EXIT_USAGE)
        self.assertIn("非法停滞阈值", err)
        with mock.patch.dict(os.environ, {commands.TASK_STALL_TIMEOUT_ENV: "abc"}):
            code, _out, err = self.reconcile(repo, timeout=None)
        self.assertEqual(code, commands.EXIT_USAGE)
        self.assertIn("非法停滞阈值", err)


if __name__ == "__main__":  # pragma: no cover - 手工跑
    unittest.main()
