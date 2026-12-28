# 交接：SSD-Template 当前状态与下一步

> 交接日期：2026-12-25。读者是接手的 agent。本文只做交接，不是规格、判据或流程真源；与仓内契约冲突时记录冲突，不把本文当新权威。
>
> **历史档案 — P0 迁移已执行，以下旧状态与待办不再是当前指令。** 2026-12-29 的 P0 变更已按架构决定完整退役原实施计划层：删除其格式、模板、判据、状态、技能与旧样例，PRD + 四文件 Tech Design 是仅有的生命周期规格，可选 Test Case 独立；执行工作只由 `task/` 定义、追加事件与授权事务承载。`Implemented` 只凭外部事实：同主题 PRD 与 TD 同时存在时成对原子推进其中尚未 `Implemented` 的规格，已是 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 同伴阻断；只有 PRD 而无同主题 TD 时仍可单独推进该 PRD。规格 `Ready` 不证明 V 已运行，V 的实际结果归任务证据。正文（尤其 §1、§4.2、§5–§7 的“未开工 / 等待用户点头 / 机器契约仍是 Layer 3 / 派生视图 / 不要改动”）只是交接时的历史记录，由本横幅替代。当前操作只读 [WORKFLOW.md](WORKFLOW.md)、[AGENTS.md](AGENTS.md) 与 [README.md](README.md)；不要按历史章节创建、恢复、派生或等待计划制品。
>
> 状态更新（2026-12-28）：交接时未提交的事务/任务改造已重跑基线，并作为本地检查点提交到 `main`（未推送、未切分支，Plan 退层 P0 未启动）。下文 §2 的“未提交/脏工作区”和 §4.2 的数字是 2026-12-25 交接时快照；当前提交与工作区状态以 `git log` / `git status` 为准。

## 1. 一句话交接

SSD-Template 的定位是**过程与质量真源**：SSD 定义规格、判据、状态和授权；DSH 是执行层（Coordinator 派工、专职 agent 实现/验证）；工程事实（分支、TDD、CI、PR、合并）在外部代码仓与工程系统里。

本轮已完成并验证了一次很大的**事务 + 任务改造**，但改动全部未提交。**把 Plan 移出规格层的方向已经讨论清楚，实际迁移没有开工**；它需要用户明确发话后再做。不要在本轮擅自继续这项跨层迁移。

## 2. 工作区基线与权限边界

- 路径：`D:\project\SSD-Template`；当前分支 `main`，短 SHA `09efa07`，`origin` 为 `https://github.com/vanpipy/SSD-Template.git`。
- 交接前 `git status --short` 共 83 项：48 modified、24 deleted、11 untracked。`git diff --stat` 为 72 个已跟踪文件、+970/−14832（不含 untracked）。
- 所有改造**未提交、未推送、未切分支**。用户明确要求提交/合并/发布始终由人控制：不要 `git commit`、`git push` 或切分支。
- `AGENTS.md`、`WORKFLOW.md` 仍是过程真源入口；但下方 §5 说明它们目前**内部自相矛盾**，涉及 Plan 的内容不可直接当真。
- 不改 `schema/**` 除非用户明确要求；不手改状态块、复审块、任务事件账本或派生统计块；任务事件与事务记录只走 `ssdctl`。
- 本仓没有登记外部代码仓（`AGENTS.md` §1.1 只有 A 行），也没有真实任务/事务实例：`task/`、`transaction/` 只有 README；`.swarm/` 不存在；交接时 `gate` 回读是 **0 个 transaction、0 个任务**。这是一个模板仓，不能用示例规格冒充端到端工程闭环。

## 3. 用户意图与已完成的设计决定

### 3.1 大方向

- 沿用 SSD 的分层 SDLC，不重造一套；SSD 负责过程确定，agent 执行可以自主。
- 外部 Issue Tracker / 任务板 / 聊天只是入口、展示或触发面，**不是状态或调度权威**。
- 规格与执行是两条轴：规格 `Draft → Ready → Implemented`（及 `Deprecated`），事务五态，任务与尝试是另一条轴。
- `Implemented` 只能凭外部事实；任务 `Done` 只表示该次尝试被验收，不等于 PR 合并、事务关闭或规格 `Implemented`。

### 3.2 事务（transaction）——目前已实现

