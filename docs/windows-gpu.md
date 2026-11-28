# Windows 11 GPU preparation and acceptance

Status: install, calibrated apply and local fault scenario passed (operator evidence);
extended hardware/SSH/site acceptance pending.
Target: Windows 11, NVIDIA GeForce RTX 3060, 12 GB GDDR6.
The owner now reports Docker Desktop and WSL installed and host doctor prerequisites observed.
The next owner-run setup reached the GPU container, with NVIDIA telemetry reporting RTX 3060,
12288 MiB and driver 617.42. After the download fix, model installation completed and startup
exposed the upstream AppImage's FUSE requirement. The owner successfully ran its extract-and-run
`version`: KataGo 1.16.5, revision ba938676d7f42d70950b3a535af2466fb642008c, compiled CUDA 12.1.105.
The following setup rerun completed a real 30-visit analysis with the pinned b18 model and saved
the disconnected local configuration. The checker still reports `real_gpu_verified=false`;
correlated peak VRAM observations remain pending. The owner then completed the device
scenario with target cancellation, a completed neighbour, pause rejection, reconnect/restart and
zero final permits. Its lease probe completed too early to establish expiry handling; parent-only
AppImage RSS is superseded by the new process-tree measurement. Its target calibration rerun
reports 2 processes, a complete snapshot and 878-884 MiB summed RSS. The warmed three-sample
comparison selected 2 analysis threads / 2 search threads / max batch 8 at 324.33 visits/s;
the other candidates measured 194.10 and 238.72 visits/s. An explicit apply rerun selected the same
settings at 390.11 visits/s (other candidates 212.89 / 374.73) and reported `applied=true`.
The revised device scenario on the saved settings passed: cancel/healthy neighbour, pause,
lease expiry, reconnect/restart and zero final permits. Complete summed RSS was 938651648 bytes
across 2 processes. Peak GPU VRAM, sustained responsiveness and actual SSH/site checks remain pending.
WSL/Docker versions are not recorded. The development computer is a different machine.

## Supported deployment path

Use Docker Desktop with Linux containers and the WSL 2 backend. Docker documents Windows GPU
passthrough for this backend, with a compatible NVIDIA Windows driver and an updated WSL kernel.
See [Docker GPU support](https://docs.docker.com/desktop/features/gpu/) and
[Docker Desktop for Windows installation](https://docs.docker.com/desktop/setup/install/windows-install/).

The NVIDIA driver belongs on the Windows host. Do not install an NVIDIA Linux display driver
inside WSL; NVIDIA documents how the Windows driver supplies CUDA support to WSL in its
[CUDA on WSL guide](https://docs.nvidia.com/cuda/wsl-user-guide/index.html).
The eventual engine/container CUDA version must match the measured driver capability.

## Preparation sequence on the target PC

1. Verify the Windows GPU and installed NVIDIA driver. Install or update the supported Windows
   driver if required, following the vendor instructions.
2. Enable virtualization and install/update WSL 2 according to the Docker installation guide.
   Complete required local restarts. No change to another development computer is necessary.
3. Install Docker Desktop, select Linux containers, and enable its WSL 2 engine.
4. Run the inventory commands below on that PC. Record versions and GPU visibility.
5. Validate container GPU access separately from KataGo. Then run the implemented node's
   real-engine acceptance with explicitly selected model/configuration files.

These read-only inventory commands can be run from Git Bash after the corresponding tools exist:

```bash
nvidia-smi.exe --query-gpu=name,memory.total,driver_version --format=csv
wsl.exe --status
wsl.exe --version
docker version
docker info --format '{{.OSType}}'
```

The engine type must be Linux for this deployment path. Inventory success is a prerequisite,
not proof that KataGo or the node works.

Docker's documented standalone GPU validation example is:

```bash
docker run --rm --gpus all nvcr.io/nvidia/k8s/cuda-sample:nbody nbody -gpu -benchmark
```

This explicit smoke may download its image and use the GPU. Record the resolved image identity.
It validates container GPU access; its numbers are not a KataGo or desktop-responsiveness benchmark.
The node release image will use its own pinned engine/runtime artifacts.

## Node acceptance on the real machine

After the agent and reference coordinator are implemented:

- Run one request and observe intermediate and final results with model/engine identities.
- Run two requests through one engine; cancel one and verify that the other continues.
- Compare one/two-search first-result latency, throughput, memory and ordinary desktop interaction.
- Apply reduced local budgets and pause. Check accepted versus observed work and permit cleanup.
- Lose and restore the agent channel and SSH tunnel against an isolated test endpoint.
- Restart the engine, agent, and host; check that old generations cannot publish accepted results.

Keep models and local credentials outside Git. Record sanitized commands, versions, model hashes,
profile settings and outcomes in [the acceptance ledger](acceptance.md). Twelve GB of VRAM does not
by itself establish a safe model size, concurrency level, or GPU utilization percentage.

## Current readiness

| Item | Status |
| --- | --- |
| OS, GPU and advertised VRAM | Owner-reported |
| NVIDIA driver and WSL/kernel versions | Driver 617.42 owner-reported; WSL/kernel versions not recorded |
| Docker Desktop/WSL installation and host doctor readiness | Owner-reported installed/observed; exact versions not recorded |
| Container GPU smoke | Real KataGo scenario passed by owner evidence; separate nbody benchmark not run |
| Agent/KataGo bridge, setup and resource policy | Short analysis, calibration/apply, device cancellation/lease/pause/reconnect/restart passed by owner evidence |

The runnable operator workflow is in [operator guide](operator-guide.md); execute the exact
[device acceptance commands](device-acceptance.md) on the target. Host bootstrap and read-only
doctor do not require a coding assistant. No system installation was performed during development.
