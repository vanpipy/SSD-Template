---
name: sync-status
description: >-
  两层规格与可选独立测试用例的生命周期操作编排。调度依据全部在仓内：scan 给出可调度集合与依赖许可，criteria 判定，advance 代写状态块与复审块。
  Use when 需要把规格从 Draft 推进到 Ready、凭真实外部事实把同时存在的同主题 PRD + Tech Design 成对原子推进到 Implemented（只有 PRD 而无同主题 TD 时仍可单独推进该 PRD）、独立处理可选 Test Case 的生命周期，或依据 external 事实处理 Deprecated 级联。人工接入与 agent 走同一条流水线：通过 `transaction append --direction in` 追加输入，或在制品复审段自己署名，然后跑同一条 advance。
---

# sync-status

本 skill 只编排制品生命周期，不定义任务或授权。PRD 与 Tech Design 是仅有的两层生命周期规格；PRD 位于 `prd/`，Tech Design 位于 `tech_design/`，可选的黑盒测试用例独立管理于 `test_cases/`。规格状态枚举为 `Draft / Ready / Implemented / Deprecated`；任务、尝试与事务是另两条轴，不随规格状态自动变化。

> **调度依据在仓内**：可推进集合与依赖许可由 `bash scripts/ssdctl.sh scan --json` 从制品状态块与判据推导。外部工单、任务板、聊天与 PR 可视化不是资格来源。
> **状态由机器代写**：能否推进看判据、上游就绪与真实外部事实，写入统一经 `ssdctl advance`。agent 最多按判据把规格推进到 `Ready`；`Implemented` 与 `Deprecated` 只凭可核查外部事实。

## 执行阶段

每个阶段开始时在汇报里写明 `phase: <name>`。phase 是内部工作分段，不假设宿主显示某种模式。

| Phase | 做什么 |
|---|---|
| `scanning` | 运行 `scan --json`，读取仓内可推进项、依赖许可与具名原因 |
| `locating` | 用 scan 返回的路径与引用定位目标及其仍存在的下游；不从旧目录约定猜测 |
| `advancing` | 先 `--dry-run` 再对准确目标运行 `advance`，不手改状态 |
| `cascading` | 对 `Deprecated` 全量处理引用它且仍存在的下游，再回读一致性 |
| `validating` | 运行 `gate`、`scan --check` 与相关 `verify`，汇报真实退出码 |

## When to Use

- 判据全绿且上游就绪，需要把 PRD 或 Tech Design 从 `Draft` 推进到 `Ready`。
- 人工审查并合并 PR，拿到 PR URL、合并提交等真实外部事实，需要推进 `Implemented`：同主题 PRD + Tech Design 同时存在时成对原子推进；只有 PRD 而无同主题 TD 时，仍可单独推进该 PRD。
- 某个 PRD 或 TD 有真实外部废弃事实，需要处理其下游的 `Deprecated` 级联。
- 可选 Test Case 集确有该层的外部事实（例如用例实际执行通过），需要按其独立生命周期处理，而非跟随 PRD/TD 成对推进。
- 上游重大变更使下游需要重审时，定位受影响制品并交回对应产出 skill 修订。
- 不确定现在什么可推进：先 `scan`，不要凭编号、聊天或印象计算。

## 输入与前提

| 输入 | 必填 | 说明 |
|---|---|---|
| 目标路径 | 否 | 指定一个制品时只处理相关范围；省略时按 `scan` 返回逐项判断 |
| 目标状态 | 否 | `Ready` / `Implemented` / `Deprecated`；`--to` 不含 `Draft`，省略时按判据、依赖与事实决定 |
| 外部依据 | 终态必填 | `--external <ref>` 或制品中既有的真实外部事实；不得编造，也不得从别制品抄 |
| 人工接入 | 否 | 人在自己的复审块署 `评审人` / `评审日期` / `评审结论` / `评审方式`，或用 `transaction append --direction in` 写外部输入 |

| 依赖 | 位置 | 用途 |
|---|---|---|
| 状态与写入边界 | `AGENTS.md` §3.3 | 权限、成对推进、复审与级联口径；完整流程契约见下节 Cross-References |
| 判据权威 | `schema/criteria.json` 与各制品模板 | 必填段、blocking 标记、状态依据 |
| 唯一入口 | `bash scripts/ssdctl.sh` | `scan` / `criteria` / `gate` / `advance` / `verify` |
| 审计留痕 | 状态块、复审段、git 历史 | 机器写入的状态和人工决定可回读 |

## 扫描：先消费仓内调度结果

