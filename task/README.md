# Task：工作记录、事件账本与派生状态

`task/` 是“要做什么工作”的权威记录，与 `transaction/`、规格制品并列。任务只由本目录的任务定义、授权事务与追加事件定义和驱动：来源与输入指向实际存在的规格、事务或前置任务证据；不由任何已退役的计划表、Issue 或看板定义，也没有可手改的状态文件。

| 事实 | 唯一落点 | 说明 |
|---|---|---|
| 工作定义 | `task/{transaction-id}/T-{名称}.md` | 目的、输入、产出、完成条件、依赖、写集 |
| 是否纳入事务 | `transaction/**` 的 `dispatch` / `continue` 记录 | 仅被有效事务记录引用的任务才可认领 |
| 发生了什么 | `.swarm/runtime/task-events.jsonl` | append-only 事件账本，由 `ssdctl task ...` 写入 |
| 当前状态、可派性 | 任务记录 + 事务记录 + 事件重放 | 每次读取时计算，不落盘 |

任务文件与账本都是机器输入；派生状态不是。不要手写任务状态、进度、候选 SHA 或验收结论。

## 目录与身份

```text
task/
├── README.md
└── 2026-12-23-export-speed/
    ├── T-01-investigate.md
    └── T-02-write-prd.md
```

- 目录名是所属 transaction id，必须与任务头部 `事务` 字段一致。
- 文件名是 `T-{名称}.md`，完整仓内路径是稳定引用；创建后不改名、不搬动。
- `task/` 根下只允许 `README.md`；任务目录只允许 `T-*.md`。
- 任务定义被第一条事件引用后冻结。需要改范围时新建任务，不修改旧任务；旧任务走 `drop`。

## 任务记录

Markdown 首行是一级标题，其后是 `> **字段**: 值` 元数据，可继续写正文说明。字段用中文名：

| 字段 | 必填 | 含义 |
|---|---|---|
| `事务` | 是 | transaction id；必须与目录一致 |
| `来源` | 是 | 为什么产生这件工作：一个已存在的仓内文件，例如事务记录或上游任务 |
| `目的` | 是 | 要完成的工作，不记录当前进度 |
| `输入` | 否 | 执行前要读取的 SSD 本仓内路径，逗号分隔；可以指向同事务存续任务的 `产出`，已 `Dropped` 的任务不算生产者 |
| `产出` | 否 | 预期在 SSD 本仓登记的交付物路径，逗号分隔；同一路径同时只能由一个存续（`Open` / `Done`）任务声明，`Dropped` 释放原占用 |
| `完成条件` | 是 | 交付物满足什么条件；引用制品判据、外部事实或可核对的证据 |
| `依赖` | 否 | 必须先 `Done` 的任务路径，逗号分隔；必须属于同一事务，不可成环 |
| `写集` | 否 | 仅 SSD 侧声明：本仓内计划修改的相对路径或通配，逗号分隔；无则省略。不得包含 `transaction/` 或 `.swarm/`；不授予外部仓写权限 |

模板与示例见 [schema/task.md](../schema/task.md)。`来源`、`输入`、`产出`、`依赖`、`写集` 都按 SSD 本仓的 POSIX 相对路径解释，不把 `{标识}/...` 解析为外部仓路径。字段里不写 `状态`、`进度`、`认领人` 或 `验收结果`。

最小记录：

```markdown
# T-01 调查导出慢的现状

> **事务**: 2026-12-23-export-speed
> **来源**: transaction/2026-12-23-export-speed-01-in.md
> **目的**: 找出导出慢的主要瓶颈，形成可复核的调查结论。
> **产出**: docs/investigations/export-speed.md
> **完成条件**: 结论列出实测数据与瓶颈证据。
> **写集**: docs/investigations/

## 说明

只读关联代码仓；不写实现代码。
```

`kind`、优先级、负责人和预计工时不是任务机器的必填字段；需要给执行者看的分类可以写在正文，不能参与状态或资格计算。

## 状态逻辑

任务生命周期只有两个终态，不存在回边：

```text
Open ──accept（验收已提交的尝试）──► Done
  └──drop（明确放弃）──────────────► Dropped
```

每次认领创建一个独立 attempt。attempt 也只向前走：

```text
claim:    Running
submit:   Running   → Submitted
accept:   Submitted → Accepted     （同一事件把任务变为 Done）
reject:   Submitted → Rejected     （任务仍 Open，可 claim 新 attempt）
abandon:  Running   → Abandoned    （任务仍 Open）
drop:     结束任务；若有 Running/Submitted attempt，同时变为 Cancelled
```

- 重试是新 attempt，不是任务回到旧状态。
- `Submitted` 仍占用其声明的 SSD 写集，直到被 `accept`、`reject` 或任务被 `drop`。
- `block` / `unblock` 只登记或解除一个当前阻塞条件，不改变 `Open` 生命周期。它可以和已有尝试并存。
- 任务的 `Done` 只表示这件工作验收通过；不表示 PR 已合并，更不等于规格 `Implemented`。