- 一条事务是一次外部输入的往返记录，位于 `transaction/{YYYY-MM-DD}-{name}-{NN}-{in|out}.md`；只追加、共用序号、不可改写。第一条必须是 `in/request` 或 `in/feedback`。
- `in` 类型：`request` / `feedback` / `withdraw`；`out`：`reply` / `need-info` / `dispatch` / `continue` / `close`。
- 状态由最新记录派生，不另存：普通 in → `Open`；reply / need-info → `Pending`；dispatch / continue → `Progressing`；withdraw → `Withdrawing`；close → `Closed`（结果取 outcome）。
- 为什么有 `Withdrawing`：撤回时可能还有未完成任务，不能直接写 Closed，也不能让协调者无凭据改状态。流程是外部 `in/withdraw` → `Withdrawing`（停止新授权）→ 任务收尾（Done 或 Dropped）→ `out/close --outcome withdrawn` → `Closed`。
- 任何 `close` 都要求该事务关联过的全部任务终态 `Done` 或 `Dropped`；从未派发任务的事务可以直接关闭。`Closed` 不接受任何 out，只能由新的普通 in 重新打开。
- 只有 `out/dispatch` 或 `out/continue` 能授权任务，且必须引用真实任务；别的记录写任务字段会被拒绝。任务状态变化**不会自动**产生事务或规格状态写入，收口需显式追加记录。
- 追加前会回放并校验整个事务；文件独占创建防并发覆盖；`out` 必须 `reply-to` 同事务更早记录。
- 追加时还会检查授权闭包：被派任务不能已有终态；依赖若不是 `Done`，必须属于同事务且在当前/此前已派范围；`Withdrawing` / `Closed` 事务不授权。

### 3.3 任务（task）——目前已实现

- `task/{transaction-id}/T-{名称}.md` **只写工作定义**：必填 `事务`、`来源`、`目的`、`完成条件`；可选 `输入`、`产出`、`依赖`、`写集`。不含状态格，状态不写在文件里。
- 任务生命周期线性：`Open → Done`（accept）或 `Open → Dropped`（drop）；重试是**新 attempt**，不是新任务状态。尝试：`Running → Submitted → Accepted / Rejected`，或 `Running → Abandoned`；`drop` 会把活动尝试记为 Cancelled。
- 同一任务同时最多一个未结束尝试；`Submitted` 在验收前仍占用写集。
- `block` / `unblock` 是独立记录，不改变生命周期；会阻止下一次 claim。
- 展示态是算出来的：`Waiting` / `Ready` / `Doing`（Running）/ `Reviewing`（Submitted）/ `Blocked` / `Done` / `Dropped`，不存储。
- 派工资格由 `task scan --json` 的 `dispatchable` 给出：任务 Open、无活动尝试、无阻塞、被可推进事务授权、依赖全部 Done、输入就绪（缺失输入必须由同事务任务声明为产出且该产出已 Done）、写集不与其他活动尝试相交（保守前缀/通配比较）。不可派项带具名 reasons；`claim` 在追加前重算并拒绝。
- 定义约束：`来源` 必须是已存在文件；同一路径只能有一个产出任务；依赖只能指同事务任务且无环；写集不得包含 `transaction/` 或 `.swarm/`；**第一次事件后定义冻结**，事件绑定其摘要，改任务文件会使回放报错；不得改账本补救。
- 任务状态权威：append-only `.swarm/runtime/task-events.jsonl`，只能经 `ssdctl task claim|submit|accept|reject|abandon|drop|block|unblock` 追加；事件带连续 seq、摘要、actor、时间等。`task scan/list/brief/verify` 只读；`task verify` 提醒停滞（默认 24 小时）但不催办、不派工。没有常驻调度器或自动 Worker。
- `accept` 的“Done”边界是验收者的证据判断，工具不自动跑 CI、不证明 PR 已合并。

## 4. 本次改造已落地并验证的内容

### 4.1 文件落点

