# Current task: connection diagnostics (2026-12-01)

Base: da5bec6; initial working tree clean. Scope: NODE-CONNECT-01?08 in
`connection-diagnostics-task.md`, sequential primary agent, no push/deploy/private source.
Preserve installation/vault/revocation history, per-binding authority and shared resources.

Implementation order (focused RED ? GREEN per owner):
1. Bounded allowlisted diagnostic projection, persistence/read-only status; Agent/session evidence
   and supervisor engine/transport/verification separation (01/03/04/07).
2. SSH stderr classification/continuous draining and existing-key validation without rotation (02/07).
3. Shared binding lifecycle, CLI list/doctor/run projection and explicit recovery (01/04/05).
4. Installed artifact stamp, drift detection and explicit state-preserving bootstrap rebuild (06).
5. Opt-in isolated real OpenSSH + sshd + actual Tunnels/Agent integration and negatives (08).
6. Full local checks, package/image audit, evidence/runbooks, verified local commits.

Architecture: extend existing owners with one allowlisted projection, separate from credential
vault and wire protocols. History never overwrites current transport/readiness. Each connection
attempt has a fresh local ID; session correlation is lowercase SHA256(UTF-8 session). No extra
compute probe, fallback transport, key rotation or weakened authentication.

Environment: Docker client exists but daemon initially stopped; starting existing Docker Desktop
for local isolated tests. OpenSSH client and WSL exist. No system software installation. Real
home device powered off; its acceptance remains pending regardless of local SSH/container proof.

Evidence: pending focused tests/implementation. No runtime or vault changes yet.

---

# Implementation working state

## Final verification: onboarding + pairing (owner authorized code and final commit)

Runtime and contract implementation complete. Latest worktree and extracted-source suites each
passed 126 tests; final wheel isolated smoke/pip/pairing pins, Ruff and both drift checks pass.
Source/wheel review passes; model pool remains absent. Final local commit and exact-clone check
are the remaining handoff steps. No real device/site/image/SSH success is claimed.

Current base SHA 5831369; the four pre-existing documentation edits are preserved. No subagents,
private site code, production connection, push or system installation. Acceptance matrix was
created before code at `docs/pairing-acceptance.md`.

Implemented surfaces so far: independent pairing 1.0.0 schema/corpus/generator, HTTPS client with
idempotent secret-bound requests, private locked atomic vault, shared DeviceRuntime/BindingService,
per-binding Agent fencing/revoke, SSH key generation/pinned shared tunnel owner, TLS reference
server, bindings CLI/setup/doctor, managed initial pinned baseline (not model pool), quick check,
explicit comparative calibration and Windows host command/browser bridge. Compute version stays
1.0.0; node version 0.2.0. Synthetic TLS fixtures under tests/tls deliberately contain a public
test-only private key (never used/packaged as a runtime credential).

Focused tests RED/GREEN: contract5, store/client6 (+1 sharing regression), shared runtime1 (including
equal external session/request/attempt IDs), TLS reference4, tunnel2, CLI2, baseline6, calibration2.
Original85 tests retained. First full run: 112 passed/1 supervisor failure; isolated reference
suite and eight repeated TLS-success runs passed. Added chained cause and bounded atomic-replace
retry with a reproducing PermissionError test (RED/GREEN). Full fresh verification still required.

Historical in-progress checklist (completed below): close lifecycle/adversarial findings (restart tunnel, notifications/backoff, expiry/cancel,
owner lock on every real execution entry, statuses); finish CLI/reference tools and host help;
update public pairing contract instructions and all acceptance/handoff docs; package/drift/build/
fresh install/public review; run whole suite; final local commit, report SHA. Real Variko, CPU/GPU,
Docker/SSH target checks remain pending. General model pool/update remains separate and absent.

The older discussion/initial-run history below is historical and does not override this assignment.

