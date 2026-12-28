# Plan: csvfacts 外部仓 TDD 交付计划

> **状态**: Implemented
> **状态主体**: agent:developer
> **状态时间**: 2026-12-29T00:12:09+08:00
> **状态依据**: external:csvfacts-local-merge-f3f65b582307bb6dbe6c7581153941f6bcaf643a
> **来源 Tech Design**: [../../tech_design/2026-12-28-csvfacts/README.md](../../tech_design/2026-12-28-csvfacts/README.md)
> **来源 PRD**: [../../prd/2026-12-28/csvfacts.md](../../prd/2026-12-28/csvfacts.md)
> **创建日期**: 2026-12-28
> **最后更新**: 2026-12-28

## 变更索引 (Change Index)

| # | 文件路径 | 类型 | 遵循决策 | 验证 | 同提交组 | 依赖 |
|---|----------|------|----------|------|----------|------|
| 1 | tests/test_core.py | 新增 | KD-4 | V-2, V-3, V-4, V-6 | tests-first | — |
| 2 | tests/test_cli.py | 新增 | KD-1 | V-3, V-5, V-6 | tests-first | — |
| 3 | src/csvfacts/__init__.py | 新增 | KD-4 | V-1, V-6 | implementation | — |
| 4 | src/csvfacts/__main__.py | 新增 | KD-1 | V-5 | implementation | — |
| 5 | src/csvfacts/core.py | 新增 | KD-2, KD-3, KD-4 | V-1, V-2, V-3, V-4, V-6 | implementation | #1 |
| 6 | src/csvfacts/cli.py | 新增 | KD-1, KD-4 | V-1, V-3, V-5, V-6 | implementation | #2 |
| 7 | pyproject.toml | 新增 | KD-1 | V-6 | implementation | — |
| 8 | README.md | 修改 | KD-1 | V-6 | implementation | #6 |
| 9 | AGENTS.md | 新增 | KD-4 | V-6 | repository-gates | #8 |

## 变更清单 (Changes)

### Change #1: tests/test_core.py

**遵循决策**: KD-4

**对应单元用例**: V-2, V-3, V-4, V-6

**变更描述**:
- **新增**: 以 stdlib unittest 固化报告字段、逐列空格计数、物理行定位、稳定问题代码和确定性字节级用例。

**策略约束**:
- 只在临时目录写夹具，源文件保持只读。
- 不调用网络、不依赖 pytest。
- **不做**: 不把错误文本中的原始单元格值写进断言契约。

**验证**: V-2 / V-3 / V-4 / V-6

---

### Change #2: tests/test_cli.py

**遵循决策**: KD-1

**对应单元用例**: V-3, V-5, V-6

**变更描述**:
- **新增**: 以真实子进程验证人类输出、版本化 JSON、退出码 0/1/2、stderr 分流及不存在的文件。

**策略约束**:
- CLI 契约由外部可观察的 stdout、stderr 和退出码确定。
- **不做**: 不断言终端颜色、内部调用次数或平台相关文案。

**验证**: V-3 / V-5 / V-6

---

### Change #3: src/csvfacts/__init__.py

**遵循决策**: KD-4

**对应单元用例**: V-1, V-6

**变更描述**:
- **新增**: 包公开面，仅导出纯分析入口和不可变报告类型，避免 CLI 导入时产生副作用。

**策略约束**:
- 版本化机器契约由核心对象拥有。
- **不做**: 不在包导入时读取文件或解析 argv。

**验证**: V-1 / V-6

---

### Change #4: src/csvfacts/__main__.py

**遵循决策**: KD-1

**对应单元用例**: V-5

**变更描述**:
- **新增**: `python -m csvfacts` 入口，把 CLI 返回码原样传给 `SystemExit`。

**策略约束**:
- 入口仅作薄转发，不复制参数或错误处理。
- **不做**: 不在导入模块时执行命令行。

**验证**: V-5

---

### Change #5: src/csvfacts/core.py

**遵循决策**: KD-2, KD-3, KD-4

**对应单元用例**: V-1, V-2, V-3, V-4, V-6

