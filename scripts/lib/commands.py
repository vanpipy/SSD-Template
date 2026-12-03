"""6 个子命令的实现(契约 §5)。

退出码全仓统一(契约 INV-7):
    0 = 通过 / 成功
    1 = 违规 / 校验失败 / 状态不一致
    2 = 用法错误 / 内部错误(如判据文件缺失)

「半写」防护:`advance` 先做完全部校验,再一次性写目标文件;
任何失败路径都不写目标文件,`--dry-run` 连目标文件都不碰。

F9(单载体):仓内**没有控制平面**。状态与评审的唯一权威载体 = 制品本身;
`advance` 对人与 agent 是**同一条命令**,差异只在署名来源:
- agent:`--actor agent:<id>`(默认 `agent:ssdctl`)⇒ 机器写复审块;
- 人:**先**在制品 `## 复审 (Review)` 段自己写好署名,再跑同一条 `advance`
  ⇒ 机器**永不覆盖**已有复审块。
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import hashlib
from datetime import datetime
from pathlib import Path

from . import brief as brief_mod
from . import change_criteria as change_criteria_mod
from . import checklists as checklists_mod
from . import ledger as ledger_mod
from . import tasks as tasks_mod
from . import util
from .artifacts import (
    REVIEW_HEADING_KEY,
    Artifact,
    apply_review_block,
    apply_status_block,
    apply_task_state,
    discover_artifacts,
    known_issue_ids,
    known_issue_shape_problems,
    parse_basis,
    parse_review,
    parse_status,
    read_quote_fields,
    render_review_block,
    render_status_block,
    section_span,
    split_lines,
)
from .criteria import (
    CriteriaError,
    CriteriaResult,
    Criterion,
    Document,
    RepoDocument,
    evaluate,
    evaluate_layer,
    evaluate_repo,
    load_criteria,
)
from .dispatch import Dispatch, evaluate_dispatch, resolve_upstream
from .paths import RepoSpec, RepoSpecError, criteria_path, find_repo_root, relative_to_root
from . import paths as paths_mod

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2

# 仓内既有门禁(契约 §8:7 个门禁全部保留,`ssdctl gate` 把它们一起跑)
# 门禁清单的**唯一真源** —— 验收脚本、测试、文档都从这里派生,不再各抄一份。
GATE_SCRIPTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("scripts/check-naming.py", ()),
    ("scripts/check-md-schema.py", ()),
    ("scripts/check-traceability.py", ()),
    ("scripts/check-repo-baseline.py", ()),
    ("scripts/check-doc-links.py", ()),
    ("scripts/sync-prd.py", ("--check",)),
    ("scripts/sync-test-index.py", ("--check",)),
    ("scripts/check-checklists.py", ()),
)

# `sync-*.py --check` 的退出码 1 表示「台账有待办行」,属工作状态而非违规(与 CI 一致)
SOFT_FAIL_CODES = {"scripts/sync-prd.py": 1, "scripts/sync-test-index.py": 1}

REVIEW_METHODS = ("自动判据", "人工介入", "外部事实")
REVIEW_CONCLUSIONS = ("通过", "有条件通过", "需返工")

# 三件套(WORKFLOW.md §5「三件套一致性规则」):
# PRD / Tech Design / Plan 三个状态**必须同时**进入 Implemented —— 不允许单层先 Implemented。
# test-case 独立于三件套生命周期(AGENTS.md §3.3),不参与这条规则。
TRIO_LAYERS = ("prd", "td", "plan")

# 状态块取值格式(契约 §3.1)—— 与 scripts/check-md-schema.py 的常量同口径
_STATE_SUBJECT_RE = re.compile(r"^(agent|human):[A-Za-z0-9._-]+$")
# F9:`--actor` 只允许 agent 署名 —— 人工署名写在制品的复审段里,机器不代填(INV-3)。
_AGENT_ACTOR_RE = re.compile(r"^agent:[A-Za-z0-9._-]+$")
_STATE_TIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}([+-]\d{2}:\d{2}|Z)$"
)


class UsageError(Exception):
    """用法错误 —— 调用方转成退出码 2。"""


# ------------------------------------------------------------------ 公共小工具


_LAYER_BY_DIR = {"prd": "prd", "tech_design": "td", "plan": "plan", "test_cases": "test-case"}


def _infer_layer(rel: str, text: str) -> str:
    """从路径或内容推断一个制品的层。

    路径优先;路径不在层目录里时按内容特征推断 —— 反证样例
    (仓内反证夹具 `scripts/tests/fixtures/artifacts/uncovered-ac5-prd.md`)就是这种情况。
    """
    head = rel.split("/")[0]
    if head in _LAYER_BY_DIR:
        return _LAYER_BY_DIR[head]
    if "## 变更清单" in text or "## 跨文件引用对账" in text:
        return "plan"
    if "## 门禁清单" in text or "## 关键决策" in text:
        return "td"
    if "| **状态** |" in text:
        return "test-case"
    if "## 场景 (Scenarios)" in text or "## 目标 (Goal)" in text:
        return "prd"
    return "repo"


def _resolve_artifact(root: Path, raw: str) -> Artifact:
    """把命令行里的制品路径解析成一个已发现制品。

    找不到已发现制品时,只要它是一个 Markdown 文件,就按「散装制品」处理
    (层由路径/内容推断)—— 反证用例要对仓外的历史样例跑判据。
    """
    cleaned = raw.replace("\\", "/").strip()
    candidates = [Path(cleaned)]
    if not Path(cleaned).is_absolute():
        candidates.append(root / cleaned)
    for candidate in candidates:
        if not candidate.exists():
            continue
        rel = relative_to_root(candidate, root)
        for artifact in discover_artifacts(root):
            if artifact.rel == rel:
                return artifact
        # 允许直接指定 Tech Design 目录下的 README.md
        for artifact in discover_artifacts(root):
            if artifact.entry.resolve() == candidate.resolve():
                return artifact
    for candidate in candidates:
        if candidate.is_file() and candidate.suffix.lower() == ".md":
            try:
                text = candidate.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            rel = relative_to_root(candidate, root)
            layer = _infer_layer(rel, text)
            return Artifact(layer, candidate.stem, "", rel, candidate, (candidate,))
    raise UsageError(f"找不到制品: {raw}")


def _artifact_document(root: Path, artifact: Artifact) -> Document:
    return Document.from_paths(root, artifact.entry, artifact.files)


def _repo_documents(root: Path) -> list[RepoDocument]:
    """全仓制品按层/主题收集 —— 跨层(scope=repo)判据的求值上下文。"""
    docs: list[RepoDocument] = []
    for artifact in discover_artifacts(root):
        docs.append(RepoDocument(artifact.layer, artifact.topic, _artifact_document(root, artifact)))
    return docs


def _scoped_repo_documents(
    root: Path,
    topic: str,
    simulated: tuple[Artifact, Document] | None = None,
) -> list[RepoDocument]:
    """单制品视角的跨层求值上下文:只取同 topic 的制品。

    跨层覆盖是「同 topic 成对」的(目录约定 §3.2:同 topic 同日期前缀)。
    求值单个制品时若把别的 topic 也拉进来,一个 topic 的缺口会挡住
    另一个无关 topic 的推进 —— 那是误伤,不是不变式。

    `simulated` = (目标制品, 模拟文本重建的 Document) ⇒ 跨层求值看到的是
    「这次推进写完之后」的制品,而不是磁盘上的旧文本(F9 死锁修复用)。
    """
    docs = _repo_documents(root)
    if simulated is not None:
        target, simulated_doc = simulated
        docs = [
            RepoDocument(
                item.layer,
                item.topic,
                simulated_doc if _is_artifact_document(item.doc, target) else item.doc,
            )
            for item in docs
        ]
    if not topic:
        return docs
    return [item for item in docs if item.topic == topic]


def _is_artifact_document(doc: Document, artifact: Artifact) -> bool:
    """这个 `Document` 是不是某个具体制品的文档(按仓库相对路径认,不按文件名)。"""
    return any(rel == artifact.rel for rel, _lines in doc.files)


def _simulated_document(root: Path, artifact: Artifact, text: str) -> Document:
    """用模拟文本替换制品正文后的 `Document`(只用于判据求值,不落盘)。"""
    document = _artifact_document(root, artifact)
    files: list[tuple[str, list[str]]] = []
    replaced = False
    for rel, lines in document.files:
        if not replaced and rel == artifact.rel:
            files.append((rel, text.split("\n")))
            replaced = True
        else:
            files.append((rel, lines))
    if not replaced:
        files.append((artifact.rel, text.split("\n")))
    return Document(rel=document.rel, files=files)


def _repo_scope_layers(criteria: list[Criterion]) -> list[str]:
    """有跨层(scope=repo)判据的层,按层名排序去重。"""
    layers = {
        item.layer
        for item in criteria
        if str(item.params.get("scope") or "doc").strip().lower() == "repo"
    }
    return sorted(layers)


def _criteria_for_layer(criteria: list[Criterion], layer: str) -> list[Criterion]:
    return [item for item in criteria if item.layer == layer]


def _now() -> datetime:
    return datetime.now().astimezone()


# --------------------------------------------------------------------- scan


def build_state(root: Path, layer_filter: str | None = None) -> tuple[dict, list[Dispatch]]:
    """算派生视图(契约 §5.3)。只读制品状态行,不写任何文件。

    F9:派生视图**只打印**,不再落盘 —— 留痕 = 制品 + git 历史。
    JSON 形状(`generated_at` + `artifacts[]`)保持不变,编排层依赖它。
    """
    artifacts = discover_artifacts(root)
    if layer_filter:
        artifacts = [item for item in artifacts if item.layer == layer_filter]
    dispatches = [evaluate_dispatch(root, item, artifacts) for item in artifacts]
    payload = {
        "generated_at": util.now_iso(),
        "artifacts": [item.as_dict() for item in dispatches],
    }
    return payload, dispatches


def _consistency_problems(root: Path) -> list[str]:
    """跨制品一致性检查(F9 R-6)—— `scan --check` 的唯一判定口径。

    (a) **上游闸门**:状态 ∈ {Ready, Implemented} 的制品,其上游必须也 ∈ {Ready, Implemented};
    (b) **三件套原子性**:同 topic 的 PRD / Tech Design / Plan 中,任一为 Implemented 时,
        其余**已存在**者必须也是 Implemented;
    (c) **字段自洽**:状态块 + 复审块(复用 `_field_problems`)。

    这一段补上了旧模型里「上游必须 Ready 才准写下游」的**只读**机器覆盖
    (旧模型只靠 `WORKFLOW.md` 的文字义务,没有任何机器判据)。
    """
    problems: list[str] = []
    artifacts = discover_artifacts(root)

    # (a) 上游闸门
    for artifact in artifacts:
        state = parse_status(_entry_text(root, artifact), artifact.rel).state
        if state not in ("Ready", "Implemented"):
            continue
        for upstream in resolve_upstream(root, artifact, artifacts):
            if upstream.artifact is None:
                problems.append(f"上游未解析: {artifact.rel} ← {upstream.reason}")
                continue
            upstream_state = parse_status(
                _entry_text(root, upstream.artifact), upstream.artifact.rel
            ).state
            if upstream_state not in ("Ready", "Implemented"):
                problems.append(
                    f"上游未 Ready: {artifact.rel} ← {upstream.artifact.rel} "
                    f"状态={upstream_state or '未声明'}"
                )

    # (b) 三件套原子性
    topics: dict[str, list[Artifact]] = {}
    for artifact in artifacts:
        if artifact.layer in TRIO_LAYERS:
            topics.setdefault(artifact.topic, []).append(artifact)
    for topic in sorted(topics):
        members = topics[topic]
        states = {
            member.rel: parse_status(_entry_text(root, member), member.rel).state
            for member in members
        }
        if not any(value == "Implemented" for value in states.values()):
            continue
        for rel in sorted(states):
            if states[rel] != "Implemented":
                problems.append(
                    f"三件套未同时就绪: {rel} 状态={states[rel] or '未声明'}"
                    f"(同 topic「{topic}」的 PRD / Tech Design / Plan 必须同时 Implemented)"
                )

    # (c) 字段自洽
    for artifact in artifacts:
        text = _entry_text(root, artifact)
        for problem in _field_problems(parse_status(text, artifact.rel), parse_review(text, artifact.rel)):
            problems.append(f"{artifact.rel}: {problem}")

    return problems


def cmd_scan(root: Path, args) -> int:
    layer_filter = getattr(args, "layer", None)
    if layer_filter and layer_filter not in ("prd", "td", "plan", "test-case"):
        raise UsageError(f"--layer 取值非法: {layer_filter}")
    try:
        payload, dispatches = build_state(root, layer_filter)
    except OSError as exc:
        print(f"扫描失败: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if getattr(args, "check", False):
        problems = _consistency_problems(root)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        if problems:
            print("✗ 跨制品一致性检查未通过:", file=sys.stderr)
            for problem in problems:
                print(f"    - {problem}", file=sys.stderr)
            return EXIT_FAIL
        print(f"✓ 跨制品一致性检查通过(制品 {len(dispatches)} 个)")
        return EXIT_OK

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for item in dispatches:
            flag = "✓" if item.dispatchable else "○"
            print(
                f"{flag} {item.path} 状态={item.state or '未声明'} "
                f"许可={item.dependency_permission} 可调度={'是' if item.dispatchable else '否'}"
            )
            if item.missing:
                for reason in item.missing:
                    print(f"    缺: {reason}")
        print(f"✓ 扫描完成(制品 {len(dispatches)} 个;派生视图不落盘 —— 留痕 = 制品 + git 历史)")
    return EXIT_OK


# ----------------------------------------------------------------- criteria


def cmd_criteria(root: Path, args) -> int:
    repo_mode = bool(getattr(args, "repo", False))
    artifact_arg = getattr(args, "artifact", None)
    if repo_mode and artifact_arg:
        raise UsageError("`--repo` 与制品参数互斥:二选一(只跑仓库层判据 / 跑单个制品)")
    if not repo_mode and not artifact_arg:
        raise UsageError("需要一个制品参数,或用 `--repo` 只跑仓库层判据")

    criteria_path_ = criteria_path(root)
    try:
        criteria = load_criteria(criteria_path_)
    except CriteriaError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE

    if repo_mode:
        return _cmd_criteria_repo(root, criteria, args)

    artifact = _resolve_artifact(root, artifact_arg)
    document = _artifact_document(root, artifact)
    try:
        result = evaluate_layer(
            criteria, document, artifact.layer, _scoped_repo_documents(root, artifact.topic)
        )
    except CriteriaError as exc:
        # 判据参数非法(契约 §4.1.1)—— 显式失败,退出码 2,绝不静默放行。
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"制品: {artifact.rel}(层 {artifact.layer})")
        for claim in result.claims:
            print(f"  {'✓' if claim['passed'] else '✗'} {claim['id']} {claim['title']}")
        for item in result.failures:
            print(f"  ✗ 阻断失败 {item.criterion_id} @ {item.locate()}: {item.message}")
        for item in result.warnings:
            print(f"  ! 警告 {item.criterion_id} @ {item.locate()}: {item.message}")
        print("结论: " + ("通过" if result.passed else "不通过"))
    return EXIT_OK if result.passed else EXIT_FAIL


def _cmd_criteria_repo(root: Path, criteria: list[Criterion], args) -> int:
    """只跑仓库层判据 —— 与 `gate` 的仓库层同源(同一批判据、同一份受检集合)。

    退出码(与被删掉的行尾检查脚本一致):0=无违规 / 1=有仓库层违规 /
    2=判据缺失、判据非法,或判据里根本没有仓库层判据(那种情况**不放行**)。
    """
    try:
        files = _repo_text_files(root)
        row, lines, count = _repo_criteria_row(root, criteria, files)
    except CriteriaError as exc:
        # 判据参数非法(契约 §4.1.1)—— 显式失败,退出码 2,绝不静默放行。
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE
    if row is None:
        print("✗ 判据文件里没有仓库层判据(layer=repo)—— 无法执行仓库层检查", file=sys.stderr)
        return EXIT_USAGE
    passed = bool(row["passed"])
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "ok": passed,
                    "scope": "repo",
                    "target": "repo",
                    "passed": passed,
                    "failures": row["failures"],
                    "warnings": row["warnings"],
                    "files": count,
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    else:
        for line in lines:
            print(line)
        print(f"受检文件: {count}")
        print("结论: " + ("通过" if passed else "不通过"))
    return EXIT_OK if passed else EXIT_FAIL


# --------------------------------------------------------------------- gate


def _bash_command() -> list[str]:
    """挑一个能用的 bash。

    Windows 上 PATH 里的 `bash` 可能是 WSL 转发器(看不见 Windows 路径),
    因此优先用 Git 自带的 Git Bash;POSIX 上直接用 PATH 里的 bash。
    """
    if os.name == "nt":
        git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        if git_bash.is_file():
            return [str(git_bash)]
    found = shutil.which("bash")
    if found:
        return [found]
    return ["bash"]


def _to_posix(path: Path) -> str:
    """把 Windows 路径转成 Git Bash 能吃的 `/c/...` 形式。"""
    text = str(path)
    drive, _, tail = text.partition(":")
    if len(drive) == 1 and tail.startswith("\\"):
        return "/" + drive.lower() + tail.replace("\\", "/")
    return text.replace("\\", "/")


def _run_gate(root: Path, script: str, args: tuple[str, ...]) -> tuple[int, str, str]:
    """跑一个仓内门禁,返回 (退出码, stdout, stderr)。

    stdout 与 stderr **分开**返回:JSON 契约里的 `stdout_bytes` 要的是 stdout 自己的字节数。
    文本报告仍把两股合起来看(与历史输出一致),但那只是报告口径。
    """
    target = root / script
    if not target.is_file():
        return EXIT_USAGE, "", f"门禁脚本缺失: {script}"
    if script.endswith(".py"):
        command = [sys.executable, str(target), *args]
    else:
        command = [*_bash_command(), _to_posix(target), *args]
    completed = subprocess.run(
        command,
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return completed.returncode, (completed.stdout or ""), (completed.stderr or "")



# 仓库级判据不扫这些目录:版本控制内部目录、编排目录、运行缓存。
#
# 这里**不含 "tests"** —— 受检集合必须与被删掉的行尾检查脚本逐项对齐:
# 全部受版本控制的文件都进集合(含 `.gitattributes`、`.gitignore`、`scripts/tests/**`),
# 只按 NUL 字节嗅探跳过二进制。常量名保持不变 —— `scripts/acceptance/clone-verify.sh`
# 的白名单按这个名字引用。
REPO_TEXT_SKIP_PARTS = {".git", ".swarm", "__pycache__", "node_modules", "workspace"}


def _contains_nul(path: Path) -> bool:
    """文件里有没有 NUL 字节 —— 二进制嗅探,与被删的行尾脚本同口径。

    读不动(权限/IO 错误)的文件按二进制处理:跳过,不当作文本去套规则。
    """
    try:
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(65536)
                if not chunk:
                    return False
                if b"\x00" in chunk:
                    return True
    except OSError:
        return True


def _repo_text_files(root: Path) -> list[Path]:
    """仓库层判据的输入文件清单。

    优先 `git ls-files`(与 CI 一致,只看受版本控制的文件);
    不在 git 工作树里时退化为目录遍历。

    覆盖面与被删掉的行尾检查脚本逐项对齐:
    **全部**受版本控制的文件都进集合(含 `.gitattributes`、`.gitignore`、
    `scripts/tests/**`),只按 NUL 字节嗅探跳过二进制 —— 不按后缀白名单,
    也不排除测试目录(那会漏掉 31 个受版本控制的文件)。
    """
    listed: list[str] = []
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "-c", "core.quotePath=false", "ls-files"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if completed.returncode == 0:
            listed = [line for line in completed.stdout.splitlines() if line.strip()]
    except OSError:
        listed = []

    candidates: list[Path] = []
    if listed:
        candidates = [root / rel for rel in listed]
    else:
        candidates = sorted(path for path in root.rglob("*") if path.is_file())

    files: list[Path] = []
    for path in candidates:
        try:
            parts = path.resolve().relative_to(root.resolve()).parts
        except ValueError:
            parts = path.parts
        if any(part in REPO_TEXT_SKIP_PARTS for part in parts[:-1]):
            continue
        if not path.is_file():
            continue
        if _contains_nul(path):
            continue
        files.append(path)
    return files


def _repo_criteria_row(
    root: Path, criteria: list[Criterion], files: list[Path] | None = None
) -> tuple[dict | None, list[str], int]:
    """仓库层判据(layer=repo)求值 —— `gate` 与 `criteria --repo` 共用这一段。

    返回 (载荷行, 文本行, 受检文件数)。判据里没有仓库层判据时载荷行为 None,
    调用方据此跳过 —— 不产生多余输出,也不把「没有这条规则」当成通过。
    载荷行形状与 `gate --json` 的 criteria 行完全一致:
    {"scope": "repo", "target": "repo", "passed": bool, "failures": [...], "warnings": [...]}
    """
    if not any(item.layer == "repo" for item in criteria):
        return None, [], 0
    if files is None:
        files = _repo_text_files(root)
    document = Document.from_repo(root, files)
    result = evaluate(criteria, document, "repo")
    failures: list[str] = []
    warnings: list[str] = []
    lines: list[str] = []
    for item in result.failures:
        text = f"{item.criterion_id} @ {item.locate()}: {item.message}"
        failures.append(text)
        lines.append(f"    ✗ {text}")
    for item in result.warnings:
        text = f"{item.criterion_id} @ {item.locate()}: {item.message}"
        warnings.append(text)
        lines.append(f"    ! {text}")
    state = "✓" if result.passed else "✗"
    summary = f"{state} <repo>: {len(result.failures)} 阻断失败 / {len(result.warnings)} 警告"
    row = {
        "scope": "repo",
        "target": "repo",
        "passed": result.passed,
        "failures": failures,
        "warnings": warnings,
    }
    return row, [summary] + lines, len(files)


def _gate_payload(
    gates: list[dict],
    criteria_rows: list[dict],
    artifact_rows: list[dict],
    failures: int,
    fatal: bool,
) -> dict:
    """`gate --json` 的载荷 —— 顶层只有这 5 个键(契约 §8)。"""
    return {
        "ok": not fatal and failures == 0,
        "failures": failures,
        "gates": gates,
        "criteria": criteria_rows,
        "artifacts": artifact_rows,
    }


def _collect_gate_report(root: Path) -> tuple[dict, list[str], list[str]]:
    """跑完全部门禁 + 判据 + 制品自洽性。

    返回 (JSON 载荷, 文本输出行, 致命错误行)。**收集与打印分离**:
    `gate` 打印文本行,`gate --json` 打印同一个载荷 —— 两种呈现来自同一次运行,
    所以判定与退出码不可能分叉。
    """
    lines: list[str] = []
    gates: list[dict] = []
    criteria_rows: list[dict] = []
    artifact_rows: list[dict] = []
    failures = 0

    lines.append("— 仓内门禁 —")
    for script, gate_args in GATE_SCRIPTS:
        code, stdout, stderr = _run_gate(root, script, gate_args)
        merged = (stdout + stderr).strip()  # 文本渲染口径:两股合起来(与历史输出一致)
        soft = SOFT_FAIL_CODES.get(script)
        soft_hit = soft is not None and code == soft
        label = "✓" if code == 0 else ("!" if soft_hit else "✗")
        lines.append(f"{label} {script} {' '.join(gate_args)} → exit {code}")
        if merged:
            for line in merged.splitlines():
                lines.append(f"    {line}")
        if code != 0 and not soft_hit:
            failures += 1
        gates.append(
            {
                "script": script,
                "args": list(gate_args),
                "exit_code": code,
                "stdout_bytes": len(stdout.encode("utf-8")),
                "soft_fail": soft is not None,
                # output = stdout 原文(契约 §A1);stderr 单列,因为 check-doc-links.py
                # 把整份报告写在 stderr(stdout=0)—— 少一栏就等于丢掉它的输出。
                "output": stdout,
                "stderr": stderr,
            }
        )

    lines.append("— 判据 —")
    criteria_file = criteria_path(root)
    try:
        criteria = load_criteria(criteria_file)
    except CriteriaError as exc:
        fatal = [f"✗ {exc}", "✗ 判据文件缺失或非法 —— 门禁 fail-closed(不放行)"]
        return _gate_payload(gates, [], [], failures + 1, True), lines, fatal

    artifacts = discover_artifacts(root)
    repo_docs = _repo_documents(root)
    try:
        for artifact in artifacts:
            document = _artifact_document(root, artifact)
            result = evaluate(criteria, document, artifact.layer)
            state = "✓" if result.passed else "✗"
            lines.append(
                f"{state} {artifact.rel}: {len(result.failures)} 阻断失败 / {len(result.warnings)} 警告"
            )
            row_failures: list[str] = []
            for item in result.failures:
                text = f"{item.criterion_id} @ {item.locate()}: {item.message}"
                lines.append(f"    ✗ {text}")
                row_failures.append(text)
            row_warnings: list[str] = []
            for item in result.warnings:
                text = f"{item.criterion_id} @ {item.locate()}: {item.message}"
                lines.append(f"    ! {text}")
                row_warnings.append(text)
            if not result.passed:
                failures += 1
            criteria_rows.append(
                {
                    "scope": "artifact",
                    "target": artifact.rel,
                    "passed": result.passed,
                    "failures": row_failures,
                    "warnings": row_warnings,
                }
            )

        # 跨层判据(scope=repo):按层求值一次,不是按制品 —— 它是层不变式
        for layer in _repo_scope_layers(criteria):
            result = evaluate_repo(criteria, layer, repo_docs)
            state = "✓" if result.passed else "✗"
            lines.append(
                f"{state} <跨层 {layer}>: {len(result.failures)} 阻断失败 / {len(result.warnings)} 警告"
            )
            row_failures = []
            for item in result.failures:
                text = f"{item.criterion_id} @ {item.locate()}: {item.message}"
                lines.append(f"    ✗ {text}")
                row_failures.append(text)
            row_warnings = []
            for item in result.warnings:
                text = f"{item.criterion_id} @ {item.locate()}: {item.message}"
                lines.append(f"    ! {text}")
                row_warnings.append(text)
            if not result.passed:
                failures += 1
            criteria_rows.append(
                {
                    "scope": "layer",
                    "target": layer,
                    "passed": result.passed,
                    "failures": row_failures,
                    "warnings": row_warnings,
                }
            )

        # 仓库层判据(layer=repo)对整个仓求值,不对单个制品求值。
        # 与 `criteria --repo` 共用 `_repo_criteria_row` —— 同一批判据、同一份受检集合。
        repo_row, repo_lines, _repo_count = _repo_criteria_row(root, criteria)
        if repo_row is not None:
            lines.extend(repo_lines)
            if not repo_row["passed"]:
                failures += 1
            criteria_rows.append(repo_row)
    except CriteriaError as exc:
        # 判据参数非法(契约 §4.1.1)—— 显式失败,退出码 2,绝不静默放行。
        fatal = [f"✗ {exc}", "✗ 判据参数非法 —— 门禁 fail-closed(不放行)"]
        return _gate_payload(gates, criteria_rows, artifact_rows, failures + 1, True), lines, fatal

    # 制品自洽性: 状态块 + 复审块(与 verify 共用 _field_problems)。
    # 契约里的规则如果只写在 verify 里, CI 跑的却是 gate —— 那就是假绿。
    lines.append("— 制品自洽性 —")
    for artifact in artifacts:
        text = _entry_text(root, artifact)
        problems = _field_problems(
            parse_status(text, artifact.rel), parse_review(text, artifact.rel)
        )
        state = "✓" if not problems else "✗"
        lines.append(f"{state} {artifact.rel}: {len(problems)} 处不自洽")
        for problem in problems:
            lines.append(f"    ✗ {problem}")
        if problems:
            failures += 1
        artifact_rows.append({"artifact": artifact.rel, "problems": list(problems)})

    # F9:派生视图**不落盘** —— 留痕 = 制品 + git 历史(不再写 control/state.json)。
    return _gate_payload(gates, criteria_rows, artifact_rows, failures, False), lines, []


def cmd_gate(root: Path, args) -> int:
    """全仓门禁。`--json` 只改变**呈现**,不改判定。

    文本模式的输出与历史版本逐字节一致;`--json` 时 stdout 只有**一个** JSON 对象。
    """
    as_json = bool(getattr(args, "json", False))
    payload, lines, fatal = _collect_gate_report(root)
    if as_json:
        print(json.dumps(payload, ensure_ascii=False))
        for message in fatal:
            print(message, file=sys.stderr)
        if fatal:
            return EXIT_USAGE
        return EXIT_FAIL if payload["failures"] else EXIT_OK
    for line in lines:
        print(line)
    for message in fatal:
        print(message, file=sys.stderr)
    if fatal:
        return EXIT_USAGE
    if payload["failures"]:
        print(f"✗ 门禁未通过: {payload['failures']} 项")
        return EXIT_FAIL
    print("✓ 全部门禁通过")
    return EXIT_OK


# ------------------------------------------------------------------ advance


def _basis_from_criteria(criteria: list[Criterion], layer: str, result: CriteriaResult) -> str | None:
    """判据授权来源:该层通过的全部 blocking 判据 id。"""
    passed = {claim["id"] for claim in result.claims if claim["passed"]}
    ids = [
        item.id
        for item in criteria
        if item.layer == layer and item.blocking and item.id in passed
    ]
    if not ids:
        return None
    return "criteria:" + ",".join(ids)


def _trio_siblings(artifacts: list[Artifact], target: Artifact) -> list[Artifact]:
    """同 topic、不同层(prd / td / plan)的兄弟制品。

    只认**已经存在**的兄弟:缺失的层不是阻塞项(一个仓库可能只有 PRD 一层)。
    同 topic 的多个实例(不同日期的同名 topic)都算兄弟 —— 任一未就位即整组不就位。
    排序固定 prd → td → plan,保证提示与证据顺序稳定。
    """
    order = {layer: index for index, layer in enumerate(TRIO_LAYERS)}
    siblings = [
        art
        for art in artifacts
        if art.topic == target.topic
        and art.layer in TRIO_LAYERS
        and art.layer != target.layer
    ]
    return sorted(siblings, key=lambda art: (order[art.layer], art.rel))


# --------------------------------------------------------------- 写入安全(S1 / S4)
#
# 「半写」防护的加强(Round 15):
# - 校验期间目标文件可能被别处改动,校验用的判据也可能被换掉
#   ⇒ 写盘前**重读并比对**决策输入,漂移就拒绝写入(退出码 1,零写入);
# - 写盘本身走「同目录临时文件 + os.replace」原子替换,不留半截文件。
# 比对以**内容摘要**为准(不是 mtime):`git checkout` 之类只动时间戳不动内容的
# 情形不应被误判成漂移。


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """原子写:同目录临时文件 → fsync → `os.replace`(同卷 ⇒ 原子替换)。

    失败时清掉临时文件,目标文件保持原样(不留半截文件)。
    """
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        with tmp.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _snapshot_inputs(items: list[tuple[str, Path]]) -> dict[str, tuple[Path, str | None]]:
    """决策输入快照:标签 → (路径, 内容 sha256)。"""
    return {label: (path, _task_file_digest(path)) for label, path in items}


def _snapshot_drift(snapshot: dict[str, tuple[Path, str | None]]) -> list[str]:
    """返回与快照内容不一致的决策输入标签(被改 / 被删 / 新建)。"""
    drifted: list[str] = []
    for label, (path, digest) in snapshot.items():
        if _task_file_digest(path) != digest:
            drifted.append(label)
    return drifted


def cmd_advance(root: Path, args) -> int:
    target_state = args.to
    if target_state not in ("Ready", "Implemented", "Deprecated"):
        raise UsageError(f"--to 取值非法: {target_state}(允许 Ready/Implemented/Deprecated)")

    artifact = _resolve_artifact(root, args.artifact)
    try:
        criteria = load_criteria(criteria_path(root))
    except CriteriaError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE

    # S4:决策输入快照 —— 目标制品 + 判据集(上游与兄弟制品在解析后补进来)。
    # 写盘前重比对:漂移 ⇒ 拒绝写入(退出码 1,零写入)。
    snapshot = _snapshot_inputs(
        [
            (f"目标制品 {artifact.rel}", artifact.entry),
            ("判据集 schema/criteria.json", criteria_path(root)),
        ]
    )

    document = _artifact_document(root, artifact)
    try:
        result = evaluate_layer(
            criteria, document, artifact.layer, _scoped_repo_documents(root, artifact.topic)
        )
    except CriteriaError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE

    actor = (args.actor or "agent:ssdctl").strip()
    problems: list[str] = []

    # R-3 / INV-3:`--actor` 只接受 `agent:<id>` 形态 —— 人工署名写在制品的
    # `## 复审 (Review)` 段内,机器既不代填、也不覆盖。人与 agent 跑的是同一条命令。
    if not _AGENT_ACTOR_RE.match(actor):
        problems.append(
            f"`--actor` 只接受 `agent:<id>` 形态: {actor!r}"
            " —— 人工署名请先写在制品的 `## 复审 (Review)` 段内,再跑同一条 advance"
        )

    original_text = _entry_text(root, artifact)
    existing_review = parse_review(original_text, artifact.rel)
    waived_ids = known_issue_ids(existing_review)
    has_review_section = section_span(original_text.split("\n"), REVIEW_HEADING_KEY) is not None
    # 机器写复审块的条件:段在、但没有署名(人工写了署名 ⇒ 机器不覆盖)。
    machine_writes_review = has_review_section and not existing_review.reviewer
    if not has_review_section and not existing_review.reviewer:
        problems.append(f"制品 {artifact.rel} 缺少 `## 复审 (Review)` 段 —— 无法写入复审块")

    # Implemented / Deprecated 需要一条 `external:` 依据:
    # 来自 `--external <ref>`,或制品正文里出现的 `external:<ref>` token(取第一个)。
    shared_external: str | None = None
    if target_state in ("Implemented", "Deprecated"):
        refs: list[str] = []
        flag = (getattr(args, "external", None) or "").strip()
        if flag:
            refs.append(flag if flag.startswith("external:") else f"external:{flag}")
        refs.extend(util.external_refs(original_text))
        if not refs:
            problems.append(
                f"进入 {target_state} 需要 `external:` 依据 —— "
                "用 `--external <ref>` 或在制品正文写 `external:<ref>`"
            )
        else:
            shared_external = refs[0]

    # 复审块取值(F9):机器只在复审块**为空**时写 —— 已有署名(人工写的)原样保留。
    reviewer = actor
    method = "外部事实" if shared_external else "自动判据"
    if method not in REVIEW_METHODS:
        method = "自动判据"
    conclusion = "通过"
    review_date = _now().strftime("%Y-%m-%d")
    timestamp = util.now_iso()
    subject = actor  # INV-3:状态主体永远是 agent:<id>,机器不写 human:

    # 判据求值分两遍(F9 死锁修复):
    # 第 1 遍按**现状**求值 —— 用来算 `criteria:` 授权依据。
    document = _artifact_document(root, artifact)
    try:
        result = evaluate_layer(
            criteria, document, artifact.layer, _scoped_repo_documents(root, artifact.topic)
        )
    except CriteriaError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE
    criteria_basis = _basis_from_criteria(criteria, artifact.layer, result)

    # 第 2 遍按**机器写完之后**的模拟文本复算 —— 阻断/警告闸门以这一遍为准。
    # 少了这一遍,「复审段只有标题、4 行都没有」时复审块那几条阻断判据会在
    # 机器写复审块之前就失败 ⇒ 机器永远走不到写复审块那一步(死锁)。
    # 复算只改内存里的文本,失败仍然是零文件改动。
    if machine_writes_review:
        simulated_text = apply_status_block(
            original_text,
            render_status_block(target_state, subject, timestamp, criteria_basis or ""),
        )
        simulated_text = apply_review_block(
            simulated_text, render_review_block(reviewer, review_date, conclusion, method)
        )
        simulated_doc = _simulated_document(root, artifact, simulated_text)
        try:
            result = evaluate_layer(
                criteria,
                simulated_doc,
                artifact.layer,
                _scoped_repo_documents(
                    root, artifact.topic, simulated=(artifact, simulated_doc)
                ),
            )
        except CriteriaError as exc:
            print(f"✗ {exc}", file=sys.stderr)
            return EXIT_USAGE
        criteria_basis = _basis_from_criteria(criteria, artifact.layer, result) or criteria_basis

    # §5.2 规则 1 + 2:blocking 判据必须全绿;非阻断失败必须被复审段的「已知问题」行点名。
    if target_state in ("Ready", "Implemented"):
        for item in result.failures:
            problems.append(f"阻断判据未通过 {item.criterion_id} @ {item.locate()}: {item.message}")
        for item in result.warnings:
            if item.criterion_id in waived_ids:
                continue
            problems.append(
                f"警告判据 {item.criterion_id} @ {item.locate()} 未被复审段点名 —— "
                f"请在 `## 复审 (Review)` 段内写 "
                f"`> **已知问题**: {item.criterion_id} — <说明>` 后重跑({item.message})"
            )

    # §5.2 规则 3:跨层推进时上游必须 Ready
    artifacts = discover_artifacts(root)
    upstreams = resolve_upstream(root, artifact, artifacts)
    if target_state in ("Ready", "Implemented"):
        for item in upstreams:
            if item.artifact is None:
                problems.append(f"上游未解析:{item.reason}")
                continue
            state = parse_status(_entry_text(root, item.artifact), item.artifact.rel).state
            if state not in ("Ready", "Implemented"):
                problems.append(
                    f"上游未 Ready:{item.artifact.rel} 状态={state or '未声明'}"
                )

    # 上游制品进快照:它们的层状态是本次推进的前置判断依据。
    for item in upstreams:
        if item.artifact is None:
            continue
        snapshot[f"上游制品 {item.artifact.rel}"] = (
            item.artifact.entry,
            _task_file_digest(item.artifact.entry),
        )

    # §5.2 规则 5(WORKFLOW.md §5「三件套一致性规则」):
    # PRD / Tech Design / Plan 必须**同时**进入 Implemented —— 不允许单层先 Implemented。
    # 只对**已存在**的兄弟生效:缺失的层不是阻塞项(仓库可能只有 PRD 一层)。
    # test-case 独立于三件套生命周期(AGENTS.md §3.3),不参与这条规则。
    trio_siblings: list[Artifact] = []
    if target_state == "Implemented" and artifact.layer in TRIO_LAYERS:
        for sibling in _trio_siblings(artifacts, artifact):
            sibling_state = parse_status(_entry_text(root, sibling), sibling.rel).state
            if sibling_state == "Ready":
                trio_siblings.append(sibling)
            elif sibling_state == "Implemented":
                continue  # 已经就位,不动它
            else:
                problems.append(
                    f"三件套未同时就绪:兄弟制品 {sibling.rel} 状态={sibling_state or '未声明'}"
                    f"(PRD / Tech Design / Plan 必须同时进入 Implemented)"
                )

    # 兄弟制品也进快照:三件套同时推进时它们同样会被写。
    for sibling in trio_siblings:
        snapshot[f"兄弟制品 {sibling.rel}"] = (
            sibling.entry,
            _task_file_digest(sibling.entry),
        )

    # §5.2 规则 4(F9):授权来源只剩两种 —— `criteria:`(判据全绿)与 `external:`(外部事实)。
    basis_items: list[str] = []
    if target_state in ("Ready", "Implemented") and criteria_basis:
        basis_items.append(criteria_basis)

    if shared_external:
        basis_items.append(shared_external)

    # 兄弟制品的状态依据:同一份外部事实依据(一次外部实现、三层规格),
    # 不替兄弟编造 criteria 依据 —— 那是目标层自己的判据。
    sibling_basis: list[str] = []
    if shared_external:
        sibling_basis.append(shared_external)
    for sibling in trio_siblings:
        if not sibling_basis:
            problems.append(f"兄弟制品 {sibling.rel} 没有可用的状态依据(缺 external: 依据)")
        elif section_span(_entry_text(root, sibling).split("\n"), REVIEW_HEADING_KEY) is None:
            problems.append(f"兄弟制品 {sibling.rel} 缺少 `## 复审 (Review)` 段 —— 无法写入复审块")

    # Deprecated 的状态依据必须是 external:(F9 取代原 decision:)
    if target_state == "Deprecated":
        if not any(item.startswith("external:") for item in basis_items):
            problems.append("进入 Deprecated 的状态依据必须是 `external:`,不能用 `criteria:`")

    if not basis_items:
        problems.append("没有可用授权来源(判据没有可引用的授权,也没有 external: 依据)")

    if problems:
        print(f"✗ 不允许推进 {artifact.rel} → {target_state}:", file=sys.stderr)
        for problem in problems:
            print(f"    - {problem}", file=sys.stderr)
        print("  (目标文件未做任何修改)", file=sys.stderr)
        return EXIT_FAIL

    # 本次转换要写的制品:目标 + 已在 Ready 的兄弟(三件套同时进入 Implemented)。
    # 每个制品各自算自己的正文与依据 —— 兄弟用同一份外部事实依据。
    writes: list[tuple[Artifact, str, list[str], str]] = []
    for art, basis in [(artifact, basis_items)] + [(sib, sibling_basis) for sib in trio_siblings]:
        text = apply_status_block(
            _entry_text(root, art),
            render_status_block(target_state, subject, timestamp, ",".join(basis)),
        )
        if parse_review(text, art.rel).reviewer:
            review_note = "原样保留(复审块已有署名,机器不覆盖)"
        else:
            text = apply_review_block(
                text, render_review_block(reviewer, review_date, conclusion, method)
            )
            review_note = (
                f"机器写入 评审人={reviewer} 日期={review_date} 结论={conclusion} 方式={method}"
            )
        writes.append((art, text, basis, review_note))

    plan: list[list[str]] = []
    for art, _text, basis, review_note in writes:
        plan.append(
            [
                f"制品: {art.rel}",
                f"目标状态: {target_state}",
                f"状态主体: {subject}",
                f"状态依据: {','.join(basis)}",
                f"复审块: {review_note}",
            ]
        )
    if args.dry_run:
        print("— 计划(未写任何文件) —")
        for block in plan:
            for line in block:
                print(f"  {line}")
        return EXIT_OK

    # S4:写盘前重比对决策输入 —— 漂移 ⇒ 拒绝写入(退出码 1,零写入)。
    drifted = _snapshot_drift(snapshot)
    if drifted:
        print("✗ 决策输入在校验后发生变化,拒绝写入(快照漂移):", file=sys.stderr)
        for label in drifted:
            print(f"    - {label}", file=sys.stderr)
        print("  (目标文件未做任何修改)", file=sys.stderr)
        return EXIT_FAIL

    # F9 留痕:状态块 + 复审块 + git 历史 —— 不再写 `control/evidence/**`。
    # 半写防护:目标文件写失败 ⇒ 报出已写入的清单,请人工核对(不再有证据链兜底)。
    written: list[Artifact] = []
    for art, new_text, _basis, _note in writes:
        try:
            _atomic_write_bytes(art.entry, new_text.encode("utf-8"))
        except OSError as exc:
            print(f"✗ 目标文件写入失败: {exc}", file=sys.stderr)
            if written:
                print(
                    "    已写入: " + ", ".join(item.rel for item in written) + "(请人工核对)",
                    file=sys.stderr,
                )
            else:
                print("    (目标文件未做任何修改)", file=sys.stderr)
            return EXIT_USAGE
        written.append(art)

    print("— 已推进 —")
    for block in plan:
        for line in block:
            print(f"  {line}")
    print("  留痕: 制品状态块 + 复审块 + git 历史")
    return EXIT_OK
def _entry_text(root: Path, artifact: Artifact) -> str:
    try:
        return artifact.entry.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


# -------------------------------------------------------------------- queue


def cmd_queue(root: Path, args) -> int:
    artifact = _resolve_artifact(root, args.artifact)
    try:
        criteria = load_criteria(criteria_path(root))
    except CriteriaError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE
    document = _artifact_document(root, artifact)
    try:
        result = evaluate_layer(
            criteria, document, artifact.layer, _scoped_repo_documents(root, artifact.topic)
        )
    except CriteriaError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_USAGE
    items = result.failures + result.warnings
    if not items:
        print(f"✓ {artifact.rel}:没有待裁决项")
        return EXIT_FAIL
    if args.json:
        print(
            json.dumps(
                {
                    "artifact": artifact.rel,
                    "items": [item.as_dict() for item in items],
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(f"{artifact.rel}:待裁决 {len(items)} 项")
        for item in items:
            tag = "阻断" if item.blocking else "警告"
            print(f"  [{tag}] {item.criterion_id} @ {item.locate()}: {item.message}")
    return EXIT_OK


# -------------------------------------------------------------------- verify


def _field_problems(status, review) -> list[str]:
    """制品自身的字段自洽性(状态块 §3.1 + 复审块 §3.2)。

    `cmd_verify` 与 `cmd_gate` 共用这一份判定 —— 两处说同一件事,
    免得出现「verify 说没问题、gate 说有问题」的门禁空洞。

    判定口径与 `scripts/check-md-schema.py` 的 `check_status_meta` /
    `check_review_block` 一致。
    """
    problems: list[str] = []

    if status.state is None:
        problems.append("制品没有状态行")
    elif status.state not in ("Draft", "Ready", "Implemented", "Deprecated"):
        problems.append(f"状态值非法: {status.state}")

    # 状态块: Draft / Deprecated 可缺省后三行, 但写了就必须合法
    if status.subject and not _STATE_SUBJECT_RE.match(status.subject):
        problems.append(f"`状态主体` 非法: {status.subject} (应为 agent:<id> 或 human:<handle>)")
    if status.timestamp and not _STATE_TIME_RE.match(status.timestamp):
        problems.append(f"`状态时间` 不是带时区的 ISO-8601: {status.timestamp}")
    if status.basis:
        valid, invalid = parse_basis(status.basis)
        for item in invalid:
            problems.append(f"`状态依据` 项 `{item}` 不在 criteria:/external: 之中")
        if status.state == "Deprecated" and any(item.startswith("criteria:") for item in valid):
            problems.append("`状态依据` 在 Deprecated 态只能是 external:,不能用 criteria:")

    if status.state in ("Ready", "Implemented"):
        for name, value in (
            ("状态主体", status.subject),
            ("状态时间", status.timestamp),
            ("状态依据", status.basis),
        ):
            if not value:
                problems.append(f"状态 ≥ Ready 时 `{name}` 必须非空")
        for name, value in (
            ("评审人", review.reviewer),
            ("评审日期", review.review_date),
            ("评审结论", review.conclusion),
            ("评审方式", review.method),
        ):
            if not value:
                problems.append(f"状态 ≥ Ready 时 `{name}` 必须非空")
        if review.conclusion and review.conclusion not in REVIEW_CONCLUSIONS:
            problems.append(f"`评审结论` 取值非法: {review.conclusion}")
        if review.method and review.method not in REVIEW_METHODS:
            problems.append(f"`评审方式` 取值非法: {review.method}")
        if review.reviewer and review.reviewer.startswith("agent:") and review.method == "人工介入":
            problems.append("`评审人` 是 agent:* 时 `评审方式` 不能是 人工介入")
    problems.extend(known_issue_shape_problems(review))

    return problems


def cmd_verify(root: Path, args) -> int:
    artifact = _resolve_artifact(root, args.artifact)
    text = _entry_text(root, artifact)
    status = parse_status(text, artifact.rel)
    review = parse_review(text, artifact.rel)
    problems: list[str] = _field_problems(status, review)

    if problems:
        print(f"✗ {artifact.rel} 不一致:", file=sys.stderr)
        for problem in problems:
            print(f"    - {problem}", file=sys.stderr)
        return EXIT_FAIL
    print(f"✓ {artifact.rel} 一致(状态 {status.state})")
    return EXIT_OK


# ------------------------------------------------------------ 任务派发(Round 5 · 契约 §6)
#
# 两个状态轴,不得混用(契约 §6.2):
#   任务状态机 = Todo | Doing | Done | Blocked | Dropped  —— 本节;真源 `lib/tasks.py` 的 TASK_STATES
#   层状态机   = Draft | Ready | Implemented | Deprecated —— 真源 `lib/artifacts.py` 的 STATES
#
# 任务表「状态」列的**唯一**写入口 = `ssdctl task advance`(契约 §6.8)。
# 写其它东西(派发、回收、续跑)不在本轮实现范围(冻结 §3.7)。

TASK_GATE_CMD = "bash scripts/ssdctl.sh gate"
TASK_UNIT_TEST_CMD = "python -m unittest discover -s scripts/tests -t scripts/tests"
TASK_ACTOR_RE = re.compile(r"^(agent:[A-Za-z0-9._-]+|human:[A-Za-z0-9._-]+)$")
TASK_LEDGER_STATUS = {
    "Doing": "claimed",
    "Done": "succeeded",
    "Blocked": "failed",
    "Dropped": "failed",
}


def _task_plan_file(root: Path, raw: str | None) -> Path:
    """定位任务表所在的 Plan 制品。`--plan` 缺省时取仓内唯一的 Plan。"""
    if raw:
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = root / candidate
        if not candidate.is_file():
            raise UsageError(f"找不到 Plan 制品: {raw}")
        return candidate
    plans = [item for item in discover_artifacts(root) if item.layer == "plan"]
    if not plans:
        raise UsageError("仓内没有 Plan 制品;用 --plan <path> 指定")
    if len(plans) > 1:
        listed = ", ".join(item.rel for item in plans)
        raise UsageError(f"仓内有多个 Plan 制品,请用 --plan 指定: {listed}")
    return plans[0].entry


def _task_read_plan(root: Path, plan: Path) -> tuple[str, str]:
    """读 Plan 制品原文与仓内相对路径(按字节读,行尾逐字保留)。"""
    rel = relative_to_root(plan, root)
    try:
        raw = plan.read_bytes()
    except OSError as exc:
        raise UsageError(f"Plan 制品不可读: {rel} ({exc})") from exc
    try:
        return raw.decode("utf-8"), rel
    except UnicodeDecodeError as exc:
        raise UsageError(f"Plan 制品不是 UTF-8: {rel} ({exc})") from exc


def _task_records(text: str, rel: str):
    """解析任务表(6 列旧表与 8 列新表都吃)。

    附带 B-21 的**覆盖自洽核对**:任务表「验证」列里的每个 `V-n` 覆盖引用,
    必须落在该用例的 `**覆盖变更**` 区间内(冻结 §3.4 / 契约 §8 B-21)。
    不自洽 ⇒ UsageError,消息指名任务、`V-n` 与该用例的覆盖区间。
    `task scan` / `task advance` / `task brief` 都走这里 ⇒ 两条路径一起失败。
    """
    try:
        records = tasks_mod.parse_task_table(text, plan_path=rel)
    except tasks_mod.TaskError as exc:
        problems = getattr(exc, "problems", None) or [str(exc)]
        raise UsageError("; ".join(str(item) for item in problems)) from exc
    try:
        cases = tasks_mod.parse_cases(text)
    except tasks_mod.TaskError as exc:
        problems = getattr(exc, "problems", None) or [str(exc)]
        raise UsageError("; ".join(str(item) for item in problems)) from exc
    problems = []
    for record in records:
        try:
            tasks_mod.resolve_covering_cases(record, cases)
        except tasks_mod.TaskError as exc:
            problems.extend(getattr(exc, "problems", None) or [str(exc)])
    if problems:
        raise UsageError("; ".join(str(item) for item in problems))
    return records


def _task_layer_state(text: str, rel: str) -> str:
    """Plan 制品的层状态(层状态机那一轴)。"""
    status = parse_status(text, rel)
    return (getattr(status, "state", "") or "").strip()


def _task_write_set(record) -> tuple[str, ...]:
    """写集 = 任务表「文件路径」列(契约 §6.3);切分口径委派 `tasks.split_write_set`。"""
    return tasks_mod.split_write_set(record.file_path or "")


def _task_find(records, task_id: str):
    wanted = (task_id or "").strip()
    for record in records:
        if record.task_id == wanted:
            return record
    known = ", ".join(record.task_id for record in records)
    raise UsageError(f"未知任务 id: {wanted!r};本 Plan 的任务 id: {known or '(无)'}")


def _task_attempts(root: Path):
    """读 attempt 账本(契约 §6.7);账本不存在 = 还没有记录。"""
    path = ledger_mod.ledger_path(root)
    if not path.is_file():
        return ()
    try:
        return ledger_mod.read_attempts(root)
    except ledger_mod.LedgerError as exc:
        raise UsageError(f"attempt 账本不可读: {path} ({exc})") from exc


def _task_next_attempt(root: Path, task_id: str) -> int | None:
    """下一条 attempt 账本行的序号:第 1 行 `null`,第 2 行 `1`,第 3 行 `2`……(契约 §6.7)。

    序号按**该任务的账本行序**递增:已写行数 = 下一个序号(0 行 ⇒ `null`)。
    注意:不能用「已有非空 attempt 的最大值 + 1」——首行的 `null` 不可见,
    那样第二次派发又会拿到 `null`(序号不递增)。
    """
    rows = sum(1 for item in _task_attempts(root) if item.task_id == task_id)
    return None if rows == 0 else rows


def _task_dispatched_ids(root: Path, records) -> set[str]:
    """已派任务 = 状态已是 Doing / Done 的任务 ∪ 账本里未终结 attempt 的任务。"""
    ids = {record.task_id for record in records if record.state in ("Doing", "Done")}
    claimed, running = ledger_mod.rebuild_views(_task_attempts(root))
    return ids | set(claimed) | set(running)


def _task_abs(path: Path) -> str:
    """绝对路径的规范化正斜杠形态(坐标系里路径的唯一表示)。"""
    return Path(os.path.normpath(os.path.abspath(str(path)))).as_posix()


def _task_warn(message: str) -> None:
    """指名告警(采集类问题:不静默当空集)。"""
    print(f"⚠ {message}", file=sys.stderr)


def _task_repo_specs(root: Path) -> tuple[RepoSpec, ...]:
    """§1.1 登记的仓库(永远含 A ⇒ 仓根);清单不可解析时退回 A 行并告警。"""
    try:
        return paths_mod.repo_specs(root)
    except RepoSpecError as exc:  # pragma: no cover - repo_specs 本身不抛
        _task_warn(f"§1.1 仓库清单不可解析,本轮只按 A 仓采集: {exc}")
        return (RepoSpec("A", Path(os.path.abspath(str(root)))),)


def _task_git_root(local: Path) -> Path | None:
    """一个目录所在 git 仓的根;不是 git 仓 / git 不可用 ⇒ None。"""
    try:
        completed = subprocess.run(
            ["git", "-C", str(local), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    text = completed.stdout.strip()
    return Path(text) if text else None


def _task_status_paths(payload: str) -> list[str]:
    """`git status --porcelain -z` 的输出 ⇒ 路径列表(重命名 / 复制取新路径)。"""
    entries = payload.split("\0")
    paths: list[str] = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if not entry:
            continue
        if entry[:1] in ("R", "C"):
            index += 1  # 重命名 / 复制:下一个条目是旧路径
        path = entry[3:].strip()
        if path:
            paths.append(path.replace("\\", "/"))
    return paths


def _task_is_own_git_root(local: Path, git_root: Path | None) -> bool:
    """登记仓自带 `.git`(本地路径就是自己的 git 根)⇒ 它是一个**独立仓**。

    R11-D1(采集跳过嵌套仓目录条目)与 R13-D1(旧基线不豁免独立仓子树)共用这一份
    判定:两处名单必须一致,否则采集跳过名单与豁免名单会分叉。
    """
    return git_root is not None and _task_abs(git_root) == _task_abs(local)


def _task_own_git_roots(root: Path) -> dict[str, str]:
    """登记仓中「自带 `.git`」的仓根:绝对路径 → 仓库标识(R13-D1)。

    独立仓在父仓视角下只是一条目录条目(`?? 目录/`),它的内容由**该仓自己的
    git 状态**逐文件给出 ⇒ 旧账本行里的同名目录条目不得再对子树授予豁免。
    """
    roots: dict[str, str] = {}
    for spec in _task_repo_specs(root):
        local = spec.local_path
        if not local.exists():
            continue
        if _task_is_own_git_root(local, _task_git_root(local)):
            roots[_task_abs(local)] = spec.id
    return roots


def _task_repo_dirty(root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """逐仓采集脏文件(绝对路径)+ 采集告警(R10-D3)。

    每个 §1.1 登记仓在自己的 git 根里采集 `git status --porcelain -z -uall`
    (`-uall` 把未跟踪目录展开成逐文件条目);某仓不存在 / 不是 git 仓 /
    采集失败 ⇒ 记**指名告警**,不静默当空集。

    **嵌套仓的目录条目跳过**(R11-D1):登记仓若自带 `.git`(本地路径就是自己的
    git 根),父仓的 `git status` **不会进入它**,只报一个目录条目(如 `?? sdd/`);
    该条目不是父仓的文件级改动(父仓压根看不到嵌套仓内部),嵌套仓自己的改动
    由该仓自己的采集逐文件给出 ⇒ 跳过它,避免把整个嵌套仓误判成越界改动。
    未登记的嵌套目录**不跳过**(那是仓外物,仍要能被发现)。
    """
    specs = _task_repo_specs(root)
    git_roots: list[tuple[RepoSpec, Path | None]] = []
    for spec in specs:
        local = spec.local_path
        if not local.exists():
            git_roots.append((spec, None))
            continue
        git_roots.append((spec, _task_git_root(local)))
    nested: set[str] = set()
    for spec, git_root in git_roots:
        if _task_is_own_git_root(spec.local_path, git_root):
            nested.add(_task_abs(spec.local_path))
    collected: set[str] = set()
    warnings: list[str] = []
    for spec, git_root in git_roots:
        local = spec.local_path
        if not local.exists():
            warnings.append(f"仓库 {spec.id} 的本地路径不存在,脏文件未采集: {local}")
            continue
        if git_root is None:
            warnings.append(
                f"仓库 {spec.id} 的本地路径不是 git 仓或 git 不可用,脏文件未采集: {local}"
            )
            continue
        prefix = ""
        try:
            prefix = local.resolve().relative_to(git_root.resolve()).as_posix()
        except ValueError:
            prefix = ""
        command = ["git", "-C", str(git_root), "status", "--porcelain", "-z", "-uall"]
        if prefix:
            command += ["--", prefix]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except (OSError, subprocess.SubprocessError) as exc:
            warnings.append(f"仓库 {spec.id} 的脏文件采集失败: {local} ({exc})")
            continue
        if completed.returncode != 0:
            warnings.append(
                f"仓库 {spec.id} 的脏文件采集失败(git 退出码 {completed.returncode}): {local}"
            )
            continue
        for relative in _task_status_paths(completed.stdout):
            absolute = _task_abs(git_root / relative)
            if absolute in nested:
                continue  # 嵌套仓目录条目:由该仓自己的采集负责(R11-D1)
            collected.add(absolute)
    return tuple(sorted(collected)), tuple(warnings)


def _task_dirty_files_with_warnings(root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """工作区当前脏文件集(**绝对路径**)+ 采集告警(逐条指名,R10-E7)。

    逐仓采集(§1.1 / R10-D3):每个登记仓在自己的 git 根里采集,未跟踪目录
    展开成逐文件条目;某仓不可用 / 不是 git 仓 / 采集失败 ⇒ 记**指名告警**,
    **不静默当空集**。

    需要把告警带进**机器可读通道**(JSON payload)的调用方用本函数;
    只打 stderr 的调用方用 `_task_dirty_files`。
    """
    return _task_repo_dirty(root)


def _task_dirty_files(root: Path, warnings: list[str] | None = None) -> tuple[str, ...]:
    """工作区当前脏文件集:**绝对路径**(正斜杠 / 已排序去重)。

    采集告警打到 stderr;`warnings` 非空时**同时**把逐条告警收进该列表
    (供需要机器可读通道的调用方用,见 `cmd_task_verify` 的 `warnings` payload 键)。
    """
    dirty, collected = _task_dirty_files_with_warnings(root)
    for warning in collected:
        _task_warn(f"脏文件采集告警: {warning}")
        if warnings is not None:
            warnings.append(warning)
    return dirty


def _task_legacy_candidates(root: Path, entry: str) -> list[Path]:
    """旧基线条目的候选绝对路径(候选根解析 + 存在即保留)。

    旧账本行的 `baseline_files` 是**混坐标系**(仓根相对 / git 仓根相对 /
    外部仓根相对),因此逐个候选根试,只保留磁盘上真实存在的候选。
    候选根 = 仓根 + 每个 §1.1 登记仓的 git 根 + 每个登记仓的本地路径。
    """
    text = (entry or "").strip().replace("\\", "/")
    if not text:
        return []
    raw = Path(text)
    if raw.is_absolute():
        return [raw] if raw.exists() else []
    text = text.rstrip("/")
    roots: list[Path] = [Path(os.path.abspath(str(root)))]
    for spec in _task_repo_specs(root):
        roots.append(spec.local_path)
        git_root = _task_git_root(spec.local_path)
        if git_root is not None:
            roots.append(git_root)
    seen: set[str] = set()
    candidates: list[Path] = []
    for candidate_root in roots:
        candidate = candidate_root / text
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if candidate.exists():
            candidates.append(candidate)
    return candidates


def _task_file_digest(path: Path) -> str | None:
    """文件内容 sha256;读不到 ⇒ None。"""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _task_baseline_state(
    root: Path, records
) -> tuple[
    set[str], tuple[str, ...], dict[str, str | None], tuple[tuple[str, str, str], ...]
]:
    """基线四件套:精确覆盖的绝对路径 / 覆盖子树的目录前缀 / 内容指纹表 / 被丢弃的旧目录前缀。

    - **新 attempt 行**(写了 `baseline_paths`):绝对路径精确覆盖 + `baseline_digests` 指纹;
    - **旧 attempt 行**(只有 `baseline_files`):按「候选根解析 + 存在即保留」解释,
      条目若指向**目录** ⇒ 覆盖其子树(前缀覆盖)(Lead 追加要求 / IF-4 兼容分支);
    - **例外(R13-D1)**:旧条目解析出的目录若正是**登记仓中自带 `.git` 的仓根**
      ⇒ 该子树改由该仓自己的 git 状态逐文件裁决 ⇒ **不授予子树豁免**
      (否则整棵子树永久免检),并作为**指名告警**上报(条目文本 / 仓库标识 / 绝对路径)。
    """
    ids = {record.task_id for record in records}
    exact: set[str] = set()
    prefixes: set[str] = set()
    digests: dict[str, str | None] = {}
    legacy: list[str] = []
    for item in _task_attempts(root):
        if item.task_id not in ids:
            continue
        if item.baseline_paths:
            for path in item.baseline_paths:
                exact.add(_task_abs(Path(path)))
            for path, digest in (item.baseline_digests or {}).items():
                digests[_task_abs(Path(path))] = digest
        else:
            legacy.extend(item.baseline_files or ())
    own_roots = _task_own_git_roots(root)
    dropped: dict[tuple[str, str, str], None] = {}
    for entry in legacy:
        for candidate in _task_legacy_candidates(root, entry):
            key = _task_abs(candidate)
            if candidate.is_dir():
                repo_id = own_roots.get(key)
                if repo_id is not None:
                    dropped[(entry, repo_id, key)] = None
                    continue
                prefixes.add(key)
            else:
                exact.add(key)
    return exact, tuple(sorted(prefixes)), digests, tuple(dropped)


def _task_changed_paths(root: Path, records, dirty: tuple[str, ...]) -> list[str]:
    """本轮实际改动 = 脏文件 − 基线覆盖。

    基线覆盖但**内容指纹变了**的文件仍算本轮改动(REQ-3 / F12):早于 claim
    的改动不得永久免检,claim 之后的改动必须被点名。
    """
    exact, prefixes, digests, _dropped = _task_baseline_state(root, records)
    changed: list[str] = []
    for raw in dirty:
        path = Path(raw)
        if not path.is_absolute():
            path = Path(root) / path
        key = _task_abs(path)
        covered = key in exact or any(key.startswith(prefix + "/") for prefix in prefixes)
        if not covered:
            changed.append(key)
            continue
        recorded = digests.get(key)
        if recorded is None:
            continue  # 无指纹信息(旧账本行 / 当时读不到)⇒ 维持旧语义
        if _task_file_digest(Path(key)) != recorded:
            changed.append(key)
    return sorted(changed)


def _task_baseline_files(root: Path, records) -> set[str]:
    """基线 = 本 Plan 各任务的 attempt 记录里记下的脏文件集并集(D16 基线口径,旧形态)。"""
    ids = {record.task_id for record in records}
    baseline: set[str] = set()
    for item in _task_attempts(root):
        if item.task_id in ids:
            baseline.update(item.baseline_files or ())
    return baseline


def _task_repo_local(root: Path, repo_id: str) -> Path:
    """某个登记仓的本地路径(未知标识 ⇒ 仓根)。"""
    for spec in _task_repo_specs(root):
        if spec.id == repo_id:
            return spec.local_path
    return Path(os.path.abspath(str(root)))


def _task_allowed_write_paths(root: Path, records, extra=()) -> set[str]:
    """已派任务声明写集 → 绝对路径集合(与脏文件集同一坐标系,R10-D2)。

    `{标识}/路径` 按 §1.1 解析到该仓本地路径;无花括号前缀的路径归 A 仓。
    解析不出来的写集按原样忽略并**告警**(越界腿会把它点名,不静默放过)。
    """
    allowed: set[str] = set()
    for spec_text in sorted(_task_allowed_write_sets(root, records, extra)):
        try:
            repo_id, relative = paths_mod.resolve_write_spec(root, spec_text)
        except RepoSpecError as exc:
            _task_warn(f"写集路径无法解析,按原样忽略(会被越界腿点名): {exc}")
            continue
        allowed.add(_task_abs(_task_repo_local(root, repo_id) / relative))
    return allowed


def _task_display_path(root: Path, path: str) -> str:
    """越界路径的显示形态:`标识:仓相对路径`(A 仓文件写 `A:scripts/lib/x.py`)。"""
    target = Path(path)
    specs = sorted(
        _task_repo_specs(root), key=lambda item: len(str(item.local_path)), reverse=True
    )
    for spec in specs:
        try:
            relative = target.relative_to(spec.local_path)
        except ValueError:
            continue
        return f"{spec.id}:{relative.as_posix()}"
    return target.as_posix()


def _task_allowed_write_sets(root: Path, records, extra=()) -> set[str]:
    """允许写集(**声明形态**,未经路径解析)= 已派任务声明写集的并集 ∪ `extra` 里各任务记录的声明写集。

    - **已派任务** = 状态 ∈ {Doing, Done} 的任务 ∪ 账本里未终结的 attempt(`_task_dispatched_ids`)。
    - `extra` = 调用方额外并入的**任务记录**(越界腿 `_task_bounds_leg` 传的是当前正在推进的那条任务记录),
      **不是** claim 时的基线脏文件集;参数名保持 `extra` 是因为既有单测按名传参
      (`scripts/tests/test_task_bounds_paths.py` 里有 `extra=` 调用点)。
    - **claim 时的基线脏文件集不进本集合**:它在 `_task_changed_paths` 里先从「当前脏文件集」里被减去
      (基线项与「当前脏 − 基线」不相交)⇒ 把基线并进允许写集**不改变判定结果**。
      判据侧的口径(契约 S-14「已派写集并集 ∪ claim 时基线脏文件集」)在 `cmd_task_verify` 的
      `allowed_write_sets` payload 里给出:已派写集取**归一形态**(`{标识}/x` → `标识:x`),
      基线脏文件集取 `标识:…` 形态。
    """
    dispatched = _task_dispatched_ids(root, records)
    allowed: set[str] = set()
    for record in records:
        if record.task_id in dispatched:
            allowed.update(_task_write_set(record))
    for record in extra:
        allowed.update(_task_write_set(record))
    return allowed


def _task_normalize_write_spec(spec_text: str) -> str:
    """写集条目 → 展示形态(`{标识}/x` → `标识:x`;其余原样)。

    判据侧的归一规则(契约 S-13):只有带 `{标识}` 前缀的条目才换形态,
    无前缀的普通路径保持逐字不变。
    """
    text = (spec_text or "").strip()
    if text.startswith("{") and "}" in text:
        repo_id, _, rest = text[1:].partition("}")
        rest = rest.lstrip("/")
        if repo_id and rest:
            return f"{repo_id}:{rest}"
    return text


def _task_link_target(value: str) -> str:
    match = re.search(r"\]\(([^)]+)\)", value)
    return match.group(1).strip() if match else value.strip()


def _task_upstream_refs(text: str, rel: str) -> tuple[str, ...]:
    """上游引用 = Plan 状态块里的「来源 Tech Design」/「来源 PRD」。"""
    fields = read_quote_fields(split_lines(text), rel)
    refs: list[str] = []
    for key in ("来源 Tech Design", "来源 PRD"):
        hit = fields.get(key)
        if hit is not None and hit.value:
            refs.append(_task_link_target(hit.value))
    return tuple(refs)


def _task_change_prose(text: str, row_no: int) -> str:
    """取 `### Change #N` 小节的散文要求(变更描述 / 策略约束)。"""
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        match = re.match(r"^#{2,4}\s*Change\s*#(\d+)\s*[:：]", line.strip())
        if match and int(match.group(1)) == row_no:
            start = index
            break
    if start is None:
        return ""
    collected: list[str] = []
    for line in lines[start + 1 :]:
        if re.match(r"^#{2,4}\s", line.strip()):
            break
        collected.append(line)
    return "\n".join(collected)


def _task_case_material(plan_text: str, plan_rel: str, row_no: int) -> tuple[dict[str, object], ...]:
    """该 Change 的**应签单元用例**原文(复核素材)—— 供 brief 4.2 / 4.3 内联。

    应签集合 = 断言归属声明里归属本 Change 的用例(契约 §6.13 的 opt-in 口径:
    制品内 0 条归属声明 ⇒ 空集)。归属声明非法(`TaskError`)⇒ 素材为空,
    brief 照常渲染 —— 与 `_task_human_leg` 同一兜底口径,不因素材缺失让命令崩掉。
    """
    try:
        ownership = tasks_mod.parse_assertion_ownership(plan_text, plan_path=plan_rel)
    except tasks_mod.TaskError:
        return ()
    required = tasks_mod.unsigned_assertion_owners(ownership.owners, frozenset(), row_no)
    if not required:
        return ()
    cases = tasks_mod.parse_cases(plan_text)
    material: list[dict[str, object]] = []
    for case_id in required:
        case = cases.get(case_id)
        if case is None:
            continue
        material.append(
            {
                "id": case.id,
                "change_no": row_no,
                "scenario": case.scenario,
                "given": case.given,
                "when": case.when,
                "then": case.then,
            }
        )
    return tuple(material)


def _task_repo_root_lines(root: Path) -> tuple[tuple[str, str], ...]:
    """§1.1 登记仓的工作区根(REQ-4):`(标识, 路径)`。

    路径按**仓根相对**给出(跨机器逐字节相同);跨盘符等无法相对化的情形才给
    绝对路径。
    """
    base = os.path.abspath(str(root))
    lines: list[tuple[str, str]] = []
    for spec in _task_repo_specs(root):
        try:
            relative = Path(os.path.relpath(str(spec.local_path), base)).as_posix()
        except ValueError:  # 跨盘符:无法相对化
            relative = spec.local_path.as_posix()
        lines.append((spec.id, relative or "."))
    return tuple(lines)


def _task_render_brief(root: Path, records, record, *, plan_rel: str, plan_text: str, attempt, workspace_root: str) -> str:
    """渲染任务 brief(契约 §6.6 的 7 项 / §6.10 的严格变量)。"""
    peer: set[str] = set()
    for other in records:
        if other.task_id != record.task_id:
            peer.update(_task_write_set(other))
    return brief_mod.render_brief(
        record,
        attempt=attempt,
        workspace_root=workspace_root,
        plan_path=plan_rel,
        gate_cmd=TASK_GATE_CMD,
        unit_test_cmd=TASK_UNIT_TEST_CMD,
        forbidden_paths=tuple(sorted(peer)),
        upstream_refs=_task_upstream_refs(plan_text, plan_rel),
        case_material=_task_case_material(plan_text, plan_rel, record.row_no),
        repo_roots=_task_repo_root_lines(root),
    )


def _task_gate_exit_code(root: Path) -> tuple[int, str]:
    """跑仓内层门禁,取它的退出码(层门禁的判定归层门禁,这里只取结论)。"""
    try:
        _payload, _lines, fatal = _collect_gate_report(root)
    except Exception as exc:  # noqa: BLE001 — 门禁自身崩了 = 机器腿红
        return EXIT_FAIL, f"门禁运行异常: {exc}"
    if fatal:
        return EXIT_FAIL, "; ".join(str(item) for item in list(fatal)[:3])
    return EXIT_OK, ""


def _task_run_unit_tests(root: Path) -> tuple[int, str]:
    """跑 `script:unit-tests` 对应的单测。"""
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "scripts/tests", "-t", "scripts/tests"],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return EXIT_FAIL, str(exc)
    detail = (completed.stderr or "").strip().splitlines()
    return completed.returncode, (detail[-1] if detail else "")


def _task_split_command(command: str) -> list[str]:
    """把声明的命令行切成参数列表(Windows 用非 POSIX 切分,保留引号内的空格)。"""
    if os.name == "nt":
        parts = shlex.split(command, posix=False)
        return [
            part[1:-1] if len(part) > 1 and part[0] == '"' and part[-1] == '"' else part
            for part in parts
        ]
    return shlex.split(command)


def _task_repo_script_command(root: Path, repo_id: str, script_id: str) -> tuple[str | None, str]:
    """取 `<标识>` 仓声明的 `<脚本 id>` 命令行(登记文件 `schema/repo-scripts.json`)。

    返回 `(命令, 说明)`;命令为 None ⇒ 该标识未声明该脚本
    (说明含标识 + 脚本 id + 已知声明清单,不得静默跳过)。
    """
    try:
        scripts = paths_mod.repo_scripts(root)
    except RepoSpecError as exc:
        return None, f"仓内脚本登记表不可读({exc})"
    declared = scripts.get(repo_id) or {}
    command = declared.get(script_id)
    if not isinstance(command, str) or not command.strip():
        known = ", ".join(f"{repo_id}.{name}" for name in sorted(declared)) or "(无)"
        return None, (
            f"仓库 {repo_id} 未声明脚本 {script_id!r};已知声明清单: {known}"
        )
    return command, ""


def _task_output_block(text: str, limit: int = 5) -> str:
    """stdout/stderr 的前 N 行(空 ⇒ `(空)`;超 N 行 ⇒ 截断并标总行数)。"""
    lines = (text or "").splitlines()
    if not lines or not any(line.strip() for line in lines):
        return "(空)"
    if len(lines) <= limit:
        return "\n".join(lines)
    return "\n".join(lines[:limit]) + f"…(共 {len(lines)} 行)"


def _task_run_repo_script(
    root: Path, repo_id: str, command: str, script_id: str = ""
) -> tuple[int, str]:
    """在 `<标识>` 仓登记的本地路径(cwd)里执行声明的命令行。

    失败说明必须**可证**(契约 S-14):含 脚本 id + 标识 + 退出码 + **实际 cwd** +
    声明的命令原文 + stdout/stderr 前 5 行 —— 只回一句 stderr 等于「不知道它在哪跑的」。
    """
    cwd = _task_repo_local(root, repo_id)
    label = f"脚本 {script_id}@{repo_id}" if script_id else f"脚本 @{repo_id}"
    if not cwd.exists():
        return EXIT_FAIL, (
            f"{label} 执行失败:仓库 {repo_id} 的本地路径不存在"
            f" | cwd={cwd} | 命令={command}"
        )
    try:
        completed = subprocess.run(
            _task_split_command(command),
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return EXIT_FAIL, (
            f"{label} 执行失败:进程无法启动({exc}) | cwd={cwd} | 命令={command}"
        )
    if completed.returncode == 0:
        return 0, ""
    detail = (
        f"{label} 执行失败:退出码 {completed.returncode}"
        f" | cwd={cwd}"
        f" | 命令={command}"
        f" | stdout(前5行)={_task_output_block(completed.stdout)}"
        f" | stderr(前5行)={_task_output_block(completed.stderr)}"
    )
    return completed.returncode, detail


def _task_resolve_write_spec(root: Path, spec_text: str) -> tuple[str, str]:
    """写集条目 → (仓标识, 仓相对路径);无法解析时回落到 A 仓 + 原样路径(保守侧)。"""
    try:
        return paths_mod.resolve_write_spec(root, spec_text)
    except RepoSpecError:
        return "A", spec_text.replace("\\", "/")


def _task_run_criterion(root: Path, plan: Path, rel: str, criterion_id: str) -> tuple[bool, str]:
    """跑单条 `criteria:<id>` 判据(只跑这一条,避免把层级判据整套塞进任务判定)。

    判据有两个来源(契约 §7 C-16):
    ① 层判据集 `schema/criteria.json` —— 对 Plan 制品求值;
    ② per-Change 判据空间 `schema/change-criteria.json` —— 对**该判据约束的文件**
       (`target_file`)求值,并按 Plan 制品路径(`artifact`)过滤归属。
    ② 的求值对象不是 Plan 制品本身,所以不能走层判据那条求值路径。
    """
    try:
        criteria = load_criteria(criteria_path(root))
    except CriteriaError as exc:
        return False, f"判据文件不可读: {exc}"
    matched = [item for item in criteria if item.id == criterion_id]
    if not matched:
        try:
            change_item = change_criteria_mod.resolve_change_criterion(root, rel, criterion_id)
        except CriteriaError as exc:
            return False, f"per-Change 判据文件不可读: {exc}"
        if change_item is None:
            return False, "判据不存在"
        try:
            result = change_criteria_mod.evaluate_change_criterion(root, change_item)
        except (OSError, ValueError, CriteriaError) as exc:
            return False, f"判据求值失败: {exc}"
        if result.passed:
            return True, ""
        first = result.failures[0] if result.failures else None
        detail = getattr(first, "message", "") if first is not None else ""
        return False, detail or "判据未通过"
    criterion = matched[0]
    if criterion.layer != "plan":
        return False, f"判据层 {criterion.layer} 与制品层 plan 不一致"
    try:
        doc = Document.from_paths(root, plan, (plan,))
        result = evaluate_layer([criterion], doc, "plan", _repo_documents(root))
    except (OSError, ValueError) as exc:
        return False, f"判据求值失败: {exc}"
    if result.passed:
        return True, ""
    first = result.failures[0]
    return False, getattr(first, "message", "") or "判据未通过"


def _task_unit_tests_requirement(root: Path, items: list[str], write_set) -> list[str]:
    """「写集命中 scripts/** ⇒ 判据项集必须含 script:unit-tests」(契约 §6.11.3)。

    判定按**写集解析后落在哪个仓**:跨仓任务(写集落在 B 仓)不被要求跑 A 仓单测。
    """
    problems: list[str] = []
    for spec_text in write_set:
        repo_id, relative = _task_resolve_write_spec(root, spec_text)
        if repo_id != "A":
            continue
        if relative != "scripts" and not relative.startswith("scripts/"):
            continue
        if "script:unit-tests" not in items:
            problems.append(
                "机器腿未绿:写集命中 scripts/**,判据项集必须包含 script:unit-tests(契约 §6.11.3)"
            )
        break
    return problems


def _task_machine_leg(root: Path, records, record, plan: Path, rel: str) -> list[str]:
    """机器腿 = 判据项集内全部 `criteria:` / `script:` 通过 + 仓内门禁 exit 0(契约 §6.11)。

    脚本项的两种形态:
    - `script:<id>` —— A 仓既有形态(行为不变):跑 A 仓单测。
    - `script:<id>@<标识>` —— 仓限定形态(IF-3 / REQ-5):跑该标识仓在
      `schema/repo-scripts.json` 声明的命令,cwd = 该标识登记的本地路径;
      未声明 ⇒ 指名(标识 + 脚本 id + 已知声明清单),**不得回落成 A 仓单测**。
    """
    problems: list[str] = []
    items = [str(item) for item in (record.criteria_items or ())]
    write_set = _task_write_set(record)
    # 「写集命中 scripts/** ⇒ 判据项集必须含 script:unit-tests」按**写集解析后落在哪个仓**
    # 判定(契约 §6.11.3):跨仓任务(写集落在 B 仓)不被要求跑 A 仓单测。
    problems.extend(_task_unit_tests_requirement(root, items, write_set))
    for item in items:
        kind, _, value = item.partition(":")
        if kind == "script":
            try:
                script_id, repo_id = tasks_mod.parse_script_item(item)
            except tasks_mod.TaskError as exc:
                problems.append(f"机器腿未绿:脚本项 {item!r} 形态非法({exc})")
                continue
            if script_id not in tasks_mod.SCRIPT_WHITELIST:
                problems.append(f"机器腿未绿:脚本 {value!r} 不在白名单 {tasks_mod.SCRIPT_WHITELIST}")
                continue
            if repo_id is None:
                code, detail = _task_run_unit_tests(root)
                if code != 0:
                    problems.append(f"机器腿未绿:脚本 {value} 退出码 {code}({detail})")
                continue
            command, error = _task_repo_script_command(root, repo_id, script_id)
            if command is None:
                problems.append(f"机器腿未绿:{error}")
                continue
            code, detail = _task_run_repo_script(root, repo_id, command, script_id)
            if code != 0:
                problems.append(f"机器腿未绿:{detail}")
        elif kind == "criteria":
            ok, detail = _task_run_criterion(root, plan, rel, value)
            if not ok:
                problems.append(f"机器腿未绿:判据 {value} 未通过({detail})")
        else:
            problems.append(f"机器腿未绿:无法识别的判据项 {item!r}")
    code, detail = _task_gate_exit_code(root)
    if code != 0:
        problems.append(f"机器腿未绿:仓内门禁退出码 {code}({detail})")
    return problems


def _task_claim_problems(root: Path, record) -> list[str]:
    """claim(`--to Doing`)时的机器腿前置:「类型」列 == `新增` ⇒ 目标文件必须不存在(REQ-11 机器侧)。

    判定时机 = claim:Done 时文件已被创建,届时判定必然误报。
    写集解析落到哪个仓就在哪个仓判(`标识:仓相对路径` 形态);`修改` 不做存在性判定。
    """
    if (record.change_type or "").strip() != "新增":
        return []
    problems: list[str] = []
    for spec_text in _task_write_set(record):
        try:
            repo_id, relative = paths_mod.resolve_write_spec(root, spec_text)
        except RepoSpecError as exc:
            _task_warn(f"写集 `{spec_text}` 无法解析到登记仓,跳过存量判定: {exc}")
            continue
        target = _task_repo_local(root, repo_id) / relative
        if target.exists():
            problems.append(
                f"机器腿未绿:任务 {record.task_id}(变更 #{record.row_no})的「类型」列是 `新增`,"
                f"但目标文件 {repo_id}:{relative} 在被实施仓中已存在"
                f"(类型列与文件存量不一致,REQ-11)"
            )
    return problems


def _task_human_leg(root: Path, records, record, text: str, rel: str) -> list[str]:
    """人工腿 = Change 散文要求 + 归属用例断言 + 清单人工行,均被人签署(契约 §6.11)。

    第②项(归属该 Change 的单元用例断言)应签集合由契约 §6.13 的 `**断言归属**:`
    声明机器派生;已签集合只认复审段里的载体行
    (`> **已签断言归属**: Change #n <- V-m`),且只有复审段署名是人工 handle 时
    才生效(契约 §6.15)。

    第③项(权威清单里判定方=人工的行)的作用域按 D15 由该任务的**写集路径**派生:
    写集路径命中某清单头部的 `适用路径` ⇒ 该清单进入作用域;作用域内的人工行必须在
    制品复审段被人工逐条签署(`> **已签清单人工行**: <清单路径>#<项 id>`),
    差集非空 ⇒ 逐条指名未签的项 id(契约 §6.14)。
    """
    problems: list[str] = []
    if not _task_change_prose(text, record.row_no).strip():
        problems.append(
            f"人工腿未签:Change #{record.row_no} 没有散文要求可签(契约 §6.11 人工腿)"
        )
    review = parse_review(text, rel)
    reviewer = (getattr(review, "reviewer", "") or "").strip()
    human_signed = False
    if not reviewer:
        problems.append(
            "人工腿未签:制品 `## 复审 (Review)` 段没有评审人署名(契约 §6.11 人工腿)"
        )
    elif not checklists_mod.is_human_reviewer(reviewer):
        problems.append(
            f"人工腿未签:复审段署名 {reviewer!r} 不是人工署名(`agent:` 署名不计,契约 §6.11 人工腿)"
        )
    else:
        human_signed = True
    # 第②项:归属该 Change 的单元用例断言(契约 §6.11 人工腿第②项 / §6.15)。
    # 应签集合由契约 §6.13 的 `**断言归属**:` 声明机器派生(不新增人工填写);
    # 已签集合只认复审段里的 `> **已签断言归属**: Change #n <- V-m` 载体行,
    # 且只有复审段署名是人工 handle 时才生效(与第③项同一谓词)。
    try:
        ownership = tasks_mod.parse_assertion_ownership(text, plan_path=rel)
    except tasks_mod.TaskError:
        # 归属图的硬失败已在 `parse_task_table` 阶段报错退出(退出码 2),
        # 正常走不到这里;兜底时按「归属图不可用 ⇒ 应签集合为空」算,不重复报噪声。
        ownership = None
    if ownership is not None:
        signed_ownership, format_problems = tasks_mod.parse_signed_assertion_ownership(text)
        problems.extend(format_problems)
        known_changes = {item.row_no for item in records}
        known_cases = set(tasks_mod.parse_cases(text))
        for change_no, case_id in sorted(signed_ownership):
            if change_no not in known_changes:
                problems.append(
                    f"人工腿未判:已签断言归属行指名了不存在的 Change #{change_no}"
                )
            if case_id not in known_cases:
                problems.append(
                    f"人工腿未判:已签断言归属行指名了不存在的用例 {case_id}"
                )
        signed_pairs = signed_ownership if human_signed else frozenset()
        for case_id in tasks_mod.unsigned_assertion_owners(
            ownership.owners, signed_pairs, record.row_no
        ):
            problems.append(
                f"人工腿未签:Change #{record.row_no} 的单元用例断言未签署 {case_id}"
                "(契约 §6.11 人工腿第②项)"
            )
    write_set = _task_write_set(record)
    try:
        checklists = checklists_mod.load_checklists(root)
    except checklists_mod.ChecklistError as exc:
        problems.append(f"人工腿未判:权威清单不可读({exc})")
        checklists = ()
    signed = checklists_mod.signed_manual_rows(text) if human_signed else frozenset()
    for item in checklists_mod.unsigned_manual_rows(checklists, write_set, signed):
        problems.append(
            f"人工腿未签:清单人工行未签署 {item}(契约 §6.11 人工腿第③项)"
        )
    if not checklists_mod.checklists_for_write_set(checklists, write_set):
        print(
            "⚠ 清单人工行:写集未命中任何权威清单的 `适用路径` ⇒ 第③项为空集(不阻塞)",
            file=sys.stderr,
        )
    return problems


def _task_bounds_leg(root: Path, records, record) -> list[str]:
    """越界腿 = 本轮实际改动文件集 ⊆ 已派任务声明写集的并集(契约 §6.11 / C-13)。

    坐标系已统一为**绝对路径**(R10-D2):脏文件按 §1.1 逐仓采集,声明写集
    (`{标识}/路径` 或仓内相对路径)解析到同一坐标系后做集合差。
    越界路径按 IF-5 逐字点名,形态 `标识:仓相对路径`。
    """
    dirty = _task_dirty_files(root)
    changed = _task_changed_paths(root, records, dirty)
    allowed = _task_allowed_write_paths(root, records, extra=(record,))
    out_of_bounds = [path for path in changed if path not in allowed]
    if out_of_bounds:
        display = ", ".join(_task_display_path(root, path) for path in out_of_bounds)
        return [
            "越界腿未绿:以下文件不在任何已派任务声明写集内: " + display
        ]
    return []


def _task_done_problems(root: Path, records, record, plan: Path, text: str, rel: str) -> list[str]:
    """`--to Done` 的三合取前置检查(契约 §6.11):机器腿 ∩ 人工腿 ∩ 越界腿。"""
    problems: list[str] = []
    problems.extend(_task_machine_leg(root, records, record, plan, rel))
    problems.extend(_task_human_leg(root, records, record, text, rel))
    problems.extend(_task_bounds_leg(root, records, record))
    return problems


def _task_scan_payload(root: Path, plan: Path) -> dict:
    """任务清单的 JSON 载荷(冻结 §3.4 的形状)。"""
    text, rel = _task_read_plan(root, plan)
    records = _task_records(text, rel)
    layer_state = _task_layer_state(text, rel)
    dispatched = _task_dispatched_ids(root, records)
    rows = []
    for record in records:
        # 写集占用必须带**占用者 task_id**(冻结 §1):只传路径的话,
        # 冲突理由会指名文件而不是指名占用它的任务。
        occupied = tuple(
            (other.task_id, *_task_write_set(other))
            for other in records
            if other.task_id in dispatched and other.task_id != record.task_id
        )
        ok, reasons = tasks_mod.evaluate_dispatchable(
            records, record, layer_state=layer_state, occupied_write_sets=occupied
        )
        rows.append(
            {
                "task_id": record.task_id,
                "row_no": record.row_no,
                "write_set": list(_task_write_set(record)),
                "group": record.group,
                "deps": list(record.deps or ()),
                "state": record.state,
                "raw_state": record.raw_state,
                "covering_cases": list(record.covering_cases),
                "dispatchable": bool(ok),
                "reasons": [{"code": item.code, "text": item.text} for item in reasons],
            }
        )
    return {"plan": rel, "layer_state": layer_state, "tasks": rows}


def _task_print_scan(payload: dict) -> None:
    print(f"Plan: {payload['plan']}")
    print(f"层状态: {payload['layer_state'] or '(无状态块)'}")
    print(f"任务数: {len(payload['tasks'])}")
    print()
    print("| 任务 | 状态 | 写集 | 组 | 依赖 | 可派发 | 理由 |")
    print("|------|------|------|----|------|--------|------|")
    for row in payload["tasks"]:
        reasons = "; ".join(item["text"] for item in row["reasons"]) or "-"
        print(
            "| {task} | {state} | {write} | {group} | {deps} | {ok} | {why} |".format(
                task=row["task_id"],
                state=row["state"],
                write=", ".join(row["write_set"]) or "-",
                group=row["group"] or "-",
                deps=", ".join(row["deps"]) or "-",
                ok="是" if row["dispatchable"] else "否",
                why=reasons,
            )
        )


def cmd_task_scan(root: Path, args) -> int:
    plan = _task_plan_file(root, getattr(args, "plan", None))
    payload = _task_scan_payload(root, plan)
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return EXIT_OK
    _task_print_scan(payload)
    return EXIT_OK


def cmd_task_list(root: Path, args) -> int:
    plan = _task_plan_file(root, getattr(args, "plan", None))
    payload = _task_scan_payload(root, plan)
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return EXIT_OK
    print(f"Plan: {payload['plan']}(层状态 {payload['layer_state'] or '-'})")
    for row in payload["tasks"]:
        write_set = ", ".join(row["write_set"]) or "-"
        print(f"{row['task_id']}  {row['state']:<8} {write_set}")
    return EXIT_OK


def _task_order_row(row: dict) -> dict:
    """派发单条目归一成冻结 §3.4 的字段集合。"""
    brief = row.get("brief", "") or ""
    digest = row.get("brief_sha256") or ""
    if brief and not digest:
        digest = brief_mod.brief_sha256(brief)
    return {
        "task_id": row.get("task_id", ""),
        "order": row.get("order", 0),
        "write_set": list(row.get("write_set", [])),
        "group": row.get("group"),
        "deps": list(row.get("deps", [])),
        "workspace_root": row.get("workspace_root", tasks_mod.WORKSPACE_ROOT),
        "brief": brief,
        "brief_sha256": digest,
        "covering_cases": list(row.get("covering_cases", [])),
        "criteria_items": list(row.get("criteria_items", [])),
    }


def cmd_task_dispatch_plan(root: Path, args) -> int:
    plan = _task_plan_file(root, getattr(args, "plan", None))
    text, rel = _task_read_plan(root, plan)
    records = _task_records(text, rel)
    layer_state = _task_layer_state(text, rel)
    limit = getattr(args, "max_concurrency", None)
    if limit is not None and limit < 1:
        raise UsageError("--max-concurrency 必须是 >= 1 的整数")
    dispatched = _task_dispatched_ids(root, records)
    occupied = tuple(
        (record.task_id, *_task_write_set(record))
        for record in records
        if record.task_id in dispatched
    )

    def renderer(task, **kwargs):
        return _task_render_brief(
            root,
            records,
            task,
            plan_rel=rel,
            plan_text=text,
            attempt=_task_next_attempt(root, task.task_id),
            workspace_root=kwargs.get("workspace_root", tasks_mod.WORKSPACE_ROOT),
        )

    rows = [
        _task_order_row(row)
        for row in tasks_mod.build_dispatch_plan(
            records,
            layer_state=layer_state,
            max_concurrency=limit,
            occupied_write_sets=occupied,
            brief_renderer=renderer,
        )
    ]
    if limit is not None:
        rows = rows[:limit]
    payload = {"plan": rel, "layer_state": layer_state, "order": rows}
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return EXIT_OK
    print(f"Plan: {rel}")
    print(f"层状态: {layer_state or '-'}")
    print(f"本轮派发单: {len(rows)} 个任务" + (f"(并发上限 {limit})" if limit else ""))
    for row in rows:
        print(f"  #{row['order']} {row['task_id']}  写集: {', '.join(row['write_set'])}")
    selected = {row["task_id"] for row in rows}
    for record in records:
        if record.task_id in selected:
            continue
        own = tuple(
            (other.task_id, *_task_write_set(other))
            for other in records
            if other.task_id in dispatched and other.task_id != record.task_id
        )
        ok, reasons = tasks_mod.evaluate_dispatchable(
            records,
            record,
            layer_state=layer_state,
            occupied_write_sets=own,
            max_concurrency=limit,
        )
        why = "; ".join(item.text for item in reasons) or "-"
        print(f"  未入本轮: {record.task_id}(可派发 {'是' if ok else '否'})—— {why}")
    return EXIT_OK


def cmd_task_brief(root: Path, args) -> int:
    plan = _task_plan_file(root, getattr(args, "plan", None))
    text, rel = _task_read_plan(root, plan)
    records = _task_records(text, rel)
    record = _task_find(records, getattr(args, "task_id", ""))
    attempt = getattr(args, "attempt", None)
    if attempt is None:
        attempt = _task_next_attempt(root, record.task_id)
    try:
        rendered = _task_render_brief(
            root,
            records,
            record,
            plan_rel=rel,
            plan_text=text,
            attempt=attempt,
            workspace_root=tasks_mod.WORKSPACE_ROOT,
        )
    except brief_mod.BriefError as exc:
        problems = getattr(exc, "problems", None) or [str(exc)]
        print("✗ brief 渲染失败:", file=sys.stderr)
        for problem in problems:
            print(f"    - {problem}", file=sys.stderr)
        return EXIT_FAIL
    digest = brief_mod.brief_sha256(rendered)
    if getattr(args, "json", False):
        print(
            json.dumps(
                {
                    "plan": rel,
                    "task_id": record.task_id,
                    "attempt": attempt,
                    "brief": rendered,
                    "brief_sha256": digest,
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
        return EXIT_OK
    print(rendered)
    return EXIT_OK


def _task_relative_to_root(root: Path, path: str) -> str:
    """绝对路径 → 仓根相对路径(仓外文件保留绝对形态)。"""
    try:
        return Path(path).relative_to(Path(os.path.abspath(str(root)))).as_posix()
    except ValueError:
        return path


def _task_append_attempt(
    root: Path,
    record,
    target: str,
    *,
    baseline_paths: tuple[str, ...] = (),
    baseline_digests: dict[str, str | None] | None = None,
    baseline_files: tuple[str, ...] = (),
    evidence: str,
    actor: str,
    session,
) -> int:
    """写 attempt 账本(契约 §6.7);`--to Doing` 即认领(记 claimed + 基线脏文件集)。

    基线记三份(Round 10 / IF-4):
    - `baseline_paths`:claim 时刻的脏文件**绝对路径**(与工作区脏文件集同一坐标系);
    - `baseline_digests`:同一批路径的内容 sha256(读不到 ⇒ None);
    - `baseline_files`:旧形态(仓根相对),为旧读者保留。
    """
    status = TASK_LEDGER_STATUS.get(target)
    if status is None:
        return EXIT_OK
    attempt = _task_next_attempt(root, record.task_id)
    stamp = util.now_iso()
    entry = ledger_mod.AttemptRecord(
        task_id=record.task_id,
        attempt=attempt,
        session_id=str(session or ""),
        thread_id="",
        turn_id="",
        workspace_root=str(root.resolve()),
        started_at=stamp,
        ended_at=stamp if target == "Done" else "",
        status=status,
        error="" if target in ("Doing", "Done") else f"{target}: {evidence}",
        gates_exit_code=None,
        diff_stat="",
        baseline_paths=tuple(baseline_paths),
        baseline_digests=dict(baseline_digests or {}),
        baseline_files=tuple(baseline_files),
    )
    try:
        ledger_mod.append_attempt(root, entry)
    except ledger_mod.LedgerError as exc:
        print(f"✗ attempt 账本写入失败(状态格未写): {exc}", file=sys.stderr)
        return EXIT_FAIL
    return EXIT_OK


# ------------------------------------------------------------ 停滞检测(S2)
#
# `Doing` 没有心跳字段(账本行只记 `started_at` / `ended_at`),所以停滞判定
# 只能以**账本最新一行的最后活动时间**为时钟:取 `ended_at`(非空时)否则
# `started_at`。决策 D2:不新增 `last_seen_at` —— 没有心跳机制时它恒等于
# 写入时刻,是冗余键,还会让旧账本行缺字段。
#
# 只看**在飞**的行(`claimed` / `running`):终态行对应的状态格早已离开 `Doing`,
# 不算停滞。

TASK_STALL_TIMEOUT_DEFAULT = 86400
TASK_STALL_TIMEOUT_ENV = "SSD_TASK_STALL_TIMEOUT_SECONDS"
TASK_STALL_INFLIGHT_STATUSES = ("claimed", "running")


def _task_stall_timeout(args) -> int:
    """停滞阈值(秒):`--timeout` > 环境变量 > 缺省 86400。非法值 ⇒ UsageError(退 2)。

    `--timeout` 只接受整数或整数字符串;调用方传入其它类型(例如测试用的
    Mock 命名空间)时视为「未提供」⇒ 回落环境变量 / 缺省值,不误报用法错误。
    """
    raw = getattr(args, "timeout", None)
    if raw is None or not isinstance(raw, (int, str)):
        raw = os.environ.get(TASK_STALL_TIMEOUT_ENV, "")
    text = str(raw).strip()
    if not text:
        return TASK_STALL_TIMEOUT_DEFAULT
    try:
        value = int(text)
    except ValueError as exc:
        raise UsageError(f"非法停滞阈值 {text!r};应为非负整数秒") from exc
    if value < 0:
        raise UsageError(f"非法停滞阈值 {text!r};应为非负整数秒")
    return value


def _task_parse_stamp(stamp: str) -> datetime | None:
    """ISO-8601 时间戳 → datetime;不可解析 ⇒ None。"""
    text = str(stamp or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _task_latest_attempts(root: Path) -> dict:
    """每个任务的**最新**一行 attempt(账本按写入顺序追加 ⇒ 末行最新)。"""
    latest: dict[str, object] = {}
    for row in _task_attempts(root):
        latest[row.task_id] = row
    return latest


def _task_stalled(root: Path, records, *, timeout_seconds: int, now=None) -> list[dict]:
    """检出停在 `Doing` 且账本最新一行已静默超过阈值的任务。

    每项字段:task_id / attempt / last_activity / idle_seconds / ledger_status /
    write_set / evidence(= `stalled:<最后活动时间>`)。
    """
    moment = now or datetime.now().astimezone()
    latest = _task_latest_attempts(root)
    stalled: list[dict] = []
    for record in records:
        if str(getattr(record, "state", "")).strip() != "Doing":
            continue
        row = latest.get(record.task_id)
        if row is None:
            continue
        if str(getattr(row, "status", "")) not in TASK_STALL_INFLIGHT_STATUSES:
            continue
        stamp = str(getattr(row, "ended_at", "") or "").strip() or str(
            getattr(row, "started_at", "") or ""
        ).strip()
        parsed = _task_parse_stamp(stamp)
        if parsed is None:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.astimezone()
        idle = int((moment - parsed).total_seconds())
        if idle <= timeout_seconds:
            continue
        stalled.append(
            {
                "task_id": record.task_id,
                "attempt": getattr(row, "attempt", None),
                "last_activity": stamp,
                "idle_seconds": idle,
                "ledger_status": getattr(row, "status", ""),
                "write_set": list(_task_write_set(record)),
                "evidence": f"stalled:{stamp}",
            }
        )
    return stalled


class _TaskAdvanceArgs:
    """`cmd_task_reconcile` 复用 `cmd_task_advance` 时的参数载体(只带 advance 用到的键)。"""

    def __init__(
        self,
        *,
        plan,
        task_id: str,
        to: str,
        actor: str,
        evidence: str,
        session=None,
    ) -> None:
        self.plan = plan
        self.task_id = task_id
        self.to = to
        self.actor = actor
        self.evidence = evidence
        self.attempt = None
        self.session = session
        self.dry_run = False


def cmd_task_advance(
    root: Path, args, *, baseline_source=None, quiet: bool = False
) -> int:
    plan = _task_plan_file(root, getattr(args, "plan", None))
    # S1/S4:写盘前重读比对 —— 目标文件(Plan)与决策输入(判据集)的内容快照。
    # 快照在**读取目标文件之前**取 ⇒ 读取期间被改 ⇒ 写盘前必被检出。
    plan_digest = _task_file_digest(plan)
    snapshot = _snapshot_inputs(
        [
            ("判据集 schema/criteria.json", criteria_path(root)),
            (
                "per-Change 判据集 schema/change-criteria.json",
                change_criteria_mod.change_criteria_path(root),
            ),
        ]
    )
    text, rel = _task_read_plan(root, plan)
    records = _task_records(text, rel)
    record = _task_find(records, getattr(args, "task_id", ""))
    target = str(getattr(args, "to", "") or "").strip()
    if target not in tasks_mod.TASK_STATES:
        raise UsageError(
            f"非法状态值 {target!r};合法状态集合: {', '.join(tasks_mod.TASK_STATES)}"
        )
    actor = str(getattr(args, "actor", "") or "").strip()
    if actor and not TASK_ACTOR_RE.match(actor):
        raise UsageError(f"非法 --actor {actor!r};只接受 agent:<id> 或 human:<name>")
    evidence = str(getattr(args, "evidence", "") or "").strip()
    if target == "Done" and not evidence:
        raise UsageError("--to Done 需要 --evidence <ref>(契约 §6.8)")
    try:
        tasks_mod.check_transition(record.state, target)
    except tasks_mod.TaskError as exc:
        problems = getattr(exc, "problems", None) or [str(exc)]
        print(f"✗ 非法状态迁移 {record.state} → {target}:", file=sys.stderr)
        for problem in problems:
            print(f"    - {problem}", file=sys.stderr)
        return EXIT_FAIL
    if target == "Done":
        problems = _task_done_problems(root, records, record, plan, text, rel)
        if problems:
            print("✗ --to Done 的三合取前置检查未通过(契约 §6.11):", file=sys.stderr)
            for problem in problems:
                print(f"    - {problem}", file=sys.stderr)
            print("    (状态格未写)", file=sys.stderr)
            return EXIT_FAIL
    if target == "Doing":
        claim_problems = _task_claim_problems(root, record)
        if claim_problems:
            print("✗ --to Doing(claim)的机器腿前置检查未通过(REQ-11):", file=sys.stderr)
            for problem in claim_problems:
                print(f"    - {problem}", file=sys.stderr)
            print("    (状态格未写)", file=sys.stderr)
            return EXIT_FAIL
    try:
        new_text = apply_task_state(text, row_no=record.row_no, state=target)
    except ValueError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return EXIT_FAIL
    if getattr(args, "dry_run", False):
        print(f"[dry-run] {record.task_id}: {record.state} → {target}(未写任何文件)")
        return EXIT_OK
    # S4:写盘前重比对决策输入 —— 漂移 ⇒ 拒绝写入(退出码 1,零写入:账本与状态格都不写)。
    drifted = _snapshot_drift(snapshot)
    if _task_file_digest(plan) != plan_digest:
        drifted.insert(0, f"Plan 制品 {rel}")
    if drifted:
        print("✗ 决策输入在校验后发生变化,拒绝写入(快照漂移):", file=sys.stderr)
        for label in drifted:
            print(f"    - {label}", file=sys.stderr)
        print("    (状态格未写,账本未写)", file=sys.stderr)
        return EXIT_FAIL
    if baseline_source is not None:
        # 回收(stalled)沿用原 attempt 的基线(决策 D5):不重新采集当前脏文件集
        # —— 重新采集会把「回收期间新增的越界改动」悄悄豁免进基线。
        baseline_paths = tuple(baseline_source.baseline_paths or ())
        baseline_digests = dict(baseline_source.baseline_digests or {})
        legacy_files = tuple(baseline_source.baseline_files or ())
    else:
        dirty = _task_dirty_files(root)
        plan_abs = _task_abs(plan)
        # Plan 制品本身由本命令写状态格 ⇒ 它必须在基线里,但**不记指纹**
        # (记了会被自己的状态格写入判成「claim 之后的改动」)。
        baseline_paths = tuple(sorted(set(dirty) | {plan_abs}))
        baseline_digests = {
            path: _task_file_digest(Path(path)) for path in baseline_paths if path != plan_abs
        }
        legacy_files = tuple(
            sorted({_task_relative_to_root(root, path) for path in baseline_paths} | {rel})
        )
    # S1:写序 = **先写 attempt 账本、后写状态格**。
    # 账本是 append-only 的事实流(缺行不可补写),状态格是投影(可重跑续上);
    # 反过来写会在「状态格已写、账本缺行」时永久卡死(`Done` 是终态,不可再迁移,
    # 只能手改 Plan 才解得开 —— 那是绕过唯一写者的违规路径)。
    status = _task_append_attempt(
        root,
        record,
        target,
        baseline_paths=baseline_paths,
        baseline_digests=baseline_digests,
        baseline_files=legacy_files,
        evidence=evidence,
        actor=actor,
        session=getattr(args, "session", None),
    )
    if status != EXIT_OK:
        # 账本写失败 ⇒ 状态格**不写**(半写防护):账本缺行不可补,状态格缺格可续。
        return status
    try:
        _atomic_write_bytes(plan, new_text.encode("utf-8"))
    except OSError as exc:
        print(f"✗ 写 Plan 制品失败: {exc}", file=sys.stderr)
        print(
            "    (attempt 已入账本,状态格未写 ⇒ 重跑同一条 `task advance` 续上)",
            file=sys.stderr,
        )
        return EXIT_USAGE
    if not quiet:
        print(f"✓ {record.task_id}: {record.state} → {target}({rel})")
    return EXIT_OK


def cmd_task_verify(root: Path, args) -> int:
    plan = _task_plan_file(root, getattr(args, "plan", None))
    text, rel = _task_read_plan(root, plan)
    records = _task_records(text, rel)
    dirty, collect_warnings = _task_dirty_files_with_warnings(root)
    for warning in collect_warnings:
        _task_warn(f"脏文件采集告警: {warning}")
    changed = _task_changed_paths(root, records, dirty)
    allowed_specs = _task_allowed_write_sets(root, records)
    allowed_paths = _task_allowed_write_paths(root, records)
    out_of_bounds = [path for path in changed if path not in allowed_paths]
    baseline_paths, baseline_prefixes, _, dropped = _task_baseline_state(root, records)
    # 旧基线的语义改判(R13-D1):旧目录条目若指向登记仓中自带 `.git` 的仓根,
    # 该子树已改由该仓自己的 git 状态裁决 ⇒ 指名告警(进机器可读通道)。
    baseline_warnings = [
        (
            f"旧账本行的目录条目 `{entry}` 指向登记仓 {repo_id} 的仓根({abs_path});"
            f"该子树改由 {repo_id} 仓自身的 git 状态裁决,不再按子树豁免(R13-D1)"
        )
        for entry, repo_id, abs_path in dropped
    ]
    for message in baseline_warnings:
        _task_warn(f"基线语义告警: {message}")
    allowed_forms = {_task_normalize_write_spec(spec) for spec in allowed_specs}
    allowed_forms.update(_task_display_path(root, path) for path in baseline_paths)
    # 旧格式账本行的**目录级**基线条目也要进允许写集(R10-E8):否则
    # `allowed_write_sets` 与 payload 的 `baseline` 列表差一项(目录条目被丢),
    # 判据侧「允许集 == 已派写集(归一形态)∪ 基线脏文件集」这条等式恒差 1。
    allowed_forms.update(_task_display_path(root, path) for path in baseline_prefixes)
    # S2:停滞告警进**机器可读通道** —— 停在 `Doing` 且账本静默超阈值的任务
    # 在 `warnings` 里逐项指名(载荷键集合不变;冻结的 scan 载荷不动)。
    stall_entries = _task_stalled(root, records, timeout_seconds=_task_stall_timeout(args))
    stall_warnings = [
        (
            f"任务停滞:{item['task_id']} 停在 Doing 已 {item['idle_seconds']} 秒"
            f"(最后活动 {item['last_activity']},账本 attempt {item['attempt']},"
            f"账本 status {item['ledger_status']});用 `task reconcile` 回收"
        )
        for item in stall_entries
    ]
    for message in stall_warnings:
        _task_warn(f"停滞告警: {message}")
    payload = {
        "plan": rel,
        "baseline": [
            _task_display_path(root, path)
            for path in sorted({*baseline_paths, *baseline_prefixes})
        ],
        "changed": [_task_display_path(root, path) for path in changed],
        "allowed_write_sets": sorted(allowed_forms),
        "out_of_bounds": [_task_display_path(root, path) for path in out_of_bounds],
        "ok": not out_of_bounds,
        # 告警进**机器可读通道**:① 采集告警(登记仓不可用 / 不是 git 仓 / 采集失败)
        # —— 否则该仓被静默当空集,越界腿对它永久漏检(R10-E7);
        # ② 基线语义改判(R13-D1:旧目录条目指向独立仓的仓根 ⇒ 不再按子树豁免);
        # ③ 停滞告警(S2:停在 Doing 且账本静默超阈值 ⇒ `task reconcile` 可回收)。
        "warnings": [*collect_warnings, *baseline_warnings, *stall_warnings],
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"Plan: {rel}")
        print(f"基线文件数: {len(payload['baseline'])};本轮改动: {len(payload['changed'])}")
        for path in payload["changed"]:
            print(f"  改动: {path}")
        print("✓ 未检出越界" if not out_of_bounds else f"✗ 检出越界 {len(out_of_bounds)} 个文件")
    if out_of_bounds:
        print(f"✗ 检出越界(契约 §6.11 越界腿 / C-13):", file=sys.stderr)
        for path in payload["out_of_bounds"]:
            print(f"    - {path}", file=sys.stderr)
        return EXIT_FAIL
    return EXIT_OK


def cmd_task_reconcile(root: Path, args) -> int:
    """停滞回收(契约 §6.8 的回收面):列出停在 `Doing` 且账本静默超阈值的任务。

    默认**只列**(零写入)。`--reclaim` 才把停滞任务推进到 `Blocked`,且必须走
    `task advance` 同一条写路径(状态格唯一写者不变);回收行的基线沿用原
    attempt 的基线(决策 D5)—— 不重新采集当前脏文件集,否则回收期间新增的
    越界改动会被悄悄豁免进基线。

    退出码:列模式 0(查询成功);`--reclaim` 里任一任务回收失败 ⇒ 1。
    """
    plan = _task_plan_file(root, getattr(args, "plan", None))
    text, rel = _task_read_plan(root, plan)
    records = _task_records(text, rel)
    timeout = _task_stall_timeout(args)
    stalled = _task_stalled(root, records, timeout_seconds=timeout)
    reclaimed: list[str] = []
    failures: list[str] = []
    dry_run = bool(getattr(args, "dry_run", False))
    if getattr(args, "reclaim", False) and not dry_run:
        latest = _task_latest_attempts(root)
        for item in stalled:
            advance_args = _TaskAdvanceArgs(
                plan=getattr(args, "plan", None),
                task_id=item["task_id"],
                to="Blocked",
                actor=str(getattr(args, "actor", "") or "agent:ssdctl"),
                evidence=item["evidence"],
                session=getattr(args, "session", None),
            )
            code = cmd_task_advance(
                root,
                advance_args,
                baseline_source=latest.get(item["task_id"]),
                quiet=True,
            )
            if code == EXIT_OK:
                reclaimed.append(item["task_id"])
            else:
                failures.append(
                    f"{item['task_id']}: 回收到 Blocked 失败(退出码 {code});"
                    f"状态格未写,任务仍停在 Doing"
                )
    payload = {
        "plan": rel,
        "timeout_seconds": timeout,
        "stalled": stalled,
        "reclaimed": reclaimed,
        "failures": failures,
        "ok": not failures,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"Plan: {rel}")
        print(f"停滞阈值: {timeout} 秒")
        print(f"停滞任务: {len(stalled)}")
        for item in stalled:
            write_set = ", ".join(item["write_set"]) or "空"
            print(
                f"  - {item['task_id']}(attempt {item['attempt']},"
                f"最后活动 {item['last_activity']},滞留 {item['idle_seconds']} 秒,"
                f"账本 status {item['ledger_status']},写集 {write_set})"
            )
        for task_id in reclaimed:
            print(f"✓ 已回收 {task_id} → Blocked")
        if dry_run and getattr(args, "reclaim", False):
            print("[dry-run] 未写任何文件")
    for message in failures:
        print(f"✗ {message}", file=sys.stderr)
    return EXIT_FAIL if failures else EXIT_OK
