# Plan: {主题}

> **状态**: Draft | Ready | Implemented | Deprecated
> **状态主体**: agent:{id} | human:{handle}
> **状态时间**: {YYYY-MM-DDTHH:MM:SS±HH:MM}
> **状态依据**: criteria:{id}[,{id}…] | external:{ref}
> **来源 Tech Design**: [../../tech_design/{YYYY-MM-DD}-{topic}/](../../tech_design/{YYYY-MM-DD}-{topic}/README.md)
> **来源 PRD**: [../../prd/{YYYY-MM-DD}/{topic}.md](../../prd/{YYYY-MM-DD}/{topic}.md)
> **参考 Test Cases**: `test_cases/{YYYY-MM-DD}/{topic}.md`
> **创建日期**: {YYYY-MM-DD}
> **最后更新**: {YYYY-MM-DD}

> **状态取值**: 只能是 `Draft` / `Ready` / `Implemented` / `Deprecated` 四者之一, 不得自造状态名。
> **主体口径**: `agent:<id>` = 机器写入, `human:<handle>` = 人工写入。**agent 不得填 `human:` 前缀、不得代填人名**(INV-3);`--actor` 只接受 `agent:<id>`,**机器不代填人名**。**已知代价**:机器只能证明「人工署名写在本制品的 `## 复审 (Review)` 段内、形态合法、机器没有代填」,**无法证明**「确系本人所写」(实施契约 §5.2 / §6.3)。
> **状态推进**: agent 按 `schema/criteria.json` 的判据推进 —— 判据全绿即可由机器代写 `Ready`;`Implemented` 需外部事实依据(`external:`, 如外部代码仓 PR merged), 且 PRD / Tech Design / Plan 三件套**必须同时**回写;**人可新增素材,或在本制品的 `## 复审 (Review)` 段写署名,然后跑同一条 `bash scripts/ssdctl.sh advance` 推进 —— 人与 agent 走同一条流水线**;上游转 `Deprecated` 时, 引用本 Plan 的 Test Case 一并 `Deprecated`。
> **依据形式**: `criteria:<id>[,{id}…]` = 判据 id 列表, `external:<ref>` = 外部事实。人工介入的载体是本文 `## 复审 (Review)` 段的 `评审人` / `评审方式`,**不写进 `状态依据`**。**状态块 4 行都要写** —— `Draft` 态写当次生成的 `状态主体` / `状态时间` / `状态依据`;升 `Ready` / `Implemented` 时后三行必填且非空。
> **复审块 (4 行, 机器校验)**: `评审人` / `评审日期` / `评审结论` / `评审方式` 4 行都要写(`Draft` 态值可留空, 升 `Ready` 前 4 行必填非空)。取值: 评审人 = `agent:<id>` | 裸 handle(人工), 评审日期 = `YYYY-MM-DD`, 评审结论 = 通过 | 有条件通过 | 需返工, 评审方式 = 自动判据 | 人工介入 | 外部事实。`评审人` 为 `agent:*` 时 `评审方式` 不得为 `人工介入`。
> **填写规则**: 「参考 Test Cases」是可选行 —— 填了必须是仓内**真实存在**、且以 test_cases/ 开头的路径(用反引号包裹);不适用就**删除整行**。
> **稳定 ID**: 验证用例 `### V-n: <名称>`(标题即声明)+ `**场景**: S-n`(声明它覆盖哪个上游 PRD 场景);业务约束 `- B-n <约束>`;跨文件引用对账表末尾的「覆盖」列填被引用条目覆盖的 ID 集合。
> **断言归属**: 每个 `### V-n` 段内用一行 `**断言归属**: Change #{n}[, Change #{n}…]` 声明该 V 用例承载哪些 Change 的断言 —— **行首粗体、不得带 bullet 前缀**(带 bullet 前缀的字段行对判据引擎不可见);每个 Change 至少被一个 V 归属;归属的 Change 号必须落在该 V 的 `**覆盖变更**` 区间内。**归属行不进「验证」列** —— 它不产生判据项,只声明人工腿的归属关系。
> **对应单元用例 (反向边)**: 每个 `### Change #{n}` 段内用一行 `**对应单元用例**: V-{n}` 声明归属该 Change 的单元用例 id(复核素材的来源)—— **行首粗体、不得带 bullet 前缀**。它与「验证」列里的 `V-n` **不同义**:**「验证」列的 `V-n` 是覆盖引用**(该 Change 触及哪些用例),**本行是归属声明**(该 Change 的复核素材来自哪条用例);两者并存、不互相替换。**一致性要求**: 本行的值必须等于那条把该 Change 列为归属的 V 用例的 id(常用 `V-{n}` ⇔ `Change #{n}`);本行同样**不进「验证」列** —— 它不产生判据项,只声明人工腿的归属关系。

