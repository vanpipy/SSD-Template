# AGENTS.md

> 在 **规格仓库（spec repo）** 中工作的操作契约。开始前先读本文件、[WORKFLOW.md](WORKFLOW.md)，以及任务对应的 `.agents/skills/<name>/SKILL.md`。
>
> - 流程、状态、判据与任务边界以 `WORKFLOW.md` 为唯一真源；机器判据是 `schema/criteria.json`；命令表的唯一落点是本文件 §3.6；脚本职责与退出码的唯一落点是 [scripts/README.md](scripts/README.md)。
> - **过程确定、执行自主**：agent 可以产出规格、运行门禁并报告证据，但不得手改状态、复审块、任务账本或派生区块，不得绕过判据或冒充人工。
> - 人通过 `ssdctl transaction append --direction in` 写入外部输入，或在 `## 复审 (Review)` 署名接入；规格推进仍走同一条 `advance`。提交、合并与发布始终由人控制。

## 1. 仓库

本仓永远是规格真源，只存规格与过程契约。关联外部代码仓时登记在 §1.1；不关联时表内只保留 A 行，并按 §1.6 写“0 代码仓”声明。原实施计划层已退役，仓内不再生产、引用或校验实施计划制品；工作直接由事务授权并定义在 `task/`。

### 1.1 仓库清单

本表是 §1.2、§1.3、§1.5、§1.6 中仓库映射的唯一数据源；不附检查脚本，缺失仓库按 §1.4 补齐。

| 标识 | 仓库 | Git URL | 本地路径 | 角色 | 主要语言 | 说明 |
|------|------|---------|----------|------|----------|------|
| **A** | (本仓库) | (本仓 remote) | `./` | Wiki / Spec | Markdown | 规格真源，固定为 A |
| **B** | csvfacts | file:///D:/project/ssd-pilot-csvfacts | `/mnt/d/project/ssd-pilot-csvfacts` | Code workspace | Python | P2 外部试点：UTF-8 CSV 导入前检查器 |

每个外部代码仓追加一行：标识用稳定的单字母（`B` / `C` / …），角色为 `Code workspace`；Git URL 和本地路径供 clone 与基线校验使用，必须指向实际本地工作区。禁止把目录名或口语化名称当标识，也不要写“后端仓库”之类的引用名。

### 1.2 跨仓库引用约定

- 本仓内引用写仓内相对路径：`schema/...`、`prd/...`、`tech_design/...`，启用可选测试用例时写 `test_cases/...`。
- 跨仓引用写 `{标识}/{仓内路径}`。`{标识}` 必须严格匹配 §1.1，路径相对于该仓本地路径，并且必须带仓内顶层模块或目录前缀，例如 `{B}/service/...`。
- 不得使用口语化仓库名，不得假设外部仓有 `src/`、`cmd/`、`pkg/`、`internal/` 等目录。跨仓交付与验证边界见 §1.5。

### 1.3 代码仓的本地 AGENTS

| 标识 | AGENTS.md 路径 |
|------|---------------|
| **A** | `./AGENTS.md`（本文件） |
| **B** | `/mnt/d/project/ssd-pilot-csvfacts/AGENTS.md`（本机 WSL Python 可解析的 §1.1 本地路径） |

各代码仓自己的 `AGENTS.md` 定义实现侧门禁（代码、Lint、测试）；§1.3 的路径映射与 §1.1 同步。

### 1.4 工作前补齐仓库（Clone Protocol）

开始 §3 的工作流前，确认 §1.1 的每个仓库都在本地；只使用 `git clone`，不写自定义检查脚本。

1. 核对 A 行：`git remote -v` 必须与 §1.1 的 A 行 Git URL 一致，否则停止并先解决目录错误。
2. 补齐每个非 A 行：`[[ -d <本地路径> ]] || git clone <Git URL> <本地路径>`。表内只有 A 行时跳过本步。
3. 用 `ls -la ..` 确认本地目录布局与 §1.1 对应；引用随后可按 §1.2 启用。

### 1.5 外部代码仓交付与验证

本仓的 PRD 与 Tech Design 描述期望行为、约束与可验证结果；它们不替外部代码仓排任务或保存实现状态。实施边界由事务授权，具体工作定义在 `task/{transaction-id}/T-{名称}.md`，由外部代码仓的本地 `AGENTS.md` 约束分支、实现、测试与提交。

