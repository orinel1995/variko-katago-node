# NODE-BOT-MODEL implementation ledger

Spec: [handoff](bot-model-support-handoff.md). Branch: `feature/humansl-bundle`.
Base: `b89d153b2845b475c77646d47126928823d19eea`. Execution: primary agent, sequential.
Preserve installation, credentials, revocation history and existing operator settings.
No deployment, publication, production access or changes in another repository.

## Sequence and acceptance matrix

| Step | Criteria | Deliverable / evidence gate | State |
| --- | --- | --- | --- |
| 1 | BM-04, conservativePass | Generated manifest/capabilities schemas, catalogue, pins, synthetic corpus; old schema consumer; explicit compatibility decision; separate contract commit | contract passed; runtime fencing and actual consumer still pending |
| 2 | BM-02/03/05 | Immutable loaded bundle, role/artifact/internal identity verification, reserved startup probe, effective policy, output validation; focused RED/GREEN tests | pending |
| 3 | BM-04/06 | Engine-generation session fence, restart requalification, shared permits, same-profile concurrent work, targeted cancellation/revoke/lease and late output tests | pending |
| 4 | BM-01 | Pinned explicit fetch/enable/disable using existing artifact/config/lease owners; check before atomic save; doctor/setup instructions; preservation regressions | pending |
| 5 | BM-07, conservativePass | Opt-in real bundle checker; actual CPU run with digests, profiles, pass, cancel/restart, memory/latency; GPU only if available | pending |
| 6 | All | Related tests, default suite, generators, smoke, lint/format, build/artifact review, self-review, local commits and consumer handoff | pending |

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
