# P2 csvfacts pilot evidence report

> **Historical evidence (pre-P0).** This pilot ran at SSD `84ba48e`, when Plan was still an active specification layer. P0 later retired Plan and removed the normative `plan/2026-12-28-csvfacts/csvfacts.md`; the raw logs and readbacks below are preserved as observations from that earlier contract, not as current lifecycle guidance or a still-valid Plan artifact. Paths under `task/`, `transaction/`, and `.swarm/runtime/` below are pilot-time locations. The completed task definitions, transaction records, and raw event ledger are preserved byte-for-byte under `pilot/2026-12-28-csvfacts/historical-control/`; the live board is empty after migration.

Pilot date: 2026-12-28 UTC (2026-12-29 +08:00). Outcome: **completed locally with recorded limitations**.

This was a real execution against a separate repository, not a fixture inside SSD. The work was performed by the pilot Developer (`agent:developer`) under Coordinator delegation; the same agent authored the specifications and acted as local reviewer. `agent:lead` is a recorded delegated-acceptance actor, **not an independent reviewer or human approval**.

## Revisions and artifacts

- SSD A: `D:\project\SSD-Template`, started at `678f380bf7989ede5185499a2d6c0428b01b351b`; delivered as the pilot commit whose content includes this report. No network push.
- External B: `D:\project\ssd-pilot-csvfacts`, a new local Git repository.
  - Initial skeleton: `ca961bd6bc38e8df40bbc19e4dada3736844000a`.
  - Tests-only, observed Red: `0b3cdff1a670c6b5a5dba8fdf6afd37949f7e046`.
  - Implementation, observed Green: `310c94cb03906a7b9898fda54e27779ebac4652e`.
  - Repository gates: `5cb687aa8b9c57d9355afab469db09cfb9c21090`.
  - Final external `main`: `f3f65b582307bb6dbe6c7581153941f6bcaf643a`, a local `--no-ff` merge with parents `ca961bd` and `5cb687a`. The merge message explicitly says local agent-reviewed integration, not a hosted PR, independent review, or human approval.
- Specifications: [PRD](../../prd/2026-12-28/csvfacts.md), four-file [Tech Design](../../tech_design/2026-12-28-csvfacts/README.md), the pilot-time Plan (retired and removed by P0; no longer present), and the pilot-time task definitions now preserved under `historical-control/task-2026-12-28-csvfacts-pilot/`.
- Runtime-owned records: `transaction/2026-12-28-csvfacts-pilot-01-in.md`, `transaction/2026-12-28-csvfacts-pilot-02-out.md`, and `.swarm/runtime/task-events.jsonl`; these were written through `ssdctl.sh`, not edited by hand.

## Actual execution and checks

All Python checks used WSL `python3` 3.13.14 with no installation or network. The external code uses only the standard library; tests write fixtures only into temporary directories.

| Step | Actual command or action | Recorded result |
|---|---|---|
| Draft gates | `bash scripts/ssdctl.sh advance <artifact> --to Ready --actor agent:developer` for PRD, TD, Plan | CLI advanced all three to Ready with automatic criteria; reviewer stamped `agent:developer`, method automatic criteria, not human. |
| Dispatch | `ssdctl.sh transaction create ... --source ... --to ... --tasks ...` and CLI-observed task brief/scan | Transaction request and dispatch recorded; T-01..T-05 all referenced; T-90 included only as conflict probe; T-91 deliberately omitted. |
| Red | `python3 -m unittest discover -s tests -v` at `0b3cdff` | Exit 1; `Ran 2 tests`, `FAILED (errors=2)`, missing `csvfacts.core`/`csvfacts.cli`; see [red log](01-red-tests.log). |
| Green | same command at `310c94c` | Exit 0; `Ran 22 tests in 0.020s`, `OK`; see [green log](02-green-tests.log). |
| Gates | `python3 -m compileall -q src tests`, then unittest at `5cb687a` | Both exit 0; 22 tests `OK`; see [local gates log](03-local-gates.log). |
| Merge | `git merge --no-ff feature/csvfacts-cli -m ...` on `main` | Merge commit `f3f65b582307bb6dbe6c7581153941f6bcaf643a`; clean worktree. |
| Merge verification | `python3 -m compileall -q src tests`, then unittest at `f3f65b5` | Both exit 0 on exact merged main; 22 tests `OK`; see [merge verification log](04-merge-verification.log). |
| End-to-end smoke | `PYTHONPATH=src python3 -m csvfacts check ...` on merged main | Human valid summary exit 0; JSON valid exit 0 with `schema_version: 1`, `valid: true`, 2 columns, 3 rows, empty counts `[0,1]`; bad-width JSON exit 1 with `row_width`, record 2/line 2 and no secret value; missing-file JSON exit 2, stderr `csvfacts: cannot read missing.csv: No such file or directory`, stdout 0 bytes. See [CLI smoke transcript](05-cli-smoke.log). |
| Implemented | `ssdctl.sh advance prd/2026-12-28/csvfacts.md --to Implemented --actor agent:developer --external external:csvfacts-local-merge-f3f65b582307bb6dbe6c7581153941f6bcaf643a` | CLI advanced PRD, TD and Plan together to Implemented at `2026-12-29T00:12:09+08:00`; PRD retains criteria plus external fact, TD and Plan cite the actual merge SHA. |

The 22 observed tests cover valid UTF-8/BOM/CRLF/Unicode, quoted commas and multiline records, logical-record versus physical-line accounting, empty trailing cells, header-only files, every documented issue category, width/blank-row boundaries, redaction, deterministic human/JSON output, missing/unreadable input, usage errors, and temporary-directory isolation. The smoke transcript complements those tests with one invocation on the merged revision.

