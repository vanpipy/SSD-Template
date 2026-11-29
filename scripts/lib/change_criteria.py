"""per-Change 判据 id 空间 —— 任务级机器腿(``ssdctl task advance --to Done``
的机器腿)的内容来源。

背景
----
层判据集 ``schema/criteria.json`` 描述的是「某一层产物**整体**必须满足什么」,
由层门禁对**每一份**该层制品求值。任务域需要的是另一种粒度:
「Plan 里的**某一个 Change**(一条变更)交付之后, 有什么可机判的要求」。

把 per-Change 判据塞进层判据集会有两个副作用:

1. 层门禁会对**每一份** Plan 制品求值这批判据 —— 将来任何一份新 Plan 制品
   都会因为「那份 Plan 的 Change 还没实施」而把层门禁拖红;
2. 两个粒度的判据 id 混在一个空间里, 任务域与层域无法各自演进。

因此 per-Change 判据**物理隔离**在 ``schema/change-criteria.json``,
由本模块加载, 与 ``schema/criteria.json`` 不共享文件。

字段语义
--------
每条判据在 JSON 里的形状 = 一条层判据(字段
``id/layer/title/kind/params/blocking/source``, 由 ``scripts/lib/criteria.py``
的 ``load_criteria()`` 按层判据的同一套规则校验)
**加两个顶层附加字段**:

``artifact``
    该判据归属的 Plan 制品的仓内相对路径。**同一个 id 只在它归属的那份
    Plan 制品下可见** —— ``resolve_change_criterion()`` 与
    ``change_criterion_ids()`` 按它过滤。将来会有第二份 Plan 制品,
    届时同名 id 不会互相串味。

``target_file``
    这条判据**约束的文件**(仓内相对路径)。
    **求值对象是 ``target_file``, 不是 Plan 制品本身** —— 判据说的是
    「被改的那个文件长什么样」, 不是「Plan 里写了什么」。

``target_file`` 必须在仓内真实存在。文件缺失时 ``Document.from_paths()``
会**静默跳过**该文件, 判据会退化成一句含糊的「全文没有匹配 … 的行」。
本模块因此在**加载期**就显式校验 ``target_file`` 存在, 抛 ``CriteriaError``
并指名是哪个 ``target_file`` 不存在 —— 报错必须能指名, 不能只说「未匹配」。

判据描述的是**应交付状态**
--------------------------
一条 per-Change 判据说的是「该 Change 实施完之后, ``target_file`` 里应该
出现什么」。所以在 Change 尚未实施的今天, 相应的判据**本来就该判失败** ——
这是正确行为, 不是缺陷。本模块只负责让「失败」可解释: 失败消息里带判据
id、目标文件与该判据的 regex。

加载与错误语义
--------------
* 判据文件**不存在** → 返回**空元组**(不抛异常): 任务域尚未引入 per-Change
  判据时, 上层按「本 Plan 没有 per-Change 机器腿」处理。
* 判据文件**存在但非法** → 抛 ``CriteriaError``: JSON 语法错、顶层形状错、
  判据字段非法(kind 不在封闭词表 / id 重复 / layer 非法 …)、缺
  ``artifact`` 或 ``target_file``、``target_file`` 在仓内不存在。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .criteria import (
    Criterion,
    CriteriaError,
    CriteriaResult,
    Document,
    evaluate,
    load_criteria,
)

#: per-Change 判据文件相对仓根的位置(与层判据集物理隔离)。
CHANGE_CRITERIA_REL = "schema/change-criteria.json"


@dataclass(frozen=True)
class ChangeCriterion:
    """一条 per-Change 判据。

    ``criterion`` 已经过 ``load_criteria()`` 的层判据校验(id 形态、id 唯一、
    layer、封闭 kind 词表、params 契约、source 形态);
    ``target_file`` 是这条判据**约束的文件**;
    ``artifact`` 是这条判据**归属的 Plan 制品**。
    """

    criterion: Criterion
    target_file: str
    artifact: str

    @property
    def id(self) -> str:
        """判据 id(如 ``CHANGE-PLAN-001``)。"""
        return self.criterion.id

    @property
    def title(self) -> str:
        """判据标题(机器消息与人类报告共用)。"""
        return self.criterion.title

    @property
    def regex(self) -> str:
        """该判据的正则(``kind=line_present`` 的 ``params["regex"]``)。"""
        return str(self.criterion.params.get("regex", ""))


def _rel(value: str) -> str:
    """仓内相对路径归一化:统一正斜杠、去首尾空白。"""
    return str(value).replace("\\", "/").strip()


def change_criteria_path(root: Path) -> Path:
    """per-Change 判据文件在仓内的位置。"""
    return Path(root) / CHANGE_CRITERIA_REL


def load_change_criteria(root: Path) -> tuple[ChangeCriterion, ...]:
    """加载仓内的 per-Change 判据集。

    判据文件不存在 → 返回空元组(不抛异常)。
    判据文件存在但非法 → 抛 ``CriteriaError``(并指名出错原因)。
    """
    root = Path(root)
    path = change_criteria_path(root)
    if not path.is_file():
        return ()
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CriteriaError(f"per-Change 判据文件不可读: {path} ({exc})") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CriteriaError(f"per-Change 判据文件不是合法 JSON: {path} ({exc})") from exc
    if not isinstance(data, dict):
        raise CriteriaError(f"per-Change 判据文件顶层必须是对象: {path}")
    if not isinstance(data.get("criteria"), list) or not data["criteria"]:
        raise CriteriaError(f"per-Change 判据文件缺少非空 criteria 数组: {path}")

    # 层判据引擎负责校验 id 形态 / id 唯一 / layer / 封闭 kind 词表 /
    # params 契约 / source 形态 —— 判据语义与层判据完全一致, 不另造一套校验。
    criteria = load_criteria(path)

    extras: dict[str, dict] = {}
    for item in data["criteria"]:
        if not isinstance(item, dict):
            raise CriteriaError(f"per-Change 判据条目不是对象: {path}")
        extras[str(item.get("id"))] = item

    result: list[ChangeCriterion] = []
    for criterion in criteria:
        item = extras.get(criterion.id, {})
        artifact = item.get("artifact")
        target_file = item.get("target_file")
        if not isinstance(artifact, str) or not artifact.strip():
            raise CriteriaError(
                f"per-Change 判据 {criterion.id} 缺少顶层字段 artifact: {path}"
            )
        if not isinstance(target_file, str) or not target_file.strip():
            raise CriteriaError(
                f"per-Change 判据 {criterion.id} 缺少顶层字段 target_file: {path}"
            )
        if not (root / target_file).is_file():
            raise CriteriaError(
                f"per-Change 判据 {criterion.id} 的 target_file 不存在: {target_file}"
                f" (仓根 {root})"
            )
        result.append(
            ChangeCriterion(
                criterion=criterion,
                target_file=_rel(target_file),
                artifact=_rel(artifact),
            )
        )
    return tuple(result)


def resolve_change_criterion(
    root: Path, artifact_rel: str, criterion_id: str
) -> ChangeCriterion | None:
    """在 ``artifact_rel`` 这份 Plan 制品名下取一条判据。

    判据不属于该制品 → 返回 ``None``;该制品下没有这个 id → 返回 ``None``。
    """
    wanted = _rel(artifact_rel)
    for item in load_change_criteria(root):
        if item.criterion.id == criterion_id and item.artifact == wanted:
            return item
    return None


def change_criterion_ids(root: Path, artifact_rel: str) -> frozenset[str]:
    """某份 Plan 制品下可见的 per-Change 判据 id 集合。"""
    wanted = _rel(artifact_rel)
    return frozenset(
        item.criterion.id
        for item in load_change_criteria(root)
        if item.artifact == wanted
    )


def evaluate_change_criterion(root: Path, item: ChangeCriterion) -> CriteriaResult:
    """对 ``item.target_file`` 求值 —— **不是**对 Plan 制品求值。

    求值走的是层判据引擎的同一套路径(``Document.from_paths`` + ``evaluate``),
    本模块不另写匹配逻辑。
    """
    root = Path(root)
    target = root / item.target_file
    if not target.is_file():
        raise CriteriaError(
            f"per-Change 判据 {item.criterion.id} 的 target_file 不存在: {item.target_file}"
        )
    doc = Document.from_paths(root, target, (target,))
    return evaluate([item.criterion], doc, item.criterion.layer)
