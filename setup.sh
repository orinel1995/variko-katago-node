#!/usr/bin/env bash
# Git Bash launcher. All discovery and setup stay in the shared Windows bootstrap.
set -euo pipefail
node_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec powershell.exe -NoProfile -ExecutionPolicy Bypass \
  -File "$(cygpath -w "$node_root/deploy/windows/bootstrap.ps1")" "$@"
