# Plan: 分层制品交付自检清单

> **状态**: Ready
> **状态主体**: agent:plan-author
> **状态时间**: 2026-11-27T21:09:58+08:00
> **状态依据**: criteria:PLAN-SECTIONS,PLAN-STATE-VALUE,PLAN-CHANGE-ENTRIES,PLAN-V-ENTRIES,PLAN-V-UNIQUE,PLAN-V-SCENE-LINES,PLAN-IDREF-COLUMNS,PLAN-IDREF-CHECKED,PLAN-IDREF-UNCHECKED,PLAN-IDREF-EMPTY-COVER,PLAN-COVERAGE-S,PLAN-B-CONSTRAINTS,PLAN-B-UNIQUE,PLAN-REVIEW-BLOCK,PLAN-REVIEW-CONCLUSION,PLAN-REVIEW-METHOD,PLAN-GATE-LAYERS,PLAN-NO-PLACEHOLDER
> **来源 Tech Design**: [../../tech_design/2026-11-22-layer-checklist/](../../tech_design/2026-11-22-layer-checklist/README.md)
> **来源 PRD**: [../../prd/2026-11-22/layer-checklist.md](../../prd/2026-11-22/layer-checklist.md)
> **创建日期**: 2026-11-27
> **最后更新**: 2026-11-27

本文件是 `layer-checklist` 特性的实施计划, 不是特性本身。需求集 §3 R-4 的硬边界写明「不实现 `layer-checklist` 特性本身」—— 实现属于下一个工作项; 本 Plan 只把落点、形态、约束与验证方式定死, 并由 `ssdctl advance` 推进到 `Ready` 交接态。本仓 0 关联代码仓 (AGENTS.md §1.1 只登记 A 行), 故变更清单不分仓分组, Change 直接列在 `## 变更清单` 段下。

---

## 变更索引 (Change Index)

> 快速扫读所有 Change, 详细策略约束见下方「变更清单」各小节

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 状态 |
|---|---------|------|----------|------|------|
| 1 | `schema/prd-checklist.md` | 新增 | KD-1 | V-1 / V-12 / criteria:CHANGE-PLAN-001 | ⬜ 待实现 |
| 2 | `schema/tech_design-checklist.md` | 新增 | KD-1 | V-2 / V-12 / criteria:CHANGE-PLAN-002 | ⬜ 待实现 |
| 3 | `schema/plan-checklist.md` | 新增 | KD-1 | V-3 / V-12 / criteria:CHANGE-PLAN-003 | ⬜ 待实现 |
| 4 | `schema/test_case-checklist.md` | 新增 | KD-1 | V-4 / V-12 / criteria:CHANGE-PLAN-004 | ⬜ 待实现 |
| 5 | `schema/prd.md` | 修改 | KD-1 / KD-6 | V-5 / criteria:CHANGE-PLAN-005 | ⬜ 待实现 |
| 6 | `schema/tech_design/README.md` | 修改 | KD-1 / KD-6 | V-6 / criteria:CHANGE-PLAN-006 | ⬜ 待实现 |
| 7 | `schema/plan.md` | 修改 | KD-1 / KD-6 | V-7 / criteria:CHANGE-PLAN-007 | ⬜ 待实现 |
| 8 | `schema/test_case.md` | 修改 | KD-1 / KD-6 | V-8 / criteria:CHANGE-PLAN-008 | ⬜ 待实现 |
| 9 | `prd/2026-11-22/layer-checklist.md` | 修改 | KD-2 / KD-3 / KD-6 | V-9 / criteria:CHANGE-PLAN-009 | ⬜ 待实现 |
| 10 | `tech_design/2026-11-22-layer-checklist/README.md` | 修改 | KD-2 / KD-3 / KD-6 | V-10 / criteria:CHANGE-PLAN-010 | ⬜ 待实现 |
| 11 | `plan/2026-11-22-layer-checklist/layer-checklist.md` | 修改 | KD-2 / KD-3 / KD-6 | V-11 / criteria:CHANGE-PLAN-011 | ⬜ 待实现 |
| 12 | `WORKFLOW.md` | 修改 | KD-5 | V-12 / criteria:CHANGE-PLAN-012 | ⬜ 待实现 |

---

## 变更清单 (Changes)

> 本仓 0 关联代码仓: Change 直接列在本段, 用 h3 标题 `### Change #N:` 加文件路径; 不做分仓分组, 路径不带仓库标识前缀。

### Change #1: `schema/prd-checklist.md`

**遵循决策**: KD-1 — 权威清单落在 schema 侧, 产物以自检清单段实例化

**对应单元用例**: V-1

**变更描述**:
- **新增**: PRD 层权威清单文件, 每行一个条目, 字段为 项 id / 来源 / 要求 / 判定方; 覆盖 PRD 层机器必填项全集 (判据项 + 模板门禁项 + 脚本项)。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 判据项的项 id 必须与 `schema/criteria.json` 的 prd 层判据 id 集合逐字相等; GATE 项 id 形如 `GATE-PRD-<两位序号>`, 层内唯一且发布后不复用, 删除项留空号并在变更记录写明 (KD-2)。
- 来源列只取 判据项 / 模板门禁项 / 脚本项 三值之一; 判定方列只取 机器 / 人工 (KD-3)。
- **不做**: 不在清单文件里写判定规则、阈值或解析逻辑 —— 机器判定仍由既有脚本承担 (PRD「不在范围内 (Out of Scope)」第 1 条)。

