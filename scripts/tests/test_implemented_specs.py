"""规格双件(PRD / Tech Design)必须**同时**进入 Implemented。

规则来源:WORKFLOW.md §5「规格双件一致性规则」——
PRD / Tech Design 两个状态必须同时进入 `Implemented`,不允许单层先 `Implemented`。
这条规则此前只有散文,没有任何机器覆盖:散文漂移不会被 CI 发现。
本文件把它变成 `ssdctl advance --to Implemented` 里的可判定检查。

Plan 层已退役,不再是规格制品;Test Case 独立于规格生命周期。

**F9 之后的形态**:
- 授权来源只剩 `criteria:`(判据全绿)与 `external:`(外部事实)—— `decision:` 已删除(R-4);
- 外部事实依据用 `--external <ref>` 提供(R-7);旧的「决定记录 + 证据链」通道已整体删除(R-1/R-2/R-5),
  所以「留痕」= 制品的状态块 + 复审块 + git 历史,**不再有 `control/evidence/**.jsonl`**;
- 断言从「每个制品一条证据文件」改成「每个制品的状态块/复审块被写对 + 控制平面不存在」。

反证目标(每条都能失败):
1. 双件齐备且都已 Ready ⇒ 一次 advance 把两件一起转 Implemented,每件各自带 `external:` 依据;
2. 同 topic 的兄弟仍在 Draft ⇒ advance 失败(退出码非零)、两件文件字节级不变;
3. 只有 PRD 一个制品 ⇒ 单独 advance 该 PRD 仍成功(缺失的层不是阻塞项);
4. 失败路径不留下任何控制平面文件(Deprecated 兄弟同样 fail-closed);
5. 兄弟已经是 Implemented ⇒ 不动它,也不阻塞本次推进;
6. Test Case 不属于规格双件 ⇒ 不阻塞、不被改写。
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from _support import (
    CRITERIA_FIXTURE,
    REPO_ROOT,
    control_files,
    make_repo,
    read_fixture,
    run_cli,
    sha256_of,
)

from lib import artifacts, commands, criteria, dispatch


def _load_script(filename: str, module_name: str):
    """只读加载仓内门禁脚本,供镜像测试调用它们的正式读取函数。"""
    path = REPO_ROOT / "scripts" / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载 {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCHEMA_READER = _load_script("check-md-schema.py", "_mirror_check_md_schema")
STATS_READER = _load_script("sync-stats.py", "_mirror_sync_stats")

TOPIC = "spec-demo"
PRD_REL = f"prd/2026-11-22/{TOPIC}.md"
TD_REL = f"tech_design/2026-11-22-{TOPIC}/README.md"
# 制品的 rel 是**目录**(discover_artifacts 对 td 层取目录),提示与断言都用它
TD_ARTIFACT_REL = f"tech_design/2026-11-22-{TOPIC}"
TC_REL = f"test_cases/2026-11-22/{TOPIC}.md"
EXTERNAL_REF = "pr-123"

SPEC_FIXTURES = {
    PRD_REL: "spec-prd.md",
    TD_REL: "spec-td-readme.md",
}

# 制品 rel → 承载状态块的文件(td 层的 rel 是**目录**,状态块在它的 README.md 里)
ARTIFACT_FILES = {
    PRD_REL: PRD_REL,
    TD_ARTIFACT_REL: TD_REL,
}


def spec_files(**overrides: str) -> dict[str, str]:
    """规格双件夹具的**内容**(rel → 文本);overrides 用 rel → 文本 覆盖。"""
    files = {rel: read_fixture(name) for rel, name in SPEC_FIXTURES.items()}
    files.update(overrides)
    return files


def set_state(text: str, state: str, basis: str | None = None) -> str:
    """改夹具的状态行(可选一并改状态依据),其余内容不动。"""
    lines: list[str] = []
    for line in text.split("\n"):
        if line.startswith("> **状态**:"):
            line = f"> **状态**: {state}"
        elif basis is not None and line.startswith("> **状态依据**:"):
            line = f"> **状态依据**: {basis}"
        lines.append(line)
    return "\n".join(lines)


def basis_of(text: str) -> str:
    """取状态块里的状态依据(整行值)。"""
    for line in text.split("\n"):
        if line.startswith("> **状态依据**:"):
            return line.split(":", 1)[1].strip()
    return ""


class ImplementedSpecsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    # ---------------------------------------------------------------- 工具

    def _repo(self, files: dict[str, str]) -> Path:
        return make_repo(self.base, files)

    def _advance(self, repo: Path, rel: str, *extra: str):
        return run_cli(
            repo,
            "advance",
            rel,
            "--to",
            "Implemented",
            "--external",
            EXTERNAL_REF,
            *extra,
        )

    def _digests(self, repo: Path, rels) -> dict[str, str]:
        return {rel: sha256_of(repo / rel) for rel in rels}

    # ---------------------------------------------------------------- 用例

    def test_specs_advance_together_with_external_basis(self) -> None:
        """规格双件齐备且都已 Ready ⇒ 一次 advance 把两件一起转 Implemented。

        F9:留痕 = 制品状态块 + 复审块 + git 历史 ⇒ 断言落在**制品文件**上,
        并且控制平面必须不存在(旧模型下这里有一堆 `control/evidence/*.jsonl`)。
        """
        repo = self._repo(spec_files())

        result = self._advance(repo, PRD_REL)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for rel in (PRD_REL, TD_ARTIFACT_REL):
            text = (repo / ARTIFACT_FILES[rel]).read_text(encoding="utf-8")
            self.assertIn("> **状态**: Implemented", text, f"{rel} 必须同时进入 Implemented")
            self.assertIn(f"external:{EXTERNAL_REF}", text, f"{rel} 必须带外部事实依据")
        # 不替兄弟编造依据:兄弟的依据里只有 external:,没有 criteria:
        basis = basis_of((repo / TD_REL).read_text(encoding="utf-8"))
        self.assertNotIn("criteria:", basis, "兄弟的依据里不该出现 criteria:")
        self.assertEqual(basis, f"external:{EXTERNAL_REF}", TD_ARTIFACT_REL)
        # F9:控制平面不存在
        self.assertEqual(control_files(repo), [], "advance 不得写控制平面")
        self.assertFalse((repo / "control").exists())

    def test_draft_sibling_blocks_the_advance(self) -> None:
        """同 topic 的兄弟仍在 Draft ⇒ advance 失败,目标与兄弟字节级不变。"""
        files = spec_files(**{TD_REL: set_state(read_fixture("spec-td-readme.md"), "Draft")})
        repo = self._repo(files)
        before = self._digests(repo, SPEC_FIXTURES)

        result = self._advance(repo, PRD_REL)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("规格未同时进入 Implemented", result.stderr)
        self.assertIn(TD_ARTIFACT_REL, result.stderr)
        self.assertIn("Draft", result.stderr)
        for rel, digest in before.items():
            self.assertEqual(sha256_of(repo / rel), digest, f"{rel} 必须字节级不变")
        self.assertEqual(control_files(repo), [], "失败路径不得留下任何控制平面文件")

    def test_single_prd_can_advance_alone(self) -> None:
        """只有 PRD 一个规格制品 ⇒ 单独 advance 仍成功(缺失的层不是阻塞项)。"""
        repo = self._repo({PRD_REL: read_fixture("spec-prd.md")})

        result = self._advance(repo, PRD_REL)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = (repo / PRD_REL).read_text(encoding="utf-8")
        self.assertIn("> **状态**: Implemented", text)
        self.assertIn(f"external:{EXTERNAL_REF}", basis_of(text))
        self.assertEqual(control_files(repo), [], "advance 不得写控制平面")

    def test_failed_advance_writes_no_control_plane(self) -> None:
        """失败路径不落任何控制平面文件;Deprecated 兄弟同样 fail-closed。"""
        files = spec_files(
            **{
                TD_REL: set_state(
                    read_fixture("spec-td-readme.md"), "Deprecated", basis="external:pr-123"
                )
            }
        )
        repo = self._repo(files)
        before = self._digests(repo, SPEC_FIXTURES)

        result = self._advance(repo, PRD_REL)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("规格未同时进入 Implemented", result.stderr)
        self.assertIn("Deprecated", result.stderr)
        for rel, digest in before.items():
            self.assertEqual(sha256_of(repo / rel), digest, f"{rel} 必须字节级不变")
        self.assertEqual(control_files(repo), [], "失败路径不落任何控制平面文件")

    def test_implemented_sibling_is_left_alone(self) -> None:
        """兄弟已经是 Implemented ⇒ 不重写它,也不阻塞本次推进。"""
        files = spec_files(
            **{
                TD_REL: set_state(
                    read_fixture("spec-td-readme.md"), "Implemented", basis="external:pr-99"
                )
            }
        )
        repo = self._repo(files)
        td_before = sha256_of(repo / TD_REL)

        result = self._advance(repo, PRD_REL)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sha256_of(repo / TD_REL), td_before, "已是 Implemented 的兄弟不应被重写")
        self.assertIn("> **状态**: Implemented", (repo / PRD_REL).read_text(encoding="utf-8"))
        self.assertEqual(control_files(repo), [], "advance 不得写控制平面")

    def test_same_topic_test_case_is_not_a_spec_sibling(self) -> None:
        """Test Case 不属于规格双件 ⇒ Draft 态不阻塞 PRD,且字节级不变。"""
        repo = self._repo(
            {
                PRD_REL: read_fixture("spec-prd.md"),
                TC_REL: read_fixture("test-case.md"),
            }
        )
        tc_before = sha256_of(repo / TC_REL)

        result = self._advance(repo, PRD_REL)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("> **状态**: Implemented", (repo / PRD_REL).read_text(encoding="utf-8"))
        self.assertEqual(sha256_of(repo / TC_REL), tc_before, "Test Case 不应被规格推进改写")

    def test_retired_plan_is_never_advanced_as_a_sibling(self) -> None:
        """同 topic 的遗留 plan/ 文件不再被认作规格制品,既不阻塞也不被改写。"""
        legacy_rel = f"plan/2026-11-22-{TOPIC}/{TOPIC}.md"
        legacy_text = read_fixture("spec-td-readme.md").replace("spec-td-readme", "legacy-plan")
        files = spec_files(**{legacy_rel: legacy_text})
        repo = self._repo(files)
        legacy_before = sha256_of(repo / legacy_rel)

        result = self._advance(repo, PRD_REL)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sha256_of(repo / legacy_rel), legacy_before, "遗留 plan/ 文件不应被改写")
        for rel in (PRD_REL, TD_REL):
            self.assertIn("> **状态**: Implemented", (repo / rel).read_text(encoding="utf-8"))


class PlanRetirementTests(unittest.TestCase):
    """Plan 退役的显式回归:不入册、不发现、不可调度、不可扫描/求值/推进。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_plan_is_absent_from_all_layer_registries(self) -> None:
        """制品层、上游关系、判据层三个注册表都不再有 plan。"""
        self.assertNotIn("plan", artifacts.LAYERS)
        self.assertEqual(("prd", "td", "test-case"), artifacts.LAYERS)
        self.assertNotIn("plan", criteria.LAYERS)
        self.assertNotIn("plan", dispatch.UPSTREAM_LAYERS)
        for layer, upstreams in dispatch.UPSTREAM_LAYERS.items():
            self.assertNotIn("plan", upstreams, f"{layer} 的上游不应再有 plan")

    def test_schema_and_fixture_have_no_plan_criteria(self) -> None:
        """权威判据集与测试夹具都不再含任何 plan 层判据。"""
        for path, expected_count in (
            (REPO_ROOT / "schema" / "criteria.json", 48),
            (CRITERIA_FIXTURE, 28),
        ):
            loaded = criteria.load_criteria(path)
            self.assertEqual(expected_count, len(loaded), str(path))
            self.assertFalse(
                [item.id for item in loaded if item.layer == "plan"],
                f"{path} 仍含 Plan 判据",
            )
            self.assertTrue(
                {item.layer for item in loaded}.issubset({"prd", "td", "test-case", "repo"}),
                str(path),
            )

    def test_stray_plan_file_is_not_discovered_or_scanned(self) -> None:
        """plan/ 下的文件不进入发现结果,也不出现在 scan 派发视图里。"""
        legacy_rel = f"plan/2026-11-22-{TOPIC}/{TOPIC}.md"
        repo = make_repo(
            self.base,
            {
                legacy_rel: read_fixture("spec-td-readme.md"),
                PRD_REL: read_fixture("spec-prd.md"),
            },
        )
        found = artifacts.discover_artifacts(repo)
        self.assertEqual([PRD_REL], [item.rel for item in found])
        self.assertIsNone(artifacts.find_artifact(repo, legacy_rel))

        result = run_cli(repo, "scan", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual([PRD_REL], [item["path"] for item in payload["artifacts"]])
        self.assertTrue(all(item["layer"] != "plan" for item in payload["artifacts"]))

    def test_retired_plan_layer_filter_is_rejected(self) -> None:
        """`scan --layer plan` 显式以用法错误(2)拒绝,而非返回空列表冒充成功。"""
        repo = make_repo(self.base)
        result = run_cli(repo, "scan", "--layer", "plan")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, out)
        self.assertIn("Plan 层已退役", out)

    def test_criteria_on_plan_path_is_rejected(self) -> None:
        """`criteria plan/...` 不得把遗留文档当散装规格求值。"""
        legacy_rel = f"plan/2026-11-22-{TOPIC}/{TOPIC}.md"
        repo = make_repo(
            self.base,
            {legacy_rel: read_fixture("spec-td-readme.md")},
        )
        result = run_cli(repo, "criteria", legacy_rel)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, out)
        self.assertIn("Plan 层已退役", out)

    def test_plan_shaped_document_outside_plan_dir_is_rejected(self) -> None:
        """散装文档带 Plan 特征段落 ⇒ 同样显式拒绝,不按 PRD/TD 猜层放行。"""
        for heading in ("## 变更清单", "## 跨文件引用对账"):
            with self.subTest(heading=heading):
                rel = f"draft/2026-11-22-{TOPIC}.md"
                repo = make_repo(
                    self.base / heading.strip("# "),
                    {rel: f"# 遗留文档\n\n> **状态**: Ready\n\n{heading}\n"},
                )
                result = run_cli(repo, "criteria", rel)
                out = result.stdout + result.stderr
                self.assertEqual(result.returncode, 2, out)
                self.assertIn("Plan 层已退役", out)

    def test_plan_path_cannot_be_advanced_and_stays_byte_identical(self) -> None:
        """遗留 plan/ 制品不可被 advance 当规格写入。"""
        legacy_rel = f"plan/2026-11-22-{TOPIC}/{TOPIC}.md"
        repo = make_repo(
            self.base,
            {legacy_rel: read_fixture("spec-td-readme.md")},
        )
        before = sha256_of(repo / legacy_rel)
        result = run_cli(repo, "advance", legacy_rel, "--to", "Implemented", "--external", EXTERNAL_REF)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, out)
        self.assertIn("Plan 层已退役", out)
        self.assertEqual(sha256_of(repo / legacy_rel), before, "遗留 Plan 文件必须字节级不变")
        self.assertEqual(control_files(repo), [], "被拒绝的推进不得留下控制平面")


