# T-01 先提交失败的核心与 CLI 契约测试

> **事务**: 2026-12-28-csvfacts-pilot
> **来源**: transaction/2026-12-28-csvfacts-pilot-01-in.md
> **目的**: 按 Ready Plan 的 V-1..V-6 在外部仓 B 的 feature/csvfacts-cli 上先落测试提交，观察实现缺失导致的真实 Red，并保留输出。
> **输入**: plan/2026-12-28-csvfacts/csvfacts.md, tech_design/2026-12-28-csvfacts/README.md
> **产出**: pilot/2026-12-28-csvfacts/01-red-tests.log
> **完成条件**: 外部 feature 分支存在仅新增 tests/test_core.py 与 tests/test_cli.py 的提交；在该提交真实运行 stdlib unittest 出现预期失败且日志含命令、退出码与失败摘要。
> **写集**: pilot/2026-12-28-csvfacts/01-red-tests.log

## 说明

A 仓写集仅登记仓内可写的 Red 日志。真正的外部代码写域是 B 仓 feature/csvfacts-cli 的 tests/ 下两个文件，由外部 git 提交固化；task 机器的仓内路径语法不能登记跨仓路径，这是本次试点的实际边界。先测试后实现，不修改 B main，不 push。

---

