"""仓内常驻漂移闸门:文档/模板 ↔ 实现(需求 task-28 / REQ-5 / REQ-7)。

四条闸门(两侧集合**各自从文件读**,再比集合;不硬编码「今天相等」):

* **A1 字段漂移** —— `schema/plan.md` 模板**声明**的字段名 ⊇ `scripts/lib/tasks.py`
  解析器**消费**的字段名(REQ-5①:「解析器认识的 ⊆ 模板声明的」;模板可多、解析器不可多)。
  模板侧抽取同时扫三处:① 变更索引**表头单元格**;② **行首粗体**字段行(容忍 `- `
  bullet 前缀,与解析器的 `_FIELD_RE` 同口径);③ 复审段 `> **…**` 载体行。
  解析器侧抽取以代码里的**正则 / `key == "…"` 比较 / 列名下标**为真源。
* **A2 子命令漂移** —— `AGENTS.md` §3.6 用法行里的顶层子命令 ↔ `scripts/ssdctl.py`
  的 `sub.add_parser("…")` 字面量集合;`AGENTS.md` §3.6 的 `task` 子命令族 ↔
  `scripts/ssdctl.py` 的**字典驱动**声明(`task_parsers = {…}`)里的名字集合;两侧**双向相等**。
* **A3 第二份清单** —— `WORKFLOW.md` §11.7 必须有指向 `AGENTS.md` §3.6 的指针,段内
  **不出现**子命令枚举(清单只写一份,`WORKFLOW.md` §13.6);§11.7 与 §13.6 都不得抄
  `task` 族清单。
* **A4 契约 ↔ 实现** —— 契约 `.swarm/requirements/round5-task-dispatch-system.md`
  **在 `.swarm/` 不入库**:文件存在时校验 D19 / §6.13 的 P9+P10 / §6.10 变量白名单;
  **文件不存在 ⇒ 本组 `skipTest` 并写明原因**(skip 不算通过,报告里点名为 skip)。

抄写边界:`scripts/lib/checklists.py` 消费的 `已签清单人工行` 与
`scripts/lib/commands.py` 消费的 `评审人` 不由派发解析器 `tasks.py` 消费 ⇒ 只在
模板侧出现;按 REQ-5①「模板可多、解析器不可多」,它们不参与 A1 的失败判定。
"""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = REPO_ROOT / "schema" / "plan.md"
PARSER_PATH = REPO_ROOT / "scripts" / "lib" / "tasks.py"
BRIEF_PATH = REPO_ROOT / "scripts" / "lib" / "brief.py"
CLI_PATH = REPO_ROOT / "scripts" / "ssdctl.py"
AGENTS_PATH = REPO_ROOT / "AGENTS.md"
WORKFLOW_PATH = REPO_ROOT / "WORKFLOW.md"
CONTRACT_PATH = REPO_ROOT / ".swarm" / "requirements" / "round5-task-dispatch-system.md"

#: REQ-5 点名的机器消费字段:解析器必须真的认识它们(缺一个 = 漂移)。
MACHINE_FIELDS = (
    "断言归属",
    "对应单元用例",
    "覆盖变更",
    "场景",
    "Given",
    "When",
    "Then",
    "遵循决策",
    "验证",
)

#: `task` 子命令族的名字(`WORKFLOW.md` 里不得出现它们的清单副本)。
TASK_FAMILY_NAMES = (
    "scan",
    "list",
    "dispatch-plan",
    "brief",
    "advance",
    "verify",
    "reconcile",
)


# --------------------------------------------------------------------------
# 通用读取与小节定位
# --------------------------------------------------------------------------
def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _fence_flags(lines: list[str]) -> list[bool]:
    """每行是否落在围栏代码块里(``` 开关)—— 代码块里的 `#` 注释**不是**标题。"""
    flags: list[bool] = []
    inside = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            inside = not inside
            flags.append(True)
            continue
        flags.append(inside)
    return flags