**验证**: V-1 / V-12 / criteria:CHANGE-PLAN-001

---

### Change #2: `schema/tech_design-checklist.md`

**遵循决策**: KD-1 — 权威清单落在 schema 侧, 产物以自检清单段实例化

**对应单元用例**: V-2

**变更描述**:
- **新增**: Tech Design 层权威清单文件, 层码 TD, 每行一个条目, 字段同 Change #1。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 判据项 id 集合与 `schema/criteria.json` 的 td 层判据 id 集合逐字相等; GATE 项 id 形如 `GATE-TD-<两位序号>`, 层内唯一且不复用。
- Tech Design 层有四个子文件, 但清单项只描述该层的机器必填项全集, 不按子文件拆行。
- **不做**: 不新增任何脚本或判据来自动派生本文件 (KD-3 / PT-1)。

**验证**: V-2 / V-12 / criteria:CHANGE-PLAN-002

---

### Change #3: `schema/plan-checklist.md`

**遵循决策**: KD-1 — 权威清单落在 schema 侧, 产物以自检清单段实例化

**对应单元用例**: V-3

**变更描述**:
- **新增**: Plan 层权威清单文件, 层码 PLAN, 每行一个条目, 字段同 Change #1。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 判据项 id 集合与 `schema/criteria.json` 的 plan 层判据 id 集合逐字相等; GATE 项 id 形如 `GATE-PLAN-<两位序号>`, 层内唯一且不复用。
- **不做**: 不把本 Plan 自身「实现」出来的清单当作清单本体; 本文件是计划, 清单本体是本文件。

**验证**: V-3 / V-12 / criteria:CHANGE-PLAN-003

---

### Change #4: `schema/test_case-checklist.md`

**遵循决策**: KD-1 — 权威清单落在 schema 侧, 产物以自检清单段实例化

**对应单元用例**: V-4

**变更描述**:
- **新增**: Test Case 层权威清单文件, 层码 TC, 每行一个条目, 字段同 Change #1。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 判据项 id 集合与 `schema/criteria.json` 的 test-case 层判据 id 集合逐字相等; GATE 项 id 形如 `GATE-TC-<两位序号>`, 层内唯一且不复用。
- 该层未启用时 (仓内不存在 `test_cases/` 下的规格制品) 本文件与该层实例段一并不适用, 不得为未启用层硬造清单 (接口 1 变体 C)。
- **不做**: 不因 Test Cases 是可选层就给它单开一套例外口径。

**验证**: V-4 / V-12 / criteria:CHANGE-PLAN-004

---

### Change #5: `schema/prd.md`

**遵循决策**: KD-1 / KD-6 — 清单段位置固定, 层模板只放实例写法

**对应单元用例**: V-5

**变更描述**:
- **新增**: 模板正文里一段 `## 自检清单 (Self-Check)`, 写明实例行的字段 (勾选标记 / 项 id / 要求 / 证据) 与结论块的三行格式 (自检结论 / 执行命令与退出码 / 缺失项), 并给出层码 PRD 与 GATE 前缀写法。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 段位置固定在模板正文的 `## 复审 (Review)` 段之前, 供产物作者照抄 (KD-6)。
- **不做**: 模板不内嵌清单全集 (KD-1 选定独立权威清单文件方案), 模板内只放格式与指针; 模板不写判定规则。

**验证**: V-5 / criteria:CHANGE-PLAN-005

---

### Change #6: `schema/tech_design/README.md`

**遵循决策**: KD-1 / KD-6 — 清单段位置固定, 层模板只放实例写法

**对应单元用例**: V-6

**变更描述**:
- **新增**: Tech Design 层模板加一段 `## 自检清单 (Self-Check)`, 写明实例行格式、结论块三行格式与层码 TD。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 模板段写明 Tech Design 层只在入口文件放一份清单实例, 三个子文件不各放一份 (KD-6)。
- **不做**: 不在子文件模板里加第二份自检清单段。

**验证**: V-6 / criteria:CHANGE-PLAN-006

---

### Change #7: `schema/plan.md`

**遵循决策**: KD-1 / KD-6 — 清单段位置固定, 层模板只放实例写法

**对应单元用例**: V-7

**变更描述**:
- **新增**: Plan 层模板加一段 `## 自检清单 (Self-Check)`, 写明实例行格式、结论块三行格式与层码 PLAN。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 模板段写明 Plan 层清单实例固定落在 `plan/<date>-<topic>/<topic>.md` 入口文件内、复审段之前 (KD-6)。
- **不做**: 模板内不写判定规则、不写阈值。

**验证**: V-7 / criteria:CHANGE-PLAN-007

---

### Change #8: `schema/test_case.md`

**遵循决策**: KD-1 / KD-6 — 清单段位置固定, 层模板只放实例写法

**对应单元用例**: V-8

