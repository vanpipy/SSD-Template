# 权威清单: Plan 层自检清单

> **层码**: PLAN
> **适用路径**: `plan/**`, `schema/plan.md`
> **判据集**: `schema/criteria.json` 的 `layer: "plan"` 判据集（共 25 条）

> 本文件是 Plan 层机器必填项的**权威清单**，层内唯一真源。产物入口文件以 `## 自检清单 (Self-Check)` 段逐行复制下表并逐行勾选。
> **判据项 id 与判据集逐字相等**，「要求」列与 `schema/criteria.json` 的 `title` 逐字相等 —— 判据增删或改写必须同提交同步本文件，否则两集合漂移。
> **判定方由「来源」派生，不可手改**：`判据项` → 机器；`模板门禁项` → 人工（复审人签）；`脚本项` → 机器。
> 脚本项行的「要求」列必须写出承担判定的脚本路径（仓内真实存在）—— 机器据此解析「机器」二字。
> 本文件**不写**判定规则、阈值与解析逻辑 —— 机器判定仍由既有脚本承担。

## 清单条目 (Checklist Items)

| 项 id | 来源 | 要求 | 判定方 |
|------|------|------|--------|
| PLAN-SECTIONS | 判据项 | Plan 必填段齐全(变更清单 / 跨文件引用对账 / 验证用例 / 业务约束 / 完成检查 / 复审 / 变更记录) | 机器 |
| PLAN-STATE-VALUE | 判据项 | 状态块首行取值只能是 4 态之一 | 机器 |
| PLAN-STATE-BLOCK | 判据项 | 状态块 4 行齐全;Draft 态后 3 行允许缺省, 故不阻断 | 机器 |
| PLAN-STATE-SUBJECT | 判据项 | 状态主体只能是 agent:<id> 或 human:<handle> | 机器 |
| PLAN-STATE-TIME | 判据项 | 状态时间必须是带时区的 ISO-8601 时间戳 | 机器 |
| PLAN-STATE-BASIS | 判据项 | 状态依据必须是 criteria: / external: 二选一 | 机器 |
| PLAN-CHANGE-ENTRIES | 判据项 | 变更清单必须写 `### Change #N:` / `#### Change #N:` 条目 | 机器 |
| PLAN-V-ENTRIES | 判据项 | 验证用例必须写 `### V-n: <名称>` 条目 | 机器 |
| PLAN-V-UNIQUE | 判据项 | V-n 在本 Plan 内唯一 | 机器 |
| PLAN-V-SCENE-LINES | 判据项 | 每个 V 用例必须声明它覆盖的上游 PRD 场景 `**场景**: S-n` | 机器 |
| PLAN-IDREF-COLUMNS | 判据项 | 跨文件引用对账表必须是 6 列(引用类型 / 标识 / 来源 / 已对账 / 备注 / 覆盖) | 机器 |
| PLAN-IDREF-CHECKED | 判据项 | 对账表每一行必须已勾选 `[x]` 且「覆盖」列非空 | 机器 |
| PLAN-IDREF-UNCHECKED | 判据项 | 对账表不得残留未勾选 `[ ]` 的行 | 机器 |
| PLAN-IDREF-EMPTY-COVER | 判据项 | 已勾选的对账行「覆盖」列不得为空 | 机器 |
| PLAN-COVERAGE-S | 判据项 | 每个上游 PRD 场景 S-n 至少被一个 V-n 经 `**场景**:` 声明覆盖(跨文档求值);且每个 V-n 声明必须自带至少一条 `**场景**:` 行 | 机器 |
| PLAN-B-CONSTRAINTS | 判据项 | 业务约束必须带稳定 ID `- B-n <约束>` | 机器 |
| PLAN-B-UNIQUE | 判据项 | B-n 在本 Plan 内唯一 | 机器 |
| PLAN-REVIEW-BLOCK | 判据项 | 复审块 4 行齐全(评审人 / 评审日期 / 评审结论 / 评审方式) | 机器 |
| PLAN-REVIEW-CONCLUSION | 判据项 | 评审结论取值只能是 通过 / 有条件通过 / 需返工(草稿可空) | 机器 |
| PLAN-REVIEW-METHOD | 判据项 | 评审方式取值只能是 自动判据 / 人工介入 / 外部事实(草稿可空) | 机器 |
| PLAN-GATE-LAYERS | 判据项 | 完成检查必须覆盖实现层 / 验证层 / 引用层 / 流程层 4 层 | 机器 |
| PLAN-NO-PLACEHOLDER | 判据项 | Plan 正文不得残留模板占位符 | 机器 |
| PLAN-TASK-COLUMNS | 判据项 | 变更索引表头必须是 7 列（不含任务状态） | 机器 |
| PLAN-TASK-STATE | 判据项 | 变更索引不得设置任务「状态」列（状态只由任务事件账本派生） | 机器 |
| PLAN-TASK-VERIFY-ENTRY | 判据项 | 变更索引表的「验证」列条目必须是 V-n / criteria:<id> / script:<id> / script:<id>@<标识> | 机器 |
| GATE-PLAN-01 | 模板门禁项 | 「参考 Test Cases」可选行:填了必须是仓内真实存在且以 test_cases/ 开头的路径,不适用就删除整行 | 人工 |
| GATE-PLAN-02 | 模板门禁项 | 每个 Change 的变更描述写全新增 / 修改 / 删除三要素,策略约束至少写一条明确的「不做」 | 人工 |
| GATE-PLAN-03 | 模板门禁项 | 每个 V 用例写全 Given / When / Then 三行,Then 是可验证的具体条件,不写「完成 XX」这类无法判定的表述 | 人工 |
| GATE-PLAN-04 | 模板门禁项 | 业务约束 B-n 覆盖前置条件 / 不变量 / 后置条件 / 副作用四类 | 人工 |
| GATE-PLAN-05 | 模板门禁项 | 开发约束表的并发 / 事务边界 / 幂等性 / 重试 / 超时五项填实值,不留占位 | 人工 |
| GATE-PLAN-06 | 模板门禁项 | TDD 执行流程段写明 Red → Green → Refactor 三阶段的真实执行证据 | 人工 |
| GATE-PLAN-07 | 模板门禁项 | 跨文件引用对账表每行的「覆盖」列填被该行引用条目覆盖的稳定 ID 集合,不是只勾选 | 人工 |
| GATE-PLAN-08 | 模板门禁项 | 完成检查四层(实现层 / 验证层 / 引用层 / 流程层)的每个检查项逐项已确认 | 人工 |
| GATE-PLAN-09 | 模板门禁项 | 「无遗留」项已确认:正文无未解决的待办标记 | 人工 |
| GATE-PLAN-10 | 模板门禁项 | 「变更记录」首行是真实日期与真实变更描述 | 人工 |
| GATE-PLAN-11 | 脚本项 | `scripts/check-md-schema.py` — 校验 Plan 产物的必填段、状态块、复审块与变更索引表字段 | 机器 |
| GATE-PLAN-12 | 脚本项 | `scripts/check-naming.py` — 校验仓内目录与文件的命名规范 | 机器 |
| GATE-PLAN-13 | 脚本项 | `scripts/check-traceability.py` — 校验 PRD 场景与 Plan 验证用例的双向追溯覆盖 | 机器 |
| GATE-PLAN-14 | 脚本项 | `scripts/check-doc-links.py` — 校验文档内的链接指向仓内真实存在的目标 | 机器 |

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始落地：判据项 25 条 / 模板门禁项 10 条 / 脚本项 4 条 |
| 2026-12-21 | 变更索引移除任务状态列；任务状态改由事件账本派生 |
