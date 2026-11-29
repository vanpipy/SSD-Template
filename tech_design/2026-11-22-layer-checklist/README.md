# Tech Design: 分层制品交付自检清单 (layer-checklist)

> **状态**: Ready
> **状态主体**: agent:td-author
> **状态时间**: 2026-11-27T09:23:50+08:00
> **状态依据**: criteria:TD-SECTIONS,TD-STATE-VALUE,TD-SUBFILE-GATE,TD-SUBFILE-CHANGELOG,TD-KD-DECLARED,TD-SCENE-REF,TD-KD-REF,TD-NO-PLACEHOLDER
> **来源 PRD**: [../../prd/2026-11-22/layer-checklist.md](../../prd/2026-11-22/layer-checklist.md)
> **创建日期**: 2026-11-27
> **最后更新**: 2026-11-27

## 摘要 (Summary)

本 TD 设计「每层规格产物一份可直接勾选的自检清单」: 该层的机器必填项在 `schema/` 侧有一份权威清单文件, 产物入口文件内以 `## 自检清单 (Self-Check)` 段实例化该清单并逐行勾选, 结论块逐条转录既有门禁脚本的输出。清单项与机器必填项 1:1 对应 (判据 id 原样, 或 `GATE-<层码>-<两位序号>`), 缺项结论固定写作 `缺失:<标识>` 并附机器消息原文。机器判定仍由既有脚本承担: 本设计不新增、不修改任何校验脚本, 不改状态枚举与状态机。

## 实现基线 (Implementation Baseline)

> 不适用: 本项目无关联代码仓

## Context (现状边界)

### 业务诉求

上游 PRD `prd/2026-11-22/layer-checklist.md` 要求: 每份 PRD / Tech Design / Plan / Test Case 产物都带一份可直接勾选的自检清单 (AC-1); 缺项时结论必须指出缺哪一项 (AC-2); 全勾选时该层校验脚本退出码为 0 (AC-3); `schema/**` 必填项增删时清单可在同一次提交内同步更新 (AC-4)。PRD 同时把「不新增或修改校验脚本」「不改状态枚举与状态机」「不做 UI」列为不在范围内, 并写明「机器判定仍由既有脚本承担」。

### 现状边界 (2026-11-27)

| 仓库 | 标识 | 已实现 | 未实现 | 相关端点 |
|------|------|--------|--------|----------|
| 本仓 (spec 仓) | A | 判据引擎 `schema/criteria.json` (prd 21 / td 12 / plan 22 / test-case 13 条判据); 门禁脚本 `scripts/check-md-schema.py`、`scripts/check-traceability.py`、`scripts/check-naming.py`、`scripts/check-doc-links.py`; 四层模板 `schema/prd.md`、`schema/tech_design/`、`schema/plan.md`、`schema/test_case.md` | 产物侧无自检清单段; `schema/` 侧无权威清单文件; 「缺哪一项」没有统一书写载体 | 无 HTTP 端点; 仓内 CLI 三条: `scripts/ssdctl.py criteria` / `gate` / `advance` |

### 硬约束

| 约束 | 来源 | 对本设计的影响 |
|------|------|----------------|
| 不新增、不修改任何校验脚本 | PRD `## 不在范围内 (Out of Scope)` | 清单不携带判定逻辑; 结论只能转录既有脚本输出; 不新写解析器 |
| 不改状态枚举与状态机 | PRD `## 不在范围内 (Out of Scope)` | 四态 Draft / Ready / Implemented / Deprecated 不变; 推进仍只走 `scripts/ssdctl.py advance` |
| 不做勾选界面 | PRD `## 不在范围内 (Out of Scope)` | 清单是 markdown 段, 勾选由作者在文本层完成 |
| 机器判定仍由既有脚本承担 | PRD `## 不在范围内 (Out of Scope)` | 自检结论是脚本输出的人工转录, 不得由清单自行判定 |
| 本仓 0 关联代码仓 | `AGENTS.md` §1.1 / §1.6 | 实现基线写单行声明; 现状断言改引仓内文档路径 |

