# scripts/ —— 脚本清单的唯一真源

本文件是仓内**脚本清单的唯一真源**:每个脚本的职责、调用形态、退出码、谁调用它、改了它要同步改哪里,只在这里写一份。
其它文档只保留自己角色需要的视图 + 一个指针,不再复制明细:

| 文档 | 保留什么 | 不保留什么 |
|------|---------|-----------|
| `WORKFLOW.md` §6 | **什么时候跑**(动作契约) | 职责 / 调用形态 / 退出码明细 |
| `README.md` | **入口指路**(最常用的几条命令) | 完整脚本清单 |
| `AGENTS.md` §3.8 | **症状 → 文件**导航 | 职责描述 |
| 本文件 | **全部明细** | —— |

> 机器可判定:`scripts/tests/test_scripts_index.py` 守着「索引覆盖磁盘实况」+「三份文档提到的**每一个** `scripts/...` 路径都真实存在、且都被本索引覆盖」。

## 1. 目录结构

```
scripts/
├── README.md                  ← 本文件:脚本清单唯一真源
├── ssdctl.sh                  ← 顶层入口:解释器解析包装器
├── ssdctl.py                  ← 顶层入口:状态 / 调度 / 判据 CLI(唯一真入口)
├── check-md-schema.py         ← 门禁:必填段 + 状态枚举 + 阶段感知
├── check-naming.py            ← 门禁:命名与层结构形状
├── check-repo-baseline.py     ← 门禁:实现基线 6 列快照
├── check-traceability.py      ← 门禁:跨文件引用闭环
├── check-doc-links.py         ← 门禁:Markdown 相对链接死链
├── sync-prd.py                ← 同步:PRD 台账 + 根 README 统计块
├── sync-test-index.py         ← 同步:test_cases/_index.md 再生
├── deep-scan.py               ← 可选层:deep/ 理解底座台账扫描
├── lib/                       ← 库(被 ssdctl.py 与单测 import,自身不单独执行)
│   ├── __init__.py  artifacts.py  brief.py  commands.py  criteria.py
│   └── dispatch.py  ledger.py    paths.py   tasks.py   util.py
├── acceptance/                ← 验收(run-all-gates.sh 是 CI 的门禁入口)
│   ├── a17-e2e.sh  agent-first-acceptance.py  clone-verify.sh
│   └── recheck.sh  run-all-gates.sh
└── tests/                     ← unittest 单测 + 夹具
    ├── _support.py  test_*.py
    └── fixtures/              ← 夹具(1 组,见 §2.7)
```

树里是相对 `scripts/` 的短名;**完整仓库相对路径**(`scripts/...`)见下方分组清单。

**谁负责谁**:`scripts/ssdctl.sh` → `scripts/ssdctl.py` → `scripts/lib/*` 是**唯一一条调用链**(命令 → CLI → 库);
`scripts/check-*.py` 与 `scripts/check-repo-baseline.py` / `scripts/sync-*.py` 是**独立门禁**,只被 `GATE_SCRIPTS` 聚合,不反向依赖库;**唯一例外**:`scripts/check-md-schema.py` 的占位符判定调用判据引擎的公开 API(`scripts/lib/criteria.py` 的 `is_placeholder_token` / `contains_placeholder_token` / `find_placeholder_hits`)—— 因为「模板占位符」这条规则此前在门禁与判据引擎**各有一份实现**,按 §2.2「同一规则只留一份实现」收敛到判据引擎后,门禁改为调用它而不自带第二份正则(例外由仓主登记,见 §2.2 末的同源规则清单);
`scripts/acceptance/*` 与 `scripts/tests/*` 是**验证层**:其中 `scripts/acceptance/run-all-gates.sh` 是 **CI 的门禁入口**(CI 与本地跑同一条命令 ⇒ 门禁清单不可能在两边漂移),其余只验证上面三层。

## 2. 脚本清单

「必跑」列:**是** = 每次提交必跑;**条件** = 按层 / 按条件启用;**—** = 不直接参与门禁。

### 2.1 顶层入口(2)

| 路径 | 职责 | 调用形态 | 退出码 | 谁调用它 | 改了要同步改哪里 | 必跑 |
|------|------|---------|--------|---------|-----------------|------|
| `scripts/ssdctl.sh` | 跨平台入口:把 `scripts/ssdctl.py` 交给一个**真实存在**的 Python 解释器(Windows 的 `python` 可能是 Microsoft Store 占位符,会命中 exit 9009) | `bash scripts/ssdctl.sh <子命令> [参数]`<br>`bash scripts/ssdctl.sh --python`(只打印解析出的解释器**绝对路径**,供调用它的同一 shell 使用) | 透传 `scripts/ssdctl.py` 的 0 / 1 / 2;**找不到任何可用解释器 → 2**(并列出试过的候选,不静默继续) | `.github/workflows/spec-check.yml` 的「门禁」与「判据引擎单元测试」两个步骤、`.agents/skills/to-prd/SKILL.md`、`.agents/skills/validate-spec/SKILL.md`、`scripts/acceptance/recheck.sh`、`scripts/acceptance/clone-verify.sh`、`scripts/tests/test_acceptance_rules.py` | `scripts/ssdctl.py`(被包装的命令)、`AGENTS.md` §3.6 命令形态、`WORKFLOW.md` §6 与 §6.4、`.agents/skills/*`(全部按 `bash scripts/ssdctl.sh` 写) | — |
| `scripts/ssdctl.py` | 仓内机器能力的唯一入口:状态推进 / 调度扫描 / 判据评估 / 门禁聚合 / **任务派发(Change 级)** | **首选**`bash scripts/ssdctl.sh <子命令> [参数]`(解释器解析由包装器负责);本文件是实现,直接调用需自己先解析解释器(见 `scripts/ssdctl.sh --python`)。子命令清单见 `AGENTS.md` §3.6(**只在那里写一份**) | 0 = 通过 / 成功,1 = 违规 / 校验失败,2 = 用法或内部错误(判据文件缺失一律退 2,**绝不静默放行**) | `scripts/ssdctl.sh`(包装)、`scripts/lib/commands.py`(实现)、`.agents/skills/validate-spec/SKILL.md`、`AGENTS.md` §3.6、`WORKFLOW.md` §6 与 §6.4、`scripts/acceptance/agent-first-acceptance.py`、`scripts/tests/_support.py` | 实施契约 §5(CLI 表面)、`scripts/lib/commands.py`、`AGENTS.md` §3.6、`WORKFLOW.md` §6 与 §6.4、`.agents/skills/*`、`scripts/tests/test_acceptance_rules.py`(旧命令形态残留检查) | — |

### 2.2 门禁(8 —— `scripts/lib/commands.py` 的 `GATE_SCRIPTS` 全集)

这 8 个 = `scripts/lib/commands.py` 的 `GATE_SCRIPTS` 全集(仓内**唯一**门禁清单真源;本表不另立清单)。运行顺序:`check-naming` → `check-md-schema` → `check-traceability` → `check-repo-baseline` → `check-doc-links` → `sync-prd --check` → `sync-test-index --check` → `check-checklists`。

> **行尾 / 冲突标记不在这张表里**:「受版本控制的文件不得含 CR 字节」「不得残留冲突占位标记」由**判据引擎的仓库层判据**承担(`REPO-NO-CR` / `REPO-NO-PLACEHOLDER`,数据在 `schema/criteria.json`),随 `bash scripts/ssdctl.sh gate` 执行。仓内**没有独立的行尾检查脚本** —— 同一条规则只留一份实现(Phase A 收敛,见 §8.2)。**模板占位符**这条规则同理:唯一实现在判据引擎(`scripts/lib/criteria.py`;集合 = `schema/**` 模板 md 里真实出现过的占位符字面量 ⇒ 仓库标识写法 `{B}/src/x.py` 与文档槽位 `{标识}` 都不算占位符),`scripts/check-md-schema.py` 调用它、不再自带正则。只跑仓库层判据:`bash scripts/ssdctl.sh criteria --repo`。