**变更描述**:
- **新增**: `analyze_bytes` 的严格 UTF-8/BOM 与 NUL 处理、`csv.reader(strict=True)` 解析、列名规范化、逐列空格计数、稳定 Issue/Report 模型。

**策略约束**:
- 就地保留逻辑行与物理起始行差别，格式错误后停止并报告确定位置。
- 报告只含列名、计数、位置、固定消息，不含数据值。
- **不做**: 不读取路径、不打印输出、不自动修复重复表头或补齐短行。

**验证**: V-1 / V-2 / V-3 / V-4 / V-6

---

### Change #6: src/csvfacts/cli.py

**遵循决策**: KD-1, KD-4

**对应单元用例**: V-1, V-3, V-5, V-6

**变更描述**:
- **新增**: `argparse` 的 `PATH [--json]` 表面、只读字节加载、稳定 JSON 序列化、人类摘要、错误消息与退出码映射。

**策略约束**:
- 报告发现返回 0/1；不可读返回 2 且 stdout 为空、无 traceback。
- 人类输出与 JSON 从同一 Report 派生。
- **不做**: 不写回 CSV，不访问网络，不提供猜测编码的开关。

**验证**: V-1 / V-3 / V-5 / V-6

---

### Change #7: pyproject.toml

**遵循决策**: KD-1

**对应单元用例**: V-6

**变更描述**:
- **新增**: Python 3.11+ 包元数据、零运行时依赖声明及 `csvfacts` console script 映射。

**策略约束**:
- 使用 setuptools 的 src 布局；测试不要求安装包。
- **不做**: 不声明第三方运行依赖或动态下载构建后端。

**验证**: V-6

---

### Change #8: README.md

**遵循决策**: KD-1

**对应单元用例**: V-6

**变更描述**:
- **修改**: 在种子 README 中把项目简介和用法扩展为真实安装、人类/JSON 示例、八类稳定代码、退出码与测试命令。

**策略约束**:
- 行为示例必须对应已实现输出；不夸大托管 CI 或人工审批。
- **不做**: 不承诺编码检测、类型推断或数据修复。

**验证**: V-6

---

### Change #9: AGENTS.md

**遵循决策**: KD-4

**对应单元用例**: V-6

**变更描述**:
- **新增**: 外部仓本地 agent 门禁，要求先观察失败测试、运行 stdlib 测试和 compileall、报告精确 SHA 与人工审查缺失。

**策略约束**:
- 只描述该外部仓真实可运行的本地命令。
- **不做**: 不声称存在 GitHub Actions、PR 模板或 hosted branch protection。

**验证**: V-6

---

## TDD 执行流程 (TDD Flow)

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant Test as stdlib unittest
    participant Code as csvfacts
    Dev->>Test: 先提交核心与 CLI 契约测试
    Test-->>Dev: Red: 包不存在或行为未实现
    Dev->>Code: 最小实现与打包元数据
    Dev->>Test: python -m unittest discover -s tests -v
    Test-->>Dev: Green: 22 个测试通过
    Dev->>Test: 修正多行记录位置 oracle 后重跑
    Test-->>Dev: 保持 Green，再补本地仓门禁
