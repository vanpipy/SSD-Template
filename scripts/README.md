# scripts/ —— 脚本清单的唯一真源

本文件（`scripts/README.md`）登记本仓全部脚本的职责、调用形态、退出码与修改时的联动点。其它文档只保留入口指针；
运行时机由 [WORKFLOW.md](../WORKFLOW.md) §6 定义，命令参数由 [AGENTS.md](../AGENTS.md) §3.6 定义。

## 1. 调用链与约定

- 唯一公开入口：`bash scripts/ssdctl.sh <子命令>`。包装器解析当前 shell 可执行的 Python 解释器并透传 `scripts/ssdctl.py`；`--python` 只打印该 shell 可用的绝对路径，WSL 与 PowerShell 的路径不可互传。
- 退出码统一为 `0` 通过、`1` 业务校验失败、`2` 用法或环境错误。标准库实现；写盘只发生在显式命令中，状态与任务状态只能经 `ssdctl` 写入。
- 门禁脚本清单的唯一真源是 `scripts/lib/commands.py` 的 `GATE_SCRIPTS`；CI 与本地都经 `ssdctl gate --json` 消费，不另列清单。
- 新增脚本必须登记到本文件。工具与测试预算由当前脚本树及仓内索引测试约束；本文不另抄会随实现漂移的数量。

## 2. 顶层入口

| 路径 | 职责 | 退出码 / 调用 |
|------|------|---------------|
| `scripts/ssdctl.sh` | 解释器解析包装器与唯一公开入口 | 透传 `ssdctl.py`；无可用解释器为 2。`bash scripts/ssdctl.sh --python` 打印当前 shell 可执行解释器绝对路径 |
| `scripts/ssdctl.py` | CLI 参数定义与调度：`scan` / `criteria` / `gate` / `advance` / `queue` / `verify` / `task` / `transaction` | 0 成功，1 业务失败，2 用法或环境错误；子命令表见 AGENTS.md §3.6 |

## 3. 同步脚本

| 路径 | 职责 | 调用形态与退出码 |
|------|------|-----------------|
| `scripts/sync-stats.py` | 从 PRD / Tech Design 与可选 Test Case 的实际状态块再生根 README `prd-stats` 块；不写规格、不维护台账 | `"$PY" scripts/sync-stats.py [--json] [--root DIR] [--check]`；0 通过/已更新，1 漂移或违规，2 环境错误。写模式只改 README 统计块；CI 用 `--check` |
| `scripts/sync-test-index.py` | 再生可选层 `test_cases/_index.md` 的索引块 | `"$PY" scripts/sync-test-index.py [--json] [--root DIR] [--check]`；0/1/2；目录不存在时跳过并退 0 |
| `scripts/deep-scan.py` | 可选 `deep/` 理解底座的语料指纹与清单扫描 | `"$PY" scripts/deep-scan.py [--root <repo>] [--index <path>] [--quiet]`；0 成功，1 真实错误，2 用法错误；不改 `deep/` 之外的文件 |

## 4. 门禁（清单与顺序取自 `GATE_SCRIPTS`）

`scripts/lib/commands.py` 的 `GATE_SCRIPTS` 是实时顺序的唯一真源；入口脚本不在此另存一份可能过期的快照。每次 `gate` 还会执行仓库层判据与制品判据自洽检查。

