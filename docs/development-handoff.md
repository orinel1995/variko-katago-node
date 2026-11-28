# Standalone node development handoff

Status: ready for local implementation. Prepared: 2026-11-28.
Device acceptance and application integration remain separate pending gates.

This document carries the implementation scope when the owner requests development. Its presence
alone is not permission to publish, push, deploy, or access another repository.

## Assignment and approved direction

Implement the standalone node according to [the design](design.md),
[implementation plan](implementation-plan.md), [decisions](decisions.md), and
[acceptance ledger](acceptance.md). The architecture, node-first order, repository identity,
and MIT license have already been selected. Start implementation rather than restarting the
architecture discussion or asking again whether to begin.

Work sequentially in the current repository. This launch uses the primary agent directly,
without parallel implementation agents. Make routine technical decisions, record them, and
continue. Ask the owner only for missing external access or a consequential product/security
change; continue independent work while such a question is pending.

## Initial state to verify

At handoff preparation the repository contained only documentation, MIT LICENSE, AGENTS.md,
and .gitignore. There were no implementation files or commits, and these starter files were
untracked. Verify the current state: do not delete, reset, ignore, or overwrite them as debris.
An unborn branch is not a reason to block local implementation or create another repository.
Do not make commits or perform remote writes in this launch; leave a reviewable local result.

The public repository owns the generic agent and protocol from the outset. Do not read or modify
an application checkout, copy private code/history, or require a production service. Account
permissions, latest-request selection, provider routing, durable application queues, and baseline
fallback policy belong to a later consumer integration, not to this public implementation.

## Confirmed environment and license

- Source license: MIT, selected by the owner and present in LICENSE.
- Python baseline: 3.12; package name: `variko_katago_node`.
- Engine conformance baseline: KataGo v1.16.5 JSON Analysis Engine. Consult the pinned upstream
  documentation linked by the design, not an unrelated newer `master` contract.
- Real target, reported by the owner: Windows 11, NVIDIA GeForce RTX 3060, 12 GB GDDR6.
- Docker is not installed on that target yet. The intended GPU container path is Docker Desktop
  with Linux containers and WSL 2. Driver, WSL and Docker readiness are not measured evidence.
- The development machine may be different. Inspect its capabilities before choosing checks;
  never infer access to the home GPU from this document.

Use an isolated environment inside the repository for development dependencies. Do not modify
system Python or install system drivers, WSL, or Docker as part of source development. Keep
machine-specific paths, credentials, engine binaries, and models outside tracked files.

## Execution scope and order

1. Complete NODE-T01: make the entire pinned engine catalogue explicit, define protocol schemas,
   fixtures and limits, implement validation, and resolve NODE-D09 before dependent tasks.
2. Continue NODE-T02 through NODE-T05: shared engine bridge, local resources, outbound agent,
   session/lease watchdog, reference coordinator, and CLI. Do not stop after a schema or scaffold.
3. Complete hardware-independent NODE-T07 work: installable package, synthetic CI configuration,
   pinned protocol artifacts, isolated fresh-install checks, and public-source/artifact review.
   This work can proceed after NODE-T05 without waiting for NODE-T06.
4. Prepare NODE-T06 deployment/configuration examples and an executable device acceptance runbook.
   Run actual CPU/GPU/container/SSH checks only when their prerequisites are present. Record each
   unavailable check precisely; keep progressing on checks that can run.
5. Leave NODE-18 pending. A reference coordinator cannot prove real application integration.

Do not use unavailable home hardware, a missing production endpoint, unresolved model distribution,
or Docker installation as a reason to stop protocol, process, transport, or packaging development.
They do prevent marking their corresponding acceptance criteria complete.

## Critical implementation boundaries

- CPU and GPU are engine backends of one agent. Operation permissions and local capability
  restrictions are configured independently of backend selection; do not hardcode website
  account rules or specific application variation types into the node.
- Preserve semantic input and required outputs. Only the compute budget may be reduced by local
  policy; report requested, accepted and observed work separately.
- Catalogue every documented baseline engine command and field. Do not declare broad adapter
  support after implementing only one balance query or label difficult analysis fields unsupported
  merely to skip them. Explain actual version/model/operator restrictions.
- One engine query can contain several analyzed turns. Track the required terminal response for
  every position, handle interleaved progress, and distinguish warnings, errors and noResults.
- A terminate-command ACK does not mean the target stopped. Do not release its permit early.
  A normal cancel or request timeout must not kill a healthy shared engine or its neighbour.
- Use one local resource owner and bounded admission, not a second long task queue. There is no
  hard promise of a particular GPU percentage, exact equal sharing, or resumable search trees.
- Heartbeats, request leases, connection generations and request attempts have separate roles.
  A replaced socket/reader/attempt must not regain authority or invalidate its replacement.
- Define symmetric cleanup for startup error, cancellation, pause, model/reader/process loss,
  connection loss, lease expiry, shutdown and restart. Keep process-tree cleanup portable.
- Credentials and executable/model/configuration paths are local operator input. Analysis
  messages cannot select arbitrary commands, host paths or SSH destinations.
- Keep default logs bounded and sanitized. Use synthetic positions and test credentials.

## Verification and CLI contract

Use focused failing tests before production code, then related tests and the complete default
suite before reporting. Fake-engine tests must exercise actual subprocess pipes and lifecycle,
not only mocked method calls. Loopback tests must exercise real transport connections.
Default tests require no installed KataGo, GPU, production credentials, or model downloads.

The required commands, after implementation and environment activation, are:

```bash
python -m pytest -q tests
python -m variko_katago_node check --smoke
git diff --check
```

`check --smoke` runs an explicitly synthetic loopback coordinator/agent/fake-engine scenario and
must work without KataGo or a model. It is not real-engine evidence. Real checks are explicit:

```bash
python -m variko_katago_node check --real-engine --config local/node.toml
```

The real-engine command requires the operator's local configuration and does not silently download
models or switch to a fake engine. The accepted output identifies engine/model, effective budget,
and termination reason. Add and execute appropriate package/lint/type/build checks, documenting
their exact commands once selected. Do not lower assertions or replace behaviour tests with mocks
to make the suite pass.

## Evidence and completion report

Maintain the task checkboxes and [acceptance ledger](acceptance.md) while implementing. Record
actual test commands/results, decisions, remaining device prerequisites and any partial criteria.
Do not mark real GPU, container image, SSH-host or application checks passed from synthetic tests.

Before reporting, adversarially review cancellation/final races, stale messages, local caps,
multi-position completion, shared-engine isolation, permit cleanup and the public boundary.
Fix findings within scope. No unknown failure is an accepted baseline exception.

Deliver a runnable and tested local result, not another plan. Report completed tasks, changed
surfaces, criterion-to-test evidence, failed or unrun checks with reasons, and exact next device
commands. Leave hardware-dependent work explicitly pending when the hardware is unavailable;
do not label the whole standalone track or consumer integration complete prematurely.