def _heading_bodies(text: str, number: str) -> list[tuple[int, str]]:
    """所有 `<number>` 标题的小节正文(按标题行定位,不依赖行号)。

    小节边界 = **同级或更高级**的下一个标题(`####` 子标题属于本小节);
    围栏代码块里的 `#` 注释行不算标题。
    """
    lines = text.split("\n")
    fenced = _fence_flags(lines)
    head_re = re.compile(r"^(#{1,6})\s*(?:§)?" + re.escape(number) + r"(?![0-9.])")
    bodies: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        matched = head_re.match(line)
        if matched is None:
            continue
        level = len(matched.group(1))
        body: list[str] = []
        for follow_index in range(index + 1, len(lines)):
            follow = lines[follow_index]
            if not fenced[follow_index]:
                heading = re.match(r"^(#{1,6})\s", follow)
                if heading is not None and len(heading.group(1)) <= level:
                    break
            body.append(follow)
        bodies.append((index + 1, "\n".join(body)))
    return bodies


def _section(text: str, number: str, marker: str | None = None) -> str:
    """取 `<number>` 小节的正文;有多个同名小节时,取**第一个正文含 marker** 的。"""
    bodies = _heading_bodies(text, number)
    if not bodies:
        raise AssertionError(f"找不到 `{number}` 所在的小节")
    if marker is None:
        return bodies[0][1]
    for _, body in bodies:
        if marker in body:
            return body
    raise AssertionError(f"没有哪个 `{number}` 小节包含标记 {marker!r}")


def _section_by_pattern(text: str, pattern: str) -> list[str]:
    """按标题**文字**取小节正文行(用于 `## 复审 (Review)` 这种非数字标题)。"""
    lines = text.split("\n")
    fenced = _fence_flags(lines)
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading is None or not re.search(pattern, heading.group(2)):
            continue
        level = len(heading.group(1))
        body: list[str] = []
        for follow_index in range(index + 1, len(lines)):
            follow = lines[follow_index]
            if not fenced[follow_index]:
                nested = re.match(r"^(#{1,6})\s+(.*)$", follow)
                if nested is not None and len(nested.group(1)) <= level:
                    break
            body.append(follow)
        return body
    return []


# --------------------------------------------------------------------------
# 模板侧(`schema/plan.md`)声明的字段名
# --------------------------------------------------------------------------
def _template_blocks(text: str) -> list[list[str]]:
    """模板里的 `### Change #n` / `### V-n` 模板块(逐块取正文行)。"""
    lines = text.split("\n")
    fenced = _fence_flags(lines)
    blocks: list[list[str]] = []
    for index, line in enumerate(lines):
        if fenced[index]:
            continue
        if not (
            re.match(r"^###\s+Change\s+#\d+", line)
            or re.match(r"^###\s+V-\d+", line)
        ):
            continue
        body: list[str] = []
        for follow_index in range(index + 1, len(lines)):
            follow = lines[follow_index]
            if not fenced[follow_index]:
                if re.match(r"^#{1,6}\s", follow) or follow.strip() == "---":
                    break
            body.append(follow)
        blocks.append(body)
    return blocks


def _template_field_names(text: str) -> set[str]:
    """模板块里的行首粗体字段名(容忍 `- ` bullet 前缀,与 `_FIELD_RE` 同口径)。"""
    names: set[str] = set()
    for block in _template_blocks(text):
        for line in block:
            matched = re.match(r"^(?:[-*+]\s+)?\*\*([^*]+)\*\*", line)
            if matched:
                names.add(matched.group(1).strip())
    return names


def _template_header_cells(text: str) -> set[str]:
    """变更索引表的表头单元格(列名)。"""
    for line in text.split("\n"):
        if re.match(r"^\|\s*#\s*\|", line):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            return {cell for cell in cells if cell}
    return set()


