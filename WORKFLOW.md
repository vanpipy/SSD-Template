# SSD-Template 工作契约

> 本文是 SSD-Template 的过程真源：定义规格如何生产、质量如何判定、状态如何推进、工作如何被事务授权与执行，以及 SSD、DSH 与外部代码仓的边界。规则冲突时以本文为准，记录冲突，不自行调和。
>
> **Process should be deterministic; Agent execution can be autonomous.** 流程规则、任务资格和状态转换必须确定、可重算、可验证；Agent 可以自主实现与验证，但不得发明流程、绕过判据或手改状态。
>
> 本文只定义“谁决定、谁执行、证据在哪里”。模板、判据、命令和脚本明细各有唯一落点，见 §1.3。

## 1. 定位与权威

### 1.1 三层职责

| 层 | 承担者 | 负责 | 产物 / 事实 |
|---|---|---|---|
| **过程层** | SSD-Template | 规格、判据、规格状态机、事务记录、任务定义与任务事件校验 | 制品、`schema/criteria.json`、`transaction/`、`task/`、append-only 任务事件账本、`ssdctl` 输出 |
| **执行层** | DeepSeek Harness（可替换） | Coordinator 派工；专职 Agent 在授权范围内设计、实现、测试和审计 | 代码改动、测试结果、候选 SHA、审计证据与汇报 |
| **工程层** | 外部代码仓与工程系统 | Branch / Worktree、TDD、CI、PR、Merge、Build、Release | Git 历史、CI 结果、PR 与合并事实 |

任务板、Issue Tracker、聊天室可以作入口、展示或人工协作，但只是展示或触发面：不判定规格是否 `Ready`，不替代调度谓词，不存储或直接改任务状态。

### 1.2 仓库与非职责

- 本仓是**规格仓库**，保存 PRD、Tech Design 与可选测试用例及过程契约，不写业务代码，不执行代码仓的 TDD / CI / 发布。
- 仓内不启动或续跑 Worker，不常驻轮询，不做看板 / Tracker CRUD，不提供权限沙箱。
- DSH 是当前执行示例，不是流程依赖；宿主可以替换，过程真源不变。

### 1.3 真源索引

