# Tech Design: csvfacts (csvfacts) — 导入前 CSV 事实检查

> **状态**: Implemented
> **状态主体**: agent:developer
> **状态时间**: 2026-12-29T00:12:09+08:00
> **状态依据**: external:csvfacts-local-merge-f3f65b582307bb6dbe6c7581153941f6bcaf643a
> **来源 PRD**: [../../prd/2026-12-28/csvfacts.md](../../prd/2026-12-28/csvfacts.md)
> **创建日期**: 2026-12-28
> **最后更新**: 2026-12-28

## 摘要 (Summary)

csvfacts 是一个零运行时依赖的 Python 3.11+ 命令行工具：把文件字节严格按 UTF-8（容许 BOM）解码，用标准库 `csv.reader` 解析逗号分隔逻辑记录，再用不可变报告对象承载列、行、空格与带位置的稳定问题代码。核心分析 `core.py` 不知道终端或颜色，CLI `cli.py` 只负责读取、渲染人类文本或版本化 JSON 并映射退出码。设计把“报告发现”和“文件不可读”分开：前者是成功的诊断（退出 0/1），后者没有报告（退出 2）。实现已在外部仓 feature/csvfacts-cli 通过 22 项本地 stdlib 测试；据[试点证据报告](../../pilot/2026-12-28-csvfacts/REPORT.md)，试点随后把该分支本地 `--no-ff` 合并到 main（`f3f65b5`），并在合并提交重跑 22 项测试通过。这是本地代理审查的集成，不是托管 PR，也无托管 CI 或独立人工审批。

## 实现基线 (Implementation Baseline)

| 仓库 | 分支 | SHA | 核对日期 | 核对项 | 状态 |
|------|------|-----|----------|--------|------|
| A | main | 678f380 | 2026-12-28 | 规格真源起点；未改 workflow/schema/生产脚本 | ✓ |
| B | feature/csvfacts-cli | cb54173 | 2026-12-28 | 实现、22 项测试、README 与本地 AGENTS 门禁 | ✓ |

## Context (现状边界)

csvfacts 面向没有数据质量平台的小团队：导入前需要可信、可脚本化、不会擅自改值的基本事实检查。仓库由本次试点新建于本地，远程托管不可用；质量由本地标准库测试和精确提交覆盖，不宣称托管 CI 或独立人工审批。

### 现状边界 (2026-12-29 合并后更新)

| 仓库 | 标识 | 已实现 | 未实现 | 相关端点 |
|------|------|--------|--------|----------|
| csvfacts | B | UTF-8 解码、CSV 解析、诊断、文本/JSON 渲染、stdlib 测试；本地 `--no-ff` 合并到 main（`f3f65b5`） | 宿主 PR/CI 与独立人工审批不可用 | 本地命令 `csvfacts check`，无网络端点 |

### 硬约束

| 约束 | 原因 | 验证方式 |
|------|------|----------|
| 仅 Python 标准库，版本下限 3.11 | 离线工作站可复制运行 | pyproject requires-python；导入清单和测试运行 |
| 不修改输入，不在报告暴露数据单元格 | 检查器必须安全、只读 | 源码审查；测试断言失败报告不含 secret 数据值 |
| 退出码 0 合法 / 1 内容无效 / 2 输入不可读 | shell 自动化必须区分诊断成功与操作失败 | CLI 子进程和内存流测试 |
| JSON schema_version=1、问题代码与键集合稳定 | 下游可锁版本消费 | 精确键集合、代码、记录的契约测试 |

### 软约束

| 约束 | 默认值 | 调整条件 |
|------|--------|----------|
| 人类输出措辞与缩进 | README 展示的稳定两空格版式 | 仅版本化变更并在测试说明理由 |
| 文件解析采用内存读取 | `Path.read_bytes()` 整文件 | 若支持大文件需新 PRD，评估流式与行号语义 |
| 空单元格仅统计宽度正确行 | 宽度不符只报 row_width | 避免对错位行作不可靠字段归属 |

## 子文件导航 (Sub-files)

| 关注点 | 文件 | 必填 | 说明 |
|--------|------|------|------|
| 架构决策 + 方案对比 | [ards.md](./ards.md) | 是 | KD-1..KD-4、备选、风险与回滚 |
| 接口 + 时序交互 | [apis.md](./apis.md) | 是 | CLI/JSON 全响应变体、错误、SYS-1、MOD-1 |
| ER 图 + 数据结构 | [data-model.md](./data-model.md) | 是 | Report/Issue 内存 DTO，无持久层 |
| 综合描述 | README.md | 是 | 基线、约束、场景映射、质量 |

## 场景映射 (Scenario Mapping)

