# NODE-BOT-MODEL implementation ledger

Spec: [handoff](bot-model-support-handoff.md). Branch: `feature/humansl-bundle`.
Base: `b89d153b2845b475c77646d47126928823d19eea`. Execution: primary agent, sequential.
Preserve installation, credentials, revocation history and existing operator settings.
No deployment, publication, production access or changes in another repository.

## Sequence and acceptance matrix

| Step | Criteria | Deliverable / evidence gate | State |
| --- | --- | --- | --- |
| 1 | BM-04, conservativePass | Generated manifest/capabilities schemas, catalogue, pins, synthetic corpus; old schema consumer; explicit compatibility decision; separate contract commit | contract and node fencing passed; actual consumer still pending |
| 2 | BM-02/03/05 | Immutable loaded bundle, role/artifact/internal identity verification, reserved startup probe, effective policy, output validation; focused RED/GREEN tests | implemented; focused pass |
| 3 | BM-04/06 | Engine-generation session fence, restart requalification, shared permits, same-profile concurrent work, targeted cancellation/revoke/lease and late output tests | implemented; focused pass |
| 4 | BM-01 | Pinned explicit fetch/enable/disable using existing artifact/config/lease owners; check before atomic save; doctor/setup instructions; preservation regressions | implemented; focused pass |
| 5 | BM-07, conservativePass | Opt-in real bundle checker; actual CPU run with digests, profiles, pass, cancel/restart, memory/latency; GPU only if available | actual CPU 9x9/19x19 and CLI activation passed on 3075dfa; CUDA unavailable |
| 6 | All | Related tests, default suite, generators, smoke, lint/format, build/artifact review, self-review, local commits and consumer handoff | local gates passed; exact external pending gates in handoff |

## Decisions and shared interfaces

- Contract owns manifest shape and profile allowlist; qualification produces it; resources publishes
  its intersection with operator permission. A boolean alone can never qualify HumanSL.
- `model` remains the main RL slot identity. Bundle identity is not an assign selector.
  Wire stays 1.0.0 with additive hello metadata and an optional boolean conservativePass override;
  older peers must use advertised override support and refresh their generated validator to send
  conservativePass. No global analysis setting is changed.
- Every admitted session binds to one physical engine generation. Replacement must close/fence
  all sessions before publishing a new bundle, including replacement with the same RL digest.
  Site consumer must pin selection to the new hello/session; exact request-level bundle selection
  remains unavailable in 1.0.0.
- Ruling: use the requested separate branch in this checkout, retaining the supplied untracked
  spec; no separate worktree or subagent. User scope overrides workflow defaults.
- Ruling: local commits are authorized by the explicit requested contract checkpoint and final
  exact integration commit; historical launch prohibition in development-handoff is superseded.

## Working state

Read AGENTS, current design/plan, development handoff, acceptance matrix/latest evidence, task spec;
inspected protocol generator, config, resources, engine and session/runtime replacement seams.
Found a replacement race: DeviceRuntime updates Agent.engine without synchronously invalidating
the old session. Fix is mandatory before remote HumanSL use. CPU Eigen 1.16.5 and baseline RL
weights already exist under ignored local/dev/runtime. Current hardware evidence not yet run.
Contract RED: 3 failed (missing manifest and unsupported conservativePass). GREEN: 20 passed
(`tests/test_bundle_contract.py tests/test_protocol.py`). Both generators --check and diff --check
passed. Legacy validator snapshot comes from b89d153 and needs no git/network in packaged tests.
It accepts HumanSL hello/query/result and rejects conservativePass until its corpus is refreshed.

## Runtime progress

- Qualification tests: 18 RED -> 18 GREEN; manual flag cannot advertise unloaded HumanSL.
  Unknown artifact allowlist test RED -> GREEN; only pinned HumanSL gets rank allowlist.
