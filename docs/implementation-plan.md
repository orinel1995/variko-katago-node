# Standalone node implementation plan

Status: local implementation verified; device acceptance pending. Plan ID: `NODE-P1`. Created: 2026-11-28.

**Goal:** implement and validate the generic node independently, then connect it to an application.
**Architecture:** protocol-first agent, a single engine bridge, local execution policy, and a
synthetic reference coordinator. CPU and GPU are deployment profiles of the same code.
**Tech stack:** Python 3.12, KataGo JSON analysis, an outbound WebSocket connection, OpenSSH,
pytest, and Linux containers on Windows 11 through Docker Desktop's WSL 2 backend.
**Spec:** [NODE-A1](design.md). **Evidence:** [acceptance ledger](acceptance.md).
**Execution handoff:** [local development scope](development-handoff.md).

## Constraints and ordering

- The standalone track does not depend on application code changes or a production coordinator.
- Close environment and distribution decisions in [the register](decisions.md) before dependent work.
- Core protocol/process tests can proceed without GPU hardware or Docker installation.
- Source licensing is MIT. Confirm third-party redistribution and artifact contents before releases.
- Default tests perform no engine/model downloads and require no production credentials.
- Each task follows focused failing test, minimum implementation, focused pass, related checks,
  and evidence. Do not declare later integration work complete from reference-coordinator tests.
- Hardware-independent NODE-T07 packaging/CI work can follow NODE-T05 before target-device NODE-T06.
  Record unavailable image/device checks separately instead of blocking the remaining source work.

## Planned layout

| Surface | Responsibility |
| --- | --- |
| `protocol/` | Versioned schemas, engine catalogue, synthetic conformance fixtures |
| `src/variko_katago_node/protocol/` | Message decoding, validation, identities, and typed errors |
| `src/variko_katago_node/engine/` | Subprocess, readers, query correlation, cancellation, lifecycle |
| `src/variko_katago_node/resources/` | Local profiles, admission, and compute budget decisions |
| `src/variko_katago_node/agent/` | Connection/session owner, request leases, watchdog, supervision |
| `src/variko_katago_node/reference/` | Loopback-only synthetic coordinator and fault scenarios |
| `src/variko_katago_node/cli.py` | Composition and explicit operator commands |
| `tests/` | Focused package, process, protocol, and loopback integration tests |
| `deploy/` | CPU/GPU container and host-supervisor examples after environment selection |

## Vertical tasks

### NODE-T01: executable public contract

- [x] Inventory all documented baseline engine commands/fields and classify their exposure.
- [x] Define versioned schemas and fixtures for registration, work, budgets, events, cancel, and leases.
- [x] Add `tests/test_protocol.py`: accepted/rejected messages, version mismatch, missing fields,
  size limits, opaque identities, extension fields, and semantic/resource override separation.
- [x] Implement decoding/validation and publish the same fixtures for coordinator consumers.
- [x] Verify `python -m pytest -q tests/test_protocol.py` and update NODE-01/02 evidence.

Produces the contract used by every following task. No process arguments or filesystem paths
are accepted from an analysis request.

### NODE-T02: one shared engine with targeted cancellation

- [x] Add `tests/test_engine.py` with a fake executable: concurrent interleaved requests,
  partial/final responses, warnings/errors, noResults, duplicate final, reader loss, and shutdown.
- [x] Test that cancellation receipt does not release a permit until terminal output and that
  one cancelled/timed-out request does not restart a healthy engine or interrupt its neighbour.
- [x] Implement the focused process/reader/query owners with one cleanup path for every exit.
- [x] Verify `python -m pytest -q tests/test_engine.py`; fill NODE-03/04/05 evidence.

Consumes T01 messages and emits attempt-scoped results. Whole-process failure fails affected
requests explicitly; it never silently retries them under a new model or attempt.

### NODE-T03: local profiles and execution admission

- [x] Add `tests/test_resources.py`: total node concurrency, reduced budgets, semantic preservation,
  unsupported capability, busy admission, pause, and multiple engines under one resource ceiling.
- [x] Implement local configuration and pure admission decisions; record requested/accepted/observed.
- [x] Connect accepted permits to engine terminal cleanup; no independently growing local backlog.
- [x] Verify `python -m pytest -q tests/test_resources.py tests/test_engine.py`; fill NODE-06/07.

No coordinator-provided resource field can raise a configured local maximum. No fixed percentage
GPU allocation is promised by a profile name.

### NODE-T04: outbound agent, session fencing, and watchdog

- [x] Add `tests/test_agent.py`: authentication failure, readiness, assigned/rejected work,
  heartbeat vs lease, stale generations, repeated events, network loss, and bounded reconnect.
- [x] Use fake time for lease expiry, cancellation during reconnect, and old-reader failure after
  a replacement session starts. Verify no orphaned request remains authoritative.
