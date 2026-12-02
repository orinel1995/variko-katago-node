# HumanSL consumer and operator handoff

Branch: `feature/humansl-bundle`. Initial contract-only commit:
`3e91fff83a931acc87136697d395b95afd88b816`. Implemented and actually CPU-tested runtime:
**`3075dfa73c29c768c484779947e475b00e78918d`**. The final handoff commit adds evidence/documentation
and source-package evidence inclusion to that runtime. Use its final `protocol/v1/pins.json`;
the initial contract snapshot received stricter supplemental validation and richer safe fixtures.
No push, package publication, deployment or working-installation update was performed.

## Public contract

Compute **1.0.0**, pairing **1.0.0**, bundle manifest **1**. Existing analysis operation, assignment
model field and result envelopes remain. The `model` selector still identifies the main RL slot.
Select the full bundle from hello and pin that selection to the session. A new process invalidates
all old sessions and requires qualification/new hello before assignment. A request-level exact
HumanSL hash/bundle selector is not available in 1.0.0 and requires a separately versioned migration
if the consumer cannot honor the session boundary.

Authoritative generated artifacts and final runtime hashes:

| File in protocol/v1/ | SHA-256 |
| --- | --- |
| schema.json | `6c0ef0be3ffc22a959698ea267c26dd309f42d726f29ebf69d12905fbe32b2f2` |
| engine-catalogue.json | `115039680b76a46f71ba2becf64faccd64eda608f0459baf99ba18eba2d04cab` |
| bundle-manifest.schema.json | `3b282c0841331fe5167ba537c4d4b39bdf9ed79e5cd272ee942d6681a7d90145` |
| capabilities.schema.json | `61f1bc4d05498ea35bfab4ba16d09a820ce53d12e60ee7c09e14ebc9d3a08a58` |

Fixtures: `hello-human.json`, `assign-human.json`, `result-human.json`,
`assign-conservative-pass.json`. Packaged copies are under `variko_katago_node/protocol/`.
`tools/generate_protocol.py` owns every copy/pin. The legacy b89d153 validator accepts HumanSL
messages. conservativePass requires the refreshed validator and advertised override permission;
older nodes without that capability must not receive it. See [normative details](../protocol/v1/model-bundles.md).

## Exact tested model pair and configuration

- RL SHA-256: `9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d`.
- HumanSL SHA-256: `637746e44f0efe00ad1245a50aa9bbf0716efe364c43965ead97bd6835d84ab5`.
- Bundle ID: `740cc826318b467482f74ab86945751d8fa9b85d6860ef773d6a3656a4ed11d3`.
- KataGo 1.16.5, Windows Eigen CPU, two analysis threads, one search thread per analysis, batch 8,
  BLACK perspective; local limits 2 active positions / 100 visits / 30 seconds. Permissions:
  humanSLProfile, conservativePass, ignorePreRootHistory. Actual config is kept locally in
  ignored `local/bm/node.toml`; public parameter description is in [operator instructions](human-models.md).

Exact command executed on the development PC (Git Bash, no environment activation required):

```bash
./.venv/Scripts/python.exe -m variko_katago_node check --real-engine \
  --config local/bm/node.toml --scenario bundle
```

That config is isolated from existing dev-site/Home bindings and currently uses local mode.
For subsequent local-site integration, keep the normal dev HTTPS CA configuration and explicitly
enroll it with `bindings add --config local/bm/node.toml --site <HTTPS-dev-origin>`, then run
`./.venv/Scripts/python.exe -m variko_katago_node run --config local/bm/node.toml`.
The node does not receive site passwords, cookies or user identities.

[Real CPU report](evidence/human-cpu-20261202.json): 29 profiles on 9x9 and three on 19x19,
RL preservation, pass/illegal slots, conservativePass effect, two connections sharing one process,
cancel/lease/restart/requalification and zero permits. [Real CLI activation](evidence/human-activation-20261202.json)
uses another isolated config with a synthetic vault sentinel. CPU acceptance applies only to
this tested model/backend/settings combination. See [BM criterion ledger](acceptance.md#human-model-bundle-acceptance-2026-12-02)
for test totals and limitations. Model redistribution is not authorized by the pin.

## Remaining integration checks

1. Actual site validates the manifest and effective profile/override permissions, chooses the
   bundle per new session and does not re-envelope old queued work without reselection. Exercise
   same RL with changed HumanSL and process restart. Reference consumer evidence does not close
   this site gate.
2. Site request/cache identity includes bundle, profile, position/history/rules/komi, restrictions
   and all semantic overrides. Two bots of one rank retain independent request/attempt identity.
3. Site keeps humanPolicy distinct from RL values and preserves requested/accepted/observed
   budgets. It filters raw policy for legality/allow/avoid restrictions before sampling; node does
   not choose moves, discard pass, resign, own clocks or determine the match score. Explicitly
   allowed blending overrides remain in consumer provenance and must not be labelled pure RL.
4. Run the exact dual-model check on the home CUDA PC, record driver/runtime, VRAM and responsiveness,
   and verify cancellation/restart under real workload. GPU, other backends/model pairs, sustained
   throughput and real-site bot execution remain pending. Follow [safe Docker commands](human-models.md#windows-docker--git-bash)
   when an operator intentionally updates the stopped installation; preserve all of `local/`.