def _template_carrier_names(text: str) -> set[str]:
    """复审段里 `> **…**` 载体行声明的名字(含 `已签断言归属`)。"""
    names: set[str] = set()
    for line in _section_by_pattern(text, r"^复审"):
        # 一行里可能出现多个载体行(例如描述文字里内嵌 `> **已签断言归属**: …` 示例)
        for matched in re.finditer(r">\s*\*\*([^*]+)\*\*", line):
            names.add(matched.group(1).strip())
    return names


def _template_declared_names(text: str) -> set[str]:
    """模板声明的字段名全集 = 表头单元格 ∪ 行首粗体字段 ∪ 复审段载体行。"""
    return (
        _template_header_cells(text)
        | _template_field_names(text)
        | _template_carrier_names(text)
    )


# --------------------------------------------------------------------------
# 解析器侧(`scripts/lib/tasks.py`)消费的字段名
# --------------------------------------------------------------------------
def _mentions_key(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and "key" in sub.id.lower():
            return True
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            if sub.value.lower() == "key":
                return True
    return False


def _is_column_base(node: ast.AST) -> bool:
    """下标 / `.get()` 的基对象是不是「列名映射」(position / columns / …)。"""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and any(
            token in sub.id.lower() for token in ("position", "column", "col", "header")
        ):
            return True
    return False


def _bold_names(value: object) -> set[str]:
    """从一段源码文本里取 `**粗体名**`(容忍正则里的 `\\*\\*` 转义形态)。"""
    if not isinstance(value, str):
        return set()
    cleaned = value.replace("\\", "")
    return {matched.group(1).strip() for matched in re.finditer(r"\*\*([^*]+)\*\*", cleaned)}


def _parser_field_names(source: str) -> set[str]:
    """解析器**消费**的字段名:正则模式里的粗体名 + `key == "…"` + 列名下标。"""
    tree = ast.parse(source)
    names: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("compile", "match", "search", "fullmatch"):
                if node.args and isinstance(node.args[0], ast.Constant):
                    names.update(_bold_names(node.args[0].value))
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            # 模块级正则常量(先赋值、后面再 `re.compile(...)`)
            names.update(_bold_names(node.value.value))

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            if not isinstance(node.ops[0], ast.Eq):
                continue
            for left, right in ((node.left, node.comparators[0]), (node.comparators[0], node.left)):
                if not (isinstance(left, ast.Constant) and isinstance(left.value, str) and left.value):
                    continue
                if _mentions_key(right):
                    names.add(left.value.strip())

    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                if _is_column_base(node.value):
                    names.add(node.slice.value.strip())
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "get" and node.args and isinstance(node.args[0], ast.Constant):
                if isinstance(node.args[0].value, str) and _is_column_base(node.func.value):
                    names.add(node.args[0].value.strip())

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "REQUIRED_COLUMNS":
                    for sub in ast.walk(node.value):
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                            names.add(sub.value.strip())
    return names


def _brief_allowed_variables(source: str) -> set[str]:
    """`brief.py` 的 `ALLOWED_VARIABLES` 白名单(从源码读,不 import)。"""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "ALLOWED_VARIABLES":
                    return {
                        sub.value
                        for sub in ast.walk(node.value)
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str)
                    }
    return set()


# --------------------------------------------------------------------------
# CLI 侧(`scripts/ssdctl.py`)与文档侧(`AGENTS.md` §3.6)的子命令集合
# --------------------------------------------------------------------------
def _cli_top_level(source: str) -> set[str]:
    """顶层子命令 = `add_parser("字面量")` 的字面量集合(`task` 族是变量名,不在其中)。"""
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_parser"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            names.add(node.args[0].value)
    return names