- [x] Implement transport, current-session ownership, execution watchdog, and graceful shutdown.
- [x] Verify `python -m pytest -q tests/test_agent.py`; fill NODE-08/09/10 evidence.

Consumes T01 protocol, T02 engine, and T03 admission. Account ordering and provider selection
remain outside this component.

### NODE-T05: reference coordinator and reproducible CLI

- [x] Add `tests/test_reference.py`: real loopback exchanges with two synthetic callers,
  a reduced budget, cancellation, lease expiry, forced disconnect, and reconnect.
- [x] Implement a reference coordinator that binds to loopback by default and only drives protocol
  scenarios. Its credentials are explicitly synthetic and unrelated to production.
- [x] Provide `python -m variko_katago_node check --smoke` as a synthetic loopback run that needs
  no KataGo/model; add explicit `check --real-engine --config local/node.toml` without fake fallback.
- [x] Verify `python -m pytest -q tests/test_reference.py`; fill NODE-11/12 evidence.

The reference implementation is a test tool, not an application manager or account service.

### NODE-T06: target-PC CPU/GPU and SSH acceptance

- [ ] Verify the reported Windows 11 / RTX 3060 / 12 GB target, driver, WSL 2, Docker GPU access,
  engine backend, and model identities using [the preparation guide](windows-gpu.md).
- [x] Add deployment examples for the chosen runtime and host-owned outbound SSH supervisor.
- [ ] Run a real CPU and real GPU analysis against the reference coordinator; compare one and two
  searches, first-result latency, throughput, memory, and normal desktop responsiveness.
- [ ] Verify targeted cancel, profile reduction/pause, engine restart, tunnel loss, reconnection,
  and host restart. Use an isolated SSH test endpoint until production integration is available.
- [ ] Record sanitized device evidence for NODE-13/14/15, including commands and artifact hashes.

Depends on T05 and target environment decisions. Mock CI cannot close these criteria.

### NODE-T07: public packaging and consumer handoff

- [x] Verify the MIT source license and add confirmed dependency/model attribution requirements.
- [ ] Build a clean package/image without an application checkout; keep credentials and model
  files out of artifacts unless their explicit distribution policy permits inclusion.
  Local source archive/wheel build, inspection and fresh isolated install pass; container image
  build/runtime remains pending without Docker.
- [x] Add CPU-only synthetic CI, schema drift checks, protocol version fixtures, and release pins.
- [ ] Verify fresh-clone installation and all default tests; review source, metadata, history,
  configuration, fixtures, logs, and built artifacts before publication.
  Fresh extracted-source install/default tests and local source/artifact review pass. A literal
  clone/release identity requires the first authorized commit; remote CI/publication are unrun.
- [x] Record NODE-16/17 and the integration handoff; keep NODE-18 pending until real consumer tests.

### NODE-T08: host bootstrap, console setup and read-only doctor

- [x] Read and integrate `setup-wizard-requirements.md`; share config/resources/check owners.
- [x] Implement host `setup.cmd` / PowerShell prerequisite probes before Docker/Python exists.
- [x] Test CMD/PowerShell launch from spaced/Cyrillic paths using prerequisite fixtures.
- [x] Implement truthful host/container discovery, explicit profiles and bounded calibration.
- [x] Implement offline/enrolled setup, hidden credentials, atomic config save and rollback.
- [x] Implement explicit HTTPS/hash-verified model fetch with failed/interrupted cleanup.
- [x] Add noninteractive setup, headless safety and sanitized read-only `doctor --json`.
- [x] Test preserving manual configuration, failed checks, cancelled calibration and cleanup.
- [x] Publish operator start/stop/pause/reconfigure and executable device acceptance instructions.
- [ ] Run fresh-operator onboarding and real CUDA/container checks on the target (SETUP-12).

## Review focus

HumanSL follow-up BM-01–BM-07 is tracked in the separate
[implementation ledger](bot-model-implementation.md), retaining the original
[handoff](bot-model-support-handoff.md). It adds a qualified dual-model bundle to the existing
owners, an opt-in request boolean conservativePass, and explicit hardware/consumer gates.

Review cancellation/final races, stale lease messages, profile changes while running, callbacks
from replaced processes, and accidental private configuration in public artifacts. These cases
belong to T02/T03/T04/T07 tests rather than a final informal checklist alone.

## Acceptance and handoff

The standalone track closes after NODE-01 through NODE-17 have actual evidence and unresolved
implementation defects are fixed. NODE-18 is a separate integration gate: account authorization,
request supersession, provider routing, CPU fallback, and application lifecycle. It cannot be
closed by the reference coordinator. The application consumes the public protocol and a pinned
agent artifact; no second editable node implementation is introduced.
