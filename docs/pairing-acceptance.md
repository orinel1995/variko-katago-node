# Device pairing acceptance matrix

Status: locally implemented; final verification record below; real Variko/device gates remain pending. Compute protocol remains 1.0.0; pairing protocol is independent 1.0.0.
Base checkout: 58313696032ebef9205adf12d1a6d309f290aa7e. Existing four documentation edits preserved.

| ID | Required behavior | Local evidence surface | External gate |
| --- | --- | --- | --- |
| PAIR-01 | HTTPS create, browser URL/manual code, explicit site approval, secret-bound poll | TLS reference server; wrong secret/code cannot obtain result | Real Variko approval UI |
| PAIR-02 | Denial, cancellation, expiry, bounded polling, transient network recovery | Fake clock/faults; cancellation and retry tests | Real network/provider policy |
| PAIR-03 | Lost create/result response and restart/resume are idempotent | Persist request before network; same idempotency identity; replayed approval yields one binding | Site persistence implementation |
| PAIR-04 | No account PII/password/cookie/session on node; protected secrets | Strict schemas, allowlisted list/doctor, private files, redaction tests | Site security review |
| PAIR-05 | Multiple bindings preserve existing entries and share one engine/resource ceiling | Two actual sockets + shared fake subprocess; colliding external IDs; atomic busy admission | Real engine/device |
| PAIR-06 | Local offline revoke persists and fences/cancels only selected work | Store tombstone before network; live runtime detects change; permit remains until final | Real restart |
| PAIR-07 | Server revoke/auth rejection stops selected connection without aggressive retries | HTTP/WS revocation; second binding continues | Real Variko revoke endpoint |
| PAIR-08 | Only site-confirmed successful verification reports verified | Coordinator sends synthetic analysis; authentic server receipt after terminal; missing API remains pending | Real site-to-node analysis |
| PAIR-09 | SSH keys local, verified host identity, shared tunnel refs survive one revoke | Generated-key/argument/owner tests, fake owned process; strict host checking | Actual SSH endpoint/host restart |
| PAIR-10 | Pairing schemas/fixtures/pins have one public/package owner | Roundtrip, invalid messages, drift and source/wheel checks | Consumer pins same contract |
| BOOT-01 | Initial managed base install, short real check, usable base without calibration | Pinned catalogue/download/extraction fixtures; wizard checker classification | Real CPU/GPU runtime dependencies |
| BOOT-02 | Full comparative calibration is explicit; completion always shows invocation | Candidate measurements/recommendation, cancel/failure preserves profile | Device/desktop measurements |
| HANDOFF | Public-only commit, tested package, no push, model pool remains separate | Full suite, smoke/lint/build/fresh install, artifact/source review | NODE-18 and MANAGED pool still pending |

## Technical decisions

- No private repository/site access. All fixtures are synthetic. Run sequentially without agents.
- Site origin selected by operator; HTTPS only, no redirects or cookies. Poll proof is SHA-256 of a
  random request secret; polling uses that secret, never the public browser code. Persist the private
  request before POST. Browser credentials stay in the browser. Separate binding/compute tokens.
- Strict allowlisted messages prevent PII fields from entering local state. Local record identity
  is independent of remote binding/session/request/attempt IDs. A protected atomic store uses a
  cross-process file lock, never overwrites a prior binding, and persists revoked tombstones.
- One DeviceRuntime owns/restarts/closes the engine. Binding Agents borrow it and the same resource
  manager; one binding loss cannot close it. All callbacks are fenced by each Agent/session.
- Local revocation commits first. Site notification is best effort and retryable; offline local
  prohibition is unconditional. Permanent authorization denial stops that binding until new approval.
- Server verification receipt is necessary in addition to local observation of the verification
  attempt. The reference server attests only after receiving its valid analysis result and completed
  terminal. Missing API/engine/auth/receipt has a distinct pending stage, never success.
- SSH transport settings are constrained technical data; private keys generated locally, pinned
  host key written locally. A tunnel is device-owned and reference counted. No host-key bypass.
- Model pool/update commands remain a separate pending feature. Initial pinned baseline download
  and optional configuration calibration do not constitute a general model manager.

## Execution sequence

1. Contract/schema fixtures and strict validation (focused RED/GREEN).
2. Private atomic store, idempotent/resumable HTTPS client and reference state machine.
3. Shared runtime with binding isolation/revocation and owned tunnel lifecycle.
4. Real TLS/reference integration, site verification receipts and restart/network faults.
5. CLI/setup/doctor/host launcher; initial baseline and optional calibration integration.
6. Adversarial self-review, full tests/build/fresh install, evidence and local commit without push.

## Executed focused evidence

- `test_pairing_contract.py`: public/package corpus, version separation, forbidden PII/unknown
  fields, safe SSH domain/pin schema. Both generators detect byte drift; LF is enforced by Git.
- `test_pairing_store_client.py`: independent entries/replay/offline tombstones, request persisted
  before network, lost response retry, terminal states, unavailable API, bounded Windows atomic
  replacement retry, cancel during result delivery, permanent notification denial.
- `test_multi_binding_runtime.py`: actual sockets and subprocess; forced identical session/request/
  attempt IDs in two bindings; one engine, shared atomic ceiling, cancel waits for terminal, neighbour
  survives revoke. `test_pairing_reference.py`: actual TLS/WSS approval/secret protection, denied/
  expired/cancelled, lost create/result/ack, restart/resume, third binding on same engine, both local
  and site revoke with surviving work, second-process exclusion and explicit failed verification.
- `test_pairing_tunnel.py`: strict host key arguments and correct known_hosts standard-port format,
  shared refs, dead tunnel replacement preserves both users, unreachable new tunnel cleans only
  its process. These use owned synthetic subprocesses, not a real SSH server.
- `test_baseline_setup.py`, `test_calibration.py`: pinned downloads/reuse, archive traversal rejection,
  short-check-only successful setup, failure preserving old config, mandatory completion hint,
  explicit comparative recommendation/apply/cancel and cleanup. No real model/engine downloaded.
- `test_pairing_cli.py`: list/revoke/doctor redaction, offline persistence, headless safety/help.
  Existing compute/engine/resource/CLI/bootstrap tests retained, including Windows spaced/Cyrillic paths.

Review findings fixed via regressions: cancellation racing credential delivery; one-process
ownership; SSH host/pin schema and port-22 known_hosts; shared dead-tunnel references and timeout
cleanup; permanent revoke notification retry; stale verification receipts/current-session matching;
engine maxTime terminal serialization allowance (compute budget itself unchanged).
One early full run had a transient supervisor fault (112 passed/1 failed); added chained cause,
bounded sharing-violation retry with a reproducing fault test, then eight targeted reference reruns
and later complete suites passed. A test initially exercised Windows browser COM fallback; terminal
states are now handled before browser launch and Windows uses OS URL opening; tests inject browser
behavior. No synthetic success is counted as a real-site/GPU/SSH acceptance exception.

Final suite/build/fresh-install commands and result counts are appended to acceptance.md after
execution. No private Variko source, production connection, package publication or push is used.

Final worktree and fresh extracted-source verification: **126 passed** each. Wheel install, isolated
smoke/pip check/pairing digests, lint/format and both contract generators pass. Artifact hashes and
precise external gates are in acceptance.md; the final SHA is reported in the handoff.