> ⚠️ **设计原则**: Plan 是"实施指南",**不是**"替代实现"。变更描述用文字说明策略和约束,指导参与的 agent 写出代码。完整代码在 TDD 阶段产出。

---

## 变更索引 (Change Index)

> 快速扫读所有 Change,详细策略约束见下方"变更清单"各小节。**列语义**: `#` = 行号(正整数);`文件路径` = 该 Change 的写集文件(仓根相对路径);`类型` = 新增 / 修改 / 删除;`遵循决策` = `KD-n` 列表;`验证` = 覆盖引用(`V-n`)+ 判据项(`criteria:<id>` / `script:<ref>`),多条用 `/` 或空白分隔;判据项 id 另有 **per-Change 判据**形态 `criteria:CHANGE-<层码>-<三位序号>`(例 `criteria:CHANGE-PLAN-003`,定义在 `schema/change-criteria.json`,归属某一份 Plan 制品,只对该 Plan 生效);`同提交组` = 同一次提交内的 Change 组(留空 = 不属于任何组);`依赖` = 依赖的行号(`#n` 列表)。**状态取值**: `Todo` / `Doing` / `Done` / `Blocked` / `Dropped` —— 机器写者唯一写入口;遗留写法 `⬜ 待实现` / `🔄 进行中` / `✅ 已完成` / `⛔ 阻塞` / `⏭️ 已放弃` 读作同义 token(写入时一律用规范 token)。**向后兼容**: 旧 6 列表(无 `同提交组` / `依赖`)仍可解析 —— 缺这两列时同提交组为空、依赖为空。

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 | 状态 |
|---|---------|------|----------|------|----------|------|------|
| 1 | {file} | 新增/修改/删除 | KD-{n} | V-{n} | {组名} | #3 | ⬜ 待实现 |
| 2 | ... | ... | ... | ... | ... | ... | ... |

---

## 变更清单 (Changes)

> **单仓 / 0 代码仓**: Change 直接列在本段, 用 h3 标题 `### Change #1: {文件路径}`。
> **多仓 (≥2 个关联代码仓)**: 先按仓分组 —— 组标题用 h4 `#### {标识} 变更`, 组内 Change 用 h4 `#### Change #N: {标识}/{路径}`;路径**必须**带 `{标识}/` 前缀, 标识取 AGENTS.md §1.1「标识」列(不写目录名, 不写口语化仓库名)。
> **V 用例不按仓分组**: 按业务场景聚合, 一个场景可横跨多仓(V 用例段独立于本段)。
> **F11 规则**: 变更索引表的 `类型` 列必须与目标文件在**被实施仓的实际存在性**一致 —— 目标文件已存在 ⇒ `类型` = `修改`;目标文件不存在 ⇒ `类型` = `新增`;`删除` 只用于明确移除既有文件。每个 Change 块的 `**变更描述**` 动词必须与该 Change 在变更索引表里的 `类型` 列一致(`类型` = `修改` ⇒ 写「在既有文件里新增 / 改动」,**不得**写「新建 … 文件」)。

### Change #1: {文件路径}

**遵循决策**: KD-{n} — 此变更的设计依据

**对应单元用例**: V-{n}

**变更描述**:
- **新增**: {功能描述}
- **修改**: {改动描述}
- **删除**: {移除描述}

