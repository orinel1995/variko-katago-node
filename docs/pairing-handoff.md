# Public node 0.2.0: onboarding and device pairing handoff

Base: 58313696032ebef9205adf12d1a6d309f290aa7e. Final implementation SHA is the commit containing
this document (reported in the handoff response; no circular self-hash in source).

## Current runtime and target evidence checkpoint

Runtime **`ba8a2f990afa2a53efe362c546384b937156d9b4`**, node 0.2.0; 148 local tests passed.
Subsequent documentation-only commits record operator evidence and do not require an image rebuild.
Windows 11/RTX 3060: managed download, AppImage startup without FUSE, short real analysis,
calibration/apply and real local device faults passed. Applied configuration: 2 analysis threads,
2 search threads per analysis, max batch 8. Targeted cancel preserves the neighbour; lease expiry,
pause, reconnect/process restart and zero final permits have real-target results.
See [acceptance ledger](acceptance.md) for identities, observations and limits of this evidence.

Pairing/compute remain **1.0.0**, at the paths below with unchanged schemas/corpus/pins. Real
Variko API/browser/receipt/SSH and multi-account integration are still NODE-18, not closed by
standalone tests. Peak VRAM, sustained load and real SSH/host-reboot checks also remain separate.

## Consumer contract

- Pairing **1.0.0**: `protocol/pairing/v1/schema.json`, `fixtures/*.json`, `pins.json` and
  [endpoint/state/security contract](../protocol/pairing/v1/README.md).
- Compute **1.0.0 unchanged**: `protocol/v1/schema.json`, catalogue, fixtures and pins. The node
  metadata pin advances to 0.2.0; no incompatible compute message/identity field was added.
- Both contracts and corpus ship in the Python wheel and source archive. Run both generators
  with `--check`; consumers pin digests rather than creating a second editable schema owner.

## Implemented node behavior

Normal setup installs the pinned KataGo 1.16.5 + b18 baseline, checks files and runs one short real
analysis before saving. Baseline is usable without full tuning. Full comparative calibration is
explicit (`calibrate`, `--apply` to save); previous config survives errors/cancel. Initial artifact
installation is not a general model pool/update feature: `models`/`engine update` remain absent.

Browser enrollment persists an idempotent request before HTTPS, shows URL/code, never collects a
site password/cookie/session, and requires the private request secret for polling/result retrieval.
Temporary network failure/lost responses/restart are resumable; denial/expiry/cancel are terminal.
Approved bindings get independent compute/binding credentials in an owner-protected atomic vault.
Public list is entry number, site, UTC timestamp, status. No site account identity is stored.

One DeviceRuntime and Resources owner serve independent per-binding Agents. External session,
request and attempt IDs may collide between bindings. Total admission is atomic; accepted permits
remain held until physical terminal/process death. A device execution file lock prevents a second
CLI/service from loading another engine for the same installation. Use one state directory per
device installation, not separate directories per account. Other installations/OS/container file
locking behavior still require actual deployment acceptance.

Local revoke writes a tombstone before networking, blocks admission immediately, closes/cancels
only that binding, and persists offline/across restart. Site notification is best effort with
bounded retry; permanent denial stops retries. A live binding/SSH tunnel is not destroyed when
another binding is revoked. Generated SSH private keys stay locally protected; only the public
key is sent. Host pins come over authenticated HTTPS; OpenSSH enforces strict ed25519 identity,
loopback forwarding, batch mode and device-owned/ref-counted process cleanup.

Enrollment alone never reports verified analysis. The site sends a synthetic compute task, receives
its result/completed terminal and returns a receipt matching the current binding/session/attempt.
The node also checks its matching locally observed completed work. Missing registration/status
APIs, engine, coordinator, tunnel or receipt have distinct pending stages. Setup/verification checks
close their temporary process; use normal `run` to stay connected afterward.

## CLI for the integrating operator

```text
variko-katago-node setup [--site https://site.example.test] [--backend cpu|cuda]
variko-katago-node setup --manual --reconfigure
variko-katago-node bindings add --site https://site.example.test [--no-browser]
variko-katago-node bindings add --resume <request-id>
variko-katago-node bindings list
variko-katago-node bindings verify <number>
variko-katago-node bindings revoke <number> [--offline]
variko-katago-node bindings cancel <request-id>
variko-katago-node run
variko-katago-node calibrate [--apply]
variko-katago-node manage
variko-katago-node doctor --json
```

