# PRD: 分层制品交付自检清单

> **状态**: Ready
> **状态主体**: agent:lead
> **状态时间**: 2026-11-27T09:11:55+08:00
> **状态依据**: criteria:PRD-SECTIONS,PRD-STATE-VALUE,PRD-READY-01,PRD-CHECKBOX,PRD-AC-UNIQUE,PRD-SCENARIO-LINES,PRD-S-UNIQUE,PRD-COVER-LINES,PRD-COVER-RESOLVE,PRD-READY-02,PRD-GIVEN-WHEN-THEN,PRD-REVIEW-BLOCK,PRD-REVIEWER,PRD-REVIEW-DATE,PRD-REVIEW-CONCLUSION,PRD-REVIEW-METHOD,PRD-NO-PLACEHOLDER
> **负责人**: SSD-Template 维护组
> **创建日期**: 2026-11-22
> **最后更新**: 2026-11-22

## 为什么 (Why)

规格仓里每层产物(PRD / Tech Design / Plan)的必填项分散在 `schema/**` 模板与 `scripts/**` 校验脚本两处,两处一旦漂移就没有单一真源。产出者(人或 agent)写完一层产物后,只能靠人工逐段比对才知道漏了哪一项;漏项要等门禁报错才暴露,返工成本高。

## 目标 (Goal)

- [ ] AC-1 每层产物有一份可直接勾选的自检清单,清单项与该层 `schema/**` 的机器必填项一一对应
- [ ] AC-2 清单任一项缺失时,自检结论明确指出缺哪一项,而不是给出「全部通过」
- [ ] AC-3 清单全部勾选通过时,该层校验脚本的退出码为 0
- [ ] AC-4 增删 `schema/**` 的必填项时,清单可在同一次提交内同步更新

## 场景 (Scenarios)

### 场景: S-1 产出 PRD 后逐项自检

**覆盖**: AC-1, AC-2

**Given** 一份状态为 Draft 的 PRD 已写入 `prd/2026-11-22/layer-checklist.md`
**When** 产出者按 PRD 层自检清单逐条核对必填段
**Then** 清单列出的每一项在该 PRD 中都能定位到对应段落
**But** 若 PRD 缺少 `## 不在范围内 (Out of Scope)` 段,自检必须报出「缺失:不在范围内」,不得给出「全部通过」

### 场景: S-2 自检结论与门禁结论一致

**覆盖**: AC-3

**Given** 某层产物的自检清单全部勾选通过
**When** 在仓根运行该层的校验脚本
**Then** 脚本退出码为 0

### 场景: S-3 模板必填项变更

**覆盖**: AC-4

**Given** `schema/plan.md` 新增了一个机器必填段
**When** Plan 层自检清单在同一次提交中更新
**Then** 清单项数与 `scripts/check-md-schema.py` 实际校验的段数一致

## 不在范围内 (Out of Scope)

- 不新增或修改任何校验脚本 —— 自检清单是文档,机器判定仍由既有脚本承担
- 不改变任何层的状态枚举与状态机
- 不做勾选界面的 UI 化

## 链接 (Links)

| 类型 | 标识 | 说明 |
|------|------|------|
| 来源 Raw | `prd/2026-11-22/` | 原始需求输入(只读) |
| 关联 Tech Design | `tech_design/2026-11-22-layer-checklist/` | 后续技术设计(目录式, 入口 README.md) |
| 关联 Plan | `plan/2026-11-22-layer-checklist/layer-checklist.md` | 后续实施计划 |

## 复审 (Review)

> **评审人**: agent:lead
> **评审日期**: 2026-11-27
> **评审结论**: 通过
> **评审方式**: 自动判据

**复审日期**: 2026-11-22

| 问题 | 答案 |
|------|------|
| 仍然重要? | Yes |
| 应当保留? | Yes |
| 可以删除? | No |

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-22 | 初始草稿 |