**策略约束**:
- {约束 1} — {为什么}
- {约束 2} — {为什么}
- **不做**: {明确排除的行为}

**验证**: V-{n}

---

### Change #2: {文件路径}

**遵循决策**: KD-{n}

**验证**: V-2 / V-3

---

## TDD 执行流程 (TDD Flow)

> 可视化本 Plan 的 TDD 循环(Red → Green → Refactor),供开发时参考

```mermaid
sequenceDiagram
    participant Dev as 开发者
    participant Test as 测试运行器
    participant Code as 源码

    Note over Dev,Code: Red 阶段
    Dev->>Test: 写 V-{n} 失败测试
    Test-->>Dev: 失败(符合预期)

    Note over Dev,Code: Green 阶段
    Dev->>Code: 写最少实现
    Dev->>Test: 跑测试
    Test-->>Dev: 通过

    Note over Dev,Code: Refactor 阶段
    Dev->>Code: 重构(保持测试通过)
    Dev->>Test: 重跑全部 V 用例
    Test-->>Dev: 全部通过
```

**TDD 循环规则**:
- 每个 V 用例**先写失败测试**(Red),后写实现(Green)
- 一次只让**一个** V 用例从红变绿,避免大爆炸
- Refactor 时**所有** V 用例必须保持绿
- 完成所有 V 用例 → Plan 状态 `Ready → Implemented`,对应 PRD 状态 `Ready → Implemented`

---

## 跨文件引用对账 (Cross-Reference Reconciliation)

> 验证本 Plan 引用的所有外部标识符**都存在且指向正确**——漏一个会导致实现走偏
>
> **路径深度**: Plan 位于 `plan/{YYYY-MM-DD}-{topic}/{topic}.md`, 到 `tech_design/` 是**两级**, 统一写 `../../tech_design/`。
>
> **代际自适应**: Tech Design 有 v4 / v3 两代, 按目录内文件存在性判定(存在 `ards.md` 或 `apis.md` → v4)。
> 下表「来源」列同时给出两代落点, 按本 Plan 实际引用的 TD 代际勾选对应那一行。

| 引用类型 | 标识 | 来源 | 已对账 | 备注 | 覆盖 |
|----------|------|------|--------|------|------|
| 关键决策 | KD-1 | v4: `../../tech_design/{YYYY-MM-DD}-{topic}/ards.md` / v3: `../../tech_design/{YYYY-MM-DD}-{topic}/decisions.md` | [ ] | Change #1 | AC-1 |
| 时序图 | SYS-1 | v4: `../../tech_design/{YYYY-MM-DD}-{topic}/apis.md` / v3: `../../tech_design/{YYYY-MM-DD}-{topic}/interactions.md` | [ ] | V-1 | S-1 |
| 时序图 | MOD-1 | v4: `../../tech_design/{YYYY-MM-DD}-{topic}/apis.md` / v3: `../../tech_design/{YYYY-MM-DD}-{topic}/interactions.md` | [ ] | V-1 | S-1 |
| PRD 需求 | FR-XXX | `../../prd/{YYYY-MM-DD}/{topic}.md` | [ ] | V-1 | AC-1 |
| 验证用例 | V-1 | 本文件 | [ ] | Change #1 | S-1 |
| 验证用例 | V-2 | 本文件 | [ ] | Change #2 | S-2 |
| 验证用例 | V-3 | 本文件 | [ ] | Change #2 | S-3 |

**对账规则**:
- 每一行都必须勾选 `[x]`;**只要还有未勾选行, 判据即不通过**
- 「覆盖」列填**被该行引用条目覆盖的稳定 ID 集合**(如 `AC-1, AC-2`), 该列不得为空
- 找不到引用 = 门禁清单不通过,**禁止**进入 TDD 阶段

---

## 验证用例 (Verification)

