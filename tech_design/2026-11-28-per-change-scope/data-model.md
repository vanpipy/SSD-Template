# Tech Design 数据模型: per-change-scope

> **状态**: Draft
> **来源 PRD**: [../../prd/2026-11-28/per-change-scope.md](../../prd/2026-11-28/per-change-scope.md)
> **创建日期**: 2026-11-28
> **最后更新**: 2026-11-28

> 无数据模型变更: 本设计不新增表、字段或枚举, 复用既有 per-Change 判据条目的字段集合 (`id` / `layer` / `title` / `kind` / `params` / `blocking` / `source`) 与两个归属字段 (`artifact` / `target_file`); 仓内落盘形态仍是 `schema/change-criteria.json` 一份文件。

## 实体 (Entities)

### 实体 CRITERION: per-Change 判据条目

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | 字符串 | 形如 `CHANGE-PLAN-013`; 同一判据文件内唯一 |
| `layer` | 字符串 | 归属层码; per-Change 判据固定取 `plan` |
| `title` | 字符串 | 一句话说明该条判据约束什么 |
| `kind` | 字符串 | 取既有封闭词表; 固定用 `line_present` |
| `params` | 对象 | 该 kind 的参数; `line_present` 用 `regex` |
| `blocking` | 布尔 | 是否阻断; per-Change 判据取 `true` |
| `source` | 字符串 | 判据的来源定位, 形如 `plan/<制品路径>:<行号>` |

### 实体 ARTIFACT: 判据的制品归属

| 字段 | 类型 | 说明 |
|------|------|------|
| `artifact` | 字符串 | 该条判据归属的 Plan 制品的仓内相对路径; 一条判据只归属一份制品 |
| `target_file` | 字符串 | 该条判据**约束**的文件 (仓内相对路径); 求值对象, 与 `artifact` 不是同一个文件 |

### 实体 IDSPACE: 某一份 Plan 制品的 per-Change id 空间

| 字段 | 类型 | 说明 |
|------|------|------|
| `artifact` | 字符串 | 该 id 空间所属的 Plan 制品路径 |
| `ids` | 字符串集合 | 该制品归属的全部 per-Change 判据 id |

## 基数与不变量 (Cardinality)

| 关系 | 基数 | 不变量 |
|------|------|------|
| ARTIFACT → CRITERION | 一对多 | 一份 Plan 制品可拥有多条 per-Change 判据 |
| CRITERION → ARTIFACT | 多对一 | 一条 per-Change 判据只归属一份 Plan 制品 |
| ARTIFACT ↔ ARTIFACT | 多对多 | 任意两份 Plan 制品的 id 空间交集为空 |

## 约束清单 (Constraints)

- `artifact` 与 `target_file` 都是仓内相对路径, 正斜杠分隔。
- `target_file` 与 `artifact` 允许相同 (判据可以约束自己所属的 Plan 制品), 但两者语义不同, 不得互相替代。
- 同一 `id` 不得出现在两份制品的 id 空间里。
- `source` 指向 Plan 制品的变更索引表行号, 用于人工反查该条判据对应哪个 Change。

## 门禁清单 (Completion Gate)

- [ ] 三个实体的字段清单与既有判据文件里的字段逐字对齐
- [ ] 每条不变量都有对应的机器断言或单测
- [ ] 无数据模型变更的声明写在文件开头

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始草稿 |

**关联场景**: S-2
**引用决策**: KD-3
