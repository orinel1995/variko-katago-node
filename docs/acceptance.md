# Node acceptance and evidence

## Startup speed estimate

Status: verified locally. `run` uses the warm engine and the existing startup permit to estimate
the rate of one-visit evaluations on distinct synthetic 19×19 positions. Discard the first
position as warm-up. Measure the next two or three after model qualification and before hello.
The probe has a six-second sample deadline and uses the existing cancellation drain.
An explicit configured speed takes priority. A healthy engine remains available when the
sample is incomplete. Startup failure keeps the ordinary engine recovery path.

| Criterion | Owner | Verification |
| --- | --- | --- |
| A1 | Engine owns a bounded estimate for its current process | PASS. Synthetic pipes, distinct one-visit positions, timed cancellation, permit release and replacement startup |
| A2 | Connect with the existing numeric field | PASS. Synthetic WebSocket hello and a real local CPU + HumanSL run. The dev coordinator returned 0.8688 positions/s through the lobby directory for both active bindings. |
| A3 | Preserve manual and diagnostic behavior | PASS. Configured declaration takes priority. Calibration and ordinary diagnostics keep their existing behavior. |

Focused engine, speed and calibration tests passed 37 cases. The default suite passed 392 with
two skips. Protocol generation, Ruff, synthetic smoke, sdist and wheel checks passed. The real
CPU probe showed about 1.2 seconds per measured position on this setup. A three-second sample
deadline was too short, so the final run uses six seconds. The configured speed remained unset.
This estimate is for the local sequential probe. GPU and hosted runtime measurements remain open.

## Declared model-position speed — 2026-12-10

`[engine].declared_positions_per_second` is optional, nullable and finite positive. It counts
one evaluation of one board position by the configured model bundle, as an operator declaration;
it is never measured visits/s, move latency, throughput or an availability claim. A ready engine
includes it in hello; replacement sessions carry their own declaration. Legacy hellos omit it.
The protocol fixture `hello-human.json` demonstrates 1200; `hello.json` demonstrates legacy absence.
Focused config/protocol tests and an actual loopback WebSocket connection of the synthetic engine
prove transmission. No GPU/real-model or production rollout is claimed for this metadata change.

## Explicit BLACK reporting qualification — 2026-12-03

Managed engine launch forces `reportAnalysisWinratesAs=BLACK` after operator configuration.
Only a ready configured process advertises `capabilities.score_perspective="BLACK"`.
Legacy/unmanaged absence is intentionally not a guarantee; required consumer qualification must
reject it. Model role hashes and deterministic bundle identity remain unchanged.

Focused evidence: startup/resources/model-bundle/protocol/contract slice passed 89 tests;
the subsequent startup/contract slice including request perspective-override denial passed 19 tests.
Full default suite: **366 passed, 2 skipped** in396.61s. The skips require explicitly opted-in
device/SSH prerequisites. Both generator checks, Ruff lint and format across97 Python files,
and synthetic smoke passed (requested100 visits, accepted/observed30; completed, targeted cancel
and neighbour completion). Source/wheel build and artifact boundary review passed:94 wheel
entries and274 source entries. Real CPU/GPU output comparison and consumer acceptance remain
integration checks; these synthetic results do not claim device execution.

Status: node 0.2.0 local implementation; pairing/site/device gates distinguished below. Ledger ID: `NODE-E1`.
Design: [NODE-A1](design.md). Plan: [NODE-P1](implementation-plan.md).

Node 0.2.0 supersedes the discussion-only pairing notes below: pairing 1.0.0, browser enrollment,
independent bindings/shared runtime/offline and site revoke, pinned initial baseline installation,
short check and explicit calibration are implemented. General model pool/update management remains
separate. See [pairing matrix](pairing-acceptance.md), [public contract](../protocol/pairing/v1/README.md)
and [integration handoff](pairing-handoff.md). Older 85-test/artifact records remain historical
evidence for node 0.1.0; new verification is recorded at the end of this ledger.


Local evidence is recorded below. Synthetic subprocess/loopback evidence does not close real-device gates.

New functional refinement: [managed engine/model installation](managed-runtime-requirements.md)
is specified but not implemented. MANAGED-01 through MANAGED-10 are **pending**. The previous
85-test evidence does not cover automatic default installation, the managed pool, engine updates,
activation or baseline rollback. SETUP-05/06/08/11 need extension for these flows; existing tests
remain evidence only for their earlier manual configuration/check behavior.

Integration handoff: the owner subsequently requested a local commit containing the implemented
node and the pending managed-runtime requirements. Earlier statements about an unborn repository
and no commits describe the recorded verification snapshot. This handoff does not close NODE-18,
the MANAGED criteria, or the pending real-device/image gates. No push/publication is requested.

Further onboarding decision (planning only): initial setup requires a short real-engine check and
works with the verified base profile without full tuning. Completion must always show the method
for running full tuning later, adapted to native/container installation. This revised quick-start
flow and the full-tuning entry points are **pending implementation**; existing `calibrate` inside
the wizard is a bounded checker, not comparative configuration optimization. Browser-based site
registration is also still a discussed future plan; no pairing implementation is claimed.

| ID | Requirement | Owner | Expected evidence | Result |
| --- | --- | --- | --- | --- |
| NODE-01 | Versioned messages and complete baseline engine catalogue | Protocol | `test_protocol.py`; command/field classification and round-trip corpus | local pass: protocol/corpus/pins |
| NODE-02 | Invalid/unsupported input and resource overrides fail explicitly | Protocol/admission | Version, size, semantic/resource, missing capability tests | local pass: strict validation/admission |
| NODE-03 | Shared warm process handles concurrent correlated requests | Engine | Interleaved two-request fake and real engine transcripts | partial: fake process pass; real engine transcript pending |
| NODE-04 | Cancel ACK differs from terminal; neighbour continues | Engine | Cancellation/final/timeout races in `test_engine.py` | local pass: ACK/terminal, neighbour, timeout/final races |
| NODE-05 | Reader/process failure and shutdown have complete cleanup | Engine | Reader loss, startup failure, late reader, process-tree termination tests | local pass: startup/reader/process/descendant/shutdown cleanup (Windows) |
| NODE-06 | Local budgets cannot exceed request or machine policy | Resources | Requested/accepted/observed and semantic-preservation tests | local pass: immutable requested/accepted/observed caps |
| NODE-07 | Node concurrency, pause, and admission do not create a backlog | Resources | Permit cleanup, multiple requests/engines, local pause tests | local pass: weighted slots, pause, bound permits, two engines |
| NODE-08 | Outbound authentication and readiness are session-scoped | Agent | Auth failure, readiness transitions, stale generation tests | local pass: real loopback authentication/readiness |
| NODE-09 | Leases/watchdog stop orphaned work without restoring old authority | Agent/watchdog | Fake-clock expiry, delayed renewals, partition and cancellation tests | local pass: fake-clock leases, partition/cancel fencing |
| NODE-10 | Reconnect and replacement isolate old callbacks and events | Agent | Old socket/reader and repeated/out-of-order event fault tests | local pass: replaced reader/session, repeats and backoff |
| NODE-11 | Reference coordinator exercises real loopback exchanges | Reference | `test_reference.py`; stream, cancellation, budgets and reconnect | local pass: actual loopback WebSockets and subprocess pipes |
| NODE-12 | CLI and default tests require no application or production credential | CLI/package | Clean environment, fake engine, loopback-only defaults | local pass: smoke/CLI/headless, no production access |
| NODE-13 | Actual CPU/GPU models execute through the same agent | Deployment/engine | Target-PC commands, engine/model hashes, streaming and final outputs | partial: real CPU dev-site streaming and target CUDA analysis/calibration/fault scenario passed by evidence below; extended hardware evidence pending |
| NODE-14 | Measured local profiles permit normal concurrent PC use | Resources/device | One/two-search comparison, latency, throughput, memory and responsiveness | pending: uncalibrated profiles; target measurements needed |
| NODE-15 | Home-initiated SSH and host/engine recovery work | Supervisor/device | Isolated SSH endpoint, disconnect/reconnect, pause and host restart transcript | pending: SSH/host/container recovery not physically executed |
| NODE-16 | Public package/image is independent and contains no private data | Packaging/release | Fresh clone/build; source, history, configuration and artifact review | partial: source/wheel build/install/review; image and committed clone pending |
| NODE-17 | One protocol owner and pinned compatible consumer handoff | Protocol/release | Schema drift/compatibility fixtures, public version/hash and release metadata | local pass: protocol 1.0.0 corpus/hash handoff; release digest/publication pending |
| NODE-18 | Real application authorization/routing/fallback/lifecycle integrates correctly | Consumer integration | Later application-side tests against a pinned agent release | pending: separate future application integration |

