# Plan（实施计划）

> **Layer 3**。在已选 Tech Design 下说明要改哪些文件、按什么顺序、怎样证明没偏离。
> 本文件只是层入口；格式与字段以 [schema/plan.md](../schema/plan.md) 为准，流程、状态与任务边界以 [WORKFLOW.md](../WORKFLOW.md) 为准。

## 目录结构

```text
plan/
├── README.md
└── {YYYY-MM-DD}-{topic}/
    └── {topic}.md
```

- 目录命名 `{YYYY-MM-DD}-{topic}`，`topic` 匹配 `^[a-z0-9]+(-[a-z0-9]+)*$`。
- 文件名 `{topic}.md` 必须与目录名里的 `topic` 一致。
- 层根只允许 `README.md` 与 `_index.md`；命名由 `scripts/check-naming.py` 校验。

## 写什么

按 [schema/plan.md](../schema/plan.md) 的模板填写，主要段落：

- **变更索引与变更清单**：每个 Change 的文件路径、类型、遵循决策 `KD-n`、验证（`V-n` / `criteria:<id>` / `script:<id>`）、同提交组与依赖；
- **TDD 执行流程**与**跨文件引用对账**；
- **验证用例** `V-n`、**业务约束** `B-n`、**开发约束**；
- **完成检查**、**复审**与**变更记录**。

Plan 只写变更安排、验证与完成判据，不贴完整实现代码。变更索引没有「状态」列：**任务状态不写进 Plan**。任务定义在 `task/{transaction-id}/T-{名称}.md`，状态由 `.swarm/runtime/task-events.jsonl` 事件回放派生，见 [task/README.md](../task/README.md) 与 [WORKFLOW.md](../WORKFLOW.md) §7。

关联多个代码仓时，Change 按仓分组、验证用例按业务场景聚合，规则见 [AGENTS.md](../AGENTS.md) §1.5 与 [schema/plan.md](../schema/plan.md)；0 代码仓项目不分仓。

## 状态

规格状态固定为 `Draft` / `Ready` / `Implemented` / `Deprecated`，只由 `ssdctl advance` 按 [schema/criteria.json](../schema/criteria.json) 的判据推进：agent 的权限上限是 `Ready`；`Implemented` 仅凭外部事实，且 PRD / Tech Design / Plan 三件套同时生效；`Deprecated` 仅凭外部事实并级联下游。复审段的四行（`评审人` / `评审日期` / `评审结论` / `评审方式`）与状态块由 `advance` 写入或校验，不得手改。详见 [WORKFLOW.md](../WORKFLOW.md) §5。

## 模板与相关文档

- 模板：[schema/plan.md](../schema/plan.md)
- 流程、状态与任务边界：[WORKFLOW.md](../WORKFLOW.md)
- 仓库拓扑、跨仓引用与证据锚点：[AGENTS.md](../AGENTS.md)
- 相关记录：[task/README.md](../task/README.md)、[transaction/README.md](../transaction/README.md)
