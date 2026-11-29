"""per-Change 判据 id 空间的单元测试(任务域 · 变更单 C-16 / C-17)。

覆盖四组:

1. **加载与错误语义** —— 判据文件缺失 ⇒ 空元组(不抛异常);判据文件存在但非法
   (JSON 语法错 / 顶层形状错 / kind 不在封闭词表 / 缺 ``artifact`` /
   缺 ``target_file`` / ``target_file`` 在仓内不存在)⇒ 抛 ``CriteriaError``,
   且错误消息**指名**是哪个 ``target_file`` 不存在。
2. **注册表一致性** —— 17 条判据(第一份 Plan 制品 12 条 + 第二份 5 条):
   id 唯一且形态为 ``CHANGE-PLAN-<三位序号>``;``artifact`` 指向各自归属的
   Plan 制品;``target_file`` 在仓内真实存在;``source`` 指向该 Change 在
   变更索引表里的行;按 ``artifact`` 过滤
   (``resolve_change_criterion`` / ``change_criterion_ids``)。
3. **隔离性(两份制品并存时互不串味)** —— 两份 id 空间互斥且各自非空;
   跨制品 ``resolve_change_criterion`` 一律未命中;第一份制品的 12 条
   逐字不变(冻结快照比对)。
4. **regex 语义** —— 每条判据的 regex 一律**走 ``scripts/lib/criteria.py``
   的求值路径**(``Document.from_paths`` + ``evaluate``),本文件不自己写匹配
   逻辑。合成夹具做红灯证明:同一批判据在「应交付形态」上通过、在「缺该形态」
   的内容上失败。

**判据描述的是应交付状态**:某个 Change 还没实施, 它对应的判据现在就该红 ——
这是对的。所以第 4 组把「regex 正确性」(与仓库现状无关)和「仓库现状」
(下界断言)分开:现状只允许**变绿**, 不允许悄悄变红。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from _support import *  # noqa: F401,F403  (把 scripts/ 放进 sys.path)

from lib.change_criteria import (
    CHANGE_CRITERIA_REL,
    ChangeCriterion,
    change_criterion_ids,
    change_criteria_path,
    evaluate_change_criterion,
    load_change_criteria,
    resolve_change_criterion,
)
from lib.criteria import CriteriaError, CriteriaResult, Document, evaluate

REPO_ROOT = Path(__file__).resolve().parents[2]

#: 第一份 Plan 制品(既有链)。
PLAN_REL = "plan/2026-11-22-layer-checklist/layer-checklist.md"
#: 第二份 Plan 制品(本轮新建链)。
PLAN_REL_2 = "plan/2026-11-28-per-change-scope/per-change-scope.md"

#: Change #n 在 Plan 制品变更索引表里的行号(第一份: 行 22..33 ⇒ 21 + n)。
CHANGE_INDEX_LINES = {f"CHANGE-PLAN-{n:03d}": 21 + n for n in range(1, 13)}
#: 第二份的 Change #n 在其变更索引表里的行号(行 21..25 ⇒ 20 + (n - 12))。
#: 行号随制品状态块长度变化(advance 把状态块从 1 行写成 4 行 ⇒ 下移 3 行),
#: 故此处按实测行号对齐, 与 schema/change-criteria.json 的 source 字段保持一致。
CHANGE_INDEX_LINES_2 = {f"CHANGE-PLAN-{n:03d}": 20 + (n - 12) for n in range(13, 18)}

#: 第一份制品的 12 条判据的**冻结快照**(逐字):id → (target_file, source 行号, regex)。
#: 第一份链在本轮之后必须一字不变 —— 任何改动都要先改这份快照, 才算有意为之。
FROZEN_FIRST_ARTIFACT = {
    "CHANGE-PLAN-001": ("schema/prd-checklist.md", 22, r"^\|\s*项 id\s*\|\s*来源\s*\|\s*要求\s*\|\s*判定方\s*\|$"),
    "CHANGE-PLAN-002": ("schema/tech_design-checklist.md", 23, r"^\|\s*项 id\s*\|\s*来源\s*\|\s*要求\s*\|\s*判定方\s*\|$"),
    "CHANGE-PLAN-003": ("schema/plan-checklist.md", 24, r"^\|\s*项 id\s*\|\s*来源\s*\|\s*要求\s*\|\s*判定方\s*\|$"),
    "CHANGE-PLAN-004": ("schema/test_case-checklist.md", 25, r"^\|\s*项 id\s*\|\s*来源\s*\|\s*要求\s*\|\s*判定方\s*\|$"),
    "CHANGE-PLAN-005": ("schema/prd.md", 26, r"^##\s+自检清单\s+\(Self-Check\)\s*$"),
    "CHANGE-PLAN-006": ("schema/tech_design/README.md", 27, r"^##\s+自检清单\s+\(Self-Check\)\s*$"),
    "CHANGE-PLAN-007": ("schema/plan.md", 28, r"^##\s+自检清单\s+\(Self-Check\)\s*$"),
    "CHANGE-PLAN-008": ("schema/test_case.md", 29, r"^##\s+自检清单\s+\(Self-Check\)\s*$"),
    "CHANGE-PLAN-009": ("prd/2026-11-22/layer-checklist.md", 30, r"^##\s+自检清单\s+\(Self-Check\)\s*$"),
    "CHANGE-PLAN-010": ("tech_design/2026-11-22-layer-checklist/README.md", 31, r"^##\s+自检清单\s+\(Self-Check\)\s*$"),
    "CHANGE-PLAN-011": ("plan/2026-11-22-layer-checklist/layer-checklist.md", 32, r"^##\s+自检清单\s+\(Self-Check\)\s*$"),
    "CHANGE-PLAN-012": ("WORKFLOW.md", 33, r"^(?=.*(清单|checklist))(?=.*同(一(次)?)?提交).*$"),
}

#: 判据 #1~#4 断言的规范表头行(逐字)。
HEADER_ROW = "| 项 id | 来源 | 要求 | 判定方 |"
#: 判据 #5~#11 断言的段标题行(逐字)。
SELF_CHECK_HEADING = "## 自检清单 (Self-Check)"

#: 今天(Change 尚未实施)真实通过的判据 —— 作为**下界**断言:
#: 某个 Change 实施后只会让这个集合变大, 不会让断言变红;
#: 若它变小, 说明有人改了受约束文件却没同步判据, 此时应该变红并报警。
EXPECTED_PASSING = frozenset(
    {
        "CHANGE-PLAN-001",
        "CHANGE-PLAN-002",
        "CHANGE-PLAN-003",
        "CHANGE-PLAN-004",
        "CHANGE-PLAN-010",
    }
)

#: 第二份链的 5 条判据今天全部通过(制品链与注册表都已落盘)。
EXPECTED_PASSING_2 = frozenset(
    {
        "CHANGE-PLAN-013",
        "CHANGE-PLAN-014",
        "CHANGE-PLAN-015",
        "CHANGE-PLAN-016",
        "CHANGE-PLAN-017",
    }
)

OTHER_ARTIFACT_REL = "plan/2099-01-01-other-topic/other.md"


def _fixture_pair(criterion_id: str) -> tuple[str, str]:
    """该判据的「应交付形态」与「缺该形态」两份合成夹具。"""
    if criterion_id in ("CHANGE-PLAN-001", "CHANGE-PLAN-002", "CHANGE-PLAN-003", "CHANGE-PLAN-004"):
        return (
            f"{HEADER_ROW}\n|------|------|------|--------|\n| PRD-SECTIONS | 判据项 | 要求 | 机器 |\n",
            "# 清单\n\n本文件缺规范表头行。\n",
        )
    if criterion_id == "CHANGE-PLAN-012":
        # Lead 裁定:锚点式宽松写法 —— 同一行内「清单/checklist」在前、
        # 「同提交/同一次提交/同一提交」在后即可(措辞不锁死)。
        return (
            "- 自检清单条目发生变更时,必须在同一次提交中同步更新机器必填项。\n",
            "- 本节说明自检清单的用途。\n",
        )
    if criterion_id == "CHANGE-PLAN-013":
        return (
            '      "id": "CHANGE-PLAN-013",\n',
            '      "id": "CHANGE-PLAN-999",\n',
        )
    if criterion_id == "CHANGE-PLAN-014":
        return (
            "### 场景: S-1 两份 Plan 制品并存\n",
            "## 场景 (Scenarios)\n\n本节缺场景标题行。\n",
        )
    if criterion_id == "CHANGE-PLAN-015":
        return (
            "## 场景映射 (Scenario Mapping)\n",
            "## 场景映射\n\n本节缺场景映射段标题行。\n",
        )
    if criterion_id == "CHANGE-PLAN-016":
        return (
            "## 变更索引 (Change Index)\n",
            "## 变更索引\n\n本节缺变更索引段标题行。\n",
        )
    if criterion_id == "CHANGE-PLAN-017":
        return (
            "### TC-001: 两份制品的 id 集合互斥\n",
            "## 用例正文 (Test Cases)\n\n本节缺首个用例标题行。\n",
        )
    return (
        f"{SELF_CHECK_HEADING}\n\n- [x] 清单实例行\n",
        "# 标题\n\n## 其它段\n\n本文件缺自检清单段标题。\n",
    )


def _write_criteria_file(
    root: Path,
    *,
    kind: str = "line_present",
    target_file: str = "schema/x.md",
    artifact: str = PLAN_REL,
    drop: tuple[str, ...] = (),
    raw: str | None = None,
) -> Path:
    """在临时仓里写一份 per-Change 判据文件。"""
    path = change_criteria_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw is not None:
        path.write_text(raw, encoding="utf-8")
        return path
    item = {
        "id": "CHANGE-PLAN-001",
        "layer": "plan",
        "title": "测试用 per-Change 判据",
        "kind": kind,
        "params": {"regex": "^## 自检清单"},
        "blocking": True,
        "source": f"{PLAN_REL}:22",
        "artifact": artifact,
        "target_file": target_file,
    }
    for key in drop:
        item.pop(key, None)
    path.write_text(
        json.dumps({"version": 1, "criteria": [item]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def _write_target(root: Path, target_file: str, content: str) -> Path:
    """在临时仓里写一份被约束文件。"""
    path = root / target_file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class ChangeCriteriaLoadTests(unittest.TestCase):
    """第 1 组:加载与错误语义。"""

    def test_missing_file_returns_empty_tuple(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual((), load_change_criteria(Path(tmp)))

    def test_valid_file_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, target_file="schema/x.md")
            _write_target(root, "schema/x.md", "## 自检清单\n")
            items = load_change_criteria(root)
            self.assertEqual(1, len(items))
            self.assertIsInstance(items[0], ChangeCriterion)
            self.assertEqual("CHANGE-PLAN-001", items[0].criterion.id)
            self.assertEqual("schema/x.md", items[0].target_file)
            self.assertEqual(PLAN_REL, items[0].artifact)

    def test_invalid_json_raises_criteria_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, raw="{ 这不是 JSON")
            with self.assertRaises(CriteriaError) as ctx:
                load_change_criteria(root)
            self.assertIn("JSON", str(ctx.exception))

    def test_top_level_not_object_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, raw="[]")
            with self.assertRaises(CriteriaError):
                load_change_criteria(root)

    def test_empty_criteria_array_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, raw='{"version": 1, "criteria": []}')
            with self.assertRaises(CriteriaError):
                load_change_criteria(root)

    def test_unknown_kind_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, kind="no_such_kind", target_file="schema/x.md")
            _write_target(root, "schema/x.md", "## 自检清单\n")
            with self.assertRaises(CriteriaError) as ctx:
                load_change_criteria(root)
            self.assertIn("kind", str(ctx.exception))

    def test_missing_artifact_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, drop=("artifact",), target_file="schema/x.md")
            _write_target(root, "schema/x.md", "## 自检清单\n")
            with self.assertRaises(CriteriaError) as ctx:
                load_change_criteria(root)
            self.assertIn("artifact", str(ctx.exception))

    def test_missing_target_file_field_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, drop=("target_file",), target_file="schema/x.md")
            _write_target(root, "schema/x.md", "## 自检清单\n")
            with self.assertRaises(CriteriaError) as ctx:
                load_change_criteria(root)
            self.assertIn("target_file", str(ctx.exception))

    def test_nonexistent_target_file_raises_naming_it(self) -> None:
        """target_file 不存在必须指名 —— 不能退化成含糊的「全文没有匹配 … 的行」。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, target_file="schema/does-not-exist.md")
            with self.assertRaises(CriteriaError) as ctx:
                load_change_criteria(root)
            message = str(ctx.exception)
            self.assertIn("target_file", message)
            self.assertIn("schema/does-not-exist.md", message)
            self.assertIn("CHANGE-PLAN-001", message)

    def test_evaluate_change_criterion_rejects_missing_target_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_criteria_file(root, target_file="schema/x.md")
            _write_target(root, "schema/x.md", "## 自检清单\n")
            item = load_change_criteria(root)[0]
            (root / "schema/x.md").unlink()
            with self.assertRaises(CriteriaError) as ctx:
                evaluate_change_criterion(root, item)
            self.assertIn("target_file", str(ctx.exception))


