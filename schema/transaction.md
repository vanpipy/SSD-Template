# Transaction 记录模板

每条记录是 `transaction/{YYYY-MM-DD}-{name}-{NN}-{in|out}.md`，只能追加，不能改写。格式校验由 `scripts/check-transactions.py` 与 `scripts/lib/transactions.py` 执行；语义说明见 [transaction/README.md](../transaction/README.md)。

## 元数据

| 字段 | 必填 | 可选值 / 形态 |
|---|---|---|
| 方向 | 是 | `in` / `out`，与文件名后缀一致 |
| 类型 | 是 | `in`: `request` / `feedback` / `withdraw`；`out`: `reply` / `need-info` / `dispatch` / `continue` / `close` |
| 时间 | 是 | 带时区 ISO-8601：`YYYY-MM-DDTHH:MM:SS+08:00`（或 `Z`） |
| 回复 | 仅 out | 同事务较早记录的 id（文件名去掉 `.md`） |
| 引用 | 否；`converted` 必填 | 仓库相对 POSIX 路径，逗号分隔；必须存在 |
| 任务 | `dispatch` / `continue` 必填 | `task/{transaction-id}/T-{名称}.md`，逗号分隔；必须存在且属于本事务 |
| 结果 | 仅 `out/close` | `converted` / `answered` / `no-change` / `rejected` / `duplicate` / `withdrawn` |

`in/withdraw` 不写 `结果`；`out/close` 的 `结果` 为 `withdrawn` 时，前一条必须是 `in/withdraw`。其他类型不写 `结果`。`任务` 字段只允许 `out/dispatch` 与 `out/continue` 使用。

## 模板

```markdown
# Transaction {YYYY-MM-DD}-{name} #{NN} {in|out}

> **方向**: in|out
> **类型**: request|feedback|withdraw|reply|need-info|dispatch|continue|close
> **时间**: 2026-12-20T14:05:00+08:00
> **回复**: {YYYY-MM-DD}-{name}-{NN}-{in|out}
> **引用**: prd/{YYYY-MM-DD}/{topic}.md
> **任务**: task/{YYYY-MM-DD}-{name}/T-{名称}.md
> **结果**: converted|answered|no-change|rejected|duplicate|withdrawn

## 内容

正文必须非空。可以包含子标题与列表；`## 内容` 之后整段都是正文。
```

按记录实际适用性保留或省略字段；不要写空字段。列表用英文或中文逗号分隔并去重。文件用 UTF-8 与 LF 行尾。

## 状态推导

| 最新记录 | 状态 |
|---|---|
| `in/request`、`in/feedback` | `Open` |
| `out/reply`、`out/need-info` | `Pending` |
| `out/dispatch`、`out/continue` | `Progressing` |
| `in/withdraw` | `Withdrawing` |
| `out/close` | `Closed`（结果取 `结果`） |

第一条记录只能是 `in/request` 或 `in/feedback`；序号在 in/out 间共享，可以跳号，不可重复或复用。`Withdrawing` 时只可追加 `out/close` 且结果必须为 `withdrawn`。`close` 要求该事务关联的全部任务已 `Done` 或 `Dropped`，未派发过任务则直接允许。`Closed` 后只有普通 `in` 可以追加并重新打开为 `Open`。收口前任务是否终态由任务账本回放判定；任务状态不随新记录写入而变化。