| PRD 场景 S-n (或 FR-XXX) | 步骤 | 动作 | 组件 | 数据模型 | 时序图 |
|----------------------|------|------|------|----------|--------|
| S-1 健康文件预览 | 1 | 读取字节并严格 UTF-8 解码，CSV 解析并计数 | core.analyze_bytes | Report, Issue(空) | MOD-1 |
| S-1 健康文件预览 | 2 | 渲染 OK 文本或 schema v1 JSON，退出 0 | cli.main, renderers | Report | SYS-1 |
| S-2 引号字段与物理行 | 1 | csv.reader 合并逻辑记录，记录起始物理行 | core.analyze_bytes | Report, Issue | MOD-1 |
| S-2 引号字段与物理行 | 2 | 按逻辑记录计数、JSON ensure_ascii=False 输出 | cli.main | Report | SYS-1 |
| S-3 结构或编码异常 | 1 | 解码/解析失败或表头、逐行检查生成 Issue | core.analyze_bytes | Issue | MOD-1 |
| S-3 结构或编码异常 | 2 | 渲染 INVALID 与问题明细或 JSON，退出 1 | cli.main | Report, Issue | SYS-1 |
| S-4 输入不可读 | 1 | read_bytes 捕获 OSError，写 stderr，退出 2 | cli.main | 无 Report | SYS-1 |
| S-5 离线重复运行 | 1 | unittest 临时目录建夹具、运行 core 与 CLI | tests, core, cli | Report, Issue | MOD-1 |
| S-5 离线重复运行 | 2 | 无状态纯函数重跑，对同一字节产生相同输出 | core, cli | Report | SYS-1 |

### 完整性核对

- [x] PRD 场景 S-1 至 S-5 均已在表中
- [x] 正常文件、引号边界、异常结构、不可读输入和离线回归均有落点
- [x] 表中仅引用已定义的 SYS-1 与 MOD-1

## 质量保证 (Quality)

### 指标 (Metrics)

| 维度 | 指标 | 目标 | 测量方法 | 冷启动 / 首笔保护 |
|------|------|------|----------|-------------------|
| 正确性 | 标准库契约测试通过率 | 22/22，0 skipped | `python3 -m unittest discover -s tests -v` | 无缓存、无预热；每次调用完整读取并校验 |
| 可移植性 | 运行时第三方依赖数 | 0 | pyproject dependencies 为空；仅 stdlib 导入 | 不安装、不联网，检出即可用 |
| 诊断稳定性 | 版本化 JSON 键集合与枚举代码 | schema_version=1；8 类代码固定 | 精确键集合与逐代码表驱动测试 | 每次从零构造新 Report，无共享状态 |
| 资源边界 | 单次读入内存大小 | 等于文件 size_bytes；无副本持久化 | 实现只 read_bytes 一次并统计同一缓冲 | 大文件不保证流式，超内存时报读取错误而不产生半截报告 |

**关联场景**: S-1
**关联场景**: S-2
**关联场景**: S-3
**关联场景**: S-4
**关联场景**: S-5
**引用决策**: KD-1, KD-2, KD-3, KD-4

### 降级策略 (Fallback Strategy)

#### 降级场景: 读取或解码不完整

- **触发条件**: 路径不可读或不存在（OSError）；或文件字节包含非法 UTF-8/NUL
- **降级行为**: 前者不创建报告、退出 2；后者是确定的 INVALID 报告，退出 1
- **业务影响**: 用户获得明确错误，不把未读文件误当合法；不自动转码或忽略坏字节
- **恢复条件**: 修正路径/权限，或由用户另存为合法 UTF-8 后重跑
- **关联时序图**: SYS-1 / MOD-1

### 错误处理 (Error Handling)

| 错误码 | 含义 | HTTP 状态 | 处理 | 关联时序图 |
|--------|------|-----------|------|------------|
| invalid_utf8 | 字节不能按 UTF-8 解码 | N/A 本地 CLI | report，退出 1 | MOD-1 |
| nul_byte | 解码后的文本包含 NUL 字符 | N/A 本地 CLI | report，退出 1 | MOD-1 |
| missing_header | 文件为空或首条逻辑记录为空 | N/A 本地 CLI | report，退出 1 | MOD-1 |
| empty_column_name | 去首尾空白后某表头为空 | N/A 本地 CLI | report，退出 1 | MOD-1 |
| duplicate_column | 去空白后表头名重复 | N/A 本地 CLI | report，退出 1 | MOD-1 |
| blank_row | 数据区出现空逻辑记录 | N/A 本地 CLI | report，退出 1 | MOD-1 |
| row_width | 数据记录字段数与表头不等 | N/A 本地 CLI | report，退出 1 | MOD-1 |
| malformed_csv | csv.reader 报错（如未闭合引号） | N/A 本地 CLI | report，退出 1 | MOD-1 |
| cannot_read | 读取文件 OSError | N/A 本地 CLI | stderr，退出 2，无报告 | SYS-1 |

