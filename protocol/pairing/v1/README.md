# Device pairing protocol 1.0.0

This HTTPS protocol is separate from compute WebSocket protocol **1.0.0**, which is unchanged.
The schema, fixtures and SHA-256 pins are public and packaged under
`variko_katago_node/pairing/data/`. `tools/generate_pairing.py --check` compares both copies.
Consumers pin this version, `pins.json`, and the node artifact/commit; do not copy an editable fork.

All payloads are UTF-8 JSON, max 64 KiB, exact `version: "1.0.0"`, strict unknown-field rejection.
No login/email/name/internal user_id, password, cookie or browser session is accepted. Site origin
is operator input, HTTPS only; redirects/cookies are disabled and TLS uses system trust by default.
Reference tests explicitly trust their public synthetic localhost certificate; production has no
TLS verification bypass. Credentials never occur in URLs, browser pages or ordinary diagnostics.

Native-host development may explicitly opt into `connection.dev_local=true` using
`setup --dev-local`. This restricts every site and direct compute endpoint to numeric loopback
(`127.0.0.1`, `[::1]`), forbids SSH/remote provisioning, and allows HTTP/WS only for a cooperating
loopback API/reference harness. An HTTPS registration still requires a WSS result. It does not
disable certificate verification or override a site's HTTPS requirement. `DEBUG=True` at a site
does not activate this node policy. See [local development](../../../docs/local-development.md).
The schemas, payloads, packaged pins and compute/pairing versions are unchanged.

## HTTPS endpoints

Prefix: `/api/node-pairing/v1` on the supplied site origin.

| Method/path | Authentication | Body/response kind |
| --- | --- | --- |
| POST `/requests` | None; idempotency identity/proof in body | `create` -> `request` |
| GET `/requests/{request_id}` | Bearer request secret | `request` |
| GET `/requests/{request_id}/result` | Bearer request secret | approved `result` |
| POST `/requests/{request_id}/ack` | Bearer request secret | `ack` -> `ack` |
| DELETE `/requests/{request_id}` | Bearer request secret | `request` (cancelled) |
| GET `/bindings/{binding_id}` | Separate binding bearer token | `binding_state` |
| DELETE `/bindings/{binding_id}` | Separate binding bearer token | `binding_state` (revoked) |

The node generates a random request ID and 256-bit random request secret, atomically persists
them before POST, and sends only SHA-256(secret) in `create`. Repeated POST with the same ID and
identical create body must return the same request; changed proof/body is a conflict. The server
stores the proof and authenticates polling/result/ack/cancel by constant-time comparison with the
hash of the bearer secret. The public confirmation code/URL/request ID cannot retrieve credentials.

`request` includes public confirmation URL/code, expires_at (UTC epoch), polling interval and state.
The confirmation URL must have the same HTTPS origin. The node opens it, always prints a manual
link/code, and retains its request secret. In the browser the **site** authenticates the user,
shows the device and requires explicit confirmation. The account identity and permissions are
chosen exclusively by the site. Do not return them to the node. Each new binding needs new approval,
including re-registration after revocation. A second account does not overwrite the first.

States: pending -> approved/denied/expired/cancelled. `slow_down` increases delay. Client polling
has a one-second default floor, obeys slower server intervals, caps backoff at 30s, caps a run at
180 polls and a request at at most 600s. Temporary network loss keeps the request resumable. No
poll after local deadline; Ctrl+C pauses with resume identity, explicit cancel persists cancellation.
Resume reuses the ID/secret/create body; recreate/result/ack must be idempotent across lost replies.
Terminal requests cannot be resumed into new authority. The server must expire unclaimed grants
and make cancellation revoke an already allocated grant. An ack means durable local receipt only.

## Binding result and execution verification

`result` has an opaque binding_id, creation timestamp, connection settings and two independent
credentials: compute_token for the coordinator and binding_token for status/revocation. Result
retrieval is replayable by its request secret until expiry; replay must not allocate another binding.
No executable/model path, private SSH key or application account field may be returned.

If a site reuses an opaque binding_id after revocation, re-enrollment still requires a new
browser-confirmed request and **both new credentials**. Local status can still be active if the
node has not observed site revocation. For a reused ID the client first validates the new binding
token through the existing GET binding-state endpoint. It atomically creates a separate local
record and closes prior authority for that site/ID, preserving installation identity and history.
Neither new token may reuse any retired token, including its other role. A concurrent change of
the matching local records invalidates the preflight snapshot and causes a bounded retry.

