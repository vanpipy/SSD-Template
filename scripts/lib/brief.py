"""派发 brief 的模板与渲染器(契约 §6.6 / §6.10,接口冻结 §2.1)。

brief 是**派发物料**:协调者把它交给执行者,执行者按它干活。它必须由**仓内函数**
渲染(不是手写)—— 手写的派发内容不在仓、不可 diff、每次派发都不同,与「状态行
手改 = 违规」同病(契约 §6.10)。

**7 项固定结构**(契约 §6.6,小节标题固定、顺序固定):

1. 任务 id 与目标
2. 必读上下文
3. 写集(精确列表 + 禁写路径)
4. 完成判据(两类条目 + 人工腿来源 + 门禁命令与期望退出码 + **注明谁判**)
5. 写权声明(只由 `ssdctl task advance` 写状态;不 commit / 不 push)
6. 续跑形态
7. 人工接入形态

**严格变量**(契约 §6.10,照抄 Symphony `prompt_builder.ex:8` `strict_variables: true`):
模板里出现白名单外的变量 ⇒ `BriefError`,消息**指名该变量名**,**不产出半成品**
(不返回任何文本)。白名单 = 契约 §6.10 的 15 个变量名。

**复核素材**(Round 7 / `task-25`):第 4.2 项按**角色**标注判定方(应签单元用例 ⇒
人,纯覆盖引用 ⇒ 无,两条措辞必须不同),第 4.3 项逐字内联应签单元用例的
Given/When/Then 原文(复核者不跳转 Plan 制品即可看到被复核的断言)。

**依赖方向**:A lane 依赖 B,B 不依赖 A ⇒ 本模块只用任务记录的**属性**,
**不 import** `lib.tasks`(连 `TYPE_CHECKING` 下的 import 也没有)⇒ 单测可以用鸭子
类型(`types.SimpleNamespace`)构造任务记录。

**确定性**:同一 `(task_id, attempt)` ⇒ 逐字节相同文本;不写时间戳、绝对路径、
随机值。工作区根一律渲染为 `.`(接口冻结 §3.3:brief 要跨机器可重算,绝对路径只进
attempt 账本)。

**本模块不做的**:不解析 Plan 制品(那是 `lib/tasks.py` 的活)、不查判据文件、
不判完成、不写状态、不派发 worker(契约 §7 C-10)。
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from . import paths as paths_mod
from . import util

__all__ = [
    "ALLOWED_VARIABLES",
    "BriefError",
    "SECTION_HEADINGS",
    "brief_sha256",
    "render_brief",
    "render_template",
]


#: 严格变量白名单(契约 §6.10)。模板引用或变量表出现白名单外的名字 ⇒ `BriefError`。
ALLOWED_VARIABLES = frozenset(
    {
        "task_id",
        "file_path",
        "type",
        "kd_refs",
        "v_refs",
        "covering_cases",
        "criteria_items",
        "write_set",
        "forbidden_paths",
        "upstream_refs",
        "gate_cmd",
        "attempt",
        "workspace_root",
        "plan_path",
        "case_material",
    }
)

#: 7 项固定小节标题(顺序固定;渲染结果的 `## ` 行必须与它逐条相等)。
SECTION_HEADINGS = (
    "## 1. 任务 id 与目标",
    "## 2. 必读上下文",
    "## 3. 写集",
    "## 4. 完成判据",
    "## 5. 写权声明",
    "## 6. 续跑形态",
    "## 7. 人工接入形态",
)

_PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
_COVERING = re.compile(r"^V-\d+$")
_ENTRY_SPLIT = re.compile(r"[\s/]+")

#: 纯覆盖引用(`V-n`)的注记:它**没有判定方**,只派生覆盖映射,不产生机器判据(契约 §6.3.1 / B-17)。
_COVERING_NOTE = "仅覆盖引用:只派生覆盖映射,不产生机器判据"

#: 应签单元用例(`V-n` 且断言归属本 Change)的判定方:人判,复核素材原文见 4.3。
#: 与 `_COVERING_NOTE` 的措辞**必须不同** —— 这是「应签」与「纯覆盖」的判别点。
_MATERIAL_SIDE = "人(复核素材,原文见 4.3)"


class BriefError(Exception):
    """渲染失败(严格变量违规 / 条目形态非法)。

    `problems` 逐条给出原因;每条消息都**指名**出错的变量名或条目。
    """

    def __init__(self, problems: Sequence[str] | str) -> None:
        if isinstance(problems, str):
            problems = [problems]
        self.problems: list[str] = [str(item) for item in problems]
        super().__init__("; ".join(self.problems))


# --------------------------------------------------------------------------- 模板

SECTION_1 = SECTION_HEADINGS[0] + "\n\n" + """- 任务 id: {{ task_id }}
- 目标文件: {{ file_path }}
- 变更类型: {{ type }}
- 遵循决策: {{ kd_refs }}
- 目标: 在上列目标文件上完成「{{ type }}」变更,并满足上列遵循决策;不要做上列之外的改动。
"""

SECTION_2 = SECTION_HEADINGS[1] + "\n\n" + """开工前必读(按顺序读,不要跳):