### 软约束

| 约束 | 来源 | 影响 |
|------|------|------|
| 判据项 id 沿用 `schema/criteria.json` 的 `id` | 与判据引擎对齐 | 判据增删须同提交同步清单行, 否则清单集合与判据集合漂移 |
| 门禁项 id 用 `GATE-<层码>-<两位序号>`, 层码取 PRD / TD / PLAN / TC | 本设计 | 同一层内序号重排必须同步改文档; 引用方按 id 引用, 不按序号引用 |
| 自检清单段固定放在产物入口文件、`## 复审 (Review)` 段之前 | 本设计 | 位置固定, 便于人工与脚本按同一约定定位 (本设计不新增脚本) |

## 子文件导航

| 子文件 | 内容 | 关键编号 |
|--------|------|----------|
| `ards.md` | 方案空间 (4 个候选)、KD 决策、Spikes 与 Pivot Triggers、风险与回滚 | KD-1 ~ KD-6 |
| `apis.md` | 文档接口契约、取证 CLI 契约、枚举与组装规则、时序图 | 接口 1 ~ 接口 5 / SYS-1 / SYS-2 / MOD-1 ~ MOD-2 |
| `data-model.md` | 清单项 / 产物实例 / 实例行 / 结论条目 / 判据引用的数据模型与 ER 图 | 实体 ARTIFACT / SELFSECTION / ITEM / CONCLUSION / MISSINGITEM / AUTHORITY |

## 场景映射 (Scenario Mapping)

| PRD 场景 S-n | 步骤 | 动作 | 组件 | 数据模型 | 时序图 |
|--------------|------|------|------|----------|--------|
| S-1 产出自检清单并给出缺项结论 | 1 | 读取该层的权威清单文件, 展开机器必填项全集 | 权威清单文件 | AUTHORITY / ITEM | MOD-1 |
| S-1 | 2 | 在产物入口文件写 `## 自检清单 (Self-Check)` 段, 逐行复制并勾选 | 产物自检清单段 | SELFSECTION / ITEM | MOD-1 |
| S-1 | 3 | 跑既有门禁脚本, 把未通过判据的消息原文转录进结论块 | 既有门禁脚本 | CONCLUSION / MISSINGITEM | SYS-1 |
| S-1 (But) 缺 `## 不在范围内 (Out of Scope)` | 4 | 脚本报「缺少必填段」时, 结论逐条写 `缺失:不在范围内` 并附消息原文 | 结论块 | CONCLUSION / MISSINGITEM | SYS-1 |
| S-2 全勾选后该层脚本退出码为 0 | 5 | 全勾选后跑该层脚本核对退出码; 不一致按清单与机器契约漂移的缺陷闭环 | 既有门禁脚本 | ITEM / CONCLUSION | SYS-1 |
| S-3 `schema/**` 必填项增删后清单同提交同步 | 6 | 同一提交内改权威清单文件、该层模板、产物实例 | 权威清单文件 | AUTHORITY / ITEM / SELFSECTION | MOD-2 |

### 完整性核对

- [x] PRD 的全部场景 (S-1 / S-2 / S-3) 已映射到本 TD 的步骤
- [x] S-1 的 But 分支 (缺 `## 不在范围内 (Out of Scope)`) 映射为独立步骤 4
- [x] 每个步骤都能回溯到数据模型实体与时序图编号
- [x] 步骤编号连续且唯一, 无重复、无跳号

## 质量保证 (Quality)

### 指标 (Metrics)