Latest discussion decision: first setup uses a short mandatory real-engine check, then the base
profile must work without full tuning. Always print how to launch full tuning later for the actual
distribution (planned native `calibrate`, Windows `setup.cmd -Calibrate`, management menu).
No runtime implementation/tests/commit requested in this discussion. Browser device registration
is a future plan only: HTTPS request/browser approval/secret-bound polling, independent opaque
bindings sharing one engine/resource ceiling, isolated revoke and shared verified SSH ownership.
Do not begin pairing implementation from the earlier imperative message: the owner explicitly
clarified that it was planning material while initial onboarding is still being discussed.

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
Progress 2026-12-01:
- Projection RED3/GREEN3, Agent RED6/GREEN13 with existing tests. SSH identity/classifier
  RED9/GREEN14 incl prior tunnel tests. Service current-vs-history RED2/GREEN2 (test synthetic
  fixture timing/auth corrected). CLI RED2/GREEN2; stamp collection RED/GREEN2;
  bootstrap stale-image RED2/GREEN4; additional stopped-run RED/GREEN6 related tests.
- 29 focused connection tests passed. Opt-in isolated real sshd/OpenSSH1 pass, including
  actual host pin, current key, /agent/v1 hello/welcome, completed fake-engine result,
  forbidden forward, dropped transport and refcount cleanup. Container offline CPU image1 pass:
  installed wheel+compute/pairing contract digests match checkout; altered checkout mismatch;
  synthetic vault/config bytes unchanged. Linux wheels prepared under ignored artifacts.
- Docker default CDN could not fetch wheels inside build; named offline wheelhouse target used
  for local CPU image and sshd test image. Home GPU image not run.
- Found Windows Git ssh incompatible with -F NUL; Tunnels now prefers native Windows OpenSSH,
  retaining strict host key and loopback. Existing private/public keys validated, no rotation.
- One local projection for list/doctor/run/connection-status; persisted ring capped64 events,
  emitted <=64/min, heartbeat-free, redacted; stale run loses current transport ready but retains
  last confirmed history. Runtime stamp digests installed package and packaged contract roots.
- CLI/host: ./setup.sh -ConnectionStatus read-only; ./setup.sh -Rebuild -ConnectionStatus
  explicit image replacement preserving local bind mount. Missing image requires explicit rebuild.
- Full default pytest currently running session79816 (started before latest stale-run test);
  final source rerun required. Acceptance matrix updated all8 with local vs home boundary.
- Remaining: ensure full suite on final source; static generators/lint/build/package audit;
  source/privacy review, actual local commit SHA, no push. Home acceptance pending.

Final source refinement: direct coordinator mode now has a standalone transport projection
without inventing a binding; engine loss/restart and terminal stop are reported. Runtime status
compares the active supervisor's package digest to the installed image, exposing an old running
container after a rebuild. Untrusted non-string diagnostic codes are reduced to a fixed unknown
code. Each refinement had a focused failing then passing regression. The final default suite
is running after source freeze; opt-in real isolated SSH and actual offline CPU image both passed
again on the final source. Target home GPU/production acceptance remains pending.

Final verification on completed runtime source: default pytest **296 passed, 2 skipped in
892.68s**. Opt-in isolated OpenSSH/sshd and actual offline CPU distribution image each passed
separately. Two additional fixed-code SSH stderr cases were added after default collection and
passed in a focused 12-case run; no runtime source changed after collection. Ruff, both protocol
drift checks, synthetic smoke, public-boundary scan and Markdown links/fences passed. Final
source/wheel build/audit and isolated wheel smoke precede the authorized local commit. The live
development node and its actual vault/configuration were not changed. Home GPU/SSH/production
acceptance remains pending.

Release handoff evidence: final source/wheel build, four-artifact audit, isolated installed-wheel
diagnostic smoke and source archive SSH fixture check passed. Seven changed Markdown files had
balanced fences and 61 valid local links/anchors. Public additions were scanned for known
personal/production identifiers, operator absolute paths and private-key blocks; none found.
The home device was off throughout this task; no real target-GPU, production-site or remote
operator result is claimed. Final local commit follows this evidence without push/deploy.
