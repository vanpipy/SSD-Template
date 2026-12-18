# SSD-Template 工作契约

> 本文是 SSD-Template 的过程真源：定义规格如何生产、质量如何判定、状态如何推进、任务如何派发，以及 SSD、DSH 与外部代码仓的边界。规则冲突时以本文为准，记录冲突，不自行调和。
>
> **Process should be deterministic; Agent execution can be autonomous.** 流程规则、任务资格和状态转换必须确定、可重算、可验证；Agent 可以自主实现与验证，但不得发明流程、绕过判据或手改状态。
>
> 本文只定义“谁决定、谁执行、证据在哪里”。模板、判据、命令和脚本明细各有唯一落点，见 §1.3。

## 1. 定位与权威

### 1.1 三层职责

| 层 | 承担者 | 负责 | 产物 / 事实 |
|---|---|---|---|
| **过程层** | SSD-Template | 规格、判据、状态机、任务资格、任务书、任务与规格状态 | 制品、`schema/criteria.json`、`ssdctl` 输出、任务状态格与 attempt 账本 |
| **执行层** | DeepSeek Harness（可替换） | Coordinator 派工；专职 Agent 在授权范围内设计、实现、测试和审计 | 代码改动、测试结果、候选 SHA、审计证据与汇报 |
| **工程层** | 外部代码仓与工程系统 | Branch / Worktree、TDD、CI、PR、Merge、Build、Release | Git 历史、CI 结果、PR 与合并事实 |

任务板、Issue Tracker、聊天室可以作入口、展示或人工协作，但只是展示或触发面：不判定规格是否 `Ready`，不替代调度谓词，也不直接写状态。

### 1.2 仓库与非职责

- 本仓是**规格与计划仓库**，不写业务代码，不执行代码仓的 TDD / CI / 发布。
- 仓内不启动或续跑 Worker，不常驻轮询，不做看板 / Tracker CRUD，不提供权限沙箱。
- DSH 是当前执行示例，不是流程依赖；宿主可以替换，过程真源不变。

### 1.3 真源索引