A known request ID stays attached to its original grant: changing its binding ID, credentials,
connection or creation time is rejected; replay cannot revive a closed record. Old resume/result/
ack operations report closed authority. Pending revoke notifications and later operations on an
old local record cannot target its successor. Cancellation of a durably stored grant uses that
grant's binding token; cancellation before a local grant is known still uses the request secret.
An already in-flight revoke retains its old token, which the server must reject after rotation.
Closed local status takes priority over cached verification. These rules use pairing 1.0.0 fields
and endpoints; they require no new server method, installation ID or engine/resource owner.

For direct transport supply a WSS endpoint. For SSH supply only the documented host/port/technical
SSH user/remote loopback port and pinned **ed25519 host public key**. The node generates its SSH
identity locally and sends only the public key in `create`; the private key is never uploaded.
The site provisions restricted forwarding access. Shared device tunnels/keys must not be removed
server-side while another live binding depends on them. The node enforces strict host checking,
batch mode, loopback local forwarding, and reference-counted process ownership. No inbound home
port/static IP is needed. The forwarded compute URL is
`ws://127.0.0.1:<local-port>/agent/v1`; an open forwarding port alone does not establish a compute
session. The client must exchange hello/welcome on that route. SSH host/runtime availability
remains a separately measured gate.

An explicit local `bindings verify` may retry a stored `authorization_denied` grant after the
existing HTTPS binding-state endpoint authenticates its binding token and reports active authority.
This retries the same credentials, not browser registration. A locked store comparison rejects
concurrent revoke/replacement and terminal registration requests. Locally revoked or superseded
grants cannot be restored; unavailable or denied proof leaves local denial intact. Normal background
supervision does not automatically retry permanently denied authority. These are local recovery
rules using the existing 1.0.0 messages and endpoints.

The node's [connection diagnostics](../../../docs/connection-diagnostics.md) are a local,
read-only projection of installed runtime, SSH/WebSocket phases and the site's verification
outcome. The local attempt ID and SHA256 session fingerprint are never pairing message fields;
this adds no endpoint or wire-version change.

After connection the coordinator sends a short **synthetic position** through the existing compute
protocol. The node uses its actual selected engine/model and local caps. The site must receive a
valid result and completed terminal before returning `verification.state: verified`, with session,
request_id, attempt_id and evidence_id. The node additionally requires matching locally observed
completed work in that current binding/session before reporting verified. An old receipt, heartbeat,
accepted assignment, fake local smoke or only successful enrollment cannot satisfy this step.

Local stages distinguish registration_api_pending, browser_confirmation, verification_pending,
local_engine_pending, coordinator_connecting, verification_api_pending, site_temporarily_unavailable,
ssh_runtime_pending, verified, denied, cancelled, expired and authorization_denied. Missing Variko
server endpoints/approval UI remain **integration pending**, not a successful connection.

HTTP error bodies are untrusted diagnostic input, not binding grants. The client reads at most
64 KiB and recognizes only technical `pairing_unavailable` and `https_required` values from
`code`/`error_code`; other text and fields are never copied into diagnostics. HTTP 403 with
`pairing_unavailable` means API availability is pending, not denied account credentials. HTTP 403
with `https_required` points to HTTPS/proxy recognition. HTTP 401 and other 403 responses retain
authorization-failure semantics. The CLI includes the HTTP status and recognized reason and
keeps the request resumable when API availability is pending. These local diagnostics do not
change wire schemas/version or weaken browser approval, request-secret or TLS requirements.

## Multiple bindings and revocation

The private local vault stores only technical bindings; ordinary list: stable entry number, site,
UTC date and state. Each binding Agent owns separate session/request/attempt maps, even if all
external IDs collide. One DeviceRuntime owns the process/model and one Resources owner atomically
admits all work. Availability announced on several sockets never reserves independent capacity.

Local revoke persists a tombstone before any network call, fences new admission, closes that
binding's connection and targets only its work. Physical slots remain charged until terminal
output/confirmed process death. Tombstones survive restart and registration replay. The site is
notified best effort; offline local prohibition never waits for site confirmation. Site revocation
must close that socket and reject further compute authentication with HTTP 401/403 and/or return
revoked on binding status. Permanent denial stops that binding; another binding/engine/tunnel stays
alive. New registration needs a fresh browser approval.

## Reference and outstanding real integration

`reference/pairing.py` is a loopback TLS reference server plus compute coordinator. The harness's
`approve(request_id)`/`deny(request_id)` represent an authenticated browser decision and are never
node HTTP endpoints. It has no real account/auth/business model. Tests use actual TLS/WSS sockets,
separate tokens, actual fake-engine subprocess pipes and site-issued verification receipts.
The localhost TLS test private key is deliberately public, synthetic and never a runtime identity.
Real Variko needs to implement the endpoints, authenticated confirmation UI, durable idempotency,
rate limits/grant expiry/revocation and verification receipts, then execute consumer acceptance.
This reference alone cannot close NODE-18 or prove real CPU/GPU/SSH execution.