`scan --json` 对每个制品给出 `dispatchable`、上游解析和具体原因。推进资格是仓内合取谓词的结果，不由本 skill 另算；主要含义如下：

| 条件 | 含义 |
|---|---|
| `state_ok`、`not_deprecated` | 处于允许推进的状态，已废弃者不再推进 |
| `labels_ok` | 必需标签满足；项目未配置标签时按 scan 的 `not_configured` 处理 |
| `upstream_ready` | 适用的上游状态块已就绪；PRD 无上游，TD 依赖同主题 PRD，独立 Test Case 不靠规格进度取得资格 |
| `layer_resolved` | 上下游路径可解析；缺失时保留具名 `missing`，不补造上游 |

- `blocked`：上游缺失或不可解析，不起草、不推进依赖它的下游。
- `draftable`：上游尚未就绪，只可起草为 `Draft`，不可推进到 `Ready`。
- `committable`：上游已 `Ready` 或 `Implemented`，可按判据推进到 `Ready`。

许可是 `scan` 现算的派生结论，不写入状态行。PRD 与 TD 分别按自身判据到 `Ready`；适用的已就绪规格可以作为授权任务的输入，不表示代码完成或 V 用例已运行，也不要求仅有 PRD 的项目先补建 TD。

## 转换一：到 `Ready`

必须该层全部 `blocking: true` 判据通过且上游许可成立。失败的非阻断项必须在制品复审段以 `> **已知问题**: <criterion-id> - <说明>` 点名。

```bash
bash scripts/ssdctl.sh scan --json
bash scripts/ssdctl.sh criteria <artifact>
bash scripts/ssdctl.sh queue <artifact>
bash scripts/ssdctl.sh advance <artifact> --to Ready --dry-run
bash scripts/ssdctl.sh advance <artifact> --to Ready --actor agent:<id>
```

退出码 1 时先修真实问题或补具名裁决，再重新预演；失败不写文件。

## 转换二：到 `Implemented`（真实外部事实）

| 对象 | 规则 |
|---|---|
| PRD + Tech Design（两者同时存在） | 只对**已存在且同主题**的规格生效：对其中尚未 `Implemented` 的规格成对原子写入，绝不只写其中一份；已是 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 的同伴阻断推进。依据写 `external:<ref>`，例如真实合并 PR 的 URL 或可核查的合并引用 |
| 仅有 PRD（没有同主题 TD） | 不要求补建 TD；该 PRD 凭自身对应的真实外部事实可单独进入 `Implemented`。若同主题 TD 已存在，则按上一行联动规则处理 |
| 可选 Test Case | 独立生命周期，按自身判据与自己的真实外部事实处理；不参与规格成对推进，也不因规格合并而自动完成 |
| 0 关联代码仓 | 规格停留在 `Ready`，没有外部合并事实就不进入 `Implemented` |
| 证据来源 | 仅 PR merged、合并提交等可核查事实；分支、CI 绿、任务 `Done` 或口头总结都不够 |
| 人工决定 | 不伪造人工署名；非空复审块由 `advance` 原样保留 |

```bash
# 先预览全部将写目标与内容（同主题 PRD + TD 都在时会列出两者）
bash scripts/ssdctl.sh advance <artifact> --to Implemented --external <real-ref> --dry-run
# 一次命令原子提交这一转换，不对同时存在的 PRD、TD 分别运行两次
bash scripts/ssdctl.sh advance <artifact> --to Implemented --external <real-ref> --actor agent:<id>
```

缺少 `external:` 依据，或同时存在的同主题 PRD / TD 中有 `Draft` / `Deprecated` 同伴时，工具拒绝该次推进且零写入；不要为了成功而删掉一份、补造一份或改写依据。已是 `Implemented` 的同伴不改写。只有 PRD 而无同主题 TD 时，缺 TD 本身不是阻断。成功后用 `verify` 与 `scan --json` 回读实际写入的规格；两份都在且本次推进了它们时，确认状态时间、依据一致且来自同一次原子操作。

## 独立 Test Case

仅在项目确实启用 `test_cases/` 时工作。先按该目录模板与 `schema/criteria.json` 中适用的判据产出和校验；`Ready` 走自身判据，`Implemented` 要自己的真实外部执行事实，不把规格 `Ready` 或 TD 的 V 声明当作通过。它不随规格成对推进；仅在上游仍被引用且发生 `Deprecated` 级联时随之终止。不要为本 skill 凭空创建 `test_cases/` 或补 `key-points` 以满足别的层。

## 转换三：`Deprecated` 与级联

