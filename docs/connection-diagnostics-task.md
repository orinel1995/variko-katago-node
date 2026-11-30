# Connection diagnostics and recovery task

Status: planned. This is an implementation handoff for the node agent, authorized by the owner.
It does not claim that a real remote device has connected successfully.

## Goal and scope

Make a failed connection explain exactly which observed boundary failed, without asking the
operator to infer transport health from a historical verification result. Keep the existing
installation, bindings, credentials, shared engine and resource policy. Implement this in the
public node repository only, following AGENTS.md and the current design/acceptance documents.

Inspect current Git status and docs/work-state.md before editing. This handoff was prepared
against b18de8fe0da851fe6bbb09c64784ac746f3762b1; preserve later fixes and unrelated changes.
Do not restart the product architecture or replace the existing protocols.

## Findings to address

These are code-level observations, not proof of the cause on any particular device:

- `deploy/windows/bootstrap.ps1` reuses fixed CPU/GPU image tags when they already exist.
  The Dockerfiles install a wheel; mounting a newer checkout does not replace that package.
  A successful Git update does not establish which implementation the container runs.
- `pairing/tunnel.py` discards SSH stderr. Different failures collapse into a generic stage.
  Acquiring a local listening socket does not establish remote forwarding, WebSocket upgrade,
  authorization, hello/welcome or engine readiness.
- `ensure_key` protects a newly generated private key, but does not check correspondence of
  an existing private key and its public file. Correct filesystem permissions alone do not
  prove that the configured identity is usable or that the remote grant matches it.
- `BindingService` starts the engine before opening tunnels. An apparently idle run may therefore
  be waiting before networking. `Agent.last_error` and supervisor stages are not exposed as a
  coherent, bounded operator timeline.
- A failed historical verification can overwrite the displayed current transport stage. These
  are different facts. A verification failure must not imply that SSH is currently disconnected.
- Authorization denial is sticky by design. Keep the explicit HTTPS-authorized retry and local
  revocation tombstones; do not make all failures trigger credential resets or re-enrollment.

## Required implementation

1. **Observable phases.** Extend the existing supervisor/agent/tunnel owners, with one diagnostic
   projection for list/doctor/run. Distinguish configuration and installed runtime, selected active
   binding, engine startup/readiness, SSH identity preparation, SSH connection/authentication,
   local forwarding, WebSocket handshake, hello sent, welcome received, reconciliation,
   reported availability, verification execution and terminal cleanup. Report a phase as successful
   only when its proof has actually been observed. Where OpenSSH does not expose a fact reliably,
   report the last confirmed phase and a bounded unknown cause rather than inventing certainty.

2. **Safe SSH diagnostics.** Drain subprocess stderr continuously with bounded memory. Classify
   known failures into stable codes: client unavailable, identity unusable, host-key mismatch,
   resolution/connect timeout/refusal, public-key authentication rejection, forwarding rejection,
   remote coordinator unreachable and SSH process exit. Distinguish keepalive loss from the next
   connection's failure where possible. Do not retain or print unrestricted stderr, argv,
   environment, private paths, account data, keys, credentials or arbitrary remote banners.
   A deliberate operator diagnostic may show whitelisted configured technical host/port values;
   public evidence must use synthetic destinations.
   Never disable host-key verification, switch to an administrative identity or regenerate keys
   as an automatic repair. Do not claim that ExitOnForwardFailure proves the remote application.

3. **Transport evidence.** Keep `/agent/v1` on the existing SSH-forwarded WebSocket endpoint.
   Distinguish HTTP handshake status, connection loss, protocol close code, negotiation timeout
   and invalid welcome. A 403 alone must not be interpreted as proof of a revoked binding.
   Never relax the coordinator's path/origin/credential restrictions. Do not add a competing
   probe which creates/fences another compute session just to inspect the running one.

4. **Separate current facts from history.** Current transport, engine/admission readiness and
   last verification outcome must remain independent in the persisted projection and console.
   Retain useful transport failures when HTTPS polling returns an old verification failure.
   Reconnection and a newly site-issued verification must work with the same active binding.
   List/doctor should identify an idle/wrong run mode or no running supervisor without exposing
   secrets. Show phase changes and retries, not every heartbeat; keep output and memory bounded.