## Implemented check commands

Run after installing the local Python package/dependencies:

```bash
python -m pytest -q tests
python -m variko_katago_node check --smoke
git diff --check
```

`check --smoke` is explicitly synthetic and does not require KataGo/model files. Real-engine checks
use `check --real-engine --config local/node.toml` with the operator's actual local configuration;
they never silently fall back to a fake engine. GPU and SSH command details follow the selected
target environment and must be recorded with execution evidence.

## Evidence record format

For each run record criterion IDs, source commit, protocol version, node/engine/model versions,
artifact digest, command, environment, observed result, and unresolved findings. Device runs add
driver/runtime/VRAM and the measured local profile. Use synthetic positions and sanitized output.
Do not record raw credentials, user game records, or private deployment addresses.

## Review, exceptions, and closure

- Implementation review: separate primary-agent adversarial self-review; findings fixed through regressions (see local evidence). No independent reviewer, per user instruction.
- Baseline exceptions: none planned.
- Device acceptance: pending; CPU-only CI is insufficient for NODE-13 through NODE-15.
- Consumer integration: pending and separate from standalone acceptance.
- Source license: MIT, selected by the owner; recorded in the root LICENSE file.
- Publication and third-party artifact review: pending.
- Passing documentation checks does not change the implementation statuses above.

## Setup extension ledger (NODE-T08)

| ID | Local evidence | Remaining gate |
| --- | --- | --- |
| SETUP-01 | `test_bootstrap.py`: real CMD/PowerShell launcher, no Python dependency, spaced/Cyrillic paths, fixture missing/ready hosts | Actual full Docker bootstrap pending |
| SETUP-02 | `test_setup.py`: absent tools/daemon/Windows mode, unknown VRAM, separate host/container visibility, unsupported/unverified backend | Real driver/container visibility pending |
| SETUP-03 | Bootstrap produces resumable install/start/WSL/driver recommendations, no implicit system changes; actual local doctor reports missing prerequisites | Real install/reboot continuation pending |
| SETUP-04 | Shared Policy caps/profiles; lifecycle/pause/isolation tests; cancelled bounded calibration cleans engine/permits | Target calibration/responsiveness pending |
| SETUP-05 | SHA-256/HTTPS/size policy, invalid/interrupted download preserves artifact and cleans temp files; engine digest validation | Operator-selected real model/runtime pending |
| SETUP-06 | Offline wizard succeeds; enrollment uses separate protected secret; endpoint validation/redaction | Real enrollment remains optional/pending |
| SETUP-07 | Cancel/EOF/confirmation/reconfigure/write-failure tests, atomic replacement and previous `.bak`; Windows DACL/POSIX mode implementation | Target container/host ACL interaction pending |
| SETUP-08 | Shared smoke/real checker selection; failed real startup stage and cancellation cleanup; synthetic mode stays explicit | Real device checker pending |
| SETUP-09 | Redirected stdin and missing service config exit without prompts; shared noninteractive validator/probes/writer | Local pass |
| SETUP-10 | Doctor read-only/no benchmark/connection/download, stable versioned allowlist, private endpoint/credential redaction tests | Local pass |
| SETUP-11 | Reconfiguration defaults preserve manual limits/engine/connection; normal run never opens wizard or rewrites config | Local pass; real environment-change run pending |
| SETUP-12 | Published operator/device instructions and executable scenarios | Partial: owner completed Windows/NVIDIA setup, calibration/apply and fault scenario; clean cold-start without assistance and remaining device gates pending |

## Local evidence, 2026-11-28

Source identity: uncommitted working tree on an unborn branch, no source commit exists. Node 0.1.0,
protocol 1.0.0, engine baseline 1.16.5. Environment: Windows development workstation, local Python
3.12 virtual environment. No Docker/nvidia-smi found; no real KataGo/model configured. Default
suite uses only synthetic positions/credentials and actual local pipes/WebSocket sockets.

- Focused RED then GREEN for T01/T02/T03/T04/T05/T08 and package drift tests. Full suite:
  `.venv/Scripts/python -m pytest -q tests` ? **85 passed**. Tests include synthetic device and
  external enrollment scenarios, not actual GPU or SSH evidence.
- `ruff check src tests tools`, `ruff format --check src tests tools`,
  `python tools/generate_protocol.py --check` ? pass. Schema/catalogue/18 fixtures have shared
  public/package SHA-256 pins. Dependency metadata licenses reviewed; no engines/models bundled.
- `python -m variko_katago_node check --smoke` ? synthetic, requested 100 visits, accepted/observed
  30, target cancelled, neighbour completed; real_gpu_verified=false.
- Host PowerShell bootstrap `-Doctor -Json` ? needs_prerequisites. Python `doctor --json` ?
  configuration unavailable, docker_missing, gpu_unknown; no installation or benchmark performed.
- `check --real-engine --config local/node.toml` ? expected exit 2, configuration_unavailable,
  no fake fallback. This is a negative CLI test, not real-engine acceptance.
- Self-review regressions: cancelled submission holds permit until target stops; a permit binds
  once; parent exit cannot leave pipe-holding descendants (Windows Job / POSIX group); malformed
  engine identities/results/nonfinite numbers fail safely; cancel after engine final but before
  delivery revokes the attempt; overflowing JSON exponents fail before admission. One test TOCTOU while observing an already killed process was
  corrected to treat NoSuchProcess as confirmed stopped. No unresolved observed runtime failure.
- Build, fresh extracted-source install, artifact hashes and final whitespace check are recorded
  in the packaging verification record below after execution. Remote CI is configured, not run.

## Still required

Actual CPU/GPU KataGo execution (including real NODE-03 transcript), driver/WSL/Docker/image
validation, profile measurements, active-work cancel/expiry on device, SSH/tunnel/host recovery,
fresh-operator SETUP-12, selected model/runtime redistribution and reviewed image digest. Follow
[device acceptance](device-acceptance.md). A literal committed fresh clone and publication checks
await separate authorization. NODE-18 remains future application integration.

## Packaging verification record

Final source snapshot: `python -m build --no-isolation` produced source/wheel;
`python tools/review_artifacts.py` inspected all 139 source / 49 wheel entries.
A new venv installed locked dependencies from a local wheelhouse using `--no-index`, then
installed the extracted source with `--no-build-isolation`; its complete suite passed **85 tests**.
The final wheel was separately force-installed with `--no-index --no-deps`; `python -I -m
variko_katago_node check --smoke` and `pip check` passed. No application checkout was present.

| Artifact | SHA-256 |
| --- | --- |
| `variko_katago_node-0.1.0-py3-none-any.whl` | `2fe2992b6b9b2b2c72e98ec7558092ec6570274f0f32f070b819b95881041425` |
| `variko_katago_node-0.1.0.tar.gz` | `5fbafddf777043ae793449e97e0dfb556d684721135577eba89a2db6e8320b7d` |

Source archive is the snapshot tested before appending this run record; this documentation
append does not change runtime code. Local machine-readable record: ignored
`artifacts/local-verification.json`. Build reports only the benign setuptools message that no
excluded `*.pyc` files were present; no build/runtime failure remains.

Final `ruff check`, `ruff format --check`, protocol drift and `git diff --check` pass.
Because all files are untracked, a separate public-file text scan covered 110 files (zero trailing
whitespace), and private-key/token/production-address pattern scanning found no matches. Git
has zero commits; the index was not changed. Docker/image contents cannot be reviewed or tested
until an image is actually built. No commits, push, package publication or production operations
were performed.

## Node 0.2.0 pairing/onboarding verification

Base SHA: 58313696032ebef9205adf12d1a6d309f290aa7e. The four existing discussion-document edits
were preserved. Node 0.2.0; pairing 1.0.0; compute 1.0.0; engine conformance baseline 1.16.5.
Windows development workstation/Python 3.12. No real Variko/engine/model/GPU/SSH connection,
Docker install/build/run, system software installation, remote CI or push was performed.