All accept `--config` where appropriate; binding commands support `--state-dir`. Default vault is
next to config in `pairing/device.json`. Never make per-account node configs/resource ceilings.
Exit 0 means successful action; enrollment/verification returns 3 for a pending integration stage,
2 for denied/expired/cancelled/revoked/needs-action. Doctor remains read-only. Headless normal run
never opens a wizard. Initial noninteractive managed setup requires explicit `setup --yes`;
noninteractive candidate import remains `setup --from-config ... --yes`.

Windows Docker host wrapper: `setup.cmd`, `-Run`, `-Manage`, `-Calibrate [-Apply]`,
`-Bindings add -Site ...`, `-Bindings list`, `-Bindings revoke -Number N [-Offline]`.
Add `-Cpu` for CPU image. Browser hints contain only the public URL/code; the host helper opens
the browser while the container keeps the secret. Without it/manual headless use, open the shown
link in the correct account's browser and explicitly approve; no browser-session export is needed.

## Reference harness and synthetic evidence

`reference/pairing.py` runs actual HTTPS + WSS on loopback and provides harness-only approve/deny.
Its tests simulate authenticated browser decisions; it is not a production authentication service.
`tools/pairing_reference.py --cert <local-cert> --key <local-key> --auto-approve` can simulate
approval for manual protocol development; that flag must not be interpreted as real site auth.
Test localhost certificate/key are deliberately public fixtures trusted only by tests. Never deploy
them. The runtime wheel/images do not contain that test key. See `docs/pairing-acceptance.md` and
the acceptance ledger for executed results, failures fixed and remaining gates.

## Real Variko work remaining (NODE-18)

Implement HTTPS endpoints, authenticated browser confirmation/account choice, independent opaque
bindings, expiring request proof storage/idempotent result/ack/cancel, rate limits and separate
credential issuance. Return only the strict technical schema, never account PII. Support permanent
compute auth denial/revocation and shared device SSH provisioning without removing another live
binding's key/tunnel access. Issue the synthetic verification task and correlate a current-session
receipt only after a valid result/completed terminal. Run multi-account/offline revoke/restart/
network/real engine end-to-end acceptance against the pinned public commit/artifact.

No real Variko API/UI, production credential, application authorization/routing/fallback policy or
private source was used to implement this handoff. Real target CUDA installation/analysis,
calibration/apply and the local device fault scenario now have owner-supplied evidence above.
Native CPU setup and real tasks against a loopback reference now pass; see
[local development](local-development.md) for exact commands, DEBUG=True HTTPS/certificate setup
and pending site integration. Dev-local is explicit, restricts all destinations to numeric loopback,
and preserves HTTPS/WSS verification. Public schema/pins remain pairing 1.0.0 / compute 1.0.0.
Full CPU fault/performance checks, reviewed image identity, peak VRAM/sustained responsiveness,
real SSH/host restart and Variko integration remain pending. Synthetic TLS conformance alone
cannot close these gates. A live dev API returning `https_required` must recognize its trusted
TLS ingress before node registration/browser/provisioning can be evaluated.

Local site follow-up: the owner configured HTTPS recognition. Real browser registration and
WSS protocol negotiation now pass on the CPU dev node. The site's verification is cached `failed`;
a subsequent connection remained negotiated but received no new work. Site job success/receipt
and broader NODE-18 acceptance remain pending. Repeated Windows private-directory ACL protection
was fixed with an actual non-admin regression; full local suite is now 173 passing tests.

Clean follow-up: actual site-issued CPU probe **1 visit / 5s** completed with **1 observed visit**;
site API returned **verified**, and the owner confirmed online/device selection. A prior probe
**20 visits / 2s** timed out and is retained as failed evidence. Safe re-enrollment with a reused
remote ID initially allowed a separate record only after closed authority and fresh credentials;
the re-authorization follow-up below extends that guard to a stale active local record.
Receipt polling survives failed checks; upgrade EOF reconnects without restarting a healthy model.
The final local suite is **181 passing tests**. Compute and pairing remain **1.0.0**, with unchanged
schemas/fixtures/pins. On new WSS sessions the coordinator must provide fresh verification work/
receipt; historical verification cannot satisfy the node's current-session fence. Production,
real SSH and broader private application acceptance remain separate NODE-18 gates.

