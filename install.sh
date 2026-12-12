#!/usr/bin/env sh
# Zea Cowork installer for Linux and macOS.
#
#   sh install.sh           download the ready-made image; build from source if it cannot be downloaded
#   sh install.sh pull      download only (fails if the image is not available)
#   sh install.sh build     build from this source folder (15-30 minutes the first time)
#
# Safe to run again: it starts or updates the app and never deletes data. Your chats, accounts and settings
# live in the Docker volume "zea-cowork-data" (see RUNNING.md, "Install on a new machine").
set -eu
cd "$(dirname "$0")"

MODE="${1:-auto}"
PORT="${OPEN_WEBUI_PORT:-3000}"
say() { printf '%s\n' "$*"; }

command -v docker >/dev/null 2>&1 || {
	say "Docker is not installed."
	say "Install Docker Desktop (macOS) or Docker Engine (Linux): https://docs.docker.com/get-docker/"
	exit 1
}
docker info >/dev/null 2>&1 || {
	say "Docker is installed but not running. Start Docker (Docker Desktop on macOS, 'sudo systemctl start docker' on Linux) and run this again."
	exit 1
}
docker compose version >/dev/null 2>&1 || {
	say "Docker Compose v2 is required ('docker compose'). Update Docker, or see https://docs.docker.com/compose/install/"
	exit 1
}

# Models and speech-to-text: if .env.zea exists (copy zea.env.example), apply it on this first start.
if [ -f .env.zea ] && [ -z "${COMPOSE_FILE:-}" ]; then
	export COMPOSE_FILE="docker-compose.yaml:docker-compose.config.yaml"
	say "Applying your model and speech settings from .env.zea (used the first time the app starts)."
fi

# Existing installations built before the image was renamed keep working: if the old local image is really
# Zea Cowork (not a plain upstream image) and the new name is missing, reuse it. Only adds a tag; nothing is removed.
OLD_IMAGE="ghcr.io/open-webui/open-webui:${WEBUI_DOCKER_TAG:-main}"
NEW_IMAGE="${ZEA_IMAGE:-ghcr.io/yeswanthurl36/zea-cowork}:${WEBUI_DOCKER_TAG:-main}"
if docker image inspect "$OLD_IMAGE" >/dev/null 2>&1 && ! docker image inspect "$NEW_IMAGE" >/dev/null 2>&1; then
	if docker run --rm --entrypoint sh "$OLD_IMAGE" -c 'test -f /app/build/static/zea-logo.svg' >/dev/null 2>&1; then
		docker tag "$OLD_IMAGE" "$NEW_IMAGE" && say "Reusing your existing local Zea Cowork image."
	fi
fi

case "$MODE" in
	auto | pull | build) ;;
	*)
		say "Usage: ./install.sh [auto|pull|build]"
		exit 1
		;;
esac

if [ "$MODE" = "build" ]; then
	say "Building Zea Cowork from source. The first build takes 15-30 minutes and needs about 10 GB of free disk space."
	docker compose --progress plain up -d --build
else
	say "Downloading the Zea Cowork image..."
	if docker compose pull; then
		docker compose up -d --no-build
	elif [ "$MODE" = "pull" ]; then
		say "Could not download the image. If it is private, run: docker login ghcr.io  (user name + a token with read:packages)"
		exit 1
	else
		say "The ready-made image could not be downloaded (not published yet, private, or offline)."
		say "Building from source instead. This takes 15-30 minutes the first time."
		docker compose --progress plain up -d --build
	fi
fi

say "Waiting for Zea Cowork to become healthy (the first start can take a few minutes)..."
i=0
status=""
while [ "$i" -lt 120 ]; do
	status="$(docker inspect -f '{{.State.Health.Status}}' open-webui 2>/dev/null || echo starting)"
	[ "$status" = "healthy" ] && break
	i=$((i + 1))
	sleep 5
done

if [ "$status" = "healthy" ]; then
	say ""
	say "Zea Cowork is running:  http://localhost:${PORT}"
	say "The first account you create becomes the administrator."
	say "To stop it: docker compose stop     To start it again: docker compose start"
else
	say ""
	say "Zea Cowork did not report healthy yet. Check progress with: docker compose logs -f open-webui"
	exit 1
fi