- Session replacement race reproduced with a real second subprocess: queued old-session work
  executed against it. Added engine object lifetime fence and explicit shared-runtime teardown;
  focused 54-test engine/resources/Agent/shared-runtime set passed.
- Activation/read-only doctor/config contradiction tests: 4 RED -> GREEN. Uses existing
  download/hash/atomic-save owners and ExecutionLease. Existing quick reconfigure dropping the
  secondary model reproduced and fixed; explicit disable is now the only quick-flow removal.
- Related tests found a stale quick-check mock signature; updated the test adapter for the new
  qualification arguments, retaining its synthetic-engine rejection assertion. Focused bundle,
  onboarding, local development aggregate: 61 passed before subsequent additive cases.
- Reference bundle harness: 2 RED -> GREEN; actual subprocesses and WebSockets test 29 profiles,
  shared cap/cancel/lease, restart/new hello and stale envelope fencing. Added same-RL/new-HumanSL
  generation test. Unsupported conservativePass stays rejected before slot allocation.
- Result validation rejects malformed/boolean/nonfinite/shape/illegal sentinel values, including
  huge Python integer overflow (RED -> GREEN), without masking/renormalization. Legacy `models`
  display fields retain a safe normalized name; raw filesystem names never leave the engine.
- Actual CPU Eigen 1.16.5 dual-model startup and initial reference 9x9 scenario passed. 29
  distinct policy fingerprints, sum near 1, preserved RL raw values, cancelled neighbour isolation,
  lease_expired and successful requalification. First sampled RSS 1,092,382,720 bytes, one process;
  this precedes final expanded 19x19 check and is not final hardware evidence.
- conservativePass false/true/false with explicit ignorePreRootHistory=false, Tromp-Taylor,
  one allowed pass: observed pass score 73.5 / -0.460604072 / 73.5, winrate
  1 / 0.0662130713 / 1. Global engine config not changed. Default ignored pre-root history
  initially masked the pass distinction; the explicit probe query now retains the relevant history.
- Hardware inspection: Intel Iris Xe, no NVIDIA device. CUDA/VRAM/target acceptance pending.

Default gate: initial 342 passed / 2 skipped / one failed transport-only test stub; adapted that
stub to the new configuration seam. Next complete suite: 345 passed, 2 opt-in checks skipped.
Final focused bundle/protocol/package matrix after added per-position and nested-value safety
cases: 77 passed. These last additions require the final default gate below before completion.
Self-review also added rejection of wrong existing download destinations, malformed introspection
cleanup, safe legacy model labels, and per-final-position/nested HumanSL numeric validation.
Source/wheel build and artifact review pass; isolated wheel smoke passes; extracted sdist
protocol/package tests: 25 passed (pre-final help/fixture-only updates).

CPU final check on committed runtime 3075dfa passed: 29 profiles (9x9), 3 (19x19), RL preservation,
pass effect, cancelled neighbour isolation, lease, restart, stale-generation rejection, zero permits.
Sampled RSS 1,097,441,280 bytes dual vs 565,854,208 RL-only (different warmed workloads).
Explicit real CLI fetch-reuse/disable/enable passed using separate local/bm/operator config and
synthetic vault sentinel. Public sanitized reports are in docs/evidence/human-*.json.

Final complete suite on runtime commit 3075dfa: **354 passed, 2 skipped** in 351.69s. Skips are
explicit container and isolated real SSH opt-ins, not fake passes. Both generators --check,
Ruff check/format, synthetic smoke, refreshed source/wheel build and boundary review passed.
Final isolated wheel smoke passed; 25 protocol/package tests from extracted sdist passed, with
legacy schema and actual sanitized evidence included. Self-review was performed by the primary
agent as requested; all found implementation defects were fixed with focused regressions.

Handoff: [bot-model-handoff.md](bot-model-handoff.md). No source work remains in this assignment.
Actual consumer selection/fencing, CUDA/VRAM, other model pairs and sustained device acceptance
remain explicitly pending. No site, production, GPU or installed-node update was performed.
