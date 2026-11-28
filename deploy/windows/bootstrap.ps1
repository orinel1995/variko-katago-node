param(
    [switch]$Doctor,
    [switch]$Json,
    [switch]$Cpu,
    [switch]$Run,
    [switch]$Reconfigure,
    [switch]$Calibrate,
    [switch]$Apply,
    [switch]$Manage,
    [switch]$Manual,
    [ValidateSet('add','list','revoke','verify','cancel')][string]$Bindings,
    [int]$Number,
    [string]$Site,
    [string]$Resume,
    [switch]$Offline,
    [switch]$NoBrowser,
    [string]$ProbeFixture
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$RepoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))

function Invoke-ReadProbe([string]$File, [string]$Arguments) {
    $found = Get-Command $File -ErrorAction SilentlyContinue
    if (-not $found) { return $null }
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $found.Source
    $info.Arguments = $Arguments
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = New-Object Diagnostics.Process
    $process.StartInfo = $info
    try {
        $null = $process.Start()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(4000)) { $process.Kill(); return $null }
        if ($process.ExitCode -ne 0) { return $null }
        return $stdout.Result
    } catch { return $null } finally { $process.Dispose() }
}

if ($ProbeFixture) {
    # Read-only test injection. Never launches a runtime when fixture input is used.
    $facts = Get-Content -Raw -Encoding UTF8 -LiteralPath $ProbeFixture | ConvertFrom-Json
} else {
    $dockerRaw = Invoke-ReadProbe 'docker' 'info --format "{{json .}}"'
    $dockerInfo = $null
    try { if ($dockerRaw) { $dockerInfo = $dockerRaw | ConvertFrom-Json } } catch {}
    $gpuRaw = Invoke-ReadProbe 'nvidia-smi' '--query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits'
    $wslRaw = Invoke-ReadProbe 'wsl.exe' '--version'
    $systemInfo = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue
    $devices = @()
    if ($gpuRaw) {
        foreach ($line in ($gpuRaw -split "`n")) {
            $parts = $line.Trim() -split ','
            if ($parts.Count -eq 3) {
                $memoryMiB = $null
                if ($parts[1].Trim() -match '^\d+$') { $memoryMiB = [int64]$parts[1].Trim() }
                $devices += @{ name = ($parts[0].Trim() -replace '[^a-zA-Z0-9 ._()-]', '?'); vram_mib = $memoryMiB; driver = ($parts[2].Trim() -replace '[^0-9.]', '') }
            }
        }
    }
    $facts = [ordered]@{
        schema_version = 1; context = 'host'; os = 'Windows'; architecture = $env:PROCESSOR_ARCHITECTURE
        cpu_count = [int]$env:NUMBER_OF_PROCESSORS; ram_bytes = $systemInfo.TotalPhysicalMemory
        docker_linux = [bool]($dockerInfo -and $dockerInfo.OSType -eq 'linux')
        docker_wsl2 = [bool]($dockerInfo -and $dockerInfo.KernelVersion -match '(?i)wsl2')
        wsl_available = [bool]$wslRaw; nvidia_visible = [bool]$gpuRaw
        gpus = @($devices)
        wsl_versions = @([regex]::Matches(($wslRaw -replace "`0", ''), '\d+\.\d+(?:\.\d+){0,2}') | ForEach-Object { $_.Value } | Select-Object -First 4)
        docker_version = $(if ($dockerInfo) { $dockerInfo.ServerVersion } else { $null })
    }
}
$recommendations = @()
if (-not $facts.docker_linux) {
    $recommendations += 'Install/start Docker Desktop manually and select Linux containers. Rerun setup.cmd after installation/reboot. https://docs.docker.com/desktop/setup/install/windows-install/'
}
if (-not $Cpu -and (-not $facts.wsl_available -or -not $facts.docker_wsl2)) {
    $recommendations += 'Enable/update WSL 2 and select the Docker Desktop WSL 2 backend, then restart and rerun setup.cmd. https://docs.docker.com/desktop/features/gpu/'
}
if (-not $Cpu -and -not $facts.nvidia_visible) {
    $recommendations += 'Check the NVIDIA Windows driver and nvidia-smi on this host. Do not install a Linux display driver inside WSL. Use setup.cmd -Cpu for CPU/synthetic setup.'
}
$ready = $recommendations.Count -eq 0
$report = [ordered]@{
    schema_version = 1; context = 'host'
    status = $(if ($ready) { 'host_prerequisites_observed' } else { 'needs_prerequisites' })
    observations = $facts; container_gpu = 'unverified'; real_gpu_verified = $false
    recommendations = @($recommendations)
}
if ($Json -or $Doctor) { $report | ConvertTo-Json -Depth 5 -Compress }
else {
    Write-Host 'Variko KataGo Node host bootstrap. No system software is installed automatically.'
    $recommendations | ForEach-Object { Write-Host $_ }
    Write-Host 'Host GPU visibility does not verify container GPU access or KataGo execution.'
}
if (-not $ready) { exit 2 }
if ($Doctor -or $ProbeFixture) { exit 0 }