| 指标 | 目标值 | 采集方式 | 冷启动 / 首笔保护 |
|------|--------|----------|------------------|
| 清单项覆盖率 | 100% | 权威清单行数 = 判据条数 + 模板门禁条数 + 脚本必填条数, 实施提交内人工比对 | 首笔: 权威清单文件未落地时该项记「不适用」, 不计入目标值 |
| 缺项可定位率 | 100% | 每条缺失条目同时含标识 (判据 id 或 GATE 项 id) 与机器消息原文 | 首笔: 无缺失项时记「无缺失」, 不视为证据 |
| 结论与脚本一致率 | 100% | 结论块记录的命令与退出码 = 同一次 `scripts/ssdctl.py gate` 的实跑结果 | 首笔: 脚本未跑时结论写「未执行」, 不得写「通过」 |
| 同提交同步达成率 | 100% | `schema/**` 必填项增删的提交同时含权威清单文件变更 | 首笔: 清单文件建立之前的提交不适用 |
| 新产物清单落地率 | 100% | 复审人按 `## 自检清单 (Self-Check)` 段逐行核对 | 首笔: 存量产物不计入分母 |

### 降级策略 (Fallback Strategy)

- 权威清单文件尚未落地时: 产物按本 TD 给出的清单项 id 直接内联一份清单段, 并在结论块注明「权威清单文件待实施提交落地」。
- 判据 id 集合变化时: 先补行后删行, 保证任一时刻清单项集合不小于机器必填项集合。
- 脚本输出粒度不足以定位到具体项时: 结论写 `缺失:无法定位` 并附脚本原始输出行, 不得写「全部通过」。
- 结论无法取得时: 结论值写 `未执行` 并写明原因, 对应清单行一律不勾选。

### 错误处理 (Error Handling)

- 该层脚本退出码非 0: 自检结论写 `不通过`, 逐条列出 `缺失:<标识> — <判据 id>: <机器消息原文>`。
- 该层脚本无法执行 (环境缺解释器等): 结论写 `未执行`, 写明失败原因, 不勾选任何行, 不声称通过。
- 判据 id 在清单里找不到对应行: 视为漂移缺陷, 以 `schema/criteria.json` 为准补行, 在同一次提交内闭环。
- 复审人发现清单项与脚本校验项不是同一集合: 退回实施, 不以人工判断覆盖机器结论。

**关联场景**: S-1
**引用决策**: KD-1

## 关联验证用例 (V-n)

### V-1: 自检清单实例与缺项结论

**覆盖**: S-1

| 项 | 内容 |
|----|------|
| 前置 | 该层权威清单文件已落地; 产物入口文件已写 `## 自检清单 (Self-Check)` 段 |
| 步骤 | 逐行复制权威清单行并勾选; 跑该层校验脚本; 把未通过项的消息原文转录进结论块 |
| 预期 | 清单行的项 id 集合 = 该层机器必填项全集; 每条缺失条目写成 `缺失:<标识> — <判据 id>: <机器消息原文>`; 缺 `## 不在范围内 (Out of Scope)` 时结论含 `缺失:不在范围内` |

### V-2: 全勾选与脚本退出码

**覆盖**: S-2

| 项 | 内容 |
|----|------|
| 前置 | 清单全部行已勾选, 结论写「通过」 |
| 步骤 | 跑 `scripts/ssdctl.py gate` |
| 预期 | 退出码为 0; 若退出码非 0, 说明清单与机器契约漂移, 按缺陷闭环而非改结论 |

### V-3: 同提交同步

**覆盖**: S-3

| 项 | 内容 |
|----|------|
| 前置 | `schema/plan.md` 新增一个必填段 |
| 步骤 | 在同一次提交内改权威清单文件、模板必填段与产物实例 |
| 预期 | 清单项数与该层脚本实际校验的必填项数一致; 缺该段时结论含 `缺失:<段名>` |

## 自检清单 (Self-Check)

> 本段是本 TD 自身的自检清单实例, 形态与实施后的产物实例一致。权威清单文件 `schema/tech_design-checklist.md` 尚未落地 (由实施提交创建), 因此本段的项集合以 `schema/criteria.json` 的 td 层 12 条判据、本仓 TD 模板门禁项、门禁脚本必填项为准。项 id 形态即类别: 判据 id 原样 = 判据项 (机器判), `GATE-TD-nn` = 模板门禁项 (复审人判) 或脚本项 (机器判), 两者在权威清单文件的来源列区分。

