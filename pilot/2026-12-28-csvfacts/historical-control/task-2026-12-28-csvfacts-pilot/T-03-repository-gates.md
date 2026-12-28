# T-03 固化外部仓本地门禁并复验编译和测试

> **事务**: 2026-12-28-csvfacts-pilot
> **来源**: transaction/2026-12-28-csvfacts-pilot-01-in.md
> **目的**: 在外部 B 仓新增诚实的本地 AGENTS.md 门禁，运行 compileall 与完整 unittest，记录 docs 提交和精确 SHA。
> **输入**: pilot/2026-12-28-csvfacts/02-green-tests.log, plan/2026-12-28-csvfacts/csvfacts.md
> **产出**: pilot/2026-12-28-csvfacts/03-local-gates.log
> **完成条件**: B 的 feature 分支新增 AGENTS.md 提交；该 revision 上 compileall 退出 0、unittest 22/22 通过；日志明确无 hosted CI、无人工审批。
> **依赖**: task/2026-12-28-csvfacts-pilot/T-02-implementation.md
> **写集**: pilot/2026-12-28-csvfacts/03-local-gates.log

## 说明

外部写域为 B 仓 AGENTS.md。compileall 只证明可编译，不是静态类型检查或独立 lint。此任务与 T-02 的 A 日志写集不相交。

---

