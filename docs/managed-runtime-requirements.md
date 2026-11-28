# Managed KataGo installation and model pool

Status: pinned initial baseline installation implemented in node 0.2.0; general model pool and
engine update/selection/rollback management remain pending as a separate task.
Requested: 2026-11-28. This document does not claim the commands below exist yet.

## Confirmed user outcome

The standard initial installation automatically downloads a pinned KataGo version and one pinned
base model, with no manual path/hash entry. These remain available as a fallback. The operator
can update KataGo, add models from a public identifier or URL, list installed models and select
the active model through the console. Downloading/registering a model and activating it are
separate actions. Keep native commands and the interactive menu backed by the same implementation.

The existing node-first architecture, engine/resource/configuration owners and public boundary
are unchanged. This is a usability extension, not a new engine or application-side scheduler.

## Default artifacts and sources

- Engine baseline stays KataGo **1.16.5**. Select the official asset for the actual OS/architecture
  and configured supported backend; a Windows binary cannot run inside a Linux container.
- Proposed model pin: **kata1-b18c384nbt-s9996604416-d4316597426** (b18c384nbt).
  Official API metadata was read on 2026-11-28: compressed size 97,898,094 bytes;
  SHA-256 `9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d`;
  URL `https://media.katagotraining.org/uploaded/networks/models/kata1/kata1-b18c384nbt-s9996604416-d4316597426.bin.gz`.
  This is a concrete default candidate, not measured RTX 3060 performance or real-engine evidence.