- 多仓任务的目的、完成条件与证据写清涉及的 `{标识}/{路径}`；任务元数据中的 `输入`、`产出`、`依赖`、`写集` 由当前校验器按 SSD 本仓内相对路径处理。`写集` 仅声明 SSD 侧的计划修改范围，不解析外部仓路径，也不授予或限制外部源码的实际写权限；外部仓的修改边界由该仓 `AGENTS.md` 与宿主工作区决定，不按仓另建实施分组。
- TD 的 `V-n` 按业务场景标识期望结果，可横跨多个仓；每个 V 必须在授权任务的执行中实际运行对应检查并提交证据，不能靠静态清单勾选宣称通过。
- 规格状态、任务状态和工程事实分别记账：任务 `Done` 不写回 TD 的 V 表，也不自动把规格改为 `Implemented`。规格 `Implemented` 只凭外部事实：同主题 PRD 与 Tech Design 同时存在时，对其中尚未 `Implemented` 的规格成对原子推进，已 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 的同伴阻断；只有 PRD 而无同主题 TD 时可单独推进该 PRD。可选 Test Case 独立管理。

### 1.6 实现基线

Tech Design 的 `## 实现基线` 记录设计所基于的代码现状快照；固定 6 列，`scripts/check-repo-baseline.py` 按此解析：

```markdown
## 实现基线

| 仓库 | 分支 | SHA | 核对日期 | 核对项 | 状态 |
|------|------|-----|----------|--------|------|
| B | {分支} | {短SHA} | {YYYY-MM-DD} | {核对内容} | ✓ |
```

- 仓库填 §1.1 的标识，脚本据此解析本地路径；SHA 取法见 §1.7；状态只能是 `✓` 一致、`⚠` 不一致或仓库未登记、`○` 不适用或跳过。
- 不一致时更新基线或更新设计，二者必居其一。未登记的仓库记 `⚠` 并跳过存在性校验；脚本不硬编码仓名。
- **0 代码仓项目**：删除表格，只写 `> 不适用: 本项目无关联代码仓`（脚本按 `○` 跳过）。

### 1.7 证据锚点

关于**当前实现状态**的结论必须带可复核锚点，格式为 `{仓库标识}@{短SHA}:{路径}#L{行号}`，例如 `B@a1b2c3d:src/service.ts#L42`。

- 现状断言（已实现、已修复、当前不存在）需要锚点；设计意图、未来计划和规格约定不需要，引用仓内文档路径即可。
- 路径是仓内相对路径，不带 `{标识}/`；必须定位到具体行，不写 `#L?`。短 SHA 用 `git -C <仓库本地路径> rev-parse --short HEAD` 获取。
- 0 代码仓项目改为引用仓内文档路径。`validate-spec` 在复核阶段人工抽查；缺锚点报 `⚠`，但不改变脚本退出码。

## 2. 项目信息

> fork 时填写。模板默认留占位，不在模板仓填业务信息。

| 字段 | 值 |
|------|-----|
| 项目类型 | (待填：业务系统 / 工具 / 平台 / ...) |
| 项目描述 | (待填：一句话说明本仓定位与关联代码仓) |
| 沟通语言 | (待填) |
| 负责人 | (待填) |

本仓只存规格与过程契约，不写业务代码。实施在任务授权范围内的外部代码仓独立分支进行；人工合并 PR 后，`ssdctl advance` 才能依据外部事实写入 `Implemented`。

## 3. 使用方式

### 3.1 工作流

```text
原始需求 → PRD → Tech Design → Ready → 外部代码仓实现与验证
        → 人工审查 / PR merged → 外部事实 → 规格 Implemented
```

- `to-prd` → `to-tech-design` 产出规格；`to-test-cases` 是可选的独立测试用例集，不是必填规格，也不依赖任务或规格进度。
- 有至少一个关联代码仓时进入实现；0 代码仓项目的规格停留在 `Ready`。规格 `Ready` ≠ 代码已实现。
- 工作流、完成判据、状态机与外部事实要求分别见 `WORKFLOW.md` §3、§4、§5、§8。

### 3.2 目录与命名

