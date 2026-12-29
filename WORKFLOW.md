# SSD-Template 工作契约

> 本文是 SSD-Template 的过程真源：定义规格如何变更、工作如何由事务授权和收口、任务如何执行与验收，以及规格、事务、任务和外部事实各自的权威。
>
> **Process should be deterministic; Agent execution can be autonomous.** 规则和资格必须确定、可重算；Agent 可以自主实现与验证，但不得发明流程、绕过判据或手改状态。本文只定义“谁决定、谁执行、证据在哪里”；模板、判据、命令和脚本明细各有唯一落点，见 §1.3。

## 1. 定位与权威

### 1.1 三层职责

| 层 | 承担者 | 负责 | 产物 / 事实 |
|---|---|---|---|
| **过程层** | SSD-Template | 规格、判据、事务记录、任务定义、事件校验 | 规格与模板、`schema/criteria.json`、`transaction/`、`task/`、append-only 任务事件账本、`ssdctl` 输出 |
| **执行层** | DeepSeek Harness（可替换） | Coordinator 组织工作；专职 Agent 设计、实现、测试和复核 | 候选 SHA、差异、复核结论与汇报 |
| **工程层** | 外部代码仓与工程系统 | Branch / Worktree、TDD、CI、PR、Merge、Release | Git 历史、测试输出、PR 与合并事实 |

任务板、Issue Tracker、聊天只可触发或展示，不判定规格 `Ready`，不替代扫描谓词，不保存或直接修改状态。

### 1.2 仓库与非职责

本仓是**规格仓库**，不写业务代码、不运行工程层的 TDD / CI / 发布，也不启动 Worker、常驻轮询、提供任务板 CRUD 或权限沙箱。DSH 是当前执行示例，不是流程依赖。

### 1.3 真源索引