> 用 Given/When/Then 描述,这些用例在 TDD 阶段被自动化执行。
>
> **双向一一对应**: `**断言归属**`(写在 `### V-n` 段内)与 `**对应单元用例**`(写在 `### Change #{n}` 段内)是同一条归属关系的两个方向 —— 前者说「这条 V 断言归属哪个 Change」, 后者说「这个 Change 的复核素材来自哪条 V」。两条行都**行首粗体、无 bullet 前缀**, 都**不产生判据项**, 都**不进「验证」列**;「验证」列只放覆盖引用(`V-n`)与判据项(`criteria:<id>` / `script:<ref>`)。推荐一一对应写法: `Change #{n}` ⇄ `V-{n}`。
> **F5 规则**: 每个 `### V-n:` 块必须**自带一行** `**场景**: S-n`(指向本 Plan 覆盖的上游 PRD 场景);缺这一行的 V-n **不计入**上游场景覆盖,并被 `PLAN-COVERAGE-S` 判红(该判据要求每个 V-n 声明都拥有至少一条 `**场景**:` 行,违规消息逐字报出缺失的 V-n 与它的声明位置 `文件:行`)。

### V-1: {正常路径场景名}

**场景**: S-1

**断言归属**: Change #{n}[, Change #{n}…]

- **Given**: {前置条件}
- **When**: {动作}
- **Then**: {预期结果}
- **覆盖变更**: Change #{a} ~ Change #{b}[ 与 Change #{k}]

### V-2: {异常场景}

**场景**: S-2

**断言归属**: Change #{n}[, Change #{n}…]

- **Given**: {错误前置}
- **When**: {动作}
- **Then**: {错误处理 / 降级行为}
- **覆盖变更**: Change #{a} ~ Change #{b}[ 与 Change #{k}]

### V-3: {边界场景}

**场景**: S-3

**断言归属**: Change #{n}[, Change #{n}…]

- **Given**: {边界条件}
- **When**: {动作}
- **Then**: {边界结果}
- **覆盖变更**: Change #{a} ~ Change #{b}[ 与 Change #{k}]

---

## 业务约束 (Business Constraints)

> 每条约束带稳定 ID `B-n`(行级裁决的最小单元载体);`B-n` 在本文件内唯一。

**前置条件**:
- B-1 调用前必须满足的条件
- B-2 ...

**不变量**:
- B-3 执行过程中必须保持的条件

**后置条件**:
- B-4 成功后系统状态变化
- B-5 ...

**副作用**:
- B-6 触发的外部操作
- B-7 失败时是否回滚

---

## 开发约束 (Development Constraints)

| 约束 | 值 |
|------|-----|
| 并发 | {策略} |
| 事务边界 | {边界} |
| 幂等性 | {保证方式} |
| 重试 | {策略} |
| 超时 | {设置} |

---

## 完成检查 (Completion Gate)

### 实现层
- [ ] **代码实现** — 所有 Change 已完成
- [ ] **类型检查** — 类型检查通过
- [ ] **规范检查** — Lint 通过
- [ ] **无遗留** — 无未解决的 TODO/FIXME

### 验证层
- [ ] **测试通过** — 所有 V 用例通过(Red → Green → Refactor)
- [ ] **约束满足** — 业务约束 + 开发约束全部满足

### 引用层(对应"跨文件引用对账"表)
- [ ] **KD 引用对账** — 所有 KD-{n} 在 `../../tech_design/{YYYY-MM-DD}-{topic}/ards.md` (v4) 或 `../../tech_design/{YYYY-MM-DD}-{topic}/decisions.md` (v3) 中存在
- [ ] **MOD/SYS 引用对账** — 所有时序图在 `../../tech_design/{YYYY-MM-DD}-{topic}/apis.md` (v4) 或 `../../tech_design/{YYYY-MM-DD}-{topic}/interactions.md` (v3) 中存在
- [ ] **V 引用闭环** — 每个 V 用例有对应 Change,每个 Change 至少 1 个 V

### 流程层
- [ ] **PR 已创建** — 如适用

---

## 复审 (Review)

