# Target-machine acceptance, NODE-T06 and SETUP-12

Pending: no real CPU/KataGo, RTX 3060, CUDA, Docker image, SSH endpoint or host reboot has been
tested in this development session. Perform these steps on the Windows 11/RTX 3060/12 GB PC.
Use synthetic positions and an isolated SSH endpoint; no production connection is required.

## Record actual prerequisites

Run in PowerShell and retain a sanitized record in local `artifacts/` (never publish credentials):

```powershell
.\setup.cmd -Doctor -Json
nvidia-smi.exe --query-gpu=name,memory.total,driver_version --format=csv
wsl.exe --status
wsl.exe --version
docker version
docker info --format '{{.OSType}} {{.KernelVersion}}'
```

Install missing prerequisites manually using [the preparation guide](windows-gpu.md), reboot when
required and repeat. Docker Desktop must use Linux containers and WSL 2 for Windows NVIDIA GPU
passthrough. Record a container image digest before the separately authorized GPU smoke:

```powershell
docker run --rm --gpus all nvcr.io/nvidia/k8s/cuda-sample:nbody nbody -gpu -benchmark
docker image inspect nvcr.io/nvidia/k8s/cuda-sample:nbody --format '{{.Id}}'
```

This upstream container smoke is opt-in, may download an image, and is not a KataGo check. The
container runtime version must match the measured NVIDIA driver. Do not install a Linux display
driver inside WSL. Record engine version, backend, executable/model/config SHA-256, Python/node/
protocol versions and image digest separately. Select redistribution permissions before release.

## Install and configure without Codex

Follow [operator guide](operator-guide.md) from a fresh extracted source distribution. Run
`.\setup.cmd -Cpu` for synthetic setup, then `.\setup.cmd -Reconfigure` for the GPU path. Record
whether prerequisite guidance and rerun-after-reboot worked, both CMD and PowerShell, including
a path with spaces/Cyrillic. No host Python is required for this Docker bootstrap path.

In another terminal after a successful build:

```powershell
docker run --rm --mount "type=bind,source=$PWD,target=/workspace" variko-katago-node:local check --smoke
docker run --rm --gpus all --mount "type=bind,source=$PWD,target=/workspace" variko-katago-node:local doctor --json --config /workspace/local/node.toml
```

Supply the reviewed Linux KataGo v1.16.5 binary and model under `local/runtime/`, with compatible
runtime libraries; no binary/model is inside the generic image. Use two separate saved candidates:
`local/cpu.toml` with a CPU binary/config and `local/gpu.toml` with the CUDA binary/config. Use
`deploy/node.example.toml` as structure only; replace its all-zero model hash. Do not change semantic
queries to hide an unsupported model or rules warning.

## Real execution and fault scenarios

```powershell
docker run --rm --mount "type=bind,source=$PWD,target=/workspace" variko-katago-node:local check --real-engine --config /workspace/local/cpu.toml --scenario device
docker run --rm --gpus all --mount "type=bind,source=$PWD,target=/workspace" variko-katago-node:local check --real-engine --config /workspace/local/gpu.toml --scenario device
```

The `device` scenario needs a configured local ceiling of at least two positions; it does not
raise it. It records single first-result/total latency, single observed visits, two-request time,
RSS, targeted cancel, lease expiry, pause rejection, disconnect/reconnect, owned engine process
loss/restart and final permit count. It sends only synthetic positions to an actual loopback peer.
Engine identity/model hashes come from the real path; a synthetic engine identity is rejected.
`real_gpu_verified` remains false because software results alone do not establish physical backend
use. Correlate the run with host/container `nvidia-smi` observations and the actual selected binary.
An extremely fast search may complete before cancel/lease expiry; that is reported as completed
and `lease_check=not_exercised` for a completed lease probe. The expiry probe now uses a fresh
19x19 position, within the same configured limits. `engine_rss_scope=process_tree_sum` includes
the AppImage wrapper and descendants; `engine_rss_complete` marks a complete readable snapshot.
Summed RSS may count shared pages more than once and does not measure VRAM.
A search finishing before the requested stop is not evidence of stopping active work.
Increase the operator-approved capped workload and
repeat until an active target is cancelled while its neighbour completes and expiry stops work.

For each CPU/GPU profile record engine/model hashes and accepted settings. Compare background,
normal and full as starting points. Record one/two-search visits per elapsed second, first-result
latency, host RAM, GPU VRAM and ordinary desktop responsiveness. Use `nvidia-smi` during the real
run to observe VRAM. Type, browse, move windows and watch video on the target while testing;
record subjective lag and chosen limits. Do not infer a percentage GPU allocation from names.
Adjust and save limits explicitly, then rerun. Preserve requested/accepted/observed distinctions.

## SSH and restart (isolated endpoint only)

Run the installed reference peer on an isolated SSH test host, loopback by default:

```powershell
variko-katago-node reference --port 8765 --scenario acceptance
```

Verify the SSH host key using an independent trusted channel and create a restricted test
forwarding identity. Do not use production/admin credentials. On the Windows host:

```powershell
powershell.exe -NoProfile -File deploy/windows/ssh-supervisor.ps1 -HostName <isolated-test-host> -UserName <test-user> -IdentityFile <test-key-path> -KnownHosts <verified-known-hosts-path> -LocalPort 8765 -RemotePort 8765
```

The supervisor enforces host verification, local-loopback forwarding, liveness checks and capped
backoff. Configure node enrollment separately for `ws://127.0.0.1:8765` using the documented
synthetic reference token **only on this isolated test peer**. For native Windows CPU acceptance
the agent reaches that tunnel directly. For Linux containers, Windows-host loopback is a different
network namespace: use explicitly enabled Docker Desktop host networking and verify reachability,
or a separately protected reachable WSS endpoint. Never bind the tunnel publicly or disable TLS/
host verification to make the test pass. A raw `host.docker.internal` ws endpoint is rejected.

The reference acceptance scenario waits up to 120 seconds for enrollment, submits two synthetic
requests, cancels one, expires a lease, forces a disconnect and waits for replacement work to
complete after reconnect. It prints sanitized outcomes and exits. Fast searches that complete
before cancellation/expiry are reported truthfully; increase only operator-approved caps and
repeat as necessary. Capture request/attempt/session identities and terminal reasons, without
payloads/secrets. Do not infer successful forwarding from an SSH process alone.

Stop/restart the tunnel during active work; verify old authority is fenced, resources stop locally,
and reconnect starts a new session. Pause/resume and stop the agent using the operator commands;
restart engine, agent, Docker service and the Windows host. Verify no old result/attempt becomes
current. Use compose `restart: unless-stopped` or an operator-created Task Scheduler task with
bounded restart delay and whole-task-tree stop. No task/service is installed by source development.

## Evidence to add

Add sanitized records for NODE-03 real transcript, NODE-13/14/15 and SETUP-12: actual source/artifact
digest, commands, timestamps, driver/WSL/Docker/CUDA/backend, node/protocol/engine/model identities,
caps, observed visits, terminal reasons, latency/throughput/RAM/VRAM, desktop observations,
disconnect/restart outcomes and unresolved issues. Keep real deployment values outside public
Git. NODE-18 remains separate future application integration after a pinned public release.