- 新增：`schema/task.md`、`schema/transaction.md`、`task/README.md`、`transaction/README.md`、`scripts/lib/taskboard.py`、`scripts/lib/transactions.py`、`scripts/check-tasks.py`、`scripts/check-transactions.py`、`scripts/sync-stats.py`、`scripts/tests/test_taskboard.py`、`scripts/tests/test_transactions.py`。
- 删除旧模型：`scripts/lib/tasks.py`、`scripts/lib/brief.py`、`scripts/lib/ledger.py`、`scripts/lib/checklists.py`、`scripts/lib/change_criteria.py`、`scripts/sync-prd.py`、旧 task/brief/dispatch 等测试、`schema/prd-ledger.md`、`material/`、`.agents/skills/sync-prd/` 等（全部以当前 `git status` 为准）。
- 重写/修订：`WORKFLOW.md`（现 267 行，大幅压缩并把软件工厂三层职责、事务与任务、DSH 协作并入主契约）、`AGENTS.md`、根 `README.md`、技能文档、`scripts/README.md`、`schema/criteria.json`、各类校验脚本及语料、`prd/README.md`、`test_cases/README.md`、`plan/README.md`（后者只改了入口措辞，内容仍大量是旧模型，见 §5）。
- `scripts/README.md` 是脚本清单唯一落点；当前实际工具数是 27（顶层 13 + lib 9 + 验收 5），22 个测试模块 + `_support.py`。新增/删除脚本或测试需同步此表和索引测试。

### 4.2 已执行检查（交接前最后一次实跑）

- `gate`：**exit 0，全部门禁通过**。9 条门禁全部通过；命名/层结构回读制品 16；字段校验 10；追溯 7；文档链接 83 个文件、168 条；transaction 0、task 0；四份 checklist 一致；8 个规格制品及跨层/repo 判据无阻断失败/无警告；自洽性无问题。
- `scan --check`：**exit 0**，跨制品一致性通过（8 个制品）。
- `git diff --check`：**exit 0**。
- 完整单测：`Ran 280 tests in 240.700s`，`FAILED (failures=1, skipped=11)`。唯一失败是 `scripts/tests/test_scripts_hygiene.py` 的 `test_python_flag_prints_absolute_executable_for_calling_shell`：解释器包装器的 `--python` 测试在本机 WSL bash 下收到 `Access is denied.` / `Error code: Bash/E_ACCESSDENIED`。同一轮其他 279 项通过/跳过。这个失败是宿主机 shell 环境层面的未解决项；不要写成“测试全绿”，也不要在没复测的情况下武断说它一定是历史遗留。用 Git Bash 显式跑 `ssdctl.sh gate` 本身是通过的。
- 实测可行的校验命令（PowerShell 调用 Git Bash + Windows venv）：

  ```powershell
  $env:SSDCTL_BASH = 'C:\Program Files\Git\bin\bash.exe'
  $env:SSDCTL_PYTHON = 'D:\project\.venv-win\Scripts\python.exe'
  $env:PYTHONUTF8 = '1'
  & $env:SSDCTL_BASH scripts/ssdctl.sh gate
  & $env:SSDCTL_BASH scripts/ssdctl.sh scan --check
  & 'D:\project\.venv-win\Scripts\python.exe' -X utf8 -m unittest discover -s scripts/tests -t scripts/tests
  ```

  只跑单个测试模块用 `-p test_taskboard.py` 等模式。直接 `python -m unittest scripts.tests...` 不行（测试用顶层 `_support` 导入）。测试可能临时在仓根留下 `tmp*` / `ssd_tx_*` 未跟踪目录；先确认是本次测试临时物再清理，不要误删真实产物。

## 5. 未完成工作与坑（按优先级）

### P0：把 Plan 移出规格层 —— 只有方向共识，代码未动，等待用户点头

已达成但**未实施**的目标：

- PRD、Tech Design 是规格层；可选 Test Case 独立。**Plan 不再是规格、不再有 Draft/Ready/Implemented/Deprecated 状态、不再属于三件套**。
- 任务定义由 `task/` 与事务授权承载，是“要做什么”的权威；Plan 如果保留，只能是任务记录/进度的**派生视图**，不能与 task 并存为第二套工作权威。
- 不要继续把 Plan 的 Change 表格当作任务定义来源，也不要从 Plan 回写任务状态。

当前代码和文档仍混用新旧模型。接手后先读，不要相信“入口说已迁移”：