## 关联验证用例 (Verification Cases)

| V 编号 | 验证点 | 对应 PRD 场景/But | 历史试点证据指针 |
|--------|--------|-------------------|------------------|
| V-1 | 合法 UTF-8/BOM CSV 的计数、OK 文本、JSON 与退出 0 | S-1 | [试点报告](../../pilot/2026-12-28-csvfacts/REPORT.md)（Green / Merge verification / End-to-end smoke）、[04 合并验证日志](../../pilot/2026-12-28-csvfacts/04-merge-verification.log)、[05 CLI 冒烟记录](../../pilot/2026-12-28-csvfacts/05-cli-smoke.log) |
| V-2 | 引号逗号/换行、空值计数、逻辑记录与起始物理行 | S-2 | [试点报告](../../pilot/2026-12-28-csvfacts/REPORT.md)（Green 测试范围）、[02 Green 日志](../../pilot/2026-12-28-csvfacts/02-green-tests.log)、[05 CLI 冒烟记录](../../pilot/2026-12-28-csvfacts/05-cli-smoke.log) |
| V-3 | 编码与表头异常的稳定代码、退出 1、不泄露数据 | S-3 | [试点报告](../../pilot/2026-12-28-csvfacts/REPORT.md)（Green 测试范围）、[02 Green 日志](../../pilot/2026-12-28-csvfacts/02-green-tests.log)、[05 CLI 冒烟记录](../../pilot/2026-12-28-csvfacts/05-cli-smoke.log) |
| V-4 | 数据行空行、宽度不符、引号损坏及位置/计数边界 | S-3 | [试点报告](../../pilot/2026-12-28-csvfacts/REPORT.md)（Green 测试范围）、[02 Green 日志](../../pilot/2026-12-28-csvfacts/02-green-tests.log) |
| V-5 | 缺少/不可读路径退出 2、stdout 空、stderr 契约 | S-4 | [试点报告](../../pilot/2026-12-28-csvfacts/REPORT.md)（Green / End-to-end smoke）、[02 Green 日志](../../pilot/2026-12-28-csvfacts/02-green-tests.log)、[05 CLI 冒烟记录](../../pilot/2026-12-28-csvfacts/05-cli-smoke.log) |
| V-6 | 离线 stdlib 套件、重复确定性、schema 与文档一致性 | S-5 | [试点报告](../../pilot/2026-12-28-csvfacts/REPORT.md)（实际执行与限制）、[02 Green 日志](../../pilot/2026-12-28-csvfacts/02-green-tests.log)、[03 本地门禁日志](../../pilot/2026-12-28-csvfacts/03-local-gates.log)、[04 合并验证日志](../../pilot/2026-12-28-csvfacts/04-merge-verification.log) |

> **P0 后证据说明（2026-12-29）**：V-1..V-6 的验证点保留为设计期望，右列仅改为指向试点期保留的稳定证据。原始验证发生在 Plan 仍为活动层的试点期，绑定外部仓提交 `310c94c`、`5cb687a`、`f3f65b5` 等（各日志首部记录实际修订）；这不是 P0 后重新执行的结果，也不新增通过结论。Plan 已退役且未创建替代物，原 Plan 段锚点不再可导航；试点报告的局限与未满足控制继续有效。

## 门禁清单 (Completion Gate)

- [x] 摘要清晰，说明技术栈、核心边界和实现状态
- [x] 3 个必填子文件 ards.md / apis.md / data-model.md 已填
- [x] 实现基线逐仓登记分支、短 SHA 和核对项
- [x] 场景映射覆盖 PRD S-1..S-5 并勾选完整性
- [x] 质量指标具体、可测，注明冷启动/首笔和大文件边界
- [x] KD / V / SYS / MOD 引用与子文件一致
- [x] 复审四行由 agent 自动判据填写后推进 Ready（不声称人工）

## 复审 (Review)

> **评审人**: agent:developer
> **评审日期**: 2026-12-29
> **评审结论**: 通过
> **评审方式**: 自动判据

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-12-28 | 初始四文件 v4 设计；基于新外部仓实现稿和真实测试契约 |
| 2026-12-29 | P0 后纠正：摘要与现状边界改为本地合并后的试点记录；验证表改指历史试点证据并说明原 Plan 锚点已退役且无替代物；不改变状态、评审、验证点或外部依据 |
