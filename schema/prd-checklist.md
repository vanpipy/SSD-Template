# 权威清单: PRD 层自检清单

> **层码**: PRD
> **适用路径**: `prd/**`, `schema/prd.md`
> **判据集**: `schema/criteria.json` 的 `layer: "prd"` 判据集（共 21 条）

> 本文件是 PRD 层机器必填项的**权威清单**，层内唯一真源。产物入口文件以 `## 自检清单 (Self-Check)` 段逐行复制下表并逐行勾选。
> **判据项 id 与判据集逐字相等**，「要求」列与 `schema/criteria.json` 的 `title` 逐字相等 —— 判据增删或改写必须同提交同步本文件，否则两集合漂移。
> **判定方由「来源」派生，不可手改**：`判据项` → 机器；`模板门禁项` → 人工（复审人签）；`脚本项` → 机器。
> 脚本项行的「要求」列必须写出承担判定的脚本路径（仓内真实存在）—— 机器据此解析「机器」二字。
> 本文件**不写**判定规则、阈值与解析逻辑 —— 机器判定仍由既有脚本承担。

## 清单条目 (Checklist Items)

| 项 id | 来源 | 要求 | 判定方 |
|------|------|------|--------|
| PRD-SECTIONS | 判据项 | PRD 必填 5 段齐全(为什么 / 目标 / 场景 / 不在范围内 / 复审) | 机器 |
| PRD-STATE-VALUE | 判据项 | 状态块首行取值只能是 4 态之一 | 机器 |
| PRD-STATE-BLOCK | 判据项 | 状态块 4 行齐全(状态 / 状态主体 / 状态时间 / 状态依据);Draft 态后 3 行允许缺省, 故不阻断 | 机器 |
| PRD-STATE-SUBJECT | 判据项 | 状态主体只能是 agent:<id> 或 human:<handle>;agent 不得填 human: 前缀 | 机器 |
| PRD-STATE-TIME | 判据项 | 状态时间必须是带时区的 ISO-8601 时间戳 | 机器 |
| PRD-STATE-BASIS | 判据项 | 状态依据必须是 criteria: / external: 二选一 | 机器 |
| PRD-READY-01 | 判据项 | 验收标准必须写成带稳定 ID 的复选项 `- [ ] AC-n <文本>` | 机器 |
| PRD-CHECKBOX | 判据项 | 验收标准必须以复选框形式给出, 不得写成散文 | 机器 |
| PRD-AC-UNIQUE | 判据项 | AC-n 在本 PRD 内唯一 | 机器 |
| PRD-SCENARIO-LINES | 判据项 | 场景标题必须带稳定 ID `### 场景: S-n <名称>` | 机器 |
| PRD-S-UNIQUE | 判据项 | S-n 在本 PRD 内唯一 | 机器 |
| PRD-COVER-LINES | 判据项 | 每个场景必须写 `**覆盖**: AC-n, AC-n` 覆盖行 | 机器 |
| PRD-COVER-RESOLVE | 判据项 | 覆盖行引用的 AC-n 必须在本 PRD 内已声明 | 机器 |
| PRD-READY-02 | 判据项 | 每个 AC-n 至少被一个 S-n 的覆盖行覆盖 | 机器 |
| PRD-GIVEN-WHEN-THEN | 判据项 | 场景必须写 Given / When / Then 三段 | 机器 |
| PRD-REVIEW-BLOCK | 判据项 | 复审块 4 行齐全(评审人 / 评审日期 / 评审结论 / 评审方式) | 机器 |
| PRD-REVIEWER | 判据项 | 评审人取值只能是 agent:<id> 或裸 handle;禁止 human: 前缀 | 机器 |
| PRD-REVIEW-DATE | 判据项 | 评审日期为空(草稿)或 YYYY-MM-DD | 机器 |
| PRD-REVIEW-CONCLUSION | 判据项 | 评审结论取值只能是 通过 / 有条件通过 / 需返工(草稿可空) | 机器 |
| PRD-REVIEW-METHOD | 判据项 | 评审方式取值只能是 自动判据 / 人工介入 / 外部事实(草稿可空) | 机器 |
| PRD-NO-PLACEHOLDER | 判据项 | PRD 正文不得残留模板占位符 | 机器 |
| GATE-PRD-01 | 模板门禁项 | 「为什么 (Why)」段写明本 PRD 要解决的问题与期望目的，不写空话 | 人工 |
| GATE-PRD-02 | 模板门禁项 | 每条 AC-n 的表述可观察 / 可测量（能被一次执行判定真假） | 人工 |
| GATE-PRD-03 | 模板门禁项 | 场景的 Then 是可验证的具体条件，禁止「完成 XX」这类模糊表述 | 人工 |
| GATE-PRD-04 | 模板门禁项 | 场景与 AC 的覆盖关系语义正确（被覆盖的 AC-n 确是该场景要满足的验收标准） | 人工 |
| GATE-PRD-05 | 模板门禁项 | 「不在范围内 (Out of Scope)」段写明明确不做的项，不留空 | 人工 |
| GATE-PRD-06 | 模板门禁项 | 「链接 (Links)」段三条引用指向真实存在的上游 / 下游路径 | 人工 |
| GATE-PRD-07 | 模板门禁项 | 复审块的周期性复审表填了真实日期与「仍然重要 / 应当保留 / 可以删除」三项结论 | 人工 |
| GATE-PRD-08 | 模板门禁项 | 头部「负责人 / 创建日期 / 最后更新」三行填真实值，不留占位 | 人工 |
| GATE-PRD-09 | 模板门禁项 | 「变更记录 (Change Log)」首行是真实日期与真实变更描述 | 人工 |
| GATE-PRD-10 | 脚本项 | `scripts/check-md-schema.py` — 校验 PRD 产物的必填段、状态块、复审块与场景格式 | 机器 |
| GATE-PRD-11 | 脚本项 | `scripts/check-naming.py` — 校验仓内目录与文件的命名规范 | 机器 |
| GATE-PRD-12 | 脚本项 | `scripts/check-traceability.py` — 校验 PRD 场景与下游 Tech Design 的双向追溯覆盖 | 机器 |
| GATE-PRD-13 | 脚本项 | `scripts/check-doc-links.py` — 校验文档内的链接指向仓内真实存在的目标 | 机器 |
| GATE-PRD-14 | 脚本项 | `scripts/check-transactions.py` — 校验 transaction/ 记录、引用与派生五态 | 机器 |

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-28 | 初始落地：判据项 21 条 / 模板门禁项 9 条 / 脚本项 5 条 |
| 2026-12-21 | 脚本项改挂 check-transactions.py；删除 PRD 台账 |