1. **机器契约仍是 Plan 作为 Layer 3 规格**
   - `schema/criteria.json` 共 73 条判据，其中 `plan: 25`（`PLAN-SECTIONS`、`PLAN-STATE-*`、`PLAN-CHANGE-ENTRIES`、`PLAN-V-*`、`PLAN-IDREF-*`、`PLAN-B-*`、`PLAN-REVIEW-*`、`PLAN-GATE-LAYERS`、`PLAN-NO-PLACEHOLDER`、`PLAN-TASK-*` 等）。
   - `scripts/lib/artifacts.py:17` `LAYERS = ("prd", "td", "plan", "test-case")`。
   - `scripts/lib/commands.py:93` `TRIO_LAYERS = ("prd", "td", "plan")`；advance/verify/gate 的 Plan 状态、三件套 Implemented 原子推进、Deprecated 级联、scan、统计等都要逐项解耦。
   - `scripts/lib/criteria.py:102` `LAYERS = ("prd", "td", "plan", "test-case", "repo")`，PLAN 的判据 kind 与清单校验仍在。
   - `scripts/lib/dispatch.py:20` `"plan": ("td", "prd")`，层调度/依赖仍有 plan。
   - `scripts/check-naming.py` 的 LAYERS 仍包含 plan，目录形状校验还在；`check-md-schema.py` / `check-traceability.py` / `check-checklists.py` / `sync-stats.py` / 验收脚本 / 多份 yaml/json 语料与测试都有 plan 分支。
   - 测试虽然删除了旧 task engine 测试，仍保留大量 Plan 契约断言；`scripts/tests/test_drift_gates.py` 仍枚举 `schema/plan-checklist.md` 与 `schema/criteria.json` 的 plan 层对齐。改契约时要连同 golden/语料/README 计数一起迁移，不要删校验绕过。
2. **权威文档仍在说 Plan 是必经规格、任务定义来源**
   - `WORKFLOW.md:43-50` 层表把 Plan 列为默认开启的 Layer 3；`:56` 还写多仓 Plan 编排；`:75-83` 工作流仍是 `PRD → Tech Design → Plan → Ready → task 定义`，并写明“Plan 仍是任务定义的来源”；`:94-95` Plan 策略与 schema；`:106` `Implemented` 要 PRD/Tech Design/Plan 三件套；`:219` R-1 仍把 Plan 说成需求真源；`:256-260` Pilot 验收仍要求 Plan 到 Ready。但同文件 `:70`、`:81`、`:94` 又声称任务不由 Plan 状态表定义、任务由 task/ 定义，明显冲突。事务与任务部分是已重写的新模型，不能因为 Plan 段落旧就全盘回退。
   - `AGENTS.md:100,104,121` 仍写 PRD → Tech Design → Plan → Ready、`to-plan` 产出三层规格、Implemented/Deprecated 对三件套生效；§1.5 多仓 Plan 编排、§3.7 的 `to-plan` 技能也仍是旧模型。
   - `README.md:17,20,39,50` 等：层表 Plan、必填三件套、Plan Ready 后提炼任务、README 派生统计中的 Plan 行。
   - `plan/README.md:3-4,21-34,38` 基本仍是 Layer 3 规格说明（Change 索引、TDD、V/B、完成检查、复审、状态推进）；虽然 `task/README.md` 已写“任务不由 Plan 表格定义”，两处互相冲突。
   - `schema/plan.md` 仍完整定义状态块、变更索引/清单、TDD 执行流程、跨文件引用对账、验证用例、业务/开发约束、完成检查、复审、变更记录等。是重构或降为派生视图，不是换个 README 标题就完事。
   - `.agents/skills/to-plan/SKILL.md` 仍教产出 `plan/{date}-{topic}/{topic}.md`、写 Draft、跑 `criteria plan/...`、`advance plan/... --to Ready`、三件套 Implemented 等；`sync-status` 等技能和描述也仍把 Plan 当三层下游。技能描述是模型发现入口，必须同步。
