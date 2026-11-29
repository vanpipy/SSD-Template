# -*- coding: utf-8 -*-
"""Round 6 · task-23(R6-3):「Plan 制品可验」的仓内常驻集成测试。

被测行为 —— `ssdctl task advance --to Done` 的三合取前置检查(契约 §6.11):
机器腿 ∩ 人工腿 ∩ 越界腿,必须在**真实 Plan 制品**上端到端可判、拒绝时**逐条指名**,
并且通过时**只改任务表的「状态」一格**。

做法:把整仓(含 `.git`)复制到 `tempfile` 临时目录下的副本,所有 CLI 调用都在**副本**里
跑(cwd = 副本根),仓内零污染。副本工作流顺序(顺序决定越界腿的基线):

    ① 复制整仓 → ② 用 `apply_task_state` 把目标任务状态格复位为 Todo
    → ③ 改复审段(人工署名 + 载体行)→ ④ `--to Doing`(记 attempt + 基线脏文件集)
    → ⑤ `--to Done`

改制品必须发生在 `--to Doing` **之前**,否则越界腿会把「改了制品」算成越界。

用例清单:
  T1  人工腿红(agent 署名)⇒ 拒绝 + 逐条指名未签署用例(且只指名应签的那几条)+ 状态格未被写
  T1b 覆盖边 ≠ 归属边:V-12 覆盖 Change #1 但不归属它 ⇒ 不得被指名
  T2  只缺第②项(人工署名、无载体)⇒ 拒绝且人工腿只剩第②项
  T3  人工腿齐(人工署名 + 一行载体)⇒ 人工腿问题清零
  T4  Done 成功且只改状态格一格
  T5  区分力:在 T3 的副本上删掉那一行载体 ⇒ 必须重新被拒并指名 V-1
  T5b 越界腿:改动不在写集内的**被跟踪**文件 ⇒ 拒绝并指名该文件
  T6  零污染:本类跑完后仓内 `git status --porcelain` 与类开始时逐字一致

口径更正留证(2026-11-28,派单更正):先前口头下达的「Change #1 的应签集合 = {V-1, V-5}」
是**错的** —— 那条用例的 `**覆盖变更**` 区间(旧制品 `:378`,`Change #1 ~ Change #4 与
Change #12`)是**覆盖边**(触及);它的 `**断言归属**` 只有 `Change #12`,那才是**归属边**
(这条断言由谁负责)。应签集合按**归属边**派生(契约 §6.13「三条边互不替代」)⇒
Change #1 只应签 V-1,只需一行载体。
活仓制品后来改成 `V-n` ⇔ `Change #n` 一一对应(12 个用例 / 12 个 Change),纯覆盖的
那一条随之换成 **V-12**:`**覆盖变更**` 是 `Change #1 ~ Change #4 与 Change #12`
(制品 `:486`),`**断言归属**` 只有 `Change #12`(制品 `:481`)。
仓内解析器实测 `parse_assertion_ownership`:
owners = {V-1:(1,), V-2:(2,), …, V-12:(12,)},应签对共 12 个
(每个 Change 恰好 1 条)。本文件的 T1b 就是这条口径的可执行留证。

已知环境限制(既有性质,非本轮引入;实测原文见本轮验收报告):
  当前仓里 `plan/` 等目录**未被 git 跟踪** ⇒ `git status --porcelain` 按**目录**报一行
  ⇒ 越界腿对 `plan/` 内的改动**不可见**。本测试的越界腿用例因此只动**被跟踪**文件。
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# 不在仓里落 `__pycache__`(本文件会 import 仓内的 `scripts/lib/artifacts.py`)。
sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
PLAN_REL = "plan/2026-11-22-layer-checklist/layer-checklist.md"
TASK_ID = "T-2026-11-22-layer-checklist-1"
ROW_NO = 1
#: 目标行的目标文件(与 `_pick_clean_tracked_file` 的写集口径一致)。
ROW_TARGET = "schema/prd-checklist.md"

# 复审段的署名行与人工腿第②项的签名载体行(形态冻结,见 R6-1 / R6-2)。
AGENT_REVIEWER = "> **评审人**: agent:plan-author"
HUMAN_REVIEWER = "> **评审人**: human:tester"
REVIEWER_PREFIX = "> **评审人**:"
CARRIER_V1 = "> **已签断言归属**: Change #1 <- V-1"

# 冻结文案(按子串断言,不锁死整行)。
MSG_UNSIGNED_V1 = "Change #1 的单元用例断言未签署 V-1"
MSG_UNSIGNED_V12 = "Change #1 的单元用例断言未签署 V-12"
MSG_NOT_HUMAN = "不是人工署名"
RE_UNSIGNED_CASE = re.compile(r"单元用例断言未签署\s+(V-\d+)")


# --------------------------------------------------------------------------- 工具


def _git_status(root: Path) -> str:
    """`git status --porcelain` 的原文(未跟踪目录按目录报一行)。"""
    proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.stdout or ""


def _git_tracked(root: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return [line for line in (proc.stdout or "").splitlines() if line.strip()]


def _copy_repo(dest: Path) -> None:
    """复制整仓(含 `.git`);用 copyfile 避免把 git object 的只读属性带过来。"""
    shutil.copytree(
        REPO_ROOT,
        dest,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        copy_function=shutil.copyfile,
    )


def _remove_tree(path: Path) -> None:
    """删临时目录;只读文件先放开权限(Windows 上 rmtree 会因只读属性失败)。"""

    def _onexc(func, target, exc):  # noqa: ANN001 — shutil 的回调签名
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except Exception:  # noqa: BLE001 — 清理失败不掩盖测试结论
            pass

    if not path.exists():
        return
    try:
        shutil.rmtree(path, onexc=_onexc)
    except TypeError:  # Python < 3.12 只有 onerror
        shutil.rmtree(path, onerror=_onexc)


def _read(path: Path) -> str:
    """按字节读(保留原始换行,LF/CRLF 都不被改写)。"""
    return path.read_bytes().decode("utf-8")


def _write(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def _norm(text: str) -> str:
    """换行归一(Windows 上 `write_text` 会把 LF 转成 CRLF,比较时先归一)。"""
    return text.replace("\r\n", "\n")


def _run_cli(root: Path, *args: str) -> tuple[int, str]:
    """跑 `python scripts/ssdctl.py <args>`(cwd = root),返回 (退出码, stdout+stderr)。"""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "scripts/ssdctl.py", *args],
        cwd=str(root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _load_artifacts(root: Path):
    """加载副本里的 `scripts/lib/artifacts.py`(状态格唯一写者)。"""
    path = root / "scripts" / "lib" / "artifacts.py"
    name = "_ssdctl_artifacts_under_test"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    # 必须先登记进 sys.modules:`@dataclass` 解析类型时会回查
    # `sys.modules[cls.__module__]`,未登记会抛 AttributeError(NoneType.__dict__)。
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _task_row_line(text: str, row_no: int) -> str:
    """取任务表里第 `row_no` 行的整行原文(按表头定位,不用猜行号)。"""
    lines = text.splitlines()
    header = None
    for index, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and cells[0] == "#" and "文件路径" in cells and "状态" in cells:
            header = index
            break
    if header is None:
        raise AssertionError("制品里找不到任务表表头")
    for line in lines[header + 1 :]:
        if not line.startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and cells[0] == str(row_no):
            return line
    raise AssertionError(f"任务表里找不到第 {row_no} 行")


def _owner_cases(text: str, change_no: int) -> tuple[str, ...]:
    """按制品里的 `**断言归属**: Change #n..#m` 声明(归属边)派生出该 Change 的应签用例集。

    这是 R6-1 的口径:应签集合由 `**断言归属**:` 声明机器派生;`**覆盖变更**`(覆盖边)
    不参与。派生不出来时抛 AssertionError,让用例失败并说明,而不是静默跳过。
    """
    cases: list[str] = []
    current: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            match = re.search(r"V-\d+", stripped)
            current = match.group(0) if match else None
            continue
        if current is None or "**断言归属**" not in line:
            continue
        payload = line.split(":", 1)[1] if ":" in line else ""
        numbers: list[int] = []
        for match in re.finditer(r"Change\s*#(\d+)\s*(?:\.\.\s*#?(\d+))?", payload):
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else start
            numbers.extend(range(start, end + 1))
        if change_no in numbers:
            cases.append(current)
    if not cases:
        raise AssertionError(
            f"从制品的 `**断言归属**:` 声明里派不出 Change #{change_no} 的应签用例集"
        )
    return tuple(cases)


# --------------------------------------------------------------------------- 用例


class TaskDoneIntegrationTest(unittest.TestCase):
    """`task advance --to Done` 三合取在真实 Plan 制品上的端到端行为。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls._repo_status_before = _git_status(REPO_ROOT)

    # ---------------------------------------------------------------- 夹具

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp(prefix="ssdctl-done-integration-"))
        self.addCleanup(_remove_tree, self._tmp)
        self.repo = self._tmp / "repo"
        _copy_repo(self.repo)
        self.artifacts = _load_artifacts(self.repo)
        self.plan_path = self.repo / PLAN_REL
        # 不依赖仓内实时状态:副本里把目标任务的状态格复位为 Todo。
        self._write_plan(
            self.artifacts.apply_task_state(self._read_plan(), row_no=ROW_NO, state="Todo")
        )
        # REQ-11(claim 时的存量一致性):模板仓这一行 Plan 的「类型」列写的是 `新增`,
        # 但目标文件 `schema/prd-checklist.md` 在仓里**已经存在**(Round 5/8 已落地)
        # ⇒ 类型列已过期,claim 会被机器腿拒(这正是 REQ-11 要抓的形态)。
        # 副本里把该行的类型列改成 `修改`,让 claim 能继续 —— 三合取腿
        #(机器腿 / 人工腿 / 越界腿)的考法与断言**不变**。
        self._write_plan(self._relax_change_type(self._read_plan()))

    def _read_plan(self) -> str:
        return _read(self.plan_path)

    def _relax_change_type(self, text: str) -> str:
        """把目标行的「类型」列改成 `修改`(理由见 setUp 的注释)。

        只动副本里的**数据**(类型列),不动任何断言;目标行由
        「首格 == 行号」且「文件路径格 == 目标文件」双重定位。
        """
        lines = text.splitlines(keepends=True)
        hits = 0
        for index, line in enumerate(lines):
            if not line.strip().startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) < 6 or cells[0] != str(ROW_NO):
                continue
            if cells[1].strip("`") != ROW_TARGET:
                continue
            cells[2] = "修改"
            newline = "\r\n" if line.endswith("\r\n") else "\n"
            lines[index] = "| " + " | ".join(cells) + " |" + newline
            hits += 1
        if hits != 1:
            raise AssertionError(f"目标行应恰好 1 行,实得 {hits} 行")
        return "".join(lines)

    def _write_plan(self, text: str) -> None:
        _write(self.plan_path, text)

    def _review_block_span(self, text: str) -> tuple[int, int]:
        """复审段(`## 复审 (Review)`)的行区间 [start, end)。"""
        lines = text.splitlines()
        start = None
        for index, line in enumerate(lines):
            if line.strip().startswith("## ") and "复审" in line:
                start = index
                break
        if start is None:
            raise AssertionError("制品里找不到 `## 复审 (Review)` 段")
        end = len(lines)
        for index in range(start + 1, len(lines)):
            if lines[index].strip().startswith("## "):
                end = index
                break
        return start, end

    def _set_reviewer(self, reviewer_line: str) -> None:
        """改复审段的署名行(必须恰好一行命中)。"""
        lines = self._read_plan().splitlines(keepends=True)
        hits = [index for index, line in enumerate(lines) if line.startswith(REVIEWER_PREFIX)]
        if len(hits) != 1:
            raise AssertionError(f"复审段署名行应恰好 1 行,实得 {len(hits)} 行")
        newline = "\r\n" if lines[hits[0]].endswith("\r\n") else "\n"
        lines[hits[0]] = reviewer_line + newline
        self._write_plan("".join(lines))

    def _add_carriers(self, carriers: list[str]) -> None:
        """在复审段末尾追加人工腿第②项的签名载体行。"""
        text = self._read_plan()
        lines = text.splitlines(keepends=True)
        start, end = self._review_block_span(text)
        newline = "\r\n" if (end > start and lines[end - 1].endswith("\r\n")) else "\n"
        insert_at = end
        while insert_at > start and not lines[insert_at - 1].strip():
            insert_at -= 1
        payload = "".join(f"{carrier}{newline}" for carrier in carriers)
        lines.insert(insert_at, payload)
        self._write_plan("".join(lines))

    def _remove_carrier(self, carrier: str) -> None:
        """删掉复审段里的一行载体行(必须命中一行)。"""
        lines = self._read_plan().splitlines(keepends=True)
        hits = [index for index, line in enumerate(lines) if line.strip() == carrier]
        if len(hits) != 1:
            raise AssertionError(f"载体行 {carrier!r} 应恰好命中 1 行,实得 {len(hits)} 行")
        del lines[hits[0]]
        self._write_plan("".join(lines))

    def _advance(self, state: str, evidence: str | None = None) -> tuple[int, str]:
        args = ["task", "advance", PLAN_REL, TASK_ID, "--to", state]
        if evidence is not None:
            args += ["--evidence", evidence]
        return _run_cli(self.repo, *args)

    def _advance_to_doing(self) -> str:
        code, out = self._advance("Doing")
        self.assertEqual(code, 0, f"`--to Doing` 应成功,退出码 {code}:\n{out}")
        return out

    def _advance_to_done(self, evidence: str) -> tuple[int, str]:
        return self._advance("Done", evidence)

    # ---------------------------------------------------------------- 用例

    def test_t1_human_leg_red_names_unsigned_cases(self) -> None:
        """T1 人工腿红:agent 署名 ⇒ 拒绝 + 逐条指名未签署用例 + 状态格未被写。"""
        self._set_reviewer(AGENT_REVIEWER)
        self._advance_to_doing()
        before = self._read_plan()
        code, out = self._advance_to_done("ref:integration-t1")
        self.assertNotEqual(code, 0, f"`--to Done` 应被拒(人工腿红),退出码 {code}:\n{out}")
        expected = _owner_cases(self._read_plan(), ROW_NO)
        self.assertIn(
            MSG_UNSIGNED_V1,
            out,
            f"输出应逐条指名未签署的用例 {MSG_UNSIGNED_V1!r}。实际输出:\n{out}",
        )
        named = tuple(dict.fromkeys(RE_UNSIGNED_CASE.findall(out)))
        self.assertEqual(
            named,
            expected,
            f"被指名的用例集合应等于按归属边派生的应签集合 {expected},实得 {named}。输出:\n{out}",
        )
        after = self._read_plan()
        self.assertEqual(
            after,
            before,
            "拒绝时状态格不得被写;制品应与 `--to Done` 之前逐字一致",
        )
        self.assertNotIn("| Done |", _task_row_line(after, ROW_NO))

    def test_t1b_coverage_edge_is_not_ownership_edge(self) -> None:
        """T1b 覆盖边 ≠ 归属边:V-12 覆盖 Change #1,但不归属它 ⇒ 不得被指名。

        V-12 的 `**覆盖变更**` 区间覆盖 Change #1(覆盖边/触及),而 V-12 的
        `**断言归属**` 只有 `Change #12`(归属边/负责)⇒ 应签集合按归属边派生。
        若实现误用覆盖边,本用例转红。
        """
        self._set_reviewer(AGENT_REVIEWER)
        self._advance_to_doing()
        code, out = self._advance_to_done("ref:integration-t1b")
        self.assertNotEqual(code, 0, f"`--to Done` 应被拒,退出码 {code}:\n{out}")
        self.assertIn(
            MSG_UNSIGNED_V1,
            out,
            f"输出应指名 {MSG_UNSIGNED_V1!r}。实际输出:\n{out}",
        )
        self.assertNotIn(
            MSG_UNSIGNED_V12,
            out,
            f"V-12 只覆盖 Change #1(覆盖边)、不归属它(归属边)⇒ 不得被指名。实际输出:\n{out}",
        )

    def test_t2_only_item_two_missing(self) -> None:
        """T2 只缺第②项:人工署名、无载体 ⇒ 拒绝且人工腿只剩第②项。"""
        self._set_reviewer(HUMAN_REVIEWER)
        self._advance_to_doing()
        code, out = self._advance_to_done("ref:integration-t2")
        self.assertNotEqual(code, 0, f"`--to Done` 应被拒(第②项未签),退出码 {code}:\n{out}")
        self.assertNotIn(
            MSG_NOT_HUMAN,
            out,
            f"人工署名后不应再出现「不是人工署名」。实际输出:\n{out}",
        )
        human_lines = [line for line in out.splitlines() if "人工腿" in line]
        self.assertTrue(human_lines, f"应至少有一条人工腿问题。实际输出:\n{out}")
        for line in human_lines:
            self.assertIn(
                "单元用例断言未签署",
                line,
                f"人工腿应只剩第②项(归属用例断言未签署),实得:\n{line}\n完整输出:\n{out}",
            )

    def test_t3_human_leg_complete(self) -> None:
        """T3 人工腿齐:人工署名 + 一行载体 ⇒ 人工腿问题清零。"""
        self._set_reviewer(HUMAN_REVIEWER)
        self._add_carriers([CARRIER_V1])
        self._advance_to_doing()
        code, out = self._advance_to_done("ref:integration-t3")
        self.assertNotIn(
            "人工腿",
            out,
            f"人工腿齐了 ⇒ 输出里不应再出现「人工腿」。退出码 {code},实际输出:\n{out}",
        )
        if code != 0:
            for line in out.splitlines():
                if line.strip().startswith("- ") and "未绿" in line:
                    self.assertIn(
                        "机器腿",
                        line,
                        f"人工腿清零后只该剩机器腿问题。实际输出:\n{out}",
                    )

    def test_t4_done_succeeds_and_changes_only_state_cell(self) -> None:
        """T4 Done 成功且只改状态格一格(其余字节逐字不变)。"""
        self._set_reviewer(HUMAN_REVIEWER)
        self._add_carriers([CARRIER_V1])
        self._advance_to_doing()
        before = self._read_plan()
        code, out = self._advance_to_done("ref:integration-t4")
        self.assertEqual(code, 0, f"`--to Done` 应成功,退出码 {code}:\n{out}")
        after = self._read_plan()
        expected = self.artifacts.apply_task_state(before, row_no=ROW_NO, state="Done")
        self.assertEqual(
            _norm(after),
            _norm(expected),
            "Done 后制品应恰等于 `apply_task_state(前, row_no=1, state='Done')`",
        )
        before_lines = _norm(before).splitlines()
        after_lines = _norm(after).splitlines()
        self.assertEqual(
            len(before_lines),
            len(after_lines),
            "只改状态格一格 ⇒ 行数不应变化",
        )
        changed = [
            index
            for index, (old, new) in enumerate(zip(before_lines, after_lines))
            if old != new
        ]
        self.assertEqual(
            len(changed),
            1,
            f"只应有 1 行变化,实得 {len(changed)} 行:{changed}",
        )
        row_line = _task_row_line(after, ROW_NO)
        self.assertIn("| Done |", row_line, f"状态格应写成 Done,实得:{row_line}")

    def test_t5_missing_one_carrier_line_is_detected(self) -> None:
        """T5 区分力:在 T3 的副本上删掉那一行载体 ⇒ 必须重新被拒并指名 V-1。

        这一步证明第②项检查不是恒过的 theatre:载体齐全时人工腿清零(T3),
        少一行 ⇒ 立刻重新被拒并逐条指名。
        """
        self._set_reviewer(HUMAN_REVIEWER)
        self._add_carriers([CARRIER_V1])
        self._remove_carrier(CARRIER_V1)
        self._advance_to_doing()
        code, out = self._advance_to_done("ref:integration-t5")
        self.assertNotEqual(
            code,
            0,
            f"删掉载体行 ⇒ 应重新被拒,退出码 {code}:\n{out}",
        )
        self.assertIn(
            MSG_UNSIGNED_V1,
            out,
            f"删掉一行 ⇒ 应指名 {MSG_UNSIGNED_V1!r}。实际输出:\n{out}",
        )

    def test_t5b_out_of_bounds_leg_names_the_file(self) -> None:
        """T5b 越界腿:改动不在写集内的**被跟踪**文件 ⇒ 拒绝并指名该文件。

        说明:`plan/` 等目录未被 git 跟踪 ⇒ `git status --porcelain` 按目录报 ⇒ 越界腿
        对 `plan/` 内的改动不可见(既有性质)。本用例因此改一个**被跟踪**文件。
        """
        self._set_reviewer(HUMAN_REVIEWER)
        self._add_carriers([CARRIER_V1])
        self._advance_to_doing()
        if not _git_tracked(self.repo):
            # 没有 git 上下文(不在 git 仓内 / `git ls-files` 为空)⇒ 本用例的前提不成立
            # ⇒ skip,不得 fail(REQ-7 / F7:拓扑假设,不是逻辑失败)。
            self.skipTest(
                "副本里没有受版本控制的文件(不在 git 仓内 / git ls-files 为空)—— 本用例的前提不成立"
            )
        target = self._pick_clean_tracked_file()
        self.assertIsNotNone(target, "副本里找不到干净的被跟踪文件可用来触发越界腿")
        path = self.repo / target
        _write(path, _read(path) + "\n# 越界腿测试追加的行(integration test)\n")
        code, out = self._advance_to_done("ref:integration-t5b")
        self.assertNotEqual(code, 0, f"越界 ⇒ 应被拒,退出码 {code}:\n{out}")
        self.assertIn(
            "越界腿未绿",
            out,
            f"应报越界腿。实际输出:\n{out}\n副本 git status --porcelain:\n{_git_status(self.repo)}",
        )
        self.assertIn(
            target,
            out,
            f"越界腿应指名越界文件 {target!r}。实际输出:\n{out}",
        )

    def test_t6_repo_worktree_unchanged_by_this_run(self) -> None:
        """T6 零污染:本类跑完后仓内 `git status --porcelain` 与类开始时逐字一致。

        注意:并行 lane 也会改同一个仓,本断言在多人同时改仓时可能因**他人**改动
        而失败;单跑或 CI 下是确定性的。
        """
        before = type(self)._repo_status_before
        after = _git_status(REPO_ROOT)
        if before != after:
            diff = sorted(set(before.splitlines()) ^ set(after.splitlines()))
            raise AssertionError(
                "本测试运行后仓内工作树状态发生变化(零污染被破坏):\n" + "\n".join(diff)
            )

    # ---------------------------------------------------------------- 辅助

    def _pick_clean_tracked_file(self) -> str | None:
        """挑一个副本里**干净**的**被跟踪**文件(不在任何写集内)。"""
        status = _git_status(self.repo)
        dirty = set()
        for line in status.splitlines():
            if len(line) > 3:
                dirty.add(line[3:].strip().strip('"'))
        write_set = {"schema/prd-checklist.md"}
        preference = [
            "scripts/deep-scan.py",
            "scripts/acceptance/run-all-gates.sh",
            "scripts/check-doc-links.py",
            "scripts/check-md-schema.sh",
        ]
        tracked = _git_tracked(self.repo)
        for candidate in preference:
            if candidate in tracked and candidate not in dirty and candidate not in write_set:
                return candidate
        for candidate in tracked:
            if candidate in dirty or candidate in write_set:
                continue
            if candidate.startswith("scripts/tests/") or candidate.startswith("plan/"):
                continue
            return candidate
        return None


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
