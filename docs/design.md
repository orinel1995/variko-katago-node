# Standalone KataGo node design

Status: local implementation in progress. Design ID: `NODE-A1`. Created: 2026-11-28.

## Purpose and delivery order

Build an independent execution agent first, while the application is developed separately.
The public protocol and synthetic coordinator make node development and real-machine testing
possible without an application checkout. A subsequent application integration consumes a pinned
node release and protocol version. There is no intermediate private copy of the node to maintain.

The initial implementation uses the JSON Analysis Engine. The conformance baseline is
[KataGo v1.16.5](https://github.com/lightvector/KataGo/blob/v1.16.5/docs/Analysis_Engine.md).
Protocol versions and engine versions are separate. Changes in upstream capabilities require an
explicit catalogue update; support for arbitrary future commands is not implied.
Optional HumanSL uses this same Analysis Engine with an additional model; GTP and game sessions
remain outside this delivery. See [the qualified bundle contract](../protocol/v1/model-bundles.md).

## Components and boundaries

| Component | Owns | Does not own |
| --- | --- | --- |
| Protocol | Versioned messages, capabilities, errors, identity and result metadata | Application authorization or GPU allocation |
| Agent connection | Outbound authentication, work admission signals, heartbeats and reconnection | A durable application queue |
| Engine bridge | One warm process, correlated input/output, progressive results, finalization and cancellation | Account scheduling or application result persistence |
| Resource controller | Local profiles, total concurrency and budgets, pause and admission | Changes to position, rules, komi, or requested operation semantics |
| Execution watchdog | Leases, orphan cleanup, engine failure handling and shutdown | Authority to revive superseded requests |
| Reference coordinator | Synthetic protocol scenarios and fault injection | Production account/permission/provider logic |

Initially one configured engine and model set serve a node. A human model may be part of that
set. Concurrent requests share the engine instead of starting a model process for each user.
Any future additional engines must remain subject to the same machine-level resource controller.
The loaded bundle is qualified from verified artifact hashes, matching roles/headers/introspection
and a bounded HumanSL startup probe on a reserved shared permit. Effective HumanSL capabilities
intersect qualification with operator permission; rank is a request parameter. Replacing the
engine invalidates every bound session before requalification and new admission, even when the
main RL artifact is unchanged. The manifest contains no raw model paths.

## Public protocol

The first implementation task publishes machine-readable schemas and synthetic fixtures for:

- Node identity, protocol negotiation, capabilities, and engine/model readiness.
- Session generations, heartbeat, work availability, assignment, acceptance, and rejection.
- Analysis requests with immutable semantic input and a desired compute budget.
- Progress, final results, warnings, errors, cancellation, and confirmed termination.
- Execution lease renewal, expiry, and reconciliation after a connection loss.

Requests contain only the information needed by the operation: starting stones, real move history,
side to move, board size, rules, komi, and semantic search options. No account profile, application
database ID, comments, player names, or private endpoint needs to be included.
Request and attempt identifiers are opaque execution identities, not user authority.

The protocol records three different quantities: requested budget, accepted budget, and observed
work. Accepted work can be lower than requested due to a local profile. Requested operations,
position semantics, model requirements, and required output fields cannot be silently substituted.
Unsupported work is rejected. Partial or interrupted work has an explicit termination reason.

The engine catalogue covers every documented command and analysis field of the baseline version.
Commands are classified as analysis, introspection, local/operator maintenance, or unsupported
with a reason. Global maintenance commands are not ordinary request-scoped operations.
Resource-related engine overrides cannot bypass the local resource controller.

## Work admission and resource control

The coordinator orders work and determines whether a caller may use a node. The node announces
that it can accept work, then validates each assignment against its current capabilities and
local profile. It may accept with a reduced budget or reject it. It does not accumulate a long
independent backlog. Readiness is an admission signal, not a disclosure of GPU allocation settings.

Concurrency, search threads, inference batches, memory configuration, maximum budgets, and any
idle intervals are local settings. No exact hardware percentage or desktop latency is promised.
Profiles are calibrated by comparing one and two searches and ordinary interactive use of the PC.
Changing a profile affects future admission. A local pause stops current requests with an explicit
reason and prevents new assignments. It does not report interrupted work as completed.

The accepted `maxTime` is passed unchanged to KataGo for each analyzed position. KataGo can
finish its last inference after that limit. The node watchdog therefore waits for
`maxTime * position_count + 2 seconds` before targeted timeout cancellation. This bounded
completion grace does not increase the native search budget or the reported accepted budget.
Normal final responses retain their actual visit counts, including counts below `maxVisits`.
Cancellation, lease expiry and connection fencing remain authoritative during this grace;
a result arriving after cancellation cannot turn that attempt into a completed attempt.

## Execution state and cancellation

A request moves through accepted, running, cancelling, and a terminal state: completed, cancelled,
failed, or interrupted. An assignment may be rejected before acceptance. Every event belongs to
one request attempt and connection generation; progressive events have an ordering identity.

Cancellation immediately prevents the request from becoming current again. The engine's receipt
of `terminate` is not sufficient to release the execution permit: the bridge waits for the target
request's terminal output or confirms engine failure/termination. Cancelling one request must
preserve other requests in a healthy shared engine. An engine-wide restart is failure recovery,
not the normal implementation of request cancellation or timeout.
Once the engine confirms a terminal outcome, the agent releases the permit before sending the
terminal event and updated availability. This lets the coordinator reuse the slot between heartbeats.

The coordinator controls supersession and request authority. The node enforces its assigned lease
and cancels orphaned work. A network partition cannot guarantee instantaneous physical termination;
the watchdog provides local cleanup, and generations prevent stale work from regaining authority.
The design does not promise restoration of an interrupted MCTS search tree.

## Connection, SSH, and shutdown

The node opens the connection. Direct connections are available over an appropriately protected
network; a home machine can initiate SSH local forwarding to reach a private coordinator endpoint.
SSH authenticates the tunnel, while a separate application credential binds the node identity.
Credentials, model paths, engine arguments, and SSH destinations are local configuration, not
request-controlled values. Server authentication must be verified.

The connection supervisor uses bounded backoff and reauthentication. A new session invalidates
the old session. Connection health, engine readiness, busy state, and local pause are distinct.
An execution lease is distinct from the connection heartbeat. Initial test defaults are a
10-second heartbeat and a 30-second lease, both configurable and covered by fault tests.

Shutdown stops admission, cancels active work, closes the connection, terminates the owned process
tree when needed, and releases readers, timers, and subprocess resources. The same cleanup applies
to startup failure, reader loss, model failure, lease expiry, and supervisor restart.

## Compatibility, packaging, and validation

The public repository owns the protocol schemas and reusable conformance corpus. Application
consumers pin a version or generated snapshot with an integrity check. They do not maintain a
second editable protocol implementation. Node, protocol, engine, model, and image identities are
reported separately in reproducible test evidence.

The planned package is `variko_katago_node`, with a Python 3.12 baseline and MIT source license.
Machine-specific engine and model files remain outside Git. Third-party redistribution choices
are recorded in [the decision register](decisions.md) before release publication.

The first GPU target is Windows 11 with an RTX 3060 and 12 GB GDDR6. Its container deployment
uses Docker Desktop with WSL 2, following [the target preparation guide](windows-gpu.md).
Hardware and driver readiness must be verified on that machine; development on a different
computer does not supply real-GPU evidence.

Fast tests use fake processes, fake time, and a loopback coordinator. Real engine and GPU tests are
explicit opt-in acceptance checks on the target PC. Public CI does not run untrusted contributions
on a privileged home GPU runner. Synthetic fixtures contain no actual user games or credentials.

The required `check --smoke` command is an explicitly synthetic coordinator/agent/fake-engine
loopback run. `check --real-engine --config local/node.toml` is the separate opt-in path and
requires an actual engine/model configuration. A real check cannot silently become a simulation.

## Self-service host setup (NODE-T08)

The [setup extension](setup-wizard-requirements.md) adds a host Windows launcher, device discovery,
console wizard, atomic local settings writer and read-only doctor. They reuse `config.py`,
`resources.Policy`, and the reference/real checkers. Discovery distinguishes host observations
from container visibility and never installs system prerequisites. Credentials stay in separate
protected files. Normal run is noninteractive; setup/reconfiguration and real calibration require
explicit operator commands. Docker bootstrap runs on the host before a Python container exists.

## Integration acceptance (unchanged)

Standalone acceptance proves protocol conformance, execution, budgets, cancellation, cleanup,
and connection recovery. Application integration separately proves account authorization,
latest-request selection, provider routing, baseline CPU fallback, and user-interface lifecycle.
Standalone success does not mark those integration criteria complete.