- Plan 制品: {{ plan_path }}
  - 变更索引表:该表里目标文件所在的那一行(任务 id {{ task_id }});
  - 该任务的 Change 正文:同一文件的 `## 变更清单 (Changes)` 段内对应 `### Change #N:` 小节;
  - 对应单元用例正文:同一文件的 `## 验证用例 (Verification)` 段内 `### V-n:` 小节(条目:{{ v_refs }})。
- 上游制品(PRD / TD): {{ upstream_refs }}
"""

SECTION_3 = SECTION_HEADINGS[2] + "\n\n" + """允许写(精确列表,只写这些):

{{ write_set }}

禁写(逐字点名,任何一条都不许碰):

- 根 `README.md` 的 `<!-- prd-stats:begin -->` … `<!-- prd-stats:end -->` 统计块
- `test_cases/_index.md` 的 `<!-- test-index:begin -->` … `<!-- test-index:end -->` 索引块
- `scripts/**`
- 别的任务声明的写集里的文件
- `.agents/**`
- `.github/**`
- `.swarm/**`

本次派发额外指定的禁写路径:

{{ forbidden_paths }}

工作区根: {{ workspace_root }}(单工作区 + 严格文件所有权;没有 worktree 隔离,越界写由事后检出)
"""

_SECTION_4_INTRO = """判据分两类,判定方由**形态 + 角色**派生(不可手改):`criteria:` / `script:` ⇒ 机器;`V-n` ⇒ 按角色:本 Change 的**应签单元用例** ⇒ 人(复核素材,原文见 4.3);**纯覆盖引用** ⇒ 无(仅覆盖引用:只派生覆盖映射,不产生机器判据)。
「验证」列原文: {{ v_refs }}
"""

_SECTION_4_MACHINE = """
### 4.1 机器腿(机器判)

{{ criteria_items }}

- 门禁命令: {{ gate_cmd }} — 期望退出码: 0
"""

_SECTION_4_COVER = """
### 4.2 覆盖引用(判定方按角色标注:应签 ⇒ 人,纯覆盖 ⇒ 无)

{{ covering_cases }}
"""

_SECTION_4_HUMAN = """
### 4.3 人工腿来源(人工判)

复核素材(本 Change 的应签单元用例原文,逐字复制;复核对象就是它):

{{ case_material }}

