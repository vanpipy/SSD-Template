# T-91 负向探针：未派发任务不可领取

> **事务**: 2026-12-28-csvfacts-pilot
> **来源**: transaction/2026-12-28-csvfacts-pilot-01-in.md
> **目的**: 仅作为授权负向控制：任务定义存在但从未被 out/dispatch 纳入，任何格式合法的 actor 尝试 claim 都应因未授权任务而拒绝；随后丢弃探针。
> **完成条件**: 只观察拒绝输出，不产出交付物；由有权者 drop，最终为 Dropped。
> **写集**: pilot/2026-12-28-csvfacts/98-undispatched-probe.log

## 说明

这是负向测试夹具，不是交付任务。机器是否区分 actor 权限将单独如实记录，不能把角色名当作真实身份认证。

---

