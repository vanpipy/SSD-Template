"""权威清单一致性门禁(`scripts/check-checklists.py`)的契约测试。

守的是**能红的那些判据**:判定方不可手改、判据项的「要求」列必须逐字等于判据 title、
判据项 id 必须落在本层判据集内、清单文件缺失 = 违规、判据集缺失 = 用法/环境错误(退 2 而不是 1)。

夹具是**自造**的:从 `schema/criteria.json` 现生成三份启用层的清单(PRD、Tech Design、
Test Case; Plan 已退役),所以本测试不依赖仓内真实清单文件的内容(仓内清单由同一次
判据同步改动维护,不该让单测跟着抖)。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GATE = REPO / "scripts" / "check-checklists.py"
CRITERIA = REPO / "schema" / "criteria.json"

# (层码, 文件名, criteria.json 的 layer 值) —— 与门禁实现同一份约定。
LAYERS = (
    ("PRD", "prd-checklist.md", "prd"),
    ("TD", "tech_design-checklist.md", "td"),
    ("TC", "test_case-checklist.md", "test-case"),
)


def _checklist_text(code: str, rows: list[tuple[str, str]]) -> str:
    """生成一份**必然合规**的清单文本(只放判据项行)。"""
    lines = [
        f"# 权威清单: {code} 层自检清单",
        "",
        f"> **层码**: {code}",
        "> **适用路径**: `x/**`",
        "> **判据集**: `schema/criteria.json`",
        "",
        "## 清单条目 (Checklist Items)",
        "",
        "| 项 id | 来源 | 要求 | 判定方 |",
        "|------|------|------|--------|",
    ]
    for item_id, title in rows:
        lines.append(f"| {item_id} | 判据项 | {title} | 机器 |")
    lines += [
        "",
        "## 变更记录 (Change Log)",
        "",
        "| 日期 | 变更 |",
        "|------|------|",
        "| 2026-11-29 | 测试夹具 |",
        "",
    ]
    return "\n".join(lines)


def _build_repo(root: Path) -> None:
    """把判据集 + 三份自造清单铺到临时仓根。"""
    schema = root / "schema"
    schema.mkdir(parents=True, exist_ok=True)
    data = json.loads(CRITERIA.read_text(encoding="utf-8"))
    (schema / "criteria.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    by_layer: dict[str, list[tuple[str, str]]] = {}
    for item in data["criteria"]:
        by_layer.setdefault(item["layer"], []).append((item["id"], item["title"]))
    for code, filename, layer in LAYERS:
        rows = by_layer.get(layer, [])
        for item_id, title in rows:
            # 竖线会破坏四格解析 —— 真源里出现竖线时夹具不自洽,这里当场炸掉。
            assert "|" not in title and "|" not in item_id, f"判据标题含竖线: {item_id}"
        (schema / filename).write_text(_checklist_text(code, rows), encoding="utf-8")


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(GATE), "--root", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class ChecklistGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _build_repo(self.root)
        self.addCleanup(self._tmp.cleanup)

    def _first_item_cells(self, filename: str) -> list[str]:
        for line in (self.root / "schema" / filename).read_text(encoding="utf-8").splitlines():
            if line.startswith("| ") and "判据项" in line:
                return [cell.strip() for cell in line.strip().strip("|").split("|")]
        raise AssertionError(f"{filename} 里没有判据项行")

    def _first_item_id(self, filename: str) -> str:
        return self._first_item_cells(filename)[0]

    def _rewrite_row(self, filename: str, item_id: str, new_cells: list[str]) -> None:
        """把某条判据项行改写掉(仍是四格)—— 变更有多少格由调用方决定。"""
        path = self.root / "schema" / filename
        patched = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"| {item_id} |"):
                line = "| " + " | ".join(new_cells) + " |"
            patched.append(line)
        path.write_text("\n".join(patched) + "\n", encoding="utf-8")

    def test_clean_fixture_passes(self) -> None:
        result = _run(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: 3 份清单, 0 项不合格", result.stdout)

    def test_retired_plan_checklist_is_not_validated(self) -> None:
        """Plan 已退役: schema/plan-checklist.md 即使残留且内容错乱, 也不纳入校验。"""
        (self.root / "schema" / "plan-checklist.md").write_text(
            "# 旧 Plan 清单\n\n| PLAN-NOT-A-REAL-ID | 判据项 | 已退役内容 | 人工 |\n",
            encoding="utf-8",
        )
        result = _run(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS: 3 份清单, 0 项不合格", result.stdout)
        self.assertNotIn("plan-checklist.md", result.stdout + result.stderr)
        self.assertNotIn("PLAN-NOT-A-REAL-ID", result.stdout + result.stderr)

    def test_missing_criteria_is_usage_error(self) -> None:
        """判据集缺失 = 环境错误 ⇒ 退 2(不是 1)。"""
        (self.root / "schema" / "criteria.json").unlink()
        result = _run(self.root)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("判据集不可用", result.stderr)

    def test_missing_checklist_is_violation(self) -> None:
        """清单文件缺失 = 违规 ⇒ 退 1,并指名是哪一份。"""
        (self.root / "schema" / "prd-checklist.md").unlink()
        result = _run(self.root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("schema/prd-checklist.md: 文件不存在", result.stdout)

    def test_criterion_id_must_live_in_its_layer(self) -> None:
        """判据项 id 不在本层判据集内 ⇒ 退 1,并指名那个 id。"""
        path = self.root / "schema" / "prd-checklist.md"
        item_id = self._first_item_id("prd-checklist.md")
        text = path.read_text(encoding="utf-8").replace(item_id, "PRD-NOT-A-REAL-ID", 1)
        path.write_text(text, encoding="utf-8")
        result = _run(self.root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("PRD-NOT-A-REAL-ID", result.stdout)
        self.assertIn("判据集内", result.stdout)

    def test_requirement_must_match_criterion_title(self) -> None:
        """「要求」列与判据 title 不逐字相等 ⇒ 退 1,并指名那个 id。"""
        cells = self._first_item_cells("prd-checklist.md")
        item_id = cells[0]
        cells[2] = "改写过的要求"
        self._rewrite_row("prd-checklist.md", item_id, cells)
        result = _run(self.root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(item_id, result.stdout)
        self.assertIn("不逐字相等", result.stdout)

    def test_judge_is_derived_from_source(self) -> None:
        """判定方不可手改:判据项 ⇒ 机器 ⇒ 改成人工要退 1,并指名那个 id。"""
        cells = self._first_item_cells("prd-checklist.md")
        item_id = cells[0]
        cells[3] = "人工"
        self._rewrite_row("prd-checklist.md", item_id, cells)
        result = _run(self.root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(item_id, result.stdout)
        self.assertIn("判定方由来源派生", result.stdout)

    def test_gate_id_shape_is_enforced(self) -> None:
        """人工/模板项的 id 必须是 `GATE-<层码>-<两位序号>`。"""
        path = self.root / "schema" / "prd-checklist.md"
        text = path.read_text(encoding="utf-8").replace(
            "## 清单条目 (Checklist Items)",
            "## 清单条目 (Checklist Items)\n\n"
            "| GATE-PRD-XX | 模板门禁项 | 人写的项 | 人工 |",
            1,
        )
        path.write_text(text, encoding="utf-8")
        result = _run(self.root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("GATE-PRD-XX", result.stdout)
        self.assertIn("两位序号", result.stdout)

    def test_stage_argument_is_rejected(self) -> None:
        """与阶段无关的门禁收到 --stage ⇒ 退 2 并说明原因。"""
        result = _run(self.root, "--stage")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("本门禁与阶段无关", result.stderr)
        self.assertIn("--stage", result.stderr)

    def test_gate_does_not_depend_on_scripts_lib(self) -> None:
        """门禁是独立实现:不得 import `scripts/lib/` 下的库。"""
        source = GATE.read_text(encoding="utf-8")
        for forbidden in ("scripts.lib", "from lib", "import lib", "sys.path"):
            self.assertNotIn(forbidden, source, f"门禁不得依赖库: {forbidden}")

    def test_repo_checklists_are_consistent(self) -> None:
        """真仓当前的三份启用层清单与判据集一致(与 `ssdctl gate` 同一条判据)。"""
        result = _run(REPO)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
