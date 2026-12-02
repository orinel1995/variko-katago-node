# Decisions and target environment

Status: locally implemented; device/release decisions pending. Decision register ID: `NODE-D1`. Created: 2026-11-28.

## Host setup follow-up, 2026-11-28

- AppImage wrapper RSS is not total engine memory. One process-tree sampler now serves device
  checks and calibration and reports summed RSS, process count and snapshot completeness. Shared
  pages may be counted multiple times; this is neither unique RAM nor GPU VRAM. Failure scenarios
  keep resource limits intact; a fresh 19x19 lease probe reduces warmed-cache completion races,
  and the report explicitly distinguishes actual expiry from an unexercised expiry path.
- Calibration now warms each candidate once, then measures three deterministic 19x19 batches
  in that same engine/model instance. Rates use measured visits / measured elapsed time, with
  warm-up and total observed work reported separately. The three candidate settings, per-position
  budgets, concurrency, explicit apply and 120-second bound remain unchanged. Brief utilization
  peaks or subsecond single samples do not establish a GPU ceiling or a reliable batch-size win.
- The pinned Linux CUDA `katago` is a type-2 AppImage (ELF header bytes 8..10: `AI\x02`).
  `EngineConfig.command()` selects the documented `--appimage-extract-and-run` runtime mode
  only for that header. FUSE installation, extra container capabilities and a second backend
  implementation are unnecessary. Existing process-tree ownership covers wrapper/engine children.
  Startup diagnostics expose only fixed reason/action labels and numeric exit status; stderr
  remains private and bounded, and local model/config choices are unchanged.
- Artifact requests use an explicit node/version User-Agent, not Python's generic default.
  The official model endpoint returned 403/Cloudflare 1010 to the default and served the same
  pinned file with the node identity. No alternate model, mirror, TLS exception or digest change
  is used. Failures expose only reason/status/artifact tags; setup completion does not claim a
  checked base profile before the short real check succeeds.
- First-run image inspection uses the existing bounded process probe, which captures stderr
  outside PowerShell's error stream. A missing image must reach the explicit build choice:
  Windows PowerShell 5.1 with `ErrorActionPreference=Stop` otherwise aborts on native stderr even
  with `2>$null`. Regression runs use native fixture executables, no installed Docker/WSL/GPU.
- A successful host doctor now provides explicit readiness text and additive `next_steps` for
  build/setup in both shells, with the CPU/GPU image selection shared with the real launcher.
  Existing-tag updates use an explicit Docker build; no silent rebuild or container replacement.
  The operator stops active work and creates a new container after validation. Host `local/` data
  stays outside the image; KataGo/model updates remain separate from node code updates.
- The Windows bootstrap remains the single owner of host discovery and recommendations.
  `setup.sh` is a Git Bash argument/path adapter to that bootstrap, with no independent installer.
  Direct Git Bash invocation of a `.cmd` failed for repository paths containing spaces; the
  `.sh` adapter avoids that extra batch-launch boundary and has executable fixture coverage.
- Host doctor keeps schema version 1 and existing `recommendations`, with additive `remedies`
  and `rerun` shell-specific fields. `-Doctor` renders text; `-Json` explicitly selects JSON.
  Docker CLI presence, daemon availability and container mode are separate observations.
  Installation commands are suggestions only; no automatic system changes, UAC elevation,
  reboot or arbitrary NVIDIA driver selection. Missing WinGet has an official installer fallback.
- README owns the current managed first-launch sequence; the older manual path remains available.
  Real engine/GPU/container/SSH evidence and NODE-18 remain pending.

## Confirmed

| ID | Decision | Consequence |
| --- | --- | --- |
| NODE-D01 | Public repository: `orinel1995/variko-katago-node` | The owner created and cloned the repository; the node is developed independently |
| NODE-D02 | Node-first delivery with a public protocol and reference coordinator | Application code changes and a production coordinator are not prerequisites for standalone work |
| NODE-D03 | CPU and GPU share one implementation | CPU fallback later consumes the same pinned package with a restricted deployment policy |
| NODE-D04 | Local machine owner controls resources | Requests carry desired budgets; accepted and observed work remain explicit |
| NODE-D05 | Outbound connection, with optional home-initiated SSH | No static home IP or inbound router port is required |
| NODE-D06 | MIT source license, selected by the owner | The root LICENSE applies to project source and documentation |
| NODE-D07 | First home target: Windows 11, GeForce RTX 3060, 12 GB GDDR6; Docker not installed | Owner-reported inventory; real-device acceptance is still pending |
| NODE-D12 | Target container path: Docker Desktop, Linux containers, WSL 2 backend | Follow the linked Windows GPU preparation guide before GPU tests |

## Decisions still required

