# T-02 实现 csvfacts 使核心与 CLI 契约转绿

> **事务**: 2026-12-28-csvfacts-pilot
> **来源**: transaction/2026-12-28-csvfacts-pilot-01-in.md
> **目的**: 在 T-01 的测试提交之后实现外部仓 B 的 stdlib 包、CLI、打包元数据和 README，并在精确 feature revision 跑全量测试。
> **输入**: pilot/2026-12-28-csvfacts/01-red-tests.log, plan/2026-12-28-csvfacts/csvfacts.md
> **产出**: pilot/2026-12-28-csvfacts/02-green-tests.log
> **完成条件**: B feature 分支新增 src/csvfacts、pyproject.toml 并更新 README.md；python -m unittest discover -s tests -v 为 22/22 通过；日志记录 feature SHA、退出码和运行结果；不修改测试来掩盖实现缺陷。
> **依赖**: task/2026-12-28-csvfacts-pilot/T-01-contract-tests.md
> **写集**: pilot/2026-12-28-csvfacts/02-green-tests.log

## 说明

外部写域是 B 仓 src/csvfacts/、pyproject.toml、README.md。由同一执行者完成，不声称独立 QA。保留先前 oracle 纠错记录：多行引号字段的 record/line 断言以实际物理起始行为准。仅 stdlib，无网络。

---