- `prd/{YYYY-MM-DD}/{topic}.md`；`tech_design/{YYYY-MM-DD}-{topic}/`；可选独立测试用例为 `test_cases/{YYYY-MM-DD}/{topic}.md`（允许 `-smoke` / `-key-points` 后缀）。
- 外部输入与系统输出的追加记录位于 `transaction/{YYYY-MM-DD}-{name}-{NN}-{in|out}.md`；`{YYYY-MM-DD}-{name}` 是稳定事务标识，`NN` 是两方向共用的递增序号（可跳号，不复用）。它不是规格层，格式与五态见 [transaction/README.md](transaction/README.md) 与 [schema/transaction.md](schema/transaction.md)。
- 工作定义位于 `task/{transaction-id}/T-{名称}.md`，只写目的、输入、产出、完成条件、依赖与写集，不写状态；状态由 `.swarm/runtime/task-events.jsonl` 的事件回放派生。格式见 [task/README.md](task/README.md) 与 [schema/task.md](schema/task.md)。
- `topic` 只允许 `^[a-z0-9]+(-[a-z0-9]+)*$`。Tech Design 目录必须带日期前缀；层根只允许 `README.md` 与 `_index.md`。不得新建已退役层的目录、模板、skill 或引用。
- Tech Design 默认 **v4**：`README.md`、`ards.md`、`apis.md`、`data-model.md`。v3 六子文件仅用于存量或显式 opt-in，模板在 `schema/tech_design/` 与 `schema/tech_design/v3/`。
- Tech Design 引用 PRD 写 `../../prd/{date}/{topic}.md`，上游 PRD 关联 Tech Design 写 `tech_design/{date}-{topic}/`；完整追溯、V 用例与实跑证据规则见 `WORKFLOW.md` §4，字段与模板见 `schema/**`。

### 3.3 状态与署名

- 规格状态只有 `Draft` / `Ready` / `Implemented` / `Deprecated`，不得自造；任务与事务状态是另一条轴，见 `WORKFLOW.md` §2 与 §7。不存在 `Implementing` 中间态。
- `Draft` 由产出者写入初始状态块（后三行可省）。`Ready` 只在全部 `blocking:true` 判据通过且上游就绪后由 `ssdctl advance` 写入；失败的非阻断项必须在复审段写明对应判据 id。agent 的权限天花板是 `Ready`，`Implemented` 只依据外部事实。
- 状态推进与复审块只能由 `advance` 代写，不得手改；`--to` 不含 `Draft`，`verify` 回读状态块与复审块是否自洽，`advance --dry-run` 只做推进预演而不写盘。复审块非空时 `advance` 原样保留。PRD 与 Tech Design 的 `Implemented` 只凭对应外部事实：同主题 PRD + TD 同时存在时，成对原子推进其中尚未 `Implemented` 的规格，不得只改一份，已是 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 的同伴阻断推进；只有 PRD 而无同主题 TD 时，单独 PRD 仍可进入 `Implemented`。可选 Test Case 按其独立生命周期处理，不参与联动。`Deprecated` 仅凭 `external:` 依据，并级联到引用它且仍存在的下游 TD / Test Case，缺失的可选制品不补建。
- `human:` 前缀和人工 handle 只能由人自己写；agent 一律署 `agent:<id>`，不得代填人名或伪称“人工介入”。`--actor` 只接受 `agent:<id>`；`--external <ref>` 提供外部依据，也可写在制品正文的 `external:` token 中。状态机与字段全文见 `WORKFLOW.md` §5。

### 3.4 门禁与校验

- 门禁的权威定义在 `schema/**`，blocking 阈值与仓库层判据在 `schema/criteria.json`，脚本职责与门禁清单只在 `scripts/README.md`。交互式改稿优先用 `validate-spec`；本仓自主流水线与 CI 可按 `WORKFLOW.md` §6 直接调用 `ssdctl`。
- `bash scripts/ssdctl.sh gate` 聚合强制门禁与判据，内含 `check-transactions.py` 与 `check-tasks.py`；`scan --check` 检查跨制品一致性；`verify` 复核单个制品；`task verify` 回放任务账本并提醒停滞。退出码决定格式与追溯是否通过，**全部 `✓` 不等于可 `Ready`**；推进只由判据与 `advance` 决定。
- `exit 1` 修真实问题、补证据，不得删判据或改门禁绕过；`exit 2` 修命令或环境。失败时保留原始信息与退出码。
- README 的 `prd-stats` 与用例索引等派生区块由脚本生成，禁止手改。

### 3.5 禁止行为