| 路径 | 职责 | 调用形态 | 退出码 | 谁调用它 | 改了要同步改哪里 | 必跑 |
|------|------|---------|--------|---------|-----------------|------|
| `scripts/check-md-schema.py` | 必填段 / 状态枚举 / 阶段感知(M3 状态枚举 4 值、M4 阶段感知、M5 必填段);**唯一支持 `--stage` 语义**的门禁(只能收紧,不能放宽) | `"$PY" scripts/check-md-schema.py [--json] [--root DIR] [--stage draft\|ready\|implemented\|deprecated] [TARGET]` | 0 = 通过,1 = 存在违规,2 = 调用 / 环境错误(单文件模式有违规即退 1,不把违规条数当退出码) | `scripts/lib/commands.py`(`GATE_SCRIPTS`)、`.github/workflows/spec-check.yml`「门禁」步骤、`scripts/sync-prd.py`、`scripts/check-naming.py`、`scripts/lib/artifacts.py`、`scripts/tests/test_md_schema_gate.py` | `schema/*.md`(必填段 / 状态枚举)、`schema/criteria.json`(状态枚举同口径)、`scripts/lib/artifacts.py`、`scripts/lib/commands.py` | **是** |
| `scripts/check-naming.py` | 目录 / 文件命名与层结构形状(M2):`prd/{YYYY-MM-DD}/{topic}.md` 等形状 + 日期与 topic 正则;层目录存在但无制品 → ⚠ 且退 0;全仓零制品 → 退 1 | `"$PY" scripts/check-naming.py [--json] [--root DIR] [TARGET]` | 0 = 通过,1 = 形状违规 / 全仓零制品,2 = 调用 / 环境错误 | `scripts/lib/commands.py`(`GATE_SCRIPTS`)、`.github/workflows/spec-check.yml`「门禁」步骤、`prd/README.md` | `schema/*` 的路径形状约定、`scripts/lib/commands.py` 的 `GATE_SCRIPTS`、`prd/README.md` | **是** |
| `scripts/check-repo-baseline.py` | Tech Design `## 实现基线` 6 列表(仓库 / 分支 / SHA / 核对日期 / 核对项 / 状态)与实际仓状态一致;SHA 必须本地可解析;核对日期超 `--max-age-days`(默认 7)→ ⚠;状态含 `待补` / `TODO` / `✗` / `❌` → ✗;0 关联代码仓写 `> 不适用:` → ○ 跳过 | `"$PY" scripts/check-repo-baseline.py [--json] [--root DIR] [--max-age-days N] [TARGET]` | 0 = 通过(可含 ⚠),1 = 违规,2 = 调用错误 / 环境错误 | `scripts/lib/commands.py`、`.github/workflows/spec-check.yml`「门禁」步骤、`.agents/skills/validate-spec/SKILL.md`、`AGENTS.md` | `schema/tech_design/README.md` 的「## 实现基线」段、`AGENTS.md` §1.6 实现基线 | 条件 |
| `scripts/check-traceability.py` | 跨文件引用闭环(T1 PRD 场景 ⊆ TD 场景映射、T2/T3 `V-` / `KD-` 定义、T4 Plan 必须引用 TD、T6 台账 ID、T7/T8 关系边与 supersede ↔ Deprecated 一致、T9 上游存在性);**只有 PRD 的仓库必须 exit 0** | `"$PY" scripts/check-traceability.py [--json] [--root DIR] [TARGET]` | 0 = 通过,1 = 违规,2 = 调用错误 / 环境错误 | `scripts/lib/commands.py`(`GATE_SCRIPTS`)、`.github/workflows/spec-check.yml`「门禁」步骤、`scripts/acceptance/agent-first-acceptance.py` | `schema/criteria.json`、`scripts/lib/criteria.py`、`AGENTS.md` §1.7 证据锚点与关系边约定 | **是** |
| `scripts/check-doc-links.py` | 仓内受版本控制的 Markdown 相对链接死链;含 `{}` 的占位路径不算错;`#L12` 行号锚点不算错;段内锚点只 ⚠;外链不检查(禁网络) | `"$PY" scripts/check-doc-links.py [--json] [--root DIR]` | 0 = 无死链,1 = 有死链,2 = 调用错误 / 环境错误 | `scripts/lib/commands.py`、`.github/workflows/spec-check.yml`「门禁」步骤、`scripts/acceptance/a17-e2e.sh`、`scripts/acceptance/agent-first-acceptance.py`、`scripts/acceptance/clone-verify.sh` | 各 `.md` 里的相对链接、`scripts/check-doc-links.py` 的 `skip_dirs`,以及仓库层判据的受检集合口径(`scripts/lib/commands.py` 的 `REPO_TEXT_SKIP_PARTS`;成员以代码为准,本文档不写死) | **是** |
| `scripts/sync-prd.py` | PRD 台账机械登记(可选层 `material/{YYYY-MM-DD}/PRDS.md`)+ 根 README 统计块再生成;**只写这两处**,统计块标记外的内容永不触碰;不做任何 git 写操作;写模式幂等 | `"$PY" scripts/sync-prd.py [--json] [--root DIR] [--check]`<br>写模式 = 不带 `--check` | 0 = 通过 / 已更新,1 = 违规(`--check` 下表示统计块或台账与实际制品漂移),2 = 调用 / 环境错误 | `scripts/lib/commands.py`、`.github/workflows/spec-check.yml` 的「PRD 台账登记」与「门禁」两步、`.agents/skills/sync-prd/SKILL.md` | `schema/prd-ledger.md`(台账模板)、根 README 的 `<!-- prd-stats:begin -->` … `<!-- prd-stats:end -->` 标记、`.agents/skills/sync-prd/SKILL.md` | 条件 |
| `scripts/sync-test-index.py` | 再生成 `test_cases/_index.md`;**只写这一个文件**;数据真源 = 用例文档的元信息表;写模式幂等 | `"$PY" scripts/sync-test-index.py [--json] [--root DIR] [--check]`<br>写模式 = 不带 `--check` | 0 = 通过 / 已更新,1 = 违规(`--check` 发现差异),2 = 调用错误 / 环境错误;`test_cases/` 不存在 → 该层未启用 → 跳过并退 0 | `scripts/lib/commands.py`、`.github/workflows/spec-check.yml`「门禁」步骤、`.agents/skills/to-test-cases/prompts/step6-writing.md` | `schema/test_case.md`(元信息表)、`test_cases/_index.md` 的 `<!-- test-index:begin -->` … `<!-- test-index:end -->` 标记、`.agents/skills/to-test-cases/prompts/step6-writing.md` | 条件 |
| `scripts/check-checklists.py` | 权威清单一致性:四份 `schema/*-checklist.md` 与 `schema/criteria.json` 的层判据集**逐字一致**(判据项 id 集合双向相等、「要求」列 == 判据 title、判定方由来源派生不可手改、GATE-* 形态与层码、脚本项引用的脚本真实存在、变更记录首行日期);**独立门禁**(不 import `scripts/lib/`),判据集只读 `schema/criteria.json`(不 glob `schema/*.json`) | `"$PY" scripts/check-checklists.py [--json] [--root DIR]` | 0 = 通过,1 = 存在违规,2 = 用法 / 环境错误(判据集缺失即退 2,不静默放行) | `scripts/lib/commands.py`(`GATE_SCRIPTS`)、`.github/workflows/spec-check.yml`「门禁」步骤、`scripts/tests/test_check_checklists.py` | `schema/criteria.json`(层判据集)、`schema/{prd,tech_design,plan,test_case}-checklist.md`(四份权威清单)、Round 5 契约 §7 C-19 | **是** |

> **PRD 台账 / 规格统计块的回写义务(全文只此一处)** —— 仓内任何**新增 / 删除 / 改名** PRD / Tech Design / Plan / Test Case 制品的动作,都必须随后跑一次回写,把两处派生文件与实际制品对齐:
> - `material/{YYYY-MM-DD}/PRDS.md`(PRD 台账;`material/` 层未启用时该文件不存在);
> - 根 `README.md` 的 `<!-- prd-stats:begin -->` … `<!-- prd-stats:end -->` 统计块。
>
> 命令(相对**仓根**执行):`"$PY" scripts/sync-prd.py`(写模式)。`--check` 只核对不写;漂移时它会**逐条**打印该条漂移的修复命令 `修复: python scripts/sync-prd.py — <目标>`,门禁里的软失败(`exit 1`)行同样带这行命令 ⇒ 看到 `!` 行就直接复制该命令跑一次即可。统计块与台账是**两处不同的写入目标**,漂移原因不同、修复行也不同(不要混成一条)。

