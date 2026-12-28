# Plan: per-Change 判据集的第二份制品承载

> **状态**: Ready
> **状态主体**: agent:lane-c-cli
> **状态时间**: 2026-11-28T21:46:34+08:00
> **状态依据**: criteria:PLAN-SECTIONS,PLAN-STATE-VALUE,PLAN-CHANGE-ENTRIES,PLAN-V-ENTRIES,PLAN-V-UNIQUE,PLAN-V-SCENE-LINES,PLAN-IDREF-COLUMNS,PLAN-IDREF-CHECKED,PLAN-IDREF-UNCHECKED,PLAN-IDREF-EMPTY-COVER,PLAN-COVERAGE-S,PLAN-B-CONSTRAINTS,PLAN-B-UNIQUE,PLAN-REVIEW-BLOCK,PLAN-REVIEW-CONCLUSION,PLAN-REVIEW-METHOD,PLAN-GATE-LAYERS,PLAN-NO-PLACEHOLDER,PLAN-TASK-COLUMNS,PLAN-TASK-STATE,PLAN-TASK-VERIFY-ENTRY
> **来源 Tech Design**: [../../tech_design/2026-11-28-per-change-scope/](../../tech_design/2026-11-28-per-change-scope/README.md)
> **来源 PRD**: [../../prd/2026-11-28/per-change-scope.md](../../prd/2026-11-28/per-change-scope.md)
> **参考 Test Cases**: `test_cases/2026-11-28/per-change-scope.md`
> **创建日期**: 2026-11-28
> **最后更新**: 2026-11-28

本 Plan 描述「第二份 Plan 制品自带 per-Change 判据集」这一特性的实施变更。核心动作只有一处: 在 `schema/change-criteria.json` 内为第二份 Plan 制品登记它自己的 per-Change 判据条目; 其余变更是承载这份判据集的第二份制品链本身 (PRD / Tech Design / Plan / Test Case)。

---

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 |
|---|---------|------|----------|------|----------|------|
| 1 | `schema/change-criteria.json` | 修改 | KD-1 | V-1 / criteria:CHANGE-PLAN-013 |  |  |
| 2 | `prd/2026-11-28/per-change-scope.md` | 新增 | KD-1 | V-2 / criteria:CHANGE-PLAN-014 |  |  |
| 3 | `tech_design/2026-11-28-per-change-scope/README.md` | 新增 | KD-2 | V-3 / criteria:CHANGE-PLAN-015 |  |  |
| 4 | `plan/2026-11-28-per-change-scope/per-change-scope.md` | 新增 | KD-2 | V-4 / criteria:CHANGE-PLAN-016 |  |  |
| 5 | `test_cases/2026-11-28/per-change-scope.md` | 新增 | KD-2 | V-5 / criteria:CHANGE-PLAN-017 |  |  |

---

## 变更清单 (Changes)

> 本仓 0 关联代码仓: Change 直接列在本段, 用 h3 标题 `### Change #N:` 加文件路径; 不做分仓分组, 路径不带仓库标识前缀。

### Change #1: `schema/change-criteria.json`

**遵循决策**: KD-1 — per-Change 判据条目以 artifact 字段绑定唯一一份 Plan 制品

**对应单元用例**: V-1

**变更描述**:
- **新增**: 第二份 Plan 制品 `plan/2026-11-28-per-change-scope/per-change-scope.md` 归属的 5 条 per-Change 判据条目 (CHANGE-PLAN-013 至 CHANGE-PLAN-017), 每条顶层带 `artifact` (归属的 Plan 制品仓内相对路径) 与 `target_file` (该条判据约束的文件)。
- **修改**: 无 —— 既有 CHANGE-PLAN-001 至 CHANGE-PLAN-012 逐字不动。
- **删除**: 无。

**策略约束**:
- id 不复用既有序号, 从 CHANGE-PLAN-013 顺延 (KD-2); 同一判据文件内 id 唯一由加载模块既有校验承担。
- `artifact` 逐字等于第二份 Plan 制品的仓内相对路径; `target_file` 必须是仓内真实存在的文件, 缺失时加载模块报错并指名。
- **不做**: 不改判据引擎 `scripts/lib/criteria.py`, 不改层判据集 `schema/criteria.json`, 不新增 kind (PRD「不在范围内 (Out of Scope)」第 1 条)。

**验证**: V-1 / criteria:CHANGE-PLAN-013

---

