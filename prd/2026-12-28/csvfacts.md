# PRD: csvfacts — 导入前的 CSV 事实检查

> **状态**: Implemented
> **状态主体**: agent:developer
> **状态时间**: 2026-12-29T00:12:09+08:00
> **状态依据**: criteria:PRD-SECTIONS,PRD-STATE-VALUE,PRD-READY-01,PRD-CHECKBOX,PRD-AC-UNIQUE,PRD-SCENARIO-LINES,PRD-S-UNIQUE,PRD-COVER-LINES,PRD-COVER-RESOLVE,PRD-READY-02,PRD-GIVEN-WHEN-THEN,PRD-REVIEW-BLOCK,PRD-REVIEWER,PRD-REVIEW-DATE,PRD-REVIEW-CONCLUSION,PRD-REVIEW-METHOD,PRD-NO-PLACEHOLDER,external:csvfacts-local-merge-f3f65b582307bb6dbe6c7581153941f6bcaf643a
> **负责人**: 试点执行代理（非人工署名）
> **创建日期**: 2026-12-28
> **最后更新**: 2026-12-28

## 为什么 (Why)

数据团队在把 CSV 导入表格工具或数据库之前，需要几十秒内回答三个事实问题：文件能否按 UTF-8 解码、表头是否唯一且非空、每行是否与表头同宽。电子表格把人眼可见的异常静默修正，重量级数据剖析工具又需要安装和配置。本需求交付一个离线的 Python 标准库命令行工具 csvfacts，只报告事实，不修改源文件，也不猜测业务类型。

## 目标 (Goal)

- [ ] AC-1 对合法 UTF-8 CSV，`check` 退出 0；人类可读输出报出列数、列名、数据行数和按列空单元格计数，`--json` 报出同一事实且 `valid=true`。
- [ ] AC-2 对非法 UTF-8、NUL、空/重复表头、空行、宽度不符或损坏的引号字段，退出 1 并列出稳定的问题代码、逻辑记录号与起始物理行号；报告不泄露任何单元格内容。
- [ ] AC-3 对不存在或不可读的路径，退出 2，stderr 以 `csvfacts:` 开头，stdout 为空，不输出 traceback，并使用 `--json` 时也不输出伪造报告。
- [ ] AC-4 机器输出始终是带 `schema_version: 1` 的单个 JSON 对象，键集合、问题代码和退出码有 README 契约；相同字节输入产生相同输出，无需网络或安装步骤。
- [ ] AC-5 运行时仅依赖 Python 3.11+ 标准库；仓库自带可重复运行的 `unittest` 套件，覆盖正常、边界与错误路径，并在临时目录中写入测试数据。

## 场景 (Scenarios)

### 场景: S-1 健康文件的导入前预览

**覆盖**: AC-1, AC-4

**Given** 一个带 UTF-8 BOM 的 CSV，表头为 `name,score`，数据包含普通文本、一个空的 `score` 和一条重复数据行
**When** 用户运行 `csvfacts check file.csv` 或 `csvfacts check file.csv --json`
**Then** 进程退出 0；报告列数为 2、数据行数为 3、空单元格计数 `score=1`（重复数据行按事实计数，不去重）；人类输出以 `OK:` 开头，JSON 的 `schema_version` 为 1 且 `valid` 为 true

### 场景: S-2 带换行和逗号的引号字段

**覆盖**: AC-1, AC-4

**Given** 一个表头为 `id,note` 的文件，其中一条合法记录的 `note` 被双引号包围、内含逗号和换行，下一行开始下一条记录
**When** 执行检查
**Then** 退出 0；列数仍为 2，数据行数按逻辑 CSV 记录而非物理行计数，空单元格不把带换行的值误计为空

### 场景: S-3 结构或编码异常的事实报告

**覆盖**: AC-2, AC-4

**Given** 文件分别包含非法 UTF-8 字节或 NUL、空表头名或重复表头名、空数据行、字段数与表头不符、或未闭合的引号
**When** 执行检查
**Then** 退出 1；每种异常以 README 约定的问题代码出现，记录号和行号指向正确的逻辑记录及该记录起始物理行；宽度不符的行计入数据行但不计入空单元格；报告只含列名、计数、位置与固定说明，不包含任何数据值

### 场景: S-4 输入不可读

**覆盖**: AC-3

**Given** 给定路径不存在，或读取该路径失败
**When** 用户以人类或 JSON 模式运行检查
**Then** 退出 2，stderr 给出 `csvfacts: cannot read PATH: DETAIL`，stdout 完全没有输出

### 场景: S-5 在离线工作站重复运行检查

**覆盖**: AC-4, AC-5

**Given** 一个没有安装 csvfacts 包、没有网络但具有 Python 3.11+ 的检出目录
**When** 使用标准库 `unittest` 运行仓库测试，并以 `PYTHONPATH=src` 调用模块 CLI
**Then** 测试仅在临时目录写样例并全部通过；工具行为与同一输入的先前运行一致，无运行时第三方依赖或联网动作

## 不在范围内 (Out of Scope)

- XLSX、JSON、Parquet、TSV 自动识别或多字符分隔符嗅探；本版固定逗号。
- 非 UTF-8 编码探测或转码、区域设置相关的编码猜测。
- 推断日期、金额、主键、业务约束，修复文件、去重、导入目标工具或写回输入。
- 常驻服务、数据库、身份认证、遥测、网络发布、托管 CI 或安装包发布；托管 PR 与独立人工审批不在本试点可用范围内。

## 链接 (Links)

| 类型 | 标识 | 说明 |
|------|------|------|
| 外部代码仓 | B | `D:\project\ssd-pilot-csvfacts`，本地新仓库，仅本地提交不推送 |
| 关联 Tech Design | tech_design/2026-12-28-csvfacts/ | 四文件 v4 设计 |
| 历史实施与验证证据（试点期） | [试点证据报告](../../pilot/2026-12-28-csvfacts/REPORT.md) | 保存在试点提交上的 Red/Green、合并与门禁记录；当时 Plan 仍为活动层，P0 后仅作历史证据，不设 Plan 替代物 |

## 复审 (Review)

> **评审人**: agent:developer
> **评审日期**: 2026-12-29
> **评审结论**: 通过
> **评审方式**: 自动判据

**复审日期**: 2026-12-28

| 问题 | 答案 |
|------|------|
| 仍然重要? | Yes |
| 应当保留? | Yes |
| 可以删除? | No |

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-12-28 | 初始草稿；试点范围与机器可验证验收标准 |
| 2026-12-29 | P0 后纠正：把已删除的 Plan 链接改为试点历史证据指针；不改变验收内容、状态或评审署名 |