def _cli_task_family(source: str) -> set[str]:
    """`task` 族 = 字典驱动 / for 循环注册时的名字集合。"""
    tree = ast.parse(source)
    names: set[str] = set()

    def _registering(node: ast.AST) -> bool:
        for sub in ast.walk(node):
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Attribute)
                and sub.func.attr == "add_parser"
            ):
                return True
        return False

    for node in ast.walk(tree):
        if isinstance(node, ast.DictComp) and _registering(node.value):
            iterator = node.generators[0].iter
            if isinstance(iterator, (ast.Tuple, ast.List)):
                for element in iterator.elts:
                    if (
                        isinstance(element, (ast.Tuple, ast.List))
                        and element.elts
                        and isinstance(element.elts[0], ast.Constant)
                        and isinstance(element.elts[0].value, str)
                    ):
                        names.add(element.elts[0].value)
        if isinstance(node, ast.For) and _registering(node):
            if isinstance(node.iter, (ast.Tuple, ast.List)):
                for element in node.iter.elts:
                    if (
                        isinstance(element, (ast.Tuple, ast.List))
                        and element.elts
                        and isinstance(element.elts[0], ast.Constant)
                        and isinstance(element.elts[0].value, str)
                    ):
                        names.add(element.elts[0].value)
    return names


def _agents_usage_commands(body: str) -> tuple[set[str], set[str]]:
    """`AGENTS.md` §3.6 的用法行 → (顶层子命令, task 族子命令)。

    只认 `bash scripts/ssdctl.sh <子命令> …` 的用法行;先去掉 `[...]` 里的选项组,
    再取第一个 token;`task` 行的第二个 token 是族内子命令。
    """
    top: set[str] = set()
    family: set[str] = set()
    for line in body.split("\n"):
        if "ssdctl.sh" not in line:
            continue
        # 只认用法行:`ssdctl.sh` 后的**第一个** token 就是子命令
        # (选项 token 以 `-` / `<` 开头,天然不会被当成子命令)。
        matched = re.search(r"ssdctl\.sh\s+([A-Za-z][A-Za-z0-9_-]*)", line)
        if matched is None:
            continue
        head = matched.group(1)
        if head == "task":
            top.add("task")  # `task` 本身是顶层子命令,族内子命令另计
            sub = re.search(r"ssdctl\.sh\s+task\s+([A-Za-z][A-Za-z0-9_-]*)", line)
            if sub is not None:
                family.add(sub.group(1))
        else:
            top.add(head)
    return top, family


def _command_enumerations(body: str, names: set[str]) -> list[tuple[int, str, list[str]]]:
    """段内形如 `` `a` / `b` `` 的子命令枚举(>=2 个顶层子命令以 `/` 连成列)。"""
    hits: list[tuple[int, str, list[str]]] = []
    for number, line in enumerate(body.split("\n"), 1):
        matches: list[tuple[int, int, str]] = []
        for name in names:
            for matched in re.finditer(r"`" + re.escape(name) + r"`", line):
                matches.append((matched.start(), matched.end(), name))
        matches.sort()
        for index in range(len(matches) - 1):
            between = line[matches[index][1] : matches[index + 1][0]]
            if re.fullmatch(r"\s*/\s*", between):
                hits.append((number, line.strip(), [matches[index][2], matches[index + 1][2]]))
                break
    return hits


def _task_family_lists(body: str) -> list[tuple[int, str, list[str]]]:
    """段内抄了 `task` 族清单的行(同一行出现 >=2 个**不同**的 `task <族内子命令>`)。"""
    pattern = re.compile(r"`task\s+(%s)" % "|".join(TASK_FAMILY_NAMES))
    hits: list[tuple[int, str, list[str]]] = []
    for number, line in enumerate(body.split("\n"), 1):
        found = sorted(set(pattern.findall(line)))
        if len(found) >= 2:
            hits.append((number, line.strip(), found))
    return hits


