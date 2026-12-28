# Tech Design 接口契约: csvfacts

> **状态**: Draft
> **来源 PRD**: [../../prd/2026-12-28/csvfacts.md](../../prd/2026-12-28/csvfacts.md)
> **创建日期**: 2026-12-28
> **最后更新**: 2026-12-28

## 接口清单 (Interfaces)

本工具不提供网络服务。唯一公开接口是本地 CLI；`core.analyze_bytes(data, source=<memory>) -> Report` 是供测试与上层复用的库边界。

### 接口 1: `csvfacts check PATH [--json]`

| 项 | 内容 |
|----|------|
| 形态 | 本地命令行，支持 `python3 -m csvfacts` 或 console script `csvfacts` |
| 调用者 → 被调者 | 数据团队/自动化脚本 → cli.main |
| 认证 | 无；读取当前进程有权访问的本地文件 |
| 标准输出 | 仅最终文本或一个 JSON 对象；读取失败时为空 |
| 退出码 | 0 合法；1 报告含问题；2 读取失败或用法错误（argparse，通常 stderr） |

### 接口 2: 版本化 JSON 报告（`--json`）

成功读取后输出 `json.dumps(report.to_dict(), ensure_ascii=False, indent=2)` 加换行。键顺序固定如下，下游应以键名而非顺序消费。

**枚举 `Issue.code`**：

| code | 含义 | record / line |
|------|------|---------------|
| invalid_utf8 | 非法 UTF-8 字节，阻止结构化解析 | 均报 1（整文件级） |
| nul_byte | 解码文本含 NUL，阻止结构化解析 | 均报 1（整文件级） |
| missing_header | 文件为空或首逻辑记录为空 | 1 / 1 |
| empty_column_name | 表头某字段 strip 后为空 | 1 / 1 |
| duplicate_column | 表头某非空名重复（区分大小写） | 1 / 1 |
| malformed_csv | csv.Error，如引号未闭合 | 当前未能产出的记录或表头记录 / 其起始行 |
| blank_row | 数据区某逻辑记录解析为无字段（完全空记录） | 该逻辑记录序号 / 起始物理行 |
| row_width | 非空数据记录字段数不等于表头字段数 | 该逻辑记录序号 / 起始物理行 |

**变体 A：合法（exit 0）**

```json
{
  "schema_version": 1,
  "path": "orders.csv",
  "valid": true,
  "columns": ["id", "amount"],
  "row_count": 2,
  "empty_cells": [0, 1],
  "size_bytes": 25,
  "issues": []
}
```

**变体 B：内容无效（exit 1）**——相同键集合，`valid` 为 false，`issues` 非空，每条问题仅有 `code`、`record`、`line`、`message` 四个键；后述统计仍反映实际解析到的列/行/空单元格，`size_bytes` 是原始文件长度。

```json
{
  "schema_version": 1,
  "path": "bad.csv",
  "valid": false,
  "columns": ["name", "score"],
  "row_count": 0,
  "empty_cells": [0, 0],
  "size_bytes": 19,
  "issues": [
    {
      "code": "malformed_csv",
      "record": 2,
      "line": 2,
      "message": "malformed CSV: unexpected end of data"
    }
  ]
}
```

**变体 C：不可读（exit 2）**——无 JSON、无 stdout，stderr 一行 `csvfacts: cannot read PATH: <系统错误详情>`；`--json` 不改变此行为。缺失属性/文件在 POSIX 的典型详情为 `No such file or directory`，Windows 可能为 `[Errno 2] ...`；契约只要求非空详情，不跨平台锁定 OS 文案。

**人类输出**：合法时首行 `OK: PATH`，无效时首行 `INVALID: PATH`；随后固定缩进 `  columns (N): a, b`（无列时列表留空）、`  data rows: N`、`  empty cells: name=0, score=1`（由表头名与对应位置的计数 zip 而成，重复表头名会在人类输出重复出现）；无效时追加 `  issues (N):` 和每条 `    - line L, record R [code]: message`。列名以逗号空格连接；含逗号/换行的表头原样输出可能占多行，这是人类输出不保证可机器解析、自动化必须用 `--json` 的原因。机器 JSON 的 `empty_cells` 是与 `columns` 同长度、同下标的整数数组，不使用对象键，因此重复列名不会丢计数。

## 时序交互 (Interactions)

### SYS-1: CLI 从路径到退出码的系统边界

```mermaid
sequenceDiagram
    participant User as 用户或脚本
    participant CLI as cli.main
    participant FS as 文件系统
    participant Core as core.analyze_bytes
    participant Out as stdout/stderr
    User->>CLI: csvfacts check PATH [--json]
    CLI->>FS: Path(PATH).read_bytes()
    alt OSError
        FS-->>CLI: 异常
        CLI->>Out: stderr csvfacts: cannot read PATH: detail
        CLI-->>User: 2，无报告
    else 读取成功
        FS-->>CLI: bytes
        CLI->>Core: analyze_bytes(data, source=str(PATH))
        Core-->>CLI: Report
        alt report.valid
            CLI->>Out: OK 文本或 JSON schema_version=1
            CLI-->>User: 0
        else 存在 Issue
            CLI->>Out: INVALID 与问题或 JSON
            CLI-->>User: 1
        end
    end
```

本地同步调用，无重试、无超时、无外部副作用；相同字节和路径字符串参数产生相同输出。PATH 字符串按用户提供形式进入报告，不解析为绝对路径，便于可移植快照。

### MOD-1: 解码、解析与诊断的内部模块协作

```mermaid
sequenceDiagram
    participant Core as analyze_bytes
    participant Decode as UTF-8 decoder
    participant CSV as csv.reader
    participant Report as Report/Issue
    Core->>Decode: data.decode('utf-8-sig')
    alt 解码失败
        Core->>Report: invalid_utf8，columns=[]，row_count=0
        Report-->>Core: 不可变 Report
    else 文本可用但含 NUL
        Core->>Report: nul_byte，columns=[]，row_count=0
        Report-->>Core: 不可变 Report
    else 文本可用且无 NUL
        Core->>CSV: StringIO(newline='') 逐条 next()
        CSV-->>Core: header 或 [] / StopIteration / csv.Error
        Core->>Report: 检查表头并记录逻辑序号与起始物理行
        loop 每条数据逻辑记录
            CSV-->>Core: fields 或 csv.Error
            Core->>Report: blank_row / row_width / 累积有效行空格计数
        end
        Report-->>Core: valid=issues 为空
    end
```

核心纯函数不访问文件、时钟、环境或网络。文本模式 newline='' 交给 csv.reader 解释引号内换行；核心只递增物理起始行而不按 `str.splitlines()` 拆记录。错误捕获不重试，因为同一字节是确定输入。

## 错误处理 (Error Handling)

- 用法错误由 argparse 报 stderr；`main` 捕获 SystemExit 返回其整数码，不抛 traceback。
- 成功解码但 CSV 损坏/结构异常是诊断，不是崩溃；返回报告退出 1。
- 读取 OSError 是操作失败，立即退出 2；不尝试备用编码或部分报告。
- message 是稳定英文说明但应结合 code 判定类别；不保证跨版本逐字相同；JSON 的键、版本与 code 是机器契约。

## 门禁清单 (Completion Gate)

- [x] 接口、入参与全部响应变体（exit 0/1/2）明确
- [x] 枚举 code 与归属处理器速查齐全
- [x] SYS-1 系统边界和 MOD-1 内部模块时序已定义
- [x] 非 HTTP 工具明确传输、失败和自动化边界

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-12-28 | 初始 CLI、JSON schema v1、人类输出与两张时序图 |
