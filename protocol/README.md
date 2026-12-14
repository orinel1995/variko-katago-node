# Protocol 1.0.0

`tools/generate_protocol.py` owns the schema and engine catalogue. Run it after an intentional
contract change; `--check` compares public and packaged copies byte for byte. `v1/pins.json`
contains their SHA-256 digests. Consumers pin both the version and digest. Only exact version
1.0.0 is currently negotiated; incompatible versions fail before admission.

Messages are UTF-8 JSON WebSocket text frames, at most 1 MiB in either direction. Unknown keys
are rejected outside the optional `extensions` object. Extensions carry non-semantic metadata;
they never select capabilities or change execution. Opaque printable identities are 1–128 bytes.
At most 4096 moves, 64 analyzed turns, board dimensions 2–19 and 1000 PV moves are supported in
this bounded protocol profile. Komi is explicit. Larger engine compilations need a new capability
profile. Coordinates and complete rules legality are ultimately checked by the engine; warnings
cannot silently substitute a different ruleset.

The optional `engine.declared_positions_per_second` hello metadata is a positive finite number
or null. An explicit `[engine].declared_positions_per_second` takes precedence. Otherwise `run`
may supply its own estimate from two or three distinct one-visit evaluations on the current warm engine
after a discarded warm-up. It includes local request round-trip time and describes the configured
bundle's approximate root-position rate. Missing/null means no usable estimate. Search visits,
game move latency, execution readiness and authorization have separate semantics.
Only a ready configured engine advertises this estimate. A new session replaces the prior value.
Consumers must qualify the current model/profile and separately check connection availability.
Existing 1.0.0 hellos without this metadata remain valid.

The node creates a fresh random session on each authenticated outbound connection. The coordinator
echoes it in every message. `(session, request_id, attempt_id)` identifies execution. No attempt
identity may be reused in a session; result sequence numbers strictly increase per attempt.
Lease renewals carry a separate strictly increasing sequence. Leases start on local acceptance
using a monotonic clock; heartbeats never renew work. Disconnect revokes authority and starts
targeted cancellation. Reconnect reconciles with an empty authoritative set; running physical
cancellations still consume slots. Late old socket messages and outputs cannot regain authority.

`accepted` includes requested and capped budgets. Budgets are per analyzed position. `result`
is a terminal engine response for one position; `terminated` closes the whole attempt after all
positions finish or the process is confirmed dead, with requested/accepted/observed quantities.
`cancelling` only acknowledges intent. `noResults` is a position terminal with zero work.
Engine search budgets are stopping targets: parallel work already in flight can produce an
observed visit count above accepted `maxVisits`. Observed counts are never clamped to the target.
Admission and physical slot ownership remain bounded by the shared local resource manager.
Progress is droppable under backpressure; terminal messages are never silently dropped: a slow
consumer causes disconnect and cancellation. Failed semantic/model validation is explicit.

`maxTime` is an upper search-time limit **per position**, not a minimum duration and not an
end-to-end deadline for the whole game. Search can complete sooner at accepted `maxVisits`;
consumers display requested, accepted and observed work separately. New local profiles default
to a 300-second time ceiling. Existing explicit owner ceilings remain effective and may reduce
the request. Short service probes remain valid; a consumer UI's 10–300 second range does not
change protocol 1.0.0's positive budget range or required `maxVisits` field.

The engine receives accepted time unchanged. The watchdog waits accepted time times position
count plus bounded serialization overhead; it does not impose an independent short analysis
limit. Normal engine completion at its time budget is `completed`; watchdog `timeout` remains
an incomplete attempt. Long searches still require lease renewals: heartbeats do not renew work.
The coordinator budgets queueing and final delivery separately and splits work by available
position slots rather than sending an entire game as one oversized assignment.

The full pinned baseline catalogue is in `v1/engine-catalogue.json`. Outputs pass through without
dropping nested fields. Human-model features and search overrides require operator capabilities;
unknown configuration overrides fail closed. Engine paths, commands, resource settings, maintenance
and SSH destinations are exclusively local inputs. The public wire admits analysis only;
introspection is performed during engine startup, and global maintenance remains local.
