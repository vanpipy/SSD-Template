# Tech Design: per-Change 判据集的第二份制品承载 (per-change-scope)

> **状态**: Ready
> **状态主体**: agent:lane-c-cli
> **状态时间**: 2026-11-28T21:46:29+08:00
> **状态依据**: criteria:TD-SECTIONS,TD-STATE-VALUE,TD-SUBFILE-GATE,TD-SUBFILE-CHANGELOG,TD-KD-DECLARED,TD-SCENE-REF,TD-KD-REF,TD-NO-PLACEHOLDER
> **来源 PRD**: [../../prd/2026-11-28/per-change-scope.md](../../prd/2026-11-28/per-change-scope.md)
> **创建日期**: 2026-11-28
> **最后更新**: 2026-11-28

## 摘要 (Summary)

本 TD 设计「第二份 Plan 制品自带 per-Change 判据集」的承载方式: per-Change 判据条目在 `schema/change-criteria.json` 内以 `artifact` 字段绑定到**唯一一份** Plan 制品, 加载模块按制品路径过滤, 于是两份 Plan 制品并存时, 两份的 per-Change id 集合天然互斥。第一份制品的 12 条条目逐字不变, 第二份制品的条目从 `CHANGE-PLAN-013` 起顺延。隔离性由单测证明, 不靠人工比对。

## 实现基线 (Implementation Baseline)

> 不适用: 本项目无关联代码仓

## Context (现状边界)

### 业务诉求

上游 PRD `prd/2026-11-28/per-change-scope.md` 要求: 两份 Plan 制品并存时 per-Change 判据 id 集合互斥 (AC-1); 按制品路径解析时另一份制品的 id 一律未命中 (AC-2); 第二份制品的每个 Change 自带一条可求值的 per-Change 判据 (AC-3)。

### 现状边界 (2026-11-28)

| 仓库 | 标识 | 已实现 | 未实现 | 相关端点 |
|------|------|--------|--------|----------|
| 本仓 (spec 仓) | A | `schema/change-criteria.json` 已登记第一份 Plan 制品的 12 条 per-Change 判据; `scripts/lib/change_criteria.py` 提供按 `artifact` 过滤的加载面与求值面 | 第二份 Plan 制品尚无条目; 两份制品的隔离性未被机器证明 | 无 HTTP 端点; 仓内 CLI: `scripts/ssdctl.py criteria` / `gate` / `advance` / `task` |

### 硬约束

| 约束 | 来源 | 对本设计的影响 |
|------|------|----------------|
| 不改判据引擎与层判据集 | PRD `## 不在范围内 (Out of Scope)` | per-Change 判据只能落在 `schema/change-criteria.json`; 层判据集不承载 per-Change 语义 |
| 不改任务派发模块 | PRD `## 不在范围内 (Out of Scope)` | 隔离性由 `artifact` 归属字段与加载模块的过滤语义承担, 不改 `tasks.py` / `commands.py` / `brief.py` |
| 不改状态枚举与状态机 | PRD `## 不在范围内 (Out of Scope)` | 四态 Draft / Ready / Implemented / Deprecated 不变; 推进仍只走 `scripts/ssdctl.py advance` |
| 本仓 0 关联代码仓 | `AGENTS.md` §1.1 / §1.6 | 实现基线写单行声明 |

### 软约束

| 约束 | 来源 | 影响 |
|------|------|------|
| per-Change 判据 id 沿用 `CHANGE-<层码>-<三位序号>` | 第一份制品的既有写法 | 第二份制品从 `CHANGE-PLAN-013` 起顺延; 序号不复用, 删除留空号 |
| 判据条目顶层带 `artifact` 与 `target_file` | 第一份制品的既有写法 | `artifact` 是仓内相对路径且逐字相等; `target_file` 必须在仓内真实存在 |

## 子文件导航

| 子文件 | 内容 | 关键编号 |
|--------|------|----------|
| `ards.md` | 方案空间、KD 决策、风险与回滚 | KD-1 ~ KD-3 |
| `apis.md` | 加载面与求值面契约、隔离判定顺序 | 接口 1 ~ 接口 3 |
| `data-model.md` | 判据条目、制品归属与 id 空间的数据模型 | 实体 CRITERION / ARTIFACT / IDSPACE |

