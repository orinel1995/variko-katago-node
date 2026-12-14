# Install, configure and operate without a coding assistant

This source distribution contains the agent, protocol corpus, host launcher and synthetic checks.
It contains no KataGo binary, model, enrollment credential or production address. First validated
device target: Windows 11/NVIDIA; actual target acceptance is still pending. All initial resource
profiles are uncalibrated. MIT applies to project source; see [distribution policy](distribution.md).

## Node 0.2.0 normal path

The normal console setup now downloads the pinned baseline and performs a short real-engine
analysis; no full tuning is required. For a new installation run `setup.cmd` (GPU) or
`setup.cmd -Cpu`. CPU/GPU images are named `variko-katago-node:cpu` / `:gpu`. Initial downloads
are an explicit part of setup, not a system software installation. GPU recipe/actual hardware
acceptance remains pending; the recipe supplies CUDA/cuDNN libraries but is not measured evidence.

Baseline downloads identify the application with `User-Agent: variko-katago-node/<version>`.
The public model server rejected Python's generic default client with HTTP 403; the explicit
application identity was checked against the actual pinned file, including its SHA-256.
Setup emits `artifact: engine` / `artifact: model` progress. Download failures retain the stable
`download_failed` code and add allowlisted `details` (reason, optional HTTP status and artifact),
with a specific remedy. HTTP/DNS/TLS/timeout errors do not expose raw exception text, response
bodies, URL queries or credentials. Network operations use a 30-second socket timeout; the whole
download may take longer. Rerun setup after resolving the error; verified artifacts are reused,
partial files are cleaned up, and an existing configuration is not replaced before a real check.

