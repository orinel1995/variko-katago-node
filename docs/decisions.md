# Decisions and target environment

Status: locally implemented; device/release decisions pending. Decision register ID: `NODE-D1`. Created: 2026-11-28.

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
