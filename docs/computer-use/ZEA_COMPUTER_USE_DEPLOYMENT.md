# Zea Computer Use: deployment

## Server

Nothing new to deploy: Computer Use is part of the Zea backend image (`ghcr.io/yeswanthurl36/zea-cowork`). The existing `docker-compose.yaml` runs it unchanged.

- **Database:** two Alembic migrations create `computer_use_task` and `computer_use_action` and add a `metrics` column. They run automatically at start-up. The data volume `zea-cowork-data` holds them. Never run `docker compose down -v`.
- **Single worker:** pairing codes, agent connections and the running task are in memory. Keep `UVICORN_WORKERS=1` (the default here).
- **HTTPS:** an agent on another machine should reach Zea over HTTPS. The `lan-https` profile in `RUNNING.md` serves a LAN address with a local certificate; pass the exported certificate to the agent with `--ca-file zea-lan-root.crt`. Plain `http://localhost:3000` is fine on the same machine.
- **OCR:** uses `rapidocr`, already in the image. No setting needed.
- **New environment variables:** none. No API keys are added to the image or the source.

## Desktop agent (Windows): the Zea Desktop Agent app

A web page cannot click on your desktop, so a small app runs on the computer Zea should use (as with ChatGPT's and Freefall's desktop apps). It is a normal Windows program: no Python, no terminal.

**First time**

1. In Zea open **Computer Use** and press **Connect this computer**.
2. The page downloads `ZeaAgent.exe` by itself. Open it from your browser's downloads list. Windows may show a SmartScreen notice because the app is new and not code-signed: choose **More info**, then **Run anyway**.
3. The app already knows your Zea address and one-time code (the browser records the download address with the file, and the app reads it), so it asks only for one confirmation showing your Zea address. Press **Yes**. It connects.
4. From then on, **Connect this computer** opens the installed app and it reconnects by itself whenever Zea is reachable. Tick **Start with Windows** in the app to have it ready after a restart.

If the browser does not download it, the page also shows a **Download** link. If you run the app by itself from the downloads folder after the code has expired (10 minutes), just press **Connect this computer** again.

**Stopping, removing**

- Press **Esc twice** anywhere to stop everything, press **Stop** in Zea, or move the mouse into the top-left corner.
- **Quit** in the app disconnects it. **Forget this computer here** deletes its saved connection on this PC.
- To cut a computer off for good, press **Remove** next to it under "Computers connected to your account" in Zea: its saved connection stops working immediately, even if the PC is offline.

**Where the app comes from**

- This server serves the app itself if `ZeaAgent.exe` is in its data folder (`/app/backend/data/zea-agent/`, which survives updates).
- Otherwise the page links to the `zea-agent-latest` release of the project on GitHub, which a GitHub Actions job (`agent.yaml`) rebuilds on every change to the agent. Set `ZEA_AGENT_DOWNLOAD_URL` to use another address.
- To build it yourself: `powershell -ExecutionPolicy Bypass -File scripts\zea-agent\build.ps1` (Python 3.12). The script refuses to finish unless the packaged app's own self-check passes.

**How the connection stays safe**

- The app opens only links of the form `zea-agent://pair?...` with a valid one-time code, only to `https` addresses or to this PC and private networks over `http`, and always asks you to confirm a server it has not connected to before. A website cannot silently point the app at someone else's server.
- Pairing gives the PC a long random device token. It is stored in `%USERPROFILE%\.zea-agent\device.json` on that PC; the server keeps only a hash. Anyone who can read that file can connect as that computer, so treat the PC's user account as the protection, and remove the computer in Zea if the PC is lost.
- Plain `http` on a LAN can be read by others on the network: use the HTTPS option in `RUNNING.md` for other machines.

**Terminal option (for scripts and servers)**: `python zea_agent.py --server http://127.0.0.1:3000 --code ABCD-EFGH` still works.

**MCP over stdio** (for tools that start MCP servers as programs): `claude mcp add zea-computer-use -e ZEA_API_KEY=YOUR_KEY -- python zea_mcp_stdio.py --server http://127.0.0.1:3000`. The key is read from the environment variable, never from the command line.

Windows Defender SmartScreen and corporate policies may restrict input automation. Run the app in the same user session as the desktop it controls. Elevated (administrator) windows cannot be controlled by a normal app.

## Upgrading

Pull the new image and recreate the `open-webui` container only (`docker compose up -d --no-deps open-webui`). Agents must be reconnected afterwards: a restart drops every agent connection and stops any running task, by design.

## Roll back

Disable the feature per user in **Settings, privacy and diagnostics**. The tables are additive; downgrading the image leaves them unused.