| ID | Decision | Needed before | Current state |
| --- | --- | --- | --- |
| NODE-D08 | Engine backend, model files, hashes and redistribution policy | Real-engine acceptance and image release | Baseline protocol target is v1.16.5; deployment artifacts not selected |
| NODE-D09 | Exact wire schema, limits, capability catalogue and compatibility window | NODE-T02 through NODE-T05 | Resolved below; protocol 1.0.0 and executable corpus |
| NODE-D10 | Local CPU/GPU profile values | Device acceptance | Choose from measured one/two-search behaviour, not a promised GPU percentage |
| NODE-D11 | Production coordinator endpoint and node enrollment | Real consumer integration | Separate integration task; standalone tests use loopback and isolated credentials |
| NODE-D13 | Measured driver, WSL/kernel and Docker versions, virtualization and GPU access | NODE-T06 real-device acceptance | Not measured on the home PC; Docker installation is outstanding |

Protocol and fake-engine tests do not depend on installing Docker on the target. The reported
hardware is not a successful GPU test: follow [Windows GPU preparation](windows-gpu.md) and record
real evidence. Credentials and private endpoint values remain local configuration and are never
added to this register.

## Implementation decisions (2026-11-28)

- Node 0.2.0 adds pairing 1.0.0 alongside unchanged compute 1.0.0. Schemas/corpus/public-package
  pins live under protocol/pairing/v1 and are generated by one owner. Site account identity stays
  exclusively on the site; request proof, independent binding tokens and technical metadata stay
  in an owner-protected atomic local vault. Browser approval and secret-bound result polling are
  separate. Real Variko endpoints/UI/receipts remain an integration gate.
- All bindings use a shared device ID and one DeviceRuntime/Resources owner with per-binding
  Agent/session maps. External IDs may collide. A lifetime lock prevents accidental duplicate
  engines for one installation; offline revocation is durable, guards admission and targets only
  that binding. Shared SSH tunnels are pinned and reference counted; key generation is local.
- Pinned baseline installation is now implemented, with hashes in onboarding/catalogue.json.
  Real runtime/model compatibility and Docker image digest remain NODE-D08/D13 device gates.
  Normal setup makes one short real check; comparative calibration is explicit and optional.
  General model pool/engine-update management remains a separate pending feature.
- Engine watchdog allows 50–250 ms scheduling/terminal serialization overhead beyond engine
  maxTime. The engine compute budget is unchanged; requested/accepted/observed work stays separate.

- NODE-D09: protocol 1.0.0, exact-version negotiation, 1 MiB UTF-8 JSON frames, strict unknown-field
  rejection with a nonsemantic extensions object; opaque 1–128 printable identities, max 4096
  moves/64 turns/19x19 board. Single generator owns schema, complete pinned baseline catalogue,
  fixtures and their public/package SHA-256 copies. Consumers pin `protocol/v1/pins.json`.
- Budgets are per position; the attempt watchdog bounds total wall time to accepted maxTime times
  turn count. One permit charges each analyzed position against a shared node ceiling. A failed,
  stopped or cancelled caller cannot free it while physical engine work remains. Permits bind once.
- Wire operations are analysis only. Version/models are startup introspection; cache and global
  termination are local maintenance, never per-request wire actions. Search overrides require
  operator opt-in from documented search keys; unknown/resource settings fail closed. All engine
  output fields pass through. Semantic warnings fail rather than accept substituted rules/model.
- Cancellation gets a bounded stop grace (default 2s). A healthy engine is never restarted for a
  normal cancel/timeout; a process ignoring targeted stop is failed explicitly with its neighbours.
  POSIX process groups / Windows kill-on-close Jobs own descendants across parent/reader loss.
- Disconnect revokes authority immediately and targets old work. New random session, attempt
  tombstones (bounded to 4096 per connection), monotonic lease and increasing renewal sequence
  fence stale messages. Heartbeats do not renew leases. No search tree is resumed.
- NODE-T08 uses `config.py` and `resources.Policy`, with explicit uncalibrated background/normal/full
  profiles. Existing reconfiguration defaults to keep. Atomic saved TOML/JSON and rollback `.bak`
  are separate from drafts. Credentials are separate private files (Windows DACL/POSIX 0600).
  Windows bootstrap protects its local directory before container enrollment. Doctor only probes
  allowlisted facts and never benchmarks/connects/downloads. CUDA/CPU runtime recipes are unmeasured.
- Engine/models remain operator-supplied; downloads are explicit HTTPS + required SHA-256 with
  atomic verified promotion, max 2 GB. The generic image has no engine, weights or CUDA libraries.
  Model redistribution, exact runtime image digest and real driver compatibility stay NODE-D08/D13.
- No commits/worktrees/delegation/publication are performed, following launch instructions. Source
  archive fresh install substitutes for an impossible uncommitted fresh clone on an unborn branch;
  literal clone/release identity checks remain for the first authorized commit/release.