`Deprecated` 的 `状态依据` 只允许 `external:<ref>`，不得用 `criteria:`。上游废弃时，处理所有引用它且仍存续的下游：

| 上游 | 下游范围 | 动作 |
|---|---|---|
| PRD | 引用它的 TD，及引用它的可选 Test Case | 按真实外部依据处理 `Deprecated`，备注「级联自上游 {path}（{日期}）」 |
| TD | 引用它的可选 Test Case | 同上 |

缺什么就不补建什么；不存在的可选制品没有义务。级联只改状态和备注，不删除或改写下游内容。先 `scan --json` 再按引用定位，逐份确认实际下游，执行后回读；不要硬编码历史样例目录。若工具报告某下游未级联，保留失败并补齐，不手改状态让它变绿。

## 上游重大变更与重审

若复审确认上游重大变更会影响下游，受影响的下游须重审；由对应产出 skill 回到 `Draft` 形成修订并写明「需重审（上游 {path} 于 {日期} 回退）」。`advance --to` 不接受 `Draft`，因此不手改状态或伪造 `external:` 来制造回退。轻微修订不强制回退，但下游应复核引用与场景，不能把旧 `Implemented` 当作新变更已经交付的证据。

## 收尾校验

```bash
bash scripts/ssdctl.sh gate
bash scripts/ssdctl.sh scan --check
bash scripts/ssdctl.sh verify <artifact>
```

退出码全仓统一：`0` 通过，`1` 业务或校验失败，`2` 用法或内部错误。`gate` 报「上游已 Deprecated 但下游仍 Ready/Implemented」即漏级联。只报告实际运行的结果；结构全绿不等于判据全绿，判据全绿不等于已实现。

## 权限边界

| ❌ 不要 | ✅ 应当 |
|---|---|
| 手改状态块四行或绕过 `advance` 改状态 | 由 `advance` 代写，`verify` 回读 |
| 用 `agent:` 冒充人工或代填 handle | 只署 `agent:<id>`；`human:` 与人工 handle 由本人写，机器不改已有署名 |
| 凭分支、CI、任务 `Done` 写 `Implemented` | 只凭真实外部合并事实；同主题 PRD + TD 都在时成对原子推进，只有 PRD 时依事实单独推进 |
| PRD + TD 都在时对任一成员单独写 `Implemented`，或为了成对补造缺失规格 | 保持对同时存在的规格成对原子；已 `Implemented` 的同伴不改写，`Draft` / `Deprecated` 同伴阻断；没有同主题 TD 时不要补造 |
| 把 Test Case 当作规格对成员或任务前置条件 | 保持独立；只按自身生命周期处理 |
| 用 `criteria:` 推进 `Deprecated` | 仅用真实 `external:` |
| 级联时删下游内容 | 只写状态与备注，保留内容待重审 |
| 手改派生统计、索引或任务/事务状态 | 重新运行工具；任务与事务只走各自命令 |
| 为让门禁通过而修改 `schema/**` 或删判据 | 修真实问题；模板只读，变更须另行授权 |
| 不经授权运行 `git commit` / `push` / 切分支 | 遵守当前任务授权；提交、合并、发布由有权限者控制 |

常见错误：把 `advance` 退出码 1 当成“写了一半”（实际零写入）；只处理上游不管下游（`gate` 会暴露）；把 V 清单或任务通过报告当成外部合并事实；把规格 `Ready` 当成测试通过；把 `Test Case` 勾选当成实际执行证据。

## Tips

- 每次先 `scan --json`；`--dry-run` 是安全预览，确认目标与依据再实跑。
- 状态依据来自外部系统原文，报告里带上真实引用；拿不到就不写终态。
- 只查仍存在的下游路径；可选目录缺失正常，不应制造空壳或模板样例。
- 推进后回读实际写入的规格；同主题 PRD 与 TD 都在且本次一起推进时，确认状态时间、依据一致且都来自同一次原子操作。已是 `Implemented` 的同伴保持原样，单独的 PRD 直接回读该 PRD。

## Related Skills

- `.agents/skills/to-prd/SKILL.md`、`.agents/skills/to-tech-design/SKILL.md`：两层规格的产出与修订。
- `.agents/skills/to-test-cases/SKILL.md`：可选独立黑盒测试用例的产出。
- `.agents/skills/validate-spec/SKILL.md`：全量校验与门禁复核。
- `AGENTS.md` §3.3、§3.6。
- `WORKFLOW.md` §5、§8；`schema/criteria.json`；`scripts/ssdctl.py`。