## 场景映射 (Scenario Mapping)

| PRD 场景 S-n | 步骤 | 动作 | 组件 | 数据模型 | 时序图 |
|--------------|------|------|------|----------|--------|
| S-1 两份 Plan 制品并存 | 1 | 加载 `schema/change-criteria.json` 的全部条目 | per-Change 判据注册表 | CRITERION / ARTIFACT | MOD-1 |
| S-1 | 2 | 按 `artifact` 过滤出第一份制品的条目 | 加载面 | ARTIFACT / IDSPACE | MOD-1 |
| S-1 | 3 | 按 `artifact` 过滤出第二份制品的条目, 与第一份逐条比对 | 加载面 | IDSPACE | MOD-1 |
| S-2 第二份制品的 Change 自带判据 | 4 | 对第二份的每条 per-Change 判据按其 `target_file` 求值 | 求值面 | CRITERION | MOD-2 |

### 完整性核对

- [x] PRD 的全部场景 (S-1 / S-2) 已映射到本 TD 的步骤
- [x] 每个步骤都能回溯到数据模型实体
- [x] 步骤编号连续且唯一, 无重复、无跳号

## 质量保证 (Quality)

### 指标 (Metrics)

| 指标 | 目标值 | 采集方式 | 冷启动 / 首笔保护 |
|------|--------|----------|------------------|
| per-Change id 空间互斥率 | 100% | 两份制品的 id 集合两两差集为空 | 首笔: 只有一份制品时该指标记「不适用」, 不计入目标值 |
| 第一份制品条目零改动 | 100% | 加载第一份制品的 id 集合与本轮开始前逐字相等 | 首笔: 本轮前已有 12 条, 以该集合为基线 |
| per-Change 判据可求值率 | 100% | 每条判据在自身 `target_file` 上给出通过或失败结论 | 首笔: `target_file` 不存在时记「失败」并指名文件 |

### 降级策略 (Fallback Strategy)

- 第二份制品的判据尚未登记时: 第二份 Plan 的「验证」列只写 `V-n`, 不写 `criteria:` 引用, 避免引用尚不存在的判据 id。
- `target_file` 不存在时: 加载模块抛 `CriteriaError` 并指名该文件与判据 id, 不静默跳过。
- 两份制品的 id 集合出现交集时: 视为归属字段写错的缺陷, 以「同一 id 只能属于一份制品」为准修正注册表。

### 错误处理 (Error Handling)

- 跨制品解析命中另一份制品的 id: 视为过滤语义失效的缺陷, 退回加载模块修正, 不用人工说明绕过。
- 判据文件语法错误或条目非法: 加载模块抛 `CriteriaError` 并给出定位信息, 不返回半份注册表。

**关联场景**: S-1
**引用决策**: KD-1

## 关联验证用例 (V-n)

### V-1: 两份制品的 per-Change id 集合互斥

**覆盖**: S-1

| 项 | 内容 |
|----|------|
| 前置 | `schema/change-criteria.json` 内已登记两份 Plan 制品的条目 |
| 步骤 | 按两份制品的仓内相对路径分别取 id 集合, 求差集 |
| 预期 | 两个差集都为空, 且两个集合都非空 |

### V-2: 第二份制品的判据可求值

**覆盖**: S-2

| 项 | 内容 |
|----|------|
| 前置 | 第二份 Plan 制品的每个 Change 都有对应的 per-Change 判据 |
| 步骤 | 对每条判据按其 `target_file` 求值 |
| 预期 | 每条都给出通过或失败结论; 失败消息指名被约束文件 |

## 门禁清单 (Completion Gate)

- [ ] `schema/change-criteria.json` 内第二份制品的条目 id 从 `CHANGE-PLAN-013` 起顺延, 与第一份的 12 条零重名
- [ ] 每条新条目的 `artifact` 逐字等于第二份 Plan 制品的仓内相对路径
- [ ] 每条新条目的 `target_file` 在仓内真实存在
- [ ] 单测证明两份制品的 id 集合互斥, 且跨制品解析返回未命中

## 复审 (Review)

> **评审人**: agent:lane-c-cli
> **评审日期**: 2026-11-28
> **评审结论**: 通过
> **评审方式**: 自动判据

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始草稿 |
