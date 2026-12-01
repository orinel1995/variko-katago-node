param(
    [switch]$Doctor,
    [switch]$Json,
    [switch]$Cpu,
    [switch]$Run,
    [switch]$Rebuild,
    [switch]$ConnectionStatus,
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
        docker_cli_available = [bool](Get-Command docker -ErrorAction SilentlyContinue)
        winget_available = [bool](Get-Command winget.exe -ErrorAction SilentlyContinue)
        docker_os_type = $(if ($dockerInfo) { $dockerInfo.OSType } else { $null })
        docker_linux = [bool]($dockerInfo -and $dockerInfo.OSType -eq 'linux')
        docker_wsl2 = [bool]($dockerInfo -and $dockerInfo.KernelVersion -match '(?i)wsl2')
        wsl_available = [bool]$wslRaw; nvidia_visible = [bool]$gpuRaw
        gpus = @($devices)
        wsl_versions = @([regex]::Matches(($wslRaw -replace "`0", ''), '\d+\.\d+(?:\.\d+){0,2}') | ForEach-Object { $_.Value } | Select-Object -First 4)
        docker_version = $(if ($dockerInfo) { $dockerInfo.ServerVersion } else { $null })
    }
}
$recommendations = @()
$remedies = @()
$dockerGuide = 'https://docs.docker.com/desktop/setup/install/windows-install/'
if (-not $facts.docker_linux) {
    $recommendations += 'Install/start Docker Desktop manually and select Linux containers. Rerun setup.cmd after installation/reboot. https://docs.docker.com/desktop/setup/install/windows-install/'
    if (-not $facts.docker_cli_available) {
        $psCommands = @("Start-Process '$dockerGuide'")
        $bashCommands = @("explorer.exe '$dockerGuide'")
        $notes = 'WinGet is unavailable. Open the official installer page; alternatively restore App Installer/WinGet and rerun doctor. Reopen the terminal after installation; accept any installer/UAC prompts yourself.'
        if ($facts.winget_available) {
            $psCommands = @('winget.exe install --exact --id Docker.DockerDesktop --source winget --interactive')
            $bashCommands = $psCommands
            $notes = 'Review and accept installer/UAC prompts yourself. Reopen the terminal after installation, start Docker Desktop, select Linux containers and enable Settings > General > Use the WSL 2 based engine.'
        }
        $remedies += [ordered]@{
            code = 'docker_missing'; summary = 'Docker CLI was not found in PATH.'
            powershell = $psCommands; git_bash = $bashCommands
            requires_admin = $false; notes = $notes; documentation = $dockerGuide
        }
    } elseif ($facts.docker_os_type -eq 'windows') {
        $remedies += [ordered]@{
            code = 'docker_windows_mode'; summary = 'Docker is running Windows containers.'
            powershell = @('docker.exe info --format ''{{.OSType}}''')
            git_bash = @('docker.exe info --format ''{{.OSType}}''')
            requires_admin = $false
            notes = 'In the Docker Desktop tray menu select Switch to Linux containers. Then enable Settings > General > Use the WSL 2 based engine; rerun doctor.'
            documentation = $dockerGuide
        }
    } else {
        $remedies += [ordered]@{
            code = 'docker_unavailable'; summary = 'Docker CLI exists, but a Linux daemon did not respond.'
            powershell = @('docker.exe desktop start', 'docker.exe info')
            git_bash = @('docker.exe desktop start', 'docker.exe info')
            requires_admin = $false
            notes = 'Wait for Docker Desktop to start. If the desktop subcommand is unavailable, open Docker Desktop from the Start menu. Select Linux containers and the WSL 2 engine. For a remote/custom Docker context, select your local Desktop context explicitly. Do not reinstall solely because the daemon is stopped.'
            documentation = $dockerGuide
        }
    }
}
if (-not $Cpu -and (-not $facts.wsl_available -or -not $facts.docker_wsl2)) {
    $recommendations += 'Enable/update WSL 2 and select the Docker Desktop WSL 2 backend, then restart and rerun setup.cmd. https://docs.docker.com/desktop/features/gpu/'
    $wslCommands = @('wsl.exe --update', 'wsl.exe --set-default-version 2')
    $code = 'wsl_backend_required'
    $notes = 'Run the commands in a terminal opened as administrator. In Docker Desktop enable Settings > General > Use the WSL 2 based engine and Linux containers. These commands alone do not switch the Docker backend. Restart Windows if requested, then rerun doctor.'
    if (-not $facts.wsl_available) {
        $code = 'wsl_missing'
        $wslCommands = @('wsl.exe --install --no-distribution')
        $notes = 'Open PowerShell or Git Bash as administrator and run the command. Restart Windows if requested. Then run wsl.exe --update and wsl.exe --set-default-version 2; enable the Docker Desktop WSL 2 engine. If installation reports disabled virtualization, enable it in firmware following the official guide. Rerun doctor.'
    }
    $remedies += [ordered]@{
        code = $code; summary = 'The required Docker WSL 2 environment was not observed.'
        powershell = $wslCommands; git_bash = $wslCommands
        requires_admin = $true; notes = $notes
        documentation = 'https://learn.microsoft.com/en-us/windows/wsl/install'
    }
}
if (-not $Cpu -and -not $facts.nvidia_visible) {
    $recommendations += 'Check the NVIDIA Windows driver and nvidia-smi on this host. Do not install a Linux display driver inside WSL. Use setup.cmd -Cpu for CPU/synthetic setup.'
    $driverGuide = 'https://www.nvidia.com/en-us/drivers/'
    $remedies += [ordered]@{
        code = 'nvidia_unavailable'; summary = 'NVIDIA telemetry was not available; this does not identify the cause.'
        powershell = @('nvidia-smi.exe', "Start-Process '$driverGuide'")
        git_bash = @('nvidia-smi.exe', "explorer.exe '$driverGuide'")
        requires_admin = $false
        notes = 'Check the Windows GPU/driver and PATH. Select the correct Windows driver on the official page if needed; accept its UAC prompt yourself. Do not install a Linux display driver inside WSL. GPU execution remains unverified.'
        documentation = 'https://docs.docker.com/desktop/features/gpu/'
    }
}
$ready = $recommendations.Count -eq 0
$image = $(if ($Cpu) { 'variko-katago-node:cpu' } else { 'variko-katago-node:gpu' })
$dockerfile = $(if ($Cpu) { 'deploy/Dockerfile' } else { 'deploy/Dockerfile.gpu' })
$setupArguments = $(if ($Cpu) { ' -Cpu' } else { '' })
$nextSteps = @()
if ($ready) {
    $buildCommand = "docker.exe build -f $dockerfile -t $image ."
    $nextSteps = @(
        @{ action = 'build_container'; title = '1. Build or rebuild the container image'; powershell = $buildCommand; git_bash = $buildCommand },
        @{ action = 'setup_node'; title = '2. Configure the node and run its short real check'; powershell = ".\setup.cmd$setupArguments"; git_bash = "./setup.sh$setupArguments" }
    )
}
$report = [ordered]@{
    schema_version = 1; context = 'host'
    status = $(if ($ready) { 'host_prerequisites_observed' } else { 'needs_prerequisites' })
    observations = $facts; container_gpu = 'unverified'; real_gpu_verified = $false
    recommendations = @($recommendations)
    remedies = @($remedies)
    rerun = @{ powershell = '.\setup.cmd -Doctor'; git_bash = './setup.sh -Doctor' }
    next_steps = @($nextSteps)
}
if ($Json) { $report | ConvertTo-Json -Depth 6 -Compress }
else {
    Write-Host 'Variko KataGo Node host bootstrap. No system software is installed automatically.'
    Write-Host "Status: $($report.status)"
    if ($ready) {
        Write-Host 'Host prerequisite check passed. The environment is ready to build the node container.'
        if ($Doctor -or $ProbeFixture) {
            Write-Host 'Recommended next steps, from the repository root:'
            foreach ($step in $nextSteps) {
                Write-Host "$($step.title):"
                Write-Host "  PowerShell: $($step.powershell)"
                Write-Host "  Git Bash:   $($step.git_bash)"
            }
            Write-Host 'The build command also rebuilds an existing image after repository changes.'
        }
    }
    foreach ($remedy in $remedies) {
        Write-Host "[$($remedy.code)] $($remedy.summary)"
        if ($remedy.requires_admin) { Write-Host 'Open the chosen terminal as administrator first.' }
        Write-Host 'PowerShell:'
        $remedy.powershell | ForEach-Object { Write-Host "  $_" }
        Write-Host 'Git Bash:'
        $remedy.git_bash | ForEach-Object { Write-Host "  $_" }
        Write-Host $remedy.notes
        Write-Host $remedy.documentation
    }
    if (-not $ready) {
        Write-Host "Rerun in PowerShell: $($report.rerun.powershell)"
        Write-Host "Rerun in Git Bash: $($report.rerun.git_bash)"
    }
    Write-Host 'Host GPU visibility does not verify container GPU access or KataGo execution.'
}
if (-not $ready) { exit 2 }
if ($Doctor -or $ProbeFixture) { exit 0 }