### 2.3 可选层(1)

| 路径 | 职责 | 调用形态 | 退出码 | 谁调用它 | 改了要同步改哪里 | 必跑 |
|------|------|---------|--------|---------|-----------------|------|
| `scripts/deep-scan.py` | `deep/` 理解底座的学习台账扫描器:扫描语料 → 算指纹 → 更新 `deep/INDEX.md` 的清单段;**不生成 `deep/topics/` 正文**,不改 `deep/` 以外的文件;指纹默认 head 模式(HEAD 提交树 blob sha1) | `"$PY" scripts/deep-scan.py --root <repo> --index <path> --quiet` | 0 = 通过,1 = 真实错误(台账无法写入 / 清单标记缺失或错序 / 参数错误),2 = 用法错误 | `.agents/skills/to-deep-understand/SKILL.md`、`.agents/skills/validate-spec/SKILL.md`、`WORKFLOW.md` | `deep/` 可选层的目录形状、`.agents/skills/to-deep-understand/SKILL.md` | 条件(只在启用 `deep/` 时) |

### 2.4 库(12 —— 自身不单独执行,退出码由 `scripts/ssdctl.py` 统一成 0 / 1 / 2)

| 路径 | 职责 | 谁调用它 | 改了要同步改哪里 |
|------|------|---------|-----------------|
| `scripts/lib/__init__.py` | 库包说明(模块清单),不导出符号 | `scripts/ssdctl.py` 的 import | 新增 / 删除 `scripts/lib/*.py` 模块时 |
| `scripts/lib/artifacts.py` | 制品发现 + 状态块 / 复审块读写 + 稳定 ID(写入幂等替换) | `scripts/lib/commands.py`、`scripts/lib/dispatch.py`、`scripts/tests/*` | 实施契约 §3(状态块 / 复审块字段)、`schema/*.md` 的制品模板、`scripts/lib/commands.py` |
| `scripts/lib/commands.py` | 12 个子命令的实现(6 个既有 + 6 个 `task` 任务派发)+ 常量 `GATE_SCRIPTS` / `SOFT_FAIL_CODES` / `TRIO_LAYERS` / 状态正则(1805 行,**不拆分**,见 §6) | `scripts/ssdctl.py`、`scripts/tests/*` | 实施契约 §5(CLI 表面)、Round 5 契约 §6.8、`scripts/ssdctl.py` 的参数定义、`scripts/tests/test_acceptance_rules.py`(旧形态残留检查) |
| `scripts/lib/criteria.py` | 判据引擎:加载 `schema/criteria.json` 并实现 12 种 kind(kind 词表是封闭集合;加载失败抛 `CriteriaError` → 退出码 2) | `scripts/lib/commands.py`、`scripts/tests/test_kinds.py`、`scripts/tests/test_param_contract.py` | `schema/criteria.json`(数据)、`scripts/lib/commands.py` |
| `scripts/lib/dispatch.py` | 调度谓词:上游解析 + 5 合取(`state_ok` ∧ `not_deprecated` ∧ `labels_ok` ∧ `upstream_ready` ∧ `layer_resolved`)+ 依赖许可三态;`upstream_ready` **只读制品内状态行** | `scripts/lib/commands.py`、`scripts/tests/test_dispatch.py` | 实施契约 §7(调度谓词)、`WORKFLOW.md` §7.1 |
| `scripts/lib/paths.py` | 仓库根与判据文件路径解析(唯一环境变量例外:`SSDCTL_CRITERIA`) | `scripts/lib/commands.py`、`scripts/lib/criteria.py`、`scripts/lib/artifacts.py` | 仓根探测规则、`schema/criteria.json` 的位置约定 |
| `scripts/lib/util.py` | 纯函数工具(时间戳 / 内容哈希 / `external:` 提取) | `scripts/lib/artifacts.py`、`scripts/lib/commands.py` | —— |
| `scripts/lib/tasks.py` | 任务表解析(6 / 8 列)+ 任务状态机(5 态与合法前驱)+ 派发谓词 5 合取与派发单构造 | `scripts/lib/commands.py`、`scripts/tests/test_task_dispatch.py`、`scripts/tests/test_task_state.py` | Round 5 契约 §6.2–§6.4 / §6.9、接口冻结 §1、`scripts/lib/commands.py` |
| `scripts/lib/brief.py` | 任务 brief 生成器(固定 7 段;严格变量 —— 未定义变量 ⇒ 报错并指名变量名,不产出半成品) | `scripts/lib/commands.py`、`scripts/tests/test_task_brief.py` | Round 5 契约 §6.6 / §6.10、接口冻结 §1 |
| `scripts/lib/ledger.py` | attempt 账本(append-only JSONL)+ 已派 / 运行中视图重建 | `scripts/lib/commands.py`、`scripts/tests/test_task_ledger.py` | Round 5 契约 §6.7、接口冻结 §1 |
| `scripts/lib/change_criteria.py` | per-Change 判据 id 空间的加载器:读 `schema/change-criteria.json`(与层判据集 `schema/criteria.json` **物理隔离**),按 `artifact` 过滤出某份 Plan 制品的 Change 判据;数据非法抛 `CriteriaError` ⇒ 上层退 2;**库模块,自身不单独执行**(退出码由调用方统一) | `scripts/lib/commands.py`(任务级机器腿)、`scripts/tests/test_change_criteria.py` | `schema/change-criteria.json`(数据)、Round 5 契约 §7 变更单 C-16、`scripts/lib/criteria.py`(kind 词表与求值路径) |
| `scripts/lib/checklists.py` | 权威清单的人工行签署核对:解析四份 `schema/*-checklist.md`(头部 `适用路径` + 4 格清单条目),按**任务写集路径**派生清单作用域(D15),求作用域内「判定方=人工」的行与制品复审段 `> **已签清单人工行**:` 的差集并逐条指名;**库模块,自身不单独执行**(退出码由调用方统一) | `scripts/lib/commands.py`(人工腿第③项)、`scripts/tests/test_task_checklists.py` | 四份 `schema/*-checklist.md`(数据)、Round 5 契约 §6.11 人工腿 / §6.14 落地顺序 ⑧、`scripts/lib/artifacts.py`(复审段读取) |

### 2.5 验收(5 —— 其中 run-all-gates.sh 是 CI 的门禁入口)

