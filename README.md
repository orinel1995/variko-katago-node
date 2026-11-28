# Variko KataGo Node

A standalone compute agent for KataGo analysis. The agent connects to a coordinator, executes
analysis requests, streams results, and applies resource limits configured by the machine owner.

**Status: locally implemented and synthetically verified; device acceptance pending.** The Python
agent, shared subprocess bridge, resource policy, reference coordinator, CLI, host bootstrap,
setup wizard and read-only doctor are implemented. No real CPU/GPU/container/SSH run is claimed.

Node **0.2.0** adds a pinned first-install KataGo/model download, short mandatory real check,
optional comparative calibration and independent browser-confirmed site bindings. Pairing protocol
**1.0.0** lives in [protocol/pairing/v1](protocol/pairing/v1/README.md); compute protocol stays 1.0.0.
Several bindings share one engine/model and one resource ceiling. Real Variko integration is pending.

The first delivery is independent of the Variko application. A local reference coordinator
exercises the public protocol; application integration remains a separate future gate (NODE-18).
CPU and GPU deployments use the same agent implementation.

Start on Windows without host Python: run `.\setup.cmd` from the full source distribution.
Use `.\setup.cmd -Doctor -Json` for read-only prerequisite checks, or `-Cpu` for CPU/synthetic
onboarding. Missing Docker/WSL/driver prerequisites produce instructions; nothing installs silently.
Follow the [self-service operator guide](docs/operator-guide.md).

Normal setup downloads the pinned baseline (KataGo 1.16.5 + b18 model) from upstream as an explicit
part of installation. It does not require full calibration. At completion it always prints how to
start normal run and full tuning later. `setup --manual` retains the advanced existing-file path.
No general model pool/engine-update manager is implemented; those remain separate requirements.

```text
variko-katago-node setup --site https://site.example.test
variko-katago-node bindings list
variko-katago-node bindings add --site https://site.example.test
variko-katago-node bindings revoke 1 --offline
variko-katago-node run
variko-katago-node calibrate
```

Replace the synthetic site address with your operator-selected site. The browser owns login and
approval; the node never receives site passwords/cookies/account identity. The URL/code is shown
for manual opening. Approved enrollment is not reported as execution verification until a matching
site-issued compute result and receipt succeed; missing APIs have an explicit pending stage.
See [integration handoff](docs/pairing-handoff.md) for commands, schemas and remaining site work.

For local Python development:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.lock
.\.venv\Scripts\python -m pip install --no-build-isolation -e .
.\.venv\Scripts\python -m pytest -q tests
.\.venv\Scripts\python -m variko_katago_node check --smoke
```

Smoke uses an explicitly synthetic subprocess and loopback WebSocket. For real KataGo use
`check --real-engine --config local/node.toml`; `--scenario device` adds fault/restart measurements.
Real checks require operator-selected engine/model files and their SHA-256, with no fake fallback.

## Documentation

- [Development launch and context handoff](docs/development-handoff.md)
- [Design and ownership](docs/design.md)
- [Implementation plan](docs/implementation-plan.md)
- [Acceptance criteria and evidence](docs/acceptance.md)
- [Decisions and environment requirements](docs/decisions.md)
- [Windows 11 GPU preparation and acceptance](docs/windows-gpu.md)
- [Self-service setup requirements](docs/setup-wizard-requirements.md)
- [Install, configure, doctor, start/stop/pause](docs/operator-guide.md)
- [Executable target-machine acceptance](docs/device-acceptance.md)
- [Packaging, licenses and consumer pins](docs/distribution.md)
- [Protocol 1.0.0 and corpus](protocol/README.md)

## Implemented local capabilities

- A persistent KataGo analysis process shared by concurrent requests.
- Progressive results, final results, targeted cancellation, and truthful execution metadata.
- Local resource profiles, admission control, pause, and an execution watchdog.
- An outbound connection with reconnection and session fencing.
- Optional SSH transport initiated by the compute machine; no static home IP is required.
- A synthetic coordinator and conformance tests that require neither a production service nor a GPU.

Account permissions, provider selection, and application queues belong to the coordinator.
The agent does not require application source code or database credentials.

## License and distribution

The source is licensed under [MIT](LICENSE). KataGo binaries and model weights are not included.
Their distribution and attribution requirements will be recorded before release artifacts are
published.

The first real GPU target is Windows 11 with an NVIDIA GeForce RTX 3060 and 12 GB GDDR6.
Docker is not installed on that target yet. The intended container deployment uses Docker Desktop
with its WSL 2 backend; setup and device acceptance remain separate from protocol development.
