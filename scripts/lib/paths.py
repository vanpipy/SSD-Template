"""仓库根、判据文件路径解析、§1.1 仓库标识解析。

契约来源:`WORKFLOW.md` §6 与 `schema/criteria.json`(判据文件)。
F9:仓内**不再有控制平面**(`control/` 目录已整体删除)—— 状态与评审的唯一
权威载体是制品本身,所以这里不再解析任何控制面路径。
本模块不读任何环境变量以外的配置;唯一的例外是 `SSDCTL_CRITERIA`(测试与临时判据用)。

Round 10 / IF-1:新增 §1.1「仓库标识 → 本地路径」的解析(`repo_specs` /
`resolve_write_spec` / `repo_scripts`)。这两类数据都是**仓内登记**的静态事实
(`AGENTS.md` §1.1 表与 `schema/repo-scripts.json`),不是配置。
本模块**只依赖标准库**,不 import 其它仓内模块(避免循环依赖)。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

CRITERIA_RELPATH = Path("schema") / "criteria.json"
CRITERIA_ENV = "SSDCTL_CRITERIA"
REPO_SCRIPTS_RELPATH = Path("schema") / "repo-scripts.json"
AGENTS_FILENAME = "AGENTS.md"
_WRITE_SPEC_RE = re.compile(r"^\{([^{}/]+)\}/(.+)$")
_SEPARATOR_ROW_RE = re.compile(r"^:?-+:?$")
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
#: 写集切分分隔符(IF-2):逗号 / 中文逗号 / 顿号 / 分号。
WRITE_SET_SEPARATORS = re.compile(r"[,，、;；]")


def split_write_set(raw: str) -> tuple[str, ...]:
    """写集切分(**唯一实现**,IF-2)。

    「文件路径」一格里可能写多个路径(`a.py, b.py`);切分口径:
    按 `[,，、;；]` 切分 → 去首尾空白 → 去空项 → **保序去重**。

    实现放在本模块(叶子模块,只依赖标准库),因为:
    - `lib.tasks` 按接口冻结 §3.6 暴露 `split_write_set`(委派到这里);
    - `lib.brief` 也必须用同一份切分口径,而它**不得 import `lib.tasks`**
      (接口冻结 §6 的依赖方向:brief 在 A 侧、tasks 在 B 侧),见
      `scripts/tests/test_task_brief.py::BriefDependencyDirectionTest`。
    """
    text = (raw or "").strip()
    if not text:
        return ()
    parts: list[str] = []
    seen: set[str] = set()
    for chunk in WRITE_SET_SEPARATORS.split(text):
        item = chunk.strip()
        if not item or item in seen:
            continue
        seen.add(item)
        parts.append(item)
    return tuple(parts)


def _looks_like_repo(candidate: Path) -> bool:
    """仓库根的判据:同时含 `scripts/` 与 `schema/`。"""
    return (candidate / "scripts").is_dir() and (candidate / "schema").is_dir()


def find_repo_root(start: Path | None = None) -> Path:
    """定位仓库根目录。

    依次尝试:显式起点 → 当前工作目录 → 本文件所在位置;每个起点向上找仓库根。
    找不到时退回包所在目录的上上级(安装了本仓脚本的仓库)。
    """
    starts: list[Path] = []
    if start is not None:
        starts.append(Path(start))
    starts.append(Path.cwd())
    starts.append(Path(__file__).resolve().parent.parent.parent)

    seen: set[Path] = set()
    for raw in starts:
        try:
            base = raw.resolve()
        except OSError:  # pragma: no cover - 极端文件系统错误
            continue
        for candidate in (base, *base.parents):
            if candidate in seen:
                continue
            seen.add(candidate)
            if _looks_like_repo(candidate):
                return candidate
            if (candidate / ".git").exists() and (candidate / "scripts").is_dir():
                return candidate
    return Path(__file__).resolve().parent.parent.parent


def criteria_path(root: Path) -> Path:
    """判据文件路径。

    默认 `schema/criteria.json`(契约 §4 规定的唯一权威);环境变量 `SSDCTL_CRITERIA`
    可指向别的文件(相对路径按仓库根解析),供单元测试与临时判据使用。
    """
    override = os.environ.get(CRITERIA_ENV, "").strip()
    if override:
        candidate = Path(override)
        return candidate if candidate.is_absolute() else (root / candidate)
    return root / CRITERIA_RELPATH


def relative_to_root(path: Path, root: Path) -> str:
    """把绝对路径转成仓库相对路径(统一用 `/` 分隔)。"""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


class RepoSpecError(Exception):
    """§1.1 仓库标识 / 写集路径解析失败。

    错误消息必须**指名**原因(未知标识 / 路径逃逸 / 登记表非法),让调用方
    能把问题原文转述给用户,而不是静默降级。
    """


@dataclass(frozen=True)
class RepoSpec:
    """§1.1 登记的一个仓库。

    - `id`:标识(`"A"` = 本仓;`"B"` / `"C"` … = 外部代码仓)
    - `local_path`:本地路径(绝对路径)
    """

    id: str
    local_path: Path


def _normalize_path(path: Path) -> Path:
    """绝对化 + 规范化(不解析符号链接,避免文件系统依赖)。"""
    return Path(os.path.normpath(os.path.abspath(str(path))))


def _clean_cell(text: str) -> str:
    """表格单元清洗:去空白、去 Markdown 粗体标记、去反引号。"""
    return text.strip().replace("**", "").strip().strip("`").strip()


def _parse_repo_table(text: str) -> list[tuple[str, str]]:
    """从 `AGENTS.md` 的 §1.1 仓库清单表里取出 `(标识, 本地路径)` 逐行结果。

    口径与 `scripts/check-repo-baseline.py` 的 `_parse_repo_map` 一致:按
    「标识」「本地路径」两列定位表头、跳过分隔行与空值行、不做其它假设。
    表不可解析时返回空列表(调用方据此只保留 A 行)。
    """
    rows: list[tuple[str, str]] = []
    id_index = -1
    local_index = -1
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            if rows or id_index >= 0:
                break  # 表已结束(遇到正文行)
            continue
        cells = [_clean_cell(cell) for cell in stripped.strip("|").split("|")]
        if id_index < 0:
            for index, cell in enumerate(cells):
                if cell == "标识" and id_index < 0:
                    id_index = index
                elif cell == "本地路径" and local_index < 0:
                    local_index = index
            if id_index >= 0 and local_index >= 0:
                continue  # 表头行
            id_index = -1
            local_index = -1
            continue
        if id_index >= len(cells) or local_index >= len(cells):
            continue
        ident = cells[id_index]
        local = cells[local_index]
        if not ident or _SEPARATOR_ROW_RE.match(ident):
            continue
        if not local or local in {"—", "-", "—"}:
            continue
        rows.append((ident, local))
    return rows


def repo_specs(root: Path) -> tuple[RepoSpec, ...]:
    """§1.1 登记的仓库清单(永远包含 A ⇒ 本仓根)。

    - `root` 就是 A 行的本地路径(本仓根);
    - 表不可解析 / `AGENTS.md` 不存在 ⇒ 只返回 A 行;
    - 外部代码仓的本地路径按 §1.1「本地路径」列相对本仓根解析。
    """
    base = _normalize_path(Path(root))
    specs: dict[str, RepoSpec] = {}
    agents = base / AGENTS_FILENAME
    if agents.is_file():
        try:
            text = agents.read_text(encoding="utf-8", errors="replace")
        except OSError:  # pragma: no cover - 极端文件系统错误
            text = ""
        for ident, local in _parse_repo_table(text):
            if ident in specs:
                continue
            candidate = Path(local)
            if not candidate.is_absolute():
                candidate = base / candidate
            specs[ident] = RepoSpec(ident, _normalize_path(candidate))
    specs["A"] = RepoSpec("A", base)  # A 行永远指向本仓根
    return tuple(specs[key] for key in sorted(specs))


def resolve_write_spec(root: Path, spec: str) -> tuple[str, str]:
    """把一条写集路径解析成 `(仓库标识, 仓内相对路径)`。

    - 含 `{X}/` ⇒ `X` 必须逐字命中 §1.1 标识,否则 `RepoSpecError`
      (指名未知标识 + 已知标识列表);
    - 不含花括号 ⇒ 归属 A 仓(仓内相对路径);
    - 路径必须是仓内相对路径,不得用 `..` 逃出仓库。
    """
    raw = (spec or "").strip()
    if not raw:
        raise RepoSpecError("写集路径为空")
    repo_id = "A"
    relative = raw
    if "{" in raw or "}" in raw:
        matched = _WRITE_SPEC_RE.match(raw)
        if not matched:
            raise RepoSpecError(
                f"写集路径的花括号形态无法解析(期望 `{{标识}}/路径`): {raw!r}"
            )
        repo_id = matched.group(1).strip()
        relative = matched.group(2).strip()
        known = [item.id for item in repo_specs(root)]
        if repo_id not in known:
            raise RepoSpecError(
                f"未知的仓库标识 {repo_id!r}(写集 {raw!r});已知标识: {', '.join(known)}"
            )
    normalized = relative.replace("\\", "/")
    if not normalized:
        raise RepoSpecError(f"写集路径为空(写集 {raw!r})")
    if PurePosixPath(normalized).is_absolute() or _WINDOWS_DRIVE_RE.match(normalized):
        raise RepoSpecError(f"写集路径必须是仓内相对路径(写集 {raw!r})")
    parts: list[str] = []
    depth = 0
    for part in normalized.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            depth -= 1
            if depth < 0:
                raise RepoSpecError(f"写集路径不得逃出仓库(写集 {raw!r})")
            continue
        depth += 1
        parts.append(part)
    if not parts:
        raise RepoSpecError(f"写集路径为空(写集 {raw!r})")
    return repo_id, "/".join(parts)


def repo_scripts(root: Path) -> dict[str, dict[str, str]]:
    """仓内脚本登记表 `schema/repo-scripts.json`。

    形状 `{"<标识>": {"<脚本 id>": "<命令行>"}}`。
    文件不存在 ⇒ 空字典;JSON 非法 / 形状不符 ⇒ `RepoSpecError`(指名文件与原因)。
    """
    path = _normalize_path(Path(root)) / REPO_SCRIPTS_RELPATH
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RepoSpecError(f"仓内脚本登记表不可读: {path} ({exc})") from exc
    if not isinstance(data, dict):
        raise RepoSpecError(f"仓内脚本登记表不是 JSON 对象: {path}")
    result: dict[str, dict[str, str]] = {}
    for repo_id, scripts in data.items():
        if not isinstance(scripts, dict):
            raise RepoSpecError(
                f"仓内脚本登记表的 {repo_id!r} 条目不是对象: {path}"
            )
        entry: dict[str, str] = {}
        for script_id, command in scripts.items():
            if not isinstance(command, str):
                raise RepoSpecError(
                    f"仓内脚本登记表的 {repo_id}.{script_id} 不是字符串: {path}"
                )
            entry[str(script_id)] = command
        result[str(repo_id)] = entry
    return result