| 路径 | 职责 | 调用形态 | 退出码 | 谁调用它 | 改了要同步改哪里 |
|------|------|---------|--------|---------|-----------------|
| `scripts/acceptance/run-all-gates.sh` | 门禁验收的**渲染层**:消费 `bash scripts/ssdctl.sh gate --json` 的载荷并渲染成表格;**自带清单已删除**,门禁清单的唯一真源是 `GATE_SCRIPTS` | `bash scripts/acceptance/run-all-gates.sh [repo_root]` | 0 = 全绿,1 = 有门禁未过,2 = 用法 / 环境错误(解释器解析失败等) | `scripts/acceptance/recheck.sh`、`.github/workflows/spec-check.yml`「门禁」步骤 | `scripts/lib/commands.py` 的 `GATE_SCRIPTS`、`.github/workflows/spec-check.yml` 的步骤顺序 |
| `scripts/acceptance/clone-verify.sh` | 对已提交 HEAD 做干净克隆验证;断言 A1 **脚本自足**(克隆内的 py / sh / yml 不得引用编排目录 `.swarm` 与已迁出的过程文档目录;白名单 2 条:`scripts/check-doc-links.py` 的 `skip_dirs`、`scripts/lib/commands.py` 的 `REPO_TEXT_SKIP_PARTS` —— 成员以代码为准,本文档不写死) | `bash scripts/acceptance/clone-verify.sh` | 0 = 通过,1 = 有断言失败,2 = 用法 / 环境错误 | 仓内无调用方(人工 / CI 外挂) | `scripts/check-doc-links.py` 与 `scripts/lib/commands.py` 的白名单 |
| `scripts/acceptance/recheck.sh` | 合并 / amend 前的全量复跑(门禁 + 扫描一致性 + 单测 + 验收);**门禁只跑一遍**(消费 `run-all-gates.sh`,不再单独再跑 `ssdctl gate`) | `bash scripts/acceptance/recheck.sh` | 0 = 全绿,1 = 有失败,2 = 用法 / 环境错误 | 仓内无调用方(人工 / 合并前手动跑) | ① 复跑步骤清单(4 步:gates → `scan --check` → 单测 → 验收);② 解释器口径统一 `bash scripts/ssdctl.sh --python`(机器绑定路径已去掉,仓根由脚本自身位置推导) |
| `scripts/acceptance/a17-e2e.sh` | A17 端到端验收:用 Symphony runner + DSH 后端跑一次真实 `WORKFLOW.md`,再对产物跑仓内门禁 | `bash scripts/acceptance/a17-e2e.sh [--dry-run-only]` | 0 = 通过,1 = 有失败,2 = 用法 / 环境错误 | 仓内无调用方(人工 / 端到端手动跑);`scripts/acceptance/clone-verify.sh` 只把它列进**排除清单**,不是调用 | ① 端到端步骤清单;② runner 位置口径(`$SYMPHONY_RUNNER` 覆盖,默认取本仓同级目录 `symphony-runner`;机器绑定路径已去掉) |
| `scripts/acceptance/agent-first-acceptance.py` | 按实施契约 §10 的 A-1..A-10 逐条验收(Lead 自用) | `"$PY" scripts/acceptance/agent-first-acceptance.py [--write] [--keep]`<br>`--write` 会额外跑 `sync-prd` 写模式并检查 README / material 漂移(**会改文件,只应在所有 lane 结束后跑**) | 0 = 全部通过,1 = 有失败项,2 = 用法错误 | `scripts/acceptance/recheck.sh`、`scripts/tests/test_acceptance_rules.py` | 实施契约 §10 的 A-1..A-10 清单 |

### 2.6 单测(34 个测试模块 + 1 个支撑文件 —— unittest,`python -m unittest discover -s scripts/tests -t scripts/tests`)

