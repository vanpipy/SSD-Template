# Archived pilot control records (pre-P0)

This directory preserves the completed csvfacts pilot's control-plane evidence as it existed at commit `84ba48eb1dd936f3b4a8e6c9b95671f41240b1a7`, before P0 retired Plan.

- `task-2026-12-28-csvfacts-pilot/` contains the seven frozen task definitions: five completed delivery tasks and two dropped probes.
- `transaction-2026-12-28-csvfacts-pilot-01-in.md` through `-03-out.md` contain the closed transaction's three records.
- `task-events.jsonl` is the raw 17-event ledger copied from the pilot runtime. It is an archival record only, not live board state.

The originals were moved or copied here without editing their bytes. They reference the retired pilot Plan and pilot-time `task/` and `transaction/` paths; they are therefore outside the active task and transaction scanners. The live board and transaction directories contain only their templates, and current verification does not claim that this archived history is a live workflow.

The authoritative human-readable account, including the pilot's verified outcomes and material limits, is in [the pilot report](../REPORT.md).
