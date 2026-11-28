# Implementation working state

Handoff update: the owner subsequently authorized a local commit for transfer to an integration
repository. That request supersedes the original no-commit restriction below. Push, publication
and production operations remain unauthorized. Include both the implemented node and the pending
managed-runtime contract; do not represent MANAGED-01–10 or NODE-18 as complete.

Current activity: functional discussion of managed engine/model installation, after the earlier
local implementation. User chose automatic pinned base engine/model retained as fallback; console
engine update; model add by ID/URL; list and separate selection. No runtime code/tests changed in
this discussion. New contract: `docs/managed-runtime-requirements.md`, MANAGED-01–10 pending.
Verified official metadata for candidate b18 model and engine release assets; no binaries/models
downloaded or executed, no new device claims. Runtime source must not be described as implementing
this follow-up until its tests/implementation are actually complete.

Plan: `docs/implementation-plan.md`; spec: `docs/design.md`. Started 2026-11-28.

## Scope and constraints

Sequential primary-agent implementation, in this repository; no commits, push, publication,
production access, private application code, system installations or subagents. Preserve starter
documents. Complete T01–T05 and equipment-independent T07; prepare T06; NODE-18 remains separate.
Python 3.12 local `.venv`; no KataGo, Docker or GPU claimed available.

## Execution decisions

- Use the existing approved plan and current unborn checkout, as explicitly requested; no extra
  discovery, worktree, commits or delegated review. Perform and record a separate self-review.
- T01 feeds T02/T03: validated immutable query plus separate budgets; T02 owns physical completion,
  T03 owns permits. T04 composes these and fences each connection/attempt. T05 exercises actual
  sockets and pipes. T07 packages the same protocol files. No interface conflicts found.
- Keep the ledger here and evidence in `acceptance.md`; do not use commit-dependent skill scripts
  on an unborn repository. Default tests have no hardware/network-download prerequisites.

## Progress

- Initial status: only untracked starter documents, LICENSE and .gitignore; preserved.
- Read AGENTS, handoff, design, plan, decisions, ledger and Windows guide.
- Read external access inventory as instructed; no external connections used.
- T01: 17 protocol tests RED (missing module) → GREEN. Generated schema/catalogue/pins; exact
  protocol 1.0.0, baseline 1.16.5, 1 MiB frames, strict metadata extensions and bounded turns.
- T02: 11 real subprocess tests RED → GREEN. Multi-turn completion, target cancellation vs ACK,
  warnings/errors/noResults/duplicates, timeout, failure and shutdown. Windows venv launcher keeps
  inherited stdout handles; stdlib fake fixture uses base interpreter to test actual EOF.
- T03: 8 tests RED → GREEN, combined 36 passing. One resource owner, position-weighted slots,
  immutable accepted budgets, pause and terminal permit release, multiple engines under same cap.
- T04: 5 tests RED → GREEN, combined 41 passing. Session/attempt/renewal fencing, fake-clock lease,
  stale reader, cancel races and capped backoff. Permit release precedes asynchronous terminal
  transport delivery; tests wait for delivery explicitly.
- T05: 6 tests RED → GREEN. Real loopback auth, two callers, reduced cap, cancel/lease/reconnect;
  synthetic smoke and explicit real checker; one configuration validator for run and future setup.
- Added user requirement NODE-T08: host bootstrap without host Python/Docker prerequisite,
  shared discovery/setup/doctor, atomic save, credentials, artifact integrity and headless safety.
- T08 implemented: host bootstrap, host/container discovery, console/noninteractive setup, protected
  credential files, atomic TOML/JSON/backup writer, explicit verified downloads, read-only doctor,
  bounded calibration via shared checker and local pause/resume/stop mailbox. Launcher tested from
  CMD and PowerShell with spaced/Cyrillic paths. Target runtime/GPU bootstrap remains pending.
- T06 prepared: CPU/GPU cfg, Dockerfile/compose and SSH supervisor recipes, complete operator and
  executable device runbooks. Both local device-fault and external enrollment harnesses pass with
  synthetic engines; no real CPU/GPU/Docker/SSH test was run.
- T07 local implementation: package/corpus/pins/lockfile, Windows+Linux synthetic CI recipe,
  source/wheel artifact inspection. Remote CI, container image, committed clone and publication
  remain pending. Fresh extracted-source install verification is the current last step.
- Final review performed by primary agent, per explicit no-subagent constraint. Fixed via RED→GREEN:
  submit-cancellation permit leak, permit reuse, orphan descendants across parent exit (Windows Jobs/
  POSIX groups), malformed/nonfinite engine output and cancellation after final before delivery.
  Test observation TOCTOU corrected to accept NoSuchProcess as stopped. No deferred implementation
  findings. Real target/release decisions are listed in decisions/acceptance, not treated as passes.
- Latest full suite: 85 passed (2026-11-28, Windows/Python 3.12); ruff check/format and generated
  protocol drift checks pass. Smoke reports synthetic, accepted/observed30/requested100,
  cancel=cancelled/neighbour=completed. Host/Python doctor truthfully report missing prerequisites.
- Source archive fresh install succeeded from local wheelhouse with --no-index in a new venv;
  full extracted-source suite passed 85 tests, installed CLI smoke passed with `python -I` and
  pip check passed. Additional finite-JSON-exponent regression was RED→GREEN; rebuild/final
  verification incorporates it. Public/untracked source scan: 110 text files, no trailing whitespace;
  no private key/token/production endpoint patterns found. Git has zero commits, index unchanged.
- Complete: final rebuilt source snapshot passed 85 tests in the isolated fresh environment;
  final wheel installed and passed isolated smoke/pip check; lint/format/schema/whitespace checks
  pass. Artifact SHA-256 and exact scope are in acceptance.md and ignored artifacts/local-verification.json.
  Only device/image/release and later NODE-18 gates remain. No commits/push/production/system changes.
  No local implementation or verification step remains outstanding.
