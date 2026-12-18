# SSD-Template

> Spec-Driven Development（SSD）模板：把需求逐层收敛为可校验的 PRD、Tech Design 与 Plan，用机器判据决定规格能否推进，再由外部代码仓完成实现。

本仓是 **规格仓库（spec repo）**：保存规格、计划与流程契约，以及支撑它们的模板、skills 和校验脚本；不写业务代码。流程真源是 [WORKFLOW.md](WORKFLOW.md)；仓库操作与唯一命令表见 [AGENTS.md](AGENTS.md)；机器判据见 [schema/criteria.json](schema/criteria.json)。

> **fork 时改写本文件**：项目自述、样例 / 实例数量，以及门禁数量的说明。门禁数不要写死，引用 [scripts/README.md](scripts/README.md) §2.2 的清单。

## 规格链

| 层 | 位置 | 产物 | 默认 |
|---|---|---|---|
| Layer 0（可选） | `material/{YYYY-MM-DD}/` | 原始素材、PRD 台账 | 关闭 |
| Layer 1 | `prd/{YYYY-MM-DD}/{topic}.md` | PRD | 开启 |
| Layer 2 | `tech_design/{YYYY-MM-DD}-{topic}/` | Tech Design | 开启 |
| Layer 3 | `plan/{YYYY-MM-DD}-{topic}/{topic}.md` | Plan | 开启 |
| Layer 4（可选） | `test_cases/{YYYY-MM-DD}/{topic}.md` | 黑盒用例 | 关闭 |

PRD、Tech Design、Plan 是必填三件套。`material/` 是素材区，不是独立规格层；`test_cases/`、`deep/`、`test-business/`、PRD 台账、关联矩阵与实现基线按需启用，不存在即跳过对应校验。Tech Design 默认 v4（`README.md` + `ards.md` + `apis.md` + `data-model.md`），v3 仅用于存量或显式 opt-in。目录、命名、字段与追溯规则统一见 [WORKFLOW.md](WORKFLOW.md) §2–§4。

## 开始使用

skill 随仓分发在 [.agents/skills/](.agents/skills/)；支持自动发现的宿主直接读取，否则按 [AGENTS.md](AGENTS.md) §3.6 打开对应 `SKILL.md`。常用入口：

```bash
/to-prd <date>
/to-tech-design <prd-path>
/to-plan <tech-design-dir>
/validate-spec
```

skill 产出 `Draft`。只有 `ssdctl advance` 能代写 `Ready`（判据通过）或 `Implemented` / `Deprecated`（外部事实）。人类要介入时，新增素材或在制品的 `## 复审 (Review)` 段署名，然后跑同一条 `advance`；没有独立的实时决定通道，agent 也不手改状态。状态机与复审字段见 [WORKFLOW.md](WORKFLOW.md) §5，完整命令见 [AGENTS.md](AGENTS.md) §3.6。

## 软件工厂：SSD × DSH

SSD-Template 是过程与质量权威；DSH（或其它运行时）按任务书派专业 Agent 执行；外部代码仓负责分支、TDD、CI 与人工合并。任务板或 Issue Tracker 只能是入口或视图，不是第二份状态权威。

规格 Plan 到 `Ready` 后，Change 任务只从 `task scan` 判定的 `dispatchable=true` 集合进入派工，经 `dispatch-plan` 选择、`brief` 下发，由 `task advance` 记录结果。任务 `Done` 只表示该 Change 完成，不等于 PR 已合并，也不等于规格已 `Implemented`。职责、任务契约、限制与最小 Pilot 见 [WORKFLOW.md](WORKFLOW.md) §7–§9。

## 规格统计

<!-- prd-stats:begin -->
> 统计时间: 2026-11-28 21:48 · 由 `scripts/sync-prd.py` 自动生成

| 层 | 制品 | 数量 | 状态分布 |
|------|------|:---:|---------|
| Layer 1 | PRD | 2 | Ready 2 |
| Layer 2 | Tech Design | 2 | Ready 2 |
| Layer 3 | Plan | 2 | Ready 2 |
| Layer 4 | Test | 2 | Ready 2 |
| 全局 | PRD关联矩阵 | 0 条边 | 演进链 0 条 |
<!-- prd-stats:end -->

> 标记块由 `scripts/sync-prd.py` 幂等再生成，**勿手改**；标记外内容不受影响。

## PRD 关联矩阵（可选）

仅在多 PRD 存在协作、继承或替代关系时启用；8 类关系与节点规则见 [schema/prd-matrix.md](schema/prd-matrix.md)，节点标识见 [schema/prd-ledger.md](schema/prd-ledger.md)。本模板有 2 份样例 PRD，彼此没有关系边，因此下表只保留表头；启用后每新增一条关系追加一行。

### 关系边表

| # | 节点 A | 关系 | 节点 B | 备注 |
|---|--------|------|--------|------|

## 校验入口

- 交互式改稿用 `validate-spec` skill；全仓检查用 `bash scripts/ssdctl.sh gate`；跨制品一致性用 `bash scripts/ssdctl.sh scan --check`。退出码 `0` 通过、`1` 违规、`2` 用法或环境错误。
- 格式与追溯全绿不等于可 `Ready`；推进只由 `schema/criteria.json` 与 `advance` 决定。失败处理与写盘边界见 [WORKFLOW.md](WORKFLOW.md) §6。
- 脚本职责、退出码与门禁明细只留一份，见 [scripts/README.md](scripts/README.md)；制品模板见 [schema/](schema/)，执行方法见 [.agents/skills/](.agents/skills/)。

历史代际用 `git log --all -- <path>` 查询，仓内不保留归档目录。