class ChangeCriteriaRegistryTests(unittest.TestCase):
    """第 2 组:注册表一致性(读真实仓, 两份 Plan 制品并存)。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.items = load_change_criteria(REPO_ROOT)

    def test_seventeen_criteria_loaded(self) -> None:
        self.assertEqual(17, len(self.items))

    def test_ids_are_unique_and_well_formed(self) -> None:
        ids = [item.criterion.id for item in self.items]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(CHANGE_INDEX_LINES) | set(CHANGE_INDEX_LINES_2), set(ids))

    def test_artifact_scoped_to_owning_plan_artifact(self) -> None:
        """每条判据的 artifact 必须指向**它自己归属的那份** Plan 制品。"""
        expected = {**CHANGE_INDEX_LINES, **CHANGE_INDEX_LINES_2}
        for item in self.items:
            with self.subTest(criterion=item.criterion.id):
                if item.criterion.id in CHANGE_INDEX_LINES:
                    self.assertEqual(PLAN_REL, item.artifact)
                else:
                    self.assertEqual(PLAN_REL_2, item.artifact)
                self.assertIn(item.criterion.id, expected)

    def test_target_files_exist_in_repo(self) -> None:
        for item in self.items:
            with self.subTest(criterion=item.criterion.id):
                self.assertTrue(
                    (REPO_ROOT / item.target_file).is_file(),
                    f"{item.criterion.id} 的 target_file 不存在: {item.target_file}",
                )

    def test_source_points_at_the_change_index_row(self) -> None:
        for item in self.items:
            with self.subTest(criterion=item.criterion.id):
                if item.criterion.id in CHANGE_INDEX_LINES:
                    line = CHANGE_INDEX_LINES[item.criterion.id]
                    artifact = PLAN_REL
                else:
                    line = CHANGE_INDEX_LINES_2[item.criterion.id]
                    artifact = PLAN_REL_2
                self.assertEqual(f"{artifact}:{line}", item.criterion.source)

    def test_resolve_scopes_by_artifact(self) -> None:
        self.assertIsNotNone(resolve_change_criterion(REPO_ROOT, PLAN_REL, "CHANGE-PLAN-001"))
        self.assertIsNone(
            resolve_change_criterion(REPO_ROOT, OTHER_ARTIFACT_REL, "CHANGE-PLAN-001"),
            "别的 Plan 制品下不得看到本制品的判据",
        )
        self.assertIsNone(resolve_change_criterion(REPO_ROOT, PLAN_REL, "CHANGE-PLAN-999"))

    def test_ids_are_scoped_by_artifact(self) -> None:
        self.assertEqual(frozenset(CHANGE_INDEX_LINES), change_criterion_ids(REPO_ROOT, PLAN_REL))
        self.assertEqual(frozenset(CHANGE_INDEX_LINES_2), change_criterion_ids(REPO_ROOT, PLAN_REL_2))
        self.assertEqual(frozenset(), change_criterion_ids(REPO_ROOT, OTHER_ARTIFACT_REL))

    def test_change_criteria_path_points_at_schema_file(self) -> None:
        self.assertEqual(REPO_ROOT / CHANGE_CRITERIA_REL, change_criteria_path(REPO_ROOT))
        self.assertTrue(change_criteria_path(REPO_ROOT).is_file())


class ChangeCriteriaIsolationTests(unittest.TestCase):
    """第 3 组:隔离性 —— 两份 Plan 制品并存时互不串味(机器证明)。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.items = load_change_criteria(REPO_ROOT)
        cls.first = change_criterion_ids(REPO_ROOT, PLAN_REL)
        cls.second = change_criterion_ids(REPO_ROOT, PLAN_REL_2)

    def test_two_id_spaces_are_disjoint_and_non_empty(self) -> None:
        """断言①: 两份制品的 id 集合互斥且各自非空。"""
        self.assertTrue(self.first, "第一份制品的 id 空间不得为空")
        self.assertTrue(self.second, "第二份制品的 id 空间不得为空")
        self.assertEqual(frozenset(), self.first & self.second, "两份制品的 id 空间有交集 ⇒ 串味")
        self.assertEqual(
            len(self.first) + len(self.second),
            len(self.first | self.second),
            "id 空间并集小于两者之和 ⇒ 有重名",
        )

    def test_cross_artifact_resolve_never_hits(self) -> None:
        """断言②: 以第一份制品为归属解析第二份的 id ⇒ 未命中。"""
        for criterion_id in sorted(self.second):
            with self.subTest(criterion=criterion_id):
                self.assertIsNone(
                    resolve_change_criterion(REPO_ROOT, PLAN_REL, criterion_id),
                    f"{criterion_id} 属于第二份制品, 在第一份制品下不得命中",
                )
                self.assertIsNotNone(resolve_change_criterion(REPO_ROOT, PLAN_REL_2, criterion_id))
        for criterion_id in sorted(self.first):
            with self.subTest(criterion=criterion_id):
                self.assertIsNone(
                    resolve_change_criterion(REPO_ROOT, PLAN_REL_2, criterion_id),
                    f"{criterion_id} 属于第一份制品, 在第二份制品下不得命中",
                )

    def test_first_artifact_criteria_are_unchanged(self) -> None:
        """断言③: 第一份制品的 12 条逐字不变(与冻结快照比对)。"""
        self.assertEqual(frozenset(FROZEN_FIRST_ARTIFACT), self.first)
        by_id = {item.criterion.id: item for item in self.items}
        for criterion_id, (target_file, line, regex) in FROZEN_FIRST_ARTIFACT.items():
            with self.subTest(criterion=criterion_id):
                item = by_id[criterion_id]
                self.assertEqual(target_file, item.target_file)
                self.assertEqual(PLAN_REL, item.artifact)
                self.assertEqual(f"{PLAN_REL}:{line}", item.criterion.source)
                self.assertEqual(regex, item.criterion.params["regex"])


