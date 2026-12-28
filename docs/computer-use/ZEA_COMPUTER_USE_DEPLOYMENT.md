# Zea Computer Use: deployment

## Server

Nothing new to deploy: Computer Use is part of the Zea backend image (`ghcr.io/yeswanthurl36/zea-cowork`). The existing `docker-compose.yaml` runs it unchanged.

- **Database:** two Alembic migrations create `computer_use_task` and `computer_use_action` and add a `metrics` column. They run automatically at start-up. The data volume `zea-cowork-data` holds them. Never run `docker compose down -v`.
- **Single worker:** pairing codes, agent connections and the running task are in memory. Keep `UVICORN_WORKERS=1` (the default here).
- **HTTPS:** an agent on another machine should reach Zea over HTTPS. The `lan-https` profile in `RUNNING.md` serves a LAN address with a local certificate; pass the exported certificate to the agent with `--ca-file zea-lan-root.crt`. Plain `http://localhost:3000` is fine on the same machine.
- **OCR:** uses `rapidocr`, already in the image. No setting needed.
- **New environment variables:** none. No API keys are added to the image or the source.

## Desktop agent (Windows)

The agent must run on the computer it controls, not in Docker, because a Linux container cannot drive a Windows desktop.

1. Install Python 3.10 or newer.
2. In Zea open **Computer Use**, press **Connect this computer**, download `zea_agent.py` and `requirements.txt`.
3. `pip install -r requirements.txt`
4. `python zea_agent.py --server http://localhost:3000 --code ABCD-EFGH` (use the code shown; it works once and expires in 10 minutes).
5. The first run shows a privacy notice and asks you to type YES (or pass `--yes`). It is remembered per server.
6. To stop: press **Esc twice**, Ctrl+C, the Stop button, or move the mouse into the top-left corner.

**MCP over stdio** (for tools that start MCP servers as programs): `claude mcp add zea-computer-use -e ZEA_API_KEY=YOUR_KEY -- python zea_mcp_stdio.py --server http://localhost:3000`. The key is read from the environment variable, never from the command line.

Options: `--name`, `--ca-file` for a self-signed LAN certificate, `--insecure` to skip certificate checks (not recommended).

Windows Defender SmartScreen and corporate policies may restrict input automation. Run the agent in the same user session as the desktop it controls. Elevated windows (run as administrator) cannot be controlled by a non-elevated agent.

## Upgrading

Pull the new image and recreate the `open-webui` container only (`docker compose up -d --no-deps open-webui`). Agents must be reconnected afterwards: a restart drops every agent connection and stops any running task, by design.

## Roll back

Disable the feature per user in **Settings, privacy and diagnostics**. The tables are additive; downgrading the image leaves them unused.