**变更描述**:
- **新增**: Test Case 层模板加一段 `## 自检清单 (Self-Check)`, 写明实例行格式、结论块三行格式与层码 TC。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 该层未启用时该段不生效, 不影响可选层的启用判定。
- **不做**: 不因层可选就改变清单项 id 形态与结论块三行格式。

**验证**: V-8 / criteria:CHANGE-PLAN-008

---

### Change #9: `prd/2026-11-22/layer-checklist.md`

**遵循决策**: KD-2 / KD-3 / KD-6 — 缺项结论固定格式, 机器判定归既有脚本, 清单段位置固定

**对应单元用例**: V-9

**变更描述**:
- **新增**: 无。
- **修改**: 在 `## 复审 (Review)` 段之前插入 `## 自检清单 (Self-Check)` 段 —— 逐行复制 PRD 层权威清单的全部行并逐行勾选, 末尾写结论块三行。
- **删除**: 无。

**策略约束**:
- 缺失项行固定写 `缺失:<标识> — <判据 id>: <机器消息原文>`; 判据族缺项必须带判据 id, 结构性缺项取模板段短名 (KD-2)。
- 结论块必须附实际跑过的命令与退出码; 消息原文逐字转录, 不改写、不概括 (KD-3)。
- **不做**: 清单不自行判定、不写阈值; 不得用改结论文字的方式掩盖命令退出码非 0 (KD-4)。

**验证**: V-9 / criteria:CHANGE-PLAN-009

---

### Change #10: `tech_design/2026-11-22-layer-checklist/README.md`

**遵循决策**: KD-2 / KD-3 / KD-6 — 缺项结论固定格式, 机器判定归既有脚本, 清单段位置固定

**对应单元用例**: V-10

**变更描述**:
- **新增**: 无。
- **修改**: 在入口文件的 `## 复审 (Review)` 段之前插入 `## 自检清单 (Self-Check)` 段, 逐行复制 Tech Design 层权威清单并勾选, 末尾写结论块三行。
- **删除**: 无。

**策略约束**:
- Tech Design 层只有入口文件一份清单实例与一个结论块, `ards.md` / `apis.md` / `data-model.md` 三个子文件不各放一份 (KD-6)。
- 结论块的结论、命令与退出码、缺失项三行不得与既有 `## 门禁清单` 段合并成一份 (语义不同: 门禁清单是完成检查项, 自检清单是逐项声明加结论)。
- **不做**: 不在子文件里补第二份清单段。

**验证**: V-10 / criteria:CHANGE-PLAN-010

---

### Change #11: `plan/2026-11-22-layer-checklist/layer-checklist.md`

**遵循决策**: KD-2 / KD-3 / KD-6 — 缺项结论固定格式, 机器判定归既有脚本, 清单段位置固定

**对应单元用例**: V-11

**变更描述**:
- **新增**: 无。
- **修改**: 在本文件的 `## 复审 (Review)` 段之前插入 `## 自检清单 (Self-Check)` 段, 逐行复制 Plan 层权威清单并勾选, 末尾写结论块三行。
- **删除**: 无。

**策略约束**:
- 该实例段属于实施工作项的落点, 不在本轮 (只到 `Ready` 交接态) 写入本文件。
- 实例项集合必须与 Plan 层权威清单文件一致, 不一致即判漂移。
- **不做**: 不得把本 Plan 自身的判据判定结果冒充成清单项的勾选状态。

**验证**: V-11 / criteria:CHANGE-PLAN-011

---

### Change #12: `WORKFLOW.md`

**遵循决策**: KD-5 — 同步的触发条件与同提交更新范围

**对应单元用例**: V-12

**变更描述**:
- **新增**: 无。
- **修改**: 在提交约定处增加一条卡点 —— 任何改动某层机器必填项 (判据集合 / 层模板必填段 / 门禁脚本对该层的必填结构校验) 的提交, 必须同时改该层权威清单文件; 清单文件与机器必填项的差异非空即判漂移, 该提交不得合并。
- **删除**: 无。

**策略约束**:
- 同一次提交必须一起动的三处: 该层权威清单文件 / 层模板的实例段 / 受影响产物的实例段 (存量产物可延后到下次修订, 清单文件不可延后)。
- 变更记录须写明本提交新增或删除了哪些清单项 id。
- **不做**: 不新增脚本、不新增判据、不新增状态名来自动执行这条卡点 —— 卡点由复审人执行 (KD-3 / PRD「不在范围内 (Out of Scope)」)。

**验证**: V-12 / criteria:CHANGE-PLAN-012

---

## TDD 执行流程 (TDD Flow)

> 本仓 0 关联代码仓, 本特性没有可运行的代码; 下列循环的「测试」是既有校验命令与复审核对, 「实现」是文档变更。

```mermaid
sequenceDiagram
    participant Author as 产物作者
    participant Checklist as 权威清单文件
    participant Artifact as 产物入口文件
    participant Gate as 既有校验命令
    Author->>Checklist: 复制该层全部清单行
    Author->>Artifact: 在自检清单段写入清单行
    Author->>Artifact: 逐行勾选, 未满足项留空
    Author->>Gate: 执行该层校验命令
    Gate-->>Author: 退出码与缺项消息
    Author->>Artifact: 写结论块三行 (结论 / 命令与退出码 / 缺失项)
```