### Change #2: `prd/2026-11-28/per-change-scope.md`

**遵循决策**: KD-1 — per-Change 判据条目以 artifact 字段绑定唯一一份 Plan 制品

**对应单元用例**: V-2

**变更描述**:
- **新增**: 第二份主题 `per-change-scope` 的 PRD 制品, 给出 AC-1 (两份制品 id 集合互斥)、AC-2 (跨制品解析未命中)、AC-3 (每个 Change 自带可求值判据) 三个验收标准与 S-1 / S-2 两个场景。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 目录形状按 `scripts/check-naming.py`: `prd/2026-11-28/<topic>.md`, topic 小写连字符。
- 状态块只写 `> **状态**: Draft`, 其余三行与复审签署行留给 `scripts/ssdctl.py advance` 代写; 签署人只能是 `agent:` 署名。
- **不做**: 不写花括号占位符 (四层判据的 `no_placeholder` 一律拒绝花括号形态的占位符)。

**验证**: V-2 / criteria:CHANGE-PLAN-014

---

### Change #3: `tech_design/2026-11-28-per-change-scope/README.md`

**遵循决策**: KD-2 — 第二份制品的判据 id 从 CHANGE-PLAN-013 顺延, 与既有 12 条零重名

**对应单元用例**: V-3

**变更描述**:
- **新增**: 第二份主题的 Tech Design 制品 (目录式, v4 四子文件: README / ards / apis / data-model), 承载归属字段方案、决策 KD-1 ~ KD-3、接口契约与数据模型。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 目录形状 `tech_design/2026-11-28-per-change-scope/`, 入口 README.md; 四个子文件各自都要有 `## 门禁清单` 与 `## 变更记录`。
- `## 实现基线` 写单行声明「不适用: 本项目无关联代码仓」; `## 场景映射` 的行数不少于 PRD 的场景数。
- **不做**: 不用 mermaid (mermaid 语法含花括号, 与 `no_placeholder` 冲突)。

**验证**: V-3 / criteria:CHANGE-PLAN-015

---

### Change #4: `plan/2026-11-28-per-change-scope/per-change-scope.md`

**遵循决策**: KD-2 — 第二份制品的判据 id 从 CHANGE-PLAN-013 顺延, 与既有 12 条零重名

**对应单元用例**: V-4

**变更描述**:
- **新增**: 第二份主题的 Plan 制品 (本文件), 变更索引表 5 行与 CHANGE-PLAN-013 至 CHANGE-PLAN-017 一一对应, 验证用例 V-1 ~ V-5 与 Change #1 ~ #5 一一对应。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 目录形状 `plan/2026-11-28-per-change-scope/per-change-scope.md`, 文件名 stem 必须等于目录 topic。
- 变更索引表用 6 列旧表形态; 「验证」列条目形态限 `V-n` / `criteria:<id>` / `script:<ref>`。
- **不做**: 不改第一份 Plan 制品 `plan/2026-11-22-layer-checklist/layer-checklist.md` (并行 lane 在改)。

**验证**: V-4 / criteria:CHANGE-PLAN-016

---

### Change #5: `test_cases/2026-11-28/per-change-scope.md`

**遵循决策**: KD-3 — 隔离性由单测证明, 不由人工比对

**对应单元用例**: V-5

**变更描述**:
- **新增**: 第二份主题的 Test Case 制品 (含伴生要点文件 `test_cases/2026-11-28/per-change-scope-key-points.md`), 覆盖两份制品 id 集合互斥、跨制品解析未命中、第一份 id 集合逐字不变三个断言点。
- **修改**: 无。
- **删除**: 无。

**策略约束**:
- 目录形状 `test_cases/2026-11-28/<topic>.md`; 状态为 Ready 时同目录必须有 `<topic>-key-points.md`, 且要点文件含 `## 业务背景` 与 `## 核心测试点`。
- 每个用例回指上游场景 (`**关联**: S-n`); 用例总数与元信息表一致。
- **不做**: 不改既有 `test_cases/2026-11-22/layer-checklist.md` (并行 lane 在改)。

**验证**: V-5 / criteria:CHANGE-PLAN-017

---

## 跨文件引用对账 (Cross-Reference Reconciliation)

> 验证本 Plan 引用的所有外部标识符都存在且指向正确 —— 漏一个会导致实现走偏。
> 路径深度: Plan 位于 `plan/<YYYY-MM-DD>-<topic>/<topic>.md`, 到 `tech_design/` 与 `prd/` 都是两级相对路径 (`../../`)。