- 该 Change 的散文要求:`{{ plan_path }}` 的 `### Change #N:` 小节正文;
- 归属该 Change 的用例断言:`## 验证用例 (Verification)` 段内相关 `### V-n:` 的 Given/When/Then 原文;
- 权威清单人工行:`schema/*-checklist.md` 里判定方为「人工」的行;作用域由本任务的**写集路径**派生(写集命中某清单头部的 `适用路径` ⇒ 该清单进入作用域);逐条签署写在引用该清单的 Plan 制品 `## 复审 (Review)` 段:`> **已签清单人工行**: <清单路径>#<项 id>`;
- 人工署名写在哪:制品的 `## 复审 (Review)` 段里的署名(`> **评审人**` / `> **评审日期**` / `> **评审结论**` / `> **评审方式**`);`评审人` 必须是人工 handle —— `agent:` 署名不算人工签署。
"""

SECTION_4_FIRST = (
    SECTION_HEADINGS[3] + "\n\n" + _SECTION_4_INTRO + _SECTION_4_MACHINE + _SECTION_4_COVER + _SECTION_4_HUMAN
)

#: 续跑形态的第 4 项:只有机器腿。人工腿(散文要求 + 署名)在首轮完成,本轮不重复;
#: 覆盖引用(`V-n`)也不进本节(它不产生机器判据;要读的用例正文在第 2 项)。
SECTION_4_RESUME = (
    SECTION_HEADINGS[3]
    + "\n\n"
    + """本轮为续跑轮:只复核机器腿;散文要求与署名在首轮已完成,本轮不重复签署。
「验证」列原文: {{ v_refs }}
"""
    + _SECTION_4_MACHINE
)

SECTION_5 = SECTION_HEADINGS[4] + "\n\n" + """- 任务状态**只能**由 `ssdctl task advance` 写(唯一写入口);不要手改状态格。
- 本轮**不 commit、不 push**;提交由人做。
- 不改全局 git 配置。
- 不得调用 `swarm_worktree`(本仓用单工作区 + 严格文件所有权)。
- 不冒充人工:`human:` 前缀只能由人自己写;agent 署名一律 `agent:<id>`。
"""

SECTION_6_FIRST = SECTION_HEADINGS[5] + "\n\n" + """- 本次是**首次运行**(attempt 为空):本 brief 是**全量派发内容**,按第 1–5 项与第 7 项执行。
- 若本轮中断:同一任务的下一次派发会改发续跑 brief(只带续跑指引与状态摘要),不要从头重开工单。
"""

SECTION_6_RESUME = SECTION_HEADINGS[5] + "\n\n" + """本轮只发续跑指引与状态摘要。

### 6.1 续跑指引

- 先读第 2 项的上下文与第 3 项的写集,再按第 4 项复核机器腿(门禁 + 判据项)。
- 只改第 3 项声明写集内的文件;上一轮已完成的部分不要重做。
- 本轮不重发首轮那份完整派发内容,其余各节只给定位信息。

### 6.2 状态摘要

- 任务 id: {{ task_id }}
- attempt: {{ attempt }}
- 工作区根: {{ workspace_root }}
- 状态来源: {{ plan_path }} 的任务表,以及 `ssdctl task scan --json` 的输出(状态格是唯一权威,不手改)。
"""

SECTION_7 = SECTION_HEADINGS[6] + "\n\n" + """完成后人看到什么:

- diff(只应有第 3 项写集内的文件);
- 门禁输出(第 4 项的命令与退出码);
- 任务表的状态列(由 `ssdctl task advance` 写,不是手改)。

人需要介入时(与 agent 同一条流水线):