**TDD 循环规则**:
- Red: 先跑该层既有校验命令, 记录报出的缺项 (判据 id 与消息原文), 作为清单行的证据来源。
- Green: 补齐清单行与产物结构, 直到该命令退出码为 0。
- Refactor: 清单行保持一行一要求, 结论块保持三行; 重跑全部 V 用例保持绿。
- 一次只让一个 V 用例从红变绿; 全部 V 用例绿 ⇒ 该层产物可进复审。

---

## 跨文件引用对账 (Cross-Reference Reconciliation)

> 验证本 Plan 引用的所有外部标识符都存在且指向正确 —— 漏一个会导致实现走偏。
> 路径深度: Plan 位于 `plan/<YYYY-MM-DD>-<topic>/<topic>.md`, 到 `tech_design/` 与 `prd/` 都是两级相对路径 (`../../`)。

| 引用类型 | 标识 | 来源 | 已对账 | 备注 | 覆盖 |
|----------|------|------|--------|------|------|
| 关键决策 | KD-1 | `../../tech_design/2026-11-22-layer-checklist/ards.md` | [x] | 权威清单落 schema 侧, 产物以自检清单段实例化 | V-1, V-2, V-3, V-4, V-5, V-6, V-7, V-8 |
| 关键决策 | KD-2 | `../../tech_design/2026-11-22-layer-checklist/ards.md` | [x] | 项 id 两种形态与缺项结论固定格式 | V-1, V-2, V-3, V-4, V-9, V-10, V-11 |
| 关键决策 | KD-3 | `../../tech_design/2026-11-22-layer-checklist/ards.md` | [x] | 清单只承载声明与证据, 机器判定归既有脚本 | V-9, V-10, V-11 |
| 关键决策 | KD-4 | `../../tech_design/2026-11-22-layer-checklist/ards.md` | [x] | 全勾选与退出码是同向性命题而非因果 | V-10, V-11 |
| 关键决策 | KD-5 | `../../tech_design/2026-11-22-layer-checklist/ards.md` | [x] | 触发条件与同提交三件套 | V-12 |
| 关键决策 | KD-6 | `../../tech_design/2026-11-22-layer-checklist/ards.md` | [x] | 清单段位置与产物级唯一性 | V-5, V-6, V-7, V-8, V-9, V-10, V-11 |
| 接口契约 | 接口 1 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 权威清单文件契约 (项 id / 来源 / 要求 / 判定方) | V-1, V-2, V-3, V-4, V-12 |
| 接口契约 | 接口 2 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 产物自检清单段契约 (勾选标记 / 证据) | V-5, V-6, V-7, V-8, V-9, V-10, V-11 |
| 接口契约 | 接口 3 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 结论块契约 (通过 / 不通过 / 未执行 / 漂移 四变体) | V-9, V-10, V-11 |
| 接口契约 | 接口 4 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 缺项标识契约 (缺失前缀 / 标识 / 判据 id / 消息原文) | V-9 |
| 接口契约 | 接口 5 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 同步契约 (同提交三处一起动) | V-12 |
| 时序图 | SYS-1 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 自检与结论的闭环 | V-9, V-10 |
| 时序图 | SYS-2 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 全勾选与退出码的同向性判定 | V-10, V-11 |
| 时序图 | MOD-1 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | 清单实例化 (权威清单 → 产物实例段 → 结论块) | V-1, V-2, V-3, V-4, V-9, V-10, V-11 |
| 时序图 | MOD-2 | `../../tech_design/2026-11-22-layer-checklist/apis.md` | [x] | schema 必填项变更引发的清单同步 | V-12 |
| PRD 需求 | AC-1 | `../../prd/2026-11-22/layer-checklist.md` | [x] | 清单项与该层机器必填项一一对应 | V-1, V-2, V-3, V-4, V-5, V-6, V-7, V-8 |
| PRD 需求 | AC-2 | `../../prd/2026-11-22/layer-checklist.md` | [x] | 缺项时结论明确指出缺哪一项 | V-9, V-10, V-11 |
| PRD 需求 | AC-3 | `../../prd/2026-11-22/layer-checklist.md` | [x] | 全勾选时该层校验脚本退出码为 0 | V-10, V-11 |
| PRD 需求 | AC-4 | `../../prd/2026-11-22/layer-checklist.md` | [x] | 必填项增删时同提交同步 | V-12 |
| PRD 场景 | S-1 | `../../prd/2026-11-22/layer-checklist.md` | [x] | 产出 PRD 后逐项自检 (含 But 分支) | V-1, V-2, V-3, V-4, V-5, V-6, V-7, V-8, V-9 |
| PRD 场景 | S-2 | `../../prd/2026-11-22/layer-checklist.md` | [x] | 自检结论与门禁结论一致 | V-10, V-11 |
| PRD 场景 | S-3 | `../../prd/2026-11-22/layer-checklist.md` | [x] | 模板必填项变更 | V-12 |
| 验证用例 | V-1 | 本文件 | [x] | PRD 层权威清单的判据项与 prd 层判据集逐字相等, 覆盖 Change #1 | S-1, AC-1, Change #1 |
| 验证用例 | V-2 | 本文件 | [x] | TD 层权威清单的判据项与 td 层判据集逐字相等, 覆盖 Change #2 | S-1, AC-1, Change #2 |
| 验证用例 | V-3 | 本文件 | [x] | Plan 层权威清单的判据项与 plan 层判据集逐字相等, 覆盖 Change #3 | S-1, AC-1, Change #3 |
| 验证用例 | V-4 | 本文件 | [x] | TC 层权威清单的判据项与 test-case 层判据集逐字相等, 覆盖 Change #4 | S-1, AC-1, Change #4 |
| 验证用例 | V-5 | 本文件 | [x] | PRD 层模板含自检清单段与结论块三行, 覆盖 Change #5 | S-1, AC-1, Change #5 |
| 验证用例 | V-6 | 本文件 | [x] | TD 层模板含自检清单段且只落入口文件, 覆盖 Change #6 | S-1, AC-1, Change #6 |
| 验证用例 | V-7 | 本文件 | [x] | Plan 层模板含自检清单段与实例落点, 覆盖 Change #7 | S-1, AC-1, Change #7 |
| 验证用例 | V-8 | 本文件 | [x] | TC 层模板含自检清单段与未启用层口径, 覆盖 Change #8 | S-1, AC-1, Change #8 |
| 验证用例 | V-9 | 本文件 | [x] | PRD 产物的清单段与缺项结论块指名缺哪一项, 覆盖 Change #9 | S-1, AC-2, Change #9 |
| 验证用例 | V-10 | 本文件 | [x] | TD 产物的结论块与退出码同向, 覆盖 Change #10 | S-2, AC-3, Change #10 |
| 验证用例 | V-11 | 本文件 | [x] | Plan 产物的漂移缺陷闭环, 覆盖 Change #11 | S-2, AC-3, Change #11 |
| 验证用例 | V-12 | 本文件 | [x] | 必填项变更时清单与提交卡点同提交同步, 覆盖 Change #1 ~ #4 与 #12 | S-3, AC-4, Change #1, Change #2, Change #3, Change #4, Change #12 |

