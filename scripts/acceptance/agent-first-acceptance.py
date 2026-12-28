#!/usr/bin/env python3
"""Lead 自用验收脚本(已入库于 scripts/acceptance/,随仓分发)。

按实施契约 §10 的 A-1..A-13 逐条验收「agent 为主」改造。
用法:
    python scripts/acceptance/agent-first-acceptance.py [--write] [--keep]

    --write  额外对真实仓库执行 sync-stats 写模式并检查 README 漂移
             (会改文件,仅在所有 lane 结束后跑;默认只读)
    --keep   保留临时副本(调试用)

写路径验收不读取业务档案:脚本在临时仓库里生成最小的 Draft PRD、四文件
Tech Design 与可选 Test Case,再由真实的 ssdctl / 门禁命令驱动它们。这样
PRD/TD/Test Case 的判据、写盘和统计可以独立验收,也不会随试点档案归档而失效。

退出码:0 全部通过 / 1 有失败项 / 2 用法错。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

# Windows GBK 控制台会吃掉中文与 ✓ —— 入口一律重配为 UTF-8
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable


def _pick_bash() -> str:
    """优先 Git Bash。PATH 上 Windows 自带的 bash 是 WSL 转发器,不可用。"""
    for cand in (
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
    ):
        if Path(cand).exists():
            return cand
    which = shutil.which("bash")
    if which and "system32" not in which.lower():
        return which
    raise SystemExit("找不到可用的 Git Bash")


BASH = _pick_bash()
GIT = shutil.which("git") or "git"
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}

# 部分 Windows 解释器(Venv 实测)会把 tempfile.gettempdir() 解析到当前仓库,
# 并发运行的验收/单测也可能在根目录留下这些瞬时工作区。复制仓库时一律排除;
# 它们不是项目文件,不应被带进副本(更不能把副本自身再复制一遍)。
_TRANSIENT_ROOT_PREFIXES = ("sddfirst-", "acceptance-rules-", "sdd-counterexample-")

RESULTS: list[tuple[str, bool, str]] = []


def record(check_id: str, ok: bool, detail: str) -> None:
    RESULTS.append((check_id, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {check_id}: {detail}")


def sh(script: str, cwd: Path, timeout: int = 300) -> tuple[int, str]:
    p = subprocess.run(
        [BASH, "-c", script],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=ENV,
        timeout=timeout,
    )
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def py_run(args: list[str], cwd: Path, timeout: int = 300) -> tuple[int, str]:
    p = subprocess.run(
        [PY, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=ENV,
        timeout=timeout,
    )
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _guarded(check_id: str, fn, *args) -> None:
    """单条验收的异常不能吞掉后续检查与最终 RESULT。"""
    before = len(RESULTS)
    try:
        fn(*args)
    except Exception as exc:  # noqa: BLE001 - 验收报告必须收录任意实现异常
        message = f"{type(exc).__name__}: {exc}"
        if len(RESULTS) == before:
            record(check_id, False, f"检查异常: {message}")
        else:
            RESULTS[before:] = [
                (cid, False, f"{detail}; 检查随后异常: {message}")
                for cid, _ok, detail in RESULTS[before:]
            ]


# ---------------------------------------------------------------- A-1 既有门禁
# 门禁清单**从真源派生**(`scripts/lib/commands.py` 的 `GATE_SCRIPTS`)——
# 仓内只有一份清单,验收脚本不再自带一份副本。
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from lib import commands as _commands  # noqa: E402  (必须在 sys.path 调整之后)


def _gate_commands() -> list[tuple[str, str]]:
    """从 `GATE_SCRIPTS` 派生 (显示名, 命令) 列表。

    .sh 用 bash 跑,.py 用当前解释器跑(脚本自己把 `scripts/` 加进 sys.path)。
    """
    derived: list[tuple[str, str]] = []
    for script, gate_args in _commands.GATE_SCRIPTS:
        if script.endswith(".py"):
            command = f'"{PY}" {script}'
        else:
            command = f"bash {script}"
        name = Path(script).name
        if gate_args:
            command += " " + " ".join(gate_args)
            name += " " + " ".join(gate_args)
        derived.append((name, command))
    return derived


GATES = _gate_commands()


def a1_gates(cwd: Path) -> None:
    bad = []
    for name, cmd in GATES:
        rc, out = sh(cmd, cwd)
        if rc != 0 or not out.strip():
            bad.append(f"{name}(rc={rc},stdout={len(out.strip())}B)")
    if bad:
        record("A-1", False, "既有门禁异常: " + "; ".join(bad))
    else:
        record("A-1", True, f"既有 {len(GATES)} 个门禁全 exit 0 且 stdout 非空")


# ---------------------------------------------------------------- A-2/A-3 新能力
def a2_new_cli(cwd: Path) -> None:
    rc, out = py_run(["scripts/ssdctl.py", "gate"], cwd)
    if rc != 0 or not out.strip():
        record("A-2", False, f"ssdctl gate 异常(rc={rc},stdout={len(out.strip())}B): {out.strip()[:200]}")
        return
    rc2, out2 = py_run(["scripts/ssdctl.py", "scan", "--check"], cwd)
    if rc2 != 0 or not out2.strip():
        record("A-2", False, f"ssdctl scan --check 异常(rc={rc2}): {out2.strip()[:200]}")
        return
    record("A-2", True, "ssdctl gate + scan --check 均 exit 0 且 stdout 非空")


def a3_unit_tests(cwd: Path) -> None:
    rc, out = py_run(
        ["-m", "unittest", "discover", "-s", "scripts/tests", "-t", "scripts/tests"], cwd
    )
    tail = out.strip().splitlines()[-3:] if out.strip() else []
    record("A-3", rc == 0, f"判据引擎单测 rc={rc}: {' | '.join(tail)}")


# ---------------------------------------------------------------- 自包含的活动层夹具
# 独立合成，不引用 prd/、tech_design/、test_cases/ 下的任何业务样例。
FIXTURE_DATE = "2099-01-01"
FIXTURE_TOPIC = "acceptance-sample"
PRD_REL = f"prd/{FIXTURE_DATE}/{FIXTURE_TOPIC}.md"
TD_REL = f"tech_design/{FIXTURE_DATE}-{FIXTURE_TOPIC}"
TD_README_REL = f"{TD_REL}/README.md"
TC_REL = f"test_cases/{FIXTURE_DATE}/{FIXTURE_TOPIC}.md"
TC_KEY_POINTS_REL = f"test_cases/{FIXTURE_DATE}/{FIXTURE_TOPIC}-key-points.md"
TD_SUBFILES = ("apis.md", "ards.md", "data-model.md")
ACTOR = "agent:acceptance-bot"
DEFAULT_ACTOR = "agent:ssdctl"
HUMAN_REVIEW = {
    "评审人": "acceptance-human",
    "评审日期": "2099-01-02",
    "评审结论": "有条件通过",
    "评审方式": "人工介入",
}


def active_fixture_files() -> dict[str, str]:
    """返回一套独立的最小 PRD / v4 Tech Design / Test Case 的草稿内容。

    每次调用都产生新的字典。内容刻意使用远离业务日期的 2099-01-01,
    使临时仓库里的活动层探针不会与真实试点档案混为一体。
    """
    prd = """# PRD: 验收样例