| 引用类型 | 标识 | 来源 | 已对账 | 备注 | 覆盖 |
|----------|------|------|--------|------|------|
| 关键决策 | KD-1 | `../../tech_design/2026-11-28-per-change-scope/ards.md` | [x] | per-Change 判据条目以 artifact 字段绑定唯一一份 Plan 制品 | V-1, V-2 |
| 关键决策 | KD-2 | `../../tech_design/2026-11-28-per-change-scope/ards.md` | [x] | 第二份制品的判据 id 从 CHANGE-PLAN-013 顺延, 与既有 12 条零重名 | V-3, V-4 |
| 关键决策 | KD-3 | `../../tech_design/2026-11-28-per-change-scope/ards.md` | [x] | 隔离性由单测证明, 不由人工比对 | V-5 |
| 接口契约 | 接口 1 | `../../tech_design/2026-11-28-per-change-scope/apis.md` | [x] | 按制品取 per-Change 判据 id 集合 | V-1 |
| 接口契约 | 接口 2 | `../../tech_design/2026-11-28-per-change-scope/apis.md` | [x] | 按制品与 id 取单条 per-Change 判据 | V-1, V-5 |
| 接口契约 | 接口 3 | `../../tech_design/2026-11-28-per-change-scope/apis.md` | [x] | 单条 per-Change 判据求值 | V-5 |
| 验收标准 | AC-1 | `../../prd/2026-11-28/per-change-scope.md` | [x] | 两份制品的 per-Change id 集合互斥且各自非空 | V-1, V-5 |
| 验收标准 | AC-2 | `../../prd/2026-11-28/per-change-scope.md` | [x] | 跨制品解析一律未命中 | V-1, V-5 |
| 验收标准 | AC-3 | `../../prd/2026-11-28/per-change-scope.md` | [x] | 每个 Change 自带一条可求值的 per-Change 判据 | V-1, V-2, V-3, V-4, V-5 |
| 场景 | S-1 | `../../prd/2026-11-28/per-change-scope.md` | [x] | 第二份 Plan 制品与第一份并存 | V-1, V-2, V-3 |
| 场景 | S-2 | `../../prd/2026-11-28/per-change-scope.md` | [x] | 第二份制品的每个 Change 自带判据 | V-4, V-5 |

**对账规则**:
- 每一行都已勾选 `[x]`; 只要还有未勾选行, 判据即不通过。
- 「覆盖」列填被该行引用条目覆盖的稳定 ID 集合, 该列不得为空。

---

## 验证用例 (Verification)

> 用 Given / When / Then 描述; 这些用例在实施工作项的 TDD 阶段被逐条执行与核对。

### V-1: 第二份制品的 per-Change 判据条目已登记且归属正确

**场景**: S-1

**断言归属**: Change #1

- **Given**: `schema/change-criteria.json` 内已存在第一份 Plan 制品的 12 条条目
- **When**: 取出 `artifact` 逐字等于 `plan/2026-11-28-per-change-scope/per-change-scope.md` 的全部条目
- **Then**: 该集合非空; 每条条目的 `artifact` 逐字相等; 每条条目的 `target_file` 在仓内真实存在; 集合内 id 与第一份制品的 12 条零重名
- **覆盖变更**: Change #1 (`schema/change-criteria.json` 修改)

### V-2: 第二份主题的 PRD 制品存在且验收标准可判

**场景**: S-1

**断言归属**: Change #2

- **Given**: 第二份主题 `per-change-scope` 的 PRD 已建立
- **When**: 取 PRD 的验收标准与场景声明, 与 prd 层判据集的必填形态逐条比对
- **Then**: AC-1 至 AC-3 各出现一次; S-1 与 S-2 各被至少一个 AC 覆盖; 每个 AC 至少被一个场景覆盖; 状态块首行取四态之一
- **覆盖变更**: Change #2 (`prd/2026-11-28/per-change-scope.md` 新增)

### V-3: 第二份主题的 Tech Design 四子文件齐全且场景映射完整

**场景**: S-1

**断言归属**: Change #3

- **Given**: `tech_design/2026-11-28-per-change-scope/` 已建立
- **When**: 逐个子文件核对必填段与 TD 层判据集的必填形态
- **Then**: README / ards / apis / data-model 四个子文件齐全, 每个都有门禁清单段与变更记录段; README 的场景映射行数不少于 PRD 的场景数; 关键决策以 `## KD-n:` 声明且被 `**引用决策**` 回指
- **覆盖变更**: Change #3 (`tech_design/2026-11-28-per-change-scope/README.md` 新增)

