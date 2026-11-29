# PRD: per-Change 判据集的第二份制品承载

> **状态**: Ready
> **状态主体**: agent:lane-c-cli
> **状态时间**: 2026-11-28T21:46:29+08:00
> **状态依据**: criteria:PRD-SECTIONS,PRD-STATE-VALUE,PRD-READY-01,PRD-CHECKBOX,PRD-AC-UNIQUE,PRD-SCENARIO-LINES,PRD-S-UNIQUE,PRD-COVER-LINES,PRD-COVER-RESOLVE,PRD-READY-02,PRD-GIVEN-WHEN-THEN,PRD-REVIEW-BLOCK,PRD-REVIEWER,PRD-REVIEW-DATE,PRD-REVIEW-CONCLUSION,PRD-REVIEW-METHOD,PRD-NO-PLACEHOLDER
> **负责人**: SSD-Template 维护组
> **创建日期**: 2026-11-28
> **最后更新**: 2026-11-28

## 为什么 (Why)

仓内的 per-Change 判据 id 空间 (`schema/change-criteria.json`) 目前只登记了一份 Plan 制品的条目, 所以契约 D17 把「第二份 Plan 制品需自带一份 per-Change 判据集」记成一条已知代价 —— 可扩展性只是推测, 没有实测。仓内若真的出现第二份 Plan 制品, 两份制品的 per-Change id 会不会互相串味(第一份的 Change 误命中第二份的判据), 没有机器证据; 而 per-Change 判据是任务级机器腿的判据来源, 串味会让「Done 三合取」的机器腿判错。

## 目标 (Goal)

- [ ] AC-1 仓内存在第二份 Plan 制品时, 两份制品的 per-Change 判据 id 集合互斥, 且各自非空
- [ ] AC-2 按 Plan 制品路径解析 per-Change 判据时, 另一份制品的判据 id 一律解析为未命中
- [ ] AC-3 第二份 Plan 制品的每个 Change 都自带一条归属自己的 per-Change 判据, 且该判据可被机器求值

## 场景 (Scenarios)

### 场景: S-1 第二份 Plan 制品与第一份并存

**覆盖**: AC-1, AC-2

**Given** 仓内同时存在 `plan/2026-11-22-layer-checklist/layer-checklist.md` 与 `plan/2026-11-28-per-change-scope/per-change-scope.md` 两份 Plan 制品
**When** 按 Plan 制品的仓内相对路径分别取它们的 per-Change 判据 id 集合
**Then** 两个集合互不相交, 且第一份制品的 id 集合与新增第二份之前逐字相同
**But** 若解析实现忽略制品归属, 第二份的判据 id 会出现在第一份的集合里, 此时判定必须报出串味而不是给出通过

### 场景: S-2 第二份制品的每个 Change 自带判据

**覆盖**: AC-3

**Given** 第二份 Plan 制品的变更索引表里有 5 个 Change
**When** 对该制品的每条 per-Change 判据求值
**Then** 每条判据都在它自己声明的被约束文件上求值, 并给出通过或失败结论
**But** 若判据的被约束文件缺失, 失败消息必须指名该文件, 而不是给出含糊的「未匹配」

## 不在范围内 (Out of Scope)

- 不修改判据引擎 `scripts/lib/criteria.py` 与层判据集 `schema/criteria.json`
- 不修改 `scripts/lib/tasks.py` / `scripts/lib/commands.py` / `scripts/lib/brief.py`
- 不改状态枚举与状态机, 不新增状态值
- 不做任务派发器的 worker 回收与续跑, 不做看板同步器

## 链接 (Links)

| 类型 | 标识 | 说明 |
|------|------|------|
| 关联 Tech Design | `tech_design/2026-11-28-per-change-scope/` | 后续技术设计(目录式, 入口 README.md) |
| 关联 Plan | `plan/2026-11-28-per-change-scope/per-change-scope.md` | 后续实施计划 |

## 复审 (Review)

> **评审人**: agent:lane-c-cli
> **评审日期**: 2026-11-28
> **评审结论**: 通过
> **评审方式**: 自动判据

**复审日期**: 2026-11-28

| 问题 | 答案 |
|------|------|
| 仍然重要? | Yes |
| 应当保留? | Yes |
| 可以删除? | No |

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始草稿 |