- [x] TD-SECTIONS — 四个必填段齐备 (摘要 / 门禁清单 / 复审 / 变更记录)
- [x] TD-STATE-VALUE — 状态取值属于 Draft / Ready / Implemented / Deprecated
- [x] TD-STATE-BLOCK — 状态块四行齐备 (状态 / 状态主体 / 状态时间 / 状态依据)
- [x] TD-STATE-SUBJECT — 状态主体形如 agent: 加标识
- [x] TD-STATE-TIME — 状态时间为 ISO 8601 时间戳
- [x] TD-STATE-BASIS — 状态依据为 criteria: 加判据 id 列表
- [x] TD-SUBFILE-GATE — 门禁清单段出现不少于 4 次
- [x] TD-SUBFILE-CHANGELOG — 变更记录段出现不少于 4 次
- [x] TD-KD-DECLARED — 至少一条 KD 决策段
- [x] TD-SCENE-REF — 至少一处关联场景引用
- [x] TD-KD-REF — 至少一处引用决策引用
- [x] TD-NO-PLACEHOLDER — 全文无占位符残留
- [x] GATE-TD-01 — 摘要 2-3 句讲清方案
- [x] GATE-TD-02 — 三个必填子文件存在且各自门禁清单通过
- [x] GATE-TD-03 — 实现基线段已填写 (0 代码仓写不适用声明)
- [x] GATE-TD-04 — 场景映射覆盖 PRD 全部场景与 But 分支, 完整性核对已勾选
- [x] GATE-TD-05 — 质量指标为具体数字且每个量化指标有冷启动 / 首笔保护答案
- [x] GATE-TD-06 — 跨文件引用 (KD / V / SYS / MOD) 已对账
- [x] GATE-TD-07 — README 计数复核按当前内容重算 (见计数复核段)
- [x] GATE-TD-08 — 复审四行已填且状态为 Ready
- [x] GATE-TD-09 — 探索深度声明已填且与实现状态匹配
- [x] GATE-TD-10 — Solution Space 候选不少于深度要求且每个有优 / 缺 / 成本评估
- [x] GATE-TD-11 — 方向选择总表每个决策点对应一个 KD
- [x] GATE-TD-12 — 每个 KD 有完整五段且备选方案不少于 2 个
- [x] GATE-TD-13 — KD 锚点为二级标题形式的 KD-序号 加名称
- [x] GATE-TD-14 — 技术栈段按仓库列明新增与复用模块及跨仓契约
- [x] GATE-TD-15 — Spikes 有验证计划且 Pivot Triggers 不少于 3 条
- [x] GATE-TD-16 — Gap 对比表覆盖选定仓库与跨仓且综述百分比与明细一致
- [x] GATE-TD-17 — 补全建议按优先级排序且 P0 项与 Plan 衔接
- [x] GATE-TD-18 — 每个风险有缓解策略并关联 Pivot Trigger
- [x] GATE-TD-19 — 回滚方案考量已填或显式声明无需回滚并给理由
- [x] GATE-TD-20 — 接口总览表与契约段一一对应
- [x] GATE-TD-21 — 每个接口有端点 / 方法 / 鉴权 / 调用方 / 触发时机五个基础字段
- [x] GATE-TD-22 — 每个接口有请求参数表 (类型 / 必填 / 校验规则)
- [x] GATE-TD-23 — 每个接口有全部响应变体 (成功 / 业务错误 / 系统错误 / 其他各一例)
- [x] GATE-TD-24 — 前后置条件与副作用显式声明
- [x] GATE-TD-25 — 字段类型具体且错误码有具体值
- [x] GATE-TD-26 — 枚举速查表覆盖所有字符串与整数枚举字段
- [x] GATE-TD-27 — 组装规则覆盖所有多接口组合场景
- [x] GATE-TD-28 — 时序图 SYS 覆盖所有跨模块场景
- [x] GATE-TD-29 — 模块级时序图 MOD 覆盖关键内部路径
- [x] GATE-TD-30 — 每张时序图有 Reference 与 Trigger 与 Notes 且编号唯一
- [x] GATE-TD-31 — Mermaid 语法可在 GitHub 渲染
- [x] GATE-TD-32 — ER 图存在且覆盖全部涉及实体
- [x] GATE-TD-33 — ER 图与数据结构明细一一对应且无孤儿实体
- [x] GATE-TD-34 — 每个模型有字段表与约束段与索引 / 主外键
- [x] GATE-TD-35 — 数据类型用具体类型而非泛指
- [x] GATE-TD-36 — 默认值显式化并标注来源
- [x] GATE-TD-37 — 与 PRD 场景的关系表已填写且每个实体可回溯到 PRD 场景
- [x] GATE-TD-38 — 关联场景 / 决策 / 时序图编号已填写
- [x] GATE-TD-39 — 四个必填子文件存在
- [x] GATE-TD-40 — 每个必填子文件各有一个门禁清单段
- [x] GATE-TD-41 — 每个必填子文件各有一个变更记录段
- [x] GATE-TD-42 — README 含场景映射段
- [x] GATE-TD-43 — data-model.md 含 erDiagram 或无数据模型变更声明句
- [x] GATE-TD-44 — README 复审块四行非空
- [x] GATE-TD-45 — README 含上游 PRD 相对路径引用
- [x] GATE-TD-46 — 目录与文件命名合规
- [x] GATE-TD-47 — 相对链接无死链

