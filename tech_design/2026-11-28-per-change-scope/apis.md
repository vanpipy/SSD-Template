# Tech Design 接口契约: per-change-scope

> **状态**: Draft
> **来源 PRD**: [../../prd/2026-11-28/per-change-scope.md](../../prd/2026-11-28/per-change-scope.md)
> **创建日期**: 2026-11-28
> **最后更新**: 2026-11-28

## 接口清单 (Interfaces)

### 接口 1: 按制品取 per-Change 判据 id 集合

| 项 | 内容 |
|----|------|
| 形态 | `change_criterion_ids(root, artifact_rel) -> frozenset[str]` |
| 入参 | `root`: 仓根路径; `artifact_rel`: Plan 制品的仓内相对路径 (正斜杠) |
| 出参 | 该制品归属的 per-Change 判据 id 集合; 归属不匹配时为空集合, 不抛异常 |
| 失败语义 | 判据文件缺失 ⇒ 空集合; 判据文件存在但非法 ⇒ `CriteriaError` |

### 接口 2: 按制品与 id 取单条 per-Change 判据

| 项 | 内容 |
|----|------|
| 形态 | `resolve_change_criterion(root, artifact_rel, criterion_id) -> ChangeCriterion | None` |
| 入参 | 同接口 1, 另加判据 id |
| 出参 | 归属该制品且 id 相符的条目; 归属不符或 id 不存在 ⇒ `None` |
| 失败语义 | 判据文件缺失 ⇒ `None`; 判据文件非法 ⇒ `CriteriaError` |

### 接口 3: 单条 per-Change 判据求值

| 项 | 内容 |
|----|------|
| 形态 | `evaluate_change_criterion(root, item) -> CriteriaResult` |
| 入参 | `root`: 仓根; `item`: 接口 2 得到的条目 |
| 出参 | 对该条目的 `target_file` 求值的结果; 通过与失败都带机器消息原文 |
| 失败语义 | `target_file` 缺失 ⇒ `CriteriaError`, 消息指名被约束文件 |

## 隔离判定顺序 (Isolation Order)

1. 载入全部条目 (含顶层 `artifact` 与 `target_file`)。
2. 校验每条条目的 `target_file` 在仓内真实存在, 缺失即报错并指名 —— 这一步先于过滤, 保证「条目指向不存在的文件」不被静默吞掉。
3. 按 `artifact` 精确相等过滤出目标制品的条目。
4. 过滤后的 id 集合即该制品的 per-Change id 空间; 另一份制品的 id 不在其中。

## 取值与形态约束 (Value Constraints)

| 取值 | 约束 |
|------|------|
| `artifact` | 仓内相对路径, 正斜杠分隔, 逐字等于 Plan 制品路径 |
| `target_file` | 仓内相对路径, 必须真实存在 |
| `id` | 形如 `CHANGE-<层码>-<三位序号>`, 同一判据文件内唯一 |
| `layer` | 取既有层码, 不新增 |
| `kind` | 取既有封闭词表; per-Change 判据固定用 `line_present` |
| `blocking` | 布尔值; per-Change 判据取 `true` |

## 错误处理 (Error Handling)

- 归属字段缺失或为空字符串 ⇒ `CriteriaError`, 消息指名判据 id。
- 归属字段存在但指向的制品路径拼写不一致 ⇒ 表现为「该制品的 id 集合为空」, 由单测的互斥断言兜住。

## 门禁清单 (Completion Gate)

- [ ] 三个接口的形态与既有 `scripts/lib/change_criteria.py` 一致, 不新增公开函数
- [ ] 隔离判定的四步顺序被单测覆盖
- [ ] 每条取值约束都有对应的失败语义

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始草稿 |

**关联场景**: S-2
**引用决策**: KD-2