> **状态**: Draft
> **状态主体**: agent:acceptance-fixture
> **状态时间**: 2099-01-01T00:00:00+08:00
> **状态依据**: criteria:PRD-SECTIONS

## 为什么 (Why)

验收脚本需要一个不依赖业务档案的自包含样例。

## 目标 (Goal)

- [ ] AC-1 产出可校验的样例行为

## 场景 (Scenarios)

### 场景: S-1 样例主路径

**覆盖**: AC-1

**Given** 一个自包含的样例输入
**When** 执行已声明的样例动作
**Then** 得到可重复校验的输出

## 不在范围内 (Out of Scope)

- 不涉及真实业务数据或生产部署

## 复审 (Review)

> **评审人**:
> **评审日期**:
> **评审结论**:
> **评审方式**:

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2099-01-01 | 建立验收样例。 |
"""
    td_common = """## 门禁清单 (Completion Gate)

- [x] 样例门禁已核对。

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2099-01-01 | 建立验收样例。 |
"""
    td_readme = """# Tech Design: 验收样例

> **状态**: Draft
> **状态主体**: agent:acceptance-fixture
> **状态时间**: 2099-01-01T00:00:00+08:00
> **状态依据**: criteria:TD-SECTIONS

## 摘要 (Summary)

提供不依赖业务档案的自包含技术设计样例。

## 场景映射

| 场景 | 设计位置 |
|------|----------|
| S-1 | 样例流程 |

## 关键决策 (Key Decisions)

## KD-1: 样例决策

**关联场景**: S-1

**引用决策**: KD-1

样例技术决策正文。

## 复审 (Review)

> **评审人**:
> **评审日期**:
> **评审结论**:
> **评审方式**:

""" + td_common
    files = {PRD_REL: prd, TD_README_REL: td_readme}
    for name in TD_SUBFILES:
        if name == "data-model.md":
            body = "本样例无数据模型变更，不引入持久化结构。"
        else:
            body = "样例说明。"
        files[f"{TD_REL}/{name}"] = (
            "# 设计子文件\n\n"
            "**关联场景**: S-1\n\n"
            "**引用决策**: KD-1\n\n"
            f"{body}\n\n"
            + td_common
        )
    tc = """# Test Case: 验收样例

> **状态**: Draft
> **状态主体**: agent:acceptance-fixture
> **状态时间**: 2099-01-01T00:00:00+08:00
> **状态依据**: criteria:TC-SECTIONS

## 元信息 (Metadata)

| 字段 | 值 |
|------|----|
| **主题** | 验收样例 |
| **业务产品** | 自包含样例 |
| **目标平台** | 跨平台命令行 |
| **来源** | prd/2099-01-01/acceptance-sample.md |
| **生成日期** | 2099-01-01 |
| **状态** | Draft |
| **用例总数** | 1 |

## 状态机约定

> **状态取值**: 只能是 `Draft` / `Ready` / `Implemented` / `Deprecated` 四者之一。

| 状态 | 含义 | 校验约束 |
|------|------|----------|
| **Draft** | 初稿, 内容可能不全 | 无(评审四行可留空) |
| **Ready** | 内容完整, 评审通过 | 必须伴生 `acceptance-sample-key-points.md`; `## 复审 (Review)` 四行已签署 |
| **Implemented** | 用例已实际执行过 | 必须伴生 `acceptance-sample-key-points.md`; 需外部事实依据 |
| **Deprecated** | 已废弃, 不再维护 | 无; 上游 `Deprecated` 时**级联**转入 |

## 复审 (Review)

> **评审人**:
> **评审日期**:
> **评审结论**:
> **评审方式**:

## 用例总览 (Test Suite Overview)

| 用例 | 场景 |
|------|------|
| TC-1 | S-1 |

## 用例正文 (Test Cases)

### TC-1: 样例主路径

**关联**: S-1

**前置**: 样例已就绪。
**步骤**: 执行样例动作。
**预期**: 输出可校验且可重复。

## 冒烟子集 (Smoke Subset)

- TC-1

## 要点伴生文件 (Key Points Companion)

本样例的要点见同目录下的验收样例要点伴生文件。

## 门禁清单 (Completion Gate)

- [x] 样例用例已核对。

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2099-01-01 | 建立验收样例。 |
"""
    files[TC_REL] = tc
    files[TC_KEY_POINTS_REL] = """# 核心测试点: 验收样例

## 业务背景

自包含验收样例覆盖可选 Test Case 的显式状态推进。

## 核心测试点