# --------------------------------------------------------------------------
# 闸门
# --------------------------------------------------------------------------
class DriftGateTest(unittest.TestCase):
    """文档/模板 ↔ 实现的漂移闸门(需求 task-28 / REQ-5 / REQ-7)。"""

    maxDiff = None

    # ---- A1 ------------------------------------------------------------
    def test_a1_parser_fields_are_declared_by_template(self) -> None:
        """解析器消费的字段名 ⊆ 模板声明的字段名(模板可多、解析器不可多)。"""
        template = _template_declared_names(_read(TEMPLATE_PATH))
        parser = _parser_field_names(_read(PARSER_PATH))
        extra = sorted(parser - template)
        self.assertEqual(
            extra,
            [],
            "解析器认识、模板没声明的字段名(模板漏教 ⇒ 漂移): "
            + ", ".join(repr(name) for name in extra)
            + f";模板共 {len(template)} 个名字,解析器共 {len(parser)} 个",
        )

    def test_a1_machine_fields_are_still_consumed(self) -> None:
        """REQ-5 点名的机器消费字段,解析器必须真的认识(否则解析能力悄悄丢了)。"""
        parser = _parser_field_names(_read(PARSER_PATH))
        missing = [name for name in MACHINE_FIELDS if name not in parser]
        self.assertEqual(
            missing,
            [],
            "解析器不再消费这些机器字段: " + ", ".join(repr(name) for name in missing),
        )

    # ---- A2 ------------------------------------------------------------
    def test_a2_agents_doc_matches_cli_top_level_commands(self) -> None:
        """AGENTS.md §3.6 的顶层子命令 ↔ ssdctl.py 的 add_parser 字面量(双向)。"""
        cli = _cli_top_level(_read(CLI_PATH))
        doc, _ = _agents_usage_commands(_section(_read(AGENTS_PATH), "3.6", marker="ssdctl.sh"))
        self.assertEqual(
            sorted(doc - cli),
            [],
            "AGENTS.md §3.6 列了实现里没有的顶层子命令: "
            + ", ".join(sorted(doc - cli)),
        )
        self.assertEqual(
            sorted(cli - doc),
            [],
            "AGENTS.md §3.6 漏列了这些顶层子命令: " + ", ".join(sorted(cli - doc)),
        )

    def test_a2_agents_doc_matches_cli_task_family(self) -> None:
        """AGENTS.md §3.6 的 task 族 ↔ ssdctl.py 字典驱动声明的名字(双向)。"""
        cli = _cli_task_family(_read(CLI_PATH))
        _, doc = _agents_usage_commands(_section(_read(AGENTS_PATH), "3.6", marker="ssdctl.sh"))
        self.assertEqual(
            sorted(doc - cli),
            [],
            "AGENTS.md §3.6 列了实现里没有的 task 子命令: " + ", ".join(sorted(doc - cli)),
        )
        self.assertEqual(
            sorted(cli - doc),
            [],
            "AGENTS.md §3.6 漏列了这些 task 子命令: " + ", ".join(sorted(cli - doc)),
        )

    # ---- A3 ------------------------------------------------------------
    def test_a3_workflow_117_points_at_agents_36(self) -> None:
        """§11.7 必须有指向 `AGENTS.md` §3.6 的指针(两处指针都落到清单唯一落点)。"""
        body = _section(_read(WORKFLOW_PATH), "11.7")
        pointing = [
            line
            for line in body.split("\n")
            if "AGENTS.md" in line and "§3.6" in line
        ]
        self.assertTrue(
            pointing,
            "WORKFLOW.md §11.7 没有指向 `AGENTS.md` §3.6 的指针",
        )
        self.assertNotIn(
            "§13.6",
            body,
            "WORKFLOW.md §11.7 仍把 task 族指向 §13.6(清单唯一落点是 `AGENTS.md` §3.6)",
        )

    def test_a3_workflow_117_has_no_command_enumeration(self) -> None:
        """§11.7 段内不再出现顶层子命令枚举(清单只写一份)。"""
        body = _section(_read(WORKFLOW_PATH), "11.7")
        names = _cli_top_level(_read(CLI_PATH))
        hits = _command_enumerations(body, names)
        self.assertEqual(
            hits,
            [],
            "WORKFLOW.md §11.7 抄了第二份子命令清单(第 "
            + ", ".join(str(number) for number, _, _ in hits)
            + " 行): "
            + " | ".join(line for _, line, _ in hits),
        )

    def test_a3_workflow_has_no_second_task_family_list(self) -> None:
        """§11.7 与 §13.6 都不得抄 `task` 族清单(散文单提一个族名不算)。"""
        text = _read(WORKFLOW_PATH)
        hits: list[tuple[str, int, str, list[str]]] = []
        for number in ("11.7", "13.6"):
            body = _section(text, number)
            for line_number, line, found in _task_family_lists(body):
                hits.append((number, line_number, line, found))
        self.assertEqual(
            hits,
            [],
            "WORKFLOW.md 抄了第二份 task 族清单: "
            + " | ".join(f"§{number}:{line_number} {line}" for number, line_number, line, _ in hits),
        )

    def test_a3_section_136_points_at_agents_36(self) -> None:
        """§13.6 的指针同样落到 `AGENTS.md` §3.6(与 §11.7 一致)。"""
        body = _section(_read(WORKFLOW_PATH), "13.6")
        pointing = [
            line
            for line in body.split("\n")
            if "AGENTS.md" in line and "§3.6" in line
        ]
        self.assertTrue(
            pointing,
            "WORKFLOW.md §13.6 没有指向 `AGENTS.md` §3.6 的指针",
        )

    # ---- A4(契约不在仓内 ⇒ skip) ---------------------------------------
    def test_a4_contract_declares_d19_and_p_rules(self) -> None:
        """契约里的 D19 与 §6.13 的 P9/P10 ↔ 实现里实际生效的编号。

        契约在 `.swarm/`(不入库):文件不存在 ⇒ 本组 skip 并说明原因,**不算通过**。
        """
        if not CONTRACT_PATH.exists():
            self.skipTest("契约不在仓内(.swarm/ 不入库)⇒ 本组跳过")
        contract = _read(CONTRACT_PATH)
        self.assertTrue(
            re.search(r"^\|\s*D19\s*\|", contract, re.M),
            "契约的决策表里没有 D19 行",
        )
        body = _section(contract, "6.13")
        for rule in ("P9", "P10"):
            self.assertIn(rule, body, f"契约 §6.13 没有 {rule}")
            self.assertIn(rule, _read(PARSER_PATH), f"实现里没有 {rule}")
        parser_rules = set(re.findall(r"\bP(\d+)\b", _read(PARSER_PATH)))
        self.assertIn("9", parser_rules)
        self.assertIn("10", parser_rules)

    def test_a4_contract_brief_whitelist_matches_implementation(self) -> None:
        """契约 §6.10 的 brief 变量白名单 == `brief.py` 的 `ALLOWED_VARIABLES`。

        契约在 `.swarm/`(不入库):文件不存在 ⇒ 本组 skip 并说明原因,**不算通过**。
        """
        if not CONTRACT_PATH.exists():
            self.skipTest("契约不在仓内(.swarm/ 不入库)⇒ 本组跳过")
        body = _section(_read(CONTRACT_PATH), "6.10")
        declared: set[str] = set()
        for line in body.split("\n"):
            if not line.strip().startswith("|"):
                continue
            first = line.strip().strip("|").split("|")[0]
            tokens = re.findall(r"`([^`]+)`", first)
            if not tokens:
                continue
            if all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token) for token in tokens):
                declared.update(tokens)
        allowed = _brief_allowed_variables(_read(BRIEF_PATH))
        self.assertTrue(allowed, "没能从 brief.py 读出 ALLOWED_VARIABLES")
        self.assertEqual(
            sorted(declared - allowed),
            [],
            "契约 §6.10 写了实现不认的变量: " + ", ".join(sorted(declared - allowed)),
        )
        self.assertEqual(
            sorted(allowed - declared),
            [],
            "实现认这些变量、契约 §6.10 没写: " + ", ".join(sorted(allowed - declared)),
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