- 在仓内**新增素材**(如 `material/{date}/*.md`),或在制品的 `## 复审 (Review)` 段写署名;
- 然后跑**同一条** `advance` 命令;没有专属的人工通道,也没有人名代填。
"""

#: 小节模板表。`4-resume` / `6-resume` 是续跑形态的变体(接口冻结 §2.1)。
TEMPLATES = {
    "1": SECTION_1,
    "2": SECTION_2,
    "3": SECTION_3,
    "4": SECTION_4_FIRST,
    "4-resume": SECTION_4_RESUME,
    "5": SECTION_5,
    "6": SECTION_6_FIRST,
    "6-resume": SECTION_6_RESUME,
    "7": SECTION_7,
}

#: 首次运行的 7 项顺序。
SECTION_ORDER = ("1", "2", "3", "4", "5", "6", "7")

#: 续跑形态的 7 项顺序(第 4 / 第 6 项换变体,小节数与顺序不变)。
SECTION_ORDER_RESUME = ("1", "2", "3", "4-resume", "5", "6-resume", "7")


# ----------------------------------------------------------------------- 严格渲染


def _render_value(value: Any, block: bool) -> str:
    """变量值 → 文本。

    列表:独占一行时渲染成 `- item` 列表,行内时渲染成 `a / b`;
    空列表与空值渲染成 `(无)`。
    """
    if value is None:
        return "(无)"
    if isinstance(value, (list, tuple)):
        items = [str(item) for item in value]
        if not items:
            return "(无)"
        if block:
            return "\n".join(f"- {item}" for item in items)
        return " / ".join(items)
    return str(value)


def _is_block(template: str, match: re.Match[str]) -> bool:
    """占位符是否独占一行(决定列表渲染成 bullet 还是行内)。"""
    line_start = template.rfind("\n", 0, match.start()) + 1
    line_end = template.find("\n", match.end())
    if line_end == -1:
        line_end = len(template)
    before = template[line_start : match.start()]
    after = template[match.end() : line_end]
    return not before.strip() and not after.strip()


def render_template(template: str, variables: Mapping[str, Any]) -> str:
    """严格变量渲染:模板或变量表里出现白名单外的名字 ⇒ `BriefError`(指名该名字)。

    白名单外的变量**不产出半成品**:渲染失败时抛异常,不返回任何文本。
    """
    problems: list[str] = []
    for name in _PLACEHOLDER.findall(template):
        if name not in ALLOWED_VARIABLES:
            problems.append(f"模板引用了白名单外的变量: {name}")
        elif name not in variables:
            problems.append(f"模板引用了未提供的变量: {name}")
    for name in variables:
        if name not in ALLOWED_VARIABLES:
            problems.append(f"变量不在白名单内: {name}")
    if problems:
        raise BriefError(problems)

    def substitute(match: re.Match[str]) -> str:
        value = variables[match.group(1)]
        return _render_value(value, _is_block(template, match))

    return _PLACEHOLDER.sub(substitute, template)


# --------------------------------------------------------------------- 变量收集


def _attr(task: Any, *names: str, default: Any = None) -> Any:
    """取任务记录上的第一个非空属性(鸭子类型:属性名可有别名)。"""
    for name in names:
        value = getattr(task, name, None)
        if value is not None:
            return value
    return default


def _split_entries(value: Any) -> tuple[str, ...]:
    """「验证」列的条目序列。

    字符串按 `/` 与空白拆开(契约 §6.3.1:同一列可混写两类,用 `/` 或空白分隔);
    序列按元素逐个拆。
    """
    if value is None:
        return ()
    if isinstance(value, str):
        parts = _ENTRY_SPLIT.split(value.strip())
    else:
        parts = []
        for item in value:
            text = str(item).strip()
            if text:
                parts.extend(_ENTRY_SPLIT.split(text))
    return tuple(part for part in parts if part)


def _as_list(value: Any) -> tuple[str, ...]:
    """路径类列表:序列原样收;单个字符串当一项(不按 `/` 拆,路径里有斜杠)。"""
    if value is None:
        return ()
    if isinstance(value, str):
        text = value.strip()
        return (text,) if text else ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def _dedupe(items: Sequence[str]) -> list[str]:
    """去重并保持出现顺序。"""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _classify(entry: str) -> str:
    """「验证」列条目的形态。

    `V-n` ⇒ 覆盖引用;`criteria:<id>` / `script:<ref>` ⇒ 判据项;
    其它形态**拒绝并指名**(契约 §6.3.1:不得静默降级)。
    """
    if _COVERING.match(entry):
        return "covering"
    if entry.startswith("criteria:"):
        return "criteria"
    if entry.startswith("script:"):
        return "script"
    raise BriefError(
        f"「验证」列条目形态非法: {entry}(只允许 V-n / criteria:<id> / script:<ref>)"
    )


def _criteria_bullets(entries: Sequence[str], unit_test_cmd: str) -> list[str]:
    """机器腿的判据项行:每条**写明判定方**(形态派生,不可手改)。

    行内**不带** `- ` 前缀:独占一行的占位符由渲染器统一加 bullet,
    前缀写在这里会被渲染成 `- - item`(两层标记)。
    """
    bullets: list[str] = []
    for entry in entries:
        if entry.startswith("criteria:"):
            bullets.append(
                f"`{entry}` — 判定方: 机器(判据引擎;判据 id 必须存在于 `schema/criteria.json`)"
            )
        elif entry.startswith("script:"):
            command = f";命令: `{unit_test_cmd}`" if entry == "script:unit-tests" else ""
            bullets.append(
                f"`{entry}` — 判定方: 机器(仓内脚本{command};期望退出码 0)"
            )
        else:
            bullets.append(f"`{entry}` — 判定方: 机器(判据项 id;形态由解析器判定)")
    return bullets


def _covering_bullets(entries: Sequence[str], material_ids: Sequence[str] = ()) -> list[str]:
    """覆盖引用行:每条**按角色**写明判定方。

    - 应签单元用例(在 `material_ids` 里)⇒ 人(复核素材,原文见 4.3);
    - 其余 ⇒ 无(仅覆盖引用:只派生覆盖映射,不产生机器判据)。

    两条措辞**必须不同** —— 这是「应签」与「纯覆盖」的判别点。

    同 `_criteria_bullets`:不带 `- ` 前缀,bullet 由渲染器统一加。
    """
    material = set(material_ids)
    bullets: list[str] = []
    for entry in entries:
        if entry in material:
            bullets.append(f"`{entry}` — 判定方: {_MATERIAL_SIDE}")
        else:
            bullets.append(f"`{entry}` — 判定方: 无({_COVERING_NOTE})")
    return bullets


def _validate_case_material(material: Sequence[Mapping[str, Any]]) -> tuple[dict[str, Any], ...]:
    """校验复核素材条目:每条必须是映射,且带**非空字符串**的 `id`。

    非法条目 ⇒ `BriefError`(消息指名条目序号与问题)—— 不许静默丢弃。
    """
    items: list[dict[str, Any]] = []
    problems: list[str] = []
    for index, raw in enumerate(material):
        if not isinstance(raw, Mapping):
            problems.append(f"复核素材条目 #{index} 不是映射: {raw!r}")
            continue
        case_id = raw.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            problems.append(
                f"复核素材条目 #{index} 的 id 缺失或不是非空字符串: {raw!r}"
            )
            continue
        items.append(dict(raw))
    if problems:
        raise BriefError(problems)
    return tuple(items)


def _case_material_text(items: Sequence[Mapping[str, Any]]) -> str:
    """复核素材块:逐条输出用例 id、Change 号与 Given/When/Then **原文**。

    原文逐字复制(不改写、不摘要、不截断);缺字段渲染 `(无)`。
    """
    if not items:
        return "(无)"
    blocks: list[str] = []
    for item in items:
        case_id = str(item["id"]).strip()
        change_no = item.get("change_no")
        if isinstance(change_no, int) and not isinstance(change_no, bool):
            where = f"Change #{change_no}"
        else:
            where = "Change"
        lines = [f"- `{case_id}` — 复核素材(本 {where} 的应签单元用例)"]
        for label, key in (
            ("场景", "scenario"),
            ("Given", "given"),
            ("When", "when"),
            ("Then", "then"),
        ):
            value = item.get(key)
            text = "" if value is None else str(value)
            lines.append(f"  {label}: {text or '(无)'}")
        blocks.append("\n".join(lines))
    return "\n".join(blocks)


def _split_write_set(raw: str) -> tuple[str, ...]:
    """写集切分(IF-2:唯一实现住在叶子模块 `lib.paths`)。

    本模块**不 import** `lib.tasks`(接口冻结 §6 的依赖方向:brief 在 A 侧、
    tasks 在 B 侧;见 `scripts/tests/test_task_brief.py::BriefDependencyDirectionTest`),
    切分口径改从叶子模块 `lib.paths` 取同一份实现。
    """
    return paths_mod.split_write_set(raw)


def _split_write_set_list(entries: Sequence[Any]) -> list[str]:
    """写集条目列表 → 切分后的有序去重列表(口径与 `_split_write_set` 相同)。"""
    result: list[str] = []
    for entry in entries:
        for item in _split_write_set(str(entry)):
            if item not in result:
                result.append(item)
    return result


def _repo_roots_text(repo_roots: Sequence[tuple[str, str]]) -> str:
    """§3 末尾的「登记仓的工作区根」块(REQ-4)。

    逐字形态 `- <标识>: <路径>`;路径由调用方按**仓根相对**给出
    (跨机器逐字节相同),跨盘符等无法相对化的情形才给绝对路径。
    """
    lines = ["登记仓的工作区根:"]
    for repo_id, location in repo_roots:
        lines.append(f"- {repo_id}: {location}")
    return "\n".join(lines)


def _collect_variables(
    task: Any,
    *,
    attempt: int | None,
    plan_path: str,
    gate_cmd: str,
    unit_test_cmd: str,
    forbidden_paths: Sequence[str],
    upstream_refs: Sequence[str],
    case_material: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """把任务记录 + 调用参数收成 15 个严格变量。"""
    task_id = str(_attr(task, "task_id", default=""))
    file_path = str(_attr(task, "file_path", default=""))
    change_type = str(_attr(task, "change_type", "type", default=""))
    kd_refs = _as_list(_attr(task, "kd_refs", default=()))
    entries = _split_entries(_attr(task, "verify_entries", "v_refs", default=()))

    covering: list[str] = []
    machine: list[str] = []
    for entry in entries:
        kind = _classify(entry)
        if kind == "covering":
            covering.append(entry)
        else:
            machine.append(entry)

    derived_covering = _as_list(_attr(task, "covering_cases", default=()))
    if not derived_covering:
        derived_covering = covering
    covering = _dedupe(covering + list(derived_covering))

    derived_criteria = [
        entry
        for entry in _as_list(_attr(task, "criteria_items", default=()))
        if not _COVERING.match(entry)
    ]
    machine = _dedupe(machine + derived_criteria)

    # 复核素材(应签单元用例):先校验(非法条目 ⇒ 渲染失败,不产出半成品),
    # 再把素材用例 id 并进 4.2 的条目表 —— 素材用例即使不在「验证」列里,
    # 也要在 4.2 出现并标为人工,否则复核者看不到素材从哪来。
    material_items = _validate_case_material(case_material)
    material_ids = [str(item["id"]).strip() for item in material_items]
    covering = _dedupe(covering + [cid for cid in material_ids if cid not in covering])

    write_set = _split_write_set_list(_as_list(_attr(task, "write_set", default=())))
    if not write_set and file_path:
        write_set = list(_split_write_set(file_path))

    return {
        "task_id": task_id,
        "file_path": file_path,
        "type": change_type,
        "kd_refs": " / ".join(kd_refs),
        "v_refs": " / ".join(entries),
        "covering_cases": _covering_bullets(covering, material_ids),
        "criteria_items": _criteria_bullets(machine, unit_test_cmd),
        "write_set": list(write_set),
        "forbidden_paths": list(_as_list(forbidden_paths)),
        "upstream_refs": list(_as_list(upstream_refs)),
        "gate_cmd": gate_cmd,
        "attempt": attempt if attempt is not None else "(首次)",
        # 工作区根一律渲染为 "."(接口冻结 §3.3):brief 要跨机器逐字节相同。
        "workspace_root": ".",
        "plan_path": plan_path,
        "case_material": _case_material_text(material_items),
    }


# --------------------------------------------------------------------- 公开面


def render_brief(
    task: Any,
    *,
    attempt: int | None = None,
    workspace_root: str = ".",
    plan_path: str,
    gate_cmd: str = "bash scripts/ssdctl.sh gate",
    unit_test_cmd: str = "python -m unittest discover -s scripts/tests -t scripts/tests",
    forbidden_paths: tuple[str, ...] = (),
    upstream_refs: tuple[str, ...] = (),
    case_material: Sequence[Mapping[str, Any]] = (),
    repo_roots: Sequence[tuple[str, str]] = (),
) -> str:
    """渲染某个任务的派发 brief(契约 §6.6 的 7 项 + §6.10 的严格变量)。

    参数:
    - `task`: 任务记录;本模块只读它的**属性**(`task_id` / `file_path` /
      `change_type` / `kd_refs` / `verify_entries` / `covering_cases` /
      `criteria_items` / `write_set`);**模块层不 import** `lib.tasks`
      (写集切分按 IF-2 复用 `lib.tasks.split_write_set`,在函数内延迟导入)。
    - `attempt`: 账本里的当前 attempt;`None` = 首次;`>= 1` = 续跑形态
      (第 6 项只给续跑指引 + 状态摘要,第 4 项不含人工腿)。
    - `workspace_root`: 工作区根;brief 里**一律渲染为 `.`**(接口冻结 §3.3)。
    - `plan_path` / `gate_cmd` / `unit_test_cmd` / `forbidden_paths` /
      `upstream_refs`: 契约 §6.6 第 2/3/4 项要引用的材料。
    - `case_material`: 该 Change 的**应签单元用例**原文(复核素材);每条是映射,
      键 `id` / `change_no` / `scenario` / `given` / `when` / `then`(多余键忽略)。
      第 4.2 项按角色标注判定方(应签 ⇒ 人,纯覆盖 ⇒ 无),第 4.3 项逐字内联
      Given/When/Then 原文;空元组 ⇒ 4.3 显示 `(无)`(opt-in:老制品零改动仍可过)。
    - `repo_roots`: §1.1 登记仓的工作区根(REQ-4),形如 `(("A", "."), ("B", ".."))`;
      非空时在第 3 项末尾追加「登记仓的工作区根」块。

    失败:严格变量违规或条目形态非法 ⇒ `BriefError`(消息指名变量名 / 条目),
    **不返回任何文本**。
    """
    resume = attempt is not None and attempt >= 1
    variables = _collect_variables(
        task,
        attempt=attempt,
        plan_path=plan_path,
        gate_cmd=gate_cmd,
        unit_test_cmd=unit_test_cmd,
        forbidden_paths=forbidden_paths,
        upstream_refs=upstream_refs,
        case_material=case_material,
    )
    order = SECTION_ORDER_RESUME if resume else SECTION_ORDER
    sections: list[str] = []
    for key in order:
        body = render_template(TEMPLATES[key], variables)
        if key == "3" and repo_roots:
            body = body + "\n\n" + _repo_roots_text(repo_roots)
        sections.append(body)
    return "\n\n".join(section.strip("\n") for section in sections) + "\n"


def brief_sha256(text: str) -> str:
    """brief 文本的指纹(`"sha256:" + hex`)。

    A lane 用它比对「派发单内联的 brief」与「`task brief` 现算的 brief」
    (契约 §8 B-15);底层是 `util.sha256_text`,本模块不另算一份。
    """
    return util.sha256_text(text)