## Native local development follow-up (2026-11-29)

- Native CPU development reuses the existing pinned Windows Eigen installer, process bridge,
  resources and binding supervisor. `local/dev/node.toml` is a separate installation from the
  home CUDA PC. No Docker/NVIDIA prerequisite is introduced for this route.
- Explicit `setup --dev-local` persists `connection.dev_local=true` in the settings owner. It
  restricts all site origins and compute endpoints to numeric loopback, forbids SSH/remote
  provisioning, and permits HTTP/WS only for a cooperating local API/reference. Default policy
  stays HTTPS/WSS; an HTTPS registration never grants plain WS, even in dev mode. No DNS aliases,
  host.docker.internal, LAN addresses, redirects or TLS verification bypass are accepted.
- Actual pinned b18 CPU first analysis at 30 visits/3s timed out (5 observed visits in 3.58s).
  A one-visit liveness probe completed in 0.75s. CPU first-run quick check therefore requests one
  visit; GPU remains at 30. No analysis semantics, resource ceilings or watchdog timing changes.
- `check --real-engine --scenario pairing` owns the usual device lease and one engine/resource
  manager, with a temporary reference site/vault. It explicitly labels browser approval simulated,
  tests ownership/turn evaluations/progress/PV, stops its engine and deletes its temporary secrets.
  It neither changes saved bindings nor proves real site login/provisioning.
- Optional `tools/dev_https.py` terminates explicitly configured TLS on loopback and forwards to
  a loopback HTTP/WS backend, overwriting forwarding metadata. Ordinary HTTP closes after one
  request so subsequent requests cannot skip header rewriting; WebSocket Upgrade streams remain.
  Backend trust is its operator's responsibility. Prepared private dev certificate/key stay ignored;
  no trust store import or system installation was performed. Python HTTPS/WSS trust through
  SSL_CERT_FILE is exercised with real TLS tests, without disabling verification.
- Site reports `https_required` over HTTP and through the verified dev TLS ingress. API absence
  cannot be inferred: the owner confirms implementation exists. Recognition of trusted TLS
  termination, browser approval, local WSS provisioning and site-issued work remain NODE-18.

- Local site follow-up: Windows private ACL protection must be safely repeatable without admin.
  A second `Set-Acl` on an already protected directory requested `SeSecurityPrivilege`; .NET
  File/Directory.SetAccessControl persists only the modified owner/DACL instead. A real regression
  checks repeated directory/file protection, owner-only explicit rules and child inheritance.
  Actual dev-site HTTPS/browser registration and WSS negotiation now pass; a cached failed
  verification with no reissued job remains distinct from successful analysis acceptance.

- Closed local authority is preserved as a tombstone. A new browser-confirmed request may reuse
  a remote binding_id with two fresh credentials; it gets a new local ID/number. The reused-ID
  grant is checked through its new binding token before atomic local replacement. Prior records
  are closed even when their cached status was still active after site revocation. Replay stays
  attached to its original grant. Installation identity, unrelated bindings and the engine/resource
  owner are preserved; no account identity or wire field is added.
- Verification failure is a check outcome, not revoked access. A running owner continues bounded
  status polling so a fresh completed attempt and matching current-session receipt can recover.
  Permanent authorization refusal still stops work/reconnect; failed status is reported truthfully.
- Transport upgrade EOF/InvalidHandshake is a reconnectable interruption. It keeps the healthy
  shared engine and uses existing bounded backoff; HTTP 401/403 remain terminal authorization errors.
- Actual dev-site CPU acceptance now includes a one-visit/five-second completed probe and a site
  verified receipt. Historical success does not replace proof for a new WSS session after restart.

- For the current non-NVIDIA development PC, a local visit-limited profile of 10 visits / 30s
  was selected after observed streaming timeouts under the conservative 100 / 5 profile. The site
  still requests 500 / 30, admission reports 10 / 30 and observed work remains separate. No global
  defaults, search semantics or watchdog grace were changed. The site's end-to-end deadline and partial-result UI
  must be distinguished from the node's execution timeout; more network waiting cannot revive
  an already terminated attempt.

- New local policies and all manual profiles use a 300-second per-position time ceiling so
  consumers can offer 10–300 seconds without the old incidental 1/3/5/10-second profile cuts.
  Profiles still differ by visits/concurrency; explicit saved owner limits remain authoritative
  and are not silently migrated. Short setup/verification/calibration budgets remain valid.
  Accepted budgets expose local reductions. Time is a maximum: earlier visit-limited completion
  is allowed. Engine budget forwarding, bounded watchdog overhead, leases and protocol 1.0.0
  are unchanged; long work requires coordinator renewal and appropriate end-to-end waiting.