### V-4: 第二份主题的 Plan 制品可被机器解析

**场景**: S-2

**断言归属**: Change #4

- **Given**: 第二份主题的 Plan 已建立
- **When**: 走任务表解析路径, 解析变更索引表与验证用例段
- **Then**: 变更索引表 5 行的「验证」列条目形态合法, 其中的判据 id 落在「层判据 id ∪ 本 Plan 的 per-Change id」内; 每个 Change 恰有一条 `**对应单元用例**` 行, 每个 V 恰有一条 `**断言归属**` 行, 且两者一一对齐
- **覆盖变更**: Change #4 (`plan/2026-11-28-per-change-scope/per-change-scope.md` 新增)

### V-5: 两份制品的 per-Change id 空间互斥且第一份零改动

**场景**: S-2

**断言归属**: Change #5

- **Given**: 仓内同时存在两份 Plan 制品的 per-Change 判据条目
- **When**: 按各自的仓内相对路径取 id 集合, 求两两差集; 再按第一份制品的路径解析第二份的某个 id
- **Then**: 两个差集都为空; 两个集合都非空; 按第一份制品解析第二份的 id 得到未命中; 第一份制品的 id 集合与本轮开始前逐字相同
- **覆盖变更**: Change #5 (`test_cases/2026-11-28/per-change-scope.md` 新增)

---

## 业务约束 (Business Constraints)

- B-1 per-Change 判据条目只允许出现在 `schema/change-criteria.json`; 层判据集 `schema/criteria.json` 不承载 per-Change 语义。
- B-2 一条 per-Change 判据只归属一份 Plan 制品; 同一 id 不得出现在两份制品的 id 空间里。
- B-3 既有 CHANGE-PLAN-001 至 CHANGE-PLAN-012 的内容逐字不变, 任何「顺手整理」都算破坏契约。
- B-4 四态状态枚举与状态机不变; 状态块与复审段只由 `scripts/ssdctl.py advance` 写入。
- B-5 新制品正文不得出现花括号, 判据引擎的 `no_placeholder` 一律拒绝。

## 开发约束 (Development Constraints)

- 不改判据引擎 `scripts/lib/criteria.py`、层判据集 `schema/criteria.json` 与任务派发模块 `scripts/lib/tasks.py` / `scripts/lib/commands.py` / `scripts/lib/brief.py`。
- 不改第一份制品链的任何文件, 不改 `WORKFLOW.md` 与根 `README.md` 的机器写块。
- 单测必须能证伪: 隔离性断言要同时覆盖「互斥」「跨制品未命中」「第一份零改动」三条, 缺一条不算证明。

## 完成检查 (Completion Gate)

### 实现层

- [ ] `schema/change-criteria.json` 内新增 5 条条目, id 从 CHANGE-PLAN-013 顺延, `artifact` 逐字指向第二份 Plan 制品
- [ ] 第二份制品链四层文件齐备 (PRD / Tech Design 四子文件 / Plan / Test Case 加伴生要点)

### 验证层

- [ ] 五个验证用例 (V-1 到 V-5) 逐条可执行, 且每条恰归属一个 Change
- [ ] 每条 per-Change 判据在自己的 `target_file` 上求值, 失败消息指名被约束文件

### 引用层

- [ ] 跨文件引用对账表 11 行全部勾选, 「覆盖」列均非空
- [ ] PRD 的 AC-1 ~ AC-3 与 S-1 / S-2 都被至少一个 V 覆盖

### 流程层

- [ ] `scripts/ssdctl.py criteria` 对两份 Plan 制品与第二份 PRD / Tech Design / Test Case 均退出 0
- [ ] `scripts/ssdctl.py gate` 退出 0; 若因并行 lane 在途而红, 指出判据 id 与文件行号并报告
- [ ] 机器写块 (`scripts/sync-stats.py` / `scripts/sync-test-index.py`) 由脚本重写, 不手改

## 复审 (Review)

> **评审人**: agent:lane-c-cli
> **评审日期**: 2026-11-28
> **评审结论**: 通过
> **评审方式**: 自动判据

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始草稿: 第二份 Plan 制品自带 per-Change 判据集 (5 个 Change, V-1 ~ V-5 一一对应) |