| 路径 | 职责 | 谁调用它 |
|------|------|---------|
| `scripts/tests/_support.py` | 公共支撑:把 `scripts/` 放进 `sys.path`、搭临时仓、判据夹具(`fixtures/criteria.fixture.json`)、用 `sys.executable` 调 CLI | 全部 `scripts/tests/test_*.py` |
| `scripts/tests/test_acceptance_rules.py` | 「旧命令形态残留」规则的判别性测试(旧 `decide` / `evidence` / `--decision` / `control/` 不得复活) | unittest discovery |
| `scripts/tests/test_change_criteria.py` | per-Change 判据 id 空间的单元测试(加载与错误语义 / 注册表一致性 / regex 语义一律走 `scripts/lib/criteria.py` 的求值路径 + 红灯证明) | unittest discovery |
| `scripts/tests/test_check_checklists.py` | `scripts/check-checklists.py` 的契约测试(自造夹具:判据项 id 越层、「要求」列与 title 不逐字相等、判定方手改、GATE-* 形态、清单缺失 = 违规、判据集缺失 = 退 2) | unittest discovery |
| `scripts/tests/test_check_md_schema_port.py` | `scripts/check-md-schema.py` 的**端口等价**测试:corpus 契约(端口输出 == 仓内 golden)+ 差分(bash 原件在场时现场重跑)+ 变异自证 | unittest discovery |
| `scripts/tests/test_check_naming_port.py` | `scripts/check-naming.py` 的**端口等价**测试(同上三件套) | unittest discovery |
| `scripts/tests/test_check_repo_baseline_port.py` | `scripts/check-repo-baseline.py` 的**端口等价**测试(同上三件套) | unittest discovery |
| `scripts/tests/test_check_traceability_port.py` | `scripts/check-traceability.py` 的**端口等价**测试(同上三件套) | unittest discovery |
| `scripts/tests/test_dispatch.py` | 调度谓词 5 合取的正反两半用例 | unittest discovery |
| `scripts/tests/test_drift_gates.py` | 漂移闸门(Round 8 / REQ-5):`schema/plan.md` 模板声明的机器消费字段 ↔ `scripts/lib/tasks.py` 解析器认识的字段、`AGENTS.md` §3.6 子命令全集 ↔ `scripts/ssdctl.py` 的 CLI 面(顶层 + `task` 子命令族,双向)、`WORKFLOW.md` §6.4 只指向 `AGENTS.md` §3.6 不复述清单(单源) | unittest discovery |
| `scripts/tests/test_gate_json.py` | `gate --json` 的 JSON 契约测试(输出结构 + 退出码)—— **Lane A 本轮新增** | unittest discovery |
| `scripts/tests/test_human_signature.py` | F9 R-2 / R-3:人工接入 = 制品内署名 + 同一条 `advance` | unittest discovery |
| `scripts/tests/test_implemented_trio.py` | F6:三件套必须同时进入 `Implemented` | unittest discovery |
| `scripts/tests/test_kinds.py` | 判据 12 种 kind 的正反两向 | unittest discovery |
| `scripts/tests/test_md_schema_gate.py` | `scripts/check-md-schema.py` 的反证测试(**单进程 Python,不再依赖 bash** —— 端口带来的直接收益) | unittest discovery |
| `scripts/tests/test_param_contract.py` | 判据参数契约反证(非法参数一律抛 `CriteriaError` → 退出码 2) | unittest discovery |
| `scripts/tests/test_placeholder_scope.py` | 占位符判据的**作用域**(Round 10 · REQ-6):仓库标识写法(`{B}/src/x.py`、`{标识}/path`)不判成模板占位符、模板槽位(`{topic}`)仍被抓并指名行、显式 `params.regex` 路径行为不变、槽位集合只从 `schema/**` 模板 md 抽取且排除登记槽位 `{标识}`、抽不出集合时保守模式不静默放行、占位符规则只有一份实现 | unittest discovery |
| `scripts/tests/test_repo_scope.py` | `scope=repo` 的跨层判据 | unittest discovery |
| `scripts/tests/test_scripts_hygiene.py` | 脚本卫生检查(行尾 / 可执行位 / 引用完整性)—— **Lane A 本轮新增** | unittest discovery |
| `scripts/tests/test_scripts_index.py` | **本索引**与三份入口文档的路径一致性断言(索引覆盖磁盘实况 / 索引无死路径 / 三处文档提到的每个路径都被索引覆盖) | unittest discovery |
| `scripts/tests/test_single_carrier.py` | F9 单载体:授权来源 / 控制平面消失 / CLI 表面 / 跨制品一致性 | unittest discovery |
| `scripts/tests/test_sync_prd_port.py` | `scripts/sync-prd.py` 的**端口等价**测试(同上三件套) | unittest discovery |
| `scripts/tests/test_sync_test_index_port.py` | `scripts/sync-test-index.py` 的**端口等价**测试(同上三件套) | unittest discovery |
| `scripts/tests/test_skills_layout.py` | 仓内 skill 目录的宿主可发现性断言(每个 skill 目录有 SKILL.md、front matter `name` == 目录名且唯一、`AGENTS.md` §3.7 清单 == 磁盘目录、旧目录名的**仓内相对路径形态**零残留) | unittest discovery |
| `scripts/tests/test_task_dispatch.py` | 派发谓词 5 合取逐个 false 分支指名 + 派发单排序(按表行号)、并发上限只影响本轮、同一输入逐字节相同 | unittest discovery |
| `scripts/tests/test_task_state.py` | 任务表解析(旧 6 列 / 新 8 列 / 遗留状态写法归一)+ 任务状态机的合法前驱与封闭词表 | unittest discovery |
| `scripts/tests/test_task_brief.py` | brief 七段固定顺序、写集与禁写路径逐字呈现、严格变量(未定义变量被指名)、首次与续跑两形态 | unittest discovery |
| `scripts/tests/test_task_ledger.py` | attempt 账本 append-only 与读回顺序、崩溃尾行容错、`baseline_files` 逐字往返(末位字段 + 默认值) | unittest discovery |
| `scripts/tests/test_task_cli.py` | CLI 面契约:`task scan / list / dispatch-plan / brief / advance / verify` 的 JSON 形状与逐字节稳定、Done 三合取逐腿可证伪、越界检出与撤销后复绿 | unittest discovery |
| `scripts/tests/test_task_checklists.py` | 权威清单人工行签署核对(契约 §6.11 人工腿第③项):清单解析 + 作用域派生 + 差集指名,`human:` 署名才算已签(`agent:` 不算);夹具全在临时目录 | unittest discovery |
| `scripts/tests/test_task_done_integration.py` | Round 6「Plan 制品可验」集成测试:`task advance --to Done` 三合取在真实 Plan 制品副本上端到端(人工腿第②项逐条指名、覆盖边 ≠ 归属边、Done 只改状态格一格、越界腿指名越界文件、仓内零污染) | unittest discovery |
| `scripts/tests/test_task_reverse_edge.py` | 契约 §6.13 P9/P10 反向边(`**对应单元用例**`)的机器校验:每个 Change 恰一条且等于正向 `**断言归属**`、每个有归属的用例恰被一个 Change 指向、编号 `V-n` ⇔ `Change #n` 对齐、坏值/孤儿归属逐条指名 `文件:行`;opt-in(0 条反向边)不阻断;挂载点 = `parse_task_table` ⇒ `task scan`/`advance`/`brief` 三路径共用 ⇒ 退出码 2 | unittest discovery |
| `scripts/tests/test_task_bounds_paths.py` | 任务写集与工作区脏文件集**同一坐标系**:§1.1 仓库清单解析(永远含 A ⇒ 仓根)、`{标识}/路径` 写集解析与逐条错误指名(未知标识 / 绝对路径 / `..` 逃逸)、写集切分唯一实现、旧 attempt 行(混坐标 `baseline_files`)的候选根兼容 + 目录条目覆盖子树、claim 时刻内容指纹基线(claim 后改 ⇒ 点名 / 未再改 ⇒ 不点名)、越界腿的 `标识:仓相对路径` 命名形态 | unittest discovery |
| `scripts/tests/test_task_script_scope.py` | 机器腿的**跨仓脚本项**与**类型/存量一致性**(Round 10 · REQ-5 / REQ-7 / REQ-11):`script:<id>@<标识>` 形态解析与非法例逐条指名(白名单仍约束脚本 id)、`schema/repo-scripts.json` 声明的取用与未声明时的指名清单(标识 + 脚本 id + 已知清单)、声明命令在该标识登记的本地路径(cwd)执行与退出码透传、「写集命中 scripts/** ⇒ 判据项集必须含 script:unit-tests」**按写集解析后落在哪个仓**判定、claim(`--to Doing`)时「类型=新增 ⇒ 目标文件在被实施仓必须不存在」的红/绿/红三向、未声明脚本 id ⇒ 机器腿红并指名(标识 + 脚本 id + 已知声明清单,且不回落成 A 仓单测)、命令失败时消息含 **实际 cwd** + 命令原文 + stdout/stderr 前 5 行 | unittest discovery |
| `scripts/tests/test_task_write_set_split.py` | 一格多路径写集的**三处逐字一致**(Round 10 · REQ-4 check 改写 S-13):`task scan --json` 与 `task brief --json` 的 `write_set` 逐字相等(含被切开的每个路径)、写集元素按形态归一(`{标识}/x` → `标识:x`)后逐字出现在 `task verify --json` 的 `allowed_write_sets` 里 | unittest discovery |

### 2.7 夹具(2 组)

| 路径 | 职责 | 谁调用它 |
|------|------|---------|
| `scripts/tests/fixtures/**` | 夹具组:`fixtures/artifacts/`(17 个样例制品:好 / 坏 PRD、TD README、Plan、用例、三件套等)+ `fixtures/criteria.fixture.json`(判据夹具)。**按组登记,不逐个列**;存在性断言对本组整体豁免 | `scripts/tests/_support.py`、`scripts/tests/test_md_schema_gate.py` 等 |
| `scripts/tests/fixtures/*-corpus.json` | 六个门禁的**端口语料**:每份含 `source_gate` / `source_sha1`(bash 原件现场采集时的 SHA-1)/ `rules`(规则表)/ `cases[{name, files, args, expect_exit, expect_stdout}]`。`expect_stdout` 里的根路径写成 `{ROOT}`;**golden 只能由 bash 原件采集**,端口迁移后原件删除,这份 corpus 就是唯一 oracle | `scripts/tests/test_check_*_port.py`、`scripts/tests/test_sync_*_port.py` |

### 2.8 索引自身(1)

| 路径 | 职责 | 谁调用它 |
|------|------|---------|
| `scripts/README.md` | **本文件**:仓内脚本清单的唯一真源(职责 / 调用形态 / 退出码 / 谁调用它 / 改了要同步改哪里) | `scripts/tests/test_scripts_index.py`(断言覆盖度与一致性)、三份入口文档的指针 |

## 3. 命令速查

```bash
# 1. 全量门禁(CI 同款):8 个既有门禁 + 判据引擎
bash scripts/ssdctl.sh gate

# 2. 全量门禁 + JSON 输出(已落地:顶层 5 个键 ok / failures / gates / criteria / artifacts)
bash scripts/ssdctl.sh gate --json

# 3. 调度扫描:本层是否可推进(唯一机器资格源)
bash scripts/ssdctl.sh scan --json

# 4. 跨制品一致性:上游闸门 + 三件套原子性 + 字段自洽(只读)
bash scripts/ssdctl.sh scan --check

# 5. 单制品判据评估
bash scripts/ssdctl.sh criteria prd/2026-11-22/layer-checklist.md --json

# 6. 仓库层判据单项(行尾 CR / 冲突标记等;只跑仓库层,不跑门禁脚本)
bash scripts/ssdctl.sh criteria --repo [--json]

# 7. 状态推进(唯一写入路径;--to 不含 Draft)
bash scripts/ssdctl.sh advance <artifact> --to Ready --actor agent:ssdctl

# 8. 状态推进只做校验、不写文件(试跑)
bash scripts/ssdctl.sh advance <artifact> --to Ready --dry-run

# 9. 待裁决清单 / 复核:状态块与复审块是否自洽
bash scripts/ssdctl.sh queue <artifact> --json
bash scripts/ssdctl.sh verify <artifact>

# 10. 单测(解释器由包装器解析,CI 与本地同一条规则)
PY="$(bash scripts/ssdctl.sh --python)"; "$PY" -m unittest discover -s scripts/tests -t scripts/tests

# 11. 门禁验收渲染层(消费第 2 条的 JSON,自带清单已删)
bash scripts/acceptance/run-all-gates.sh

# 12. 任务派发(Change 级):扫描 / 派发单 / brief / 状态格唯一写者 / 越界检出
bash scripts/ssdctl.sh task scan [--plan <path>] [--json]
bash scripts/ssdctl.sh task dispatch-plan <plan> [--max-concurrency N] [--json]
bash scripts/ssdctl.sh task brief <plan> <task_id> [--attempt N] [--json]
bash scripts/ssdctl.sh task advance <plan> <task_id> --to <Todo|Doing|Done|Blocked|Dropped> [--actor agent:<id>|human:<name>] [--evidence <ref>] [--dry-run]
bash scripts/ssdctl.sh task verify --plan <path> [--timeout <秒>] [--json]
bash scripts/ssdctl.sh task reconcile [--plan <path>] [--timeout <秒>] [--reclaim] [--actor agent:<id>|human:<name>] [--dry-run] [--json]
```

## 4. 退出码约定

| 码 | 含义 | 处理 |
|----|------|------|
| 0 | 通过 / 成功 | —— |
| 1 | 不通过(内容或门禁问题) | **修产物 / 修命令后重跑**;禁止绕过(不改门禁、不改 `scripts/**`、不删检查项、不把 `--root` 指向别处) |
| 2 | 用法或环境错误(路径写错、参数不对、目录不存在、找不到解释器) | **修命令**,不要当通过 |

补充口径:

- **门禁脚本的 1 与 `ssdctl.py` 的 1 含义不同**:门禁脚本的 1 = 脚本自己发现的违规(命名 / 字段 / 追溯 / 死链 …);`ssdctl.py` 的 1 = **判据或状态校验不通过**(判据数据在 `schema/criteria.json`),它把门禁退出码与判据结果合并汇总。两者都是「不通过」,排查方向不同。
- `--stage` **只对 `scripts/check-md-schema.py` 有效**(且只能收紧、不能放宽);其余门禁收到 `--stage` 会 `exit 2`(本轮已落地;机器断言见 `scripts/tests/test_scripts_hygiene.py`)。
- **仓库层判据单项**(`bash scripts/ssdctl.sh criteria --repo`)的退出码同样是 **0 / 1 / 2**(1 = 仓库层判据不通过;2 = 判据文件缺失或非法);它与 `gate` 里的仓库层**同源**(同一批判据、同一份受检文件集合)。
- `scripts/sync-prd.py` 与 `scripts/sync-test-index.py` 的退出码 1 属于**软失败**:在 `--check` 模式下表示「统计块 / 台账 / 索引与实际制品漂移」,台账里有「待分析」待办行也是常态 —— CI 因此**不按这两个脚本的退出码单独判红**,改为写模式 + 比对差异(见 `scripts/lib/commands.py` 的 `SOFT_FAIL_CODES`)。
- 层目录不存在 → 该层**跳过**(不是失败);层目录存在但没有制品 → ⚠ 且退 0;**全仓所有层都没有制品** → 退 1。
- 跑门禁时带 `NO_COLOR=1`;需要机器消费时加 `--json`。
- 本文件里的 `$PY` = `bash scripts/ssdctl.sh --python` 解析出的**真实解释器路径**(Windows 的 `python` 可能是 Microsoft Store 占位符,会命中 exit 9009);**所有 Python 脚本一律用它调用**,不自己再探测一套候选。
- **`gate --json` 的载荷契约**(机器读它,别猜字段):顶层恰好 5 个键 —— `ok`(是否全绿)/ `failures`(阻断失败计数)/ `gates` / `criteria` / `artifacts`;`gates[]` 每项 7 个键:`script` / `args` / `exit_code` / `stdout_bytes`(**该门禁 stdout 的字节数**)/ `soft_fail`(软失败标记)/ `output`(stdout 原文)/ `stderr`(stderr 原文)—— **stdout 与 stderr 分开给**,因为 `check-doc-links.py` 把整份报告写在 stderr,合成一串就分不清输出来自哪里;`criteria[]` 每项 `scope` / `target` / `passed` / `failures[]` / `warnings[]`;`artifacts[]` 每项 `artifact` / `problems[]`。退出码:0 = 全绿,1 = 有阻断失败,2 = 用法 / 环境错误(判据文件缺失或非法也是 2 —— 此时仍会吐出一个 `ok=false` 的载荷,渲染层按 2 原样透传,不降级)。

## 5. 新增脚本的规矩

1. **必须登记**:新脚本要在本文件 §2 的对应分组里写一行(路径 / 职责 / 调用形态 / 退出码 / 谁调用它 / 改了要同步改哪里),并同步在 `WORKFLOW.md` §6 的动作表里写「什么时候跑」。新加的**测试文件**也要登记(在 §2.6),但**不算工具**——工具数只算顶层 / 库 / 验收三类。
2. **进门禁还是明确不进**:要参与 CI 门禁的,加进 `scripts/lib/commands.py` 的 `GATE_SCRIPTS` —— CI 与本地都从它渲染(`ssdctl gate --json` → `run-all-gates.sh` → CI 的「门禁」步骤),**不需要改任何其他文件**;不进的,在本文件里**写明「不进 `GATE_SCRIPTS`,理由是 …」**。
3. **退出码只有 0 / 1 / 2**:0 = 通过,1 = 内容或门禁问题,2 = 用法 / 环境错误;脚本不能因为控制台编码或缺依赖而崩。
4. **不许硬编码机器路径**:仓根 / 解释器路径一律从 `scripts/lib/paths.py` 取或用 `bash scripts/ssdctl.sh --python`;不许自带第二套解释器探测。
5. **新增门禁必须同时可见**:`scripts/lib/commands.py` 的 `GATE_SCRIPTS` 是**单一真源** —— 新门禁加进它之后,
   `bash scripts/ssdctl.sh gate` 与 `scripts/acceptance/run-all-gates.sh` 必须同时看得到它
   (后者只消费 `gate --json` 的结果,不再自带清单)。
6. **被 skill 正文引用的脚本必须真实存在**:`.agents/skills/validate-spec/skills-integrity.sh` 的 Sweep A 会扫
   skill 正文里出现的脚本路径(`.sh` / `.py` 结尾),路径不存在即判失败 —— 新脚本被 skill 引用前先确认它在磁盘上。
7. **不许改判据与状态机语义**:判据数据在 `schema/criteria.json`,状态语义在实施契约 §3;脚本只实现,不重新定义。
8. **不许在脚本里做 git 写操作**:不 commit / push / checkout;写操作只写制品与再生块。
9. **写完加测试**:新增逻辑要在 `scripts/tests/` 里有一条能红的用例。
10. **打印非 ASCII 字符前先固定 stdout 编码**:Windows 上默认编码可能是 GBK,打印 `✗` / `✓` 这类字符会让整个脚本崩掉(不是乱码,是抛异常)。Python 里先 `sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")`(Python < 3.7 没有 `reconfigure`,包一层 `try/except AttributeError`);bash 里先 `export LC_ALL=C.UTF-8`。
11. **仓库文本规则只留一份实现**:行尾 CR(`REPO-NO-CR`)与冲突占位标记(`REPO-NO-PLACEHOLDER`)是**判据引擎仓库层**的判据(数据在 `schema/criteria.json`),随 `bash scripts/ssdctl.sh gate` 执行;**不再写独立的行尾检查脚本**,也不把它们加进 `GATE_SCRIPTS` —— 判据 ≠ 门禁脚本,同一规则只允许一处实现。

## 6. 已知结构债(如实登记,本轮不处理)

| 债 | 事实 | 本轮处理 |
|----|------|---------|
| `scripts/lib/commands.py` 单文件承担全部子命令 | 2916 行;`GATE_SCRIPTS` / `SOFT_FAIL_CODES` / `TRIO_LAYERS` / 状态正则与 13 个子命令实现(6 个既有 + 7 个 `task` 任务派发)都在一个文件 | **不拆** —— 超出「整理」范围;拆分前需要先给子命令定契约测试 |
| `scripts/lib/criteria.py` 与 `schema/criteria.json` | 前者是**判据引擎**(983 行,实现 12 种 kind),后者是**判据数据** —— 是「引擎 + 数据」关系,**不是重复**,不合并 | 不动 |
| `scripts/deep-scan.py` 只服务可选层 `deep/` | `deep/` 默认关闭,模板自身零实例,故该脚本平时不跑 | 保留;启用 `deep/` 的项目再启用它 |
| 机器绑定路径 4 处 | 原先 `scripts/acceptance/a17-e2e.sh`(解释器)、`scripts/acceptance/clone-verify.sh`(克隆源与目标目录)、`scripts/acceptance/recheck.sh`(仓根)、`scripts/acceptance/run-all-gates.sh`(解释器候选)各写死本机路径 | **已清零**:仓根由脚本自身位置推导,runner 由环境变量或同级目录推导,解释器统一走 `bash scripts/ssdctl.sh --python` |
| 失效的字节码缓存 | `scripts/lib/` 的 `__pycache__` 里残留着 F9 已删除的 `control` 模块的 `.pyc` | **已清**:R-1 要求仓内不留 `__pycache__` 生成物(本地也已清空,且被 `.gitignore` 排除) |

## 7. 不做什么(防误用)

- **不负责状态写入**:状态的唯一写入路径是 `bash scripts/ssdctl.sh advance`(见 `WORKFLOW.md` §5 状态推进规则);
  任何脚本都**不得**手改制品里的状态行 / 复审块。
- **不负责判据内容**:判据的**数据**在 `schema/criteria.json`(唯一权威),**引擎**在 `scripts/lib/criteria.py`;
  脚本不新增、不改写判据语义。
- **不替代契约**:`WORKFLOW.md` 才是状态与调度契约(什么时候跑、谁写、什么算通过);本文件只回答「有哪些脚本、怎么调、退出码是什么」。
- **不引入新工具**:工具数**封顶 28**(顶层 11 + 库 12 + 验收 5;上限常量与断言在 `scripts/tests/test_scripts_index.py`);要超过这个数 = 工具面扩张,须在需求集里登记理由,而不是顺手再加一个脚本。**22 → 25 的理由已登记**:Round 5 任务派发系统新增三个库模块 `scripts/lib/tasks.py` / `scripts/lib/brief.py` / `scripts/lib/ledger.py`(契约 §7 C-1 / C-6 / C-11,接口冻结 §3.6);顶层 10 与验收 5 不变。**25 → 27 的理由已登记**:Round 5 变更单 C-16 新增 per-Change 判据加载模块 `scripts/lib/change_criteria.py`(库 10 → 11);变更单 C-19 新增第 8 条仓级门禁 `scripts/check-checklists.py`(顶层 10 → 11)⇒ 合计 27。**27 → 28 的理由已登记**:变更单 C-15 的清单人工行模块 `scripts/lib/checklists.py`(库 11 → 12)⇒ 合计 28(顶层 11 + 库 12 + 验收 5)。

## 8. 本轮整理的净变化

### 8.1 上一轮(脚本清单收敛)

- **工具数零净增**:那一轮只搬信息,不新增工具;新增的两个 `.py` 是**测试**不是工具(单测不计入工具数)。工具数的当前值与上限见 §8.2。
- **脚本清单 3 份 → 1 份**:原先 `README.md` 10 行、`WORKFLOW.md` §6 13 行、`AGENTS.md` §3.8 7 行各抄一份 ⇒ 明细只留在本文件,三份文档各留一个角色的视图 + 指针。
- **机器侧门禁清单 2 份 → 1 份**:`GATE_SCRIPTS` 是唯一真源,`run-all-gates.sh` 与 CI 的「门禁」步骤都从它渲染。
- **解释器探测 3 套 → 1 套**:统一到 `bash scripts/ssdctl.sh --python`;不再有脚本自带候选探测。
- **机器绑定路径 4 处 → 0**:`scripts/acceptance/recheck.sh` 与 `scripts/acceptance/a17-e2e.sh` 的写死路径已改成「由脚本自身位置 / 环境变量推导」。
- **`recheck.sh` 里门禁跑两遍 → 1 遍**:它现在消费 `run-all-gates.sh`(即 `gate --json` 的渲染层),不再单独再跑一遍 `ssdctl gate`。
- **阶段参数语义收敛**:`--stage` 只对 `scripts/check-md-schema.py` 有效,其余门禁收到即 `exit 2`。
- **`gate --json` 变成真 JSON**(顶层 5 个键:`ok` / `failures` / `gates` / `criteria` / `artifacts`),`scripts/acceptance/run-all-gates.sh` 改成 JSON 渲染层。
- **CI 里的门禁步骤 9 → 1**:原先 `.github/workflows/spec-check.yml` 逐个列出每个门禁脚本、之后再跑一次 `ssdctl gate`(同一批门禁在 CI 里实际跑了两遍)⇒ 现在合并成一步「门禁(既有门禁 + 判据引擎 + 制品自洽性)」,调 `scripts/acceptance/run-all-gates.sh`;**CI 里不再有第二份门禁清单**。

### 8.2 本轮(Phase A · 合并与封顶)

- **工具数 23 → 22**:删除仓内**独立的行尾检查脚本**(顶层 11 → 10;库 7 + 验收 5 不变)。工具总数**封顶 22**,上限常量与断言在 `scripts/tests/test_scripts_index.py`。
- **门禁脚本数 8 → 7**:门禁清单真源仍是 `scripts/lib/commands.py` 的 `GATE_SCRIPTS`,删除后顺序 = `check-naming` → `check-md-schema` → `check-traceability` → `check-repo-baseline` → `check-doc-links` → `sync-prd --check` → `sync-test-index --check`。
- **CR 规则两份实现 → 一份**:「受版本控制的文件不得含 CR 字节」原有**两份实现**(独立行尾检查脚本 + 判据引擎 `REPO-NO-CR`),现在**只剩判据引擎仓库层**(`schema/criteria.json` 的 `REPO-NO-CR` / `REPO-NO-PLACEHOLDER`),随 `bash scripts/ssdctl.sh gate` 执行。
- **仓库层判据可单独跑**:新增 `bash scripts/ssdctl.sh criteria --repo`(退出码 0 / 1 / 2,`--json` 可用),与 `gate` 里的仓库层**同源**。
- **CR 判定性能**:同一棵工作树上的 A/B 实测(Lead 集成期,2026-11-25)—— 旧独立行尾脚本 **47349 / 47668 / 48517 ms**(3 次),新 `bash scripts/ssdctl.sh criteria --repo` **1544 / 1571 / 1744 ms**(3 次)⇒ **约 30 倍**。拆开看:纯进程内判据(读 107 个受检文件 + 求值)**417 ms**,纯 CR 字节扫描 **37 ms**,其余是 shell + 解释器启动开销。
  需求集 R-10 记的旧基线 **27185 ms** 是在另一台负载状态下测的,与上面的 A/B 不可直接相减 —— **同树同刻的 A/B 才是可比口径**。
- **整体 gate 耗时没有因此下降**:改前中位 **44799 ms**,改后中位 **44320 ms**(3 次:44320 / 46290 / 42539)。原因很直白:CR 段虽然从「逐文件 fork 4 个进程」变成进程内判定,但它本来就不是当前瓶颈 —— 当时的瓶颈是 `check-traceability.py`(端口前的 bash 实现,**19671 ms**)与 `check-md-schema.py`(端口前的 bash 实现,**6867 ms**)。**这属于 Phase B 的目标**(见 §8.3),本轮不动。
- **文档侧同步**:`WORKFLOW.md` §6、`AGENTS.md` §3.4 / §3.6 / §3.8、根 `README.md` 的门禁表述与计数一并改为 7;四份文档里不再出现被删脚本的名字。

### 8.3 本轮(Phase B · 三条 bash 门禁端口为 Python)

- **三条 bash 门禁 → 单进程 Python 端口**:`check-naming` / `check-md-schema` / `check-traceability` 端口为 Python 实现,**bash 原件删除**(同一条规则只留一份实现 —— 新旧并存就是两份实现,谁生效取决于谁先跑)。门禁清单仍是 `GATE_SCRIPTS`(**仍是 7 条**),工具数仍是 **22**(顶层 10,3 换 3)。
- **等价性口径**:端口 = bash 原件「**归一化后逐字节相同**」+ 同退出码;唯一允许的差异是脚本自身身份串(`.sh` → `.py`)。三个 corpus(命名 **44** / 字段 **78** / 追溯 **55** 例)现场重跑 bash 原件差分 **diffs=0**。golden 留在 `scripts/tests/fixtures/*-corpus.json`,**原件删除后它是唯一 oracle**;端口单测里「重跑原件」的用例在原件缺失时 skip,corpus 契约用例照常执行。
- **门禁耗时**(五轮,同机同刻,门禁清单从 `GATE_SCRIPTS` 派生):中位 **22194.9 ms → 2258.2 ms**(约 **9.8 倍**);按负载归一后 **13105.0 ms → 2191.8 ms**(约 **6.0 倍**)。逐门禁中位:命名 2819.6 → **61.1 ms**、字段 3778.7 → **51.3 ms**、追溯 11046.9 → **49.8 ms**。
- **单测耗时**:套件中位 **122002.3 ms → 31896.5 ms**(约 **3.8 倍**,用例 122 → **162**)。瓶颈本来就与规则数量无关,而是「每个用例 fork 一次 bash 门禁」与「重复跑全门禁」。
- **CRLF 口径**:bash 原件经 MSYS awk 以**文本模式**读文件(行尾 CR 被吃掉);端口在 `read_lines()` 里显式去掉行尾 CR(实测最多去 2 个)以等价。corpus 新增 **4 条 CRLF 用例**(golden 仍只能由 bash 原件采集)。
- **验收脚本写回保持 LF**:`scripts/acceptance/agent-first-acceptance.py` 的 8 处 `write_text` 显式 `newline="\n"` —— Windows 默认会把仓内制品写成 CRLF,违反 `.gitattributes` 的 `* text=auto eol=lf`,并让验收脚本**不可重复执行**。
- **阶段参数语义不变**:`--stage` 只对 `scripts/check-md-schema.py` 有效,其余门禁收到即 `exit 2`。
- **已知偏差(已豁免,见需求集修订记录)**:行尾 **≥3 个连续 CR** 的形态下,端口比原件多报 4 条违规(方向是**更严**,不是漏判);该形态无任何仓内写路径可产生。

### 8.4 本轮(Round 5 · 任务派发系统 · CLI 面)

- **工具数 22 → 25**:库 7 → 10(新增 `scripts/lib/tasks.py` / `scripts/lib/brief.py` / `scripts/lib/ledger.py`);顶层 10 与验收 5 不变。理由登记在契约 §7 C-1 / C-6 / C-11 与接口冻结 §3.6。
- **`scripts/ssdctl.py` 新增 `task` 二级子命令 6 个**:`scan` / `list` / `dispatch-plan` / `brief` / `advance` / `verify` ⇒ 子命令总数 6 → 12。命令清单的**唯一真源仍是 `AGENTS.md` §3.6**,本文件只留速查(§3 第 12 条)。
- **状态格唯一写者**:`task advance` 是任务表「状态」格的**唯一**写入口 —— 原子替换该格、其余列与其它行逐字不动(原语 = `scripts/lib/artifacts.py` 的 `apply_task_state`);`task scan` / `list` / `dispatch-plan` / `brief` / `verify` **只读**。
- **`--to Done` = 三合取**:机器腿(判据项集内 `criteria:` / `script:` 全绿 + 层门禁 exit 0)∩ 人工腿(制品 `## 复审 (Review)` 段由**人**署名 —— `agent:` 署名不算)∩ 未越界(实际改动文件 ⊆ 已派任务声明写集并集)。任一腿不满足 ⇒ 退出码非 0、**指名缺哪条腿**、**状态格不写**。
- **attempt 账本**:`.swarm/runtime/tasks/attempts.jsonl`(gitignored、append-only)由 `scripts/lib/ledger.py` 存取;账本 `status` 词表 = `claimed|running|succeeded|failed`,与**任务状态机**(`Todo|Doing|Done|Blocked|Dropped`)是两个轴,不混用。
- **`task` 系列不进 `GATE_SCRIPTS`**,理由:它是 Change 级的调度命令,不是制品格式门禁;**层门禁仍由 `gate` 承担**,两套门禁各留各的证据(`task verify` 只报越界,不跑层门禁)。

### 8.5 本轮(Round 5 · C-19 · 权威清单一致性检查进门禁)

- **门禁脚本数 7 → 8**:新增 `scripts/check-checklists.py`(第 8 条,顺序在 `sync-test-index --check` 之后);门禁清单真源仍是 `scripts/lib/commands.py` 的 `GATE_SCRIPTS`。
- **工具数 25 → 28**:顶层 10 → 11(新增这条门禁脚本 `scripts/check-checklists.py`)、库 10 → 12(变更单 C-16 的 per-Change 判据加载模块 `scripts/lib/change_criteria.py` 与变更单 C-15 的清单人工行模块 `scripts/lib/checklists.py`,均与本轮并行落盘)、验收 5 不变。三条理由均登记在契约 §7(C-15 / C-16 / C-19),与 §7 的封顶数字一致。
- **检查对象**:四份权威清单 `schema/{prd,tech_design,plan,test_case}-checklist.md` 与 `schema/criteria.json` 的层判据集**逐字一致** —— 判据项 id 集合双向相等、「要求」列 == 判据 title、判定方由来源派生(不可手改)、GATE-* 形态与层码、脚本项引用的脚本真实存在、变更记录首行日期形如 YYYY-MM-DD、四份清单判据项两两不相交且不得混入 repo 层判据。
- **判据集只读 `schema/criteria.json`**:不 glob `schema/*.json`,免得把别的 json 误当判据集。
- **退出码口径**:0 = 通过 / 1 = 存在违规 / 2 = 用法或环境错误(判据集缺失即退 2,**不静默放行**)。
- **独立门禁**:不 import `scripts/lib/` 下的任何库(与 §2.2 的「独立门禁不反向依赖库」规则一致);`--stage` 收到即退 2(与阶段无关)。
- **单测**:`scripts/tests/test_check_checklists.py` 用**自造夹具**(从判据集生成清单)证明判据有区分力 —— 判据项 id 越层、「要求」列与 title 不逐字相等、判定方手改、GATE-* 形态、清单缺失 = 违规、判据集缺失 = 退 2,都能让门禁转红并指名。

### 8.6 本轮(Round 15 · 写入安全 / 停滞检测 / 决策快照)

- **工具数不变(仍是 28)**:本轮**没有新增工具文件** —— 改动全部落在既有 `scripts/lib/commands.py` / `scripts/ssdctl.py` / `scripts/ssdctl.sh` 与既有测试文件里;`task` 子命令 **6 → 7 个**(新增 `reconcile`)。命令清单的**唯一真源仍是 `AGENTS.md` §3.6**,本文件只留速查(§3 第 12 条)。
- **写盘原子化**:任务状态格与层制品状态块一律走**同目录临时文件 + `os.replace`**(原语 = `scripts/lib/commands.py` 的 `_atomic_write_bytes`);失败时清掉临时文件、目标文件保持原样 —— **不留半截文件**。
- **写前重读比对(决策快照)**:写盘前把**决策输入**(层侧 = 目标制品 + 上游制品 + 兄弟制品 + 层判据集;任务侧 = Plan 制品 + 层判据集 + per-Change 判据集)的**内容摘要**与校验时取的快照逐字比对,**漂移 ⇒ 拒绝写入**(退出码 1、零写入、逐条指名漂移了哪个输入)。比对以**内容摘要**为准(不是 mtime):`git checkout` 之类只动时间戳不动内容,不应被误判成漂移。
- **任务侧写序 = attempt 账本先写、状态格后写**:账本是 append-only 的事实流(缺行不可补写),状态格是可重算的投影(可重跑续上)。**已知取舍**:状态格写失败时该 attempt 的基线已入账本 ⇒ 该 attempt 可能提前豁免本应被越界腿点名的文件;缓解 = 退出码 1 + 消息指名「attempt 已入账本,状态格未写 ⇒ 重跑同一条 `task advance` 续上」。
- **停滞检测**:`task verify --json` 的 `warnings` 通道新增一类告警 —— 停在 `Doing` 且 attempt 账本静默超过阈值(缺省 **24 小时**;`--timeout` 或环境变量 `SSD_TASK_STALL_TIMEOUT_SECONDS` 覆盖)的任务逐项指名;**载荷键集合不变**(`plan` / `baseline` / `changed` / `allowed_write_sets` / `out_of_bounds` / `ok` / `warnings`)。
- **`task reconcile`**:默认**只列、零写入**;`--reclaim` 才把停滞任务回收到 `Blocked`(证据 `stalled:<最后活动时间>`),且**走 `task advance` 同一条写路径**(状态格唯一写者不变)。回收行**沿用原 attempt 的基线**(不重采当前脏文件集)—— 否则基线并集语义会让越界腿对停滞任务永久失明。**回收必须由人显式触发**,仓内不做常驻监控。
- **`task` 系列仍不进 `GATE_SCRIPTS`**:理由同 §8.4(它是 Change 级调度命令,不是制品格式门禁)。