- 不修改 `schema/**` 模板（除非显式要求更新规范）；不恢复或新建已退役层来承载工作；不遗漏 PRD 场景、反向场景或给定 / 当 / 然后映射；不省略 `tech_design/` 的日期前缀。
- 不手改状态块、复审块、任务事件账本或派生区块；任务文件不含状态格。不绕过 `ssdctl` 追加任务事件或绕过判据推进状态；自主流水线按 `WORKFLOW.md` §6 调用 `ssdctl` 不受此限。
- 不冒充人工：agent 不写 `human:` 前缀、不代填人名、不把评审方式写成“人工介入”；`Implemented` 和 `Deprecated` 只能凭外部事实，不得凭推断写终态。
- 不把规格 `Ready` 当成代码已实现；不把 V 清单或「已完成」报告当成实际执行证据；不以聊天、任务标题或任务板补齐需求；不越出任务目的、完成条件和宿主授权的执行范围，不修改他人 SSD 制品。任务 `写集` 只是 SSD 侧的声明，不把其中的路径当作外部仓写权限，也不把未列写集当作外部只读。
- 不执行 `git commit` / `push` 或切换分支；`commit` skill 只产出提交消息与待执行命令，提交、合并与发布由人控制。

### 3.6 调用示例

skill 定义在 `.agents/skills/<name>/SKILL.md`，front matter 只有 `name` 与 `description`。宿主按会话工作目录的最近 Git 根自动发现时无需安装；不支持的宿主直接读同一文件，支持 slash 命令时可写成 `/to-prd <date>`。`.agents/skills/install.sh` 只是发现兜底：默认安装到用户级 `~/.codex/skills`（可用 `--target` 指定宿主的 skills 根），用户级安装对所有仓生效；需要按仓隔离时保留仓内目录，不做全局安装。

**状态与调度命令**（唯一公开入口为 `bash scripts/ssdctl.sh <子命令>`，它解析真实 Python 并透传 `scripts/ssdctl.py`；退出码 `0` 通过、`1` 业务校验失败、`2` 用法或环境错误）：

```bash
# 调度与校验
bash scripts/ssdctl.sh scan [--json] [--layer L] [--check]
bash scripts/ssdctl.sh criteria <artifact> [--json]
bash scripts/ssdctl.sh criteria --repo [--json]
bash scripts/ssdctl.sh gate [--json]
bash scripts/ssdctl.sh queue <artifact> [--json]
bash scripts/ssdctl.sh verify <artifact>

# 规格状态推进（--to 不含 Draft）
bash scripts/ssdctl.sh advance <artifact> --to <Ready|Implemented|Deprecated> [--actor agent:<id>] [--external <ref>] [--dry-run]

# 任务：定义在 task/{transaction-id}/T-{名称}.md；状态由事件账本回放派生（语义见 WORKFLOW.md §7）
bash scripts/ssdctl.sh task scan [--json]
bash scripts/ssdctl.sh task list [--json]
bash scripts/ssdctl.sh task brief <task-ref> [--json]
bash scripts/ssdctl.sh task verify [--json]
bash scripts/ssdctl.sh task claim|submit|accept|reject|abandon|drop|block|unblock <task-ref> --actor <agent:<id>|human:<name>> [--evidence <ref>|--reason <说明>] [--at <带时区 ISO-8601>]

# 事务：外部输入与系统输出的唯一追加入口；scan 派生五态（语义见 WORKFLOW.md §2）
bash scripts/ssdctl.sh transaction scan [--json]
bash scripts/ssdctl.sh transaction append <YYYY-MM-DD-name> --direction <in|out> --kind <request|feedback|withdraw|reply|need-info|dispatch|continue|close> [--reply-to <record-id>] [--refs <paths>] [--tasks <task-refs>] [--outcome <converted|answered|no-change|rejected|duplicate|withdrawn>] [--text <内容>] [--at <带时区 ISO-8601>]
```

