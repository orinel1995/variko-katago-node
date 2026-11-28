# Self-service setup and device discovery

Status: implemented locally in node 0.2.0; target and real-site acceptance pending. Task ID: `NODE-T08`. Requested: 2026-11-28.
Related: [design](design.md), [implementation plan](implementation-plan.md),
[acceptance ledger](acceptance.md), [Windows GPU preparation](windows-gpu.md).

## User outcome

An operator can install, configure, test, and run the node on another computer without a coding
assistant or access to application source. Console-guided setup discovers the actual machine,
explains missing prerequisites, collects the few choices that cannot be discovered, and produces
a validated local configuration and diagnostic report. Other operators can use the same workflow.

Development and synthetic tests can be completed on a non-GPU workstation. Real-device execution,
GPU compatibility, profile calibration, and desktop responsiveness still require target-machine
evidence. The first explicitly validated target remains Windows 11 with an NVIDIA GPU; detection
must report unsupported or unverified combinations truthfully rather than promise every backend.

## Host bootstrap and agent boundary

The first-launch entry point must run on the host before Docker is available. A wizard existing
only inside a container cannot diagnose why the host cannot start that container. For Windows,
ship a host-side launcher, provisionally `setup.cmd`, backed by the built-in PowerShell runtime.
The Docker deployment path must not require a separate host Python installation or developer tools.
Validate the launcher from supported terminals, including paths containing spaces and non-ASCII.

The bootstrap probes prerequisites and launches the actual configuration workflow once the runtime
is available. It does not implement another engine, resource controller, or application manager.
Host and container observations must remain distinguishable. They feed a shared configuration
model and the existing local profile/budget policy, without a second editable settings owner.

