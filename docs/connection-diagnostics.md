# Connection diagnostics and recovery

The operator can inspect the installed node and latest connection attempt without opening the
vault or starting the engine:

```bash
./setup.sh -ConnectionStatus
```

For CPU deployments add `-Cpu`. The host launcher checks the installed package against its image
stamp and the mounted checkout before showing the diagnostic. A missing or older image produces a
specific rebuild instruction; the read-only command does not build one. The native equivalent is
`variko-katago-node connection-status --config local/node.toml`. `bindings list` and `doctor --json`
use the same sanitized projection. A stopped supervisor is shown as `stopped` or `not_running`;
its last confirmed transport phase is history and current transport is `not_observed`. An old
`verification_failed` is retained separately from the live SSH/WebSocket phase.

The projection contains the selected binding number and local technical state, engine phase,
SSH and WebSocket phases, admission readiness, verification outcome and at most 64 recent phase
events. Each connection attempt has a fresh local attempt ID. Once a session exists, the
`session_fingerprint` is lowercase SHA256 of the full UTF-8 session string. The raw session,
credentials, key material, request payloads, board contents, arbitrary SSH stderr and remote
close reason are never recorded. Output is bounded to 64 phase events per minute and never
prints heartbeat traffic. Technical error codes and numeric HTTP/close statuses may be included.
For direct coordinator mode, transport appears under `standalone` and no binding number is
invented. `runtime.status` compares the installed package and checkout. `runtime.active_run_status`
compares the package recorded by the running supervisor with the currently installed image: after
an image rebuild while an older container is still running, it reports `mismatch` until that
container is stopped and restarted. If an older supervisor did not record its package digest,
the result is `unverified`; it is not treated as the new image.

Example synthetic timeline for binding number 2:

```json
{"component":"ssh","phase":"identity_ready","state":"observed","binding_number":2}
{"component":"ssh","phase":"local_forward_ready","state":"observed","binding_number":2}
{"component":"transport","phase":"websocket_handshake","state":"started","binding_number":2}
{"component":"transport","phase":"connection_failed","state":"failed","binding_number":2,"code":"handshake_rejected","http_status":403}
{"component":"verification","phase":"site_failed","state":"observed","binding_number":2}
```

The first two events establish a usable local SSH forwarding socket. They do not prove the remote
WebSocket service or authorization. A 403 records the HTTP boundary and does not by itself revoke
the binding. The last line is the site's verification outcome, which may be historical. A later
successful attempt must show `websocket_upgraded`, `hello_sent`, `welcome_received`,
`reconciliation_sent` and `availability_reported` in order. Only a fresh site receipt tied to
completed local work establishes verification. If OpenSSH did not expose a reliable reason, the
diagnostic uses `ssh_connection_unknown` and retains the last confirmed phase.

To update an existing Windows GPU installation, stop the running node cleanly, then from Git Bash:

```bash
git pull --ff-only origin main
./setup.sh -Rebuild -ConnectionStatus
./setup.sh -Bindings list
./setup.sh -Run
```

The explicit rebuild creates a new image from the checkout. The `local/` bind mount retains the
configuration, model files, installation ID, SSH keys, credentials and revoked binding history.
Run the diagnostic again in another terminal while the node stays connected. If the current grant
is `authorization_denied`, use `./setup.sh -Bindings verify -Number N`; that explicit command
first proves the same binding token active over HTTPS. A locally revoked or superseded grant
cannot be restored. `verification_failed` alone does not require re-registration. The site owns
reissuing a synthetic probe to the existing current grant.

An opt-in isolated SSH check uses an ephemeral sshd container, a generated test-only identity,
the actual node `Tunnels` and `Agent`, and a synthetic coordinator confined to the container.
On a development machine with Docker Desktop, prepare Linux wheels in ignored `artifacts/`:

```bash
./.venv/Scripts/python.exe -m pip download --only-binary=:all: --platform manylinux2014_x86_64 --python-version 312 --implementation cp --abi cp312 --dest artifacts/ssh-wheelhouse setuptools==80.9.0 jsonschema==4.26.0 websockets==17.4 psutil==7.2.2
KATAGO_RUN_REAL_SSH=1 ./.venv/Scripts/python.exe -m pytest -q tests/test_connection_real_ssh.py
KATAGO_RUN_CONTAINER=1 ./.venv/Scripts/python.exe -m pytest -q tests/test_connection_container.py
```

The SSH test exercises strict host pinning, a forbidden
remote forward, dropped transport, hello/welcome and a completed synthetic result. The separate
`KATAGO_RUN_CONTAINER=1` test builds the CPU deployment image from the offline wheelhouse and
checks the actual installed package against a mounted checkout. Neither test reaches a real site
or the home GPU. Pairing and compute wire versions remain 1.0.0.
