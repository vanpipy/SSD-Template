"""Round 10 · Lane-C 补丁:一格多路径写集在三处口径一致(契约 S-13 / REQ-4)。

判别点(每条都能在行为被改坏时变红):

1. 变更索引一格里写多个路径 ⇒ `task scan --json` 的 `write_set` 被**逐个切开**;
2. `task brief --json` 的写集与 scan 的**逐字相等**(含被切开的每一个路径);
3. 该任务的写集按形态归一(`{标识}/x` → `标识:x`)后**逐字出现在**
   `task verify --json` 的 `allowed_write_sets` 里。

用例把「一格多路径」的示例扩成 `a.py, b.py, {B}/src/x.py`:
纯路径两项验证「逐字相等」,带仓标识的一项验证「归一形态」这条子句。

只依赖仓内既有夹具(`_support.make_repo` / `run_cli`);不写仓内任何文件。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from _support import make_repo, run_cli  # noqa: E402

PLAN_REL = "plan/2026-11-29-split/split.md"

PLAN_TEXT = """# 计划:一格多路径写集

> **状态**: Ready
> **状态主体**: agent:plan-author
> **状态时间**: 2026-11-29T03:00:00+08:00
> **状态依据**: criteria:PLAN-SECTIONS

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|----------|------|----------|------|------|
| 1 | a.py, b.py, {B}/src/x.py | 新增 | KD-1 | V-1 | 🔄 进行中 |

## 变更清单 (Changes)

### Change #1: `a.py, b.py, {B}/src/x.py`
**遵循决策**: KD-1
**变更描述**: 一个变更格子里写多个路径。
**策略约束**: 只写这三个路径。
**验证**: V-1

## 验证用例 (Verification)

### V-1: 一格多路径的写集在三处口径一致
**场景**: 变更索引的一格里写多个路径。
**Given**: 变更索引第 1 行的文件路径列有多个路径。
**When**: 扫任务、看 brief、核验写集。
**Then**: 三处口径一致。

- **覆盖变更**: Change #1

## 复审 (Review)

> **评审人**: agent:plan-author
> **评审日期**: 2026-11-29
> **评审结论**: 通过
> **评审方式**: 自动判据
"""


def _normalize(spec_text: str) -> str:
    """判据侧的归一规则:`{标识}/x` → `标识:x`;其余原样。"""
    text = (spec_text or "").strip()
    if text.startswith("{") and "}" in text:
        repo_id, _, rest = text[1:].partition("}")
        rest = rest.lstrip("/")
        if repo_id and rest:
            return f"{repo_id}:{rest}"
    return text


def _write_set_from_brief(brief_text: str) -> list[str]:
    """从 brief 正文里取出「允许写」那一段的条目(逐字)。"""
    lines = brief_text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if "允许写" in line:
            start = index + 1
            break
    if start is None:
        raise AssertionError("brief 正文里没有「允许写」段")
    while start < len(lines) and not lines[start].strip():
        start += 1
    items: list[str] = []
    for line in lines[start:]:
        if not line.startswith("- "):
            break
        items.append(line[2:].strip())
    return items


class WriteSetSplitConsistencyTests(unittest.TestCase):
    """一格多路径 ⇒ scan / brief / verify 三处口径一致。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lane-c-split-")
        self.addCleanup(self._tmp.cleanup)
        self.repo = make_repo(Path(self._tmp.name), files={PLAN_REL: PLAN_TEXT})

    def test_scan_splits_the_multi_path_cell(self) -> None:
        completed = run_cli(self.repo, "task", "scan", "--plan", PLAN_REL, "--json")
        self.assertEqual(0, completed.returncode, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(1, len(payload["tasks"]))
        self.assertEqual(
            ["a.py", "b.py", "{B}/src/x.py"], payload["tasks"][0]["write_set"]
        )

    def test_brief_write_set_is_verbatim_equal_to_the_scan_write_set(self) -> None:
        scan = run_cli(self.repo, "task", "scan", "--plan", PLAN_REL, "--json")
        self.assertEqual(0, scan.returncode, scan.stderr)
        scan_payload = json.loads(scan.stdout)
        task = scan_payload["tasks"][0]
        brief = run_cli(self.repo, "task", "brief", PLAN_REL, task["task_id"], "--json")
        self.assertEqual(0, brief.returncode, brief.stderr)
        brief_payload = json.loads(brief.stdout)
        self.assertEqual(
            task["write_set"],
            _write_set_from_brief(brief_payload["brief"]),
            "brief 的写集与 scan 的写集不逐字相等",
        )

    def test_normalized_write_set_appears_verbatim_in_verify(self) -> None:
        scan = run_cli(self.repo, "task", "scan", "--plan", PLAN_REL, "--json")
        self.assertEqual(0, scan.returncode, scan.stderr)
        write_set = json.loads(scan.stdout)["tasks"][0]["write_set"]
        verify = run_cli(self.repo, "task", "verify", "--plan", PLAN_REL, "--json")
        self.assertEqual(0, verify.returncode, verify.stderr)
        allowed = json.loads(verify.stdout)["allowed_write_sets"]
        for item in write_set:
            self.assertIn(
                _normalize(item),
                allowed,
                f"归一后的写集条目 {_normalize(item)!r} 没逐字出现在 allowed_write_sets 里",
            )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
