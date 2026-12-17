#!/usr/bin/env bash
# Serve Zea Cowork to other computers on the same network (LAN) — Linux / macOS.
# Run from anywhere:
#   scripts/lan/enable-lan.sh            # http://<ip>:3000
#   scripts/lan/enable-lan.sh --https    # https://<ip>   (microphone + voice work)
#   scripts/lan/enable-lan.sh --disable  # back to this-computer-only
# Optional: --host <ip-or-name>  --port <n>
# Only edits .env and runs `docker compose up -d`; your data volume is never touched.
set -euo pipefail

cd "$(dirname "$0")/../.."
ENV_FILE=.env
HTTPS=0; DISABLE=0; HOST=""; PORT=3000
while [ $# -gt 0 ]; do
  case "$1" in
    --https) HTTPS=1 ;;
    --disable) DISABLE=1 ;;
    --host) HOST="$2"; shift ;;
    --port) PORT="$2"; shift ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

command -v docker >/dev/null || { echo "Docker was not found. Install and start Docker first." >&2; exit 1; }
touch "$ENV_FILE"

set_env() { # key value
  if grep -qE "^[[:space:]]*$1=" "$ENV_FILE"; then
    sed -i.bak -E "s|^[[:space:]]*$1=.*|$1=$2|" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
  fi
}
del_env() { sed -i.bak -E "/^[[:space:]]*$1=/d" "$ENV_FILE" && rm -f "$ENV_FILE.bak"; }

detect_ip() {
  if command -v ip >/dev/null; then
    ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1); exit}}'
  elif command -v ipconfig >/dev/null; then
    ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null
  fi
}

if [ "$DISABLE" = 1 ]; then
  del_env OPEN_WEBUI_BIND_ADDRESS; del_env ZEA_LAN_HOST; del_env ZEA_HTTPS_PORT
  docker rm -f zea-lan-https >/dev/null 2>&1 || true
  docker compose up -d
  echo "LAN access turned off. The app is reachable from this computer only (http://localhost:3000)."
  exit 0
fi

IP="${HOST:-$(detect_ip)}"
[ -n "$IP" ] || { echo "Could not detect this computer's network address. Re-run with --host <ip-or-name>." >&2; exit 1; }

if [ "$HTTPS" = 1 ]; then
  set_env OPEN_WEBUI_BIND_ADDRESS 127.0.0.1   # only Caddy is exposed to the network
  set_env ZEA_LAN_HOST "$IP"
  docker compose --profile lan-https up -d
  for _ in $(seq 1 20); do
    docker cp zea-lan-https:/data/caddy/pki/authorities/local/root.crt ./zea-lan-root.crt 2>/dev/null && break
    sleep 2
  done
  echo
  echo "Open on any computer in the network:  https://$IP"
  [ -f zea-lan-root.crt ] && echo "Each computer installs ./zea-lan-root.crt ONCE (steps in RUNNING.md, 'Serve it on your local network')."
else
  set_env OPEN_WEBUI_BIND_ADDRESS 0.0.0.0
  set_env OPEN_WEBUI_PORT "$PORT"
  del_env ZEA_LAN_HOST
  docker compose up -d
  echo
  echo "Open on any computer in the network:  http://$IP:$PORT"
  echo "Note: over plain HTTP browsers block the microphone and voice features. Use --https for those."
fi
echo "If a firewall is on (ufw/firewalld), allow the port above. Tip: give this computer a fixed IP."