读取时由事实计算的显示状态：

| 显示状态 | 条件 |
|---|---|
| `Done` / `Dropped` | 任务生命周期终态 |
| `Doing` | `Open` 且有 `Running` 的 attempt |
| `Reviewing` | `Open` 且有 `Submitted` 的 attempt |
| `Blocked` | `Open`、没有活动 attempt、存在未解除阻塞 |
| `Ready` | `Open`、没有活动 attempt 与阻塞、且可派发原因列为空 |
| `Waiting` | 其余 `Open` 情况；原因可从 `task scan --json` 的 `reasons` 读到 |

`Ready` / `Doing` / `Reviewing` / `Blocked` / `Waiting` 不是可写入的状态字段，也不是任务文件的一部分。

## 可派发条件

`dispatchable=true` 当且仅当：任务属于被有效事务引用的任务集合（事务状态不是 `Withdrawing` / `Closed`），任务 `Open`，没有活动 attempt，没有阻塞，所有 `依赖` 都是 `Done`，所有尚未落盘的 `输入` 都有同事务的 `Done` 产出任务（`Dropped` 不算生产者），且声明的 SSD `写集` 不与任何其他活动 attempt 任务的写集相交。每个不满足项都出现在 `reasons` 里。

写集冲突采用保守前缀/通配判定，宁可多报。`claim` 时重新计算同一谓词；不合格时拒绝且账本零追加。任务记录不拥有调度队列，事件也不启动 Worker。

`写集` 只是 SSD 本仓的声明级并行协调信息，不是文件写保护；它不解析外部代码仓路径，不限制宿主工具能写哪里，也不授权修改外部源码。外部代码仓的分支、修改范围、测试和证据要求由该仓 `AGENTS.md`、任务目的/完成条件与宿主工作区共同规定；未声明 SSD 写集只表示没有计划修改 SSD 文件，不表示外部代码仓只读。

`产出` 的路径归属由任务回放后的状态派生：仍存续的 `Open` / `Done` 任务继续占用其声明，其他存续任务不能争用同一路径；`Dropped` 任务释放占用，且不能再为缺失输入提供生产者资格。释放不删除、不改写已放弃任务的字节、事件或摘要；另一个存续任务接管该路径后会成为新的声明者。

## 事件账本

唯一写入入口是 `ssdctl task claim|submit|accept|reject|abandon|drop|block|unblock`。每条事件包含：`seq`（从 1 连续）、带时区 `at`、`event`、`task`、`actor`、任务文件 `definition` 指纹，以及该事件必需的 `attempt` / `evidence` / `reason`。`seq` 全局递增，账本只追加不重写。

`--actor` 需是 `agent:<id>` 或 `human:<name>`；这是事件发起者，不等于规格复审署名或人工合并事实。`submit`、`accept`、`unblock` 需要 `--evidence`；`reject`、`abandon`、`drop`、`block` 需要 `--reason`。写入前校验全部任务与历史，任何问题都不追加事件。

账本在 `.swarm/runtime/`，按仓的忽略规则不提交。需要重建执行现场时应保留或另行归档该账本；丢失它等于丢失任务状态。`task scan` / `brief` / `verify` 都只读。

## 事务与任务

事务状态与任务状态是两条轴，但由记录引用单向连接：

- `transaction` 的 `dispatch` / `continue` 的 `任务` 字段决定哪些任务被纳入本事务。未引用的任务只是提案，即使文件合法也不可认领。
- 关联任务可以分批纳入；新 `dispatch` 时的依赖必须已经 `Done` 或同时纳入本事务。进入终态的任务不能再被派发。
- 任务的 `Doing` / `Reviewing` / `Blocked` 不直接改变事务状态。系统完成收口、等待外部或继续工作，仍通过追加 `out` 记录表达。
- `out/close` 与外部 `withdraw` 都要求该事务历史中关联任务已全部为 `Done` 或 `Dropped`。撤回需要收尾时事务先进入 `Withdrawing`，任务清理完毕后由系统追加 `out/close`（`结果: withdrawn`）。

## 常用命令

命令参数唯一落点是 [AGENTS.md §3.6](../AGENTS.md#36-调用示例)。

```bash
bash scripts/ssdctl.sh task scan --json     # 状态、可派性、原因
bash scripts/ssdctl.sh task brief <task-ref> --json
bash scripts/ssdctl.sh task claim <task-ref> --actor agent:lead
bash scripts/ssdctl.sh task submit <task-ref> --actor agent:dev --evidence "commit:<sha>"
bash scripts/ssdctl.sh task accept <task-ref> --actor agent:lead --evidence "review:<ref>"
bash scripts/ssdctl.sh task verify --json   # 定义/账本校验 + 停滞 warning
```

门禁 `scripts/check-tasks.py` 校验全部任务定义与事件回放；没有 `task/` 目录时跳过。