**自检结论**: 通过
**执行命令**: `python scripts/ssdctl.py criteria tech_design/2026-11-22-layer-checklist/README.md` (退出码 0); `python scripts/ssdctl.py gate` (退出码 0)
**缺失项**: 无

## 计数复核 (Count Audit)

| 文件 | 行数 |
|------|------|
| `README.md` | 245 |
| `ards.md` | 372 |
| `apis.md` | 449 |
| `data-model.md` | 216 |

> KD 数 = 6, OQ 数 = 4, 硬约束数 = 5, 软约束数 = 3, 风险数 = 5, 时序图数 = 4 (SYS-1 / SYS-2 / MOD-1 / MOD-2), 验证用例数 = 3 (V-1 / V-2 / V-3)

## 链接 (Links)

| 类型 | 标识 | 说明 |
|------|------|------|
| 来源 PRD | `../../prd/2026-11-22/layer-checklist.md` | 上游需求 (Ready) |
| 判据来源 | `schema/criteria.json` | td 层 12 条判据是本层机器必填项的权威来源 |
| 关联 Plan | `plan/2026-11-22-layer-checklist/layer-checklist.md` | 下游实施计划, 由 Plan 层产出后回填链接 |

## 门禁清单 (Completion Gate)

- [x] 摘要清晰, 2-3 句话讲清楚方案
- [x] 3 个必填子文件全部存在且各自门禁清单通过 (ards.md / apis.md / data-model.md)
- [x] 实现基线段已填写 (有代码仓时逐仓登记分支 + SHA + 核对项; 0 代码仓时写「不适用」声明)
- [x] 场景映射表覆盖 PRD 全部场景 + But 分支, 完整性核对已勾选
- [x] 质量指标全部为具体数字, 且每个量化指标有冷启动 / 首笔保护答案
- [x] 所有跨文件引用 (KD / V / SYS / MOD) 已对账
- [x] README 计数复核: 本文件与各子文件中的行数、KD 数、OQ 数、约束数、风险数按当前内容重新统计, 不沿袭旧值
- [x] `## 复审 (Review)` 四行 (评审人 / 评审日期 / 评审结论 / 评审方式) 已由 agent 按 `schema/criteria.json` 判据填写, 状态从 `Draft` 改为 `Ready`; `评审人` 写 `agent:td-author`

## 复审 (Review)

> **评审人**: agent:td-author
> **评审日期**: 2026-11-27
> **评审结论**: 通过
> **评审方式**: 自动判据

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-11-27 | 初始: README.md (v4 结构) — 分层制品自检清单的入口文件、场景映射、质量保证、自检清单实例与门禁清单 |
