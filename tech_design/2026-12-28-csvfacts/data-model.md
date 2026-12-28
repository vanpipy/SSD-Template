# Tech Design 数据模型: csvfacts

> **状态**: Draft
> **来源 PRD**: [../../prd/2026-12-28/csvfacts.md](../../prd/2026-12-28/csvfacts.md)
> **创建日期**: 2026-12-28
> **最后更新**: 2026-12-28

## 实体 (Entities)

无数据库、落盘 schema 或迁移；数据模型是单次进程内的不可变报告 DTO 和它的 JSON 投影。实现为 frozen slots dataclasses，Issue 先于 Report 定义；Report.empty_cells 是按列位置对齐的整数 tuple。

```mermaid
erDiagram
    REPORT ||--o{ ISSUE : contains
    REPORT ||--|| EMPTY_COUNTS : projects
    REPORT {
        int schema_version
        str path
        bool valid
        tuple columns
        int row_count
        int size_bytes
    }
    ISSUE {
        str code
        int record
        int line
        str message
    }
    EMPTY_COUNTS {
        int position PK
        int count
    }
```

### 实体 REPORT: 一次文件检查的不可变事实

| 字段 | 类型 | 约束与含义 |
|------|------|------------|
| schema_version | int，JSON number | 固定 1，由 DTO 投影常量提供，不由文件内容推断 |
| path | str | 文件系统读取路径的原始显示字符串；库默认 `<memory>` |
| valid | bool | 当且仅当 issues 为空；不是“文件可读”的同义词 |
| columns | tuple[str,...] → JSON array[str] | 解码成功后表头 strip 后的名称，保留重复项以如实呈现；解码失败或 NUL 中止为 [] |
| row_count | int ≥ 0 | reader 成功产生的数据逻辑记录数，包括空白/宽度错的行；表头不计 |
| empty_cells | tuple[int,...] → JSON array[number] | 与表头位置一一对齐的空字符串计数；下标 i 对应 columns[i]；整文件中止时为空数组；规则见下 |
| size_bytes | int ≥ 0 | 原始字节长度（含 BOM/换行）；不是字符数 |
| issues | tuple[Issue,...] → JSON array[object] | 按检测顺序追加；只要非空则 INVALID |

### 实体 ISSUE: 可定位的问题

| 字段 | 类型 | 约束与含义 |
|------|------|------------|
| code | str enum | 封闭集合（8 类）见 apis.md；未知值不得输出 |
| record | int ≥ 1 | 表头逻辑记录为 1，首个数据记录为 2；数据行即使无效也占序号；整文件中止报 1 |
| line | int ≥ 1 | 记录起始物理行（1-based）；合法引号内换行使后续记录 line 大于 record；整文件中止报 1 |
| message | str | 面向人的说明，可包含列名、期望/实际宽度或异常描述，不包含数据行值或原文；结合 code 判定，跨版本不保证逐字稳定 |

### 实体 EMPTY_COUNTS: 每列位置的观察计数

投影自主报告，不单独持久化。内部是每列一个整数的定长 tuple，JSON 投影为同顺序的整数数组；人类输出才把位置计数与对应表头名 zip 成 `name=count` 文本。因此重复表头名不会像对象键那样吞掉某列计数。空值只统计被成功解析、字段数等于表头宽度、且非 `blank_row` 的记录中的空字符串 `""`；纯空格数据单元格不算空串，数据单元格不做 trim。空表头名和重复名仍必须由 issues 使报告无效。

## 基数与不变量 (Cardinality)

- 每次 analyze_bytes 返回一个 Report；退出 2 的文件读取失败不产生 Report。
- Report 一对零或多 Issue；一对固定表头数量的位置计数，长度始终等于 columns；不是按键名索引的字典。
- `valid == (len(issues) == 0)`；退出 0 ⇔ valid；报告存在且非 valid ⇔ 退出 1。
- 空文件、解码失败或含 NUL → columns=[]、row_count=0、empty_cells=[]、issues 至少一条。
- 合法表头但无数据记录是合法文件，退出 0、row_count=0、各列空计数为 0。
- 任何 Issue 不携带、任何 JSON 字段不序列化数据单元格内容；columns 是表头，不是数据值。

## 约束清单 (Constraints)

| 编号 | 约束 | 执行位置 |
|------|------|----------|
| DM-1 | Report 与 Issue 创建后不可变，可安全跨调用者共享 | frozen dataclass |
| DM-2 | code 只取 apis.md 封闭枚举的 8 类，issue 键集合固定四键 | core 构造 + 契约测试 |
| DM-3 | record/line 使用 1-based 逻辑记录与起始物理行，不把物理行当逻辑行 | reader 遍历追踪 + 多行测试 |
| DM-4 | 宽度错行与完全空白行计入 row_count 但不贡献空单元格；完全空白只报 blank_row | core 行循环 + 边界测试 |
| DM-5 | 报告脱敏仅限数据值：表头与路径原样投影；纯空格数据值不是空串也不被报告 | 测试检查坏行秘密值不出现 |
| DM-6 | JSON 单对象、schema_version=1、ensure_ascii=False、末尾换行 | cli JSON 渲染 + 精确键测试 |

## 门禁清单 (Completion Gate)

- [x] DTO 字段、类型、JSON 投影及可空性明确
- [x] 报告/问题基数与 valid/退出码不变量明确
- [x] 无持久化或索引变更的范围已说明
- [x] 脱敏、行号和统计约束可被测试证伪

## 变更记录 (Change Log)

| 日期 | 变更 |
|------|------|
| 2026-12-28 | 初始内存报告模型、ER 图与字段约束；对照实现修正为位置数组和 8 类代码 |