- 引用块状态、元信息表状态镜像与字段校验保持一致。
"""
    return files


def materialize_active_fixtures(root: Path) -> dict[str, Path]:
    """把独立夹具写入指定根目录并返回路径表；只用于临时工作区。"""
    written: dict[str, Path] = {}
    for rel, text in active_fixture_files().items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        written[rel] = path
    return written


def _ssdctl(cwd: Path, *args: str) -> tuple[int, str]:
    return py_run(["scripts/ssdctl.py", *args], cwd)


def _advance(cwd: Path, target_rel: str, *extra: str) -> tuple[int, str]:
    return _ssdctl(cwd, "advance", target_rel, *extra)


def _schema(cwd: Path, target_rel: str) -> tuple[int, str]:
    return py_run(["scripts/check-md-schema.py", target_rel], cwd)


def _tree_digests(paths: list[Path]) -> dict[str, str]:
    digests: dict[str, str] = {}
    for base in paths:
        items = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for path in items:
            digests[str(path)] = sha(path)
    return digests


def _temp_write_debris(root: Path) -> list[str]:
    return [
        p.relative_to(root).as_posix()
        for p in root.rglob(".*.tmp-*")
        if p.is_file()
    ]


# ---------------------------------------------------------------- A-4 反证
def a4_counterexample(cwd: Path) -> None:
    """真实判据引擎必须拒绝一个含未覆盖 AC 的独立反例。"""
    text = active_fixture_files()[PRD_REL].replace(
        "- [ ] AC-1 产出可校验的样例行为",
        "- [ ] AC-1 产出可校验的样例行为\n- [ ] AC-5 未被场景覆盖的验收项",
    )
    with tempfile.TemporaryDirectory(prefix="sdd-counterexample-") as tmp:
        target = Path(tmp) / "uncovered-ac5-prd.md"
        target.write_text(text, encoding="utf-8", newline="\n")
        rc, out = py_run(["scripts/ssdctl.py", "criteria", str(target)], ROOT)
    hit = "AC-5" in out and "PRD-READY-02" in out
    if rc == 1 and hit:
        record("A-4", True, "独立反证被判失败并点名 AC-5 / PRD-READY-02(rc=1)")
    else:
        record("A-4", False, f"反证未按预期报错(rc={rc}, 点名={hit}): {out.strip()[:300]}")


# ---------------------------------------------------------------- 临时副本
def copy_repo(dst: Path) -> Path:
    """把被验收入口的仓库复制到调用方给定的临时路径(dst 是副本根)。

    dst 可以位于系统临时目录;若解释器把它解析到仓库内部,复制时必须在
    根目录剪掉瞬时工作区并避开 dst 自身,否则 copytree 会把正在生成的
    副本再复制进副本,无限递归直到路径过长。
    """
    src = ROOT.resolve()
    dst_path = Path(dst)
    dst_resolved = dst_path.resolve(strict=False)
    if dst_resolved == src:
        raise ValueError(f"copy_repo: 目的路径不能是仓库根自身: {src}")
    if _is_within(src, dst_resolved):
        raise ValueError(f"copy_repo: 目的路径不能包含仓库根: {dst_resolved}")
    nested_dst = _is_within(dst_resolved, src)

    def ignore(directory: str, names: list[str]) -> set[str]:
        here = Path(directory).resolve()
        ignored = {
            name
            for name in names
            if name in {".git", "__pycache__"} or name.endswith(".pyc")
        }
        if here == src:
            ignored.update(
                name for name in names if name.startswith(_TRANSIENT_ROOT_PREFIXES)
            )
        if nested_dst:
            for name in names:
                try:
                    if (here / name).resolve(strict=False) == dst_resolved:
                        ignored.add(name)
                except OSError:
                    # 不把无法解析的链接误当成目的目录;是否复制由 copytree 自己决定。
                    continue
        return ignored

    shutil.copytree(src, dst_path, ignore=ignore)
    if nested_dst:
        # 任意名称的 dst 可能逐层位于普通目录下;已复制的真实兄弟文件保留,
        # 仅为通往 dst 而出现的空父目录骨架则移除,让副本不残留临时目录痕迹。
        rel_parts = dst_resolved.relative_to(src).parts
        for depth in range(len(rel_parts) - 1, 0, -1):
            stub = dst_path.joinpath(*rel_parts[:depth])
            try:
                if stub.is_dir() and not any(stub.iterdir()):
                    stub.rmdir()
            except OSError:
                break
    return dst_path


def _is_within(path: Path, base: Path) -> bool:
    """path 是否等于 base 或位于 base 之下(两者都应已 resolve)。"""
    try:
        path.relative_to(base)
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------- A-5 负用例与原子性
def a5_negative(cwd: Path) -> None:
    """PRD 判据不全绿 ⇒ advance exit 1 且文件零改动。"""
    texts = active_fixture_files()
    materialize_active_fixtures(cwd)
    target = cwd / PRD_REL
    target.write_text(
        texts[PRD_REL].replace(
            "- [ ] AC-1 产出可校验的样例行为",
            "- [ ] AC-1 产出可校验的样例行为\n- [ ] AC-5 未被场景覆盖的验收项",
        ),
        encoding="utf-8",
        newline="\n",
    )
    before = sha(target)
    rc, out = _advance(cwd, PRD_REL, "--to", "Ready", "--actor", ACTOR)
    unchanged = sha(target) == before
    named = "PRD-READY-02" in out and "AC-5" in out
    ok = rc == 1 and unchanged and named
    record(
        "A-5",
        ok,
        f"PRD 负例 rc={rc}; 零改动={unchanged}; 点名 PRD-READY-02/AC-5={named}",
    )


def a5t_negative_td(cwd: Path) -> None:
    """TD 缺少必填摘要 ⇒ 整个四文件群零改动。"""
    materialize_active_fixtures(cwd)
    target = cwd / TD_README_REL
    text = target.read_text(encoding="utf-8")
    mutated = text.replace("## 摘要 (Summary)", "## 摘要已删除")
    target.write_text(mutated, encoding="utf-8", newline="\n")
    before = _tree_digests([cwd / TD_REL])
    rc, out = _advance(cwd, TD_REL, "--to", "Ready", "--actor", ACTOR)
    unchanged = _tree_digests([cwd / TD_REL]) == before
    named = "TD-SECTIONS" in out
    ok = rc == 1 and unchanged and named
    record("A-5t", ok, f"TD 负例 rc={rc}; 四文件零改动={unchanged}; 点名 TD-SECTIONS={named}")


def a5c_negative_tc(cwd: Path) -> None:
    """TC 缺少必填段 ⇒ advance exit 1 且目标文件零改动。"""
    texts = active_fixture_files()
    materialize_active_fixtures(cwd)
    target = cwd / TC_REL
    target.write_text(
        texts[TC_REL].replace("## 冒烟子集 (Smoke Subset)", "## 冒烟子集已删除"),
        encoding="utf-8",
        newline="\n",
    )
    before = sha(target)
    rc, out = _advance(cwd, TC_REL, "--to", "Ready", "--actor", ACTOR)
    unchanged = sha(target) == before
    named = "TC-SECTIONS" in out
    ok = rc == 1 and unchanged and named
    record("A-5c", ok, f"TC 负例 rc={rc}; 零改动={unchanged}; 点名 TC-SECTIONS={named}")


def a5b_human_actor_guard(cwd: Path) -> None:
    """三层都拒绝把非 agent:<id> 作为 --actor 的推进，且不产生任何写入。"""
    cases = [
        ("PRD", PRD_REL, [], lambda: sha(cwd / PRD_REL), lambda: sha(cwd / PRD_REL)),
        ("TD", TD_REL, [PRD_REL], lambda: _tree_digests([cwd / TD_REL]), lambda: _tree_digests([cwd / TD_REL])),
        ("TC", TC_REL, [PRD_REL, TD_REL], lambda: sha(cwd / TC_REL), lambda: sha(cwd / TC_REL)),
    ]
    bad: list[str] = []
    for label, target_rel, upstreams, snapshot, current in cases:
        materialize_active_fixtures(cwd)
        setup_failed = False
        for upstream in upstreams:
            up_rc, up_out = _advance(cwd, upstream, "--to", "Ready", "--actor", ACTOR)
            if up_rc != 0:
                bad.append(f"{label} 前置推进失败 rc={up_rc}: {up_out.strip()[:160]}")
                setup_failed = True
                break
        if setup_failed:
            continue
        before = snapshot()
        rc, out = _advance(cwd, target_rel, "--to", "Ready", "--actor", "alice")
        unchanged = current() == before
        named = "只接受" in out and "agent:<id>" in out
        if not (rc == 1 and unchanged and named):
            bad.append(f"{label}(rc={rc},零改动={unchanged},点名actor守卫={named})")
    if bad:
        record("A-5b", False, "actor 守卫异常: " + "; ".join(bad))
    else:
        record("A-5b", True, "PRD/TD/TC 均拒绝裸 handle 作为 --actor: exit 1 且零改动")


def a5w_failed_write_is_atomic(cwd: Path) -> None:
    """目的文件不可替换时，写路径报失败、保留原文、清掉同目录临时文件。"""
    materialize_active_fixtures(cwd)
    target = cwd / PRD_REL
    before = sha(target)
    original_mode = target.stat().st_mode
    parent_mode = target.parent.stat().st_mode
    if os.name == "nt":
        # Windows: 只读目的文件让 os.replace 失败；临时文件已写但尚未替换。
        os.chmod(target, stat.S_IREAD)
    else:
        # POSIX: 目录不可写让同目录临时文件无法创建/替换。
        os.chmod(target.parent, parent_mode & ~0o222)
    try:
        rc, out = _advance(cwd, PRD_REL, "--to", "Ready", "--actor", ACTOR)
    finally:
        if os.name == "nt":
            os.chmod(target, original_mode)
        else:
            os.chmod(target.parent, parent_mode)
    unchanged = sha(target) == before
    debris = _temp_write_debris(cwd)
    told = "未做任何修改" in out
    ok = rc == 2 and unchanged and told and not debris
    record(
        "A-5w",
        ok,
        f"写入失败 rc={rc}（期望 2）; 原文未变={unchanged}; 无残留临时文件={not debris}; 明示未修改={told}",
    )


# ---------------------------------------------------------------- A-6 机器推进写路径
_QUOTE_STATUS_PREFIX = "> **状态**: "
_TC_STATUS_LEGEND_HEADER = "| 状态 | 含义 | 校验约束 |"
_TC_METADATA_STATUS_RE = re.compile(r"^\s*\|\s*\*\*(?P<key>[^*]+)\*\*\s*\|\s*(?P<value>[^|]*?)\s*\|")


def _metadata_status_values(text: str) -> list[str]:
    """只读取元信息表的规范粗体 `**状态**` 镜像值，忽略状态机说明表的普通 `状态` 表头。"""
    values: list[str] = []
    for line in text.splitlines():
        match = _TC_METADATA_STATUS_RE.match(line)
        if match and match.group("key").strip() == "状态":
            values.append(match.group("value").strip(" \t"))
    return values


def _state_defects(text: str, expected: str, *, require_meta: bool) -> list[str]:
    """核对状态引用块；Test Case 还必须让元信息表镜像与引用块一致。"""
    defects: list[str] = []
    quoted = [
        line[len(_QUOTE_STATUS_PREFIX):]
        for line in text.splitlines()
        if line.startswith(_QUOTE_STATUS_PREFIX)
    ]
    if not quoted:
        defects.append(f"引用块状态缺失（期望 {expected}）")
    elif len(quoted) != 1:
        defects.append(f"引用块状态不唯一（{len(quoted)} 行）")
    elif quoted[0] != expected:
        defects.append(f"引用块状态不是 {expected}（实际 {quoted[0]!r}）")
    if require_meta:
        mirrored = _metadata_status_values(text)
        if not mirrored:
            defects.append(f"元信息表状态镜像缺失（期望 {expected}）")
        elif len(mirrored) != 1:
            defects.append(f"元信息表状态镜像不唯一（{len(mirrored)} 行）")
        elif mirrored[0] != expected:
            defects.append(f"元信息表状态镜像不是 {expected}（实际 {mirrored[0]!r}）")
        if quoted and mirrored and quoted[0] != mirrored[0]:
            defects.append(f"引用块与元信息表状态不一致（{quoted[0]!r} != {mirrored[0]!r}）")
    return defects


def _status_legend_defects(text: str) -> list[str]:
    """状态机释义表的普通 `状态` 表头不是镜像，写路径必须原样保留该表头。"""
    if _TC_STATUS_LEGEND_HEADER in text.splitlines():
        return []
    return [f"状态机说明表被改写或缺失（应保留 `{_TC_STATUS_LEGEND_HEADER}`）"]


def _ready_defects(text: str, layer_prefix: str) -> list[str]:
    defects = _state_defects(text, "Ready", require_meta=layer_prefix == "TC")
    if "> **状态主体**: " + ACTOR not in text.splitlines():
        defects.append("状态主体不是验收 actor")
    if not re.search(rf"^> \*\*状态依据\*\*: criteria:{layer_prefix}-", text, flags=re.M):
        defects.append(f"状态依据不是 {layer_prefix} 的 criteria 集合")
    if "> **评审人**: " + ACTOR not in text.splitlines():
        defects.append("评审人未写成机器 actor")
    if not re.search(r"^> \*\*评审日期\*\*: \d{4}-\d{2}-\d{2}$", text, flags=re.M):
        defects.append("评审日期格式不符")
    if "> **评审结论**: 通过" not in text.splitlines():
        defects.append("评审结论不是通过")
    if "> **评审方式**: 自动判据" not in text.splitlines():
        defects.append("评审方式不是自动判据")
    if "decision:" in text:
        defects.append("出现旧 decision 留痕")
    return defects


def a6_advance_writes_the_artifact(cwd: Path) -> None:
    """PRD Draft → Ready: 只改状态/复审并保留完整可复核的写路径。"""
    materialize_active_fixtures(cwd)
    target = cwd / PRD_REL
    rc, out = _advance(cwd, PRD_REL, "--to", "Ready", "--actor", ACTOR)
    text = target.read_text(encoding="utf-8")
    defects = [] if rc == 0 and "已推进" in out else [f"advance rc={rc}: {out.strip()[:200]}"]
    if rc == 0:
        defects += _ready_defects(text, "PRD")
        criteria_rc, criteria_out = _ssdctl(cwd, "criteria", PRD_REL)
        if criteria_rc != 0:
            defects.append(f"推进后判据 rc={criteria_rc}: {criteria_out.strip()[:160]}")
        schema_rc, schema_out = _schema(cwd, PRD_REL)
        if schema_rc != 0:
            defects.append(f"推进后字段校验 rc={schema_rc}: {schema_out.strip()[:160]}")
        evidence_rc, _ = _ssdctl(cwd, "evidence", "--artifact", PRD_REL)
        if evidence_rc != 2:
            defects.append(f"已移除的 evidence 命令 rc={evidence_rc}（期望 2）")
        debris = _temp_write_debris(target.parent)
        if debris:
            defects.append(f"残留临时文件 {debris}")
    ok = not defects
    record(
        "A-6",
        ok,
        "PRD Draft→Ready 已写入状态/依据/复审，判据与字段校验通过，无旧 control 留痕"
        if ok
        else "PRD 写路径异常: " + "; ".join(defects),
    )


def a6t_advance_td(cwd: Path) -> None:
    """TD 仅在其 PRD 已 Ready 后推进；四文件中只改 README 入口。"""
    materialize_active_fixtures(cwd)
    up_rc, up_out = _advance(cwd, PRD_REL, "--to", "Ready", "--actor", ACTOR)
    if up_rc != 0:
        record("A-6t", False, f"前置 PRD 推进失败 rc={up_rc}: {up_out.strip()[:200]}")
        return
    sub_before = {name: sha(cwd / TD_REL / name) for name in TD_SUBFILES}
    rc, out = _advance(cwd, TD_REL, "--to", "Ready", "--actor", ACTOR)
    target = cwd / TD_README_REL
    text = target.read_text(encoding="utf-8")
    defects = [] if rc == 0 and "已推进" in out else [f"advance rc={rc}: {out.strip()[:200]}"]
    if rc == 0:
        defects += _ready_defects(text, "TD")
        if any(sha(cwd / TD_REL / name) != digest for name, digest in sub_before.items()):
            defects.append("TD 子文件被意外改写")
        criteria_rc, criteria_out = _ssdctl(cwd, "criteria", TD_REL)
        if criteria_rc != 0:
            defects.append(f"推进后判据 rc={criteria_rc}: {criteria_out.strip()[:160]}")
        schema_rc, schema_out = _schema(cwd, TD_README_REL)
        if schema_rc != 0:
            defects.append(f"推进后字段校验 rc={schema_rc}: {schema_out.strip()[:160]}")
        debris = _temp_write_debris(cwd / TD_REL)
        if debris:
            defects.append(f"残留临时文件 {debris}")
    ok = not defects
    record(
        "A-6t",
        ok,
        "TD(四文件) Draft→Ready 仅改 README 入口，判据与字段校验通过"
        if ok
        else "TD 写路径异常: " + "; ".join(defects),
    )


def a6c_advance_tc(cwd: Path) -> None:
    """可选 TC 在 PRD/TD 均 Ready 后可推进，字段与复审同样由机器完整落盘。"""
    materialize_active_fixtures(cwd)
    for upstream in (PRD_REL, TD_REL):
        up_rc, up_out = _advance(cwd, upstream, "--to", "Ready", "--actor", ACTOR)
        if up_rc != 0:
            record("A-6c", False, f"前置推进 {upstream} 失败 rc={up_rc}: {up_out.strip()[:200]}")
            return
    target = cwd / TC_REL
    rc, out = _advance(cwd, TC_REL, "--to", "Ready", "--actor", ACTOR)
    text = target.read_text(encoding="utf-8")
    defects = [] if rc == 0 and "已推进" in out else [f"advance rc={rc}: {out.strip()[:200]}"]
    if rc == 0:
        defects += _ready_defects(text, "TC")
        defects += _status_legend_defects(text)
        criteria_rc, criteria_out = _ssdctl(cwd, "criteria", TC_REL)
        if criteria_rc != 0:
            defects.append(f"推进后判据 rc={criteria_rc}: {criteria_out.strip()[:160]}")
        schema_rc, schema_out = _schema(cwd, TC_REL)
        if schema_rc != 0:
            defects.append(f"推进后字段校验 rc={schema_rc}: {schema_out.strip()[:160]}")
        debris = _temp_write_debris(target.parent)
        if debris:
            defects.append(f"残留临时文件 {debris}")
    ok = not defects
    record(
        "A-6c",
        ok,
        "可选 Test Case Draft→Ready 已写入状态/依据/复审，判据与字段校验通过"
        if ok
        else "Test Case 写路径异常: " + "; ".join(defects),
    )


def a6d_deprecation_cascades_through_tc(cwd: Path) -> None:
    """PRD 弃用级联 TD/TC：三份入口的状态与复审均落盘，TC 的两种状态表示一致。"""
    materialize_active_fixtures(cwd)
    basis = "external:acceptance-cascade"
    rc, out = _advance(
        cwd, PRD_REL, "--to", "Deprecated", "--actor", ACTOR, "--external", basis
    )
    defects = [] if rc == 0 and "已推进" in out else [f"advance rc={rc}: {out.strip()[:200]}"]
    if rc == 0:
        for label, rel, require_meta in (
            ("PRD", PRD_REL, False),
            ("TD", TD_README_REL, False),
            ("TC", TC_REL, True),
        ):
            path = cwd / rel
            if not path.is_file():
                defects.append(f"{label}: 级联目标缺失 {rel}")
                continue
            text = path.read_text(encoding="utf-8")
            lines = text.splitlines()
            layer_defects = _state_defects(text, "Deprecated", require_meta=require_meta)
            if require_meta:
                layer_defects += _status_legend_defects(text)
            if f"> **状态主体**: {ACTOR}" not in lines:
                layer_defects.append("状态主体不是验收 actor")
            if f"> **状态依据**: {basis}" not in lines:
                layer_defects.append(f"状态依据不是 {basis}")
            if f"> **评审人**: {ACTOR}" not in lines:
                layer_defects.append("评审人未写成机器 actor")
            if not re.search(r"^> \*\*评审日期\*\*: \d{4}-\d{2}-\d{2}$", text, flags=re.M):
                layer_defects.append("评审日期格式不符")
            if "> **评审结论**: 通过" not in lines:
                layer_defects.append("评审结论不是通过")
            if "> **评审方式**: 外部事实" not in lines:
                layer_defects.append("评审方式不是外部事实")
            if "decision:" in text:
                layer_defects.append("出现旧 decision 留痕")
            defects.extend(f"{label}: {item}" for item in layer_defects)
            schema_rc, schema_out = _schema(cwd, rel)
            if schema_rc != 0:
                defects.append(f"{label}: 级联后字段校验 rc={schema_rc}: {schema_out.strip()[:160]}")
        for directory in ((cwd / PRD_REL).parent, cwd / TD_REL, (cwd / TC_REL).parent):
            debris = _temp_write_debris(directory)
            if debris:
                defects.append(f"残留临时文件 {debris}")
    ok = not defects
    record(
        "A-6d",
        ok,
        "PRD Draft→Deprecated 级联 TD/TC：三份入口均写入 Deprecated/复审，TC 镜像一致且字段校验通过"
        if ok
        else "弃用级联写路径异常: " + "; ".join(defects),
    )


# ---------------------------------------------------------------- A-7 人类署名回路
def _with_human_review(text: str) -> str:
    for key, value in HUMAN_REVIEW.items():
        text, count = re.subn(
            rf"^> \*\*{re.escape(key)}\*\*:.*$",
            f"> **{key}**: {value}",
            text,
            count=1,
            flags=re.M,
        )
        if count != 1:
            raise ValueError(f"夹具缺少复审字段 {key}")
    return text


def a7_human_loop(cwd: Path) -> None:
    """人工已署名的复审块在 PRD/TD/TC 上均被原样保留，机器只推进状态。"""
    files = active_fixture_files()
    cases = [
        ("PRD", PRD_REL, [], []),
        ("TD", TD_REL, [PRD_REL], [TD_README_REL]),
        ("TC", TC_REL, [PRD_REL, TD_REL], [TC_REL]),
    ]
    bad: list[str] = []
    for label, target_rel, upstreams, entry_rels in cases:
        materialize_active_fixtures(cwd)
        setup_failed = False
        for upstream in upstreams:
            up_rc, up_out = _advance(cwd, upstream, "--to", "Ready", "--actor", ACTOR)
            if up_rc != 0:
                bad.append(f"{label} 前置推进失败 rc={up_rc}: {up_out.strip()[:160]}")
                setup_failed = True
                break
        if setup_failed:
            continue
        entry_rel = entry_rels[0] if entry_rels else PRD_REL
        entry = cwd / entry_rel
        entry.write_text(_with_human_review(files[entry_rel]), encoding="utf-8", newline="\n")
        expected = [f"> **{key}**: {value}" for key, value in HUMAN_REVIEW.items()]
        rc, out = _advance(cwd, target_rel, "--to", "Ready")
        text = entry.read_text(encoding="utf-8")
        lines = text.splitlines()
        kept = all(line in lines for line in expected)
        state_defects = _state_defects(text, "Ready", require_meta=label == "TC")
        if label == "TC":
            state_defects += _status_legend_defects(text)
        status_ok = not state_defects and f"> **状态主体**: {DEFAULT_ACTOR}" in lines
        no_shadow = "decision:" not in text
        schema_ok = label != "TC" or _schema(cwd, entry_rel)[0] == 0
        if not (rc == 0 and "已推进" in out and kept and status_ok and no_shadow and schema_ok):
            details = [
                f"rc={rc}",
                f"人工复审原样={kept}",
                f"状态/默认actor={status_ok}",
            ]
            if state_defects:
                details.append("状态缺陷=" + ";".join(state_defects))
            details.extend((f"字段校验={schema_ok}", f"无旧留痕={no_shadow}"))
            bad.append(f"{label}({','.join(details)})")
    if bad:
        record("A-7", False, "人类署名回路异常: " + "; ".join(bad))
    else:
        record("A-7", True, "PRD/TD/TC 均保留四行人工复审原文；显式推进只改状态，无旧 control 留痕")


# ---------------------------------------------------------------- A-8 调度依赖
def _scan_artifacts(cwd: Path) -> dict[str, dict]:
    rc, out = _ssdctl(cwd, "scan", "--json")
    if rc != 0:
        raise RuntimeError(f"scan --json rc={rc}: {out.strip()[:200]}")
    payload = json.loads(out)
    return {item["path"]: item for item in payload["artifacts"]}


def a8_dispatch(cwd: Path) -> None:
    """依赖许可: PRD Draft 挡 TD；PRD Ready 放 TD；TD Ready 才放可选 TC。"""
    materialize_active_fixtures(cwd)
    bad: list[str] = []
    artifacts = _scan_artifacts(cwd)
    for layer, rel in (("prd", PRD_REL), ("td", TD_REL), ("test-case", TC_REL)):
        if rel not in artifacts:
            bad.append(f"初始扫描未发现 {layer} 夹具 {rel}")
    if not bad:
        prd0, td0, tc0 = artifacts[PRD_REL], artifacts[TD_REL], artifacts[TC_REL]
        if not (prd0["dispatchable"] and prd0["dependency_permission"] == "committable"):
            bad.append(f"初始 PRD 应可调度, 实为 {prd0['dispatchable']}/{prd0['dependency_permission']}")
        if not (not td0["dispatchable"] and td0["dependency_permission"] == "draftable"):
            bad.append(f"PRD Draft 时 TD 应 blocked/draftable, 实为 {td0['dispatchable']}/{td0['dependency_permission']}")
        if not (not tc0["dispatchable"] and tc0["dependency_permission"] == "draftable"):
            bad.append(f"上游均 Draft 时 TC 应 blocked/draftable, 实为 {tc0['dispatchable']}/{tc0['dependency_permission']}")

    rc, out = _advance(cwd, PRD_REL, "--to", "Ready", "--actor", ACTOR)
    if rc != 0:
        bad.append(f"推进 PRD Ready 失败 rc={rc}: {out.strip()[:160]}")
    else:
        artifacts = _scan_artifacts(cwd)
        prd1, td1, tc1 = artifacts[PRD_REL], artifacts[TD_REL], artifacts[TC_REL]
        if not (prd1["dispatchable"] and prd1["state"] == "Ready"):
            bad.append(f"PRD 应 Ready 且可调度: {prd1['state']}/{prd1['dispatchable']}")
        if not (td1["dispatchable"] and td1["dependency_permission"] == "committable" and td1["state"] == "Draft"):
            bad.append(f"PRD Ready 后 TD 应可派发: {td1['dispatchable']}/{td1['dependency_permission']}/{td1['state']}")
        if not (not tc1["dispatchable"] and tc1["dependency_permission"] == "draftable"):
            bad.append(f"TD 尚 Draft 时 TC 仍应 blocked/draftable: {tc1['dispatchable']}/{tc1['dependency_permission']}")

        rc2, out2 = _advance(cwd, TD_REL, "--to", "Ready", "--actor", ACTOR)
        if rc2 != 0:
            bad.append(f"推进 TD Ready 失败 rc={rc2}: {out2.strip()[:160]}")
        else:
            artifacts = _scan_artifacts(cwd)
            td2, tc2 = artifacts[TD_REL], artifacts[TC_REL]
            if not (td2["dispatchable"] and td2["state"] == "Ready"):
                bad.append(f"TD 应 Ready 且可调度: {td2['state']}/{td2['dispatchable']}")
            if not (
                tc2["dispatchable"]
                and tc2["state"] == "Draft"
                and tc2["dependency_permission"] == "committable"
                and tc2["upstream_states"] == ["Ready", "Ready"]
            ):
                bad.append(
                    "PRD+TD Ready 后可选 TC 应可派发且上游为 Ready,Ready: "
                    f"{tc2['dispatchable']}/{tc2['dependency_permission']}/{tc2['upstream_states']}"
                )
    ok = not bad
    record(
        "A-8",
        ok,
        "调度三态符合: PRD Draft 挡 TD/TC → PRD Ready 放 TD → TD Ready 放可选 TC（均经真实 scan）"
        if ok
        else "调度异常: " + "; ".join(bad),
    )


# ---------------------------------------------------------------- A-11 活动层统计
def a11_stats(cwd: Path) -> None:
    """在隔离的小工作区里:只有生成的三层夹具也计入统计，且旧 Plan 行被清干净。"""
    stats_root = cwd.parent / "stats-only"
    stats_root.mkdir()
    (stats_root / "README.md").write_text(
        "# 统计样例\n\n"
        "## 规格统计\n\n"
        "<!-- prd-stats:begin -->\n"
        "> 过期内容\n\n"
        "| 层 | 制品 | 数量 | 状态分布 |\n"
        "|------|------|:---:|---------|\n"
        "| Layer 3 | Plan | 99 | Deprecated 99 |\n"
        "<!-- prd-stats:end -->\n",
        encoding="utf-8",
        newline="\n",
    )
    materialize_active_fixtures(stats_root)
    base = [str(cwd / "scripts/sync-stats.py"), "--root", str(stats_root), "--json"]
    rc, out = py_run(base, cwd)
    rc2, out2 = py_run([*base, "--check"], cwd)
    bad: list[str] = []
    expected = {"prd": 1, "tech_design": 1, "test": 1, "matrix_edges": 0}
    try:
        write_payload = json.loads(out)
        check_payload = json.loads(out2)
    except json.JSONDecodeError as exc:
        record("A-11", False, f"统计 JSON 无法解析: {exc}; write={out.strip()[:200]}; check={out2.strip()[:200]}")
        return
    if rc != 0 or write_payload.get("status") != "pass" or write_payload.get("counts") != expected:
        bad.append(f"写模式 rc={rc}, counts={write_payload.get('counts')}, errors={write_payload.get('errors')}")
    if rc2 != 0 or check_payload.get("status") != "pass" or check_payload.get("counts") != expected:
        bad.append(f"回读 --check rc={rc2}, counts={check_payload.get('counts')}, errors={check_payload.get('errors')}")
    readme = (stats_root / "README.md").read_text(encoding="utf-8")
    for expected_row in (
        "| Layer 1 | PRD | 1 | Draft 1 |",
        "| Layer 2 | Tech Design | 1 | Draft 1 |",
        "| 可选独立 | Test Case | 1 | Draft 1 |",
    ):
        if expected_row not in readme:
            bad.append(f"统计块缺少 `{expected_row}`")
    for retired in ("Plan", "Layer 3", "Deprecated", "过期内容"):
        if retired in readme:
            bad.append(f"统计块残留 `{retired}`")
    ok = not bad
    record(
        "A-11",
        ok,
        "隔离工作区只含生成夹具: sync-stats 写入并 --check 回读 PRD1/TD1/TC1，README 无 Plan/陈旧行"
        if ok
        else "统计异常: " + "; ".join(bad),
    )


# ---------------------------------------------------------------- A-12 字段门禁反证
def _manual_prd_ready(text: str) -> str:
    values = {
        "状态": "Ready",
        "状态主体": ACTOR,
        "状态时间": "2099-01-01T01:02:03+08:00",
        "状态依据": "criteria:PRD-SECTIONS",
        "评审人": ACTOR,
        "评审日期": "2099-01-02",
        "评审结论": "通过",
        "评审方式": "自动判据",
    }
    for key, value in values.items():
        text, count = re.subn(
            rf"^> \*\*{re.escape(key)}\*\*:.*$",
            f"> **{key}**: {value}",
            text,
            count=1,
            flags=re.M,
        )
        if count != 1:
            raise ValueError(f"PRD 夹具缺少状态/复审字段 {key}")
    return text


def _drop_line(text: str, key: str) -> str:
    return re.sub(rf"^> \*\*{re.escape(key)}\*\*:.*\n?", "", text, count=1, flags=re.M)


def a12_artifact_gate_counterexamples(cwd: Path) -> None:
    """三层草稿先过真字段门禁；再证明 PRD 的六种关键坏字段都被拒绝。"""
    texts = active_fixture_files()
    materialize_active_fixtures(cwd)
    bad: list[str] = []
    for label, target_rel in (("PRD", PRD_REL), ("TD", TD_README_REL), ("TC", TC_REL)):
        rc, out = _schema(cwd, target_rel)
        if rc != 0:
            bad.append(f"正例 {label} 字段校验 rc={rc}: {out.strip()[:160]}")
    target = cwd / PRD_REL
    good = _manual_prd_ready(texts[PRD_REL])
    target.write_text(good, encoding="utf-8", newline="\n")
    rc, out = _schema(cwd, PRD_REL)
    if rc != 0:
        bad.append(f"人工完整 Ready PRD 应通过字段校验, 实为 rc={rc}: {out.strip()[:160]}")
    cases = [
        ("缺少状态行", _drop_line(good, "状态"), "状态"),
        ("缺少状态主体", _drop_line(good, "状态主体"), "状态主体"),
        ("缺少状态依据", _drop_line(good, "状态依据"), "状态依据"),
        ("非法状态依据", good.replace("criteria:PRD-SECTIONS", "guess:anything"), "状态依据"),
        ("缺少评审方式", _drop_line(good, "评审方式"), "评审方式"),
        ("非法评审方式", good.replace("自动判据", "拍脑袋"), "评审方式"),
    ]
    for label, text, keyword in cases:
        target.write_text(text, encoding="utf-8", newline="\n")
        case_rc, case_out = _schema(cwd, PRD_REL)
        if case_rc != 1 or keyword not in case_out:
            bad.append(f"{label}(rc={case_rc},点名 {keyword}={keyword in case_out})")
    materialize_active_fixtures(cwd)
    ok = not bad
    record(
        "A-12",
        ok,
        "PRD/TD/TC 草稿均过字段门禁；PRD 六种坏状态/复审字段全部 exit 1 并点名关键字段"
        if ok
        else "字段门禁异常: " + "; ".join(bad),
    )


# ---------------------------------------------------------------- A-9 文本卫生
def a9_text_hygiene(cwd: Path) -> None:
    exts = {".md", ".sh", ".py", ".json", ".yml", ".yaml"}
    bad = []
    n = 0
    for p in cwd.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        rel_parts = p.relative_to(cwd).parts
        if rel_parts[0].startswith(_TRANSIENT_ROOT_PREFIXES):
            continue
        if any(part in {".git", "__pycache__", ".swarm"} for part in rel_parts):
            continue
        n += 1
        if b"\r" in p.read_bytes():
            bad.append(str(p.relative_to(cwd)))
    # 占位符残留:只查「制品文件」;层概览 README 与 _index 里的 {占位符} 是模板说明,不算残留
    ph = re.compile(r"\{[^}\n]+\}")
    ph_hits = []
    overview = {"prd/README.md", "tech_design/README.md", "test_cases/README.md"}
    for d in ("prd", "tech_design", "test_cases"):
        base = cwd / d
        if not base.exists():
            continue
        for p in base.rglob("*.md"):
            rel = p.relative_to(cwd).as_posix()
            if ".git" in p.parts or rel in overview or p.name == "_index.md":
                continue
            for m in ph.finditer(p.read_text(encoding="utf-8", errors="replace")):
                ph_hits.append(f"{rel}:{m.group(0)[:24]}")
    if bad:
        record("A-9", False, f"{len(bad)} 个文件含 CR 字节: {bad[:5]}")
    elif ph_hits:
        record("A-9", False, f"{len(ph_hits)} 处占位符残留: {ph_hits[:5]}")
    else:
        record("A-9", True, f"{n} 个文本文件全部 LF;制品目录无占位符残留")


# ---------------------------------------------------------------- A-10 契约一致性
FORBIDDEN = [
    "权限天花板 = `Draft`",
    "权限天花板 = Draft",
    "agent 不得自行签署",
    "不得自行填写或翻转",
    "状态转换只由人工发起",
    "状态转换命令只由人工发起",
    "状态判定权归人",
    "只能由人工 reviewer 签署",
]
CONTRACT_FILES = [
    "WORKFLOW.md",
    "AGENTS.md",
    "README.md",
    "schema/prd.md",
    "schema/test_case.md",
    "schema/tech_design/README.md",
    ".agents/skills/sync-status/SKILL.md",
    ".agents/skills/to-prd/SKILL.md",
    ".agents/skills/to-tech-design/SKILL.md",
]


NEGATIONS = ("不再", "不存在", "禁止", "不得", "不能", "没有", "取消", "废止", "移除", "已删", "勿", "一律不得")


def a10_contract_consistency(cwd: Path) -> None:
    hits = []
    for rel in CONTRACT_FILES:
        p = cwd / rel
        if not p.exists():
            hits.append(f"{rel}(缺失)")
            continue
        text = p.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), 1):
            for phrase in FORBIDDEN:
                if phrase not in line:
                    continue
                # 「否定句里提到旧表述」不算残留(例如「不再存在「X」这种单边授权」)
                if any(n in line for n in NEGATIONS):
                    continue
                hits.append(f"{rel}:{i}:{phrase}")
    if hits:
        record("A-10", False, "旧表述残留: " + "; ".join(hits[:8]))
    else:
        record("A-10", True, f"{len(CONTRACT_FILES)} 个契约文件无旧表述残留")


LEGACY_COMMAND = "python scripts/ssdctl.py"

# A-13 的否定语境豁免:文档里**解释为什么不要用**旧命令形态的句子,不算「残留」。
# 判别方式 = 命中行同时含否定/说明标记(与 A-10 的 NEGATIONS 同一套路)。
A13_EXEMPT_CONTEXT = (
    "不再",
    "不存在",
    "禁止",
    "不得",
    "不能",
    "不要",
    "没有",
    "取消",
    "废止",
    "移除",
    "已删",
    "勿",
    "而不是",
    "会失败",
    "失败",
    "instead",
)


def legacy_command_hits(text: str) -> tuple[list[str], list[str]]:
    """A-13 的规则本体(可单测):返回 (违规行, 否定语境豁免行),行号从 1 起。

    违规 = 文档里出现旧命令形态 `python scripts/ssdctl.py`,且它**看起来是在让 agent 照着跑**:
      - 命中行在**围栏代码块**里 ⇒ 一律违规(代码块就是可照抄的指令);
      - 命中行在正文里 ⇒ 看它所在的**段落**(空行分隔)有没有否定/警示标记:
        有 ⇒ 豁免(那是解释**为什么不能用**);没有 ⇒ 违规。

    为什么按段落而不是按行:契约文档里那类说明常常跨行(「写 X 会让 agent 在本机
    第一步就失败」被排版拆成两行),只按行看会误报。
    """
    lines = text.splitlines()
    # 段落块(空行分隔)→ 每行属于哪个块
    blocks: list[list[int]] = []
    current: list[int] = []
    for i, line in enumerate(lines):
        if line.strip() == "":
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(i)
    if current:
        blocks.append(current)
    block_of: dict[int, list[int]] = {}
    for block in blocks:
        for i in block:
            block_of[i] = block

    offenders: list[str] = []
    exempted: list[str] = []
    in_fence = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            if LEGACY_COMMAND in stripped:
                offenders.append(f"{i + 1}: {stripped[:100]}")
            continue
        if LEGACY_COMMAND not in line:
            continue
        if in_fence:
            offenders.append(f"{i + 1}: {stripped[:100]}")
            continue
        block = block_of.get(i, [i])
        paragraph = "\n".join(lines[j] for j in block)
        if any(marker in paragraph for marker in A13_EXEMPT_CONTEXT):
            exempted.append(f"{i + 1}: {stripped[:100]}")
        else:
            offenders.append(f"{i + 1}: {stripped[:100]}")
    return offenders, exempted


# ---------------------------------------------------------------- main
def a13_wrapper(cwd: Path) -> None:
    """A-13: `scripts/ssdctl.sh` 解释器解析包装器。

    断言两件事:
      1. 包装器能在本机(`python` 是 Microsoft Store 桩、`python3` 不存在)解析出可用解释器,
         并真的把命令跑起来 —— stdout 必须含 ssdctl 的 argparse 用法行。
      2. 全仓文档与 skill 不得再出现 `python scripts/ssdctl.py` 这种命令形态
         (否则 agent 在本机跑第一步就会失败, 然后退回去手改状态行)。
         —— 否定语境(「写 X 会失败」这类解释句)不算残留,豁免项会在明细里列出来。
    """
    wrapper = cwd / "scripts/ssdctl.sh"
    if not wrapper.exists():
        record("A-13", False, "scripts/ssdctl.sh 不存在")
        return
    rc, out = sh("bash scripts/ssdctl.sh --help", cwd)
    head = out.strip().splitlines()[0] if out.strip() else "(空)"
    ok = rc == 0 and "usage:" in out
    detail = f"rc={rc}; stdout={len(out.strip())}B; 首行: {head}"

    leftovers: list[str] = []
    exempted: list[str] = []
    for path in cwd.rglob("*.md"):
        rel = path.relative_to(cwd)
        if rel.parts[0].startswith(_TRANSIENT_ROOT_PREFIXES):
            continue
        if any(part in {".git", ".swarm", "__pycache__", "node_modules"} for part in rel.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        offenders, ex = legacy_command_hits(text)
        for line in offenders:
            leftovers.append(f"{rel}:{line}")
        for line in ex:
            exempted.append(f"{rel}:{line}")
    if leftovers:
        ok = False
        detail += f"; 残留旧命令形态: {leftovers}"
    if exempted:
        detail += f"; 否定语境豁免 {len(exempted)} 处"
    record("A-13", ok, detail)


def main() -> int:
    args = set(sys.argv[1:])
    if not (ROOT / "scripts/ssdctl.py").exists():
        print("FATAL: scripts/ssdctl.py 尚未存在 —— L-ENG lane 未落地?", file=sys.stderr)
        return 2

    print(f"=== 验收根目录: {ROOT}")
    print(f"=== python: {PY}")
    print(f"=== bash:   {BASH}\n")

    _guarded("A-1", a1_gates, ROOT)
    _guarded("A-2", a2_new_cli, ROOT)
    _guarded("A-3", a3_unit_tests, ROOT)
    _guarded("A-4", a4_counterexample, ROOT)
    _guarded("A-9", a9_text_hygiene, ROOT)
    _guarded("A-10", a10_contract_consistency, ROOT)
    _guarded("A-13", a13_wrapper, ROOT)

    print("\n=== 临时副本上的写路径/调度测试(自包含夹具;不触碰工作树)")
    work = Path(tempfile.mkdtemp(prefix="sddfirst-"))
    clone = work / "repo"
    keep = "--keep" in args
    try:
        try:
            copy_repo(clone)
        except Exception as exc:  # noqa: BLE001
            record("A-5", False, f"临时副本创建失败: {type(exc).__name__}: {exc}")
        else:
            for check_id, fn in (
                ("A-5", a5_negative),
                ("A-5t", a5t_negative_td),
                ("A-5c", a5c_negative_tc),
                ("A-5b", a5b_human_actor_guard),
                ("A-5w", a5w_failed_write_is_atomic),
                ("A-6", a6_advance_writes_the_artifact),
                ("A-6t", a6t_advance_td),
                ("A-6c", a6c_advance_tc),
                ("A-6d", a6d_deprecation_cascades_through_tc),
                ("A-7", a7_human_loop),
                ("A-8", a8_dispatch),
                ("A-11", a11_stats),
                ("A-12", a12_artifact_gate_counterexamples),
            ):
                _guarded(check_id, fn, clone)
    finally:
        if keep:
            print(f"(kept: {work})")
        else:
            shutil.rmtree(work, ignore_errors=True)

    if "--write" in args:
        try:
            rc, out = py_run(["scripts/sync-stats.py"], ROOT)
            rc2, out2 = sh(f'"{GIT}" status --porcelain -- README.md', ROOT)
            record(
                "A-1w",
                rc == 0 and rc2 == 0 and not out2.strip(),
                f"sync-stats 写模式 rc={rc}; 漂移条目: {out2.strip() or '无'}",
            )
        except Exception as exc:  # noqa: BLE001
            record("A-1w", False, f"写模式检查异常: {type(exc).__name__}: {exc}")

    print("\n" + "=" * 62)
    failed = [r for r in RESULTS if not r[1]]
    for cid, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {cid}  {detail}")
    print("=" * 62)
    print(f"RESULT: {'PASS' if not failed else 'FAIL'}  ({len(RESULTS) - len(failed)}/{len(RESULTS)})")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