Push-Location -LiteralPath $RepoRoot
$browserJob = $null
try {
    # A missing image is expected on first run. Capture native stderr outside the
    # PowerShell error stream so ErrorActionPreference=Stop cannot skip the prompt.
    $imageInfo = Invoke-ReadProbe 'docker' "image inspect $image"
    if ($ConnectionStatus -and -not $imageInfo -and -not $Rebuild) {
        Write-Host 'Node image is missing. Build it explicitly, then rerun the read-only status check.'
        Write-Host 'Git Bash: ./setup.sh -Rebuild -ConnectionStatus'
        exit 2
    }
    if ($Rebuild -or -not $imageInfo) {
        if (-not $Rebuild) {
            $answer = Read-Host 'Build the local Python runtime image (downloads base image/dependencies)? yes/no [no]'
            if ($answer -ne 'yes') { exit 2 }
        }
        & docker build -f $dockerfile -t $image .
        if ($LASTEXITCODE -ne 0) { exit 2 }
    }
    $runtimeProbe = @('run','--rm','--mount',"type=bind,source=$RepoRoot,target=/workspace",'-w','/workspace',$image,'runtime-status')
    $runtimeJson = $null
    try { $runtimeJson = & docker @runtimeProbe 2>$null } catch { $runtimeJson = $null }
    if ($LASTEXITCODE -ne 0 -or -not $runtimeJson) {
        Write-Host 'Installed runtime check failed. Rebuild with ./setup.sh -Rebuild -ConnectionStatus.'
        exit 2
    }
    try { $runtimeReport = $runtimeJson | ConvertFrom-Json } catch { $runtimeReport = $null }
    if (-not $runtimeReport -or $runtimeReport.status -ne 'match') {
        Write-Host 'Installed image differs from this checkout. Rebuild with ./setup.sh -Rebuild -ConnectionStatus.'
        exit 2
    }
    if ($ConnectionStatus) {
        $statusArgs = @('run','--rm','--mount',"type=bind,source=$RepoRoot,target=/workspace",'-w','/workspace',$image,'connection-status','--state-dir','/workspace/local/pairing','--config','/workspace/local/node.toml')
        & docker @statusArgs
        exit $LASTEXITCODE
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