On Windows, GPU passthrough to Linux containers uses Docker Desktop's WSL 2 backend. Detect that
path and a compatible NVIDIA Windows driver rather than checking only for an installed Docker CLI.
Follow [Docker GPU support](https://docs.docker.com/desktop/features/gpu/) and the linked Windows
preparation guide. A host-visible GPU is not proof of GPU access inside the container.

## Planned operator interface

- Host setup launcher: first-use prerequisite checks and entry into guided configuration.
- `variko-katago-node setup`: explicit setup/reconfiguration once the CLI is available.
- `variko-katago-node doctor`: read-only health report with actionable next steps.
- `variko-katago-node doctor --json`: stable, sanitized machine-readable diagnostic report.
- Normal run uses the saved configuration without interaction; reuse the implemented run entry
  point instead of inventing a second daemon lifecycle.

These interfaces are implemented; real-device evidence remains separate. Existing `check --smoke`
remains synthetic. Existing `check --real-engine --config ...` supplies real-engine verification;
the wizard orchestrates that checker rather than implementing another test path.

## Guided workflow

1. Inspect OS/architecture, CPU, RAM, supported GPU identities and VRAM, driver, Docker daemon,
   Linux-container mode, WSL/kernel, and container GPU visibility. Report unknown observations
   explicitly; do not treat unavailable telemetry as a zero-valued measurement.
2. Explain missing prerequisites with concrete next steps. Installing drivers, WSL, Docker, or
   changing system settings requires the operator's explicit local action. The wizard can resume
   after installation or reboot and must not depend on a conversation with a coding assistant.
3. Present supported backends and model choices based on measured capabilities. Keep engine and
   model identities, capabilities, download source, integrity and redistribution policy explicit.
   Downloads are operator-initiated; a partial or hash-invalid artifact is never treated as ready.
4. Ask how the machine will be used and offer local background/normal/full-work profiles. Explain
   that these control compute budgets and admission, not a guaranteed GPU percentage. Reuse the
   node resource policy. Offer an explicitly requested, bounded real-engine calibration.
5. Offer local-only testing or connection to a coordinator. Connection setup collects the endpoint,
   enrollment credential and optional SSH settings from the operator. These cannot be discovered
   from GPU inventory. No production endpoint or credential is built into the public project.
6. Validate the candidate configuration, show the effective settings and ask to save. Protect
   credentials, suppress their echo, and exclude them from ordinary output and diagnostic bundles.
7. Save configuration atomically, preserving any previous working configuration. Cancellation or
   failure before confirmation leaves it unchanged. Reconfiguration requires an explicit action;
   do not silently overwrite manually tuned limits or connection settings.
8. Run the chosen local checks and explain the outcome: prerequisites missing, configured for
   local testing, locally ready but disconnected, or connected and ready. A missing production
   coordinator does not block local setup. Synthetic checks cannot claim real-GPU readiness.
9. Print the normal start, stop/pause, reconfigure, doctor and verification commands for the
   installed distribution. The resulting runbook must be usable without this design discussion.

## Confirmed first-run path: quick check, optional full tuning

The owner selected a short mandatory real-engine check for initial setup. A successfully checked
base configuration must be usable without full performance calibration. The normal path is:
prerequisites -> install the pinned base set -> short real analysis -> optional site enrollment
and its execution verification. Full tuning is not a readiness prerequisite.

The quick check verifies artifact identity/integrity, engine/model startup, a bounded synthetic
position through the real engine, terminal completion and cleanup. Synthetic smoke alone cannot
satisfy it. If the real check fails, show the exact unfinished stage/remedy; do not label the node
ready. Site readiness remains separate from local readiness and requires a site-issued successful
verification task once that integration exists.

At the end of every successful initial setup, always state that the base profile is in use and
full tuning has not been performed, and show how to start it later. Planned interfaces:

- Native CLI: `variko-katago-node calibrate --config <saved-config>`.
- Windows container installation: `setup.cmd -Calibrate` through the host launcher, without host Python.
- Console management menu: Settings -> Full performance tuning.

These full-tuning interfaces are implemented in node 0.2.0; target measurements remain pending. The completion screen
must print the method valid for the installed distribution, not an inaccessible container-only
command on the host. Skipping full tuning is a successful setup path, not an error or degraded
state by itself. Run normal operation with the verified base profile. A later explicit calibration
compares candidate configurations, presents a recommendation and applies it only after confirmation;
it preserves the previous working profile and all site bindings.

Required follow-up evidence (pending): initial setup succeeds with quick check only; full tuning
is not invoked implicitly; quick-check failure cannot report ready; the completion screen always
contains a usable full-tuning instruction for native and container distributions; a later tuning
failure/cancellation preserves the working base configuration.

## Interaction and cleanup rules

Configuration state belongs to one onboarding owner: inspecting, needs prerequisites, choosing,
validating, optionally calibrating, awaiting confirmation, saving, then configured or needs action.
Draft choices are distinct from saved settings and running agent state. Every cancellation, EOF,
download failure, failed probe, calibration interruption and process exit cleans up its owned
temporary files, secrets, subprocesses and permits. Reuse the engine lifecycle for test work.

A normal configured launch never opens an interactive dialogue. A first interactive launch with
no configuration may offer setup. A headless/service launch must not wait for terminal input;
it returns a clear status and the setup command. Provide a documented noninteractive configuration
path using the same validation, probes and writer as the interactive wizard. Environment changes
are reported by health checks; they do not silently rewrite the saved profile.

The doctor command does not change configuration, install dependencies, or start a benchmark.
Deeper real-engine checks and calibration are explicit actions with bounded work. Diagnostic
export uses an allowlist and redaction: no credential files, full configs containing secrets,
raw game records, private endpoint values, or unreviewed log directories. Collect no automatic
remote telemetry. Report the failing stage, error code, and a useful operator remedy.

## Acceptance extension

| ID | Requirement | Owner | Required evidence |
| --- | --- | --- | --- |
| SETUP-01 | Host entry works before Docker/Python is available | Bootstrap | Stubbed prerequisite tests; Windows launcher with spaced/non-ASCII paths |
| SETUP-02 | Host and container GPU/readiness observations are distinct and truthful | Device probes | Missing tools, daemon stopped, no GPU, unknown VRAM, unsupported backend, GPU hidden in container |
| SETUP-03 | Missing prerequisites have resumable guidance | Bootstrap/wizard | Install/reboot continuation fixtures; no implicit privileged/system changes |
| SETUP-04 | Profiles reuse node limits and optional calibration is bounded | Resource/configuration owner | Desired/accepted caps, cancel calibration, two-request isolation and no percent-GPU promise |
| SETUP-05 | Model setup verifies identity/integrity and incomplete downloads | Artifact/probe owner | Synthetic download interruption, checksum failure, unsupported model and cleanup cases |
| SETUP-06 | Offline setup and optional enrollment require no production access | Connection configuration | Synthetic endpoints/credentials, offline success, secret prompt/redaction tests |
| SETUP-07 | Save/reconfigure is atomic and preserves prior settings on failure | Configuration writer | Cancel/EOF/write failure, prior config preservation, explicit overwrite and credential handling |
| SETUP-08 | Setup reuses smoke/real checks without mislabelling readiness | Wizard/checker | Synthetic vs real classification, failed engine probe and terminal cleanup |
| SETUP-09 | Headless/non-TTY startup never hangs for input | CLI/wizard | Redirected stdin, EOF, service launch without config, noninteractive validation |
| SETUP-10 | Doctor is read-only and diagnostics contain useful sanitized results | Diagnostics | Stable JSON/error codes, redaction fixtures, no config mutation or hidden benchmark |
| SETUP-11 | Normal launch and environment changes preserve saved settings | Agent/configuration | No repeated wizard, profile preservation, explicit reconfigure, readiness downgrade |
| SETUP-12 | A fresh operator can deploy and test on the real target without a coding assistant | Packaging/device acceptance | Follow published instructions on the Windows/NVIDIA target; capture sanitized setup and real checks |

All extension criteria are pending. Add them to the main acceptance ledger when integrating this
requirement, retaining the existing NODE criterion identities. Mocked discovery does not close
SETUP-12 or real-device NODE criteria.

## Managed engine/model refinement

The owner subsequently selected an automatic default installation: one pinned KataGo version and
one pinned base model retained as fallback, explicit engine update, model addition by public ID/URL,
installed-pool listing and separate model selection from the console. The functional contract is
in [managed runtime requirements](managed-runtime-requirements.md). The existing manual path/hash
workflow is an advanced path; it does not satisfy this new normal installation requirement.
Pinned first-install baseline and optional comparative tuning are implemented. General model pool/update/selection and the remaining MANAGED criteria remain a separate pending task.

## Integration with the running implementation

Continue the foundational protocol/engine tasks. Build the shared configuration/probe interfaces
alongside NODE-T03, use NODE-T05 checks for wizard validation, and package the host launcher during
NODE-T07. Include this workflow in NODE-T06 target-machine acceptance. Update the main design,
task plan, ledger and user-facing documentation in the implementation track, together with focused
tests. This extension does not change the wire protocol or introduce application account policy.