实现基线: 不适用 —— 本项目无关联代码仓 (AGENTS.md §1.1 只登记 A 行), 故本 Plan 无分支与 SHA 基线。

**对账规则**:
- 每一行都已勾选 `[x]`; 只要还有未勾选行, 判据即不通过。
- 「覆盖」列填被该行引用条目覆盖的稳定 ID 集合, 该列不得为空。

---

## 验证用例 (Verification)

> 用 Given / When / Then 描述; 这些用例在实施工作项的 TDD 阶段被逐条执行与核对。

### V-1: PRD 层权威清单的判据项与 prd 层判据集逐字相等

**场景**: S-1

**断言归属**: Change #1

- **Given**: `schema/prd-checklist.md` 已按四列形态 (项 id / 来源 / 要求 / 判定方) 建立, 头部写明层码 PRD
- **When**: 复审人取出该文件的判据项 id 列, 与 `schema/criteria.json` 中 `layer` 为 `prd` 的判据 id 列逐字比对, 并逐行核「要求」列与「判定方」列
- **Then**: 两侧判据项 id 集合逐字相等 (无多出项, 无缺少项); 每个判据项行的「要求」列与该 id 在 `schema/criteria.json` 的 title 逐字相等; 判定方由来源派生 (判据项 / 脚本项 ⇒ 机器, 模板门禁项 ⇒ 人工), 无手改; 该层 GATE 项 id 形如 `GATE-PRD-<两位序号>`, 层内唯一且序号不复用
- **覆盖变更**: Change #1 (`schema/prd-checklist.md` 新增)

### V-2: TD 层权威清单的判据项与 td 层判据集逐字相等

**场景**: S-1

**断言归属**: Change #2

- **Given**: `schema/tech_design-checklist.md` 已建立, 头部写明层码 TD
- **When**: 复审人取出该文件的判据项 id 列, 与 `schema/criteria.json` 中 `layer` 为 `td` 的判据 id 列逐字比对, 并核该层的清单粒度
- **Then**: 两侧判据项 id 集合逐字相等; 该清单描述 TD 层机器必填项的全集, **不按 `ards.md` / `apis.md` / `data-model.md` 三个子文件拆行**; 判定方由来源派生, 无手改; 该层 GATE 项 id 形如 `GATE-TD-<两位序号>`, 层内唯一
- **覆盖变更**: Change #2 (`schema/tech_design-checklist.md` 新增)

### V-3: Plan 层权威清单的判据项与 plan 层判据集逐字相等

**场景**: S-1

**断言归属**: Change #3

- **Given**: `schema/plan-checklist.md` 已建立, 头部写明层码 PLAN
- **When**: 复审人取出该文件的判据项 id 列, 与 `schema/criteria.json` 中 `layer` 为 `plan` 的判据 id 列逐字比对, 并核「清单本体」的身份
- **Then**: 两侧判据项 id 集合逐字相等; 清单本体是该文件自身, **不把本 Plan 制品里计划写出的清单内容当成清单本体**; 判定方由来源派生, 无手改; 该层 GATE 项 id 形如 `GATE-PLAN-<两位序号>`, 层内唯一
- **覆盖变更**: Change #3 (`schema/plan-checklist.md` 新增)