Push-Location -LiteralPath $RepoRoot
$browserJob = $null
try {
    $image = $(if ($Cpu) { 'variko-katago-node:cpu' } else { 'variko-katago-node:gpu' })
    $dockerfile = $(if ($Cpu) { 'deploy/Dockerfile' } else { 'deploy/Dockerfile.gpu' })
    $null = & docker image inspect $image 2>$null
    if ($LASTEXITCODE -ne 0) {
        $answer = Read-Host 'Build the local Python runtime image (downloads base image/dependencies)? yes/no [no]'
        if ($answer -ne 'yes') { exit 2 }
        & docker build -f $dockerfile -t $image .
        if ($LASTEXITCODE -ne 0) { exit 2 }
    }
    $localDir = Join-Path $RepoRoot 'local'
    $null = New-Item -ItemType Directory -Force -Path $localDir
    $directoryAcl = New-Object System.Security.AccessControl.DirectorySecurity
    $ownerSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $directoryAcl.SetOwner($ownerSid)
    $directoryAcl.SetAccessRuleProtection($true, $false)
    $ownerRule = New-Object System.Security.AccessControl.FileSystemAccessRule($ownerSid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
    $directoryAcl.AddAccessRule($ownerRule)
    Set-Acl -LiteralPath $localDir -AclObject $directoryAcl
    $facts | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $localDir 'host-observations.json')
    $dockerArgs = @('run', '--rm', '--init', '--mount', "type=bind,source=$RepoRoot,target=/workspace", '-w', '/workspace')
    if (-not $Cpu) { $dockerArgs += @('--gpus', 'all') }
    if ($Calibrate) {
        $dockerArgs += @($image, 'calibrate', '--config', '/workspace/local/node.toml')
        if ($Apply) { $dockerArgs += '--apply' }
    } elseif ($Manage) {
        $dockerArgs += @('-it', $image, 'manage', '--config', '/workspace/local/node.toml')
    } elseif ($Bindings) {
        if ($Bindings -eq 'add' -and -not $NoBrowser) { $dockerArgs += '-it' }
        $dockerArgs += @($image, 'bindings', $Bindings, '--config', '/workspace/local/node.toml')
        if ($Bindings -in @('revoke','verify')) { $dockerArgs += [string]$Number }
        if ($Site) { $dockerArgs += @('--site', $Site) }
        if ($Resume -and $Bindings -eq 'cancel') { $dockerArgs += $Resume }
        elseif ($Resume) { $dockerArgs += @('--resume', $Resume) }
        if ($NoBrowser) { $dockerArgs += '--no-browser' }
        if ($Offline) { $dockerArgs += '--offline' }
    } elseif ($Run) {
        $dockerArgs += @('--name', 'variko-katago-node', $image, 'run', '--config', '/workspace/local/node.toml')
    } else {
        $dockerArgs += @('-it', $image, 'setup', '--config', '/workspace/local/node.toml', '--host-report', '/workspace/local/host-observations.json')
        $dockerArgs += @('--backend', $(if ($Cpu) { 'cpu' } else { 'cuda' }))
        if ($Reconfigure) { $dockerArgs += '--reconfigure' }
        if ($Manual) { $dockerArgs += '--manual' }
        if ($Site) { $dockerArgs += @('--site', $Site) }
    }
    if (-not $NoBrowser -and -not $Run -and -not $Calibrate) {
        $noticePath = Join-Path $localDir 'pairing/browser.json'
        $startedAt = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $browserJob = Start-Job -ArgumentList $noticePath,$startedAt -ScriptBlock {
            param($NoticePath,$StartedAt)
            $seen = ''
            while ($true) {
                try {
                    if (Test-Path -LiteralPath $NoticePath) {
                        $file = Get-Item -LiteralPath $NoticePath
                        if ($file.Length -lt 8192 -and ([DateTimeOffset]$file.LastWriteTimeUtc).ToUnixTimeSeconds() -ge $StartedAt) {
                            $notice = Get-Content -Raw -Encoding UTF8 -LiteralPath $NoticePath | ConvertFrom-Json
                            if ($notice.request_id -ne $seen -and $notice.url -match '^https://' -and $notice.expires_at -gt [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) {
                                $seen = $notice.request_id
                                Start-Process -FilePath $notice.url
                            }
                        }
                    }
                } catch { }
                Start-Sleep -Milliseconds 500
            }
        }
    }
    & docker @dockerArgs
    exit $LASTEXITCODE
} finally {
    if ($browserJob) { Stop-Job -Job $browserJob; Remove-Job -Job $browserJob }
    Pop-Location
}
