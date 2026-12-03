# Qualified model bundles (manifest version 1)

Compute wire remains **1.0.0**; pairing remains **1.0.0**. Operation is still `analysis`.
`hello.engine.bundle` follows `bundle-manifest.schema.json`. Capabilities follow the additive
`capabilities.schema.json`. Existing hello object fields remain open: legacy validators accept
the new metadata and existing HumanSL query/output fields. ConservativePass is an additive
optional query boolean: an older generated validator rejects that option, so consumers must
refresh their pinned corpus and send it only when listed in `capabilities.overrides`.
Legacy RL requests and outputs remain unchanged. No new required assign field is introduced.

## Selection and lifetime

`assign.model` and `capabilities.model` retain the identity of the primary RL slot (the default
installer uses its artifact SHA-256). They do NOT identify the entire bundle. Select a node from
its qualified hello manifest, check its effective capabilities, and retain that selection only
for that session. There is one locally active bundle; no remote file/URL or model switching.
To request HumanSL use `includePolicy=true`, an advertised `overrideSettings.humanSLProfile`,
and `required_outputs=["humanPolicy", "rootInfo", "moveInfos"]`.

Engine loss or replacement invalidates every session associated with that process before
readmission. The node rechecks files, introspection and HumanSL probe, then reconnects with a new
session. The consumer MUST select the new manifest again. Old-session queued/replayed assignments
cannot execute in the new session, even if request IDs, rank and RL hash coincide. Consumers
must not blindly re-envelope queued assignments under a new session without reselecting.
Reference tests prove node-side fencing; each actual consumer needs its own integration check.
1.0.0 provides NO request-level expected HumanSL hash or exact bundle selector. A consumer needing
that stronger guarantee requires a separately versioned protocol and migration before use.

## Identity and effective permission

For legacy display consumers `engine.models` retains `name`, `internalName` and allowlisted
technical fields. `name` is now the validated internal name, not the raw local filename. Use
artifact digests from `bundle` for identity; no consumer should treat a display label as a path.

Manifest models are ordered `rl`, then optional `human`. Digests are lowercase SHA-256 of exact
on-disk artifact bytes verified locally. Internal names come from verified model headers and
matching engine introspection; they are safe identifiers, never filesystem paths. Engine version,
artifact digest and internal model name are distinct facts.

`bundle_id = hex(SHA256(UTF8(canonical_roles)))`, where canonical_roles is the JSON object mapping
`rl` and optional `human` to artifact digests, with lexicographically sorted keys, no whitespace,
and ASCII lowercase digest values. Example input: `{"human":"<64 hex>","rl":"<64 hex>"}`.
No path, backend, permission, timestamp, profile or process ID enters this digest. A new process
still requires a new session even when bundle_id is unchanged. Manifest version is locally 1.

`capabilities.human_model` is true only after successful dual-model qualification AND local
permission. `human_profiles` is the effective allowlist; no permission means an empty list.
Initial profiles: rank_20k through rank_1k and rank_1d through rank_9d. These are imitation labels,
not calibrated game strengths. Rank does not identify a request, user, match, or engine process.

## Outputs and per-request settings

humanPolicy is separate from RL policy, rootInfo, moveInfos and ownership. It has exactly
boardXSize*boardYSize+1 finite numeric elements (booleans excluded), each -1 (illegal) or [0,1];
pass is last. Node neither masks nor renormalizes it. allowMoves/avoidMoves constrain search,
not raw humanPolicy; the consumer filters and verifies legality before sampling.
Missing/malformed required output, noResults, warning or engine error cannot become a successful
HumanSL result. Pure profile+policy requests retain RL search semantics. Explicitly permitted
HumanSL search/blending overrides remain unchanged and must be retained in consumer provenance.
Managed engines are launched with a final `-override-config reportAnalysisWinratesAs=BLACK`,
overriding an operator config that specifies WHITE or SIDETOMOVE. Once the configured engine is
ready, `capabilities.score_perspective="BLACK"` guarantees BLACK reporting for score, winrate
and ownership for that process/session. Request overrides cannot change the reporting setting.
An unconfigured synthetic bridge or a legacy hello without this capability provides no perspective
guarantee. Consumers needing BLACK must reject it for execution; do not infer perspective from
currentPlayer, user role, model digest or an old handoff. Engine replacement invalidates the
capability with its session, and readmission checks it again. This additive optional hello claim
does not change compute 1.0.0 envelopes or bundle hashes.
Match rules, turn authority, move selection, pass/resign, clocks and scoring are consumer-owned.

conservativePass is an optional boolean semantic override. Permission is opt-in through
`resources.overrides`; when absent nothing is injected and global analysis configuration is
unchanged. It does not choose a move or implement a game policy on the node.

See synthetic `hello-human`, `assign-human`, `result-human`, `assign-conservative-pass` fixtures.
Contract publication alone does not qualify hardware or implement the runtime; follow the
[BM ledger](../../docs/bot-model-implementation.md) for executable evidence.
