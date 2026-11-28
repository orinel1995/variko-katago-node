# Node acceptance and evidence

Status: local checks passed; real device/release/integration gates pending. Ledger ID: `NODE-E1`.
Design: [NODE-A1](design.md). Plan: [NODE-P1](implementation-plan.md).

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
| NODE-13 | Actual CPU/GPU models execute through the same agent | Deployment/engine | Target-PC commands, engine/model hashes, streaming and final outputs | pending: no actual KataGo/CPU/GPU on this workstation |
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
| SETUP-12 | Published operator/device instructions and executable scenarios | Pending: fresh operator on Windows/NVIDIA target |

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