- Acceptance matrix was written before implementation: `docs/pairing-acceptance.md`.
- Focused missing-feature tests and regressions were observed RED then GREEN. Latest worktree full
  suite: `.venv/Scripts/python -m pytest -q tests` -> **126 passed**. The same **126 passed** from
  the extracted source archive using a separate venv and locked offline wheelhouse dependencies.
- Final wheel installed in the new venv using `pip install --no-index --no-deps`; isolated
  `python -I -m variko_katago_node check --smoke` passed (synthetic; requested100/accepted30/
  observed30, cancel=cancelled, neighbour=completed, real_gpu_verified=false). `pip check` passed.
- `ruff check src tests tools`, `ruff format --check src tests tools`, both generators `--check`
  passed. Installed-wheel pairing version/pins independently verified (14 pinned schema/corpus
  artifacts). Compute version/schema unchanged; only its node metadata pin advances to 0.2.0.
- `python -m build --no-isolation`: wheel/source built. `tools/review_artifacts.py`: 79 wheel and
  210 source entries reviewed. No engine/model/local credentials/config/cache shipped. The sole
  source test TLS private key is intentionally public and confined to `tests/tls/localhost.key`;
  absent from runtime wheel/image COPY surfaces. Actual images remain unbuilt/unverified.
- Public text audit: 174 files, no whitespace/production key/token/address matches apart from the
  explicitly reviewed public TLS test fixture. Git attributes force LF for schema/corpus digests.

| Artifact snapshot | SHA-256 |
| --- | --- |
| `variko_katago_node-0.2.0-py3-none-any.whl` | `804b3375dbbdf78a0b96023ba93d6de9c94a5b1d3fabd335d87a97d16233aeb0` |
| `variko_katago_node-0.2.0.tar.gz` | `564015d1c4be66be96ce52d6726f3a0a3c32139bdb70289441a3e9d1e60b9d0f` |

This record was appended after testing the source artifact; runtime/contracts are identical and
this evidence append does not change code. The final commit SHA and post-commit clone verification
are reported in the handoff. No publication is implied by the local artifact hashes.

PAIR-01..08 and PAIR-10 have local synthetic TLS/subprocess/CLI evidence. PAIR-09 has key/pin/
owned-process/ref-count/timeout tests, **not real SSH**. BOOT-01/02 have pinned installer/archive/
quick-only/config-preservation/comparative tuning evidence, **not real device measurements**.
Reference browser approval is an explicit harness action, not actual Variko login. The exact
remaining server/device gates are in pairing-handoff.md. General model pool and engine update
commands remain pending; initial pinned install does not declare that separate feature complete.

## Windows first-launch follow-up, 2026-11-28

| Criterion | Evidence | Remaining boundary |
| --- | --- | --- |
| BOOT-03: actionable read-only host doctor in both shells | `test_bootstrap.py`: missing Docker/WinGet, stopped daemon, Windows containers, WSL/admin/restart guidance and human/JSON output; **9 passed** | Installer/WSL/driver commands were displayed, never executed during development |
| Git Bash launcher preserves spaced/Cyrillic repository paths | The same missing-prerequisites fixture was executed through CMD, PowerShell and actual Git Bash; exit 2 and no local configuration created | Actual Docker setup from either terminal is pending |
| Site-free first launch is documented and shipped | README includes both shells, managed pinned install, empty-site choice, smoke, real device check, optional calibration and later pairing; source archive includes matching `setup.cmd`, `setup.sh`, bootstrap and README | No real KataGo/GPU/container/site run is claimed |

Focused missing-feature tests were observed failing before implementation. A Git Bash launch of
`setup.cmd` from a spaced path failed at the batch-launch boundary; the new `setup.sh` directly
invokes the shared PowerShell bootstrap and passes the executable regression. Human `-Doctor`
prints commands; `-Doctor -Json` preserves schema 1 and adds structured remedies/rerun fields.

Verification: `.venv/Scripts/python -m pytest -q tests` -> **132 passed in 76.09s**;
`ruff check src tests tools`, `ruff format --check src tests tools`, both protocol generators
`--check`, `git diff --check` and synthetic `check --smoke` passed. Wheel/source build and
`tools/review_artifacts.py` passed; source contains 211 entries and the wheel 79. The source-only
public localhost TLS fixture remains the sole intentionally shipped test private key.
Compute and pairing stay **1.0.0**, with unchanged public/package contract files and pins.
NODE-T06 real CPU/GPU/WSL/Docker/SSH evidence and NODE-18 real-site integration remain pending.

## Doctor success and first-run image probe follow-up

| Criterion | Local evidence | Device boundary |
| --- | --- | --- |
| Successful doctor makes the next action clear | CPU/GPU fixture reports return build/setup `next_steps` in JSON and print explicit success plus commands for both consoles; missing prerequisites return no next steps | Read-only; no actual image built by doctor |
| Missing image reaches the build choice | Operator's Windows PowerShell `NativeCommandError` reproduced RED with a native executable emitting stderr/exit 1; bounded image probe fixes it GREEN | Native fixture is a test double, not a Docker/KataGo run |
| Both answers are respected | Decline returns 2 without build/run/local writes; accept invokes the selected build and run commands through the native fixture; **12 bootstrap tests passed** | Actual first Docker build/run and GPU analysis remain pending |
| Image update workflow is explicit | README documents stop, fast-forward pull, rebuild, smoke/real check and new run; host `local/` persists; trailing build-context dot explained | No automatic rebuild/restart or KataGo/model update is claimed |

Owner reports Docker/WSL installed and host prerequisites observed on the target PC. No versions,
successful container GPU access or real KataGo results have been received. The first setup failure
occurred before image creation/engine startup.

Verification after the image-probe fix: **135 passed in 85.50s** (`python -m pytest -q tests`),
including 12 bootstrap cases. Ruff check/format, both protocol generators `--check` and
`git diff --check` passed. The full suite includes synthetic smoke; all physical device/site gates
remain pending. No Docker image, system package or model was installed on the development host.

## Baseline model download follow-up

- Owner reports the GPU container sees an RTX 3060 with 12288 MiB and driver 617.42. Setup
  stopped at `installing_baseline` / `download_failed`, before a real engine result. This is
  operator-reported container visibility, not completed GPU/KataGo acceptance.
- Public endpoint diagnostics: all four pinned engine URLs returned HTTP 200; their digests
  matched GitHub release metadata. The pinned model URL returned HTTP 403 (Cloudflare 1010)
  to Python's default client, and HTTP 206 for a bounded range request with the node User-Agent.
- Focused tests were observed RED before the request/header and error-reporting fix, then
  **23 tests passed** across artifact downloads, baseline setup and existing setup regressions.
  They require no network, model or GPU. HTTP 403, TLS, DNS and timeout classification, redaction,
  configuration/file preservation, progress and truthful failure completion are covered.
- Separate opt-in network evidence: the actual pinned model downloaded with the fixed code in
  20.8s: **97,898,094 bytes**, SHA-256
  `9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d`.
  Stored only under ignored `artifacts/network-verification/`. No KataGo process ran; no hardware
  or site integration gate is closed by this download.
- Full suite: **141 passed in 74.91s**. Ruff check/format (65 Python files), both protocol
  generators `--check` and whitespace checks passed. Wheel/source build and artifact audit passed;
  downloaded weights remain outside distributions. The target must rebuild the node image and
  rerun setup; real CPU/GPU results, calibration, SSH and Variko integration remain pending.

## Linux AppImage startup follow-up

- On the target the owner completed model download, then setup failed at `quick_real_check`
  with `engine_startup_failed`. Direct `katago version` reported missing fusermount/FUSE and
  inability to mount AppImage. This establishes the startup packaging problem, not GPU analysis.
- The exact pinned CUDA archive was downloaded/hash-verified for metadata inspection only on the
  development host. Its executable is a type-2 AppImage (`AI\x02`), and its runtime contains the
  documented extract-and-run flag. No Linux engine was executed on the Windows development host.
- Focused RED/GREEN coverage: AppImage-only command selection, ordinary executable preservation,
  FUSE classification/redaction, timeout/action reporting, spawn failure and process cleanup;
  **27 tests passed** across startup, bridge and baseline setup. Subprocess cases use Python
  fixtures, not actual KataGo. No FUSE/system packages or Docker privileges were added.
- Owner then ran `katago --appimage-extract-and-run version` successfully on the target:
  KataGo **v1.16.5**, revision `ba938676d7f42d70950b3a535af2466fb642008c`, compiled CUDA **12.1.105**.
  This verifies the AppImage launch mode/version on the target, not model initialization or search.