- Source pages: [KataGo release](https://github.com/lightvector/KataGo/releases/tag/v1.16.5),
  [model catalogue](https://katagotraining.org/networks/),
  [model metadata](https://katagotraining.org/api/networks/kata1-b18c384nbt-s9996604416-d4316597426/).
  GitHub release API asset metadata provides per-archive SHA-256 digests.
- Pin URLs, hashes, sizes, platform/backend, required runtime libraries, license/source references
  and compatibility in the shipped catalogue. Do not resolve the default through a mutable latest
  URL at install time. Download from upstream; do not bundle or redistribute model weights in Git.
- Initial node setup discloses downloads as part of installation, then installs the full default
  set automatically. Downloads of node-local artifacts are distinct from system driver/WSL/Docker
  installation, which remains an explicit operator action.
- After installation, perform a short mandatory real-engine check and allow normal operation with
  the verified base profile. Full configuration tuning is optional and runs later on explicit
  request. Always show the distribution-appropriate full-tuning method at setup completion; see
  [the confirmed quick-start path](setup-wizard-requirements.md#confirmed-first-run-path-quick-check-optional-full-tuning).
- Keep CPU/GPU artifacts separate under the same engine version. A GPU driver visible on the host
  is not proof that CUDA/cuDNN dependencies or container GPU access work. A complete supported GPU
  runtime recipe must be selected; the existing generic Python image alone does not supply it.

## Console interface

The following commands define intended behavior; names may be adjusted consistently during the
implementation plan. For a no-host-Python installation, a host wrapper must forward these actions
to the installed container with the same persistent local storage.

| Action | Intended command | Behavior |
| --- | --- | --- |
| First installation | `variko-katago-node setup` | Install pinned default engine/model, generate config, select base model |
| Interactive management | `variko-katago-node manage` | Menu for engine status/update, model add/list/select, return to setup |
| Engine status | `variko-katago-node engine status` | Show installed/base/current versions and pending changes |
| Update engine | `variko-katago-node engine update [version]` | Fetch a supported compatible version; retain previous and base engines |
| Add a model | `variko-katago-node models add [id-or-url]` | Prompt if omitted; resolve, download, verify and register; do not activate |
| Installed pool | `variko-katago-node models list` | Show local name, source ID, architecture/size, base/current/readiness flags |
| Select a model | `variko-katago-node models use [name-or-id]` | Prompt with a numbered list if omitted; validate and activate explicitly |
| Return to base | `variko-katago-node models use baseline` | Explicitly select the protected default model |
| Restore base set | `variko-katago-node engine restore-baseline` | Restore both the pinned base engine and base model |

`models add` displays the official model-list URL and accepts an exact catalogue ID, a unique
unambiguous match, a supported catalogue model-page URL or its Network File URL. Resolve to the
exact model identity and expected checksum using official metadata. A `.bin.gz` filename alone
does not establish authenticity. Ambiguous names show choices rather than choosing arbitrarily.
Reject training checkpoints/unsupported formats with a remedy pointing to Network File.

For URLs outside supported catalogues, retain an advanced explicit URL + trusted SHA-256 path.
Do not label a locally calculated hash as an upstream authenticity check. A duplicate model is
recognized by its source identity/digest and reused. Normal paths/hashes are managed internally.

The menu uses short local names or numbered choices; scripts can pin full identities. Adding a
model displays that it is installed but has not replaced the current model, with the selection
command. Ordinary first setup does not require an optional human model; preserve advanced human
model support and its separate identity/capabilities.

## Storage and ownership

Keep engine versions and model files on persistent local host storage outside the image/Git,
with separate immutable directories and a bounded transactional index. Track model identity,
source, SHA-256, size and installation/verification state. The baseline set is protected against
ordinary removal/replacement. Retain the prior working set for rollback.

`config.py` remains the settings owner; the pool index owns artifact inventory, not a second
editable copy of resource/connection settings. Resolve selections into the validated engine paths
and model identities used by the same engine bridge. Do not reset enrollment, limits or profiles
when installing/updating/selecting a model.

## Activation, updates and fallback

Installation uses temporary files/directories, digest validation, safe archive extraction and
atomic promotion. Partial/invalid downloads never enter the ready pool or replace the base/current
set. Interrupted commands clean up or resume from a well-defined transaction state.

Selecting a model or updating an engine performs a controlled maintenance transition. Stop new
admission, allow current work to finish, stop the old owned engine, validate/start the new set,
then resume admission with its actual capabilities and identity. Keep one engine/resource owner;
do not assume two models fit simultaneously in GPU memory. Long waits must be bounded and visible;
interruption of active work requires an explicit operator choice and an explicit terminal reason.

If activation fails, restore the previous working set. If it is unavailable, use the protected
base set, report fallback/degraded status and publish the actual engine/model identity before
admitting more work. Never silently retry an already accepted attempt on a different model or
accept a model-pinned request under the fallback identity. Fallback cannot repair missing drivers,
an unavailable backend or other missing system prerequisites.

Updates are explicit operator actions. An upstream latest version is not automatically compatible
with this node's pinned engine contract. The update catalogue advertises tested/supported versions;
the updater explains when a newer upstream release needs a node compatibility update.

## Acceptance extension (pending)

| ID | Required evidence |
| --- | --- |
| MANAGED-01 | First setup installs a complete pinned base set without path/hash prompts; repeat setup reuses it |
| MANAGED-02 | OS/container/backend asset selection and explicit missing-runtime remedies |
| MANAGED-03 | ID/catalogue URL/file URL resolution, ambiguity, unsupported source/format and digest fixtures |
| MANAGED-04 | Failed/interrupted/duplicate download, safe archive extraction, atomic index/config preservation |
| MANAGED-05 | Add/list/select and interactive menu share command owners; add never activates implicitly |
| MANAGED-06 | Model change/update preserves resources/enrollment; bounded drain, cleanup and identity transition |
| MANAGED-07 | Previous/base rollback works without resubmitting accepted work under another model |
| MANAGED-08 | Baseline survives updates; supported-version checks; no silent background updates |
| MANAGED-09 | Host wrapper exposes management without host Python; storage survives container replacement |
| MANAGED-10 | Real first installation, model switch/update/rollback on target; CPU/GPU evidence separate |

No new runtime implementation or tests were performed during this functional discussion. Existing
synthetic evidence covers the earlier implementation, not these additional management flows.
