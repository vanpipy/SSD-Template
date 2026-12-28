# Transaction：外部输入与系统输出

`transaction/` 记录系统与外部之间的一次往返，是工作授权与对外答复的追加记录，不是规格层：生命周期规格只有落在 `prd/` 的 PRD 与落在 `tech_design/` 的 Tech Design；可选独立测试用例在 `test_cases/`，不参与授权。事务状态不等于任何规格或任务状态；只有这里的 `out/dispatch` / `out/continue` 能把 `task/` 中的工作定义纳入授权。

## 文件与序号

- 文件名：`transaction/{YYYY-MM-DD}-{name}-{NN}-{in|out}.md`。
- `{YYYY-MM-DD}-{name}` 是事务标识（日期 + 稳定的小写连字符名），创建后不变。日期是事务创建日，实际写入时间在记录元数据里。
- `in` 是外部输入，`out` 是系统输出。两方向共用序号，至少两位（`01`、`02`…），按数值递增；可以跳号，不能重复或重排。连续两条 `in` 或连续两条 `out` 都合法，不要求成对，序号也不表示回复关系。
- 只能追加：每条记录独占创建新文件；已有记录不改写、不删除。并发追加序号冲突时重新分配。
- 格式与模板见 [schema/transaction.md](../schema/transaction.md)。

## 记录字段

| 字段 | 必填 | 含义 |
|---|---|---|
| 方向 | 是 | `in` / `out`，与文件名一致 |
| 类型 | 是 | `in`: `request` / `feedback` / `withdraw`；`out`: `reply` / `need-info` / `dispatch` / `continue` / `close` |
| 时间 | 是 | 带时区的 ISO-8601，如 `2026-12-20T14:05:00+08:00` |
| 回复 | 仅 out | 所回复的较早记录 id（同事务文件名去掉 `.md`） |
| 引用 | 否；`converted` 必填 | 已存在的仓内相对 POSIX 路径，逗号分隔；`converted` 至少一个 |
| 任务 | `dispatch` / `continue` 必填 | 任务引用 `task/{transaction-id}/T-{名称}.md`，逗号分隔 |
| 结果 | 仅 `out/close` | `converted` / `answered` / `no-change` / `rejected` / `duplicate` / `withdrawn` |

第一条记录只能是 `in/request` 或 `in/feedback`。`任务` 字段只能出现在 `out/dispatch` 与 `out/continue`：任务由系统派发纳入事务，外部输入不能直接授权任务。正文写在 `## 内容` 之后，必须非空。

## 状态推导

状态只从该事务的执行历史推导，不单独存储。**当前状态由最新一条记录决定**：

| 最新记录 | 状态 |
|---|---|
| `in/request`、`in/feedback`（`Closed` 后也据此重新打开） | `Open` |
| `out/reply`、`out/need-info` | `Pending` |
| `out/dispatch`、`out/continue`（必须带任务） | `Progressing` |
| `in/withdraw` | `Withdrawing` |
| `out/close` | `Closed`（结果取 `结果` 字段） |

- `dispatch` / `continue` 一旦写入就是 `Progressing`，即使关联任务随后进入 `Doing` / `Reviewing` / `Blocked` / `Done`。任务状态不直接改事务状态；要等待外部或收口，由系统显式追加新的 `out`。
- 外部提出撤回时，系统可能还需要取消或验收任务，所以 `in/withdraw` 先进入 `Withdrawing`。此时只允许追加 `out/close` 且结果必须是 `withdrawn`；该事务至今关联的所有任务必须已是 `Done` 或 `Dropped`，否则不能关闭。
- `out/close` 要求该事务关联的全部任务已 `Done` 或 `Dropped`；从未派发过任务时可直接收口。
- `Closed` 后只能追加普通的 `in/request` 或 `in/feedback`，重新打开为 `Open`；不能直接再写 `out`，也不能再 `withdraw`。
- 每个 `out` 的 `回复` 必须指向同事务更早的记录。允许在 `Open` 时直接 `dispatch`（外部输入即足够的工作）；不强制先 `reply` 再派发。

## 命令

完整参数表只在 [AGENTS.md §3.6](../AGENTS.md#36-调用示例)。工作示例：

```bash
# 外部输入（正文可作参数，也可由标准输入提供）
bash scripts/ssdctl.sh transaction append 2026-12-20-demo \
  --direction in --kind request --text "请评估把通知合并到每日摘要。"

# 系统答复； --reply-to 写同事务较早记录的 id
bash scripts/ssdctl.sh transaction append 2026-12-20-demo \
  --direction out --kind reply --reply-to 2026-12-20-demo-01-in \
  --refs "prd/2026-12-20/daily-digest.md" --text "已登记，问题待澄清。"

# 派发任务；任务文件必须已存在于 task/2026-12-20-demo/
bash scripts/ssdctl.sh transaction append 2026-12-20-demo \
  --direction out --kind dispatch --reply-to 2026-12-20-demo-02-in \
  --tasks "task/2026-12-20-demo/T-01-draft-prd.md" --text "开始起草 PRD。"

# 收口（converted 必须有 --refs）
bash scripts/ssdctl.sh transaction append 2026-12-20-demo \
  --direction out --kind close --reply-to 2026-12-20-demo-01-in \
  --outcome converted --refs "prd/2026-12-20/daily-digest.md" \
  --text "PRD 已就绪。"

# 只读派生状态；gate 由 check-transactions.py 校验
bash scripts/ssdctl.sh transaction scan --json
```

`--at` 可显式指定带时区的时间（测试/回放用）。写盘失败退出码为 `1`，零写入；用法错误为 `2`。`transaction/` 不存在时扫描与门禁报告未启用并跳过。

## 事务与任务

`dispatch` / `continue` 引用任务文件即把任务纳入本事务。新派发或继续时，任务必须存在且未处于 `Done` / `Dropped`；其 `依赖` 必须已 `Done`，或属于本事务并同时被纳入（可以是之前已派发的）。详见 [task/README.md](../task/README.md)。

任务处于 `Doing` / `Reviewing` / `Blocked` / `Done` 等状态不改写事务记录。`Progressing` 只表示最近一次系统输出是派发/继续；系统决定继续等待时，追加 `reply` 或 `need-info` 转为 `Pending`；全部任务收口并答复外部后，用 `close` 关闭。事务收口前全部关联任务必须终态，是两条状态轴之间唯一的硬约束。

`transaction/` 不是可选规格层，不计入 README 的规格层统计。`transaction scan` 与 `gate` 不参与规格 `Draft` / `Ready` 的生命周期。