- Full suite: **146 passed in 90.60s**. Ruff check/format (66 Python files), both protocol
  generators, whitespace checks and wheel/source build/audit passed. The source archive has 213
  entries and wheel 79; downloaded engines/models remain outside distributions.
- Engine/GPU analysis, calibration, SSH and real-site integration remain separate gates; the
  target must rebuild and rerun the automatic short real check. The successful manual version
  command is operator-reported evidence only; no real Linux execution occurred on the dev host.

## Target short real-engine check: passed (operator evidence)

The owner reran `setup.sh` after the AppImage fix and supplied the completed setup result:

- Status **`locally_ready_disconnected`**, enrollment skipped and full tuning not required.
- `quick_check.mode = real-engine`, `termination_reason = completed`, observed turn 0 visits **30**.
- KataGo **1.16.5**, revision `ba938676d7f42d70950b3a535af2466fb642008c`.
- Loaded model `kata1-b18c384nbt-s9996604416-d4316597426`, model version 14, batch limit 8;
  SHA-256 `9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d`.
- Prior target telemetry: RTX 3060, 12288 MiB, NVIDIA driver 617.42. `real_gpu_verified` remains
  **false** as emitted by the checker; concurrent hardware-use evidence has not been supplied.

This closes the first-install short **real KataGo** check and establishes model initialization
and completed analysis through the local engine/resource path. It does not establish the complete
agent/coordinator fault scenario, concurrent cancellation, measured throughput/desktop impact,
SSH/reboot or real Variko pairing. Next: `check --real-engine --scenario device` with concurrent
host `nvidia-smi` observations, then optional comparative calibration. No tests were rerun for
this evidence-only documentation update; no runtime code changed.

## Target device scenario: partial pass (operator evidence)

The owner supplied a real-device-scenario result with the pinned KataGo/model and CUDA backend:

- Single position: requested/accepted **100 visits, 2s**, observed **100 visits**;
  first output **0.2632s**, total **1.3515s**.
- Parallel pair: target **cancelled**, neighbour **completed**, pair elapsed **0.1268s**.
- Pause rejected admission as **paused**; connection count **3**; post-restart work **completed**;
  final permit count **0**. No real-site connection was involved.
- Lease probe reported **completed**, so actual lease-expiry termination remains **pending**.
  Fast completion after previous searches is not proof of expiry handling.
- Reported RSS **12,619,776 bytes** measured only the AppImage parent and is unsuitable as
  total engine memory. GPU VRAM/utilization and desktop responsiveness were not supplied;
  `real_gpu_verified` remains **false**. Single and pair timings have different cache/warmup
  conditions and do not establish a throughput multiplier.

Follow-up: the shared process module now sums sampled RSS across parent and descendants for both
the device scenario and calibration, with explicit scope/count/completeness. This is a sum of RSS
(shared pages may be counted twice), not unique physical RAM or VRAM. A native Python-child memory
test was observed RED before implementation; **5 focused tests passed** across memory/device/
calibration. The lease probe uses a fresh 19x19 position with the same requested/local limits;
`lease_check` is passed only for `lease_expired`, otherwise not_exercised. Full suite and target
rerun of those follow-ups are pending. No limits were raised or operator configuration changed.

### Initial calibration observations and measurement follow-up

Owner ran the original one-batch calibration twice, both `applied=false`:

| Search threads / max batch | Run 1 visits/s | Run 2 visits/s |
| --- | --- | --- |
| 1 / 8 | 134.53 | 139.62 |
| 2 / 8 | 148.73 | 211.70 |
| 2 / 16 | 111.32 | 216.68 |

Each measured 100 or 102 observed visits in <1s. The differing recommendations do not establish
a stable advantage for batch 16. Owner observed a 27% GPU utilization peak during both runs.
The supplied NVIDIA-SMI snapshot is post-run (1%, 856 MiB, no active engine); it is not engine
peak VRAM evidence. Owner reports no noticeable desktop/input/browser delays during these two
short runs. Parent-only RSS from these
reports is superseded; no operator settings were applied.

Measurement follow-up keeps the three candidates and local limits, but uses one warm-up plus
three measured batches of deterministic 19x19 positions per persistent engine. Warm-up visits,
measured visits and total visits are distinct. A focused subprocess/resource test was observed
RED before implementation, then GREEN; **6 focused tests passed** across calibration/memory/device.
Full suite: **148 passed in 81.67s**. Ruff check/format (67 Python files), both protocol generators,
whitespace checks and wheel/source build/audit passed. The source archive has 214 entries and
wheel 79; downloaded artifacts are excluded. Actual-target rerun of revised RSS, expiry probe
and warmed repeated calibration remains pending. The operator's saved configuration is unchanged.

## Target warmed calibration and process-tree RSS: passed (operator evidence)

The revised calibration completed all three candidates, each with one warm-up and three measured
batches. The owner supplied `status=calibrated`, `applied=false`:

| Search threads / max batch | Measured visits | Measured seconds | Visits/s | Sum RSS bytes |
| --- | --- | --- | --- | --- |
| 1 / 8 | 300 | 1.545634739 | 194.0950 | 920313856 |
| 2 / 8 | 306 | 0.943477715 | 324.3320 | 927408128 |
| 2 / 16 | 306 | 1.281812084 | 238.7245 | 927260672 |

All candidates report `scope=process_tree_sum`, `process_count=2`, `rss_complete=true`.
Warm-up visits are 100/102/102 and total visits 400/408/408. The selected candidate is
**2 analysis threads, 2 search threads per analysis, max batch 8**, the fastest of this measured
set. Sum RSS is about 878-884 MiB, including AppImage/KataGo, not GPU VRAM or unique physical RAM.
This closes the target rerun of repeated calibration and process-tree RSS. No settings were saved.
The revised 19x19 lease-expiry probe, peak VRAM, sustained workload and actual site/SSH integration
remain pending. No runtime code changed or tests were rerun for this evidence update.

## Target calibrated settings applied (operator evidence)

The owner ran `setup.sh -Calibrate -Apply`; the result is **calibrated / applied=true** and again
selects **2 analysis threads / 2 search threads per analysis / max batch 8**. Measured rates were
212.8912, **390.1066**, and 374.7310 visits/s for (1,8), (2,8), (2,16), respectively. Each candidate
had three measured batches after warm-up, complete process-tree RSS with two processes, and no
change to per-position resource ceilings. Selected RSS was 927502336 bytes (summed process RSS,
not VRAM). This establishes successful real-target explicit apply after a fresh comparison.
The revised device/lease scenario must now be rerun against these saved settings. Peak VRAM,
sustained responsiveness and actual site/SSH integration remain pending. No runtime code changed.

## Target device scenario on applied settings: passed (operator evidence)

The owner ran the revised `check --real-engine --scenario device` after applying the calibrated
2 analysis / 2 search / batch 8 configuration. Results:

- `mode=real-device-scenario`, configured CUDA, pinned engine/model identities unchanged.
- Requested and accepted budget: **100 visits / 2s**. Observed single-position visits: **101**.
  First output **0.2558s**, total **1.2101s**; parallel pair elapsed **0.1076s**.
- Cancelled target **cancelled**, neighbour **completed**, pause admission **paused**.
- Lease **lease_expired**, `lease_check=passed`; connections **3**, post-restart **completed**.
- Final physical permit count **0**.
- Complete RSS snapshot: **938651648 bytes**, **2 processes**, `scope=process_tree_sum`.
  This is about 895 MiB summed RSS, not peak GPU VRAM or unique physical RAM.