### V-4: TC 层权威清单的判据项与 test-case 层判据集逐字相等

**场景**: S-1

**断言归属**: Change #4

- **Given**: `schema/test_case-checklist.md` 已建立, 头部写明层码 TC
- **When**: 复审人取出该文件的判据项 id 列, 与 `schema/criteria.json` 中 `layer` 为 `test-case` 的判据 id 列逐字比对, 并核该层的启用判定
- **Then**: 两侧判据项 id 集合逐字相等; 该层未启用 (仓内 `test_cases/` 下无规格制品) 时本清单文件与该层实例段一并不适用, **不为未启用层硬造清单**; 判定方由来源派生, 无手改; 该层 GATE 项 id 形如 `GATE-TC-<两位序号>`, 层内唯一
- **覆盖变更**: Change #4 (`schema/test_case-checklist.md` 新增)

### V-5: PRD 层模板含自检清单段与结论块三行

**场景**: S-1

**断言归属**: Change #5

- **Given**: `schema/prd.md` 已加入 `## 自检清单 (Self-Check)` 段
- **When**: 复审人核该段的位置、段内写的字段 (勾选标记 / 项 id / 要求 / 证据) 与结论块三行 (自检结论 / 执行命令与退出码 / 缺失项), 并核段内是否内嵌了 PRD 层清单全集
- **Then**: 该段在模板的 `## 复审 (Review)` 段之前; 段内只写实例写法与指向 `schema/prd-checklist.md` 的指针, **不内嵌清单全集、不写判定规则或阈值**; 结论块三行的写法写全
- **覆盖变更**: Change #5 (`schema/prd.md` 修改)

### V-6: TD 层模板含自检清单段且只落入口文件

**场景**: S-1

**断言归属**: Change #6

- **Given**: `schema/tech_design/README.md` 已加入 `## 自检清单 (Self-Check)` 段
- **When**: 复审人核该段的位置、层码 TD 的写法, 以及它是否写明「TD 层只在入口文件放一份清单实例」
- **Then**: 该段在模板的 `## 复审 (Review)` 段之前; 段内写明 TD 层清单实例只在入口文件一份, **`ards.md` / `apis.md` / `data-model.md` 三个子文件模板各不含一份**; 段内不内嵌清单全集、不写判定规则
- **覆盖变更**: Change #6 (`schema/tech_design/README.md` 修改)

### V-7: Plan 层模板含自检清单段与实例落点

**场景**: S-1

**断言归属**: Change #7

- **Given**: `schema/plan.md` 已加入 `## 自检清单 (Self-Check)` 段
- **When**: 复审人核该段的位置与它写明的实例落点
- **Then**: 该段在模板的 `## 复审 (Review)` 段之前; 段内写明 Plan 层清单实例固定落在 `plan/<日期>-<主题>/<主题>.md` 入口文件内、复审段之前; 段内不写判定规则与阈值、不内嵌清单全集
- **覆盖变更**: Change #7 (`schema/plan.md` 修改)

### V-8: TC 层模板含自检清单段与未启用层的口径

**场景**: S-1

**断言归属**: Change #8

- **Given**: `schema/test_case.md` 已加入 `## 自检清单 (Self-Check)` 段
- **When**: 复审人核该段的位置、层码 TC 的写法, 以及该层的启用判定是否被写进段内
- **Then**: 该段在模板的 `## 复审 (Review)` 段之前; 段内写明该层未启用时该段不生效、不影响可选层的启用判定; 清单项 id 形态与结论块三行写法与其它层一致, **不因该层可选就另立例外口径**
- **覆盖变更**: Change #8 (`schema/test_case.md` 修改)

### V-9: PRD 产物的自检清单段与缺项结论块

**场景**: S-1

**断言归属**: Change #9

- **Given**: 一份 Draft PRD 缺少 `## 不在范围内 (Out of Scope)` 段, 其自检清单段已按 `schema/prd-checklist.md` 逐行复制并勾选
- **When**: 复审人跑 PRD 层校验命令 (在临时工作副本上), 把机器输出转录进该产物的结论块缺失项行
- **Then**: 缺失项行以 `缺失:不在范围内` 开头, 后接该缺项对应的判据 id 与机器消息原文 (逐字转录, 不改写不概括); 自检结论写 不通过, **不得写「全部通过」**; 该产物的清单段每行都有项 id 与勾选标记, 且每一项能在 PRD 正文定位到对应段落; 清单段在 `## 复审 (Review)` 段之前, 一个产物恰有一份清单段与一个结论块
- **覆盖变更**: Change #9 (`prd/2026-11-22/layer-checklist.md` 修改)

### V-10: TD 产物的自检清单段与结论块同退出码同向

**场景**: S-2

**断言归属**: Change #10