- Pairing HTTP refusal diagnostics retain only numeric status and closed technical reason codes.
  A bounded, valid JSON 403 response with `pairing_unavailable` maps to the existing API-pending
  stage rather than permanent authorization denial; 401 and unknown 403 remain denied. Explicit
  `https_required` points to HTTPS/proxy recognition. Arbitrary text, malformed/duplicate/oversized
  bodies and unrelated fields are ignored, response streams are closed, and credentials/account
  data are not echoed. The client preserves resume state and gives site-directed remedies.
  Browser authentication remains subsequent to anonymous create; wire schemas/pins are unchanged.

- Re-authorization follow-up (2026-11-30): the initial closed-record collision guard could reject
  a valid fresh grant while local status lagged behind site revocation. Replacement now closes
  that gap atomically, rejects credential reuse across all prior generations/roles and checks the
  preflight's matching local record IDs under the store lock. This prevents a delayed proof from
  overwriting a concurrently stored grant. Same-request authority fields are immutable.
  Old notification snapshots and stale local revoke/cancel/resume operations cannot act on a
  successor; known-grant cancellation uses its binding token. Terminal request state survives late
  result/ack responses, and closed binding status wins over cached verification. No storage reset,
  installation ID change, shared-engine restart or pairing/compute version change is required.

- SSH compute route follow-up (2026-11-30): a forwarded TCP socket is not a negotiated agent
  session. The node appends the fixed `/agent/v1` route to the SSH loopback WebSocket URL, retaining
  strict ed25519 host pins and reference-counted loopback forwarding. Pairing/compute schemas and
  versions stay 1.0.0. Explicit `bindings verify` may retry a denied current grant only after HTTPS
  binding-token proof plus an atomic unchanged-record check; local revoke, supersession and
  terminal requests remain final for that grant. Background permanent-denial retries remain off.
  The runtime removes a denied connection before publishing its durable denied state, so an
  explicit retry cannot inherit the old failed connection task. Site probe scheduling stays
  coordinator-owned; a previous failed receipt cannot establish new successful execution.

- Connection diagnostics (2026-12-01): a bounded, allowlisted local projection belongs to the
  existing engine, SSH tunnel, Agent and binding supervisor owners. It records current transport,
  admission and historical site verification independently. The operator reads it through list,
  doctor or `connection-status`; stopped runs keep the last confirmed phase only as history.
  OpenSSH stderr is continuously parsed for fixed technical phrases without storing raw text.
  Existing SSH identities are checked for permissions, usability and public/private match; there
  is no automatic rotation. Windows uses the native OpenSSH client when available because Git
  Bash OpenSSH rejects its `-F NUL` invocation. A stamped installed package digest and packaged
  compute/pairing contract digests are compared with the mounted checkout before bootstrap runs.
  The local correlation ID is per attempt, and session fingerprint is SHA256 of its full UTF-8
  string. Public wire contracts and versions remain unchanged.


## HumanSL bundle follow-up (2026-12-02)

- BM-D01: keep compute/pairing wire 1.0.0. Existing HumanSL fields and additive hello metadata
  need no new operation. ConservativePass is an optional strict boolean: older validators must
  refresh their generated corpus before sending it; capability negotiation remains mandatory.
- BM-D02: `model` is still the primary RL slot. `bundle_id` hashes sorted compact UTF-8 role-to-
  artifact-SHA JSON. A fresh process always requires a fresh session even for the same bundle.
  A changed HumanSL artifact with unchanged RL cannot inherit old session assignments. An exact
  per-request bundle selector is NOT provided by 1.0.0; consumers needing it require migration.
- BM-D03: only the pinned b18c384nbt-humanv0 artifact receives rank_20k..rank_9d support. Header,
  role and path correspondence in query_models plus verified hash and bounded output probe are
  necessary. A manual policy bool or usesHumanSLProfile flag cannot qualify another artifact.
- BM-D04: startup reserves the same resource owner's slot; no second scheduler or per-rank
  process. Operator human permission and override permission intersect actual qualification.
  Enabled-but-broken HumanSL fails closed; explicit local disable checks RL-only before save.
- BM-D05: final output validation belongs in the shared engine owner, so reference probes and
  remote assignments enforce the same humanPolicy numeric/shape/illegal/pass rules. No output
  masking, probability renormalization or game-level decisions. Existing warning handling remains
  fail-closed. Known nested outputs and explicit blending overrides retain their semantics.
- BM-D06: source/wheel/image never bundle weights. HumanSL pin is the actual upstream HTTPS
  asset SHA-256; old release API has no independent digest. Upstream project MIT and asset source
  were inspected, but no separate weight-specific redistribution grant is asserted. Redistribution
  review is a future release gate, not evidence supplied by a successful local download.
- BM-D07: actual conservativePass verification must retain history in the probe query; default
  ignorePreRootHistory can remove the preceding pass and hide its effect. Both options remain
  operator-permitted request fields and do not alter global ordinary analysis defaults.
