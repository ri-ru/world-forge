# Install or update WorldForge5090 on winpc (port 4195)
param(
  [string]$RepoDir = "C:\Users\jan\hcom-agents\world-forge",
  [int]$Port = 4195
)

$ErrorActionPreference = "Stop"

# 1. Open Tailscale / LAN inbound firewall rule for TCP 4195 if missing
$ruleName = "World Forge 5090 (port $Port)"
$existingRule = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if (-not $existingRule) {
  New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow | Out-Null
  Write-Host "Created firewall rule: $ruleName"
} else {
  Write-Host "Firewall rule exists: $ruleName"
}

# 2. Ensure log directory exists
$logDir = Join-Path $RepoDir "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# 3. Check for NSSM (copy local nssm.exe into world-forge\.local\nssm.exe so service is self-contained)
$localDir = Join-Path $RepoDir ".local"
New-Item -ItemType Directory -Force -Path $localDir | Out-Null
$localNssm = Join-Path $localDir "nssm.exe"
$nssm = $null
if (Test-Path $localNssm) {
  $nssm = $localNssm
} else {
  $candidates = @(
    (Get-Command nssm -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source),
    "C:\Users\jan\hcom-agents\city-light-eyes\.local\nssm.exe",
    "C:\opt\nssm\nssm.exe",
    "C:\ProgramData\chocolatey\bin\nssm.exe",
    "C:\Tools\nssm.exe",
    "C:\Users\jan\bin\nssm.exe"
  )
  foreach ($c in $candidates) {
    if ($c -and (Test-Path $c)) {
      Copy-Item -Path $c -Destination $localNssm -Force
      $nssm = $localNssm
      break
    }
  }
}

$nodeBin = (Get-Command node).Source
$serverJs = Join-Path $RepoDir "server.mjs"
$stdoutLog = Join-Path $logDir "world-forge.stdout.log"
$stderrLog = Join-Path $logDir "world-forge.stderr.log"

if ($nssm) {
  $svc = Get-Service -Name "WorldForge5090" -ErrorAction SilentlyContinue
  if (-not $svc) {
    & $nssm install WorldForge5090 $nodeBin $serverJs
  } else {
    & $nssm stop WorldForge5090 2>$null
  }
  & $nssm set WorldForge5090 AppDirectory $RepoDir
  & $nssm set WorldForge5090 AppEnvironmentExtra "HOST=0.0.0.0" "PORT=$Port" "BLENDER_BIN=C:\opt\blender-5.2.5-windows-x64\blender.exe"
  & $nssm set WorldForge5090 AppStdout $stdoutLog
  & $nssm set WorldForge5090 AppStderr $stderrLog
  & $nssm set WorldForge5090 AppRotateFiles 1
  & $nssm set WorldForge5090 Start SERVICE_AUTO_START
  & $nssm start WorldForge5090
  Write-Host "Started NSSM service WorldForge5090 on port $Port"
} else {
  # Scheduled Task persistent daemon (survives SSH disconnect & reboot)
  $taskName = "WorldForge5090"
  $wrapperBat = Join-Path $RepoDir "scripts\run-world-forge.cmd"
  @"
@echo off
set HOST=0.0.0.0
set PORT=$Port
set BLENDER_BIN=C:\opt\blender-5.2.5-windows-x64\blender.exe
cd /d "$RepoDir"
"$nodeBin" "$serverJs" >> "$stdoutLog" 2>> "$stderrLog"
"@ | Set-Content -Path $wrapperBat -Encoding ASCII

  # Stop any running world-forge node process
  Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -like "*world-forge*server.mjs*" } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }

  $action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$wrapperBat`"" -WorkingDirectory $RepoDir
  $trigger = New-ScheduledTaskTrigger -AtStartup
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
  $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
  Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
  Start-ScheduledTask -TaskName $taskName
  Write-Host "Started Scheduled Task $taskName on port $Port"
}