- **Given**: Tech Design 入口文件的自检清单段已按 `schema/tech_design-checklist.md` 逐行复制并全部勾选, 该层校验命令已实际执行过
- **When**: 复审人把该命令与退出码写进结论块第二行, 并逐条核结论块三行
- **Then**: 退出码 0 ⇒ 自检结论写 通过、缺失项写 无; 退出码非 0 ⇒ 结论写 不通过并逐条列出缺失项; 结论与退出码不一致时**以脚本输出为准**重写结论块; 该产物的清单段每行都有项 id 与勾选标记, 且每一项能在 TD 正文定位到对应段落; TD 层只有入口文件一份清单实例与一个结论块, 三个子文件不含第二份
- **覆盖变更**: Change #10 (`tech_design/2026-11-22-layer-checklist/README.md` 修改)

### V-11: Plan 产物的自检清单段与漂移缺陷闭环

**场景**: S-2

**断言归属**: Change #11

- **Given**: 本 Plan 入口文件的自检清单段全部勾选, 但该层校验命令退出码非 0 (清单漏列一个必填项造成)
- **When**: 复审人比对脚本报出的缺项是否已被清单覆盖, 并按结论块三行写下结论
- **Then**: 该缺项已在清单内 ⇒ 结论写 不通过并列出该缺失项; 该缺项未被清单覆盖 ⇒ 记为**清单缺行**并在同一次提交内补该清单项; 结论块与机器消息原文逐字一致, **不得用改结论文字掩盖退出码非 0**; 该产物的清单项集合与 `schema/plan-checklist.md` 一致, 不一致即判漂移; 勾选状态由作者在文本层给出, **不得把 Plan 自身的判据判定结果冒充成勾选状态**
- **覆盖变更**: Change #11 (`plan/2026-11-22-layer-checklist/layer-checklist.md` 修改)

### V-12: 必填项变更时清单与提交卡点同提交同步

**场景**: S-3

**断言归属**: Change #12

- **Given**: `schema/plan.md` 新增了一个机器必填段
- **When**: Plan 层清单在同一次提交内更新, 三处一起动: 该层权威清单文件 / 层模板实例段 / 受影响产物的实例段; 提交卡点按 `WORKFLOW.md` 的约定执行
- **Then**: 四份权威清单文件与 `WORKFLOW.md` 的提交约定行在**同一次提交**里出现; 权威清单文件的项数与 `scripts/check-md-schema.py` 实际校验的段数一致, 变更记录写明新增与删除的项 id; 只改了一部分时提交卡点判为漂移并阻断合并; 卡点不新增脚本、不新增判据、不新增状态名, 由复审人执行
- **覆盖变更**: Change #1 ~ Change #4 (四个权威清单文件) 与 Change #12 (提交卡点)

---

## 业务约束 (Business Constraints)

> 每条约束带稳定 ID `B-n`; `B-n` 在本文件内唯一。

**前置条件**:
- B-1 该层的权威清单文件已建立且项集合完整, 产物的自检结论才允许写 通过; 该层未启用时 (例如 Test Cases 层无规格制品) 该层判定为不适用, 不参与清单核对
- B-2 写结论块前必须已实际执行该层校验命令并拿到退出码; 未执行的命令写 未跑, 且复审不得据此判定通过

**不变量**:
- B-3 状态枚举与状态机不变: 本特性只新增文档, 状态推进仍只走 `ssdctl advance`, 不自造第五种状态名
- B-4 不新增或修改任何校验脚本: 判定口径唯一, 机器判定由既有脚本承担, 清单只承载声明与证据
- B-5 清单项 id 只有两种形态: 判据 id 原样, 或 `GATE-<层码>-<两位序号>`; GATE 序号层内唯一且发布后不复用
- B-6 一个产物一份自检清单段与一个结论块, 位于入口文件内且在 `## 复审 (Review)` 段之前; Tech Design 层的三个子文件不各放一份

**后置条件**:
- B-7 权威清单文件与该层判据 id 集合逐字一致; 差异非空即判漂移, 该层提交不得合并
- B-8 结论块写 通过 时必须附该层脚本退出码 0 且缺失项写 无; 写 不通过 时缺失项不得为空, 除非脚本退出码非 0 且未报出缺项 (此时写清单缺行)
- B-9 存量产物允许延后回填, 但新产出物必须带清单段; 存量产物在下次修订时补齐

**副作用**:
- B-10 本特性无运行时副作用: 不引入外部事实依赖, 不触状态机, 回滚只需删除新增清单文件与模板段, 无数据迁移

---

## 开发约束 (Development Constraints)

| 约束 | 值 |
|------|-----|
| 并发 | 不适用: 本仓 0 关联代码仓, 本特性只有文档变更, 无并发面 |
| 事务边界 | 不适用: 无运行时写入, 无事务; 一次提交内的清单与必填项同步由提交卡点保证原子可见 |
| 幂等性 | 清单以项 id 为主键, 同一 id 重复写入视为同一行; 同一次提交内清单更新必须一次到位, 不允许部分更新 |
| 重试 | 不适用: 无外部调用; 校验命令由人工按 V 用例逐条复跑 |
| 超时 | 不适用: 无外部调用; 命令超时行为沿用既有脚本自身行为 |

---

## 完成检查 (Completion Gate)