> 本段是**机器必填段**。四行(`评审人` / `评审日期` / `评审结论` / `评审方式`)是**评审签署**载体 —— `Draft` 阶段清空, 升 `Ready` 前由 agent 按 `schema/criteria.json` 的判据填写真值并翻转状态。
> `评审人` 取值: `agent:<id>` = 机器签署, 裸 handle = 人工签署。**agent 不得填 `human:` 前缀、不得代填人名**(INV-3)。
> `评审方式` 取值: `自动判据` / `人工介入` / `外部事实`;`评审人` 为 `agent:*` 时 `评审方式` 不得为 `人工介入`。
> Plan 的 `Implemented` 需外部事实依据(外部代码仓 PR merged), 且 PRD / Tech Design / Plan 三件套必须同时回写。
> **清单人工行签署载体(可选)**: 权威清单(`schema/{prd,tech_design,plan,test_case}-checklist.md`)中判定方为「人工」的行,须由人逐条签署;签署写在本段,每条一行 `> **已签清单人工行**: {清单路径}#{项 id}`(例 `schema/prd-checklist.md#GATE-PRD-03`)。**签署人必须是本段 `评审人` 的人工 handle**(`agent:` 开头不算人工;机器不得代签,AGENTS.md INV-3)。机器在 `task advance --to Done` 时按该任务的写集路径派生清单作用域,逐条指名未签署的人工行。
> **断言归属签署载体(可选)**: 归属该 Change 的单元用例断言(由 `**断言归属**` 声明的 `V-n` 指定)须由人逐条确认签署;签署写在本段,每条一行 `> **已签断言归属**: Change #3 <- V-1`(一行一对,多对以 `,` 分隔;规范分隔符 `<-`,亦接受 `→`)。**签署人必须是本段 `评审人` 的人工 handle**(`agent:` 开头不算人工;机器不得代签,AGENTS.md INV-3)。机器在 `task advance --to Done` 时按 `**断言归属**` 声明派生该 Change 应签的用例集合,逐条指名未签署的用例;制品内无 `**断言归属**` 声明时本项为空集,不阻塞。

> **评审人**: agent:{id} | {github-handle}
> **评审日期**: {YYYY-MM-DD}
> **评审结论**: {通过 / 有条件通过 / 需返工}
> **评审方式**: {自动判据 / 人工介入 / 外部事实}

---

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| {YYYY-MM-DD} | 初始 |

---

## 脚本类验证项 (Script Entries)

> 「验证」列除覆盖引用(`V-n`)与判据项(`criteria:<id>`)外,还可以引用**脚本项**。脚本项有两种形态,判据侧(`schema/criteria.json` 的 `PLAN-TASK-VERIFY-ENTRY`)与执行侧(`scripts/lib/tasks.py` 的解析器)同形校验。

- **本仓形态** `script:<id>`:引用本仓(A 行)自己的脚本;`<id>` 取 `[a-z][a-z0-9-]*`(小写字母开头,后续为小写字母 / 数字 / 连字符)。
- **跨仓形态** `script:<id>@<标识>`:引用 `AGENTS.md` §1.1「仓库清单」登记的某个仓;`<标识>` 取 §1.1「标识」列的值(A / B / …);`@` 之后不允许再出现别的字符。
- **命令来自声明文件,不写在制品正文里**:命令的唯一来源是 `schema/repo-scripts.json`,形状是「标识 → 脚本 id → 命令行」两层映射,模板默认是空对象 `{}`。制品只写形态、不写命令行 —— 命令必须来自仓库声明,不能被制品作者随手改写。
- **执行目录**:运行时的 cwd = 该 `<标识>` 在 `AGENTS.md` §1.1「本地路径」列登记的路径。
- **未声明即红**:形态引用的脚本在 `schema/repo-scripts.json` 里没有声明时,机器腿报错并指名(形态、脚本 id、已知声明清单);既不静默跳过,也不回落成 A 仓自己的单测。
- **脚本 id 另需满足仓内白名单**(`scripts/lib/tasks.py` 的 `SCRIPT_WHITELIST`)。
- **非法形态一律拒绝**:`script:Bad_ID`(id 含非法大写字符)、`script:x@y z`(`@` 后有多余字符)、`script:`(id 为空)、`script:x@`(标识为空)。
- **同列混写**:一格里可以有多个条目,分隔符用 `/`、`,`、`、` 或空白;每一条都要各自合法。
