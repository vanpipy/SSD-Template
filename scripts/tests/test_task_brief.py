"""`scripts/lib/brief.py` 的契约测试(契约 §6.6 / §6.10,接口冻结 §2.1)。

每条用例都写明**判别点**(旧模型下为什么会红):

1. 7 项固定结构、顺序固定(契约 §6.6)—— 少一项、换顺序、换标题都红。
2. 确定性:同一 `(task_id, attempt)` ⇒ 逐字节相同(契约 §6.10 / B-14)—— 任何
   时间戳、绝对路径、随机值都红。
3. 严格变量:白名单外的变量 ⇒ `BriefError`,消息**指名该变量名**,且渲染函数
   **不返回任何文本**(B-14)—— 旧模型会照常渲染出半成品。
4. 判定方由**形态**派生:`V-n` ⇒ 无判定方(只派生覆盖映射);`criteria:` / `script:` ⇒ 机器
   (契约 §6.3.1 / §6.11.2 / B-17)—— 靠手写注释就红。
5. 续跑分支:`attempt >= 1` ⇒ 第 6 项只给续跑指引 + 状态摘要,第 4 项不含
   人工腿(接口冻结 §2.1)—— 续跑轮照抄首轮全量内容就红。
6. 写集与禁写路径逐字点名(契约 §6.6 第 3 项)。
7. `brief.py` 不 import `lib.tasks`(A 依赖 B,B 不依赖 A)—— 单测用鸭子类型。
"""

from __future__ import annotations

import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from _support import REPO_ROOT, SCRIPTS_DIR

from lib import brief
from lib.brief import (
    ALLOWED_VARIABLES,
    BriefError,
    SECTION_HEADINGS,
    brief_sha256,
    render_brief,
    render_template,
)

PLAN = "plan/2026-11-22-layer-checklist/layer-checklist.md"