### 实现层
- [ ] **权威清单落地** — 4 个 `schema/<层码>-checklist.md` 已建立, 各自判据项 id 集合与 `schema/criteria.json` 对应层逐字相等
- [ ] **模板实例段落地** — 4 个层模板各有一段 `## 自检清单 (Self-Check)`, 位置在 `## 复审 (Review)` 之前, 只写格式与指针, 不内嵌清单全集
- [ ] **产物实例落地** — PRD / Tech Design / Plan 三份产物各有一份自检清单段与一个结论块, Tech Design 的三个子文件无第二份
- [ ] **提交卡点落地** — WORKFLOW.md 的提交约定含「改机器必填项须同提交改清单」
- [ ] **无越界** — `scripts/**`、状态枚举与状态机零改动; 全仓门禁退出码保持 0

### 验证层
- [ ] **V-1 通过** — `schema/prd-checklist.md` 的判据项 id 集合与 prd 层判据集逐字相等, 要求列与判据 title 逐字相等
- [ ] **V-2 通过** — `schema/tech_design-checklist.md` 的判据项 id 集合与 td 层判据集逐字相等, 且不按子文件拆行
- [ ] **V-3 通过** — `schema/plan-checklist.md` 的判据项 id 集合与 plan 层判据集逐字相等, 且清单本体是该文件自身
- [ ] **V-4 通过** — `schema/test_case-checklist.md` 的判据项 id 集合与 test-case 层判据集逐字相等, 未启用层不硬造清单
- [ ] **V-5 通过** — `schema/prd.md` 含自检清单段与结论块三行, 只写实例写法与指针
- [ ] **V-6 通过** — `schema/tech_design/README.md` 含自检清单段, 且写明只在入口文件放一份
- [ ] **V-7 通过** — `schema/plan.md` 含自检清单段, 且写明实例落在入口文件内
- [ ] **V-8 通过** — `schema/test_case.md` 含自检清单段, 且未启用层不生效
- [ ] **V-9 通过** — PRD 产物的缺项结论行以 `缺失:<标识>` 开头并附判据 id 与机器消息原文, 结论不写「全部通过」
- [ ] **V-10 通过** — TD 产物的结论块与退出码同向, 三个子文件无第二份清单段
- [ ] **V-11 通过** — Plan 产物的漂移缺口按清单缺行闭环, 结论不被文字掩盖
- [ ] **V-12 通过** — 必填项变更时四份清单与 `WORKFLOW.md` 的提交约定行同提交出现, 项数与脚本实际校验项数一致
- [ ] **约束满足** — B-1 ~ B-10 全部满足, 开发约束表逐项核对

### 引用层
- [ ] **KD 引用对账** — 本 Plan 引用的 KD-1 ~ KD-6 全部存在于 `../../tech_design/2026-11-22-layer-checklist/ards.md`
- [ ] **MOD / SYS 引用对账** — 本 Plan 引用的 SYS-1、SYS-2、MOD-1、MOD-2 与接口 1 ~ 接口 5 全部存在于 `../../tech_design/2026-11-22-layer-checklist/apis.md`
- [ ] **PRD 引用对账** — 本 Plan 引用的 AC-1 ~ AC-4 与 S-1 ~ S-3 全部存在于 `../../prd/2026-11-22/layer-checklist.md`
- [ ] **V 引用闭环** — V-1 ~ V-12 与 Change #1 ~ #12 一一对应: 每个 Change 段恰一条 **对应单元用例** 行, 其值是同号的 V-n (Change #n 配 V-n); 且恰有一条 V-n 的 **断言归属** 指向它; 每个 V-n 恰归属一个 Change; 每个 V-n 的 **覆盖变更** 区间含其归属的 Change; V-1 ~ V-12 覆盖 S-1 ~ S-3 三个场景全部

### 流程层
- [ ] **判据全绿** — `ssdctl criteria plan/2026-11-22-layer-checklist/layer-checklist.md` 退出码 0
- [ ] **状态推进留痕** — 状态块 4 行与复审块 4 行由 `ssdctl advance` 代写, 并用 `ssdctl verify` 复核状态块与复审块一致
- [ ] **提交归人** — 本 Plan 的提交由人执行 (WORKFLOW.md §13.4 R-7), agent 不做 git 写操作

---

## 复审 (Review)

> **评审人**: agent:plan-author
> **评审日期**: 2026-11-27
> **评审结论**: 通过
> **评审方式**: 自动判据

---

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-27 | 初始: layer-checklist 的 Plan — 12 项 Change (4 个权威清单文件 + 4 个层模板实例段 + 3 份产物实例 + 1 条提交卡点)、5 个验证用例 (覆盖 S-1 ~ S-3)、10 条业务约束、27 行跨文件引用对账 |
| 2026-11-28 | Round 8 改造 (task-26 / REQ-1 / REQ-3): 12 个 Change 段各加一条反向边 **对应单元用例** (值 = 同号的 V-n); 验证用例由 5 条拆为 V-1 ~ V-12, 每条恰归属一个同号 Change 且 Given/When/Then 改写为该 Change 单文件粒度; 变更索引表与各 Change 段的「验证」列同步新编号; 跨文件引用对账表扩到 34 行 (V-1 ~ V-12 各一行); 完成检查验证层扩到 12 条 V 通过 + V 引用闭环改为双向一一对应口径 |