## Requirement and control results

| Requirement or promised control | Result | Evidence |
|---|---|---|
| Ready specs → scan/dispatch/brief | Met | CLI transitions above; task brief for T-02 showed `Ready`, `dispatchable: true`, empty reasons; actual dispatch record 02. |
| Real external TDD, Red then Green | Met | Separate B checkout; tests-only `0b3cdff` failed before implementation commit `310c94c` passed. Old local prototype remains only under archive ref, not as the delivered feature. |
| Gates on exact revision → local merge → gates on merged main | Met | Logs 03/04 bind runtime results to `5cb687a` and `f3f65b5`; merge parent is `5cb687a`. |
| External merge fact → Implemented | Met for the recorded fact; validation limited | Actual local merge SHA supplied and stored by CLI. CLI does not resolve that SHA (below). |
| Claims/submission/acceptance/close through CLI | Met | Per-task ledger events produced by `task claim`, `task submit`, `task accept`, `task drop`; close through transaction append after report acceptance. |
| Same Developer implements; truthful actors | Met | Red/Green/merge were performed by `agent:developer`; acceptance was delegated `agent:lead`; no separate independent QA or human signature claimed. |
| Unauthorized actor claim rejected | Met in tested narrow case; identity policy limited | Earlier `task claim .../T-91-undispatched-probe.md --actor agent:outsider` exited 1: task was not referenced by any dispatch/continue transaction. Malformed `--actor nobody` exited 2. Outsider claim of Running T-05 also exited 1 because the attempt is already Running, which is not an identity check. Authorization is transaction dispatch coverage, not a comparison against a named assignee. |
| Accept before submit rejected | Met | Earlier accept of Running T-01 exited 1. Rechecked on Running T-05: exit 1, `尝试 #1 状态为 Running，不能 accept`; no event appended. |
| Unsatisfied dependency / input claim rejected | Met | Before T-01 finished, claim of T-02 exited 1 with T-01 dependency Open and missing `pilot/2026-12-28-csvfacts/01-red-tests.log`. |
| Write-set conflict rejected | Met | While T-01 was Running and owned the same output path, claim of T-90 exited 1: write set conflicts with Running T-01 attempt #1 on `pilot/2026-12-28-csvfacts/01-red-tests.log`. T-90 was later dropped without delivery. |
| Close with open tasks rejected | Met | Actual attempted transaction append out/close with outcome converted while T-05 was Running exited 1: related tasks must be Done or Dropped; T-05 currently Open. No transaction record was written. |
| Missing merge fact rejected | Partial / material gap | Earlier Implemented dry-run without `--external` exited 1: `进入 Implemented 需要 external: 依据`. However a dry-run with the literal `external:missing-merge-fact` exited 0 and planned all three artifacts: the CLI checks only token presence/shape, not that the fact exists. The real run used a real SHA, but the missing-fact control is **not met** as a machine guarantee. |
| Hosted PR/CI or independent human review | Not applicable / not claimed | No remote configured or pushed, no hosted checks or PR. External local gates and local agent review only. |
| Final readbacks | Met | After T-05 acceptance and close: `task scan --json` showed five Done and two Dropped; `task verify --json` returned `ok: true`, 7 tasks, 17 events, no problems/warnings; `transaction scan --json` showed the pilot `Closed`, `converted`, 3 records; `gate --json` exited 0 with 9/9 gates passing, 13/13 criteria and 11/11 artifacts without problems. Raw readbacks are saved as `06-task-scan.json` through `09-gate-final.json` in this directory. |

## Negative-control provenance and limitations

- Rejections listed against Running T-05 were rerun on the final board and observed directly while T-05 was active. Dependency/input, write-conflict, undispatched-actor, early-accept and missing-fact observations were made earlier in this same pilot run; rejected events are not appended to the task ledger. This report is an authored, truthful transcription, not a claim that every rejection was captured as a raw machine stream.
- There is no independent agent review, hosted CI status, GitHub PR, human signature, or cryptographic attestation of the merge fact. The Coordinator will arrange independent post-hoc validation; that is future evidence, not part of this Developer self-report.
- `check-repo-baseline` passed with warnings that TD baseline `A 678f380` and `B cb54173` lag their branch heads. Those SHAs describe the design/draft prototype baseline; the delivered external lineage is `ca961bd → 0b3cdff → 310c94c → 5cb687a → f3f65b5`. Baseline warnings did not fail gates.
- Task write sets use SSD-relative paths. External B paths are documented in each task body but are outside the CLI's conflict domain, so write-set protection covered the evidence files, not concurrent edits inside B.
- No mypy/pyright or third-party linter was configured or run. `compileall`, stdlib unittest and the smoke transcript are the executed checks. Python 3.11/3.12 were not available for runtime interoperability testing; `requires-python >= 3.11` is a declared floor, while execution used 3.13.14.

## P0 implications

1. `advance --to Implemented --external` validates only the presence of a nonempty `external:` token. An arbitrary nonexistent reference is accepted by dry-run. Before relying on this as an implementation gate, the workflow should resolve an external fact (for example a Git repository/ref/SHA and merge-parent check) or label the field as an unverified attestation.
2. Actor authorization is dispatch-reference based; it is not assignee identity enforcement. The pilot used honest IDs, but a policy requiring named actors would need an explicit claim policy beyond the current evidence.
3. External code changes are not representable in task write sets, so cross-task write-conflict protection stops at evidence paths unless a repository-aware write scope is added.