| 路径 | 职责 | 调用形态与退出码 |
|------|------|-----------------|
| `scripts/check-naming.py` | 目录与文件命名、层结构；`transaction/` 不是规格层，仅由事务检查器校验 | `"$PY" scripts/check-naming.py [--json] [--root DIR] [TARGET]`；0/1/2 |
| `scripts/check-md-schema.py` | PRD / Tech Design / Test Case 的必填段、状态枚举、阶段感知；唯一接受 `--stage` 的门禁 | `"$PY" scripts/check-md-schema.py [--json] [--root DIR] [--stage draft\|ready\|implemented\|deprecated] [TARGET]`；0/1/2 |
| `scripts/check-traceability.py` | 跨文件引用闭环与 PRD 关联矩阵：场景、KD/V、`supersede` ↔ `Deprecated`；矩阵节点必须是实际存在的 `prd/...md` 路径 | `"$PY" scripts/check-traceability.py [--json] [--root DIR] [TARGET]`；0/1/2 |
| `scripts/check-repo-baseline.py` | Tech Design `## 实现基线` 的 6 列与实际代码仓状态；0 代码仓的 `不适用` 跳过 | `"$PY" scripts/check-repo-baseline.py [--json] [--root DIR] [--max-age-days N] [TARGET]`；0/1/2 |
| `scripts/check-doc-links.py` | 受版本控制 Markdown 的相对链接死链；外链不检查 | `"$PY" scripts/check-doc-links.py [--json] [--root DIR]`；0/1/2 |
| `scripts/check-transactions.py` | 校验 `transaction/`：命名、序号、字段、引用路径、任务、派生五态与关闭前提；目录不存在时跳过并退 0 | `"$PY" scripts/check-transactions.py [--json] [--root DIR]`；0/1/2 |
| `scripts/check-tasks.py` | 校验 `task/` 定义、依赖与写集，并回放 `.swarm/runtime/task-events.jsonl`；目录不存在时跳过并退 0 | `"$PY" scripts/check-tasks.py [--json] [--root DIR]`；0/1/2 |
| `scripts/check-checklists.py` | 适用的权威清单与 `schema/criteria.json` 的层判据集一致性；独立门禁，不 import `scripts/lib` | `"$PY" scripts/check-checklists.py [--json] [--root DIR]`；0/1/2 |
| `scripts/sync-test-index.py` | 见 §3；在门禁中以 `--check` 运行 | `--check` 漂移退 1 |

> **统计块回写义务**：任何新增、删除或改名 PRD / Tech Design / Test Case 后，运行
> `"$PY" scripts/sync-stats.py` 再生根 `README.md` 的 `<!-- prd-stats:begin -->` …
> `<!-- prd-stats:end -->` 统计块。它是派生视图，不是状态或资格依据，不能手改。

仓库文件不得含 CR 字节、不得残留冲突占位、`schema/**` 模板占位符只能出现在模板中：这些是
`schema/criteria.json` 的仓库层判据，由判据引擎执行，不另设门禁脚本。

## 5. 库（不单独执行）

| 路径 | 职责 |
|------|------|
| `scripts/lib/__init__.py` | 库包说明 |
| `scripts/lib/artifacts.py` | 制品发现、状态块 / 复审块的读取与幂等替换 |
| `scripts/lib/commands.py` | 各子命令实现、`GATE_SCRIPTS`、原子写与状态事务（不拆分） |
| `scripts/lib/criteria.py` | 判据引擎：加载 `schema/criteria.json` 并实现全部 kind |
| `scripts/lib/dispatch.py` | 层调度谓词：上游就绪、状态、标签等合取；只读制品状态 |
| `scripts/lib/paths.py` | 仓根与判据路径解析（唯一环境变量例外 `SSDCTL_CRITERIA`） |
| `scripts/lib/util.py` | 时间戳、内容哈希、`external:` 提取等纯函数 |
| `scripts/lib/taskboard.py` | `task/` 记录解析与校验、append-only attempt 账本、状态派生与可执行性判断；唯一任务写入口为 `ssdctl task` |
| `scripts/lib/transactions.py` | Transaction 记录解析、仓库校验、五态派生（含 `Withdrawing`）、独占创建追加、任务引用校验 |

## 6. 验收

| 路径 | 职责 |
|------|------|
| `scripts/acceptance/run-all-gates.sh` | CI 的门禁入口：消费 `ssdctl gate --json` 并渲染，不自带门禁清单 |
| `scripts/acceptance/clone-verify.sh` | 对提交后的 HEAD 做干净克隆验证（脚本自足、无仓外引用） |
| `scripts/acceptance/recheck.sh` | 合并前复跑：门禁、`scan --check`、单测与验收 |
| `scripts/acceptance/a17-e2e.sh` | 用 Symphony runner 与 DSH 后端跑端到端流程后再执行门禁；默认在仓外手动运行 |
| `scripts/acceptance/agent-first-acceptance.py` | 按实施契约的验收清单逐条检查；`--write` 会更新派生统计，随后核对工作区漂移 |

