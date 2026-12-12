<#
.SYNOPSIS
  Zea Cowork installer for Windows (PowerShell 5.1 or later).

.DESCRIPTION
  .\install.ps1             download the ready-made image; build from source if it cannot be downloaded
  .\install.ps1 -Mode pull  download only (fails if the image is not available)
  .\install.ps1 -Mode build build from this source folder (15-30 minutes the first time)

  Safe to run again: it starts or updates the app and never deletes data. Your chats, accounts and settings
  live in the Docker volume "zea-cowork-data" (see RUNNING.md, "Install on a new machine").
#>
param(
	[ValidateSet('auto', 'pull', 'build')]
	[string]$Mode = 'auto'
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$port = if ($env:OPEN_WEBUI_PORT) { $env:OPEN_WEBUI_PORT } else { '3000' }

function Test-Quiet([scriptblock]$Command) {
	try { & $Command *> $null; return ($LASTEXITCODE -eq 0) } catch { return $false }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
	Write-Host 'Docker is not installed.'
	Write-Host 'Install Docker Desktop: https://docs.docker.com/desktop/setup/install/windows-install/'
	exit 1
}
if (-not (Test-Quiet { docker info })) {
	Write-Host 'Docker is installed but not running. Start Docker Desktop, wait until it says "Engine running", then run this again.'
	exit 1
}
if (-not (Test-Quiet { docker compose version })) {
	Write-Host 'Docker Compose v2 is required ("docker compose"). Update Docker Desktop.'
	exit 1
}

# Models and speech-to-text: if .env.zea exists (copy zea.env.example), apply it on this first start.
if ((Test-Path -LiteralPath '.env.zea') -and -not $env:COMPOSE_FILE) {
	$env:COMPOSE_FILE = 'docker-compose.yaml;docker-compose.config.yaml'
	Write-Host 'Applying your model and speech settings from .env.zea (used the first time the app starts).'
}

# Existing installations built before the image was renamed keep working: if the old local image is really
# Zea Cowork (not a plain upstream image) and the new name is missing, reuse it. Only adds a tag; nothing is removed.
$tag = if ($env:WEBUI_DOCKER_TAG) { $env:WEBUI_DOCKER_TAG } else { 'main' }
$newName = if ($env:ZEA_IMAGE) { $env:ZEA_IMAGE } else { 'ghcr.io/yeswanthurl36/zea-cowork' }
$oldImage = "ghcr.io/open-webui/open-webui:$tag"
$newImage = "${newName}:$tag"
if ((Test-Quiet { docker image inspect $oldImage }) -and -not (Test-Quiet { docker image inspect $newImage })) {
	if (Test-Quiet { docker run --rm --entrypoint sh $oldImage -c 'test -f /app/build/static/zea-logo.svg' }) {
		docker tag $oldImage $newImage
		if ($LASTEXITCODE -eq 0) { Write-Host 'Reusing your existing local Zea Cowork image.' }
	}
}

if ($Mode -eq 'build') {
	Write-Host 'Building Zea Cowork from source. The first build takes 15-30 minutes and needs about 10 GB of free disk space.'
	docker compose --progress plain up -d --build
	if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
}
else {
	Write-Host 'Downloading the Zea Cowork image...'
	docker compose pull
	if ($LASTEXITCODE -eq 0) {
		docker compose up -d --no-build
		if ($LASTEXITCODE -ne 0) { throw 'Could not start Zea Cowork.' }
	}
	elseif ($Mode -eq 'pull') {
		Write-Host 'Could not download the image. If it is private, run: docker login ghcr.io  (user name + a token with read:packages)'
		exit 1
	}
	else {
		Write-Host 'The ready-made image could not be downloaded (not published yet, private, or offline).'
		Write-Host 'Building from source instead. This takes 15-30 minutes the first time.'
		docker compose --progress plain up -d --build
		if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
	}
}

Write-Host 'Waiting for Zea Cowork to become healthy (the first start can take a few minutes)...'
$status = ''
for ($i = 0; $i -lt 120; $i++) {
	$status = (docker inspect -f '{{.State.Health.Status}}' open-webui 2>$null)
	if ($status -eq 'healthy') { break }
	Start-Sleep -Seconds 5
}

if ($status -eq 'healthy') {
	Write-Host ''
	Write-Host "Zea Cowork is running:  http://localhost:$port"
	Write-Host 'The first account you create becomes the administrator.'
	Write-Host 'To stop it: docker compose stop     To start it again: docker compose start'
}
else {
	Write-Host ''
	Write-Host 'Zea Cowork did not report healthy yet. Check progress with: docker compose logs -f open-webui'
	exit 1
}