| 事实 | 唯一落点 |
|---|---|
| 流程、状态、资格、协作边界 | 本文 |
| 仓库拓扑、跨仓引用、基线、证据锚点、仓库操作 | [AGENTS.md](AGENTS.md) |
| 机器判据与 blocking 阈值 | [schema/criteria.json](schema/criteria.json) |
| 制品格式与字段 | `schema/**` |
| CLI 子命令、参数与调用形态 | [AGENTS.md §3.6](AGENTS.md#36-调用示例) |
| 脚本职责、退出码与门禁清单 | [scripts/README.md](scripts/README.md) |
| 可执行工作方法 | `.agents/skills/<name>/SKILL.md` |

## 2. 规格链与制品

| 层 | 位置 | 产物 | 默认 |
|---|---|---|---|
| Layer 0（可选） | `material/{YYYY-MM-DD}/` | 原始素材、PRD 台账 | 关闭 |
| Layer 1 | `prd/{YYYY-MM-DD}/{topic}.md` | PRD | 开启 |
| Layer 2 | `tech_design/{YYYY-MM-DD}-{topic}/` | Tech Design | 开启 |
| Layer 3 | `plan/{YYYY-MM-DD}-{topic}/{topic}.md` | Plan | 开启 |
| Layer 4（可选） | `test_cases/{YYYY-MM-DD}/{topic}.md` | 黑盒用例（`-smoke` / `-key-points` 可伴生） | 关闭 |

- `material/` 是素材区，不是独立规格层。`test-business/`、`deep/` 仅在项目启用时存在。
- `topic` 只允许小写字母、数字和中划线：`^[a-z0-9]+(-[a-z0-9]+)*$`。Tech Design 和 Plan 目录必须带日期前缀；层根只允许 `README.md` 与 `_index.md`。
- Tech Design 默认 **v4**：`README.md`、`ards.md`、`apis.md`、`data-model.md`。v3 六子文件仅存量或显式 opt-in。
- 可选层、可选文件不存在即跳过；项目启用了相应能力时才承担其校验与维护义务。
- 多仓项目在 AGENTS.md §1.1 登记仓库；跨仓引用写 `{标识}/{路径}`；Plan 的 Change 按仓分组，验证用例按业务场景聚合。具体格式以 AGENTS.md §1 为准。

## 3. 工作流与 skills

```text
原始需求 → PRD → Tech Design → Plan → Ready → 变更任务 → 外部代码仓实现与验证
        → 任务 Done → 人工审查 / PR merge → 外部事实 → 规格 Implemented
```

1. **规格生产**：用仓内 `to-prd`、`to-tech-design`、`to-plan` 依次产出 `Draft`。每层经校验后，由 `ssdctl advance` 按 `blocking:true` 判据推进到 `Ready`。Plan 的 Change 是实施任务，不是另一份 PRD。
2. **验证**：交互式 agent 首选 `validate-spec` skill；自主流水线和 CI 可以直接调用 `ssdctl`。判据未过、上游未就绪或 Plan 仍是 `Draft` 时，执行层不得绕过。
3. **实现**：仅当存在至少一个关联代码仓时进入实现；0 代码仓项目的规格停留在 `Ready`。规格 `Ready` ≠ 代码已实现。
4. **交付闭环**：实现任务在外部代码仓的独立分支 / Worktree 执行。人工合并 PR 后，以外部事实推进规格状态；任务 `Done` 不会自动把规格变成 `Implemented`。

skill 随仓分发，位于 `.agents/skills/<name>/SKILL.md`。支持自动发现的宿主直接读取；否则 agent 按 AGENTS.md §3.6 读取同一文件。skill 负责产出方法，状态推进、任务认领与门禁仍以 `ssdctl` 为准；Layer 4 的生命周期独立于三件套。

## 4. 内容约束与追溯

- **格式服从 schema**：标题、段名和占位符按模板填写；除 schema 明确允许的占位或 `{标识}/{路径}` 外不留下模板占位。未经明确要求不改 `schema/**`。
- **标识封闭**：PRD 的需求用规定的 `FR` / `SYS` / `MOD` 标识；Tech Design 的 `KD` 来自 `ards.md`（v3 为 `decisions.md`）；`V` 用例必须在引用它的同一文件定义。Plan 的每个 Change 必须引用 `KD` 与 `V`，不得悬空。
- **场景不漏**：Tech Design 的场景映射覆盖 PRD 全部 Given / When / Then，包含反向场景 `But`；PRD 的量化目标写成可验证指标，不用“较快”“合理”等主观描述代替。
- **Plan 只写策略与约束**：不贴完整实现代码；文件级写集、依赖、验证与完成判据使用 `schema/plan.md` 声明的字段。任务解析器只消费模板已声明的字段。
- **文档引用用相对路径**：Tech Design 引用 PRD 写 `../../prd/{date}/{topic}.md`；Plan 按需引用 `../../tech_design/{date}-{topic}/` 或 PRD。跨仓路径必须带仓库标识与仓内顶层目录，不在 A 仓引用 `src/` 等未知代码目录。
- **现状断言要证据**：代码仓现状结论按 AGENTS.md §1.7 写 `{仓库标识}@{短SHA}:{路径}#L{行号}`；设计意图与未来计划不需要。0 代码仓项目引用仓内文档路径。

## 5. 状态与复审

规格状态固定为 `Draft` / `Ready` / `Implemented` / `Deprecated`，不得自造状态名；任务状态是另一条轴，见 §7.2。**不存在 `Implementing` 中间态**：分支、PR、CI 的可视化属于外部工程系统，不是规格生命周期。

| 目标状态 | 进入条件 | 写入依据 |
|---|---|---|
| `Draft` | 产出文件通过该层校验；后三行可缺省 | 产出者写文件本身，不是 `advance` |
| `Ready` | 全部 `blocking:true` 判据通过且 `upstream_ready`；失败的非阻断项在复审段具名 | `criteria:` |
| `Implemented` | PR merged 等外部事实齐备；PRD / Tech Design / Plan 三件套**同时**进入 | `external:` |
| `Deprecated` | 外部废弃事实齐备；被引用的下游 TD / Plan / Test Case 级联 | 仅 `external:`，不得写 `criteria:` |

**状态推进只走 `bash scripts/ssdctl.sh advance <artifact> --to <Ready|Implemented|Deprecated>`**（`--to` 不含 `Draft`）。agent 的权限天花板是 `Ready`；`Implemented` 只依据外部事实。人工接入只有两种形态：**新增素材**，或在制品的 `## 复审 (Review)` 段署名，然后跑**同一条** `advance`。没有实时交互通道。

状态块与复审块由机器代写；agent 产出 `Draft` 时写状态块 4 行（后三行可省）：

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

- `human:` 前缀和人工 handle 只能由人自己写；agent 只能署 `agent:<id>`，不得代填人名或伪称“人工介入”。`--actor` 只接受 `agent:<id>`；`--external <ref>` 提供外部依据（也可在正文写 `external:`）。
- 复审块非空时 `advance` 原样保留，永不覆盖；非阻断失败项必须在复审段出现对应判据 id。`advance --dry-run` 只校验不写盘；校验失败时 exit 1 且零写入。
- 状态推进后，用 `verify` 回读状态块与复审块是否自洽。留痕 = 制品内状态块 + 复审块 + git 历史。

## 6. 门禁与执行

### 6.1 唯一入口与退出码

- 机器能力统一经 `bash scripts/ssdctl.sh <子命令>`；它解析真实 Python 并透传 `scripts/ssdctl.py`。退出码：`0` 通过；`1` 违规或业务校验失败；`2` 用法、环境或内部错误。判据文件缺失一律退 `2`，不静默放行。
- 解释器依次探测 `$SSDCTL_PYTHON`、`python3`、`python`、`py -3`、DSH runtime，并逐个自检。实现只用 Python 3 标准库。
- `bash scripts/ssdctl.sh --python` 输出**对调用它的当前 shell 可执行**的解释器绝对路径。该路径只在同一 shell 内有效：WSL 的 `/usr/bin/python3` 不能交给 PowerShell，Git Bash 的 Windows 路径也不能当 POSIX 路径使用。测试命令使用同一 shell 取到的 `$PY`：

  ```bash
  PY="$(bash scripts/ssdctl.sh --python)"
  "$PY" -m unittest discover -s scripts/tests -t scripts/tests
  ```

### 6.2 校验范围与失败处理

- `gate` 聚合全部强制门禁、仓库层判据与制品判据自洽检查；具体脚本清单见 `scripts/README.md` §2.2 与 `scripts/lib/commands.py` 的 `GATE_SCRIPTS`。`scan --check` 负责跨制品一致性。任务已进入 `Doing` / `Done` 时另跑 `task verify` 检查越界与账本。
- 交互式改稿、产出或修完文件后跑 `gate` / `validate-spec`；改动提交前跑 `gate`、`scan --check`、完整测试。CI 必须检查门禁输出非空且无失败哨兵，不能把“没有输出”当作通过。
- exit `1` 修制品、补证据或修正真实问题，不得改门禁、删判据、伪造输出绕过。exit `2` 修命令或环境。报告门禁失败必须保留原始失败信息与退出码。
- 可选层目录不存在即跳过对应检查；目录存在但没有制品是 warning 且 exit `0`；整仓没有任何必填制品则违规。下游可以暂时缺失，但有下游而没有上游违规。
- `sync-prd.py` 写模式登记台账与统计，`sync-prd.py --check` 的漂移才是门禁失败；PRD 台账的“待分析”行不使写模式退 `1`。用例索引由 `sync-test-index.py` 再生；实现基线在有登记代码仓时检查。**派生区块禁止手改**：README 的 `prd-stats` 与 `test_cases/_index.md` 的 `test-index` 由脚本写入，不是状态或资格依据。
- 结构或追溯合规不等于 `Ready`；能否推进只看 `schema/criteria.json` 与 `advance`。

### 6.3 执行时的写入边界

- 规格状态写入、任务状态写入及其写前检查只能由 `ssdctl` 执行；agent 不改状态行，不用别的脚本或手写文件绕过。
- 写盘采用同目录临时文件 + 原子替换；写前重读并比对决策输入（目标制品、层判据集、per-Change 判据集），任何漂移都拒绝写入、exit 1、零写入并指名漂移输入。
- 任务侧先写 append-only attempt 账本，再原子更新任务状态格；状态格是投影，可重跑续上，账本不得改写或补造历史。
- 这些机制防止并发覆盖和陈旧写入，不是授权边界。用户或宿主决定的只读范围仍必须由宿主工具执行；见 §9.1。

### 6.4 命令清单的唯一落点

全部子命令、参数与调用形态只在 `AGENTS.md` §3.6 维护。本文只说明流程语义，不复制第二份命令表。

## 7. 任务派发与 DSH 协作

### 7.1 资格、扫描与派工

**规格层调度**只读仓内 `scan --json`。制品可推进的 `dispatchable` 是 `state_ok`、`not_deprecated`、`labels_ok`、`upstream_ready`、`layer_resolved` 的合取；其中 `upstream_ready` 只读制品内状态块。每个 `false` 必须带指名原因，编排层不得另算谓词。

外部任务板只能触发一次 `advance` 尝试，不能直接改状态：完成信号最多尝试 `Ready`（判据不绿仍是 `Draft`）；`implemented` / `done` 无动作；废弃信号只在有外部依据时尝试 `Deprecated`。板字段 `ready` / `blockedBy` 不作为资格。

**Change 级任务**的 `task scan --json` 中，任务 `dispatchable` 当且仅当：所属 Plan 已 `Ready`、任务为 `Todo`、所有依赖为 `Done`、同提交组无人占用、写集不与占用写集相交。每个 `false` 分支都带指名原因；多 Plan 并存时用 `--plan` 明确范围。

`task dispatch-plan <plan>` 按 Plan 中的顺序选可派任务，`--max-concurrency` 只裁剪本轮名单。它**确定性、不落盘、不认领、不启动 Worker**。Coordinator 再按任务书派工；派工顺序不是第二套状态。

### 7.2 Change 任务生命周期

任务命令表面同样只在 `AGENTS.md` §3.6 维护；这里定义语义。任务状态固定为 `Todo` / `Doing` / `Done` / `Blocked` / `Dropped`，与规格层状态不混用。

- **brief**：由机器按 `task_id + attempt` 确定性渲染，不手写。必须给出权威制品路径、当前写集与写权限、依赖、验证用例、机器判据、完成条件、人工接入方式，并显式排除他人制品与派生区块。新 attempt 的续跑提示只能补充摘要，不改变已完成事实。
- **认领**：`task advance <plan> <task_id> --to Doing` 是对 `Todo` 的 CAS；不能抢已被占用的任务。回退、释放或回收必须走同一入口并留下原因。
- **完成**：`--to Done` 必须同时满足三条腿并可出示 `--evidence`：**机器证据**（该 Change 的判据通过）、**人工检查**（适用清单已由有权限的人签署）、**越界检查**（改动未越出授权写集）。任一不满足都拒绝、指名缺失项、零写入；一句“已完成”不是证据。
- **账本与崩溃恢复**：账本 append-only，先记账本、后写状态格；写前重读漂移则拒绝。重跑可以续上投影，但不能伪造历史行。`--actor human:<name>` 只声明发起者，不等于人工复核签名；人工签名在制品或清单的签署位置。
- **停滞检出**：停在 `Doing` 且账本静默超过阈值（默认 24 小时；可用超时参数或 `SSD_TASK_STALL_TIMEOUT_SECONDS` 覆盖）由 `task verify --json` 的 `warnings` 指名。
- **显式回收**：`task reconcile` 默认只列、零写入；只有显式 `--reclaim` 才把停滞任务以 `stalled:<最后活动时间>` 证据回收到 `Blocked`，保留基线 attempt，走同一条写路径。
- **Done 的边界**：任务 `Done` 仅表示 Change 完成，不表示 PR 已合并，更不表示规格 `Implemented`。没有常驻调度器、自动续跑或自动回收。

### 7.3 DSH 协作与角色边界

DSH Coordinator 是执行入口和用户接口。它只消费 `scan`、`task scan`、`task dispatch-plan` 与 `task brief` 的结果，选择合适角色并派工，汇总并核验证据后决定是否关闭任务。

| 角色 | 职责 | 不得越界 |
|---|---|---|
| **Coordinator** | 明确验收条件；取可派任务；派工；收证据；推动人工合并后的规格状态 | 不另算资格，不手改状态，不把自述当验收 |
| **Developer** | 在分配写集内实现、运行检查，交付候选 SHA、改动范围与实跑结果 | 不自授最终验收，不合并 PR |
| **Tester** | 由需求独立推导验证；必要时在授权范围补回归测试，报告实跑证据 | 不修改实现来掩盖失败，不签自己的清单 |
| **Auditor** | 在**全新子会话**按需求逐条复核同一候选 SHA，报告发现与未覆盖面 | 默认只读，不代修，不替实现者背书 |

角色 Preset 决定 Agent 如何工作；任务书决定本轮做什么；状态只由 `ssdctl` 写入。建议按风险选用角色，不强迫每个变更都走全员流水线。权限、独立 worktree、工具白名单和候选 SHA 绑定由宿主配置；默认继承的全局工具可能使“只读角色”仍可写，不能只靠提示词宣称隔离。

协作纪律：

- **R-1 制品路径唯一**：它是需求真源；执行者不得从任务标题、聊天或任务板补齐需求。缺信息就报告，不自行发明范围。
- **R-2 只派可派项**：只有扫描为 `dispatchable=true` 的规格或任务可派；汇报与状态机冲突时以机器回读为准。
- **R-3 状态只由机器写**：规格与任务的状态、复审块、账本都不得手改；外部状态面只按 §7.1 触发尝试。
- **R-4 人类决定留在制品**：新增素材或署名于复审段，然后跑同一条 `advance`；不存在独立决定通道。清单签署按任务契约留在对应制品。
- **R-5 汇报不是证据**：候选 SHA、差异、测试 / CI 输出与复审制品才是。审计问题须给证据、严重级别和未覆盖面。
- **R-6 单向汇报**：执行 lane 只向 Coordinator 汇报，不直接占用用户会话；Coordinator 对用户负责。
- **R-7 提交归人**：执行 lane 不执行 `git commit` / `push`，不切分支；提交、合并与发布始终由人控制。
- **R-8 契约优先**：规格生产、验收类 skill 约束产物与判据；通用工程 craft 只提供方法。冲突时以 `WORKFLOW.md`、`AGENTS.md` 和 `schema/**` 为准。
- **R-9 写集隔离**：并行 lane 不写他人制品、规格状态或派生区块；发现需要改就报告。写权限与独立工作区由宿主强制，见 §9.1。

## 8. 工程交付与证据

1. 实现进入外部代码仓的独立分支 / Worktree；真实 TDD、测试、Lint、CI、代码审查和合并由该仓的 `AGENTS.md` 与工程系统定义和执行。宿主负责创建隔离工作区；`ssdctl` 不提供隔离。
2. 每个任务留下认领 attempt、实现 / 验证证据和明确的 `Done` 或阻塞原因。Coordinator 核验候选 SHA 与证据；Auditor 在独立会话复核，实现者不替自己背书。
3. 人工审查并合并 PR 后，以 PR URL、合并提交等**外部事实**为准，再经 `advance --external` 推进规格；三件套的 `Implemented` 遵守同一原子规则并用 `verify` 回读。PR 未合并不得凭 agent 宣告进入终态，合并动作始终由人控制。

**代码已合并**的唯一权威是 Git / PR 事实；**规格状态**的唯一权威是制品状态块与复审段；**任务状态**的唯一权威是任务状态格与 attempt 账本；**任务可派**的唯一权威是 `task scan --json`。聊天、任务板、CI 绿勾或无证据的摘要都不能替代它们。

## 9. 边界与落地路径

### 9.1 已实现的契约能力与已知缺口

仓内已有：分层规格与机器判据、规格状态机、确定性资格、`dispatch-plan` 排序选择、`task brief`、任务 CAS 认领、attempt 账本与三腿 `Done`、停滞检测和显式回收；skills 与脚本不依赖某个宿主。

仍不在仓内或不能保证：

- 资格不是写保护：手写产物无法被调度谓词阻止，只能由宿主权限和工作区隔离约束。
- 共享工作区上的越界检测只能发现落在**全部已声明写集之外**的改动，不能可靠归属到某条 lane；并行任务需要独立 worktree 与最小工具权限。
- `task verify` 只检查停滞与账本一致性，不催办、不派工；`reconcile --reclaim` 需显式触发。
- 原子替换、写前重读与 CAS 解决并发覆盖，不是权限沙箱；没有自动 Worker 启动、续跑、看板同步或工程发布。
- 模板仓只有示例规格，不能单独证明端到端软件工厂闭环。

### 9.2 最小可验证 Pilot

选一个真实外部代码仓和一条真实需求，验证 A → B → C：

- **A 规格生产**：产出 PRD → 四文件 Tech Design → Plan；`gate`、`scan --check` 通过，Plan 到 `Ready`。
- **B DSH 执行**：Coordinator 只取 `task scan --json` 判为 `dispatchable=true` 的任务，经 `dispatch-plan`、`brief` 派工；每个任务留下认领 attempt、实现 / 验证证据与明确完成或阻塞原因；Auditor 在独立会话核验候选 SHA。
- **C 工程交付**：改动进入外部代码仓的独立分支，TDD 与 CI 通过，人工审查并合并；随后以外部 PR / 合并事实推进规格 `Implemented`，`verify` 与任务账本读回一致。

验收至少覆盖四个反例：未 `Ready` 的 Plan 不能被派发；写集冲突或依赖未完成的任务不能认领；缺机器证据 / 人工检查 / 越界检查的 `Done` 被拒绝；没有 PR 合并事实的规格不能标成 `Implemented`。

### 9.3 后续优先级

1. **先做 Pilot**：用一条真实需求走通 A → B → C，先暴露接口摩擦，不先扩成平台。
2. **补齐代码仓 Agent Contract**：在外部仓的 `AGENTS.md` 写清分支、测试、Lint、提交和证据格式，让任务书引用仓库自己的工程门禁。
3. **按需加强宿主强制**：独立 worktree、最小工具权限、候选 SHA 绑定；这些是执行侧保证，不改变 SSD 的状态权威。
4. **最后再考虑 Scheduler / Reconciler**：只有手动轮次确实成为瓶颈时，才把周期驱动放到宿主；不要把常驻进程塞回仓内。