3. **旧 per-Change 判据注册表半挂空**
   - `schema/change-criteria.json` 仍在（12 条 `CHANGE-PLAN-001..012`，后被追加到 017 的样例引用），但加载/求值模块 `scripts/lib/change_criteria.py` 已删除，当前没有代码读它。两份示例 Plan 仍有 34 处 `criteria:CHANGE-PLAN-*` 等引用。
   - `plan/2026-11-22-layer-checklist/layer-checklist.md` 与 `plan/2026-11-28-per-change-scope/per-change-scope.md` 仍都是 `**状态**: Ready`，状态依据引用 PLAN-*（后者还引用 PLAN-TASK-COLUMNS、PLAN-TASK-STATE、PLAN-TASK-VERIFY-ENTRY）。它们既是文档示例又是门禁输入，不能手改状态，也不该直接删了让门禁变绿；要设计迁移/保留历史的方式。
   - 连带：`schema/plan.md:29` 仍描述 per-Change 判据；`schema/plan-checklist.md`、prd/td/test_cases 的 11-28 样例链及 `schema/change-criteria.json` 互相引用；`scripts/tests/test_scripts_index.py:65-67` 仍有已删模块的历史计数注释（当前索引是否已对齐以实际测试为准）。

**若用户授权开始 P0，建议先做最小闭环再扩面：**

1. 先和用户确认两件必须选定的迁移语义：旧两份 Plan 样例和 `schema/change-criteria.json` 是删除、归档，还是保留为历史/派生数据；以及 Plan 文件是否还保留、用什么字段从 `task/` 派生（不要重新引入并存的真源）。
2. 调机器契约与代码（逐层去掉 plan 的状态/判据/三件套/调度/统计/命名检查分支），同步 `schema/criteria.json`、checklist、脚本清单、测试语料。
3. 重写 `WORKFLOW.md`、`AGENTS.md`、`README.md`、`plan/README.md`、`schema/plan.md`、`to-plan`、`sync-status` 等；统一到“PRD/TD 规格 + task/事务执行”模型，不留下自相矛盾的入口。
4. 按顺序跑 `gate`、`scan --check`、`git diff --check`、完整单测；处理或因环境仍失败的包装器测试。不要提交。

### P1：本机解释器包装器测试环境失败

- 唯一未通过单测见 §4.2。包装器 `scripts/ssdctl.sh --python` 要输出“对调用它的当前 shell 可执行”的解释器；本机默认 `bash` 是 WSL，`--python` 测试拿到的是 WSL 侧的 `Access is denied`。之前显式用 Git Bash 并设 `SSDCTL_PYTHON` 跑门禁可用。不要为了消灭失败而放宽测试或硬编码机器路径；如果用户要求处理，先分清楚是 WSL 启动权限、测试隔离还是包装器探测缺陷。

### P2：真实端到端验证尚未做

- `WORKFLOW.md §9.2` 的最小 Pilot（一个真实外部代码仓 + 一条真实需求，走 A 规格生产 → B DSH 事务授权/任务尝试/验收 → C 外部分支 TDD/CI/人工合并/凭外部事实推进 Implemented，再显式 close 并回读）没有开始。模板仓只有两份示例规格链，不能证明软件工厂闭环。
- `WORKFLOW.md §9.1/§9.3` 的边界与优先级仍适用：资格不是文件系统隔离，写集检查只是保守声明比较，accept 不自动跑测试/CI，账本追加不是跨机事务；先 Pilot、再外部仓 Agent Contract、再宿主强制（worktree/最小权限/候选 SHA），最后才谈 scheduler。

## 6. 接手后建议的阅读与起步

1. 读 `AGENTS.md`、`WORKFLOW.md`；后者先读新模型部分（§1、§2、§5–§9），但牢记 §5 的 Plan 矛盾。
2. 读 `task/README.md`、`transaction/README.md`、`schema/task.md`、`schema/transaction.md`；看 `scripts/lib/taskboard.py`、`scripts/lib/transactions.py` 及 `scripts/tests/test_taskboard.py`、`test_transactions.py` 了解已验证行为。
3. 用 §4.2 命令重跑基线，确认工作区状态后再说。
4. 如果是新窗口：先向用户确认目标。若只是问现状，报告“事务/任务改造已落地未提交、Plan 退层未授权未做、测试 279/280 有效通过且 1 个环境失败”。若用户说继续 / 开始 Plan 退层，才启动 P0；先问清 §5 中旧 Plan 样例与 per-Change 判据怎么处理，再改代码。不要以本文代替用户的明确授权。

## 7. 本交接的生成与边界

- 本文位于仓根 `HANDOFF.md`，是新建的交接说明，不是规格层制品，不计入 `prd-stats`，也不应被当作新的规则来源。
- 生成时没有改任何状态、账本、规格模板或源码；校验数字来自交接前最后一次实跑。接手后先重跑并相信工具回读。
