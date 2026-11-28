# Host-owned tunnel to an ISOLATED endpoint. Enrollment remains a separate credential.
param(
    [Parameter(Mandatory=$true)][string]$HostName,
    [Parameter(Mandatory=$true)][string]$UserName,
    [Parameter(Mandatory=$true)][string]$IdentityFile,
    [Parameter(Mandatory=$true)][string]$KnownHosts,
    [ValidateRange(1,65535)][int]$Port = 22,
    [ValidateRange(1,65535)][int]$LocalPort = 8765,
    [ValidateRange(1,65535)][int]$RemotePort = 8765
)
$ErrorActionPreference = 'Stop'
if ($HostName -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$' -or $UserName -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'invalid_ssh_identity' }
if (-not (Test-Path -LiteralPath $IdentityFile -PathType Leaf) -or -not (Test-Path -LiteralPath $KnownHosts -PathType Leaf)) { throw 'ssh_files_missing' }
$delaySeconds = 1
try {
    while ($true) {
        # Foreground child of this supervisor; no detached helpers or credentials in arguments.
        & ssh.exe -N -T -F NUL -p $Port -i $IdentityFile `
            -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes `
            -o "UserKnownHostsFile=$KnownHosts" -o ExitOnForwardFailure=yes `
            -o ServerAliveInterval=10 -o ServerAliveCountMax=3 `
            -L "127.0.0.1:${LocalPort}:127.0.0.1:${RemotePort}" "$UserName@$HostName"
        Start-Sleep -Seconds $delaySeconds
        $delaySeconds = [Math]::Min(10, $delaySeconds * 2)
    }
} finally {
    # Ctrl+C stops the foreground SSH process; Task Scheduler should stop the full task tree.
    Write-Host 'SSH supervisor stopped; agent leases/session fencing handle orphaned work.'
}