- `advance --dry-run` 只校验不写盘；校验失败不写任何文件。写入采用同目录临时文件 + 原子替换，写前重读决策输入，漂移即拒绝并指名漂移项（`WORKFLOW.md` §6.3）。
- `task` 事件必填 `--actor`；`claim` 不需其他参数；`submit` / `accept` / `unblock` 必填 `--evidence`；`reject` / `abandon` / `drop` / `block` 必填 `--reason`；`--at` 可选。逐事件前置条件与效果见 `WORKFLOW.md` §7.2。
- 任务状态只有 `Open` → `Done`（`accept`）或 `Dropped`（`drop`）；重试产生新 attempt。账本在 `.swarm/runtime/task-events.jsonl`，只能由 `ssdctl task <事件>` 追加，不得手改。`task verify` 校验定义/账本并提醒停滞，不改状态。
- `transaction append` 不带 `--text` 时从标准输入读取正文；只有 `out/close` 写 `--outcome`（`converted` 必须有 `--refs`，`withdrawn` 紧接撤回转 `Withdrawing`）；`--tasks` 只允许 `out/dispatch`、`out/continue`；每条 `out` 必须 `--reply-to` 同事务更早记录。`dispatch` / `continue` 必须至少一个 `--tasks`，全部任务已终态才能 `close`。`transaction/` 与 `task/` 由 `gate` 内置校验，目录不存在则跳过。
- 人工署名写在制品的 `## 复审 (Review)` 段；`--external <ref>` 或正文 `external:` token 是外部事实依据。外部输入由人用 `transaction append --direction in` 写入。历史决定通道已删除。

包装器依次探测 `$SSDCTL_PYTHON`、`python3`、`python`、`py -3` 与 DSH runtime，并逐个自检；都不行时 exit 2。`--python` 输出对当前 shell 可执行的绝对路径（WSL 与 PowerShell / Git Bash 的路径不可互传）。测试：

```bash
PY="$(bash scripts/ssdctl.sh --python)"
"$PY" -m unittest discover -s scripts/tests -t scripts/tests
```

### 3.7 Skill 清单

skill 定义随仓库放在 `.agents/skills/<name>/SKILL.md`；支持约定的宿主自动发现，否则直接读同一批文件。仓内共 7 个：

| # | skill | 作用 |
|---|-------|------|
| 1 | `to-prd` | 外部输入 → PRD |
| 2 | `to-tech-design` | PRD → Tech Design（默认 v4 四子文件） |
| 3 | `validate-spec` | 全量校验与证据锚点抽查（不产出制品） |
| 4 | `to-test-cases` | PRD + TD → 可选独立黑盒用例 |
| 5 | `sync-status` | 规格生命周期编排；状态行仍由 `ssdctl advance` 写 |
| 6 | `to-deep-understand` | 可选辅助：深度理解底座 `deep/` |
| 7 | `commit` | 辅助工具：产出符合仓库约定的 commit message，不执行提交 |

`to-deep-understand` 默认不启用。skill 的 front matter 只保留 `name` 与 `description`；执行细节全在正文。根 README 的统计块由 `scripts/sync-stats.py` 再生，不属于 skill。

### 3.8 快速定位

| 需要什么 | 去哪里找 |
|----------|----------|
| 执行工作流（首选） | `.agents/skills/<name>/SKILL.md` |
| 仓库入口（总览） | [README.md](README.md) |
| 流程、状态、任务派发与 DSH 协作边界 | [WORKFLOW.md](WORKFLOW.md) |
| 仓库操作、跨仓引用、基线、证据锚点 | 本文件 §1 |
| 机器判据与 blocking 阈值 | [schema/criteria.json](schema/criteria.json) |
| PRD / Tech Design / 可选测试用例模板 | [schema/](schema/) |
| 脚本职责、调用形态与退出码 | [scripts/README.md](scripts/README.md) |
| 历史代际 | `git log --all -- <path>` |

脚本明细只在 [scripts/README.md](scripts/README.md) 写一份；本节只做导航。

## 4. 定制与扩展

### A. fork 清单

- 填写 §1.1 仓库清单、§1.3 各代码仓的 `AGENTS.md` 路径，以及 §2 项目信息。
- 改写 `README.md` 的项目自述、样例 / 实例数量与门禁说明；门禁数量引用 `scripts/README.md` §4，不写死。
- 保留 §3 的使用契约与 `WORKFLOW.md`；本仓始终是规格仓，业务代码只在登记的外部代码仓实现。

### B. Evaluator（当前不启用）

只有决策影响 ≥ 3 个 PRD、涉及长期架构（数据库 / 通信协议 / 部署拓扑）或上线前需要独立审计时才考虑启用；方式是引入 sages/gaoyao 5 phase 审计。