This closes the revised target fault/expiry check on the saved settings. The 101-vs-100 visit
count is retained truthfully. KataGo checks search stopping conditions between playouts while
other search threads can finish work already in flight; accepted search targets are not rewritten
to match observed work. See [pinned search loop](https://github.com/lightvector/KataGo/blob/v1.16.5/cpp/search/search.cpp#L493).

Standalone first installation, short real analysis, calibration/apply and the local fault scenario
now have operator-supplied real-target evidence. Peak VRAM/long-duration responsiveness, exact
Docker/WSL versions, real SSH/host reboot and real Variko pairing remain pending. The checker still
emits `real_gpu_verified=false`; it does not automatically correlate hardware telemetry. Prior
27% utilization observations and no-lag reports apply to the stated short calibration runs only.
No runtime code changed; the last code verification remains 148 passing tests at runtime checkpoint
`ba8a2f990afa2a53efe362c546384b937156d9b4`. This follow-up is documentation/evidence only.

## Native CPU and loopback development (2026-11-29)

Acceptance matrix and operator instructions: [local development](local-development.md).
This follow-up adds runtime development support, without changing compute/pairing schema versions.

- **Passed:** focused failing tests observed before loopback policy, CPU probe and TLS ingress
  changes. Default suite: **172 passed in 181.57s**. Includes actual HTTP redirect rejection,
  explicit/persisted loopback policy, production destination rejection, restart/reference receipt,
  ownership/multiple turns/progress/PV, temporary credential cleanup and real-check fake-engine
  rejection. HTTPS POST/body/header rewriting and WSS text/binary tunneling exercise real verified
  TLS sockets. SSL_CERT_FILE trust works through the normal pairing and binding runtime owners.
- **Passed on this dev PC:** Python 3.12.7, native Windows pinned Eigen/CPU KataGo **1.16.5**, Git
  `ba938676d7f42d70950b3a535af2466fb642008c`, pinned b18 model
  `9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d`.
  `setup --backend cpu --dev-local --config local/dev/node.toml --yes` completed with one real
  observed visit and saved valid configuration. No synthetic replacement, NVIDIA or Docker used.
- **Passed on this dev PC:** `check --real-engine --config local/dev/node.toml --scenario pairing`:
  reference registration/receipt verified; ownership **81 cells**; real winrates for turns **0, 2**;
  streaming task **3 visits, 13 progress events, PV length 1**; all three tasks **completed**;
  final physical permits **0**, engine stopped. The site/browser approval are explicitly synthetic.
  The low visit counts prove execution/transport, not meaningful playing-strength analysis.
- **Passed:** Ruff lint/format, both schema generator `--check` commands, `git diff --check` and
  synthetic smoke. Local wheel/source build and artifact audit passed; no machine files, actual
  certificates, private keys, models or runtime credentials are included. Only the pre-existing
  clearly public test TLS fixture remains in the source archive, not the wheel.
- **Read-only doctor:** valid CPU/dev_local configuration, connection `not_probed`; no inference
  from metadata into a successful site connection.
- **Actual local site pending:** owner confirms API exists. HTTP registration returned **403**;
  verified TLS ingress to the same backend also returned **403** containing `https_required`.
  Backend recognition of TLS termination, authenticated browser approval, site provisioning,
  reachable local WSS, independent bindings and site-issued jobs remain unverified **NODE-18**.
  No private repository or production endpoint was used. No browser/OS certificate trust changed.
- Full CPU performance/fault acceptance, long-duration target measurements, exact image identity,
  real SSH/host restart and production integration remain separate pending gates. No additional
  GPU evidence is claimed by these CPU checks.

### Local site connection follow-up (2026-11-29)

- Verified local HTTPS ingress now reaches the API: GET on the POST-only create route returns
  **405**, with no former `https_required` response. Real browser approval completed; separate
  binding/compute credentials were accepted and stored without site account identity.
- Against that real dev binding, a diagnostic runtime observed **1 WSS connection**, protocol
  **negotiated=true**, site binding state **active**. No production access or private source used.
- Site verification returned **failed**. On a subsequent 12-second connected observation there
  were **no work events**, **0 occupied permits**, and the site kept the cached failed verification.
  The cause of the first failed job is unknown; the later idle connection does not prove analysis.
  A new site-issued verification task and matching receipt remain pending NODE-18. No login,
  device/binding identifiers, tokens, confirmation URL/code or position payloads enter this ledger.
- A real Windows regression was reproduced before network registration: first protection of a
  directory succeeded, the second `Set-Acl` failed with `SeSecurityPrivilege`. Replaced the
  PowerShell provider call with .NET `File/Directory.SetAccessControl` to persist the modified
  owner/DACL without requesting audit privileges. Existing owner-only permissions and inheritance
  remain enforced; no administrator session, permission relaxation or credential export needed.
- Focused ACL test failed before the change and passes after it, including actual Windows ACL
  inspection. **26 related tests** pass; full suite **173 passed in 146.63s**. Ruff lint/format,
  both protocol generators and whitespace checks pass. The live registration succeeded after
  reapplying protection to the already existing SSH directory.

### Clean re-enrollment and actual CPU site work (2026-11-29)

- Earlier registration/result-auth observations overlapped the operator manually unlinking the
  site entry. They do not independently prove credential rotation or a result-replay defect.
- A subsequent clean run exposed a node defect: a new confirmed request reusing a remote
  binding_id was rejected even though the previous local authority was authorization-denied.
  Fixed by creating a separate local record only for closed prior authority and two fresh tokens.
  Active collisions, stale credentials and replay-based revival stay rejected. The approved request
  resumed without another browser confirmation; old record/history remained closed and unchanged.
- Actual site-issued work was observed through the normal one-engine/shared-resource owner:
  requested/accepted **20 visits / 2s**, observed **2 visits**, **timeout**. Performance was not
  relabelled successful; the coordinator probe needed a CPU-appropriate budget.
- After the site operator changed the probe and restarted the coordinator, actual work requested
  and accepted **1 visit / 5s**, emitted a result with **1 visit**, terminated **completed** and
  returned availability to **2 free slots / 0 occupied**. Site API independently returned
  binding **active**, verification **verified**. The operator confirmed the device was online
  and selectable for a job. This is actual dev-site/real KataGo evidence, not reference-harness proof.
- A later diagnostic node restart uses a different WSS session. The site retains historical
  success, while the node correctly requires a fresh current-session receipt before claiming
  local verification. Current-session fencing was not weakened for the UI result.
- Failed verification no longer permanently ends status polling, and an enrollment using an
  already running owner now reports `verification_failed` instead of falsely returning pending.
- An actual EOF-during-upgrade regression raises `websockets.InvalidMessage`; the agent now
  handles `InvalidHandshake` with bounded reconnect while preserving permanent 401/403 denial.
  A real loopback test retries the handshake, keeps the same healthy engine PID and executes work.
- **181 default tests passed in 151.29s**. New tests cover revoked/authorization-denied renewal,
  fresh credentials, active collision/stale-token rejection, replay fencing, one shared engine
  across same-ID renewal, stale revoke notification isolation, receipt retry and upgrade EOF.
  A fixture was corrected to distinguish explicit local revocation from the equally terminal
  auth-denial path; its earlier 179-pass/1-fail run is not treated as final evidence.
- Ruff lint/format, both protocol generator checks and whitespace checks passed. Source/wheel
  builds and artifact review passed; the installed wheel also passed isolated synthetic smoke.
  That smoke is package evidence and does not replace the separate real-site/real-engine results.
- No account names, confirmation codes, identifiers, endpoints beyond generic loopback, tokens,
  cookies or position payloads are recorded in this public evidence. Production, real SSH,
  private multi-account/provider routing and extended device acceptance remain pending NODE-18.

Actual streaming UI follow-up: site requests **500 visits / 30s**, initially reduced by the
local CPU profile to **100 / 5**. One run completed at 3 visits; subsequent runs timed out at
6 and 9 visits. Increasing the site's network wait would not undo the node's terminal timeout.
The operator-scoped dev configuration was changed through the existing settings owner to
**10 visits / 30s**, preserving credentials/model/semantics and recording a backup. With that
profile the next real site stream requested **500 / 30**, accepted **10 / 30**, emitted the final
result at **10 visits**, terminated **completed** and returned to **2 free slots**. The operator
also confirmed completion in the site's streaming UI. No watchdog,
requested budget or protocol semantics were changed to relabel failed work. This is runtime
evidence for the chosen dev profile; broad time-limited CPU/stress acceptance remains separate.

### Operator workflows and documented cleanup (2026-11-29)

README now separates deployment, start/stop, optional calibration, browser registration,
binding management/revocation and image updates. [Cleanup instructions](cleanup.md) distinguish
local reset from server revocation, preserve an ignored private archive for a fresh setup,
and cover offline notification, native dev data and complete removal. No new reset CLI is claimed.

Documentation verification: **54 local links/anchors** across all four changed documents resolved;
old incoming README anchors were updated; **5 PowerShell snippets** parsed.
The exact archive snippets ran in a disposable synthetic workspace: state survived the move,
the old location was absent, and execution from the wrong root failed before creating an archive.
The archive location is covered by Git ignore rules. CLI help and existing menu/bootstrap options
were checked against the documented commands; whitespace checks passed. No runtime code changed,
so the preceding 181-test result is retained rather than presented as a new run. Actual local
configuration, bindings and running node were preserved. Docker removal, fresh real installation
after reset, production and hardware checks were not performed by this documentation change.

### Per-position consumer time range (2026-11-29)

New default policies and all manual profiles use a **300-second** per-position time ceiling.
Visit/concurrency limits are unchanged. Existing explicit saved time ceilings are preserved;
operators deliberately set `resources.max_time = 300` to enable a consumer's full 10–300s range.
Short service probes remain valid; wire schemas, versions, catalogue and pins are unchanged.

| Criterion | Evidence | Status |
| --- | --- | --- |
| New defaults preserve 10/60/300s requests and cap 600s at 300s, with visits/requested work separate | Parametrized admission regressions | local pass |
| Manual profiles allow 300s without raising their visit/concurrency caps; new setup saves it | Profile tests and baseline setup regression | local pass |
| Existing explicit 3s ceiling survives config save/load and remains visible in accepted budget | Configuration round-trip regression | local pass |
| A search lasting beyond the old 5s default can finish under its accepted 10s budget | Real subprocess with synthetic 6s workload; completed, observed 1 visit, permits 0 | local pass, synthetic engine |
| Real CPU/GPU completes at the time boundary and delivers results with lease renewal and site deadlines | Actual 10s/300s searches deliberately reaching the time limit | pending |

Focused RED: **9 failed / 1 passed**, including an actual synthetic `timeout` caused by the old
5-second admission cap. After the minimal default/profile change and an observed-visit key-type
fixture correction, **37 related tests passed**. Full default suite: **190 passed in 146.98s**.
Ruff lint/format, both generator checks and documentation links passed. Engine time forwarding,
watchdog allowance, cancellation and lease code were not changed. No real-time-bound GPU claim
is inferred from the synthetic test. The running dev node and its explicit 10 visits / 30s
configuration were not restarted or migrated by this change.

### Rebuilt target GPU image: pre-production local check (2026-11-29)

The owner reports rebuilding the GPU image and running the explicit real-engine device scenario
on the Windows 11 / RTX 3060 target before production enrollment. This is operator-provided
hardware evidence; this development machine did not run the GPU/container check.

- KataGo **1.16.5**, engine git **ba938676d7f42d70950b3a535af2466fb642008c**, configured backend
  **cuda**; pinned b18 model SHA-256 **9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d**,
  reported maximum batch **8**.
- Requested/accepted **100 visits / 2s**; observed **101 visits**. The visit overshoot is retained,
  consistent with the protocol's in-flight parallel-work semantics. First result **0.3713s**,
  single total **0.9567s**, pair total **0.0875s**; these are scenario timings, not a cold/warm-normalized
  performance comparison.
- Targeted cancel **cancelled**; neighbouring work **completed**; pause rejection **paused**;
  lease check **passed / lease_expired**; reconnect scenario **3 connections** and restart work
  **completed**; final occupied permits **0**.
- Summed process-tree RSS **936357888 bytes**, **2 processes**, complete accounting. This is RAM,
  not a VRAM measurement.
- `real_gpu_verified=false`, GPU-memory observation and desktop responsiveness remain explicitly
  operator-measured fields for this run. Its source SHA/image digest were not supplied in the
  pasted output. The owner separately confirms saving **`max_time = 300`** in the target config;
  the short scenario still requests only 2s and does not exercise a search reaching 10s/300s.
  Production enrollment, receipt and site-issued work remain pending.

Only acceptance documentation changed for this report; no new runtime test or image build is
claimed on the development machine.

### Production create gate and safe HTTP diagnostics (2026-11-30)

The owner's production enrollment stopped at `registration_create` before any confirmation URL
or code was returned. A bounded public-API investigation observed GET 405, OPTIONS 200, an invalid
empty POST 400, and a valid anonymous create **403 / `pairing_unavailable`**. The cancellation
attempt met the same 403 gate; confirmed cancellation is not claimed. No browser approval,
credential retrieval or compute connection was performed in that diagnostic attempt. The exact
unavailable server setting is unknown; production enrollment/verification remains **pending**.
No private application source or production diagnostic credentials were used.

The node previously flattened all 401/403 responses to `unauthorized`, losing the server's
technical reason and suggesting local setup. The HTTP adapter now retains only numeric status
and two recognized technical reasons from bounded JSON, closes error responses, and ignores
raw text and unrelated fields. A known availability 403 enters existing API-pending/resume flow;
ordinary auth denial and TLS verification remain intact. Reconfiguration is not a remedy for
this site-side gate.

| Criterion | Evidence | Status |
| --- | --- | --- |
| Known availability refusal becomes pending with HTTP reason, remedy and resume identity; browser remains unopened | HTTPError adapter, client and CLI regressions | local pass |
| 401 and unknown 403 keep authorization failure semantics | Adapter and CLI regressions | local pass |
| Explicit HTTPS-required 403 points to proxy recognition | Adapter and CLI regressions | local pass |
| Unknown/malformed/duplicate/oversized/HTML errors cannot echo text or override denial; streams close | Bounded parsing/privacy regressions | local pass |
| Production confirms device, returns grant and completes site-issued work | Operator retry after site availability fix | pending |

Focused RED: **13 failed** before implementation. Related tests: **29 passed in 33.53s**.
Full default suite: **203 passed in 159.32s**. Ruff lint/format and both schema generator checks
passed. Tests use synthetic errors, hosts and subprocesses, without production credentials or
downloads. Compute/pairing schema versions and pins are unchanged. The actual development node,
local credentials/configuration and the owner's target GPU configuration were not modified.

### Re-authorization of a reused binding ID (2026-11-30)

Acceptance matrix for the follow-up fix. Local evidence uses synthetic grants and an engine
subprocess; it does not establish production or hardware acceptance.

| Criterion | Regression/evidence | Status |
| --- | --- | --- |
| Fresh confirmed grant replaces a stale active local record atomically without changing installation ID or another binding | Store replacement/reopen regression | local pass |
| Known request results cannot change authority; old replay cannot revive a closed grant | Request-scoped replay and mutation regressions | local pass |
| Retired credentials, including cross-role reuse, cannot become current again | Credential history regressions | local pass |
| A proof checked before a concurrent replacement cannot overwrite its winner | Store compare-and-swap regression | local pass |
| Reused-ID result is validated with its new binding token before local replacement | Client current-grant and stale-result regressions | local pass |
| Old resume, cancellation and delayed revoke cannot target the fresh grant | Client stale-operation and in-flight notification regressions | local pass |
| Other binding's work and the single engine/resource owner survive replacement; closed authority cannot be reported verified by an old receipt | Real TLS/WSS harness with synthetic engine and supervisor regressions | local pass |
| Home GPU production re-registration succeeds with existing vault/configuration | Owner run after updated container | pending |

Focused failing tests reproduced the store collision, stale proof/operation races, cached closed
verification and terminal-request reopening before their corresponding fixes. The strengthened
TLS/WSS regression passed separately, then the full default suite passed: **242 passed in
379.77s** (39 added regressions). Two fixture corrections supplied the existing GET-request
route and waited for the negotiated session plus durable pending state before checking it.

The harness reuses a remote binding ID with unchanged creation date, rotates both credentials,
and delays old socket closure while another binding is executing. It confirms the installation
ID, shared engine PID and resource owner survive, identical external execution IDs remain
isolated, the shared slot limit holds, and all permits eventually release. A historical verified
receipt cannot substitute for a fresh probe. Old-token revocation is rejected and stale local
resume/cancel/notification cannot revoke the successor.

Ruff lint/format and both schema generator checks passed; compute and pairing remain **1.0.0**
with unchanged schemas and pins. Source/wheel builds and the artifact boundary audit passed.
An offline isolated wheel installation passed import, same-ID renewal/replay, unchanged
installation-ID and synthetic CLI smoke checks. Changed Markdown fences and 62 local
links/anchors passed validation; added lines contain no known personal or production identifiers.
The running development node and its actual configuration, credentials, installation ID and
model files were not changed. Home GPU/container and real-site re-registration checks remain
pending.

### SSH compute route and explicit authorization retry (2026-11-30)

The operator reported an active site grant but no compute sessions: the SSH forwarding URL
omitted the coordinator's `/agent/v1` route. The site eventually marked its check failed after
its ACK deadline. This report is not evidence that KataGo received or failed a query.

| Criterion | Regression/evidence | Status |
| --- | --- | --- |
| The endpoint returned by SSH acquisition negotiates hello/welcome on `/agent/v1` | Real WebSocket client through a loopback TCP relay; path-gated coordinator | local pass |
| Strict host pinning, loopback-only forwarding and shared tunnel references remain enforced | SSH argument/refcount regressions | local pass |
| Explicit verify can retry a denied current grant only after its binding credential proves active authority | Recovery regression through the existing HTTPS API | local pass |
| Local revoke, terminal requests, superseded grants and a revoke racing the proof cannot be restored | Store/client recovery fences | local pass |
| Recovery preserves installation ID, other bindings and the existing shared engine | Runtime recovery regression | local pass |
| Home GPU reconnects the existing grant and completes a fresh site-issued probe | Owner and site integrator after image update | pending |

Route RED: **1 failed in 3.07s** before the URL change; tunnel suite GREEN: **5 passed in 1.14s**.
The injected SSH process supplies a real loopback TCP relay to a path-gated WebSocket coordinator.
The actual agent sends hello, receives welcome and announces availability. Other paths close with
4403 before hello. This proves route negotiation, not a real SSH-server or GPU/container check.

Authorization-retry RED: **14 failed in 86.58s**; GREEN: **14 passed in 73.51s**. A further
HTTP-denial regression failed before targeted detachment/cache cleanup. Its final focused pair
with the TLS recovery scenario passed: **2 passed in 16.71s**. One intermediate Windows run
reported `local_store_unavailable` while observing a neighbour; the diagnostic rerun passed and
no unrelated vault-read change is claimed.

The TLS harness uses revoked record 1, denied record 2 and a live neighbour. Explicit verify
authenticates with record 2's binding token through the existing API, uses the already running
owner, completes a fresh probe and preserves the engine PID, installation ID and credentials.
Record 1's stored fields remain unchanged; the neighbour subsequently completes its own work
and all resource permits release. Denial cleanup also fences stale cached verification and
prevents reconnection while targeted cleanup is pending. Permanent background auth retries
remain disabled; an explicit retry is not proof of completed computation.

Final full default suite: **258 passed in 391.19s** (16 added regressions), on the final source.

Ruff lint/format (95 files), both schema generators, source/wheel builds, artifact boundary audit
and offline isolated wheel smoke/retry checks passed. Pairing/compute schemas and pins stay
**1.0.0**. Changed Markdown fences and 62 local links/anchors passed validation. Actual local
configuration/vault/runtime were not changed; real SSH/container/GPU and production reconnect
plus fresh site-probe acceptance remain pending.

### NODE-CONNECT diagnostics and recovery (2026-12-01)

The acceptance IDs below belong to [the connection diagnostics handoff](connection-diagnostics-task.md).
They describe local evidence; the target home machine is powered off and its real acceptance
remains **pending**. A local isolated sshd is a real SSH transport check, not a production-site or
target-GPU check.

| ID | Local evidence | Status |
| --- | --- | --- |
| NODE-CONNECT-01 | Supervisor/Agent events prove engine ready, loss/restart, WebSocket upgrade, hello, welcome, reconciliation and availability; startup failure and stopped/direct-coordinator mode are explicit; bounded output and retries exercised | local pass |
| NODE-CONNECT-02 | Streaming OpenSSH stderr classifier and existing-key validation tests cover client/identity/host pin/auth/connect/forward/remote failures; unknown cause remains bounded | local pass |
| NODE-CONNECT-03 | Real loopback WebSocket tests distinguish 403, close 4403, negotiation timeout, invalid welcome and reconnect; existing explicit HTTPS retry and revoke fences remain covered | local pass |
| NODE-CONNECT-04 | Historical site failure and stopped-run tests keep verification separate from current transport and admission; no historical receipt fabricates readiness | local pass |
| NODE-CONNECT-05 | Existing multi-binding runtime regressions plus real isolated SSH shared references show one engine/resource owner and independent binding teardown; slot release remains covered | local pass |
| NODE-CONNECT-06 | Bootstrap fixture rejects stale image and preserves sentinel vault; real offline CPU deployment image checks installed package/contract digests against checkout and detects drift with sentinel vault/config unchanged; active old runtime is identified separately from a rebuilt image | local pass; home GPU build pending |
| NODE-CONNECT-07 | Projection whitelist, bounded event ring/output, arbitrary stderr/frame/body redaction and lowercase SHA256 UTF-8 session fingerprint tests; attempt ID resets on reconnect | local pass |
| NODE-CONNECT-08 | Opt-in isolated sshd plus actual Windows OpenSSH client, node `Tunnels`/`Agent`, `/agent/v1`, hello/welcome, completed fake-engine query, wrong host pin, forbidden forward, dropped transport, refcount cleanup and unusable-key negative | local isolated pass; home SSH/GPU pending |

Focused RED/GREEN records: projection **3 failed → 3 passed**; Agent boundaries **6 failed →
13 passed** with the existing Agent tests; SSH classifier/identity **9 failed → 14 passed**
including earlier tunnel tests; supervisor separation **2 failed → 2 passed** after correcting
synthetic fixture timing/authorization; CLI read-only view **2 failed → 2 passed**; installed
runtime stamp **collection error → 2 passed**; bootstrap image mismatch **2 failed → 4 passed**.
An additional stopped-run regression failed until stale transport was projected as historical.
Focused connection set passed after the later direct-mode, engine-restart and active-old-image
regressions; isolated real SSH: **1 passed**; actual offline CPU image:
**1 passed**. The first isolated Docker build failed because this environment could not fetch
Python wheels from its default CDN. The opt-in checks then used a separately prepared Linux
wheelhouse under ignored `artifacts/`; the default tests still perform no network downloads.

The SSH test image uses only generated local test identities and a synthetic loopback coordinator.
Actual host-pin verification, OpenSSH client/sshd authorization, the strict `/agent/v1` route,
hello/welcome, availability and a completed synthetic result were observed. A mismatched host
pin, forbidden remote forward and dropped container transport were also exercised. The CPU
deployment image was built from its offline target; the installed package and both packaged
contract roots matched the mounted checkout. An altered checkout returned mismatch while
synthetic vault/configuration bytes were unchanged. The GPU deployment image and home device
were not run, and no production connection or SSH key was used. Pairing and compute schemas,
pins and wire versions remain **1.0.0**.

Final default suite on the completed runtime source: **296 passed, 2 skipped in 892.68s**.
The two skipped tests are the explicit opt-in isolated SSH and CPU container scenarios; each was
run separately with its opt-in flag and passed (**1 passed** each). Two additional SSH classifier
cases for keepalive loss and otherwise unknown process exit were added after the full suite had
collected tests; their focused run passed **12 tests in 12.59s** without another runtime-source
change. Ruff lint/format (110 files), both protocol generator drift checks and synthetic smoke
passed. The final source/wheel build and four-artifact public-boundary audit passed; an isolated
wheel installation imported the installed diagnostic/runtime modules and verified packaged
contracts plus sanitized read-only status. The source archive includes the SSH fixture and
runbook. Seven changed Markdown files had balanced fences and 61 valid local links/anchors.
No actual local vault or development-node configuration was changed.


## Human model bundle acceptance (2026-12-02)

Spec: [NODE-BOT-MODEL](bot-model-support-handoff.md), [implementation ledger](bot-model-implementation.md),
[operator instructions](human-models.md), [wire contract](../protocol/v1/model-bundles.md).
The first standalone contract checkpoint is `3e91fff83a931acc87136697d395b95afd88b816`.
Subsequent implementation refines generated supplemental validation and safe legacy labels;
consumers must pin the final handoff snapshot. Compute and pairing stay 1.0.0.

| Criterion | Executable evidence | Status / remaining acceptance |
| --- | --- | --- |
| BM-01 | test_human_setup, test_human_safety, baseline/artifact/config tests: explicit separate fetch/activation, both hashes, checked atomic save, failed/missing/corrupt preservation, idle lock and explicit disable; baseline never downloads HumanSL | local pass; target operator onboarding pending |
| BM-02 | test_model_bundle: exact role/path/header/hash correspondence, unknown artifact refusal, missing/extra/wrong roles, malformed introspection cleanup, failed bounded probes, immutable safe manifest, bool forgery and restart requalification | local pass; real CPU evidence below; CUDA pending |
| BM-03 | Resource tests plus bundle matrix: qualified-and-permitted intersection, allowed/unknown/missing profiles, required outputs, rejected overrides, legacy RL, unchanged semantic query and no rejected-work permits | local pass |
| BM-04 | Legacy b89d153 validator, generated schema/catalogue/pins drift, corpus round trips; two-process old-session race regression, same-RL/new-HumanSL generation, reference stale-envelope and permit fencing | node/reference pass; actual site's manifest selection, queued-work re-selection and mixed-version compatibility pending |
| BM-05 | Every final position checks humanPolicy shape, finite numeric values, illegal -1/pass last, booleans/overflow; nested human values; missing/noResults/warning/error; no normalization or move choice | local pass; actual CPU RL/raw/ownership and pass evidence below |
| BM-06 | Real subprocess/loopback shared runtime with two bindings, same request IDs/profiles, aggregate limit, cancellation ACK/terminal separation, neighbour/revoke isolation, lease, restart, stale IDs; existing broader lifecycle tests retained | local pass; GPU memory/latency/concurrency and target recovery pending |
| BM-07 | Explicit check --real-engine --scenario bundle; no download or synthetic fallback; actual Eigen CPU qualification and reference scenarios | CPU pass for the exact pair/settings below; CUDA/other backend/model combinations pending |
| conservativePass | Boolean schema/catalogue, opt-in admission and semantic preservation; actual 1.16.5 false/true/false probe with retained history | CPU functional effect observed; GPU check pending; global analysis config unchanged |

Verification before final device report: focused matrix 77 passed; complete suite 345 passed and
2 explicitly opt-in checks skipped, followed by additional per-position/nested-value regressions.
Synthetic smoke, both generators, Ruff and source/wheel boundary review passed. No publication,
production connection or update of a running installation was performed. General managed model
pool and separate NODE-18 game/site integration remain outside this acceptance.

### Committed real CPU evidence

Executed runtime commit **3075dfa73c29c768c484779947e475b00e78918d** with the separate ignored
`local/bm/node.toml`, using the command in [human-cpu-20261202.json](evidence/human-cpu-20261202.json).
The final documentation handoff commit contains this unchanged runtime implementation.

- Actual Windows Eigen(CPU) 1.16.5 reports upstream revision
  `ba938676d7f42d70950b3a535af2466fb642008c`; executable SHA-256
  `51a843fe317bafa85ca9e277b9994f1514725ed86c746b6b27976973917a858e`.
  Engine settings SHA-256 `faf03dc3714fff71bee7b6d70a846a79774f4bcaca5c8915ee4166d822c8ed2c`.
- RL and HumanSL artifact digests, safe internal identities, 29 profiles and effective policy
  are in the report. Bundle ID `740cc826318b467482f74ab86945751d8fa9b85d6860ef773d6a3656a4ed11d3`.
  Both files are loaded into one process, not merely present on disk or enabled by a flag.
- All 29 profiles completed one visit on 9x9, producing 29 distinct humanPolicy fingerprints;
  sampled per-query latency 0.594–0.719s after startup. rank_20k/rank_5k/rank_9d also completed
  one visit on 19x19 with 362-element policies in 1.688/0.890/0.797s. Occupied-point illegal
  entry, final pass slot, near-one raw sums and unchanged RL raw values/ownership were checked.
- Initial startup took 6.422s. Maximum sampled process-tree RSS over these dual-model queries
  was **1,097,441,280 bytes (~1047 MiB)**, one process, complete sample. Separate RL-only samples
  reached **565,854,208 bytes (~540 MiB)**. Different warm-up/workloads mean this is not a controlled
  model-only memory delta, allocator peak or sustained-load performance promise.
- Same-profile/same-request-ID tasks on two binding connections isolated cancellation from the
  neighbour. `cancelled`, neighbour `completed`, `lease_expired`, new session after process loss,
  repeated qualification, rejection of a stale-session envelope and surviving-binding work all
  passed. Final permits: **0**.
- conservativePass false/true/false with retained pre-root history returned terminal-pass
  winrate 1/0.0662130713/1 and scoreLead 73.5/-0.460604072/73.5 on the synthetic Tromp-Taylor probe.
  These are engine observations, not node-owned game scoring or move selection.
- [Real CLI activation evidence](evidence/human-activation-20261202.json): fetch reused the verified
  local artifact, explicit disable and enable each completed real checks, main RL and node config
  identity stayed the same, and a synthetic vault sentinel was byte-preserved. The test used a
  separate operator configuration and did not update any working site installation.
- Local hardware inspection found Intel Iris Xe, no NVIDIA device. `real_gpu_verified=false`
  and `gpu_memory=not_measured` are intentional. CUDA/VRAM, target concurrency/responsiveness,
  other model/backend pairs and actual consumer integration remain **pending**.

### Final local gates on the committed implementation

- `python -m pytest -q tests --tb=short -r s`: **354 passed, 2 skipped**, 351.69s.
  Skips: `test_connection_container.py` requires KATAGO_RUN_CONTAINER plus prepared Linux wheelhouse;
  `test_connection_real_ssh.py` requires KATAGO_RUN_REAL_SSH plus a local Docker Linux daemon.
  Neither was represented as a new real container/SSH pass.
- `python tools/generate_protocol.py --check` and `python tools/generate_pairing.py --check`: pass.
- `python -m ruff check .`, `python -m ruff format --check .`, `git diff --check`: pass.
- Explicit synthetic smoke: pass; also passed from the final locally built wheel in an isolated
  target directory with `python -I`. This is not the real engine evidence above.
- `python -m build --no-isolation`, `python tools/review_artifacts.py`: pass. Source/wheel exclude
  weights, executables, local config/vault, caches and non-fixture private keys. The new legacy
  schema fixture and sanitized evidence are included in source; packaged generated contract
  copies and pins match. Extracted-source protocol/package checks: **25 passed**.
- The build snapshot precedes this final verification record, which changes documentation only.
  Runtime code is the actual tested commit 3075dfa; no version/package was published.
- Final primary-agent review covered qualification failure cleanup, identity/path projection,
  forged policy booleans, same-RL/changed-HumanSL generation, per-position output validation,
  cancel ACK vs terminal permits, checked activation and artifact overwrite protection.

### Short search completion grace (2026-12-03)

An actual CPU search with native `maxTime=10` finished normally at 10.438s, after the
previous node watchdog deadline of 10.25s. The bridge now allows two seconds beyond
the total per-position budget for the final inference and serialization. Native search
parameters, requested/accepted/observed budgets, leases and cancellation authority are
unchanged. This is a soft search limit with bounded completion grace, not an exact
end-to-end response deadline. Protocol and pairing schemas/pins remain unchanged.

| Criterion | Owner | Test/evidence | Status |
| --- | --- | --- | --- |
| WD-01: natural final after the native time limit preserves actual visits and budget | `engine.Engine._deadline` | `test_time_limited_final_keeps_actual_visits_and_native_budget`, single/multiple positions; both failed with `timeout` before the fix and pass after it | pass |
| WD-02: timeout still targets only its request; cancellation stays authoritative | Engine lifecycle | `test_timeout_is_targeted_and_engine_reusable`, existing late-final/lease/cancel tests; 37 engine/resources/agent checks pass | pass |
| WD-03: real CPU returns normal HumanSL results at a 10s limit | Engine bridge | Synthetic 9x9: 10.250s/9 visits; 19x19: 10.609s/8 visits; both `completed`, valid humanPolicy, empty active-query set; [sanitized evidence](evidence/time-limit-cpu-20261203.json) | pass for this CPU/model pair |

Real checks used KataGo 1.16.5 and the RL/HumanSL digests already recorded in the
[bundle handoff](bot-model-handoff.md), profile `rank_10k`, `conservativePass=true`,
`maxVisits=64`, `maxTime=10`. These measurements are observations, not throughput or
universal hardware guarantees. Both requests used the real shared Engine bridge and
synthetic positions with one black stone at D4; the process closed normally afterwards.

Verification: `python -m pytest -q tests` — **356 passed, 2 skipped**, 425.95s; the two
opt-in container/real-SSH checks remain skipped. Ruff check/format, both generated-contract
checks, synthetic CLI smoke, `python -m build --no-isolation`, artifact review and
`git diff --check` passed. The package check preceded this documentation-only evidence
record. Independent code review found no critical or important issues.

GPU, long multi-position workloads and the 300s time-bound device gate were not rerun by
this fix. No public version, push, publication or production deployment is part of it.