RETIRE_ACTOR = "agent:retire-bot"
RETIRE_BASIS = f"external:{EXTERNAL_REF}"
RETIRED_TD = "tech_design/2026-11-22-alt"
RETIRED_TD_REL = f"{RETIRED_TD}/README.md"
RETIRED_TC_REL = "test_cases/2026-11-22/alt.md"


def clear_review(text: str) -> str:
    """保留复审段标题,清空四个字段 —— 模拟等待机器填写的空复审块。"""
    fields = ("评审人", "评审日期", "评审结论", "评审方式")
    return "\n".join(
        line
        for line in text.split("\n")
        if not any(line.startswith(f"> **{field}**:") for field in fields)
    )


def add_links(text: str, paths: list[str]) -> str:
    """给制品追加显式上游链接段。"""
    links = "\n".join(f"- `{path}`" for path in paths)
    return f"{text}\n\n## 链接 (Links)\n\n{links}\n"


class DeprecatedCascadeTests(unittest.TestCase):
    """WORKFLOW §5:Deprecated 沿现有 PRD → Tech Design → Test Case 关系传递。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def _repo(self, files: dict[str, str]) -> Path:
        return make_repo(self.base, files)

    def _retire(self, repo: Path, *extra: str, target: str = PRD_REL):
        return run_cli(
            repo,
            "advance",
            target,
            "--to",
            "Deprecated",
            "--actor",
            RETIRE_ACTOR,
            "--external",
            EXTERNAL_REF,
            *extra,
        )

    def _digests(self, repo: Path, rels: tuple[str, ...]) -> dict[str, str]:
        return {rel: sha256_of(repo / rel) for rel in rels}

    def _assert_deprecated(
        self, text: str, rel: str, expected_timestamp: str | None = None
    ) -> str:
        status = commands.parse_status(text, rel)
        self.assertEqual(status.state, "Deprecated", rel)
        self.assertEqual(status.subject, RETIRE_ACTOR, rel)
        self.assertEqual(status.basis, RETIRE_BASIS, rel)
        self.assertTrue(status.timestamp, rel)
        if expected_timestamp is not None:
            self.assertEqual(status.timestamp, expected_timestamp, rel)
        return status.timestamp or ""

    def test_deprecated_cascades_through_existing_chain(self) -> None:
        """PRD → TD → Test Case 全部 Deprecated;同一依据/主体/时间,复审按规则保留或补填。"""
        prd_text = read_fixture("spec-prd.md")
        td_before = clear_review(read_fixture("spec-td-readme.md"))
        tc_before = read_fixture("retire-test-case.md")
        self.assertIsNone(commands.parse_review(td_before, TD_ARTIFACT_REL).reviewer)
        signed_prd_review = (
            "> **评审人**: agent:sddctl\n"
            "> **评审日期**: 2026-11-22\n"
            "> **评审结论**: 通过\n"
            "> **评审方式**: 自动判据"
        )
        signed_tc_review = (
            "> **评审人**: qa-owner\n"
            "> **评审日期**: 2026-11-22\n"
            "> **评审结论**: 通过\n"
            "> **评审方式**: 人工介入"
        )
        self.assertIn(signed_prd_review, prd_text)
        self.assertIn(signed_tc_review, tc_before)
        repo = self._repo(
            spec_files(
                **{
                    TD_REL: td_before,
                    TC_REL: tc_before,
                }
            )
        )

        result = self._retire(repo)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        prd_after = (repo / PRD_REL).read_text(encoding="utf-8")
        td_after = (repo / TD_REL).read_text(encoding="utf-8")
        tc_after = (repo / TC_REL).read_text(encoding="utf-8")
        timestamp = self._assert_deprecated(prd_after, PRD_REL)
        self._assert_deprecated(td_after, TD_ARTIFACT_REL, timestamp)
        self._assert_deprecated(tc_after, TC_REL, timestamp)

        # 已有人工/自动署名的复审块逐字保留,不被新的 --actor 覆盖。
        self.assertIn(signed_prd_review, prd_after)
        self.assertIn(signed_tc_review, tc_after)
        # 空的复审块由机器补填成与目标相同的 actor/外部事实方式。
        filled = commands.parse_review(td_after, TD_ARTIFACT_REL)
        self.assertEqual(filled.reviewer, RETIRE_ACTOR)
        self.assertEqual(filled.conclusion, "通过")
        self.assertEqual(filled.method, "外部事实")
        self.assertTrue(filled.review_date)
        self.assertEqual(control_files(repo), [], "级联推进不得写控制平面")

    def test_deprecated_cascades_over_multiple_explicit_and_conventional_branches(self) -> None:
        """同一 PRD 的两个 TD 分支及各自 Test Case 都跟随,含已 Implemented 的下游。"""
        td_alt = add_links(set_state(read_fixture("spec-td-readme.md"), "Implemented", "external:prior"), [PRD_REL])
        tc_alt = add_links(
            clear_review(read_fixture("retire-test-case.md")),
            [PRD_REL, f"{RETIRED_TD}/"],
        )
        files = spec_files(
            **{
                TD_REL: read_fixture("spec-td-readme.md"),
                TC_REL: read_fixture("retire-test-case.md"),
                RETIRED_TD_REL: td_alt,
                RETIRED_TC_REL: tc_alt,
            }
        )
        repo = self._repo(files)
        entries = {
            PRD_REL: PRD_REL,
            TD_ARTIFACT_REL: TD_REL,
            TC_REL: TC_REL,
            RETIRED_TD: RETIRED_TD_REL,
            RETIRED_TC_REL: RETIRED_TC_REL,
        }

        result = self._retire(repo)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        timestamps = []
        for rel, entry in entries.items():
            text = (repo / entry).read_text(encoding="utf-8")
            timestamps.append(self._assert_deprecated(text, rel))
        self.assertEqual(len(set(timestamps)), 1, "目标与所有下游必须是同一个状态时间")
        machine_filled = commands.parse_review(
            (repo / RETIRED_TC_REL).read_text(encoding="utf-8"), RETIRED_TC_REL
        )
        self.assertEqual(machine_filled.reviewer, RETIRE_ACTOR, "显式链接到的 TC 也须被级联补填复审块")
        self.assertEqual(machine_filled.method, "外部事实")
        self.assertEqual(control_files(repo), [])

    def test_deprecating_td_or_test_case_cascades_only_downstream(self) -> None:
        """以 TD 为目标只级联其 TC,以 TC 为目标只改自己;上游始终字节不变。"""
        base_files = spec_files(
            **{
                TD_REL: read_fixture("spec-td-readme.md"),
                TC_REL: read_fixture("retire-test-case.md"),
            }
        )
        for name, target, expected_changed, expected_untouched in (
            ("td-target", TD_REL, (TD_REL, TC_REL), (PRD_REL,)),
            ("tc-target", TC_REL, (TC_REL,), (PRD_REL, TD_REL)),
        ):
            with self.subTest(target=target):
                repo = make_repo(self.base / name, base_files)
                before = self._digests(repo, (PRD_REL, TD_REL, TC_REL))

                result = self._retire(repo, target=target)

                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                for rel in expected_untouched:
                    self.assertEqual(sha256_of(repo / rel), before[rel], f"{rel} 不是 {target} 的下游")
                timestamps = []
                for rel in expected_changed:
                    artifact_rel = TD_ARTIFACT_REL if rel == TD_REL else rel
                    text = (repo / rel).read_text(encoding="utf-8")
                    timestamps.append(self._assert_deprecated(text, artifact_rel))
                self.assertEqual(len(set(timestamps)), 1)
                self.assertEqual(control_files(repo), [])

    def test_missing_optional_downstream_artifacts_are_not_created(self) -> None:
        """只有 PRD 或 PRD+TD 时,不凭空创建缺失的 TD / Test Case。"""
        cases = (
            ("prd-only", {PRD_REL: read_fixture("spec-prd.md")}),
            (
                "prd-and-td",
                {
                    PRD_REL: read_fixture("spec-prd.md"),
                    TD_REL: read_fixture("spec-td-readme.md"),
                },
            ),
        )
        for name, files in cases:
            with self.subTest(case=name):
                # make_repo 共用 self.base/repo;每个子例使用独立仓库目录。
                repo = make_repo(self.base / name, files)
                before_files = sorted(
                    path.relative_to(repo).as_posix()
                    for path in repo.rglob("*")
                    if path.is_file()
                )

                result = self._retire(repo)

                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                after_files = sorted(
                    path.relative_to(repo).as_posix()
                    for path in repo.rglob("*")
                    if path.is_file()
                )
                self.assertEqual(after_files, before_files, "级联不得创建任何新文件")
                self.assertFalse((repo / "test_cases").exists())
                if name == "prd-only":
                    self.assertFalse((repo / "tech_design").exists())
                prd_text = (repo / PRD_REL).read_text(encoding="utf-8")
                self._assert_deprecated(prd_text, PRD_REL)

    def test_already_deprecated_downstream_is_untouched_but_still_relays(self) -> None:
        """已 Deprecated 的 TD 字节不变;它下游仍 Ready 的 TC 仍被传递废弃。"""
        td_already = set_state(
            read_fixture("spec-td-readme.md"), "Deprecated", "external:old-ticket"
        )
        repo = self._repo(
            spec_files(
                **{
                    TD_REL: td_already,
                    TC_REL: read_fixture("retire-test-case.md"),
                }
            )
        )
        td_before = sha256_of(repo / TD_REL)

        result = self._retire(repo)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sha256_of(repo / TD_REL), td_before, "已 Deprecated 的 TD 必须字节级不变")
        prd_after = (repo / PRD_REL).read_text(encoding="utf-8")
        tc_after = (repo / TC_REL).read_text(encoding="utf-8")
        timestamp = self._assert_deprecated(prd_after, PRD_REL)
        self._assert_deprecated(tc_after, TC_REL, timestamp)
        self.assertNotIn("external:old-ticket", prd_after)
        self.assertEqual(control_files(repo), [])

    def test_preflight_failures_write_nothing(self) -> None:
        """缺下游复审段或缺外部依据都在任何写盘前失败,三件全部字节不变。"""
        td_no_review = read_fixture("spec-td-readme.md").replace("## 复审 (Review)\n", "")
        cases = (
            (
                "missing-downstream-review",
                spec_files(
                    **{
                        TD_REL: read_fixture("spec-td-readme.md"),
                        TC_REL: td_no_review,
                    }
                ),
                "下游制品 " + TC_REL,
            ),
            (
                "missing-external",
                spec_files(
                    **{
                        TD_REL: read_fixture("spec-td-readme.md"),
                        TC_REL: read_fixture("retire-test-case.md"),
                    }
                ),
                "external:",
            ),
        )
        for name, files, expected in cases:
            with self.subTest(case=name):
                repo = make_repo(self.base / name, files)
                before = self._digests(repo, (PRD_REL, TD_REL, TC_REL))
                if name == "missing-external":
                    result = run_cli(
                        repo,
                        "advance",
                        PRD_REL,
                        "--to",
                        "Deprecated",
                        "--actor",
                        RETIRE_ACTOR,
                    )
                else:
                    result = self._retire(repo)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(expected, result.stdout + result.stderr)
                self.assertEqual(self._digests(repo, (PRD_REL, TD_REL, TC_REL)), before)
                self.assertEqual(control_files(repo), [])

    def test_dry_run_lists_target_and_all_cascade_writes_without_writing(self) -> None:
        """dry-run 的计划列出目标、TD、TC;所有文件与目录保持原样。"""
        repo = self._repo(
            spec_files(
                **{
                    TD_REL: read_fixture("spec-td-readme.md"),
                    TC_REL: read_fixture("retire-test-case.md"),
                }
            )
        )
        before = self._digests(repo, (PRD_REL, TD_REL, TC_REL))
        before_files = sorted(path.relative_to(repo).as_posix() for path in repo.rglob("*") if path.is_file())

        result = self._retire(repo, "--dry-run")

        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertIn("计划(未写任何文件)", out)
        for rel in (PRD_REL, TD_ARTIFACT_REL, TC_REL):
            self.assertIn(f"制品: {rel}", out, f"dry-run 计划漏列 {rel}")
        self.assertNotIn("已推进", out)
        self.assertEqual(self._digests(repo, (PRD_REL, TD_REL, TC_REL)), before)
        self.assertEqual(
            sorted(path.relative_to(repo).as_posix() for path in repo.rglob("*") if path.is_file()),
            before_files,
        )

    def _advance_in_process(self, repo: Path) -> tuple[int, str]:
        args = SimpleNamespace(
            artifact=PRD_REL,
            to="Deprecated",
            actor=RETIRE_ACTOR,
            external=EXTERNAL_REF,
            dry_run=False,
        )
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = commands.cmd_advance(repo, args)
        return code, out.getvalue() + err.getvalue()

    def test_snapshot_drift_in_target_or_downstream_writes_nothing(self) -> None:
        """校验期间目标或下游入口变改 ⇒ 快照漂移、退出 1,提前写入的任何文件都不变。"""
        for drift_rel, expected_label in (
            (PRD_REL, f"目标制品 {PRD_REL}"),
            (TD_REL, f"级联决策输入 {TD_ARTIFACT_REL}"),
        ):
            with self.subTest(drift=drift_rel):
                repo = make_repo(
                    self.base / ("drift-" + ("target" if drift_rel == PRD_REL else "downstream")),
                    spec_files(
                        **{
                            TD_REL: read_fixture("spec-td-readme.md"),
                            TC_REL: read_fixture("retire-test-case.md"),
                        }
                    ),
                )
                real = commands.evaluate_layer
                calls = {"count": 0}

                def drift(*args, **kwargs):
                    if calls["count"] == 0:
                        path = repo / drift_rel
                        path.write_text(path.read_text(encoding="utf-8") + "\n<!-- injected drift -->\n", encoding="utf-8")
                    calls["count"] += 1
                    return real(*args, **kwargs)

                with mock.patch.object(commands, "evaluate_layer", side_effect=drift):
                    code, text = self._advance_in_process(repo)

                self.assertGreaterEqual(calls["count"], 1)
                self.assertEqual(code, 1, text)
                self.assertIn("快照漂移", text)
                self.assertIn(expected_label, text)
                # 注入的变更是唯一例外;其余文件必须保持进入命令时的原始字节。
                for rel in (PRD_REL, TD_REL, TC_REL):
                    original = read_fixture("spec-td-readme.md") if rel == TD_REL else (
                        read_fixture("retire-test-case.md") if rel == TC_REL else read_fixture("spec-prd.md")
                    )
                    actual = (repo / rel).read_text(encoding="utf-8")
                    if rel == drift_rel:
                        self.assertEqual(actual, original + "\n<!-- injected drift -->\n")
                    else:
                        self.assertEqual(actual, original, f"漂移拒绝后 {rel} 必须零改动")
                self.assertNotIn("已推进", text)
                self.assertEqual(control_files(repo), [])

    def test_implemented_advance_is_still_not_a_cascade(self) -> None:
        """普通 Implemented 只推进规格双件,同 topic 的 Ready Test Case 不被改写。"""
        repo = self._repo(
            spec_files(
                **{
                    TD_REL: read_fixture("spec-td-readme.md"),
                    TC_REL: read_fixture("retire-test-case.md"),
                }
            )
        )
        tc_before = sha256_of(repo / TC_REL)

        result = run_cli(repo, "advance", PRD_REL, "--to", "Implemented", "--external", EXTERNAL_REF)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for rel, entry in ((PRD_REL, PRD_REL), (TD_ARTIFACT_REL, TD_REL)):
            status = commands.parse_status((repo / entry).read_text(encoding="utf-8"), rel)
            self.assertEqual(status.state, "Implemented", rel)
            self.assertIn(RETIRE_BASIS, status.basis or "", rel)
        self.assertEqual(sha256_of(repo / TC_REL), tc_before, "Implemented 推进不得级联 Test Case")
        self.assertEqual(commands.parse_status((repo / TC_REL).read_text(encoding="utf-8"), TC_REL).state, "Ready")


class AdvanceStatusMirrorTests(unittest.TestCase):
    """Test Case 推进时,状态块与元信息表状态镜像必须一起更新。"""

    KEY_POINTS_REL = f"test_cases/2026-11-22/{TOPIC}-key-points.md"
    KEY_POINTS = "# spec-demo 要点\n\n## 业务背景\n\n镜像同步。\n\n## 核心测试点\n\n- 状态同步。\n"
    README = "# 镜像测试仓\n\n<!-- prd-stats:begin -->\n<!-- prd-stats:end -->\n"
    # schema/test_case.md §状态机约定 的规范说明表(按真实用例把 {topic} 落成 spec-demo)。
    # 普通表头不是元信息镜像。
    STATUS_MACHINE_TABLE = (
        "| 状态 | 含义 | 校验约束 |\n"
        "|------|------|----------|\n"
        "| **Draft** | 初稿, 内容可能不全 | 无(评审四行可留空) |\n"
        "| **Ready** | 内容完整, 评审通过 | 必须伴生 `spec-demo-key-points.md`; `## 复审 (Review)` 四行已签署 |\n"
        "| **Implemented** | 用例已实际执行过 | 必须伴生 `spec-demo-key-points.md`; 需外部事实依据 |\n"
        "| **Deprecated** | 已废弃, 不再维护 | 无; 上游 `Deprecated` 时**级联**转入 |\n"
    )

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def _run_tool(self, script: str, *args: str) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / script), *args],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def _with_status_machine_table(self, tc: str) -> str:
        anchor = "上游转为 Deprecated 时,本用例文件一并 Deprecated。\n"
        self.assertIn(anchor, tc)
        return tc.replace(anchor, anchor + "\n" + self.STATUS_MACHINE_TABLE, 1)

    def _assert_canonical_state(self, repo: Path, rel: str, expected: str) -> None:
        """运行时读取器、门禁读取器、统计读取器与两条真实 CLI 都看见同一状态。"""
        path = repo / rel
        text = path.read_text(encoding="utf-8")
        lines = text.split("\n")
        self.assertEqual(artifacts.parse_status(text, rel).state, expected)
        self.assertEqual(artifacts.read_table_fields(lines, rel)["状态"].value, expected)
        self.assertEqual(SCHEMA_READER.read_meta(lines, "状态"), expected)
        self.assertEqual(STATS_READER.read_meta_state(path), expected)

        schema = self._run_tool(
            "check-md-schema.py", "--json", "--root", str(repo), rel
        )
        self.assertEqual(schema.returncode, 0, schema.stdout + schema.stderr)

        stats = self._run_tool("sync-stats.py", "--json", "--root", str(repo))
        self.assertEqual(stats.returncode, 0, stats.stdout + stats.stderr)
        self.assertEqual(json.loads(stats.stdout)["status"], "pass")
        rendered = (repo / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"| 可选独立 | Test Case | 1 | {expected} 1 |", rendered)

        checked = self._run_tool(
            "sync-stats.py", "--json", "--check", "--root", str(repo)
        )
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        payload = json.loads(checked.stdout)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["counts"]["test"], 1)

    def test_status_mirror_changes_only_the_status_cell_and_is_idempotent(self) -> None:
        original = (
            "# Test Case: demo\n\n"
            "| 字段 | 值 | 必填 | 说明 |\n"
            "|------|-----|------|------|\n"
            "| **主题** | demo | ✓ | 保持 |\n"
            "| **状态** |  Ready  | ✓ | 与状态块同步 |\n"
            "| **用例总数** | 1 | ✓ | 保持 |\n"
        )
        once = artifacts.apply_status_mirror(original, "Deprecated")
        self.assertEqual(
            once,
            original.replace(
                "| **状态** |  Ready  |", "| **状态** |  Deprecated  |"
            ),
        )
        self.assertEqual(
            artifacts.apply_status_mirror(once, "Deprecated"), once, "重复写入必须幂等"
        )
        with self.assertRaisesRegex(ValueError, "无法同步状态镜像"):
            artifacts.apply_status_mirror("| **主题** | demo |\n", "Ready")

    def test_real_style_test_case_advance_leaves_plain_status_machine_table_untouched(self) -> None:
        tc_before = self._with_status_machine_table(read_fixture("retire-test-case.md"))
        tc_before = set_state(tc_before, "Draft", "criteria:TC-SEC-OVERVIEW")
        draft_row = "| **状态** | Draft | ✓ | 与状态块同步 |"
        ready_row = "| **状态** | Ready | ✓ | 与状态块同步 |"
        tc_before = tc_before.replace(
            "| **状态** | Ready | ✓ | 与状态块同步 |", draft_row, 1
        )
        self.assertIn(self.STATUS_MACHINE_TABLE, tc_before)

        mirrored = artifacts.apply_status_mirror(tc_before, "Ready")
        self.assertEqual(mirrored, tc_before.replace(draft_row, ready_row, 1))
        self.assertIn(self.STATUS_MACHINE_TABLE, mirrored)
        self.assertEqual(
            artifacts.apply_status_mirror(mirrored, "Ready"), mirrored, "重复写入必须幂等"
        )

        repo = make_repo(
            self.base,
            spec_files(
                **{
                    TC_REL: tc_before,
                    self.KEY_POINTS_REL: self.KEY_POINTS,
                    "README.md": self.README,
                }
            ),
        )
        result = run_cli(
            repo, "advance", TC_REL, "--to", "Ready", "--actor", "agent:tc-author"
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self._assert_canonical_state(repo, TC_REL, "Ready")
        tc_after = (repo / TC_REL).read_text(encoding="utf-8")
        self.assertIn(self.STATUS_MACHINE_TABLE, tc_after, "说明表的表头、分隔行和状态含义行必须原样保留")
        expected = tc_before.replace(draft_row, ready_row, 1).split("\n")
        actual = tc_after.split("\n")
        self.assertEqual(len(actual), len(expected))
        for before_line, after_line in zip(expected, actual):
            if before_line != after_line:
                self.assertTrue(
                    before_line.startswith("> **状态") and after_line.startswith("> **状态"),
                    f"除状态块与粗体元信息状态值外不得改行: {before_line!r} -> {after_line!r}",
                )

    def test_direct_test_case_advance_to_ready_syncs_table_for_schema_and_stats(self) -> None:
        tc_before = read_fixture("retire-test-case.md")
        tc_before = set_state(tc_before, "Draft", "criteria:TC-SEC-OVERVIEW")
        tc_before = tc_before.replace("| **状态** | Ready |", "| **状态** | Draft |", 1)
        self.assertIn("> **状态**: Draft", tc_before)
        self.assertIn("| **状态** | Draft | ✓ | 与状态块同步 |", tc_before)
        repo = make_repo(
            self.base,
            spec_files(
                **{
                    TC_REL: tc_before,
                    self.KEY_POINTS_REL: self.KEY_POINTS,
                    "README.md": self.README,
                }
            ),
        )

        result = run_cli(
            repo,
            "advance",
            TC_REL,
            "--to",
            "Ready",
            "--actor",
            "agent:tc-author",
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self._assert_canonical_state(repo, TC_REL, "Ready")
        tc_after = (repo / TC_REL).read_text(encoding="utf-8")
        self.assertIn("| **状态** | Ready | ✓ | 与状态块同步 |", tc_after)
        self.assertIn("> **评审人**: qa-owner", tc_after, "原有复审署名不得被改写")

    def test_prd_to_td_to_test_case_cascade_syncs_table_for_schema_and_stats(self) -> None:
        repo = make_repo(
            self.base,
            spec_files(
                **{
                    TD_REL: read_fixture("spec-td-readme.md"),
                    TC_REL: read_fixture("retire-test-case.md"),
                    "README.md": self.README,
                }
            ),
        )
        tc_before = (repo / TC_REL).read_text(encoding="utf-8")
        self.assertIn("| **状态** | Ready | ✓ | 与状态块同步 |", tc_before)

        result = run_cli(
            repo,
            "advance",
            PRD_REL,
            "--to",
            "Deprecated",
            "--actor",
            RETIRE_ACTOR,
            "--external",
            EXTERNAL_REF,
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self._assert_canonical_state(repo, TC_REL, "Deprecated")
        tc_after = (repo / TC_REL).read_text(encoding="utf-8")
        self.assertIn("| **状态** | Deprecated | ✓ | 与状态块同步 |", tc_after)
        self.assertIn("> **评审人**: qa-owner", tc_after, "原有复审署名不得被改写")
        other_rows_before = [
            line for line in tc_before.split("\n")
            if line.startswith("|") and "**状态**" not in line
        ]
        other_rows_after = [
            line for line in tc_after.split("\n")
            if line.startswith("|") and "**状态**" not in line
        ]
        self.assertEqual(other_rows_after, other_rows_before, "状态行之外的表格必须逐字保留")
        for entry in (PRD_REL, TD_REL):
            self.assertNotIn("| **状态** |", (repo / entry).read_text(encoding="utf-8"))

    def test_missing_status_mirror_fails_closed_with_zero_writes(self) -> None:
        tc_without_mirror = "\n".join(
            line
            for line in read_fixture("retire-test-case.md").split("\n")
            if not line.startswith("| **状态** |")
        )
        for name, files, args, unchanged in (
            (
                "direct-target",
                {TC_REL: tc_without_mirror},
                ("advance", TC_REL, "--to", "Ready", "--actor", "agent:tc-author"),
                (TC_REL,),
            ),
            (
                "direct-empty-review-simulation",
                {
                    PRD_REL: read_fixture("spec-prd.md"),
                    TD_REL: read_fixture("spec-td-readme.md"),
                    TC_REL: clear_review(tc_without_mirror),
                },
                ("advance", TC_REL, "--to", "Ready", "--actor", "agent:tc-author"),
                (PRD_REL, TD_REL, TC_REL),
            ),
            (
                "cascade-downstream",
                spec_files(
                    **{
                        TD_REL: read_fixture("spec-td-readme.md"),
                        TC_REL: tc_without_mirror,
                    }
                ),
                (
                    "advance",
                    PRD_REL,
                    "--to",
                    "Deprecated",
                    "--actor",
                    RETIRE_ACTOR,
                    "--external",
                    EXTERNAL_REF,
                ),
                (PRD_REL, TD_REL, TC_REL),
            ),
        ):
            with self.subTest(case=name):
                repo = make_repo(self.base / name, files)
                before = {rel: sha256_of(repo / rel) for rel in unchanged}
                absent_before = sorted(
                    path.relative_to(repo).as_posix() for path in repo.rglob("*") if path.is_file()
                )

                result = run_cli(repo, *args)

                out = result.stdout + result.stderr
                self.assertEqual(result.returncode, 1, out)
                self.assertIn(TC_REL, out)
                self.assertIn("无法同步状态镜像", out)
                self.assertNotIn("已推进", out)
                self.assertEqual(
                    {rel: sha256_of(repo / rel) for rel in unchanged}, before, "失败必须零写入"
                )
                self.assertEqual(
                    sorted(path.relative_to(repo).as_posix() for path in repo.rglob("*") if path.is_file()),
                    absent_before,
                )

    def test_plain_status_machine_header_alone_is_not_a_mirror_and_fails_closed(self) -> None:
        tc_plain_only = "\n".join(
            line
            for line in read_fixture("retire-test-case.md").split("\n")
            if not line.startswith("| **状态** |")
        )
        tc_plain_only = self._with_status_machine_table(tc_plain_only)
        self.assertIn("| 状态 | 含义 | 校验约束 |", tc_plain_only)
        self.assertNotIn("| **状态** |", tc_plain_only)
        with self.assertRaisesRegex(ValueError, "缺少.*无法同步状态镜像"):
            artifacts.apply_status_mirror(tc_plain_only, "Ready")

        repo = make_repo(
            self.base,
            spec_files(
                **{
                    TC_REL: tc_plain_only,
                    self.KEY_POINTS_REL: self.KEY_POINTS,
                    "README.md": self.README,
                }
            ),
        )
        before = {
            path.relative_to(repo).as_posix(): sha256_of(path)
            for path in repo.rglob("*")
            if path.is_file()
        }
        result = run_cli(
            repo, "advance", TC_REL, "--to", "Ready", "--actor", "agent:tc-author"
        )

        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn(TC_REL, out)
        self.assertIn("无法同步状态镜像", out)
        self.assertNotIn("已推进", out)
        after = {
            path.relative_to(repo).as_posix(): sha256_of(path)
            for path in repo.rglob("*")
            if path.is_file()
        }
        self.assertEqual(after, before, "失败必须零写入,也不得新增或删除文件")

    def test_duplicate_bold_status_mirrors_fail_closed_with_zero_writes(self) -> None:
        tc_single = set_state(
            read_fixture("retire-test-case.md"), "Draft", "criteria:TC-SEC-OVERVIEW"
        ).replace("| **状态** | Ready | ✓ | 与状态块同步 |", "| **状态** | Draft | ✓ | 与状态块同步 |", 1)
        draft_row = "| **状态** | Draft | ✓ | 与状态块同步 |"
        tc_duplicate = tc_single.replace(draft_row, draft_row + "\n" + draft_row, 1)
        self.assertEqual(tc_duplicate.count(draft_row), 2)
        with self.assertRaisesRegex(ValueError, "出现 2 行.*无法同步状态镜像"):
            artifacts.apply_status_mirror(tc_duplicate, "Ready")

        repo = make_repo(
            self.base,
            spec_files(
                **{
                    TC_REL: tc_duplicate,
                    self.KEY_POINTS_REL: self.KEY_POINTS,
                    "README.md": self.README,
                }
            ),
        )
        before = {
            path.relative_to(repo).as_posix(): sha256_of(path)
            for path in repo.rglob("*")
            if path.is_file()
        }
        result = run_cli(
            repo, "advance", TC_REL, "--to", "Ready", "--actor", "agent:tc-author"
        )

        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, out)
        self.assertIn(TC_REL, out)
        self.assertIn("出现 2 行", out)
        self.assertIn("无法同步状态镜像", out)
        self.assertNotIn("已推进", out)
        after = {
            path.relative_to(repo).as_posix(): sha256_of(path)
            for path in repo.rglob("*")
            if path.is_file()
        }
        self.assertEqual(after, before, "失败必须零写入,也不得新增或删除文件")


class RetiredPlanActivePathGuardTests(unittest.TestCase):
    """P0:现行层路径不能替带旧 Plan 模板标记的文档洗白。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_infer_layer_rejects_retired_plan_markers_on_active_paths(self) -> None:
        active_paths = (
            PRD_REL,
            TD_REL,
            TC_REL,
        )
        markers = (
            "## 变更索引",
            "## 变更清单",
            "## TDD 执行流程",
            "## 跨文件引用对账",
            "## 脚本类验证项",
            "# Plan: 遗留方案",
            "### Change #1: 遗留变更",
        )
        for rel in active_paths:
            for marker in markers:
                with self.subTest(rel=rel, marker=marker):
                    with self.assertRaises(commands.UsageError) as caught:
                        commands._infer_layer(rel, f"# 遗留制品\n\n{marker}\n\n正文\n")
                    self.assertIn("Plan 层已退役", str(caught.exception))

    def test_discovered_plan_shaped_doc_under_active_path_fails_closed(self) -> None:
        cases = (
            (PRD_REL, "spec-prd.md", "## 变更清单"),
            (TD_REL, "spec-td-readme.md", "## 跨文件引用对账"),
            (TC_REL, "retire-test-case.md", "## TDD 执行流程"),
        )
        for index, (rel, fixture, marker) in enumerate(cases):
            with self.subTest(rel=rel, marker=marker):
                repo = make_repo(
                    self.base / str(index),
                    {rel: read_fixture(fixture) + f"\n{marker}\n\n- 遗留条目\n"},
                )
                for args in (("scan", "--json"), ("criteria", rel)):
                    with self.subTest(command=args[0]):
                        result = run_cli(repo, *args)
                        out = result.stdout + result.stderr
                        self.assertEqual(result.returncode, 2, out)
                        self.assertIn("Plan 层已退役", out)
                        self.assertIn(rel, out)

    def test_legitimate_active_specs_and_historical_prose_are_not_rejected(self) -> None:
        for fixture in ("spec-prd.md", "spec-td-readme.md", "retire-test-case.md"):
            with self.subTest(fixture=fixture):
                self.assertIsNone(artifacts.retired_plan_marker(read_fixture(fixture)))
        prose = read_fixture("spec-prd.md") + (
            "\n\n迁移说明:旧模板的 `## 变更清单` 或 `# Plan:` 标题只是历史引用,本文不是 Plan。\n"
        )
        self.assertIsNone(artifacts.retired_plan_marker(prose))
        self.assertEqual(commands._infer_layer(PRD_REL, prose), "prd")
        self.assertEqual(commands._infer_layer(TD_REL, prose), "td")
        self.assertEqual(commands._infer_layer(TC_REL, prose), "test-case")
        # 现行 TD 可以用「验证用例」等通用段落承载关联场景,不能误判为旧 Plan。
        active_td = read_fixture("spec-td-readme.md") + (
            "\n\n## 验证用例\n\n### V-1: 正常路径\n\n**场景**: S-1\n"
        )
        self.assertIsNone(artifacts.retired_plan_marker(active_td))
        self.assertEqual(commands._infer_layer(TD_REL, active_td), "td")


if __name__ == "__main__":
    unittest.main()