5. **Correlation.** Use a fresh local connection-attempt identifier and the opaque binding ID or
   local binding number. Once a compute session exists, emit a `session_fingerprint` equal to
   lowercase SHA256 of its full UTF-8 session string (64 hex characters). This can be joined to
   coordinator connection diagnostics without logging raw session values. Never add account
   identities, credentials, request payloads or board contents. IDs stay event fields, not
   high-cardinality metric labels. No public compute/pairing wire version change is needed.

6. **Actual installed runtime.** Stamp/check the installed node artifact and relevant contract
   digests. Detect a checkout/image mismatch before announcing that an update is active. Provide
   an explicit supported rebuild/update action that preserves local configuration, model files,
   the installation vault, revoked history and other accounts' bindings. A plain source SHA
   printed from a mounted checkout is not sufficient. Reuse existing bootstrap/distribution owners.

7. **Identity validation.** Check existing identity usability and private/public correspondence
   without outputting either key. Give a clear actionable diagnosis of unsafe permissions or
   mismatch. Preserve operator ownership and avoid changing another account's active connection.
   Share SSH references and the engine across bindings as before.

## Acceptance matrix

Add focused failing tests before each implementation change. Default tests use synthetic fixtures,
no production credentials, real models or GPU. Keep these stable acceptance IDs in the evidence:

| ID | Owner and executable proof |
| --- | --- |
| NODE-CONNECT-01 | Supervisor/Agent: success phases, engine-start failure, wrong run mode, bounded retries and output; no false ready before welcome/reconciliation. |
| NODE-CONNECT-02 | Tunnels: missing client, unusable identity, host-pin failure, authentication failure, refused/timed-out connection, rejected forward and unreachable remote service produce distinct supported codes. Unknown stderr remains bounded and private. |
| NODE-CONNECT-03 | Agent: handshake403, protocol close, timeout and reconnect remain distinct; stale authorization denial can only recover through the existing explicit authority check; revoked entries stay revoked. |
| NODE-CONNECT-04 | Poller/projection: old failed/verified receipts never overwrite transport state, and transport health never fabricates a verification receipt. |
| NODE-CONNECT-05 | Two accounts share engine/resources/tunnel ownership. Failure, retry, revoke and teardown of one binding do not stop the other; slots are eventually released. |
| NODE-CONNECT-06 | Bootstrap: an existing older image is detected; update/rebuild installs the intended package while preserving the vault and model/configuration files. Test the package inside the container, not only the checkout. |
| NODE-CONNECT-07 | Correlation/redaction: phase failures and arbitrary stderr/frame/exception markers cannot leak secrets, paths or payloads; the session fingerprint matches SHA256 UTF-8 and is reset across sessions. |
| NODE-CONNECT-08 | Opt-in integration: actual OpenSSH client plus isolated sshd, actual node Tunnels and WebSocket Agent, strict `/agent/v1`, real hello/welcome/reconciliation and a synthetic compute result. Include host-pin, key-readability, forwarding, dropped transport and cleanup negatives. A fake SSH relay alone is insufficient. |

Keep the distinction between synthetic/unit proof, real isolated SSH proof and actual target-device
acceptance. The home device may be powered off; do not claim its acceptance or run remote operations
without an explicit operator session. Local Linux/Docker SSH integration must not use host/admin keys.

## Delivery

- Update the relevant public contracts/runbooks and work-state with implementation, evidence and
  remaining target-device acceptance. Do not include real service endpoints, server layout,
  account data or private application source in this public repository.
- Make verified local commits only, without push, publication or deployment.
- Return the exact SHA, focused test results, a sample secret-free failure timeline, and Git Bash
  commands to rebuild/start the installed container while preserving all local state.
- Give one compact read-only diagnostic command for the next operator session. It should report
  installed runtime, selected mode/binding, engine state and the last confirmed transport phase,
  without dumping the vault, config, process arguments or environment.

Model management, resource policy redesign, browser task UI, queue changes and private site code
are outside this task. Fix an observed defect at its owner; do not add fallback transports or
relax authentication to make a smoke test pass.
