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

import json
import tempfile
import unittest
from pathlib import Path

from _support import (
    CRITERIA_FIXTURE,
    REPO_ROOT,
    control_files,
    make_repo,
    read_fixture,
    run_cli,
    sha256_of,
)

from lib import artifacts, criteria, dispatch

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


if __name__ == "__main__":
    unittest.main()