| 事实 | 唯一落点 |
|---|---|
| 流程、状态、资格、协作边界 | 本文 |
| 仓库拓扑、跨仓引用、基线、证据锚点、仓库操作 | [AGENTS.md](AGENTS.md) |
| 机器判据与 blocking 阈值 | [schema/criteria.json](schema/criteria.json) |
| 制品格式与字段 | `schema/**` |
| 事务记录、任务记录、生命周期与事件 | [transaction/README.md](transaction/README.md)、[task/README.md](task/README.md)、各自 schema |
| CLI 子命令、参数与调用形态 | [AGENTS.md §3.6](AGENTS.md#36-调用示例) |
| 脚本职责、退出码与门禁清单 | [scripts/README.md](scripts/README.md) |
| 可执行工作方法 | `.agents/skills/<name>/SKILL.md` |

## 2. 整体事务模型

**事务（transaction）是围绕一次外部往返的控制记录。** 外部输入以 `in` 进入，系统以 `out` 答复、说明等待、授权任务或收口。一个事务有稳定的 `{YYYY-MM-DD}-{name}` 标识，记录是 `transaction/{id}-{NN}-{in|out}.md`，只追加、不改写、不删除，两侧共用序号。记录可写方向、类型、带时区时间、回复、已存在制品的引用、任务或关闭结果；同一事务的类型和字段约束见 [transaction/README.md](transaction/README.md)。

| 对象 | 位置 | 回答什么 | 自己的状态轴 |
|---|---|---|---|
| 事务记录 | `transaction/` | 外部与系统之间发生过什么、工作何时获授权 | `Open / Pending / Progressing / Withdrawing / Closed` |
| 任务 | `task/{transaction-id}/T-{名称}.md` + 事件账本 | 本次要交付什么、由谁尝试、证据与验收是什么 | 任务 `Open / Done / Dropped`；每次尝试另有状态 |
| PRD | `prd/{YYYY-MM-DD}/{topic}.md` | 为什么改、期望行为与验收承诺 | `Draft / Ready / Implemented / Deprecated` |
| Tech Design | `tech_design/{YYYY-MM-DD}-{topic}/` | 基于什么现状、采用什么设计、守哪些契约、要验证什么 | 同上 |
| 可选 Test Case | `test_cases/{YYYY-MM-DD}/{topic}.md` | 额外的黑盒验收用例，不是 Unit_Test 的默认落点 | 独立，不参与规格成对联动 |
| 工程事实 | 外部代码仓、CI、代码托管平台 | 实际改了什么、如何运行、是否被人合并 | 由该工程系统决定 |

### 2.1 事务是控制面，不是规格或任务状态机

```mermaid
flowchart TB
    IN["外部输入<br/>需求 / 反馈 / 撤回"] -->|"in"| TX[("事务追加记录<br/>状态 = 最新记录")]
    TX -->|"out/reply · out/need-info<br/>答复或等待外部"| BACK["对外输出或 Pending"]
    TX -->|"out/close<br/>回复结果并收口"| CLOSED["本次往返 Closed"]
    TX -. "需要时触发修订<br/>非自动调用" .-> SPEC["PRD / Tech Design<br/>独立生命周期与复审"]
    SPEC -. "提供已就绪的<br/>AC / S、KD / V-n" .-> TASK["任务定义 + 事件账本<br/>任务与尝试状态"]
    TX -->|"dispatch / continue<br/>纳入任务授权"| TASK
    TASK -->|"按外部仓规则实现并取证<br/>证据引用写回任务事件"| ENG["外部代码仓与工程系统<br/>分支 / 单元测试 / 候选 SHA<br/>人工审查与合并"]
    ENG -. "PR merged 等外部事实<br/>advance --external" .-> SPEC
    classDef tx fill:#fff3cd,stroke:#9a6700,stroke-width:2px;
    classDef spec fill:#e7f1ff,stroke:#0969da;
    classDef work fill:#f6f8fa,stroke:#57606a;
    classDef ext fill:#dafbe1,stroke:#1a7f37;
    class TX,BACK,CLOSED tx;
    class SPEC spec;
    class TASK work;
    class IN,ENG ext;
```

读图：实线是记录、授权或事实方向，虚线表示触发或提供依据，均不表示 `ssdctl` 自动派工、运行测试、验收或合并。一个事务可关联多个任务；一个任务只属于事务目录指定的那一个事务。规格是仓级依据，不隶属于某个事务，可服务多轮工作；事务记录只引用已存在的制品，不承载规格状态。**事务 `Closed`、任务 `Done`、规格 `Implemented`、PR 已合并分别由不同事实产生，任一个都不会自动推出另一个。** 任务的 `写集` 只声明 SSD 本仓的计划修改范围；外部仓实现遵循该仓 `AGENTS.md` 与宿主授权，不由该字段授权或约束。

### 2.2 五态只由最新一条记录决定

| 最新记录 | 事务状态 | 含义 |
|---|---|---|
| 普通 `in/request`、`in/feedback`（不在 `Withdrawing` 中） | `Open` | 已受理，等待系统处理；`Closed` 后也由此重新打开 |
| `out/reply`、`out/need-info` | `Pending` | 系统已答复或要求补充，当前等待外部 |
| `out/dispatch`、`out/continue` | `Progressing` | 最新系统动作是授权任务；不表示任务正在运行，更不表示已完成 |
| `in/withdraw` | `Withdrawing` | 外部要求撤回；停止新增任务授权，只待结清既有工作并撤回收口 |
| `out/close` | `Closed` | 本次往返已收口，结果取 `结果` 字段 |

首条记录必须是 `in/request` 或 `in/feedback`。除 `Withdrawing` 外，同态重复合法；`out` 的 `回复` 指向同事务更早记录，不要求 in/out 成对。迁移如下（激活态的普通 `in` 和同态重复不逐条画出）：

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Open: 首条 in/request 或 in/feedback
    Open --> Pending: out/reply 或 out/need-info
    Open --> Progressing: out/dispatch 或 out/continue
    Open --> Withdrawing: in/withdraw
    Open --> Closed: out/close
    Pending --> Open: 普通 in/request 或 in/feedback
    Pending --> Progressing: out/dispatch 或 out/continue
    Pending --> Withdrawing: in/withdraw
    Pending --> Closed: out/close
    Progressing --> Open: 普通 in/request 或 in/feedback
    Progressing --> Pending: out/reply 或 out/need-info
    Progressing --> Withdrawing: in/withdraw
    Progressing --> Closed: out/close
    Withdrawing --> Closed: out/close，结果为 withdrawn
    Closed --> Open: 普通 in/request 或 in/feedback
```

- **授权只从 `dispatch` / `continue` 来。** 它们至少引用一个任务，任务必须存在、属于本事务且未 `Done` / `Dropped`；新纳入任务的未完成依赖须属同事务，且已授权或同时纳入本批。普通 `in`、`reply`、`need-info` 都不授权，其他记录带任务字段会被拒绝；`Withdrawing`、`Closed` 不授权。任务执行、验收或 PR 合并后事务仍显示 `Progressing`，直到系统显式追加下一条记录。
- **事务的两条边界规则。** 其一，`close` 前本事务至今关联的全部任务必须已 `Done` 或 `Dropped`；从未派发任务则可直接关闭，要等外部答复用 `Pending`。其二，进入 `Withdrawing` 后只可追加 `out/close --outcome withdrawn`；既有任务仍须通过任务事件验收或 `drop` 结清。`Closed` 只能由新的普通 `in` 重开，旧记录与终态任务不重写、不复用；重开后的未终态任务须再次获得派发授权才能继续。
- **关闭是收口的记账动作，不是新的决策关卡。** 最后一笔任务验收（或确认无需再工作）与 `out/close` 属于同一个收口回合；条件满足就记录结果，不另等一个“是否关闭”的决定。当前由 Coordinator 显式追加，`accept` 不会自动代写。若还要等外部决定，应写 `reply` / `need-info` 保持 `Pending`，不能以 `Closed` 伪装完成。

产物与格式约束：仅 PRD、Tech Design 两层持有规格生命周期。`topic` 为小写字母、数字和中划线（`^[a-z0-9]+(-[a-z0-9]+)*$`）；Tech Design 目录带日期前缀，默认 v4 四文件（`README.md`、`ards.md`、`apis.md`、`data-model.md`），v3 仅存量或显式 opt-in；层根只允许 `README.md`、`_index.md`。可选目录或文件不存在即跳过，由项目显式启用的能力才承担维护义务。多仓项目在 AGENTS.md §1.1 登记仓库，跨仓引用写 `{标识}/{路径}`；实现进度不写回规格目录。

## 3. 工作流与 skills

**按变化推进，不按阶段例行造文档。** Coordinator 消费工具返回的事实，组织下面五件事；单独的小事务可以合并执行动作，但规则和记录不能省略。

1. **受理与覆盖判断**：外部输入先追加事务 `in`。先读当前已就绪 PRD / TD 与代码基线：现有期望和契约已覆盖输入，就直接进入任务安排，不重新产出一套规格；只有验收承诺变化才写 PRD，只有设计、接口或技术契约变化才写 TD。由仓内 `to-prd`、`to-tech-design` 产出或修订 `Draft`，校验后由 `ssdctl advance` 判定 `Ready`。规划中发现任务需要新义务，回到 PRD 或 TD 批准，不能只写进任务。
2. **形成任务并授权**：把已批准的变化切成可独立交付、可验证的任务，写清目的、来源、输入、产出、完成条件、依赖和写集；说明为什么并行或先后，不新建 Plan 规范或状态块。任务从本事务目的和上游规格提炼，不复制第二套需求。只有事务 `dispatch` / `continue` 能纳入授权。
3. **执行与取证**：执行者只在可派且已授权时 `claim`，开始一次有编号的尝试；在外部代码仓实现、运行检查并 `submit` 证据。需要返工就 `reject` 后新建尝试，不回滚或改写旧尝试。
4. **按风险验证**：Coordinator 先核验候选 SHA、差异与实跑证据；只有风险需要时才派 Reviewer 只读复核或 Tester 独立实跑，不把全员流水线作为每个改动的固定关卡。TD 的 `V-n` 必须由实际执行观察；`validate-spec` 适合交互式改稿，自主流水线和 CI 可直接调用 `ssdctl`。
5. **交付与收口**：仅有权的验收者 `accept` 才能让任务 `Done`；`abandon` 放弃未提交尝试，`drop` 丢弃 `Open` 任务并取消未结束尝试。任务被验收只表示成果可用，不代表 PR 已合并或事务已关闭。人工合并等外部事实到达后按 §5 推进规格；本事务无需再做时，在同一收口回合显式 `out/close`，仍等外部则以 `Pending` 记录。

### 3.1 主要元素的时序视图

下面五图把主要元素放回时间轴。纵轴自上而下是因果顺序，不表示固定工期；实际时刻以制品状态时间、事务与任务事件的 `at`、外部仓提交 / CI / PR 记录为准。`->>` 是动作或交接，`-->>` 是回传、回读或外部事实，`alt` 是分支，`opt` 是按需，`loop` 是反复。参与者是逻辑职责，可由同一主体承担；仓内没有常驻循环，新一轮由外部输入、外部事实到达或人工继续触发。图是规则视图，不表示 `ssdctl` 会自动派工、运行测试、验收、提交或合并。

**① 会话轮次：Coordinator 驱动一轮协作**

```mermaid
sequenceDiagram
    participant U as 用户 / 外部输入方
    participant C as Coordinator
    participant S as SSD 制品与账本
    participant W as 执行 lane
    participant G as 外部工程系统
    U->>C: 需求、反馈或继续意图
    C->>S: 读 gate、transaction scan、task scan、task brief
    S-->>C: 实际状态、授权、可派项与 reasons
    alt 有 dispatchable 项
        C->>W: 派 task brief、外仓约束、验收条件与证据要求
        W->>G: 在独立分支或 Worktree 实现并运行检查
        G-->>W: 候选提交、测试与 CI 实物
        W-->>C: 单向汇报候选 SHA、证据或阻塞；不替自己验收
        C->>S: 核验同一 SHA；按风险请 Reviewer 或 Tester
        alt 验收通过
            C->>S: task accept，附验收证据
        else 证据不足或返工
            C->>S: task reject，附原因；任务仍 Open，可重派
        end
    else 暂无可派项
        Note over C: 补规格、任务或授权，或等外部条件；不派不可派项
    end
    S-->>C: 分别回读任务、事务与规格状态
    C-->>U: 本轮已完成与已验证、未决阻塞、需人的决定
```

**② 规格变化：只生产或修订受影响的部分**

```mermaid
sequenceDiagram
    participant H as 外部输入方
    participant C as Coordinator
    participant A as 规格作者 agent
    participant V as ssdctl 校验与推进
    participant P as PRD
    participant T as Tech Design
    H->>C: 提供需求或反馈
    C->>P: 读现有 Ready PRD 的 AC / S 与范围
    C->>T: 读现有 Ready TD 的 KD、契约、场景与 V-n
    alt 现有规格已覆盖
        Note over C,A: 不重产规格，直接进入计划阶段
    else 承诺或契约需变化
        opt 验收承诺改变
            A->>P: to-prd 修订或产出 Draft
            loop 直到阻断缺口消除
                A->>V: gate / validate-spec
                V-->>A: 具名缺口或通过
            end
            A->>V: advance --to Ready
            V-->>P: 判据与上游满足后，机器写 Ready 与复审块
        end
    end
    opt PRD 变化需 TD 承接，或设计 / 契约自身需变
        A->>T: to-tech-design 产出或修订 Draft
        A->>V: 校验并 advance --to Ready
        V-->>T: 满足判据才写 Ready，否则阻断并指名原因
    end
    Note over P,T: Ready 只表示可执行，不代表已实现；重新 Ready 后重做受影响任务
```

**③ 计划阶段：从已就绪规格到已授权任务**

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant P as PRD
    participant T as Tech Design
    participant E as 外部代码仓与工程事实
    participant K as task 定义
    participant V as ssdctl scan 与 transaction
    Note over C,K: 计划是执行安排，不是规格层
    C->>P: 读 Ready 的 AC / S 与范围
    C->>T: 读 Ready 的 KD、契约、场景映射与 V-n
    C->>E: 核对代码基线、受影响模块、测试入口与仓规则
    E-->>C: 带证据的现状事实
    C->>C: 按可独立交付和验证切分，定依赖、并行候选与完成证据
    C->>C: 发现未批准的新义务？先修订 PRD / TD 并重走判据
    C->>K: 写目的、来源、输入、产出、完成条件、依赖、写集
    Note over K: 无状态；首次事件后冻结
    C->>V: out/dispatch 或 out/continue 引用本事务任务
    V-->>C: 事务 Progressing，被引用任务获授权
    C->>V: task scan --json
    V-->>C: dispatchable 与逐项 reasons
    alt 暂不可派
        Note over C: 按原因补条件或等释放；不绕过 scan 派工
    else 可派
        C->>C: 生成 task brief，交给执行时序
    end
```

**④ 任务管理：领取、提交、验收与退回重试**

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant W as 执行者
    participant L as ssdctl / 任务事件账本
    participant E as 外部仓与证据
    C->>L: task scan --json
    L-->>C: 可派项或逐项 reasons
    alt 已授权且可派
        C->>W: task brief、外仓约束、验收条件与证据要求
        W->>L: task claim
        Note over L: 锁内重算同一谓词；不满足零写入
        L-->>W: 新建 Running 尝试 n；任务仍 Open
        W->>E: 按授权实现并运行检查，保留候选 SHA 与结果
        E-->>W: 候选提交、测试、CI、日志
        W->>L: task submit，附 evidence 引用
        L-->>C: 尝试 n Submitted；任务仍 Open，显示 Reviewing
        C->>E: 独立核验同一 SHA 与证据；按风险请 Reviewer 或 Tester
        alt 证据充分且验收者获授权
            C->>L: task accept，附 evidence
            L-->>C: 尝试 n Accepted，任务 Done；释放写集占用
        else 证据不足或不合格
            C->>L: task reject，附 reason
            L-->>C: 尝试 n Rejected；任务仍 Open；释放写集占用
            opt 任务仍需继续
                W->>L: 重新确认可派后 task claim
                L-->>W: 新建 Running 尝试 n+1，旧记录保留
            end
        end
    else 不可派
        Note over C: 不试探性 claim；按 reasons 补条件或等释放
    end
    C->>L: 关联任务均终态后，同一收口回合追加 out/close
    Note over C,L: Done / Closed 不等于 PR 已合并或规格 Implemented
```

**⑤ Unit_Test 与交付证据：从验证期望到 Implemented**

```mermaid
sequenceDiagram
    participant S as 规格制品 PRD / TD
    participant C as Coordinator
    participant D as Developer
    participant X as 外部仓测试与 CI
    participant I as Reviewer / Tester
    participant H as 人工审查与合并
    S-->>C: TD Ready 声明 V-n（要验证的行为与可观察结果）
    C->>D: 派工：承担的 V-n、完成条件、外仓约束与证据要求
    Note over D,X: 单元测试与实现均在外部仓，属工程交付，不新增规格层
    D->>X: 按该仓规则先写或更新缺口测试并运行到失败
    X-->>D: 失败结果证明测试能观察目标缺口
    D->>X: 实现到绿、重构、补边界与回归，运行覆盖 V-n 的检查
    X-->>D: 命令、退出码、日志与候选 SHA
    D-->>C: 单向汇报候选 SHA、差异、实跑证据与阻塞；合并归人
    opt 按风险启用独立验证
        C->>I: 绑定同一候选 SHA 与需求
        alt Reviewer
            I->>X: 只读复核代码、差异与已有证据
            X-->>I: 静态发现、严重级别、未覆盖面
        else Tester
            I->>X: 独立推导并实跑；必要时按外仓规则补回归
            X-->>I: 实跑证据、缺陷、未覆盖面
        end
        I-->>C: 独立结论；不签自己的交付，不替实现者验收
    end
    alt V-n 未实跑、失败，或证据属于旧 SHA
        C->>D: 退回修正或 reject；新候选重跑受影响检查并取证
    else V-n 均有可核查结果且证据充分
        C->>C: task accept，任务 Done；仅表示成果被验收
        H->>X: 人工审查 PR、代码、CI 与证据
        opt 人工决定且平台确认合并
            X-->>C: PR URL、合并提交等外部事实
            C->>S: advance --external 推进 Implemented
        end
    end
```

**测试的归属：** `V-n` 是 Tech Design 的验证期望，可由单元测试、集成、端到端或人工检查观察；单元测试是外部代码仓中的工程交付与证据，不是另一个规范。`test_cases/` 是独立的可选黑盒制品，不参与 PRD/TD 联动。skill 随仓分发在 `.agents/skills/<name>/SKILL.md`；它提供方法，状态推进、任务事件与门禁以 `ssdctl` 为准。

## 4. 内容约束与追溯

- **格式与标识**：按 schema 填写，不留非法占位。PRD 使用 `AC` / `S`；Tech Design 的 `KD` 来自 `ards.md`（v3 为 `decisions.md`），`V-n` 在 TD README「关联验证用例」声明且引用不得悬空；可选 Test Case 的 `TC` 不冒充 `V-n`。
- **场景不漏**：场景映射覆盖 PRD 全部 Given / When / Then，含反向场景 `But`；量化目标写成可验证指标，不用“较快”“合理”代替。
- **验证必须实际执行**：`V-n` 写明行为与可观察结果；在外部仓或约定环境运行，把命令、结果和证据位置写入提交 / 验收事件。未运行只能标待验证，不勾选或手写进度替代；也不把 TD 状态改成 `Implemented` 冒充运行证据。
- **任务只写交付定义**：不贴完整实现；目的、输入、产出、完成条件、依赖与写集按 `schema/task.md`，实际代码与工程证据留在外部仓和任务事件。`写集` 只登记 SSD 侧计划修改的仓内路径，不代替外部仓规则或宿主权限。
- **引用可定位**：TD 引用 PRD 写 `../../prd/{date}/{topic}.md`，PRD 关联未来 TD 写 `tech_design/{date}-{topic}/`。跨仓引用带仓库标识与顶层目录；代码现状用 `{标识}@{短SHA}:{路径}#L{行号}`，设计意图无需此形式。无代码仓项目可引用仓内文档。

## 5. 规格状态与复审

规格状态只有 `Draft / Ready / Implemented / Deprecated`，不存在 `Implementing`；分支、PR、CI 属于外部工程系统。

| 目标状态 | 进入条件与写入依据 |
|---|---|
| `Draft` | 产出者写文件并通过该层格式校验；后三行状态字段可缺省，不经 `advance`。 |
| `Ready` | 全部 `blocking:true` 判据通过且上游就绪；失败的非阻断项在复审段具名；依据 `criteria:`，由 `advance` 写入。 |
| `Implemented` | PR merged 或其他可核查外部事实齐备；依据 `external:`。同主题 PRD 与 TD 同时存在时按下图成对原子推进，不得只写一份；已是 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 同伴阻断。只有 PRD、没有同主题 TD 时允许单独推进该 PRD。Test Case 不参与。 |
| `Deprecated` | 外部废弃事实齐备；依据只能是 `external:`。引用它且存续的下游 TD / Test Case 按契约级联，不存在的可选制品不要求补建。 |

`--to` 不含 `Draft`。**只有 `advance` 写状态**：agent 的权限天花板是 `Ready`，`Implemented` 只认外部事实；失败或 `--dry-run` 零写入。人工介入只有两种入口：用事务 `in` 写入需求、反馈或撤回，或在复审段署名后运行同一条 `advance`；没有独立实时决定通道。

同主题 PRD 与 TD 的 `Implemented` 联动（仅针对这对规格）：

```mermaid
flowchart TB
    START["目标通过推进校验且外部事实齐备<br/>对尚未 Implemented 的规格执行 advance --to Implemented --external ..."] --> HAS{"同主题 PRD 与 Tech Design<br/>是否同时存在？"}
    HAS -- "否：只有 PRD" --> SOLO["单独推进该 PRD → Implemented"]
    HAS -- "是" --> PEER{"同伴当前状态"}
    PEER -- "Ready" --> TOGETHER["本次一起写入目标与同伴<br/>两份都成为 Implemented"]
    PEER -- "Implemented" --> ONLY["只推进目标这一份<br/>已是 Implemented 的同伴不改写"]
    PEER -- "Draft 或 Deprecated" --> REFUSE["阻断推进，零写入"]
```

状态块四行由机器维护（`Draft` 时后三行可省）：`状态`、`状态主体`、`状态时间`、`状态依据`；复审段必填 `评审人`、`评审日期`、`评审结论`、`评审方式`，可为非阻断缺口追加具名 `已知问题`。字段与取值按 schema，复审块非空时 `advance` 原样保留，非阻断失败项须在复审段出现判据 id；推进后用 `verify` 回读。

`human:` 前缀与人工 handle 只能由人自己写；agent 只署 `agent:<id>`，不得代填人名称“人工介入”。状态 `--actor` 只接受 `agent:<id>`，外部依据可由 `--external <ref>` 或正文 `external:` 提供。留痕 = 制品状态块 + 复审块 + Git 历史。

## 6. 门禁与执行

### 6.1 唯一入口与退出码

机器能力统一经 `bash scripts/ssdctl.sh <子命令>` 调用真实 Python 执行 `scripts/ssdctl.py`；只依赖 Python 3 标准库。退出码 `0` 通过，`1` 违规或业务校验失败，`2` 用法、环境或内部错误；判据文件缺失一律 `2`，不静默放行。验证命令在同一 shell 取解释器：

```bash
PY="$(bash scripts/ssdctl.sh --python)"
"$PY" -m unittest discover -s scripts/tests -t scripts/tests
```

### 6.2 校验范围与失败处理

- **按最后改动执行，不按阶段重复全套。** 编辑中用受影响范围的校验；最后一次改动后，对同一最终候选跑一次相关 `gate` / `validate-spec`。提交前在内容未再改变的最终候选上跑 `gate`、`scan --check` 与完整测试。只有输入或候选改变才重跑受影响检查；独立 Review / Test 按风险启用。CI 必须检查门禁输出非空且无失败哨兵，不能把无输出当通过。
- `gate` 聚合强制门禁、仓库层与制品判据；`scan --check` 负责跨制品一致性；`check-transactions.py`、`check-tasks.py` 已包含在 `gate`。脚本清单只在 [scripts/README.md](scripts/README.md)。
- exit `1` 修真实问题，不得改门禁、删判据、伪造输出；exit `2` 修命令或环境。报告失败保留原始信息与退出码。可选目录不存在即跳过；目录存在却无制品是 warning、exit `0`。下游可暂缺，有下游无上游违规。
- `sync-stats.py` 从状态块再生 README 统计，`sync-test-index.py` 再生用例索引；派生区块禁止手改。结构合规不等于 `Ready`，推进只看 `schema/criteria.json` 与 `advance`。

### 6.3 执行时的写入边界

- 规格状态只由 `advance` 写；任务状态只由 `.swarm/runtime/task-events.jsonl` 的追加事件派生；任务文件永不写状态。agent 不手改状态块、复审块、账本或派生区块，不用别的脚本绕过。
- 规格写入采用同目录临时文件 + 原子替换，写前重读决策输入，漂移则拒绝、exit 1、零写入并指名漂移项。
- 任务事件在 `.swarm/runtime/task-events.lock` 内重读并回放全部定义与账本，校验后以 `O_APPEND` 追加一条 JSON，任何失败零写入。历史行不可改；事件绑定任务内容摘要，执行后改任务文件会使回放报错、阻塞后续追加，须停止并人工处理，不得重写账本或定义。
- 这些机制防止并发覆盖和陈旧写入，不是授权边界；写权限由宿主工具执行，见 §9.1。

## 7. 事务、任务与执行边界

### 7.1 规格层资格

规格层调度只读 `scan --json`：可推进谓词为 `state_ok`、`not_deprecated`、`labels_ok`、`upstream_ready`、`layer_resolved` 的合取；每个 `false` 带原因，编排层不得另算。任务板只能触发一次 `advance` 尝试，其字段不是资格。

### 7.2 任务记录与生命周期

**任务定义**含 `事务`、`来源`、`目的`、`输入`、`产出`、`完成条件`（必填）及 `依赖`、`写集`（可选）。`来源` 必须存在；输入尚不存在时须由同事务存续（非 `Dropped`）任务声明为产出；同一 SSD 仓内路径同时只能由一个存续（`Open` / `Done`）任务声明为产出，`Dropped` 释放占用；依赖仅指向同事务任务且不能成环；`写集` 只接受 SSD 本仓相对路径或通配，不得含 `transaction/`、`.swarm/`，不解析外部仓路径。定义在第一次事件后冻结，内容摘要写入每条事件。语法与完整字段见 [task/README.md](task/README.md)、[schema/task.md](schema/task.md)。

**事件账本** `.swarm/runtime/task-events.jsonl` 是唯一任务状态来源：每条为带连续 `seq` 的 JSON，含 `at`、`event`、`task`、`actor`、`definition` 指纹及必需的 `attempt` / `evidence` / `reason`。任务定义状态只有 `Open → Done | Dropped`；没有手改的 Todo / Doing / Blocked 状态格。

| 事件 | 前置条件 | 结果 |
|---|---|---|
| `claim` | 任务 `Open`、无未结束尝试、非阻塞、已授权、依赖 `Done`、输入就绪、无写集冲突 | 新建 `Running` 尝试 `#n`，记 actor 与时间 |
| `submit` | 当前尝试 `Running`；必填 `--evidence` | 尝试 `Submitted`，任务仍 `Open`，继续占用声明的 SSD 写集 |
| `accept` | 当前尝试 `Submitted`；必填 `--evidence` | 尝试 `Accepted`，任务 `Done` |
| `reject` | 当前尝试 `Submitted`；必填 `--reason` | 尝试 `Rejected`，任务仍 `Open`，可重新 `claim` 为 `#n+1` |
| `abandon` | 当前尝试 `Running`；必填 `--reason` | 尝试 `Abandoned`，任务仍 `Open`，可重试 |
| `drop` | 任务 `Open`；必填 `--reason` | 任务 `Dropped`；进行中的 `Running` / `Submitted` 尝试记 `Cancelled` |
| `block` | 任务 `Open` 且未阻塞；必填 `--reason` | 登记阻塞，不改变任务或尝试状态，可阻止下一次 claim |
| `unblock` | 当前有阻塞；必填 `--evidence` | 解除阻塞，不修改尝试 |

任务与尝试是两条独立状态轴，均只向前结束：任务 `Open → Done | Dropped`；每次 `claim` 新建尝试 `n`，其 `Running → Submitted → Accepted | Rejected | Cancelled`，或从 `Running → Abandoned | Cancelled`。`Accepted` 使任务 `Done`；`Rejected` / `Abandoned` 只结束本次尝试，任务仍 `Open`，重试须重新 `claim` 为 `n+1`；`drop` 将 `Running` / `Submitted` 尝试记 `Cancelled`，任务同时 `Dropped`。`block` / `unblock` 只登记或解除阻塞，不改变任务或尝试状态。

- `--actor` 必填，形如 `agent:<id>` 或 `human:<name>`，只表示发起者而非额外签名；`--at` 供重放/测试，默认当前带时区时间。事件只能经 `ssdctl task <event>` 追加，非法事件零写入。
- `dispatchable` 由 `task scan --json` 给出：任务 `Open`、无未结束尝试、未阻塞、被可推进事务的 `dispatch` / `continue` 授权、依赖均 `Done`、输入存在或同事务存续产出任务已 `Done`（`Dropped` 不算生产者）、声明的 SSD 写集不与进行中尝试相交（保守前缀 / 通配比较）。`claim` 在追加前重算同一谓词；其余事件由回放校验当前尝试或阻塞状态。
- **产出归属来自回放。** `Open` / `Done` 任务继续占用其 `产出`，其他存续任务不能争用同一路径；`Dropped` 任务释放占用，也不能再为缺失输入提供生产者资格。释放或接管不改写已放弃任务的字节、定义摘要或历史事件；替代任务必须新建并另行取得授权。
- `task scan` / `list` 显示定义状态与派生显示态：`Doing`（有 Running）、`Reviewing`（有 Submitted）、`Blocked`、`Ready`（可派）、`Waiting`（其余）；显示态不存储。`task brief` 确定性渲染定义、状态、原因、尝试与约束；`task verify` 回放一致性并报告默认 24 小时的停滞 `warnings`（`SSD_TASK_STALL_SECONDS` 可覆盖），不催办、不派工。
- **一个阻塞只记在一处。** 依赖、输入、授权、占用、活动尝试等可计算原因只读 `reasons`，不另写阻塞事件；整个往返等待外部答复时只记事务 `out/reply` / `need-info`；只有事务仍可推进其他任务、单独某任务被外部条件卡住且派生谓词无法表达时，才用 `block` / `unblock`。解除后也不保留第二份过期说明。
- 失败尝试不是任务终态；重试新建 attempt，不改写旧记录。`Done` / `Dropped` 后不能 claim 或 drop。无自动恢复、重试或常驻调度器。**Done 的边界**：只表示某次尝试被验收；证据是否充分由有权限的验收者判断并写入 `evidence`，工具不校验外部 CI 或人工检查，不证明 PR 已合并或规格已 `Implemented`。

### 7.3 DSH 协作与角色边界

DSH Coordinator 是执行入口和用户接口：消费扫描与 `brief`，选择角色，在授权事务内派工，核验证据后记 `accept` / `reject`，推动外部事实对应的规格推进。任务板与聊天不能替代记录。

| 角色 | 职责 | 不得越界 |
|---|---|---|
| **Coordinator** | 明确验收条件；管理事务与任务定义；派可派项；核验证据后记录处置 | 不另算资格、不手改账本、不把自述当验收 |
| **Developer** | 在授权工作范围和外部仓规则内实现并运行检查，交付候选 SHA、差异与实跑证据后 `submit` | 不把 SSD 写集当外部源码写权限，不自授最终验收，不合并 PR |
| **Reviewer** | 只读复核同一候选 SHA 的代码、差异与已有证据，报告发现、严重级别与未覆盖面 | 不改文件、不代修、不运行验证，不签自己的交付 |
| **Tester** | 由需求独立推导验证并实跑；必要时按授权范围和外部仓规则补回归测试，报告证据与缺陷 | 不修改实现掩盖失败，不签自己的清单 |

角色 Preset 决定 Agent 如何工作，任务书决定本轮做什么，任务状态只由事件写入。按风险选用角色，不强迫每个变更走全员流水线。独立 worktree、最小权限、工具白名单与候选 SHA 绑定由宿主配置；默认继承的全局工具可能使“只读角色”仍可写，不能只靠提示词宣称隔离。

- **R-1 制品路径唯一**：需求依据是已就绪 PRD / TD 与任务定义的 `输入`、`来源`；不得从标题、聊天或任务板补齐需求。缺信息就报告。
- **R-2 只派可派项**：只有扫描为 `dispatchable=true` 的规格或任务可派；汇报与回读冲突以回读为准。
- **R-3 状态只由机器写**：规格由 `advance`，任务由事件回放；复审块、事件账本不得手改，外部状态面只能触发尝试。
- **R-4 人类决定留在事务与制品**：外部输入先写成事务 `in`；规格决定署名于复审段再跑同一条 `advance`；无独立决定通道。
- **R-5 汇报不是证据**：候选 SHA、差异、测试 / CI 输出与复审制品才是；复核发现须给证据、严重级别和未覆盖面。
- **R-6 单向汇报**：执行 lane 只向 Coordinator 汇报，不直接占用用户会话；并行须隔离工作区。
- **R-7 提交归人**：执行 lane 不执行 `git commit` / `push`，不切分支；提交、合并与发布由人控制。
- **R-8 契约优先**：规格生产、验收 skill 约束产物与判据；通用工程 craft 只提供方法，冲突时以本文、AGENTS.md 与 `schema/**` 为准。
- **R-9 工作范围隔离**：并行 lane 不改他人 SSD 制品或任务定义；不写 `transaction/` 与事件账本。`写集` 只声明 SSD 本仓内计划修改范围，用于活动尝试间的保守冲突比较；外部源码的修改边界由外仓 `AGENTS.md`、任务目的/完成条件与宿主工作区授权决定。写权限与独立工作区由宿主强制，见 §9.1。

## 8. 工程交付与证据

1. 实现只进入外部代码仓的独立分支 / Worktree；真实 TDD、测试、Lint、CI、代码审查和合并执行该仓的 `AGENTS.md`。宿主负责隔离工作区，`ssdctl` 不提供隔离。
2. 每个任务留下认领尝试、提交 / 验收证据和明确结果。Coordinator 核验同一候选 SHA 与证据，按风险由 Reviewer 只读复核或 Tester 独立实跑；实现者不替自己验收。
3. 人工审查合并后，以 PR URL、合并提交等外部事实经 `advance --external` 推进 `Implemented` 并 `verify` 回读；未合并不得凭 agent 宣告进入终态。V 通过与否以实跑证据判定，不用写状态代替。PRD/TD 成对规则见 §5。
4. 事务 `out/close` 在收口回合由系统显式写入，只依据仓内任务终态等事实，不替代 PR 合并或规格推进。

**代码已合并**的权威是 Git / PR 事实；**规格状态**是状态块与复审段；**事务状态**是最新记录；**任务状态**是定义与事件回放；**可派性**是 `task scan --json`。聊天、任务板、CI 绿勾或无证据摘要都不能替代它们。

## 9. 边界与落地路径

### 9.1 已实现能力与已知缺口

仓内已实现 PRD/TD 规格与判据、规格状态机、确定性资格、事务追加与五态派生（`Withdrawing` 仅接受 `out/close` 且结果 `withdrawn`）、任务定义校验、事务授权、append-only 任务事件账本、八类任务事件、按回放状态派生的产出归属、SSD 侧写集冲突检查、停滞提醒与确定性 `brief`；启用范围以 [scripts/README.md](scripts/README.md) 与运行时输出为准。

仍不在仓内或不能保证：

- **资格不是写保护**：手写制品不受谓词阻止；任务 `写集` 只比较 SSD 本仓内的声明级路径/通配，不能证明实际改动范围，不覆盖外部代码仓，也不是文件系统沙箱。并行任务仍需独立 worktree 与最小权限；外部源码修改遵循该仓规则与宿主授权，未列 SSD 写集不等于外部只读。
- **验收不是自动验证**：`accept` 只记录事件与证据，不运行测试、CI 或核验 PR；正确性依赖有权限的验收者。`task verify` 只报告一致性与停滞，不催办。
- **账本不是分布式事务**：单机文件锁 + `O_APPEND`，没有跨主机事务、权限沙箱、自动 Worker 启动、续跑、看板同步或发布。
- 模板仓无业务实现，静态校验不能单独证明端到端闭环；V 是否执行、代码是否合并只能由任务证据与外部工程事实证明。

### 9.2 最小可验证 Pilot

选真实外部代码仓和一条真实需求，依次验证：

- **A 规格**：按变化产出 PRD 与四文件 Tech Design，`gate`、`scan --check` 通过，阻断判据满足至 `Ready`。
- **B 执行**：输入进事务，任务定义经 `dispatch` 授权；Coordinator 按 `task scan` 派可派项，各任务留下尝试与证据，`accept` 后 `Done`。
- **C 交付**：外部仓独立分支完成 TDD、CI 并实跑 TD 的 V，人工审查合并；凭 PR / 合并事实推进 `Implemented`，同一收口回合显式 `close`，以 `verify`、`task verify`、`transaction scan` 回读。

反例至少覆盖：未 `Ready` 上游不能支撑下游就绪或已完成交付；只写 V 清单或“已完成”总结不算验证；未派发不能认领；未 `submit` 不能 `accept`；依赖未完成或写集冲突不能 `claim`；任务未终态不能 `close`；撤回中普通 `in`、非撤回 `out` 和再次撤回均须拒绝，只有 `out/close --outcome withdrawn` 可收口；无 PR 合并事实不能 `Implemented`；同主题 PRD/TD 只推进一份或只写一份不算完成，`Draft` / `Deprecated` 同伴阻断，已 `Implemented` 的同伴不重写；废弃任务后替代任务应能承接原产出路径，而已废弃任务不能再为缺失输入充当生产者；不得恢复已退役的计划层。

### 9.3 后续优先级

1. 先用真实需求走通 Pilot，暴露接口摩擦，不先扩成平台。
2. 补齐外部仓 Agent Contract：在 `AGENTS.md` 写清分支、测试、Lint、提交和证据格式，让任务引用该仓工程门禁。
3. 用回归用例持续守住撤回排他转换与产出归属边界；事件种类合并（如 `dispatch` / `continue`、`abandon` / `reject`）留待实现整理，不靠改文档假定工具已支持。
4. 按需加强宿主强制：独立 worktree、最小权限、候选 SHA 绑定；只有手动轮次成为瓶颈才考虑宿主侧 Scheduler / Reconciler，不把常驻进程塞回仓内。