Actual dev streaming also completed with the explicit local CPU profile of 10 visits / 30s:
site requested 500 / 30, node accepted 10 / 30, result 10 visits, completed, no occupied permits.
The operator confirmed completion in the streaming UI.
Earlier 100 / 5 profile timeouts are retained in acceptance evidence. A consumer should distinguish
its network/end-to-end wait from accepted execution budgets and retain timeout progress as
partial results rather than claiming completion. The node cannot raise an admitted budget.

Time-based analysis follow-up: new node policies/profiles allow **300 seconds per position**,
supporting a consumer UI range of **10–300s**. An existing explicit `resources.max_time` is
preserved: operators must change it deliberately for the full range. Earlier completion at
accepted visits is valid and visible through requested/accepted/observed work. Keep renewing
leases, dispatch by free position slots and allow queue/final-delivery overhead separately.
No compute/pairing schema, fixture or pin change is required.

Production enrollment diagnostic follow-up: a correct anonymous create was rejected with
HTTP **403 / `pairing_unavailable`**, before a browser URL/code was returned. The exact unavailable
server setting is not established by that response. Check the create availability/provisioning
gate and deployment configuration; keep account authorization on browser confirmation and never
require the node to borrow that browser's cookie/session. An empty invalid body returned 400,
so the endpoint's mere existence is not proof that valid creates are enabled.

The public client now reports this as `registration_api_pending`, with safe HTTP status/reason,
site-directed remedy and a resume identity. Unknown errors do not expose raw server text; 401 and
unrecognized 403 remain authorization failures. HTTPS/proxy rejection is distinguished when
explicitly reported. Local configuration does not need reinstallation for a site availability
failure. Production approval, grant retrieval and compute verification remain unproven.

Re-authorization follow-up: a fresh browser-confirmed grant may retain its previous binding ID.
The client proves the new binding token is current using the existing GET binding-state API,
then atomically stores a separate local grant and closes old authority. Local cached active status
does not block this transition. A matching-record compare-and-swap prevents a delayed proof from
overwriting a concurrent successor. Credentials from every previous generation/role stay fenced.
Same-request authority cannot change, terminal request state cannot reopen after late result/ack,
and cached verification cannot override closed authority. Old notifications and stale operations
are suppressed; a durable grant is cancelled using its binding token. In-flight old tokens still
require the site's existing credential-rotation rejection. Other bindings and the shared engine/
resource owner remain running. Installation ID, configuration and vault history remain intact.
Pairing/compute remain 1.0.0; schemas/pins and site API require no update for this fix.

Home GPU update and retry commands are in the [operator guide](operator-guide.md#re-enrollment-after-site-revocation).
Rebuild the runtime image after pulling the fix; keep `local/`, its configured time/visit limits,
calibration, models and SSH keys. Re-register or resume the still-valid approved request, inspect
the new local binding number and start normally. Actual production re-enrollment remains an
operator acceptance step; reference-harness success is not a production or GPU/SSH claim.

SSH route follow-up: the endpoint passed from `Tunnels.acquire` to the compute agent now includes
`/agent/v1`. The regression uses an actual WebSocket client/hello/welcome through simulated SSH
TCP forwarding and a coordinator that closes other paths before hello. This does not claim a
real SSH-server/container/GPU run. Host-key pins, local/remote loopback targets and credential
separation remain enforced. No pairing/compute version or schema changes are needed.

For an existing active site grant, follow [transport recovery](operator-guide.md#retry-an-existing-grant-after-a-transport-fix).
If local status became `authorization_denied`, explicit verify proves the existing binding token
over HTTPS before retrying the same grant under a store snapshot fence. A revoked historical
record cannot recover. Start the updated normal runtime and have the site issue a fresh probe to
the same current grant; do not reset the vault or repeat registration for this transport failure.
Production reconnect and a fresh completed receipt remain pending operator/integrator evidence.