## 7. 测试

测试入口：`PY="$(bash scripts/ssdctl.sh --python)"; "$PY" -m unittest discover -s scripts/tests -t scripts/tests`。

`unittest discover` 是本次运行的权威清单，不在本文维护容易失效的数量；夹具在 `scripts/tests/fixtures/` 按组登记。规范变更时，由对应实现同步修订 golden 与规则标记；新增测试同时在本文件登记路径与职责。

| 测试路径 | 覆盖范围 |
|------|----------|
| `scripts/tests/_support.py` | 单元测试公共支撑，不单独执行 |
| `scripts/tests/test_acceptance_rules.py` | 验收规则对旧命令形态残留的判别性 |
| `scripts/tests/test_check_checklists.py` | 三份现行权威清单与层判据一致性 |
| `scripts/tests/test_check_md_schema_port.py` | Markdown 结构门禁的现行语料、覆盖与变异 |
| `scripts/tests/test_check_naming_port.py` | 命名门禁现行层规则、退役 Plan 拒绝与变异 |
| `scripts/tests/test_check_repo_baseline_port.py` | 实现基线门禁契约、已披露端口差异与制品探测 |
| `scripts/tests/test_check_traceability_port.py` | PRD 与 Tech Design、Test Case 的追溯契约 |
| `scripts/tests/test_drift_gates.py` | 任务、事务、CLI 与统计的漂移防线 |
| `scripts/tests/test_gate_json.py` | `ssdctl gate --json` 输出契约 |
| `scripts/tests/test_human_signature.py` | 人工直接编辑制品后的同一套状态推进 |
| `scripts/tests/test_implemented_specs.py` | PRD / Tech Design 同步进入 Implemented 的约束 |
| `scripts/tests/test_kinds.py` | 判据引擎各 kind 的通过与失败方向 |
| `scripts/tests/test_md_schema_gate.py` | Markdown 门禁规则的反证用例 |
| `scripts/tests/test_param_contract.py` | 判据参数契约反证 |
| `scripts/tests/test_placeholder_scope.py` | 占位符判据的适用作用域 |
| `scripts/tests/test_repo_scope.py` | 仓库级判据的通用行为 |
| `scripts/tests/test_scripts_hygiene.py` | 脚本路径、解释器、门禁清单与 `--stage` 卫生 |
| `scripts/tests/test_scripts_index.py` | 本索引、磁盘脚本与入口文档的一致性 |
| `scripts/tests/test_single_carrier.py` | 授权、控制面、CLI 与跨制品单一事实来源 |
| `scripts/tests/test_skills_layout.py` | 仓库 skill 目录的宿主可发现性 |
| `scripts/tests/test_sync_test_index_port.py` | Test Case 索引同步的契约 |
| `scripts/tests/test_taskboard.py` | Task 定义、事件回放、授权与任务门禁 |
| `scripts/tests/test_transactions.py` | Transaction 记录、解析、状态派生、CLI 与门禁 |

## 8. 新增脚本的规矩

1. 在本文件登记职责、调用形态、退出码与联动点；测试文件也登记，但不算工具。
2. 进门禁必须加入 `GATE_SCRIPTS`，然后同步本文件顺序、§4 条数与相关测试；不进门禁则写明理由。
3. 只用 0 / 1 / 2 退出码；先固定标准输出编码为 UTF-8、行尾为 LF。
4. 不硬编码机器路径或自带解释器探测，统一经 `bash scripts/ssdctl.sh --python`。
5. 不新增、改写或绕过判据与状态机；不在脚本里做 git 写操作。
6. 新逻辑必须有能红的单测；仓内文本规则沿用判据引擎唯一实现。

## 9. 边界

- 不手改规格状态、复审块、派生统计块或任务账本；`task/` 文件描述工作，状态只从账本与授权推导。
- `transaction/` 的记录只由 `transaction append` 追加、由 `transaction scan` 与门禁读取；脚本不把它投影成第二套任务或规格状态。
- 工具面预算由当前索引测试校验；调整时同步本文件、实现与索引测试。
