# Optional HumanSL bundle

The node keeps RL as `-model` and adds one pinned HumanSL file with `-human-model` to the same
JSON Analysis Engine. Profile selection is per request. There is no GTP, move selection, match
loop, rank calibration or remote activation API. Default setup stays RL-only.

## Explicit console setup

Download and activation are separate. Stop the node before enable/disable: the existing
installation execution lease prevents hot changes. Only a successful integrity/identity check,
HumanSL probe and ordinary RL analysis permit atomic config save. Installation ID, binding vault
and revoked records stay intact. A failed operation preserves the working configuration.

From an installed checkout/environment, substituting your config path:

```bash
python -m variko_katago_node human-model fetch --config local/node.toml
python -m variko_katago_node human-model enable --config local/node.toml
python -m variko_katago_node human-model status --config local/node.toml
python -m variko_katago_node check --real-engine --scenario bundle --config local/node.toml
python -m variko_katago_node run --config local/node.toml
```

`enable --model <absolute-local-file>` accepts the pinned HumanSL file already downloaded
elsewhere. Fetch alone never enables it. `human-model disable --config ...` checks and saves an
RL-only config; downloaded weights remain on disk. `manage` exposes these actions interactively.
Quick reconfiguration preserves the additional model; disable it explicitly when desired.
This feature does not implement the separate general model pool/update manager.

Native development may already use `local/dev/node.toml`. Acceptance for this change uses a
separate ignored `local/bm/node.toml` and no existing site binding. To integrate it later, run
the usual `bindings add --config local/bm/node.toml --site <HTTPS-dev-origin>`, then `run --config
local/bm/node.toml`, keeping normal TLS trust settings. Browser approval and site API are required.
Reference acceptance does not prove a site integration.

## Windows Docker / Git Bash

Use the reviewed branch/commit locally, stop the old run with Ctrl+C, and build the new image.
These are operator instructions, not updates performed by this task:

```bash
docker.exe build -f deploy/Dockerfile.gpu -t variko-katago-node:gpu .
export MSYS_NO_PATHCONV=1
docker.exe run --rm --mount "type=bind,source=$(pwd -W),target=/workspace" \
  variko-katago-node:gpu human-model fetch --config /workspace/local/node.toml
docker.exe run --rm --gpus all --mount "type=bind,source=$(pwd -W),target=/workspace" \
  variko-katago-node:gpu human-model enable --config /workspace/local/node.toml
docker.exe run --rm --gpus all --mount "type=bind,source=$(pwd -W),target=/workspace" \
  variko-katago-node:gpu check --real-engine --scenario bundle --config /workspace/local/node.toml
./setup.sh -Run
```

The mount retains `local/`, settings, installation and vault across image rebuilds; do not delete
them. `./setup.sh -Manage` is the menu alternative. CUDA dual-model execution, VRAM, target latency,
responsiveness and target restart acceptance remain pending until the operator runs the check.
CPU results do not qualify CUDA or other model pairs.

## Effective permission and conservativePass

Activation sets `resources.human_model=true` and allows `humanSLProfile`. The effective capability
also requires actual qualification and permission to send that override. A handwritten boolean
without a model is a config error; a boolean alone never advertises HumanSL. A broken configured
pair prevents readiness, with no silent RL fallback. Only the pinned HumanSL artifact receives
the initial rank allowlist; other weights need a reviewed model/profile pin and real acceptance.

To permit `conservativePass`, add it to the existing `[resources]` `overrides` array, preserving
other entries. This grants an optional per-request boolean; it does not set a global value.
Both true and false work; non-booleans and unpermitted overrides are rejected before acquiring
a slot. The ordinary engine configuration remains unchanged.

The real bundle scenario uses a pass-after-pass Tromp-Taylor position with
`ignorePreRootHistory=false`. Its optional pass probe requires both `conservativePass` and
`ignorePreRootHistory` permissions. Without these it reports that stage unrun; it never grants
itself permissions. These values apply only to probe queries. Actual move/pass/resign policy,
clocks, legality and scoring remain on the site.

The measured CPU acceptance policy is:

```toml
[resources]
max_concurrent = 2
max_visits = 100
max_time = 30
human_model = true
model = "9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d"
overrides = ["humanSLProfile", "conservativePass", "ignorePreRootHistory"]
disabled_fields = []
```

Engine settings: `numAnalysisThreads=2`, `numSearchThreadsPerAnalysisThread=1`, `nnMaxBatchSize=8`,
`nnCacheSizePowerOfTwo=16`, `nnMutexPoolSizePowerOfTwo=12`, `reportAnalysisWinratesAs=BLACK`.
Global maxVisits defaults to 100; the bridge passes the accepted per-request budget. These are
short-check settings, not production throughput or calibrated player strength promises.
The existing calibration compares RL search workload while the configured pair remains loaded;
it does not establish HumanSL throughput. Use the bundle scenario for separate model evidence.

## Model and license pins

| Role | Internal name | SHA-256 of exact compressed file |
| --- | --- | --- |
| RL | kata1-b18c384nbt-s9996604416-d4316597426 | `9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d` |
| HumanSL | b18c384nbt-humanv0 | `637746e44f0efe00ad1245a50aa9bbf0716efe364c43965ead97bd6835d84ab5` |

Bundle ID: `740cc826318b467482f74ab86945751d8fa9b85d6860ef773d6a3656a4ed11d3`.
Engine stays 1.16.5. HumanSL comes from the official v1.15.0 release asset; the executable is not
downgraded. SHA-256 was computed from the actual 99,066,230-byte HTTPS download. That older GitHub
release API does not provide an independent asset digest. Exact URLs are in the onboarding catalogue.

The [official release](https://github.com/lightvector/KataGo/releases/tag/v1.15.0) publishes the
HumanSL asset; the [pinned repository license](https://github.com/lightvector/KataGo/blob/v1.16.5/LICENSE)
is MIT. No separate weight-specific license was found in release metadata: this pin does not
assert a CC0 grant or new redistribution permission. The feature offers explicit upstream
download only. Binaries/weights stay outside Git, package and image; publication/redistribution
review is separate.

Contract: [model bundles](../protocol/v1/model-bundles.md). Criterion status and CPU evidence:
[acceptance ledger](acceptance.md#human-model-bundle-acceptance-2026-12-02). Doctor reports
configured/permitted state as **unverified**, without loading models. Every process restart
rechecks files, roles, safe internal identity and bounded probe before a fresh session/admission.