def make_task(**overrides: object) -> SimpleNamespace:
    """鸭子类型的任务记录(**不 import `lib.tasks`**:B 不依赖 A)。"""
    base: dict[str, object] = {
        "task_id": "T-001",
        "plan_path": PLAN,
        "row_no": 1,
        "table_index": 22,
        "file_path": "schema/prd-checklist.md",
        "change_type": "新增",
        "kd_refs": ("KD-1",),
        "verify_entries": ("V-1", "V-5", "criteria:PRD-SECTIONS"),
        "covering_cases": ("V-1", "V-5"),
        "criteria_items": (),
        "group": (),
        "deps": (),
        "state": "Todo",
        "raw_state": "⬜ 待实现",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def sections(text: str) -> dict[str, str]:
    """把渲染结果拆成 `{小节标题: 该节正文}`。"""
    out: dict[str, str] = {}
    current = ""
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current:
                out[current] = "\n".join(buf).strip()
            current = line
            buf = []
        else:
            buf.append(line)
    if current:
        out[current] = "\n".join(buf).strip()
    return out


class BriefStructureTest(unittest.TestCase):
    """契约 §6.6 的 7 项结构。"""

    def test_brief_has_seven_sections_in_fixed_order(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        headings = [line for line in text.splitlines() if line.startswith("## ")]
        self.assertEqual(list(SECTION_HEADINGS), headings)
        self.assertEqual(7, len(headings))

    def test_write_set_and_forbidden_paths_are_named_verbatim(self) -> None:
        text = render_brief(
            make_task(),
            plan_path=PLAN,
            forbidden_paths=("plan/2026-11-22-layer-checklist/other.md",),
        )
        self.assertIn("schema/prd-checklist.md", text)
        self.assertIn("plan/2026-11-22-layer-checklist/other.md", text)
        # 契约 §6.6 第 3 项要求逐字点名这两块
        self.assertIn("<!-- prd-stats:begin -->", text)
        self.assertIn("<!-- prd-stats:end -->", text)
        self.assertIn("<!-- test-index:begin -->", text)
        self.assertIn("<!-- test-index:end -->", text)
        for blocked in ("`scripts/**`", "`.agents/**`", "`.github/**`", "`.swarm/**`"):
            self.assertIn(blocked, text)

    def test_section_four_carries_the_gate_command_and_expected_exit_code(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        section = sections(text)["## 4. 完成判据"]
        self.assertIn("bash scripts/ssdctl.sh gate", section)
        self.assertIn("期望退出码: 0", section)

    def test_section_five_states_the_write_authority(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        section = sections(text)["## 5. 写权声明"]
        self.assertIn("ssdctl task advance", section)
        self.assertIn("不 commit、不 push", section)

    def test_section_two_points_at_plan_and_upstream_refs(self) -> None:
        text = render_brief(
            make_task(), plan_path=PLAN, upstream_refs=("prd/2026-11-22/layer-checklist.md",)
        )
        section = sections(text)["## 2. 必读上下文"]
        self.assertIn(PLAN, section)
        self.assertIn("prd/2026-11-22/layer-checklist.md", section)


class BriefDeterminismTest(unittest.TestCase):
    """契约 §6.10 / B-14 的确定性。"""

    def test_two_renders_of_the_same_task_are_byte_identical(self) -> None:
        first = render_brief(make_task(), plan_path=PLAN)
        second = render_brief(make_task(), plan_path=PLAN)
        self.assertEqual(first, second)
        self.assertEqual(first.encode("utf-8"), second.encode("utf-8"))
        self.assertEqual(brief_sha256(first), brief_sha256(second))
        self.assertRegex(brief_sha256(first), r"^sha256:[0-9a-f]{64}$")

    def test_brief_has_no_timestamp_absolute_path_or_random_value(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        self.assertIsNone(re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", text))
        self.assertIsNone(re.search(r"[A-Za-z]:[\\/]", text))
        self.assertIsNone(re.search(r"(?<![\w.-])/(?:home|Users|tmp|var|mnt|opt|srv)/", text))
        self.assertIsNone(re.search(r"\b0x[0-9a-fA-F]+\b", text))
        self.assertNotIn(str(REPO_ROOT), text)

    def test_workspace_root_renders_as_dot_even_when_absolute(self) -> None:
        text = render_brief(make_task(), workspace_root="C:/abs/work/root", plan_path=PLAN)
        self.assertIn("工作区根: .", text)
        self.assertNotIn("C:/abs/work/root", text)

    def test_attempt_does_not_change_the_first_run_text(self) -> None:
        first = render_brief(make_task(), plan_path=PLAN)
        again = render_brief(make_task(), attempt=None, plan_path=PLAN)
        self.assertEqual(first, again)


class BriefStrictVariablesTest(unittest.TestCase):
    """契约 §6.10 的严格变量(B-14:不许半成品)。"""

    def test_unknown_variable_in_a_template_is_named_and_rejected(self) -> None:
        with self.assertRaises(BriefError) as ctx:
            render_template("{{ task_id }} / {{ mystery_var }}", {"task_id": "T-001"})
        self.assertIn("mystery_var", str(ctx.exception))
        self.assertTrue(any("mystery_var" in item for item in ctx.exception.problems))

    def test_render_brief_returns_nothing_when_a_variable_is_unknown(self) -> None:
        broken = brief.TEMPLATES["1"] + "\n{{ mystery_var }}\n"
        with patch.dict(brief.TEMPLATES, {"1": broken}):
            with self.assertRaises(BriefError) as ctx:
                render_brief(make_task(), plan_path=PLAN)
        self.assertIn("mystery_var", str(ctx.exception))

    def test_variable_outside_the_whitelist_is_rejected(self) -> None:
        with self.assertRaises(BriefError) as ctx:
            render_template("{{ task_id }}", {"task_id": "T-001", "sneaky": 1})
        self.assertIn("sneaky", str(ctx.exception))

    def test_whitelist_holds_the_fifteen_contract_variables(self) -> None:
        self.assertEqual(15, len(ALLOWED_VARIABLES))
        self.assertEqual(
            {
                "task_id",
                "file_path",
                "type",
                "kd_refs",
                "v_refs",
                "covering_cases",
                "criteria_items",
                "write_set",
                "forbidden_paths",
                "upstream_refs",
                "gate_cmd",
                "attempt",
                "workspace_root",
                "plan_path",
                "case_material",
            },
            set(ALLOWED_VARIABLES),
        )


class BriefJudgementSideTest(unittest.TestCase):
    """契约 §6.3.1 / §6.11.2:判定方由形态派生。"""

    def test_judgement_side_is_derived_from_the_entry_form(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        section = sections(text)["## 4. 完成判据"]
        self.assertIn("`V-1` — 判定方: 无", section)
        self.assertIn("`V-5` — 判定方: 无", section)
        self.assertIn("`criteria:PRD-SECTIONS` — 判定方: 机器", section)
        # 覆盖引用**没有**判定方:不得被写成「人工」或任何别的判定方(契约 §6.3.1 / B-17)。
        self.assertNotIn("判定方: 人工", section)
        self.assertNotIn("判定方: 机器(`V-1`", section)

    def test_script_entries_are_judged_by_machine_with_the_command(self) -> None:
        task = make_task(verify_entries=("script:unit-tests",), covering_cases=())
        text = render_brief(task, plan_path=PLAN)
        section = sections(text)["## 4. 完成判据"]
        self.assertIn("`script:unit-tests` — 判定方: 机器", section)
        self.assertIn("python -m unittest discover -s scripts/tests -t scripts/tests", section)

    def test_unknown_entry_form_is_rejected_and_named(self) -> None:
        task = make_task(verify_entries=("V-1x",), covering_cases=())
        with self.assertRaises(BriefError) as ctx:
            render_brief(task, plan_path=PLAN)
        self.assertIn("V-1x", str(ctx.exception))


class BriefBulletMarkerTest(unittest.TestCase):
    """渲染出来的 bullet 标记只有一层。

    判别点:判据项与覆盖引用项的行内文本若自带 `- ` 前缀,而占位符又独占一行,
    渲染器就会再加一层 bullet,输出两段连着的短横线(两层标记)。
    """

    def test_no_doubled_bullet_marker_in_any_section(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        offenders = [line for line in text.splitlines() if line.lstrip().startswith("- - ")]
        self.assertEqual([], offenders)

    def test_criteria_line_carries_exactly_one_bullet(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        section = sections(text)["## 4. 完成判据"]
        lines = [line for line in section.splitlines() if "判定方: 机器" in line]
        self.assertTrue(lines)
        for line in lines:
            self.assertTrue(line.startswith("- "), line)
            self.assertFalse(line.startswith("- - "), line)


class BriefResumeBranchTest(unittest.TestCase):
    """接口冻结 §2.1 的续跑分支:`attempt >= 1`。"""

    def test_resume_section_six_only_has_resume_guidance_and_status_summary(self) -> None:
        text = render_brief(make_task(), attempt=1, plan_path=PLAN)
        section = sections(text)["## 6. 续跑形态"]
        self.assertIn("续跑指引", section)
        self.assertIn("状态摘要", section)
        self.assertNotIn("首次运行", section)
        self.assertNotIn("全量派发内容", section)

    def test_resume_section_four_has_no_human_leg(self) -> None:
        text = render_brief(make_task(), attempt=1, plan_path=PLAN)
        section = sections(text)["## 4. 完成判据"]
        self.assertNotIn("人工腿", section)
        self.assertNotIn("人工腿来源", section)
        self.assertNotIn("人工判", section)
        # 最严解读:续跑的第 4 项里连「人工」二字都不出现
        self.assertNotIn("人工", section)
        # 机器腿仍在
        self.assertIn("### 4.1 机器腿(机器判)", section)
        self.assertIn("期望退出码: 0", section)

    def test_first_run_section_four_has_the_human_leg_source(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        section = sections(text)["## 4. 完成判据"]
        self.assertIn("人工腿来源", section)
        self.assertIn("散文要求", section)
        self.assertIn("用例断言", section)
        self.assertIn("## 复审 (Review)", section)

    def test_resume_keeps_the_same_seven_sections(self) -> None:
        text = render_brief(make_task(), attempt=2, plan_path=PLAN)
        headings = [line for line in text.splitlines() if line.startswith("## ")]
        self.assertEqual(list(SECTION_HEADINGS), headings)


class BriefDependencyDirectionTest(unittest.TestCase):
    """接口冻结 §6 修订 1:B lane 不依赖 A lane 的模块。"""

    def test_brief_module_does_not_import_tasks(self) -> None:
        source = (SCRIPTS_DIR / "lib" / "brief.py").read_text(encoding="utf-8")
        import_lines = re.findall(r"^\s*(?:from|import)\s+\S+.*$", source, flags=re.MULTILINE)
        self.assertTrue(import_lines)
        for line in import_lines:
            self.assertNotIn("tasks", line)


class BriefCaseMaterialTest(unittest.TestCase):
    """契约 REQ-1 / REQ-2 / REQ-3:复核素材逐字内联 + 覆盖/应签分组。

    判别点:旧模型 §4.2 一律写「判定方: 无」而 §4.3 又把同一条 V-n 列为人工腿
    素材(两处表述互相抵消)—— 两类措辞相同 ⇒ 红;把纯覆盖引用当成素材 ⇒ 红。
    """

    MATERIAL = {
        "id": "V-1",
        "change_no": 1,
        "scenario": "S-1",
        "given": "Given 原文:判据项 id 集合逐字相等",
        "when": "When 原文:执行变更 #1",
        "then": "Then 原文:权威清单文件的项数",
    }

    @staticmethod
    def _side(section: str, entry: str) -> str:
        """取该条目那一行的判定方文本(判定方措辞对比用)。"""
        for line in section.splitlines():
            if line.startswith(f"- `{entry}`"):
                return line
        raise AssertionError(f"§4.2 里没有条目 {entry}: {section}")

    def test_material_is_inlined_verbatim_with_id_and_change_no(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN, case_material=(self.MATERIAL,))
        section = sections(text)["## 4. 完成判据"]
        self.assertIn("`V-1`", section)
        self.assertIn("Change #1", section)
        for key in ("given", "when", "then"):
            self.assertIn(self.MATERIAL[key], section)

    def test_empty_material_renders_placeholder_without_error(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN)
        section = sections(text)["## 4. 完成判据"]
        body = section.split("### 4.3", 1)[1].split("\n## ", 1)[0]
        self.assertIn("(无)", body)

    def test_invalid_material_entry_is_named_and_rejected(self) -> None:
        with self.assertRaises(BriefError) as ctx:
            render_brief(make_task(), plan_path=PLAN, case_material=({"id": "", "given": "x"},))
        self.assertIn("复核素材条目 #0", str(ctx.exception))

    def test_material_entry_that_is_not_a_mapping_is_named(self) -> None:
        with self.assertRaises(BriefError) as ctx:
            render_brief(make_task(), plan_path=PLAN, case_material=("V-1",))
        self.assertIn("复核素材条目 #0", str(ctx.exception))
        self.assertIn("不是映射", str(ctx.exception))

    def test_signed_and_pure_cover_sides_use_different_wording(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN, case_material=(self.MATERIAL,))
        section = sections(text)["## 4. 完成判据"]
        signed = self._side(section, "V-1")
        cover = self._side(section, "V-5")
        self.assertIn("判定方: 人(复核素材,原文见 4.3)", signed)
        self.assertIn("判定方: 无(", cover)
        self.assertNotEqual(signed, cover)

    def test_material_case_outside_covering_cases_is_still_listed(self) -> None:
        task = make_task(verify_entries=("V-5", "criteria:PRD-SECTIONS"), covering_cases=("V-5",))
        text = render_brief(task, plan_path=PLAN, case_material=(dict(self.MATERIAL, id="V-9"),))
        section = sections(text)["## 4. 完成判据"]
        self.assertIn("`V-9` — 判定方: 人(", section)
        self.assertIn("`V-9`", section)

    def test_resume_branch_carries_no_review_material(self) -> None:
        text = render_brief(make_task(), plan_path=PLAN, attempt=1, case_material=(self.MATERIAL,))
        self.assertNotIn("判定方: 人(", text)
        self.assertNotIn("复核素材", text)

    def test_two_renders_with_material_are_byte_identical(self) -> None:
        first = render_brief(make_task(), plan_path=PLAN, case_material=(self.MATERIAL,))
        second = render_brief(make_task(), plan_path=PLAN, case_material=(dict(self.MATERIAL),))
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