The pinned Linux CUDA executable is a type-2 AppImage even though its filename is `katago`.
The shared `EngineConfig.command()` owner recognizes the ELF/AppImage header and inserts
`--appimage-extract-and-run` before `analysis`. The AppImage runtime extracts to its temporary
directory, runs its bundled entry point and cleans up after exit. No FUSE installation, mount
device or privileged Docker capability is required. Plain ELF and Windows executables keep their
normal arguments. The extraction directory needs writable temporary space inside the container.
See [AppImage's Docker guidance](https://docs.appimage.org/user-guide/troubleshooting/fuse.html#fuse-and-docker).

Startup failures keep `engine_startup_failed` and add allowlisted reason/startup_action/exit_code
details. FUSE failures, timeout and spawn errors have specific recommendations. A bounded transient
startup stderr tail recognizes fixed FUSE phrases; raw logs, paths, response bodies and credentials
are never returned in diagnostics. The normal process tree owner also owns AppImage children.

Native CLI equivalents: `variko-katago-node setup [--site https://site.example.test]`,
`setup --manual` for the older advanced path, and `setup --yes` for explicit noninteractive managed
installation. Existing candidate import `setup --from-config ... --yes` remains available.

After the short check, optionally enter a site origin. The wizard creates a private resumable
registration request, opens/shows the confirmation URL/code, and waits for explicit browser approval
in the desired site's account. No website password/session/cookie/user identity is requested or
saved locally. Each additional account uses another `bindings add` invocation/browser approval.
The browser must be logged into the intended account; the node cannot infer which account it is.

```text
variko-katago-node bindings add --site https://site.example.test
variko-katago-node bindings add --resume <request-id>
variko-katago-node bindings list
variko-katago-node bindings verify <number>
variko-katago-node bindings revoke <number> --offline
variko-katago-node bindings cancel <request-id>
```

Missing site API/engine/coordinator/verification receipt is a distinct pending stage (CLI exit 3),
not verified success. Site denial/expiry/cancel/revoke returns 2. `bindings list` shows only number,
site, UTC date and technical status. Local revoke persists before networking and works offline;
the running node notices it, rejects new assignments and targets that binding's work. Acknowledged
intent does not release slots early. Notification is retried with bounded backoff when possible;
permanent notification auth denial ends retries while local prohibition remains effective.

Setup/verify checks close their temporary process. After verified enrollment, `run` stays connected
and automatically loads all non-revoked bindings through one engine/resource owner. If it is
already running, `bindings add` uses that owner rather than loading another model. Real checks and
calibration require that the normal process be stopped; an execution lock prevents accidental
duplicate loading for the same installation. Use one state directory, not one per account.

The completion screen always prints full tuning. Native: `variko-katago-node calibrate --config
local/node.toml`; add `--apply` to save the measured recommendation. Windows: `setup.cmd -Calibrate`
then `-Calibrate -Apply`. It compares bounded thread/batch candidates within the configured total
concurrency, preserves the old cfg/config on failure/cancel, and does not reset site bindings.
Throughput is measured; desktop responsiveness still requires operator assessment on the target.
Each candidate keeps one engine/model loaded for one warm-up batch and three measured batches
over deterministic 19x19 positions. Warm-up visits are separate from measured visits; total visits
include both. Throughput is measured visits divided by summed measured elapsed time. Limits and
concurrency are unchanged, with the existing 120-second calibration bound. RSS is sampled across
the process tree, including AppImage children, with scope/count/completeness; it is not GPU VRAM.

Host management: `setup.cmd -Manage`, `-Bindings add -Site https://site.example.test`,
`-Bindings list`, `-Bindings revoke -Number 1 -Offline`; add `-Cpu` for the CPU image.
The Windows helper can open a public browser URL emitted by the container; it receives no request
secret or binding credential. Always keep the manual URL/code fallback available.

See [pairing handoff](pairing-handoff.md) and the [public API](../protocol/pairing/v1/README.md).
The older manual operator path below is retained as the `setup --manual` alternative.

## Windows host bootstrap (no host Python required)

The current first-launch sequence, including site-free real checks and exact PowerShell/Git Bash
commands, is in [README](../README.md#развёртка).
Git Bash uses `./setup.sh`, which calls the same PowerShell bootstrap directly and supports
repository paths containing spaces. All Windows switches apply unchanged. `-Doctor` prints
human-readable commands for both shells; add `-Json` for the structured report. Host JSON keeps
`recommendations` and adds `remedies` (code, commands, admin requirement, notes, official source)
and `rerun`. Missing Docker with WinGet, missing WinGet, stopped daemon, Windows-container mode,
WSL setup/backend and unavailable NVIDIA telemetry have distinct recommendations. Commands are
displayed only; the operator runs them and accepts installer/UAC prompts. WSL installation needs
an administrator terminal and may require a restart. A missing `nvidia-smi` does not identify
which driver should be installed.

A successful host check explicitly says `Host prerequisite check passed` and returns `next_steps`
for the selected CPU/GPU image: an explicit `docker.exe build ...` and the matching setup launcher
for each shell. Missing prerequisites return an empty list. Doctor never runs those commands.
The launcher only auto-builds an absent image tag; a repository update does not replace an existing
image. Follow [README update instructions](../README.md#обновление-узла):
stop an active node, pull fast-forward changes, rebuild the image, smoke/real-check, then create a
new normal-run container. Bind-mounted `local/` persists. A container restart uses its old image.

1. Extract the **whole source distribution** to a local directory. In Command Prompt, Windows
   Terminal or PowerShell run `setup.cmd` (PowerShell: `.\setup.cmd`). Spaces and Cyrillic paths
   are covered by fixture tests. Avoid paths containing shell metacharacters such as `%`/`!`.
2. To inspect without changing anything: `.\setup.cmd -Doctor -Json`. Missing Docker, a stopped
   daemon, Windows-container mode, missing WSL 2 and missing NVIDIA telemetry have specific remedies.
   For CPU/synthetic onboarding use `.\setup.cmd -Cpu`. No host Python is needed on this path.
3. Install/update prerequisites **yourself** using the linked official guides in
   [Windows preparation](windows-gpu.md); rerun the same command after any required reboot.
   Bootstrap never installs drivers, WSL, Docker or changes virtualization settings.
4. Once Docker is available, the launcher asks before building a local Python runtime image. This
   explicit operation downloads the base image and Python dependencies. No engine/model is fetched.
   Container build/run is unverified here. A release needs a reviewed base-image digest first.
5. The console wizard runs in that image and writes `local/node.toml` on the host. Host facts and
   container facts are displayed separately; neither is a successful real KataGo check. `local/`
   is protected for the current Windows user before container enrollment writes credentials.

The remaining prompts/file paths in this section describe **`setup --manual`** (`setup.cmd -Manual`
or `setup.sh -Manual`), not the managed baseline installation above.
For initial **offline manual** setup select `normal`, `local`, blank executable, confirm `yes`, then
`smoke`. This produces usable synthetic local testing with no coordinator and no real-GPU claim.
Cancel, EOF or failure before confirmation leaves an existing configuration unchanged. Rerun with
`.\setup.cmd -Reconfigure` to change an existing configuration. Existing settings default to `keep`.

For real work, obtain an operator-selected **KataGo v1.16.5** binary for the intended OS/backend,
its required runtime libraries, and a compatible model from trusted upstream distribution sources.
For Linux containers the engine must be a Linux binary. Place them in `local/runtime/`. Check
upstream licenses and published hashes before using them; the project does not select or bundle
a model. Start with the supplied `deploy/analysis-cpu.cfg` or `analysis-gpu.cfg`. During setup enter
container paths such as `/workspace/local/runtime/katago`, the selected `.cfg`, model path and
expected SHA-256. A mismatched hash fails real checks. For human-model work use a noninteractive
candidate with `human_model`, `human_model_sha256`, operator-permitted overrides and capabilities.

CUDA engine runtime libraries must match the measured host driver. The default Python image does
not provide arbitrary CUDA/cuDNN libraries: supply an operator-reviewed runtime image via the
Dockerfile `PYTHON_IMAGE` build argument or an appropriately linked CPU/CUDA binary. Record all
digests. Run `doctor` inside the explicitly started GPU container to observe visibility; only
`check --real-engine` plus device evidence can establish real execution. Follow the acceptance
steps below before leaving the node unattended.

Enrollment is optional. Choose `coordinator`, provide `wss://...` (or loopback `ws://...` through a
verified local SSH tunnel) and enter the credential at the hidden prompt. It is stored in a separate
private file, never in TOML, command arguments or diagnostics. Windows uses an owner-only DACL;
POSIX uses mode 0600. Prior credential files are retained for rollback and should be removed by
the operator only after retiring the corresponding `.bak` configuration. Never commit `local/`.

## Registration stops before opening the browser

The machine's first POST to `/api/node-pairing/v1/requests` is anonymous. Browser login and
account permissions are evaluated on the subsequent confirmation page. A site session in an
already open browser is not sent by the launcher or container.

For `registration_api_pending`, inspect `operation`, `details.http_status` and the allowlisted
`details.server_error_code`. HTTP 403 / `pairing_unavailable` means the site rejected the request
through an availability gate: ask its operator to check pairing/provisioning configuration.
The response alone does not identify which deployment setting is missing. An ordinary 401/403
at `registration_create` instead calls for checking anonymous API access/CSRF policy. With
`https_required` despite an HTTPS URL, the operator should check reverse-proxy HTTPS recognition.
Do not transfer browser cookies or passwords to the node.

After the site is ready, rerun `-Bindings add -Site https://site.example.test`, replacing the
example origin, or use `-Bindings add -Resume REQUEST_ID` before expiry. In PowerShell prefix
with `.\setup.cmd`, in Git Bash with `./setup.sh`. A standalone `setup` can return
`reconfigure_required` because the saved configuration already exists; it does not repair site
availability. Keep existing engine/model settings, calibration and bindings.

## Retry an existing grant after a transport fix

The compact read-only status command is `./setup.sh -ConnectionStatus` in Git Bash or
`.\setup.cmd -ConnectionStatus` in PowerShell. It checks the installed image package against
the mounted checkout and reports the current connection phase separately from the last site
verification outcome. See [connection diagnostics](connection-diagnostics.md) for safe codes,
example phase events and opt-in SSH/container checks. After a Git update, use
`./setup.sh -Rebuild -ConnectionStatus` to replace the existing image explicitly; `local/` is
bind-mounted and kept. A plain `-ConnectionStatus` never builds an image.

Stop the old runtime, fast-forward the repository and rebuild the selected container image.
Keep `local/`, its vault, SSH keys, calibration and installation ID. For the GPU image:

```bash
git pull --ff-only origin main
docker.exe build -f deploy/Dockerfile.gpu -t variko-katago-node:gpu .
./setup.sh -Bindings list
./setup.sh -Bindings verify -Number 2
./setup.sh -Run
```

Use the actual current record number. In PowerShell use `.\setup.cmd` instead of `./setup.sh`.
`verify` is an explicit retry: if the record is `authorization_denied`, its existing binding token
must first authenticate to HTTPS and prove the remote grant is active. The store then compares
the unchanged snapshot and rejects local revocation, terminal requests or a newer grant. Revoked
historical records stay revoked; no browser confirmation or credential replacement occurs.
Automatic supervision still stops on permanent authentication denial.

The SSH URL includes `/agent/v1` after its loopback forwarding port. It is derived at runtime,
so existing saved SSH grants need no migration. Strict SSH host-key checking
and loopback-only forwarding remain required. Real SSH connectivity is a separate operator check.
The site may retain an earlier `verification_failed` until it issues a new probe; `verify` does
not enqueue one. Leave `-Run` active while the site retries the existing grant and wait for a
fresh completed result/receipt. A pending or failed old receipt is not verified success.

## Re-enrollment after site revocation

A site may keep the same opaque binding ID for the installation/account while issuing new
credentials after fresh browser confirmation. The node validates the new binding token through
pairing 1.0.0's existing binding-state API and atomically creates a new local grant. The previous
record becomes closed history even if its cached status had not observed site revocation yet.
Installation identity, other bindings, model and resource limits are preserved. Normal running
supervision replaces only that binding's connection; another binding's work and the common
engine continue. Old results, receipts and revoke/cancel operations cannot grant old authority
or operate on the successor.

For an existing home GPU installation, wait for current jobs to finish and stop the normal node
with Ctrl+C. From the repository root, run these commands individually after each succeeds:

```text
git pull --ff-only origin main
docker.exe build -f deploy/Dockerfile.gpu -t variko-katago-node:gpu .
docker.exe run --rm variko-katago-node:gpu check --smoke
```

In Git Bash enroll again with `./setup.sh -Bindings add -Site https://site.example.test`, replacing
the example origin with the intended site. In PowerShell use `.\setup.cmd` with the same arguments.
If the previously confirmed request is still valid, `-Bindings add -Resume REQUEST_ID` can reuse
it; otherwise start a fresh request and browser confirmation. Then inspect `-Bindings list` and
start `-Run`. The fresh grant has a new local number; the old number remains revoked/denied.

Do not reset `local/` or run `-Reconfigure` for this fix. The image rebuild preserves existing
configuration, calibration, downloaded models, SSH identity and binding vault. `max_time` and
other explicitly saved limits remain as configured. The update itself uses a normal stop/start;
subsequent re-enrollment does not require restarting a running shared engine.

## Position time budgets

New installations and manual profiles have `resources.max_time = 300` seconds per position.
Visit ceilings and concurrency still distinguish the profiles. A site's 10-second-to-5-minute
control can therefore use the full range; short verification/calibration probes retain their own
small budgets. This change does not increase the budget requested by any task.

Existing configurations retain their explicitly saved ceilings. To allow the full range, stop
the node, change only `max_time` in the existing `[resources]` section of `local/node.toml` to
`300`, and start normally. Native development uses `local/dev/node.toml` instead. Keep visit,
concurrency, model and binding settings. Rebuilding the image or running setup with preserved
settings does not migrate this field; no new enrollment or calibration is needed.

The first applicable visit/time limit can end search. For example, requested `{maxVisits: 5000,
maxTime: 120}` may be accepted as `{maxVisits: 100, maxTime: 120}`; completing 100 visits sooner
is valid. Show those accepted values and actual visits; do not promise 120 seconds of compute.
The pinned [KataGo analysis configuration](https://github.com/lightvector/KataGo/blob/v1.16.5/cpp/configs/analysis_example.cfg)
documents its search-time cap. The bridge passes accepted time to each position's search.

The existing watchdog allows a bounded finalization allowance after the accepted per-position
budgets. Reaching the engine's time limit normally produces a completed result. A watchdog timeout,
lost lease, disconnect or cancellation remains distinct from successful completion. The coordinator
must renew live leases throughout long work, split batches by advertised position slots and use
an end-to-end deadline that also covers queueing and final delivery. This is compute protocol
1.0.0 behavior; schemas and pins are unchanged.

## Native Python distribution (optional alternative)

Python 3.12 is required **only for this native path**. In a local virtual environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install .
.\.venv\Scripts\variko-katago-node setup --config local/node.toml
.\.venv\Scripts\variko-katago-node doctor --json --config local/node.toml
.\.venv\Scripts\python -m variko_katago_node check --smoke
```

The wheel installs `variko-katago-node` (and alias `katago-node`); `python -m variko_katago_node`
is equivalent. A source archive includes host scripts; the wheel contains the agent and protocol.

## Normal start, pause, stop and reconfiguration

Native commands with the environment activated:

```powershell
variko-katago-node run --config local/node.toml
variko-katago-node control pause --config local/node.toml
variko-katago-node control resume --config local/node.toml
variko-katago-node control stop --config local/node.toml
variko-katago-node setup --reconfigure --config local/node.toml
variko-katago-node doctor --json --config local/node.toml
```

Normal `run` never prompts. Without configuration it exits with the setup command; redirected
stdin never opens the wizard. Local-only mode uses `check`; persistent `run` needs enrollment.
During `run` a configured `engine.declared_positions_per_second` is used as entered. When it
is unset, a short probe on the warmed engine estimates the rate of distinct one-visit positions.
The probe has a six-second sample deadline and normally runs once per engine process. The result
travels in the node's next hello and is kept in memory. It does not update the config or trigger
full performance tuning. If the healthy engine cannot complete enough samples, speed stays unknown.
Control writes a local mailbox consumed by the running agent, not a terminal engine ACK. Pause
stops admission and targets active queries; permits remain held until physical completion.
Ctrl+C and service stop use the same cleanup path. Control files and configuration belong in a
directory writable only by the node operator. Reconfiguration affects the next run; live pause
does not rewrite saved settings. Doctor never changes profiles after an environment change.

For a fresh installation or complete removal, follow [reset and cleanup](cleanup.md).
It covers server revocation, offline notifications, private state archives and native dev data.

Container commands after a successful local build:

```powershell
.\setup.cmd -Run
docker exec variko-katago-node variko-katago-node doctor --json --config /workspace/local/node.toml
docker exec variko-katago-node variko-katago-node control pause --config /workspace/local/node.toml
docker exec variko-katago-node variko-katago-node control resume --config /workspace/local/node.toml
docker stop --time 15 variko-katago-node
```

Use `-Cpu -Run` for the CPU path. `deploy/compose.yml` is an alternative service recipe; review
bind mounts, credentials, engine libraries and user permissions before `docker compose -f
deploy/compose.yml up -d`. A successful recipe build/start remains a separate device criterion.
For restart after host reboot configure Docker Desktop startup and the compose restart policy,
or a native Windows Task Scheduler job for the foreground CLI. Stop the complete task tree.

## Noninteractive configuration and explicit downloads

Prepare a JSON or TOML candidate using `deploy/node.example.toml` (replace the placeholder hash).
Use the same validator, discovery and atomic writer as the console wizard:

```powershell
variko-katago-node setup --from-config local/candidate.toml --config local/node.toml --yes
variko-katago-node setup --from-config local/candidate.toml --config local/node.toml --yes --reconfigure
```

For enrollment add `--credential-stdin` and pipe the credential from an operator-managed secret
source (do not put it in shell history). The flag explicitly reads one line; ordinary headless
startup never reads stdin. You may instead reference an existing protected `token_file` by absolute
path. Before confirmation a draft is separate from saved settings. Successful saves preserve the
previous configuration as `.bak`; interrupted temp files are removed.

Model fetch is a separate explicit command, not a setup side effect:

```powershell
variko-katago-node fetch-model --url https://example.test/operator-selected-model --sha256 <trusted-sha256> --destination local/runtime/model.bin.gz --yes
```

Replace the synthetic URL with a reviewed public HTTPS source. Size is bounded to 2 GB; incomplete
or hash-invalid downloads never replace a working artifact. There is no automatic remote telemetry.

Doctor JSON schema version 1 contains allowlisted facts, stage/error codes and remedies. It omits
private endpoints, credential paths/contents, logs and game records. It does not connect to the
coordinator, launch an engine, benchmark, download or silently update settings. `unverified`/`unknown`
are expected when tools, VRAM telemetry or the container are unavailable.

## Explicit real checks and calibration

```powershell
variko-katago-node check --real-engine --config local/node.toml
```

This starts the real engine, validates model SHA-256, introspects engine/model and sends synthetic
positions over a real loopback connection. It never falls back to the fake. Output distinguishes
requested/accepted/observed work and reasons. With two slots it tests shared execution/cancel;
with one slot isolation is explicitly untested. The `calibrate` choice in setup reuses this checker
with <=200 visits, <=3 seconds/position and a 45-second scenario bound; it never raises the local
concurrency limit or silently saves inferred tuning. It is a starting measurement, not proof of
desktop responsiveness or a GPU percentage. Complete [device acceptance](device-acceptance.md).
