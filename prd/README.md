# PRD(产品需求)

> **Layer 1**。收敛后的产品需求文档。产出路径为 `prd/{YYYY-MM-DD}/{topic}.md`。
> 原始素材的往复与系统输出不写进本目录，统一记在仓根 [transaction/](../transaction/README.md)。

## 规格层(共 2 层)

| Layer | 位置 | 状态 |
|-------|------|------|
| Layer 1 | `prd/{YYYY-MM-DD}/{topic}.md` | Draft → Ready → Implemented / Deprecated |
| Layer 2 | `tech_design/{YYYY-MM-DD}-{topic}/` | Draft → Ready → Implemented / Deprecated |

PRD 与 Tech Design 是仅有的两层生命周期规格；可选黑盒测试用例独立管理，不属于这两层，也不存在第三层规格。

> **agent 的权限天花板 = `Ready`**:`Ready` 由 `ssdctl advance` 按 `schema/criteria.json` 判据全绿后代写;`Implemented` 需外部事实(外部 PR merged),合并动作仍由人执行。详见 [AGENTS.md](../AGENTS.md) §3.3。

> `prd/{YYYY-MM-DD}/` 只放通过命名的 PRD 制品；其它文件会被 `check-naming.py` 拒绝。
> 外部输入以 Transaction 记录表达，不是规格层，也不产生第二套任务或状态。

## 文件夹结构

```text
prd/
├── README.md
└── {YYYY-MM-DD}/               ← 日期分桶
    └── {topic}.md              ← Layer 1: PRD(Step 1 产出)
```

**目录命名**: `{YYYY-MM-DD}`,必须是规范日期(`^[0-9]{4}-[0-9]{2}-[0-9]{2}$`)。
**PRD 命名**: `{简短主题}.md`,topic 必须匹配 `^[a-z0-9]+(-[a-z0-9]+)*$`(小写字母与数字,中划线分隔,如 `login` / `checkout-flow`)。一个日期可有多个 PRD(1:N 关系)。
**原始输入**: 写入 `transaction/{YYYY-MM-DD}-{name}-{NN}-in.md`，用 `ssdctl transaction append` 追加；不得在 `prd/` 下创建无 topic 的草稿文件。

## 转换关系(外部输入 → Layer 1)

- **1:1**: 一份原始文档对应一个 PRD
- **1:N**: 一份原始文档(如 `history-apis.md`)拆成多个 PRD
- **N:1**: 多份原始文档合成一个 PRD
- **N:N**: 更复杂的 1→N→M 组合

## 放什么(Layer 1 PRD)

- 产品的「为什么」「目标」「场景」「不在范围」
- 元信息:状态 / 负责人 / 创建日期 / 最后更新
- 状态机: Draft → Ready → Implemented | Deprecated

> 门禁清单 5 项:为什么 / 目标 / 场景 / 不在范围内 / 复审。权威定义见 [schema/prd.md](../schema/prd.md)。
> **评审签署**:`## 复审 (Review)` 段含 `评审人` / `评审日期` / `评审结论` / `评审方式` 四行,升 `Ready` 前四行必填;`Draft` 阶段值可留空(段本身必须存在)。取值见 [schema/prd.md](../schema/prd.md) 与 [WORKFLOW.md](../WORKFLOW.md) §5。

## 模板

见 [schema/prd.md](../schema/prd.md)

## 仓内样例

模板不内嵌业务样例；按 [schema/prd.md](../schema/prd.md) 在自己的 fork 中产出实际 PRD。验证用例 `V-n` 在 Tech Design 中声明，并由任务实际执行留证，不写入本目录。

## 关联视图

| 层 | 位置 | 用途 |
|----|------|------|
| PRD 关联矩阵 | 根 [README.md](../README.md) 的「PRD关联矩阵」章节 | 8 类 PRD 关系边。模板见 [schema/prd-matrix.md](../schema/prd-matrix.md) |
| Transaction | [transaction/README.md](../transaction/README.md) | 外部输入与系统输出的追加式记录；不是 PRD 台账 |

## 下一步

基于 Ready PRD,产出 `tech_design/{YYYY-MM-DD}-{topic}/`(默认 v4 四子文件,见 [tech_design/README.md](../tech_design/README.md))。
