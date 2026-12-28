# T-04 执行本地 agent-reviewed 合并并复验

> **事务**: 2026-12-28-csvfacts-pilot
> **来源**: transaction/2026-12-28-csvfacts-pilot-01-in.md
> **目的**: 在精确 feature SHA 复验后，将其以 --no-ff 合入外部 B 的本地 main，并在 merge revision 重跑测试、核对拓扑和清洁状态。
> **输入**: pilot/2026-12-28-csvfacts/03-local-gates.log
> **产出**: pilot/2026-12-28-csvfacts/04-merge-verification.log
> **完成条件**: 日志含合并前 feature SHA 与测试结果、merge commit SHA 与父提交、合并后 main 上 22/22 测试、工作树 clean；明确为本地 agent 审查合并而非托管 PR 或人工批准。
> **依赖**: task/2026-12-28-csvfacts-pilot/T-02-implementation.md, task/2026-12-28-csvfacts-pilot/T-03-repository-gates.md
> **写集**: pilot/2026-12-28-csvfacts/04-merge-verification.log

## 说明

只操作本地 git，不 push。只有 T-02 与 T-03 均 Done 才可领取。合并事实是本任务产出的本地 merge SHA，不伪称外部托管审批。

---

