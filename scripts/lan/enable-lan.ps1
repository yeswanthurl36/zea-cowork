<#
.SYNOPSIS
  Serve Zea Cowork to other computers on the same network (LAN) instead of, or as well as, a tunnel.

.DESCRIPTION
  Run from the repository root (Windows PowerShell; run as Administrator so the firewall rule can be added):

    powershell -ExecutionPolicy Bypass -File scripts\lan\enable-lan.ps1          # http://<ip>:3000
    powershell -ExecutionPolicy Bypass -File scripts\lan\enable-lan.ps1 -Https   # https://<ip>  (mic + voice work)
    powershell -ExecutionPolicy Bypass -File scripts\lan\enable-lan.ps1 -Disable # back to this-computer-only

  It never touches your data volume. It only writes ZEA_*/OPEN_WEBUI_* lines in .env, adds a Windows
  Firewall rule and runs `docker compose up -d`.
#>
[CmdletBinding()]
param(
  [switch]$Https,
  [switch]$Disable,
  [string]$HostName = '',
  [int]$Port = 3000
)

$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Set-Location $root
$envFile = Join-Path $root '.env'
$ruleName = 'Zea Cowork LAN'

function Set-EnvValue([string]$Key, [string]$Value) {
  $lines = @()
  if (Test-Path $envFile) { $lines = @(Get-Content $envFile) }
  $found = $false
  $lines = $lines | ForEach-Object {
    if ($_ -match "^\s*$([regex]::Escape($Key))\s*=") { $found = $true; "$Key=$Value" } else { $_ }
  }
  if (-not $found) { $lines += "$Key=$Value" }
  Set-Content -Path $envFile -Value $lines -Encoding ascii
}

function Remove-EnvValue([string]$Key) {
  if (-not (Test-Path $envFile)) { return }
  $kept = Get-Content $envFile | Where-Object { $_ -notmatch "^\s*$([regex]::Escape($Key))\s*=" }
  Set-Content -Path $envFile -Value @($kept) -Encoding ascii
}

function Get-LanIp {
  $cfg = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1
  if ($cfg -and $cfg.IPv4Address) { return $cfg.IPv4Address[0].IPAddress }
  return $null
}

function Test-Admin {
  $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
  return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  throw 'Docker was not found. Install and start Docker Desktop first.'
}

if ($Disable) {
  Remove-EnvValue 'OPEN_WEBUI_BIND_ADDRESS'
  Remove-EnvValue 'ZEA_LAN_HOST'
  Remove-EnvValue 'ZEA_HTTPS_PORT'
  if (Test-Admin) { Remove-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue }
  docker rm -f zea-lan-https 2>$null | Out-Null
  docker compose up -d
  Write-Host 'LAN access turned off. The app is reachable from this computer only (http://localhost:3000).'
  return
}

$ip = if ($HostName) { $HostName } else { Get-LanIp }
if (-not $ip) { throw 'Could not detect this computer''s network address. Re-run with -HostName <ip-or-name>.' }

if ($Https) {
  Set-EnvValue 'OPEN_WEBUI_BIND_ADDRESS' '127.0.0.1'   # only Caddy is exposed to the network
  Set-EnvValue 'ZEA_LAN_HOST' $ip
  $ports = @(443)
} else {
  Set-EnvValue 'OPEN_WEBUI_BIND_ADDRESS' '0.0.0.0'
  Set-EnvValue 'OPEN_WEBUI_PORT' "$Port"
  Remove-EnvValue 'ZEA_LAN_HOST'
  $ports = @($Port)
}

if (Test-Admin) {
  Remove-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
  New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow -Protocol TCP `
    -LocalPort $ports -Profile Private, Domain | Out-Null
  Write-Host "Firewall: allowed inbound TCP $($ports -join ',') on private networks."
} else {
  Write-Warning "Not running as Administrator, so no firewall rule was added. Run this once from an Administrator PowerShell, or allow TCP $($ports -join ',') yourself."
}

if ($Https) {
  docker compose --profile lan-https up -d
  # Give Caddy a moment to create its local CA, then export the certificate clients must trust once.
  $cert = Join-Path $root 'zea-lan-root.crt'
  for ($i = 0; $i -lt 20; $i++) {
    docker cp zea-lan-https:/data/caddy/pki/authorities/local/root.crt $cert 2>$null | Out-Null
    if (Test-Path $cert) { break }
    Start-Sleep -Seconds 2
  }
  Write-Host ''
  Write-Host "Open on any computer in the network:  https://$ip"
  if (Test-Path $cert) {
    Write-Host "Each computer installs this certificate ONCE: $cert  (steps in RUNNING.md, 'Serve it on your local network')"
  } else {
    Write-Warning 'The certificate was not ready yet. Re-run this script in a minute to export zea-lan-root.crt.'
  }
} else {
  docker compose up -d
  Write-Host ''
  Write-Host "Open on any computer in the network:  http://${ip}:$Port"
  Write-Host 'Note: over plain HTTP the microphone and voice features are blocked by browsers. Use -Https for those.'
}
Write-Host 'Tip: give this computer a fixed IP (router DHCP reservation) so the address never changes.'
