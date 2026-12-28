# SSD-Template

> Spec-Driven Development（SSD）模板：把需求收敛为可校验的 PRD 与 Tech Design，用机器判据决定规格能否推进，再由外部代码仓在事务授权的任务中实现与验证。

本仓是 **规格仓库（spec repo）**：保存规格与过程契约，以及支撑它们的模板、skills 和校验脚本；不写业务代码。流程真源是 [WORKFLOW.md](WORKFLOW.md)；仓库操作与唯一命令表见 [AGENTS.md](AGENTS.md)；机器判据见 [schema/criteria.json](schema/criteria.json)。

> **fork 时改写本文件**：项目自述、实际规格数量，以及门禁数量的说明。门禁数不要写死，引用 [scripts/README.md](scripts/README.md) §4 的清单。

## 规格链

| 层 | 位置 | 产物 | 默认 |
|---|---|---|---|
| 输入记录（非层） | `transaction/{YYYY-MM-DD}-{name}-{NN}-{in\|out}.md` | 外部输入、系统输出 | 按需 |
| 任务定义（非层） | `task/{transaction-id}/T-{名称}.md` | 工作目的、输入输出、完成条件与写集 | 按需 |
| Layer 1 | `prd/{YYYY-MM-DD}/{topic}.md` | PRD | 开启 |
| Layer 2 | `tech_design/{YYYY-MM-DD}-{topic}/` | Tech Design | 开启 |
| 可选独立制品 | `test_cases/{YYYY-MM-DD}/{topic}.md` | 黑盒用例 | 关闭 |

PRD 与 Tech Design 是仅有的生命周期规格；原实施计划层及其文件格式、状态、技能和授权职责均已退役。`transaction/` 只保存外部输入与系统输出的追加记录，`task/` 只保存工作定义；两者都不是独立规格层，详见 [transaction/README.md](transaction/README.md) 与 [task/README.md](task/README.md)。任务状态只由 `.swarm/runtime/task-events.jsonl` 的事件回放派生，不写在规格或任务文件里。`test_cases/` 是可选的独立质量制品，不隶属 PRD/TD 的生命周期；`deep/`、`test-business/`、关联矩阵与实现基线按需启用，不存在即跳过对应校验。Tech Design 默认 v4（`README.md` + `ards.md` + `apis.md` + `data-model.md`），v3 仅用于存量或显式 opt-in。目录、命名、字段与追溯规则统一见 [WORKFLOW.md](WORKFLOW.md) §2–§4。

## 开始使用

skill 随仓分发在 [.agents/skills/](.agents/skills/)；支持自动发现的宿主直接读取，否则按 [AGENTS.md](AGENTS.md) §3.6 打开对应 `SKILL.md`。常用入口：

```bash
/to-prd <date>
/to-tech-design <prd-path>
/validate-spec
```

skill 产出 `Draft`。只有 `ssdctl advance` 能代写 `Ready`（判据通过）或 `Implemented` / `Deprecated`（外部事实）。`Implemented` 只凭可核查的外部交付事实：同主题 PRD 与 Tech Design 同时存在时，对其中尚未 `Implemented` 的规格成对原子推进，不能只手改或只推进一份；已 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 的同伴阻断；只有 PRD 而无同主题 TD 时允许单独推进该 PRD。可选 Test Case 独立。人类要介入时，用 `ssdctl transaction append ... --direction in` 写入外部输入，或在制品的 `## 复审 (Review)` 段署名，然后跑同一条 `advance`；没有独立的实时决定通道，agent 也不手改状态。状态机与复审字段见 [WORKFLOW.md](WORKFLOW.md) §5，完整命令见 [AGENTS.md](AGENTS.md) §3.6。

## 软件工厂：SSD × DSH

SSD-Template 是过程与质量权威；DSH（或其它运行时）按任务书派专业 Agent 执行；外部代码仓负责分支、TDD、CI 与人工合并。任务板或 Issue Tracker 只能是入口或视图，不是第二份状态权威。

规格到 `Ready` 后，直接从授权事务的目的、范围和已就绪规格的输入提炼 `task/` 定义，无须等待或构造任何第三层实施计划产物。只有经事务 `dispatch` / `continue` 授权、且 `task scan` 判定为 `dispatchable=true` 的任务可以 `claim`；执行者经 `submit` 交付证据，审查者以 `accept` / `reject` 验收，失败尝试可重试。TD 中声明的 V 验证用例必须在实际执行中运行并留证据，不能以静态勾选代替。任务 `Done` 不等于 PR 已合并或规格已 `Implemented`；规格的 `Implemented` 只来自外部事实，同主题 PRD 与 TD 同时存在时对尚未 `Implemented` 的规格成对原子推进（已 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 同伴阻断），只有 PRD 而无同主题 TD 时该 PRD 仍可单独推进。职责、状态机、限制与最小 Pilot 见 [WORKFLOW.md](WORKFLOW.md) §7–§9，任务字段见 [task/README.md](task/README.md)。

## 规格统计

<!-- prd-stats:begin -->
> 统计时间: 2026-12-29 00:24 · 由 `scripts/sync-stats.py` 自动生成

| 层 | 制品 | 数量 | 状态分布 |
|------|------|:---:|---------|
| Layer 1 | PRD | 1 | Implemented 1 |
| Layer 2 | Tech Design | 1 | Implemented 1 |
| 可选独立 | Test Case | 0 |  |
| 全局 | PRD关联矩阵 | 0 条边 | 演进链 0 条 |
<!-- prd-stats:end -->

> 标记块只由 `scripts/sync-stats.py` 幂等再生成，日常**勿手改**；标记外内容不受影响。

## PRD 关联矩阵（可选）

仅在多 PRD 存在协作、继承或替代关系时启用；8 类关系与节点规则见 [schema/prd-matrix.md](schema/prd-matrix.md)。节点直接写实际存在的 PRD 路径（`prd/{YYYY-MM-DD}/{topic}.md`）。模板不内嵌业务样例 PRD，初始没有关系边；启用后每新增一条关系追加一行。

### 关系边表

| # | 节点 A | 关系 | 节点 B | 备注 |
|---|--------|------|--------|------|

## 校验入口

- 交互式改稿用 `validate-spec` skill；全仓检查用 `bash scripts/ssdctl.sh gate`；跨制品一致性用 `bash scripts/ssdctl.sh scan --check`。退出码 `0` 通过、`1` 违规、`2` 用法或环境错误。
- 格式与追溯全绿不等于可 `Ready`；推进只由 `schema/criteria.json` 与 `advance` 决定。失败处理与写盘边界见 [WORKFLOW.md](WORKFLOW.md) §6。
- 脚本职责、退出码与门禁明细只留一份，见 [scripts/README.md](scripts/README.md)；制品模板见 [schema/](schema/)，执行方法见 [.agents/skills/](.agents/skills/)。

历史代际用 `git log --all -- <path>` 查询；正常交付不保留归档目录。仓内 `pilot/2026-12-28-csvfacts/` 的原始试点证据及其 `historical-control/` 是 P2 明确登记的例外，仅用于历史取证，不是现行规格层或派工输入。