```

**TDD 循环规则**:
- 先观察契约测试失败，再实现使同一组测试转绿；位置 oracle 的纠错单独记录。
- 每次提交运行完整 stdlib unittest，最终合并前由同一执行者再做精确 SHA 验证。
- 未配置类型检查器或托管 CI；不把 compileall 冒充静态类型检查或 hosted CI。
- 只有本地 `--no-ff` 合并事实成立后才回写 Implemented；无人工批准。

---

## 跨文件引用对账 (Cross-Reference Reconciliation)

| 引用类型 | 标识 | 来源 | 已对账 | 备注 | 覆盖 |
|----------|------|------|--------|------|------|
| 关键决策 | KD-1 | `../../tech_design/2026-12-28-csvfacts/ards.md` | [x] | Change #2,#6,#7,#8 | AC-1, AC-4 |
| 关键决策 | KD-2 | `../../tech_design/2026-12-28-csvfacts/ards.md` | [x] | Change #5 | AC-1, AC-2 |
| 关键决策 | KD-3 | `../../tech_design/2026-12-28-csvfacts/ards.md` | [x] | Change #5 | AC-2 |
| 关键决策 | KD-4 | `../../tech_design/2026-12-28-csvfacts/ards.md` | [x] | Change #1,#3,#5,#6,#9 | AC-1, AC-2, AC-3 |
| 时序图 | SYS-1 | `../../tech_design/2026-12-28-csvfacts/apis.md` | [x] | Change #2,#4,#6 | S-1, S-3, S-4, S-5 |
| 时序图 | MOD-1 | `../../tech_design/2026-12-28-csvfacts/apis.md` | [x] | Change #1,#5 | S-1, S-2, S-3, S-5 |
| 验证用例 | V-1 | 本文件 | [x] | Change #3,#5,#6 | S-1 |
| 验证用例 | V-2 | 本文件 | [x] | Change #1,#5 | S-2 |
| 验证用例 | V-3 | 本文件 | [x] | Change #1,#2,#5,#6 | S-3 |
| 验证用例 | V-4 | 本文件 | [x] | Change #1,#5 | S-3 |
| 验证用例 | V-5 | 本文件 | [x] | Change #2,#4,#6 | S-4 |
| 验证用例 | V-6 | 本文件 | [x] | Change #1,#2,#3,#5,#6,#7,#8,#9 | S-5 |

**对账规则**:
- KD/SYS/MOD 均回指本日四文件 Tech Design；PRD 以 AC/S 编号，不虚构 FR。
- 每条 V 有上游场景和至少一个 Change；每个 Change 至少被一条 V 断言归属。
- 对账是静态引用核对，不代替运行测试或独立人工评审。

---

## 验证用例 (Verification)

### V-1: 健康 CSV 的确定摘要

**场景**: S-1

**断言归属**: Change #3, Change #5, Change #6

- **Given**: 带 UTF-8 BOM 的 `name,note,score` 文件，含重复数据行、纯空格单元格和一个末尾空单元格。
- **When**: 调用 `analyze_bytes` 与 `csvfacts PATH --json`。
- **Then**: 两者 valid 为真，退出 0；列、行数、逐列空格数一致，JSON 键集与序列化稳定。
- **覆盖变更**: Change #3 与 Change #5 与 Change #6

### V-2: 引号逗号、嵌入换行与逻辑计数

**场景**: S-2

**断言归属**: Change #1, Change #5

- **Given**: 带引号逗号及多行引号字段的合法 CSV，另有空单元格。
- **When**: 解析并检查逐列空格计数。
- **Then**: 逻辑记录数为 2 而非物理行数；内嵌逗号/换行不增加列或行；仅 `""` 计为空。
- **覆盖变更**: Change #1 与 Change #5

### V-3: 内容错误稳定代码、物理定位与脱敏

**场景**: S-3

**断言归属**: Change #1, Change #2, Change #5, Change #6

- **Given**: 非 UTF-8 字节、NUL、缺失/空列名、重复列名，以及含敏感值的坏行。
- **When**: 通过报告 API 和 CLI JSON 两种路径检查。
- **Then**: 分别出现稳定代码与物理起始行/记录号；退出 1；不输出原始敏感数据值。
- **覆盖变更**: Change #1 与 Change #2 与 Change #5 与 Change #6

### V-4: 行宽、空白记录与未闭合引号边界

**场景**: S-3

**断言归属**: Change #1, Change #5

- **Given**: 空数据记录、短行、长行、未闭合引号以及格式错误之后的任意文本。
- **When**: 逐项运行核心分析。
- **Then**: blank_row/row_width/malformed_csv 带确定位置；宽度错误后继续，不可恢复的 CSV 语法错误后停止；不补行不改写。
- **覆盖变更**: Change #1 与 Change #5

### V-5: 不可读输入与 CLI 错误分流

**场景**: S-4

**断言归属**: Change #2, Change #4, Change #6

- **Given**: 不存在的路径和坏参数；另有正常可读文件。
- **When**: 以真实 `python -m csvfacts` 子进程分别请求人类与 JSON 输出。
- **Then**: 不可读退出 2，stderr 以 `csvfacts:` 开头，stdout 为空且无 traceback；正常路径退出 0 或 1。
- **覆盖变更**: Change #2 与 Change #4 与 Change #6

### V-6: 标准库、离线、可重复与交付表面

**场景**: S-5

**断言归属**: Change #1, Change #2, Change #3, Change #5, Change #6, Change #7, Change #8, Change #9

- **Given**: 无网络且只有 Python 3.11+ 标准库的检查环境。
- **When**: 运行 unittest discover、compileall、重复同一 CLI JSON 调用并核对文档。
- **Then**: 22 个测试通过，模块可导入/编译，重复 JSON 字节相同，README 记录八码和三出口，外部 AGENTS 明确无托管 CI/人工审批。
- **覆盖变更**: Change #1 与 Change #2 与 Change #3 与 Change #5 与 Change #6 与 Change #7 与 Change #8 与 Change #9

---

## 业务约束 (Business Constraints)

**前置条件**:
- B-1 Python 3.11+；运行测试不需要网络或第三方包。
- B-2 被分析对象是有界但可能非 UTF-8/非良构的本地文件；可读性失败与内容发现分开。

**不变量**:
- B-3 正常报告 columns/empty_cells 按位置对齐；空字符串仅指解码后 CSV 字段长度零，不去空格。
- B-4 Issue 只含 code、record、line、message，不携带数据单元格原文；报告确定且 JSON schema_version 为 1。

**后置条件**:
- B-5 valid 当且仅当 issues 为空；退出 0/1/2 分别对应有效、无效报告、不可读或用法错误。

**副作用**:
- B-6 只读用户文件；只向 stdout/stderr 写文本，不写回源或远端。
- B-7 外部交付仅新增本地 git 提交与工作树；无 push、无人工签名。

---

## 开发约束 (Development Constraints)

| 约束 | 值 |
|------|-----|
| 并发 | 单执行者串行编辑；任务写集互不相交，claim 依赖/冲突由账本校验 |
| 事务边界 | 一次外部 feature→本地 no-ff merge；SSD 规格和事件账本只在任务完成时由 CLI 写入 |
| 幂等性 | 分析纯函数；相同字节与路径产生相同报告；JSON 可重复 |
| 重试 | 无自动重试；失败保留 stderr/退出码与证据 |
| 超时 | 命令本地短时执行；无网络等待 |

---

## 完成检查 (Completion Gate)

### 实现层
- [x] **代码实现** — 九个 Change 在外部 feature 提交形成可运行实现，外部合并后回到 main。
- [ ] **类型检查** — 未配置 mypy/pyright；不冒充已执行。
- [ ] **规范检查** — 未配置独立 linter；用 compileall 与 unittest 作最低运行检查。
- [x] **无遗留** — 源码与文档无 TODO/FIXME 待项；范围外能力明确不做。

### 验证层
- [x] **测试通过** — 已观察 Red 后 Green；合并前在精确 feature revision 重跑 22 项并本地合并。
- [x] **约束满足** — 本地实证覆盖 B-1..B-7；独立后验由 Coordinator 另行安排。

### 引用层
- [x] **KD 引用对账** — KD-1..KD-4 均在 ards.md 声明并被引用。
- [x] **MOD/SYS 引用对账** — SYS-1 与 MOD-1 均在 apis.md 声明。
- [x] **V 引用闭环** — V-1..V-6 与 Changes #1..#9 双向覆盖，S-1..S-5 均有 V。

### 流程层
- [ ] **PR 已创建** — 不适用：无 GitHub/人工审批；仅本地 agent 审查后的 `--no-ff` 合并，不伪称 hosted PR。

---

## 复审 (Review)

> **评审人**: agent:developer
> **评审日期**: 2026-12-29
> **评审结论**: 通过
> **评审方式**: 自动判据

---

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-12-28 | 初始 Draft，按实测 22 项 stdlib 契约制定外部仓交付计划 |