| 事实 | 唯一落点 |
|---|---|
| 流程、状态、资格、协作边界 | 本文 |
| 仓库拓扑、跨仓引用、基线、证据锚点、仓库操作 | [AGENTS.md](AGENTS.md) |
| 机器判据与 blocking 阈值 | [schema/criteria.json](schema/criteria.json) |
| 制品格式与字段 | `schema/**` |
| 事务记录格式与语义 | [transaction/README.md](transaction/README.md)、[schema/transaction.md](schema/transaction.md) |
| 任务记录、生命周期与事件 | [task/README.md](task/README.md)、[schema/task.md](schema/task.md) |
| CLI 子命令、参数与调用形态 | [AGENTS.md §3.6](AGENTS.md#36-调用示例) |
| 脚本职责、退出码与门禁清单 | [scripts/README.md](scripts/README.md) |
| 可执行工作方法 | `.agents/skills/<name>/SKILL.md` |

## 2. 规格链、事务与任务

| 层 | 位置 | 产物 | 默认 |
|---|---|---|---|
| 输入记录（非层） | `transaction/{YYYY-MM-DD}-{name}-{NN}-{in\|out}.md` | 外部输入、系统输出 | 按需 |
| 任务定义（非层） | `task/{transaction-id}/T-{名称}.md` | 工作目的、输入输出、完成条件、依赖、写集 | 派发前按需 |
| Layer 1 | `prd/{YYYY-MM-DD}/{topic}.md` | PRD | 开启 |
| Layer 2 | `tech_design/{YYYY-MM-DD}-{topic}/` | Tech Design | 开启 |
| 可选独立制品 | `test_cases/{YYYY-MM-DD}/{topic}.md` | 黑盒用例（`-smoke` / `-key-points` 可伴生） | 关闭 |

- `transaction/` 与 `task/` 都不是规格层，不计入规格状态轴或 README 的层统计。
- `topic` 只允许小写字母、数字和中划线：`^[a-z0-9]+(-[a-z0-9]+)*$`。Tech Design 目录必须带日期前缀；层根只允许 `README.md` 与 `_index.md`。规格只有 PRD、Tech Design 两层，不存在第三层生命周期规格或固定目录。
- Tech Design 默认 **v4**：`README.md`、`ards.md`、`apis.md`、`data-model.md`。v3 六子文件仅存量或显式 opt-in。
- 可选制品、可选文件不存在即跳过；项目启用了相应能力时才承担其校验与维护义务。`test_cases/` 不是必填规格，其状态也不从其他规格状态派生。
- 多仓项目在 AGENTS.md §1.1 登记仓库；跨仓引用写 `{标识}/{路径}`。具体格式以 AGENTS.md §1 为准；实现任务和验收证据归实际执行的任务与外部工程系统，不回写到规格目录充当进度表。

**事务（transaction）** 是一次外部输入的往返记录。`in` 来自外部（`request` / `feedback` / `withdraw`），`out` 来自系统（`reply` / `need-info` / `dispatch` / `continue` / `close`）。两侧共用自然数序号，可以跳号，不要求成对；回复关系显式写 `回复`。记录只追加、不改写，第一条必须是 `in/request` 或 `in/feedback`。状态只从最新记录推导：

| 最新记录 | 状态 |
|---|---|
| 普通 `in/request`、`in/feedback` | `Open` |
| `out/reply`、`out/need-info` | `Pending` |
| `out/dispatch`、`out/continue` | `Progressing` |
| `in/withdraw` | `Withdrawing` |
| `out/close` | `Closed`（结果取 `结果`） |

`Withdrawing` 只可追加 `out/close --outcome withdrawn`。任何 `close` 都要求该事务关联的全部任务已终态 `Done` 或 `Dropped`，否则拒绝写入；从未派发任务时可直接关闭。`Closed` 只接受普通 `in` 并重新打开为 `Open`。任务状态变化不自动重写事务：系统继续等待、派工或收口时显式追加记录。`dispatch` / `continue` 必须引用真实任务，且**只有它们能把任务纳入事务授权**；其他记录带任务字段会被拒绝。详细格式见 [transaction/README.md](transaction/README.md)。

**任务（task）** 是工作定义，不是状态载体：`task/{transaction-id}/T-{名称}.md` 写目的、来源、输入、产出、完成条件、依赖与写集，不含状态格。任务文件在第一次事件后必须冻结；所有状态由 `.swarm/runtime/task-events.jsonl` 事件回放派生。任务文件可以手工起草，但只有被一个未撤回、未关闭事务的 `dispatch` / `continue` 引用才被授权。详见 §7 与 [task/README.md](task/README.md)。

## 3. 工作流与 skills

```text
外部输入 → transaction(in) → 规格生产 PRD → Tech Design → Ready
        → task 定义（从授权事务与已就绪规格提炼）→ transaction(out/dispatch 或 continue)
        → 执行者 claim → 实现 / 验证 → submit → 审查 accept / reject
        → 人工合并 PR → 外部事实 → 同主题规格进入 Implemented（PRD 与 TD 同时存在时成对原子推进）；事务显式 close
```

1. **规格生产**：用仓内 `to-prd`、`to-tech-design` 依次产出 `Draft`。PRD 与 TD 是规格；各自经校验后，由 `ssdctl advance` 按 `blocking:true` 判据推进到 `Ready`。TD 可以声明关联验证用例 `V-n` 作为验证期望，但规格文本或勾选不替代执行。
2. **任务与授权**：在 `task/{transaction-id}/` 写任务定义，从该事务的目的、范围和已就绪规格的输入提炼要交付的行为、完成条件与证据要求，再用 `out/dispatch` 或 `out/continue` 引用。外部输入不能直接授权任务；没有可推进事务引用的任务只是提案。任务不依赖旧工作分解条目，也不复制第二套需求。
3. **验证**：交互式 agent 首选 `validate-spec` skill；自主流水线和 CI 可以直接调用 `ssdctl`。判据未过、上游未就绪或规格仍是 `Draft` 时，执行层不得绕过；V 验证用例必须由实际执行产生可核查的结果，不能用静态勾选、计划或总结充当运行证据。
4. **实现与验收**：执行者 `claim`（开始尝试）→ `submit`（提交证据）→ 有权限的审查者 `accept`（任务 `Done`）或 `reject`（失败尝试结束、任务仍 `Open`，可再次认领）。`abandon` 放弃未提交尝试；`drop` 丢弃 `Open` 任务并取消未结束尝试；`block` / `unblock` 记录外部阻塞而不改变任务生命周期。
5. **交付闭环**：实现只在外部代码仓的独立分支 / Worktree 进行；0 代码仓项目的规格停留在 `Ready`。任务 `Done` 只表示工作成果被验收，不代表 PR 合并、事务关闭或规格 `Implemented`。人工合并后凭外部事实推进 `Implemented`：同主题 PRD 与 Tech Design 同时存在时，对其中尚未 `Implemented` 的规格成对、原子推进，已是 `Implemented` 的同伴不改写，同伴为 `Draft` / `Deprecated` 时阻断；没有同主题 TD 时，单独的 PRD 仍可推进。可选 Test Case 独立，不参与联动。关闭事务由系统另行 `close`。

skill 随仓分发，位于 `.agents/skills/<name>/SKILL.md`。支持自动发现的宿主直接读取；skill 负责产出方法；状态推进、任务事件与门禁以 `ssdctl` 为准。`test_cases/` 是可选的独立制品，其生命周期不隶属 PRD/TD，也不依赖其他规格层。

## 4. 内容约束与追溯

- **格式服从 schema**：标题、段名和占位符按模板填写；除 schema 明确允许的占位或 `{标识}/{路径}` 外不留下模板占位。未经明确要求不改 `schema/**`。
- **标识封闭**：PRD 的需求用规定的 `AC` / `S` 标识；Tech Design 的 `KD` 来自 `ards.md`（v3 为 `decisions.md`）；`V-n` 验证用例在 TD README 的「关联验证用例」中声明，引用不得悬空。可选 Test Case 的 `TC` 标识在各自用例集定义，不冒充 TD 的 `V-n`。
- **场景不漏**：Tech Design 的场景映射覆盖 PRD 全部 Given / When / Then，包含反向场景 `But`；PRD 的量化目标写成可验证指标，不用“较快”“合理”等主观描述代替。
- **验证用例要实际执行**：TD 的 `V-n` 写明要验证的行为与可观察结果；执行任务在外部代码仓或约定环境中实际运行对应检查，并把命令、结果、证据位置写入任务提交 / 验收事件。未执行的用例只能标为待验证，不能声称通过；执行结果不手写回规格的进度表，也不把 TD 的状态改成 `Implemented` 来代替 V 运行证据。
- **任务只写交付定义**：不贴完整实现代码；目的、输入、产出、完成条件、依赖与写集按 `schema/task.md` 声明。规格定义期望，任务定义本次要交付的工作，实际实现与工程证据留在外部代码仓和任务事件账本。
- **文档引用用相对路径**：Tech Design 引用 PRD 写 `../../prd/{date}/{topic}.md`；PRD 关联未来 TD 时写 `tech_design/{date}-{topic}/`。跨仓路径必须带仓库标识与仓内顶层目录，不在 A 仓引用 `src/` 等未知代码目录。
- **现状断言要证据**：代码仓现状结论按 AGENTS.md §1.7 写 `{仓库标识}@{短SHA}:{路径}#L{行号}`；设计意图与未来计划不需要。0 代码仓项目引用仓内文档路径。

## 5. 规格状态与复审

规格状态固定为 `Draft` / `Ready` / `Implemented` / `Deprecated`，不得自造；任务生命周期与尝试状态是另一条轴，见 §7。**不存在 `Implementing` 中间态**：分支、PR、CI 的可视化属于外部工程系统，不是规格生命周期。

| 目标状态 | 进入条件 | 写入依据 |
|---|---|---|
| `Draft` | 产出文件通过该层校验；后三行可缺省 | 产出者写文件本身，不是 `advance` |
| `Ready` | 全部 `blocking:true` 判据通过且上游就绪；失败的非阻断项在复审段具名 | `criteria:` |
| `Implemented` | 对应交付物的 PR merged 或其他可核查外部事实齐备。同主题 PRD 与 Tech Design 同时存在时，对其中尚未 `Implemented` 的规格成对原子推进，不得只改其中一份，已 `Implemented` 的同伴不改写；同伴为 `Draft` / `Deprecated` 时阻断推进；只有 PRD 而无同主题 TD 时不要求补建，可按外部事实单独推进该 PRD；可选 Test Case 不参与联动 | `external:` |
| `Deprecated` | 外部废弃事实齐备；引用该制品且仍存续的下游 TD / Test Case 按契约级联，不存在的可选制品不要求补建 | 仅 `external:`，不得写 `criteria:` |

**状态推进只走 `advance`（见 AGENTS.md §3.6）**，`--to` 不含 `Draft`。agent 的权限天花板是 `Ready`；`Implemented` 只依据外部事实。同主题 PRD 与 Tech Design 同时存在时成对原子推进，已是 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 的同伴阻断推进；只有 PRD 而无同主题 TD 时，单独 PRD 仍可进入 `Implemented`。Test Case 的独立生命周期不随规格对联动。人工接入只有两种形态：用 `transaction append --direction in` **写入外部输入**（需求、反馈或撤回），或在制品的 `## 复审 (Review)` 段署名，然后跑**同一条** `advance`。没有实时交互通道。

状态块由机器代写；agent 产出 `Draft` 时写状态块 4 行（后三行可省）：

```markdown
> **状态**: Draft
> **状态主体**: agent:<id>
> **状态时间**: YYYY-MM-DDTHH:MM:SS+08:00
> **状态依据**: criteria:<id>[,<id>...]
```

复审段必填 4 行，可追加针对失败非阻断项的具名说明：

```markdown
> **评审人**: agent:<id> 或裸 handle
> **评审日期**: YYYY-MM-DD
> **评审结论**: 通过 | 有条件通过 | 需返工
> **评审方式**: 自动判据 | 人工介入 | 外部事实
> **已知问题**: <criterion-id> — <说明>
```

- `human:` 前缀和人工 handle 只能由人自己写；agent 只能署 `agent:<id>`，不得代填人名或伪称“人工介入”。状态 `--actor` 只接受 `agent:<id>`；`--external <ref>` 提供外部依据（也可在正文写 `external:`）。
- 复审块非空时 `advance` 原样保留；非阻断失败项必须在复审段出现对应判据 id。`--dry-run` 只校验不写盘；失败零写入。
- 推进后用 `verify` 回读状态块与复审块是否自洽。留痕 = 制品内状态块 + 复审块 + git 历史。

## 6. 门禁与执行

### 6.1 唯一入口与退出码

- 机器能力统一经 `bash scripts/ssdctl.sh <子命令>`；它解析真实 Python 并透传 `scripts/ssdctl.py`。退出码：`0` 通过；`1` 违规或业务校验失败；`2` 用法、环境或内部错误。判据文件缺失一律退 `2`，不静默放行。
- 解释器依次探测 `$SSDCTL_PYTHON`、`python3`、`python`、`py -3`、DSH runtime，并逐个自检。实现只用 Python 3 标准库。
- `bash scripts/ssdctl.sh --python` 输出**对调用它的当前 shell 可执行**的解释器绝对路径，且只在同一 shell 内有效（WSL 与 PowerShell 的路径不能互传）。测试命令使用同一 shell 取到的 `$PY`：

  ```bash
  PY="$(bash scripts/ssdctl.sh --python)"
  "$PY" -m unittest discover -s scripts/tests -t scripts/tests
  ```

### 6.2 校验范围与失败处理

- `gate` 聚合全部强制门禁、仓库层判据与制品判据自洽检查；脚本清单见 `scripts/README.md` §4 与 `GATE_SCRIPTS`。`scan --check` 负责跨制品一致性。`check-transactions.py` 校验事务记录、`check-tasks.py` 校验任务定义与事件回放；两者都已包含在 `gate` 中。
- 产出或改稿后跑 `gate` / `validate-spec`；提交前跑 `gate`、`scan --check`、完整测试。CI 必须检查门禁输出非空且无失败哨兵，不能把“没有输出”当作通过。
- exit `1` 修制品、补证据或修正真实问题，不得改门禁、删判据、伪造输出绕过。exit `2` 修命令或环境。报告门禁失败必须保留原始失败信息与退出码。
- 可选制品目录不存在即跳过；目录存在但没有制品是 warning 且 exit `0`；整仓没有任何必填制品违规。下游可暂缺，有下游无上游违规；已移除的历史计划目录不再作为规格输入。
- `sync-stats.py` 从制品状态块再生 README 统计；`sync-stats.py --check` 由 CI 核对漂移。用例索引由 `sync-test-index.py` 再生；实现基线在有登记代码仓时检查。派生区块禁止手改。
- 结构或追溯合规不等于 `Ready`；能否推进只看 `schema/criteria.json` 与 `advance`。

### 6.3 执行时的写入边界

- 规格状态只由 `advance` 写；任务状态只由 `.swarm/runtime/task-events.jsonl` 的追加事件派生；任务文件永不写状态。agent 不手改状态块、复审块、事件账本或派生区块，不用别的脚本绕过。
- 规格写入采用同目录临时文件 + 原子替换，写前重读并比对决策输入，漂移则拒绝、exit 1、零写入并指名漂移项。
- 任务事件写入先持有 `.swarm/runtime/task-events.lock`，在锁内重读并回放全部任务定义与既有账本，校验新事件后以 `O_APPEND` 追加一条 JSON 行。历史行不可改；任何校验失败零写入。事件以 `task` 文件内容摘要绑定定义：任务执行后改动文件会让回放报错，须停止并人工处理，不得重写账本或任务定义。
- 这些机制防止并发覆盖和陈旧写入，不是授权边界。写权限由宿主工具执行，见 §9.1。

### 6.4 命令清单的唯一落点

全部子命令、参数与调用形态只在 `AGENTS.md` §3.6 维护。本文只说明流程语义，不复制第二份命令表。

## 7. 事务、任务与执行边界

### 7.1 规格层资格

**规格层调度**只读 `scan --json`。制品可推进的 `dispatchable` 是 `state_ok`、`not_deprecated`、`labels_ok`、`upstream_ready`、`layer_resolved` 的合取；`upstream_ready` 只读状态块。每个 `false` 带指名原因，编排层不得另算谓词。外部任务板信号最多触发一次 `advance` 尝试，不能直接改状态；板字段 `ready` / `blockedBy` 不作资格。

### 7.2 任务记录与生命周期

**任务定义**字段为 `事务`、`来源`、`目的`、`输入`、`产出`、`完成条件`（必填）与 `依赖`、`写集`（可选），语法见 `schema/task.md`。`来源` 必须是已存在文件；输入若尚不存在须由同事务任务声明为产出；同一路径只能有一个产出任务；依赖只能指向同事务任务且不能成环；写集禁止 `transaction/`、`.swarm/`；任务定义在第一次事件后冻结（内容摘要写入每条事件）。

**事件账本**是唯一的状态来源：`.swarm/runtime/task-events.jsonl`，每条是带连续 `seq` 的 JSON（`at`、`event`、`task`、`actor`、`definition` 指纹，及事件所需 `attempt` / `evidence` / `reason`）。任务定义状态只有 `Open`（未验收也未丢弃）→ `Done`（accept）或 `Dropped`（drop）。没有可手改的 `Todo` / `Doing` / `Blocked` 状态格。

| 事件 | 前置条件 | 结果 / 说明 |
|---|---|---|
| `claim` | 任务 `Open`、无未结束尝试、非阻塞、已授权、依赖 `Done`、输入就绪、无写集冲突 | 新建 `Running` 尝试 `#n`，记录 actor 与时间 |
| `submit` | 当前尝试 `Running`；必填 `--evidence` | 尝试变 `Submitted`，任务仍 `Open`，仍占用写集 |
| `accept` | 当前尝试 `Submitted`；必填 `--evidence` | 尝试 `Accepted`，任务变 `Done` |
| `reject` | 当前尝试 `Submitted`；必填 `--reason` | 尝试 `Rejected`，任务保持 `Open`，可重新 `claim` 成 `#n+1` |
| `abandon` | 当前尝试 `Running`；必填 `--reason` | 尝试 `Abandoned`，任务保持 `Open`，可重试 |
| `drop` | 任务 `Open`；必填 `--reason` | 任务变 `Dropped`；若有 `Running` / `Submitted` 尝试则记 `Cancelled` |
| `block` | 任务 `Open`、当前未阻塞；必填 `--reason` | 登记阻塞，独立于尝试与生命周期；可阻止下一次 claim |
| `unblock` | 当前有阻塞；必填 `--evidence` | 解除阻塞；不修改尝试 |

- `--actor` 必填，形如 `agent:<id>` 或 `human:<name>`，只表示事件发起者，不是额外签名。事件只能经 `ssdctl task <event>` 追加；`--at` 供重放/测试，默认当前带时区时间。
- 派发资格由 `task scan --json` 给出的 `dispatchable` 决定：任务 `Open`、没有未结束尝试、未阻塞、被可推进事务的 `dispatch` / `continue` 授权、所有依赖 `Done`、输入已存在或已有同事务产出任务 `Done`、写集不与任何进行中的尝试相交（保守前缀/通配比较）。每个不可派工项带指名 `reasons`。
- `dispatchable=false` 不是空提醒：`claim` 在事件追加前重新计算同一谓词并拒绝不可派项。`submit` / `accept` / `reject` / `abandon` 由当前尝试状态校验，`drop` / `block` / `unblock` 同样在账本回放中校验，不合法的事件零写入。
- `task scan` / `list` 给出 `Open` / `Done` / `Dropped` 及显示态：`Doing`（有 `Running` 尝试）、`Reviewing`（有 `Submitted`）、`Blocked`、`Ready`（可派）、`Waiting`（其余）。这些显示态是派生值，不存储，不可手改。
- `task brief <task-ref>` 确定性渲染任务定义、状态、原因、尝试历史与执行约束；`task verify` 回放账本并报告定义/事件一致性与停滞 `warnings`（阈值默认 24 小时，可用 `SSD_TASK_STALL_SECONDS` 覆盖），不催办、不派工。
- 失败尝试不是任务终态；重试创建新 attempt，不改写旧记录。`Done` / `Dropped` 后不能再 claim 或 drop。没有自动恢复、自动重试或常驻调度器。
- **Done 的边界**：任务 `Done` 只表示这次尝试被验收。验收所需证据是否充分由有权限的验收者判断并把引用写入 `--evidence`；工具不校验外部 CI/人工检查，也不证明 PR 已合并或规格已 `Implemented`。

### 7.3 事务与任务的唯一硬约束

- 事务 `dispatch` / `continue` 把任务纳入授权且必须至少引用一个任务；这些任务必须存在、属于该事务目录，且不可为已 `Done` / `Dropped`。新纳入任务的依赖若尚未 `Done`，必须是同事务且也在本批/已授权范围；`Withdrawing` / `Closed` 事务不授权任务。
- 外部 `in` 不能授权任务，不能写任务字段；事务关闭后该事务任务失去授权，未结束的任务不能被新 `claim`（若事务经新 `in` 重新打开并再次派发，可重新授权）。
- `out/close` 前关联任务必须全部 `Done` 或 `Dropped`；系统要等外部时追加 `reply` / `need-info`（`Pending`），而不是发明任务状态。任务完成不会自动产生任何事务或规格状态写入。

### 7.4 DSH 协作与角色边界

DSH Coordinator 是执行入口和用户接口。它消费 `scan`、`transaction scan`、`task scan`、`task list` 与 `task brief`，选择角色、在授权事务中派发，收证据后以事件验收。任务板/聊天不能替代这些记录。

| 角色 | 职责 | 不得越界 |
|---|---|---|
| **Coordinator** | 明确验收条件；管理事务与任务定义；取可派任务；派工；核验证据后记录 `accept` / `reject`；推动人工合并后的规格状态 | 不另算资格，不手改账本，不把自述当验收 |
| **Developer** | 在分配写集内实现并运行检查，交付候选 SHA、改动范围与实跑证据后 `submit` | 不自授最终验收，不合并 PR |
| **Tester** | 由需求独立推导验证；必要时在授权范围补回归测试，报告实跑证据 | 不修改实现来掩盖失败，不签自己的清单 |
| **Auditor** | 在**全新子会话**按需求复核同一候选 SHA，报告发现与未覆盖面 | 默认只读，不代修，不替实现者验收 |

角色 Preset 决定 Agent 如何工作；任务书决定本轮做什么；任务状态只由事件追加写入。建议按风险选用角色，不强迫每个变更走全员流水线。权限、独立 worktree、工具白名单与候选 SHA 绑定由宿主配置；默认继承的全局工具可能使“只读角色”仍可写，不能只靠提示词宣称隔离。

协作纪律：

- **R-1 制品路径唯一**：需求真源是 PRD / TD 与任务定义的 `输入`、`来源`（启用时可加入独立 Test Case）；不得从标题、聊天或任务板补齐需求。缺信息就报告。
- **R-2 只派可派项**：只有扫描为 `dispatchable=true` 的规格或任务可派；汇报与机器回读冲突时以回读为准。
- **R-3 状态只由机器写**：规格状态由 `advance`，任务状态由账本事件回放；复审块、事件账本不得手改，外部状态面只能触发尝试。
- **R-4 人类决定留在事务与制品**：外部输入先写成事务 `in`；制品决定署名于复审段，然后跑同一条 `advance`；不存在独立决定通道。
- **R-5 汇报不是证据**：候选 SHA、差异、测试 / CI 输出与复审制品才是。审计问题须给证据、严重级别和未覆盖面。
- **R-6 单向汇报**：执行 lane 只向 Coordinator 汇报，不直接占用用户会话。
- **R-7 提交归人**：执行 lane 不执行 `git commit` / `push`，不切分支；提交、合并与发布始终由人控制。
- **R-8 契约优先**：规格生产、验收类 skill 约束产物与判据；通用工程 craft 只提供方法。冲突时以本文、AGENTS.md 与 `schema/**` 为准。
- **R-9 写集隔离**：并行 lane 不改他人制品或任务定义；不写 `transaction/` 与事件账本。写权限与独立工作区由宿主强制，见 §9.1。

## 8. 工程交付与证据

1. 实现进入外部代码仓的独立分支 / Worktree；真实 TDD、测试、Lint、CI、代码审查和合并由该仓的 `AGENTS.md` 与工程系统执行。宿主负责隔离工作区；`ssdctl` 不提供隔离。
2. 每个任务留下认领 attempt、提交 / 验收证据及明确结果；Coordinator 核验候选 SHA 与证据，Auditor 在独立会话复核，实现者不替自己验收。
3. 人工审查并合并 PR 后，以 PR URL、合并提交等**外部事实**为准，再经 `advance --external` 推进 `Implemented`，并用 `verify` 回读：同主题 PRD + TD 都在时成对原子推进，已 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 同伴阻断；只有 PRD 而无同主题 TD 时允许单独推进该 PRD。PR 未合并不得凭 agent 宣告进入终态；V 通过与否以实际执行证据判定，不以状态写入代替运行。Test Case 若启用，其状态按独立生命周期和自身证据处理。
4. 事务的 `out/close` 由系统显式写入；它只依据任务已终态等仓内事实，不替代 PR 合并或规格状态推进。

**代码已合并**的权威是 Git / PR 事实；**规格状态**的权威是状态块与复审段；**事务状态**的权威是最新记录及派生；**任务状态**的权威是任务定义 + 事件账本回放；**任务可派**的权威是 `task scan --json`。聊天、任务板、CI 绿勾或无证据摘要都不能替代它们。

## 9. 边界与落地路径

### 9.1 已实现的契约能力与已知缺口

仓内已实现：PRD/TD 规格与机器判据、规格状态机、确定性资格、事务追加与五态派生、`task` 任务定义校验、事务授权、append-only 任务事件账本、`claim` / `submit` / `accept` / `reject` / `abandon` / `drop` / `block` / `unblock`、写集冲突检查、停滞提醒与确定性 `brief`。具体脚本与当前启用范围以 [scripts/README.md](scripts/README.md) 和运行时输出为准。

仍不在仓内或不能保证：

- 资格不是写保护：手写制品不会被谓词阻止，只能由宿主权限和工作区隔离约束。
- 写集检查是保守的声明级比较，不是文件系统隔离；共享工作区无法可靠归属实际改动到某条 lane，并行任务需独立 worktree 与最小权限。
- 验收是事件与证据记录，不自动运行测试、CI 或验证外部事实；`accept` 的正确性依赖有权限的验收者。`task verify` 只报告回放与停滞问题，不催办。
- 事件账本追加是单机文件锁 + `O_APPEND`，不是跨主机事务或权限沙箱；没有自动 Worker 启动、续跑、看板同步或发布。
- 模板仓不附带业务实现，规格模板与静态校验不能单独证明端到端软件工厂闭环；V 用例是否真的执行、代码是否合并只能由任务证据与外部工程事实证明。

### 9.2 最小可验证 Pilot

选一个真实外部代码仓和一条真实需求，验证 A → B → C：

- **A 规格生产**：产出 PRD → 四文件 Tech Design；`gate`、`scan --check` 通过，PRD 与 TD 分别满足判据到 `Ready`。
- **B DSH 执行**：外部输入经 `transaction` 记录，任务定义写入 `task/` 并经 `dispatch` 授权；Coordinator 取 `task scan` 可派项、`brief` 派工；每个任务留下尝试与证据，`accept` 后 `Done`。
- **C 工程交付**：改动进入外部代码仓独立分支，TDD 与 CI 通过，TD 的 V 用例实际执行并留下可核查结果，人工审查合并；随后以 PR / 合并事实推进 `Implemented`（同主题 PRD + TD 同时存在时成对原子推进，已 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 同伴阻断；只有 PRD 时允许单独推进该 PRD），事务显式 `close` 并用 `verify`、`task verify`、`transaction scan` 回读一致。可选 Test Case 不参与联动，也不作为关闭事务的前置条件。

验收至少覆盖反例：未 `Ready` 的上游规格不能作为已就绪下游规格或已完成交付的依据；只写 V 清单或「已完成」总结而无实际执行记录不算验证通过；未被事务派发的任务不能认领；未 `submit` 尝试不能 `accept`；依赖未完成或写集冲突不能 `claim`；任务未终态时事务不能 `close`；无 PR 合并事实不能 `Implemented`；同主题 PRD / TD 同时存在时只推进一份或只写入一份不能完成原子推进，`Draft` / `Deprecated` 同伴阻断，已是 `Implemented` 的同伴不重写，只有 PRD 而无 TD 时仍可单独推进该 PRD；历史计划树移除后不得补造替代层充数。

### 9.3 后续优先级

1. **先做 Pilot**：用一条真实需求走通 A → B → C，暴露接口摩擦，不先扩成平台。
2. **补齐代码仓 Agent Contract**：在外部仓的 `AGENTS.md` 写清分支、测试、Lint、提交和证据格式，让任务引用仓库自己的工程门禁。
3. **按需加强宿主强制**：独立 worktree、最小工具权限、候选 SHA 绑定；这是执行侧保证，不改变 SSD 的状态权威。
4. **最后考虑 Scheduler / Reconciler**：只有手动轮次真成瓶颈时，才把周期驱动放到宿主；不要把常驻进程塞回仓内。