class ChangeCriterionRegexTests(unittest.TestCase):
    """第 3 组:regex 语义(合成夹具红灯证明 + 真实仓现状)。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.items = load_change_criteria(REPO_ROOT)

    def test_regex_matches_the_expected_shape(self) -> None:
        """在「应交付形态」上必须通过 —— 证明 regex 没写错。"""
        for item in self.items:
            ok, _bad = _fixture_pair(item.criterion.id)
            with self.subTest(criterion=item.criterion.id):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    _write_target(root, item.target_file, ok)
                    result = evaluate_change_criterion(root, item)
                    self.assertIsInstance(result, CriteriaResult)
                    self.assertTrue(
                        result.passed,
                        f"{item.criterion.id} 在应交付形态上判失败: "
                        f"{[f.message for f in result.failures]}",
                    )

    def test_regex_rejects_content_without_the_shape(self) -> None:
        """在「缺该形态」的内容上必须失败 —— 证明 regex 会 discriminate。"""
        for item in self.items:
            _ok, bad = _fixture_pair(item.criterion.id)
            with self.subTest(criterion=item.criterion.id):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    _write_target(root, item.target_file, bad)
                    result = evaluate_change_criterion(root, item)
                    self.assertFalse(
                        result.passed,
                        f"{item.criterion.id} 在缺该形态的内容上竟然判通过 —— regex 太松",
                    )
                    self.assertTrue(result.failures)
                    self.assertIn(item.criterion.params["regex"], result.failures[0].message)

    def test_repo_status_failures_are_explainable(self) -> None:
        """真实仓里每条判据的失败消息必须带该判据的 regex(可解释)。"""
        for item in self.items:
            result = evaluate_change_criterion(REPO_ROOT, item)
            with self.subTest(criterion=item.criterion.id):
                if result.passed:
                    continue
                self.assertTrue(result.failures)
                self.assertIn(item.criterion.params["regex"], result.failures[0].message)

    def test_currently_passing_criteria_keep_passing(self) -> None:
        """下界断言:只允许变绿, 不允许悄悄变红。"""
        passing = {
            item.criterion.id
            for item in self.items
            if evaluate_change_criterion(REPO_ROOT, item).passed
        }
        missing = EXPECTED_PASSING - passing
        self.assertFalse(
            missing,
            f"这些判据今天本该通过, 现在却红了: {sorted(missing)} —— "
            "要么有人改了受约束文件, 要么本文件的 EXPECTED_PASSING 需要同步",
        )

    def test_second_artifact_criteria_are_evaluable_and_green(self) -> None:
        """第二份制品的 5 条判据必须在自己的被约束文件上求值, 且今天全绿。"""
        by_id = {item.criterion.id: item for item in self.items}
        for criterion_id in sorted(EXPECTED_PASSING_2):
            with self.subTest(criterion=criterion_id):
                item = by_id[criterion_id]
                self.assertEqual(PLAN_REL_2, item.artifact)
                result = evaluate_change_criterion(REPO_ROOT, item)
                self.assertTrue(
                    result.passed,
                    f"{criterion_id} 在 {item.target_file} 上判失败: "
                    f"{[f.message for f in result.failures]}",
                )

    def test_second_artifact_criteria_do_not_constrain_the_plan_artifact(self) -> None:
        """判据约束的是 target_file, 不是 Plan 制品本身 —— 反证: 拿 Plan 制品求值必失败。

        唯一例外是 CHANGE-PLAN-016: 它的 target_file **就是**第二份 Plan 制品
        (Change #4 交付的就是这份 Plan), 此时反证不成立, 单独断言二者相等。
        """
        by_id = {item.criterion.id: item for item in self.items}
        artifact_path = REPO_ROOT / PLAN_REL_2
        checked = 0
        for criterion_id in sorted(EXPECTED_PASSING_2):
            item = by_id[criterion_id]
            if item.target_file == PLAN_REL_2:
                self.assertEqual(
                    PLAN_REL_2,
                    item.target_file,
                    "CHANGE-PLAN-016 约束的正是第二份 Plan 制品本身",
                )
                continue
            checked += 1
            with self.subTest(criterion=criterion_id):
                doc = Document.from_paths(REPO_ROOT, artifact_path, (artifact_path,))
                result = evaluate([item.criterion], doc, item.criterion.layer)
                self.assertFalse(
                    result.passed,
                    f"{criterion_id} 竟在 Plan 制品上判通过 —— 它约束的是 target_file, "
                    f"不是 {PLAN_REL_2}",
                )
        self.assertEqual(4, checked, "四条判据的 target_file 应当不同于 Plan 制品本身")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
