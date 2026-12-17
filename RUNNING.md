# Running Zea Cowork

Current source version: **0.13.5**. Last updated: **5 December 2026**. Run commands from the repository root unless a step says otherwise.

## Quick start — current Docker deployment

The Docker deployment is the current active Zea Cowork installation. Open **http://localhost:3000** and sign in with your original account credentials. Restored accounts, model configurations, API keys, chats, tasks and reports are stored in the persistent `zea-cowork-data` volume.

For normal daily startup, use the existing built image; rebuilding is not necessary:

```powershell
docker desktop start
docker desktop status
docker info
docker compose up -d --no-build --pull never
docker compose ps
```

Wait for the `open-webui` container to become healthy. If Docker Desktop is already running, proceed after verifying `docker info` reports its Server section.

For normal shutdown and restart:

```powershell
docker compose stop
docker compose start
```

**Do not delete the volume or change `ZEA_DATA_VOLUME`.** The older native Windows development instance at `http://localhost:5173` uses a separate database and does not automatically synchronize with Docker.

## Install on a new machine

You need only **Docker** (Docker Desktop on Windows/macOS, Docker Engine + the Compose plugin on Linux), about 10 GB of free disk space and this repository. No Node.js or Python is needed.

```powershell
git clone https://github.com/yeswanthurl36/zea-cowork.git
cd zea-cowork
.\install.ps1            # Windows (PowerShell)
```

```sh
git clone https://github.com/yeswanthurl36/zea-cowork.git
cd zea-cowork
sh install.sh            # Linux / macOS
```

The installer checks Docker, downloads the ready-made Zea Cowork image from `ghcr.io/yeswanthurl36/zea-cowork` (a few minutes), starts it, waits until it is healthy and prints the address, **http://localhost:3000**. If the image cannot be downloaded (offline, or the package is private) it builds from this source instead, which takes 15–30 minutes. Force either way with `-Mode pull` / `-Mode build` (PowerShell) or `sh install.sh pull` / `sh install.sh build`. It is safe to run again and never deletes data.

The first account created on a new installation becomes the administrator. Then add a model under **Admin Settings → Connections** (see section 4).

**Images are published by GitHub Actions** (`.github/workflows/docker.yaml`) on every push to `main` and every `v*` tag, to GitHub Container Registry. The package must be **public**, or the new machine must run `docker login ghcr.io` first (user name plus a personal access token with `read:packages`). To pin a release instead of following `main`, set `WEBUI_DOCKER_TAG` (for example `WEBUI_DOCKER_TAG=0.13.5`); to use a different registry or fork, set `ZEA_IMAGE`. Updating later: `git pull`, then run the installer again.

**Production settings.** The app listens on `127.0.0.1` only by default. To serve other computers, set `OPEN_WEBUI_BIND_ADDRESS=0.0.0.0` (and `OPEN_WEBUI_PORT` if needed) and put HTTPS in front of it, such as a company reverse proxy; do not expose plain HTTP to the internet. For several users or heavy use, move to PostgreSQL as described in section 5.

### Upgrading an existing installation (after `git pull`)

Earlier versions of `docker-compose.yaml` named the image `ghcr.io/open-webui/open-webui`; it is now `ghcr.io/yeswanthurl36/zea-cowork`. Your **data volume name is unchanged**, so nothing is lost. Because the image name changed, the daily command `docker compose up -d --no-build --pull never` reports "image not found" on a machine that has not yet used the new name. Fix it once, either way:

```powershell
.\install.ps1          # Windows: reuses your existing local image if it is Zea Cowork, otherwise downloads or builds
sh install.sh          # Linux / macOS
```

or keep your current image by adding the new name to it, then start as usual:

```powershell
docker tag ghcr.io/open-webui/open-webui:main ghcr.io/yeswanthurl36/zea-cowork:main
docker compose up -d --no-build --pull never
```

### Move your data to another machine

Your chats, accounts, settings, uploads and the encryption secret live in the Docker volume `zea-cowork-data`. To copy them, take a backup on the old machine, then restore it on the new machine **before the first start** so nothing is overwritten:

```powershell
# Old machine: stop the app, archive the volume, start the app again
docker compose stop
docker run --rm -v zea-cowork-data:/data -v "${PWD}:/backup" alpine tar czf /backup/zea-cowork-data.tar.gz -C /data .
docker compose start

# New machine: copy zea-cowork-data.tar.gz into the repository folder, then
docker volume create zea-cowork-data
docker run --rm -v zea-cowork-data:/data -v "${PWD}:/backup" alpine tar xzf /backup/zea-cowork-data.tar.gz -C /data
.\install.ps1
```

On Linux/macOS use `$(pwd)` in place of `${PWD}` and `sh install.sh` at the end. Treat the archive as sensitive company data: it contains the database and secret key. Do not copy it over a volume that already holds data you want to keep.

### Keep your models and speech-to-text settings (no re-adding on each deployment)

You should never have to re-enter model connections or speech-to-text by hand. Choose the method that fits:

1. **Export once, import anywhere (recommended).** On the installation that already works, open **Admin Settings → Database → Export Config** and save the JSON file. On the new installation, sign in as the administrator and use **Admin Settings → Database → Import Config**. This carries all admin settings, including your model connections (Ollama and API providers with their keys, and per-connection options) and every speech-to-text setting (engine, model, endpoint and key). Models then appear automatically because they are read from the connections. Custom model presets made under **Workspace → Models** are separate: use that page's Export and Import buttons too.
2. **Automatic on a new, empty installation.** Copy `zea.env.example` to `.env.zea`, uncomment and fill in your providers and speech-to-text lines, then run the installer. It detects `.env.zea` and applies it the first time the app starts, so the administrator finds everything already configured. These values are read **once**, while the database is empty; after that, changes made in Admin Settings are kept. To use it without the installer: `docker compose -f docker-compose.yaml -f docker-compose.config.yaml up -d`.
3. **Restore the whole data volume** (see "Move your data to another machine"). This brings accounts, chats, files and all settings.

The exported config file and `.env.zea` contain API keys. Keep them private and never commit them. `.env.zea` is already ignored by git and excluded from Docker builds.

## Performance: Redis, thread pool and workers

`docker-compose.yaml` starts a small Redis container (`zea-redis`) and configures the app to use it for sessions, websocket fan-out and task state. It also raises the thread pool for blocking request handlers from 40 to 100. Nothing needs to be done on a normal install: `docker compose up -d` starts Redis first and waits until it is healthy.

If you restart only the app, start Redis too, because `--no-deps` skips it: `docker compose up -d redis` and then `docker compose up -d --no-deps open-webui`.

Settings (shell environment or a `.env` file next to `docker-compose.yaml`):

| Variable               | Default                | Meaning                                                    |
| ---------------------- | ---------------------- | ---------------------------------------------------------- |
| `ZEA_THREAD_POOL_SIZE` | `100`                  | Threads for blocking request handlers.                     |
| `ZEA_WORKERS`          | `1`                    | Application worker processes (the "cluster").              |
| `ZEA_REDIS_URL`        | `redis://redis:6379/0` | Point at an external or managed Redis for a server deploy. |

**Why `ZEA_WORKERS` stays at 1.** Each worker is a full copy of the app. The default vector store (Chroma, in the data volume) and the SQLite database are not safe to share between several processes: a document added through one worker may not be visible to the others. Raise `ZEA_WORKERS` only after switching to PostgreSQL (`DATABASE_URL`) and a client/server vector database (for example pgvector, Qdrant or a Chroma server). Redis is already in place for that step. Each extra worker also needs roughly 1 GB of memory.

## Serve it on your local network (LAN), no tunnel needed

Use one computer as the server and let others on the same router or switch (cable or Wi-Fi) open it in a browser. No internet link or Cloudflare tunnel is involved. This is optional; the default install stays reachable from the same computer only.

From the repository root on the server computer:

```powershell
# Windows: run from an Administrator PowerShell so the firewall rule can be added
powershell -ExecutionPolicy Bypass -File scripts\lan\enable-lan.ps1          # http://<server-ip>:3000
powershell -ExecutionPolicy Bypass -File scripts\lan\enable-lan.ps1 -Https   # https://<server-ip>
```

```bash
# Linux / macOS
scripts/lan/enable-lan.sh            # http://<server-ip>:3000
scripts/lan/enable-lan.sh --https    # https://<server-ip>
```

The script prints the address to share. To turn it off again run it with `-Disable` (`--disable` on Linux/macOS). It never touches your data volume; it only edits `.env`, adds a firewall rule and runs `docker compose up -d`.

**Plain HTTP or HTTPS?** Browsers only allow the microphone, clipboard and installable-app features on secure pages, and `http://192.168.x.x` is not one. Chat, channels, notes and the rest work over plain HTTP. For voice and the hologram, use `-Https`: a small Caddy container (`zea-lan-https`, from the optional `lan-https` profile) serves the app with a certificate from its own local authority, and the script exports that authority as `zea-lan-root.crt`. Each client installs it once:

- **Windows:** double-click `zea-lan-root.crt` → Install Certificate → Local Machine → "Trusted Root Certification Authorities".
- **macOS:** open it in Keychain Access, add it to "System", set Trust to "Always Trust".
- **Linux (Chrome/Firefox):** Settings → Certificates → Authorities → Import.
- **Android / iOS:** open the file and install it as a CA certificate (iOS also needs Settings → General → About → Certificate Trust Settings).

Notes:

- Give the server a fixed IP (a DHCP reservation in the router) so the address never changes. If the address does change, re-run the script with `-Https` so the certificate is reissued for it.
- Keep the server computer awake and Docker running.
- It works inside the network only. For people elsewhere, use a VPN such as Tailscale or keep the tunnel.
- New accounts still wait for admin approval, so being reachable on the LAN does not let strangers in.
- Never expose this port to the internet through router port forwarding.

## CPU and GPU compatibility

The Zea Intelligence visualization renders on each user's browser, not the Docker server. In the sidebar under Graphics:

- **Auto** (default): accelerated WebGL2 when available, with adaptive frame rate and automatic Canvas2D fallback if unavailable or lost.
- **High quality**: requests a higher-performance GPU and higher visual density, still falling back safely.
- **CPU / low power**: uses the lightweight Canvas2D renderer without requesting WebGL.
- **Motion off**: disables continuous core animation; reduced-motion and hidden tabs also suspend animation.

This setting is stored only in that browser. It does not choose the model inference device. The default Compose deployment works without a dedicated GPU; external API-backed models run at the provider. For an approved NVIDIA GPU with working Docker GPU support, use the existing optional Ollama GPU override (do not change the data volume):

```powershell
docker compose -f docker-compose.yaml -f docker-compose.gpu.yaml up -d --no-build --pull never
docker compose -f docker-compose.yaml -f docker-compose.gpu.yaml ps
```

For supported AMD ROCm hosts, the repository also has `docker-compose.amdgpu.yaml` (requires compatible Linux device access and ROCm image). Do not use either GPU override on a CPU-only host. The application and persistent database do not require GPU access. Model speed and memory needs depend on the selected local model; the browser graphics setting does not affect these.

## Zea Command Mode

Command Mode is enabled by default in the browser. The expanded sidebar contains a Command/Standard mode switch.

- Use the floating AI companion anywhere in the authenticated workspace. Tap its core to open the intelligence hologram; drag the top handle to reposition it, or minimize/restore it.
- Press the configured Search shortcut (default Ctrl+K / Cmd+K) or click Commands to open the command palette. Search and select a command with Enter or click. Search conversations remains available inside the palette. In Standard mode the original search shortcut is restored.
- The palette links to existing voice, task, report, file, model, knowledge, and split-workspace features. It honors existing access permissions; selecting a navigation command does not send a prompt.
- Completion sounds are opt-in and silent during voice calls. The companion's position, display mode, and sound preference are stored in the browser, not the company database.

## 1. Existing Windows development environment

The current workspace uses `.venv-official` for Python and a portable Node.js 22 runtime in `.local-runtime/node-v22.23.5-win-x64`. These are local dependencies, not source files.

### Terminal 1: Backend (port 8080)

```powershell
$env:PYTHONPATH = "$PWD\backend"
$env:CORS_ALLOW_ORIGIN = 'http://localhost:5173;http://127.0.0.1:5173'
$env:WEBUI_SECRET_KEY = (Get-Content backend/.webui_secret_key -Raw).Trim()
$env:RAG_EMBEDDING_MODEL_TRUST_REMOTE_CODE = 'false'
.\.venv-official\Scripts\python.exe -m uvicorn open_webui.main:app --host 127.0.0.1 --port 8080
```

If the initial embedding download is unavailable, temporarily set `$env:OFFLINE_MODE='true'` and `$env:HF_HUB_OFFLINE='1'` before starting. This permits startup but knowledge retrieval may remain unavailable until embeddings are configured. Do not use these settings when you intentionally need to download models.

### Terminal 2: Frontend (port 5173)

```powershell
$env:Path = "$PWD\.local-runtime\node-v22.23.5-win-x64;$env:Path"
$env:npm_package_version = '0.13.5'
node node_modules/vite/bin/vite.js dev --host 127.0.0.1 --port 5173
```

This direct Vite command is appropriate for the existing development environment when the optional Pyodide download cannot complete. It does not install browser Python packages. The server-side Cowork file generator works independently of Pyodide.

Open `http://localhost:5173` and sign in. The dashboard is at `http://localhost:5173/home`.

## 2. Fresh development setup

Install an organization-approved Python 3.12 and Node.js 22 (with npm). Ensure both are available on PATH. The repository supports Python 3.11–3.12.

```powershell
python -m venv .venv-official
.\.venv-official\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd ci
```

Before the first backend startup, create a persistent random secret if none exists. Never overwrite an existing key; changing it can invalidate sessions and encrypted configuration.

```powershell
if (!(Test-Path backend/.webui_secret_key)) {
    .\.venv-official\Scripts\python.exe -c "import secrets; from pathlib import Path; p=Path('backend/.webui_secret_key'); p.write_text(secrets.token_urlsafe(48), encoding='utf-8')"
}
```

Start the backend as in section 1. For the frontend, use `npm.cmd run dev` if the browser Python asset download can complete; otherwise use the direct Vite invocation with your installed Node.js on PATH. The default Vite API proxy targets `http://localhost:8080` and can be set with `WEBUI_BACKEND_URL`.

The backend creates its database and applies schema migrations on startup. The first account registered in a new deployment becomes the administrator. Do not expose an uninitialized deployment publicly.

## 3. Docker first build and source updates

Start Docker Desktop and wait until the Docker Linux engine responds:

```powershell
docker desktop start
docker desktop status
docker info
docker compose --progress plain up -d --build --pull missing
docker compose ps
docker compose logs -f
```

Open `http://localhost:3000`. This builds the customized repository, rather than using only the upstream image, and starts an Ollama container. The first build can take substantial time and disk space. Docker volumes preserve application data and Ollama model weights across container restarts. The Compose configuration binds the application to localhost by default and uses the embedding model cached during the image build instead of downloading the entire model repository again on every startup.

The application uses the named `zea-cowork-data` volume by default, including its persistent session/encryption secret. The data restored from the Windows development database is in that volume. The original Windows database and initial Docker volume remain separate backups; avoid accidentally switching volume names between restarts.

The Docker-only frontend build uses a 5 GiB Node heap limit and disables production source maps to reduce memory pressure. The ordinary development frontend configuration is unchanged.

### Data preservation rules

- Normal `docker compose stop`, `start`, and `up -d --build` operations retain the named data volume. Never run `docker compose down -v`, remove the data volume, reset Docker Desktop data, or overwrite a database as a routine maintenance step.
- Before any migration, schema change, volume change, or risky upgrade, create a consistent SQLite snapshot and preserve the matching encryption secret. Use a new backup filename each time and verify database integrity before proceeding. A copy made while the application is running must use SQLite's backup API rather than copying only `webui.db`.
- Local database snapshots and matching secrets are stored in the ignored `.local-runtime/backups/` directory. Treat these backups as sensitive company data. A same-disk backup is not protection against disk failure; keep encrypted, access-controlled copies on separate approved storage. Uploaded files and vector indexes require their own backups; use a maintenance window for a consistent full-volume backup.
- In production, use the company's PostgreSQL backup and recovery policy, retain the persistent secret and file store, and test restoration regularly. Do not migrate or replace live data without a verified backup and explicit approval.

To stop containers without removing persistent data:

```powershell
docker compose stop
```

For a subsequent source update, take a verified backup first and then use `docker compose --progress plain up -d --build --pull missing`. Do not remove volumes.

### Back up the current Docker SQLite database

This creates a uniquely named SQLite snapshot and matching encryption secret while the application is running. It does not overwrite existing backups or stop the application.

```powershell
$backupDir = Join-Path $PWD '.local-runtime/backups'
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$db = Join-Path $backupDir "zea-cowork-$stamp.db"
$secret = Join-Path $backupDir "zea-cowork-$stamp.secret"
if ((Test-Path -LiteralPath $db) -or (Test-Path -LiteralPath $secret)) {
    throw 'Backup already exists; refusing to overwrite it.'
}
$remote = "/tmp/zea-cowork-$stamp.db"
docker compose exec -T open-webui python -c "import sqlite3; src=sqlite3.connect('file:/app/backend/data/webui.db?mode=ro',uri=True); dst=sqlite3.connect('$remote'); src.backup(dst); assert dst.execute('PRAGMA quick_check').fetchone()[0]=='ok'; dst.close(); src.close(); print('SQLite snapshot verified')"
if ($LASTEXITCODE -ne 0) { throw 'Database backup failed.' }
docker cp "open-webui:$remote" $db
if ($LASTEXITCODE -ne 0) { throw 'Database copy failed.' }
docker cp 'open-webui:/app/backend/data/.webui_secret_key' $secret
if ($LASTEXITCODE -ne 0) { throw 'Secret copy failed.' }
```

Keep these files together and protect them with restricted access. This is a database and secret backup, not a complete volume backup. Back up uploads, vector indexes and other persistent files separately.

## 4. Configure an AI model

### Local Ollama

Start the approved Ollama application, then install and test a model:

```powershell
ollama pull qwen3:4b-instruct
ollama list
ollama run qwen3:4b-instruct
```

For native Windows development, use `http://127.0.0.1:11434` in **Admin Settings → Connections → Ollama API**. Inside the supplied Compose stack, use `http://ollama:11434` (the service name). To install a model in the Compose Ollama container, use `docker compose exec ollama ollama pull qwen3:4b-instruct`.

### Approved cloud model API

In **Admin Settings → Connections → OpenAI API**, add an external connection with the provider's approved base URL and Bearer API key. Use Verify Connection, save, select a compatible chat model in a new chat, and test a short non-confidential prompt. Example compatible URLs:

- Groq: `https://api.groq.com/openai/v1`
- Google Gemini: `https://generativelanguage.googleapis.com/v1beta/openai`
- OpenAI: `https://api.openai.com/v1`

Use a standard text-capable model for EOD, mail drafting and workplace workflows. Live-audio, embedding-only and moderation models are not substitutes for general chat. Set native function calling in the model's Advanced Params if supported. Provider limits and available models vary by account. Never paste a key into documentation or the repository.

### Knowledge and MCP

Configure an embedding model under the administrator's document/retrieval settings. For example, a local Ollama-compatible embedding model can be installed with `ollama pull all-minilm`, then selected through the Ollama embedding engine with the correct Ollama URL. Reindex existing documents if the embedding model changes. Company MCP servers are configured through **Admin Settings → Integrations → External Tool Servers → MCP (Streamable HTTP)**. Use authenticated endpoints, least-privilege access and approval for sensitive external actions.

## 5. Data and company production

| Data                        | Default source installation location |
| --------------------------- | ------------------------------------ |
| SQLite application database | `backend/data/webui.db`              |
| Uploads                     | `backend/data/uploads/`              |
| Chroma vector store         | `backend/data/vector_db/`            |
| Cache                       | `backend/data/cache/`                |
| Local session secret        | `backend/.webui_secret_key`          |

Use a dedicated PostgreSQL database and restricted application account for production. Set `DATABASE_URL` securely through your deployment's secret manager; example structure only:

```text
DATABASE_URL=postgresql://APP_USER:PASSWORD@DB_HOST:5432/zea_cowork
```

Switching the connection string does not migrate existing SQLite data. Back up and migrate data explicitly if required. PostgreSQL can also host vectors with pgvector if the extension and compatible vector configuration are available. Uploaded files still need persistent storage and independent backups.

For company deployment, configure HTTPS, internal network access, company SSO if available, permission groups, secrets management, backups, monitoring, approved LLM endpoints and isolated execution environments. Validate database migrations and multi-user access in staging before production. Configure a production secret instead of relying on a generated development key.

## Companion personal assistant

Open it with the ⏰ button under the floating robot, or search **Personal assistant** in the command palette. Every reminder type and every data source is off until the employee turns it on.

- Tasks come from Cowork tasks assigned to the employee, action items from unchecked checklist lines (`- [ ]`) in their own notes, and meetings from the calendars they can see. Notes and calendar also require the administrator's feature permission.
- Preferences, custom reminders and 30 days of history are stored in the application database (`companion_*` tables) and are private to each employee. The tables are created by a migration at backend startup, so take a backup before updating an existing deployment.
- Reminders appear only while Zea Cowork is open in a browser with command mode on. The app checks once a minute.

## Voice hologram and hand control

Voice mode shows a golden hologram core. **Hand control** (top left) uses the camera to move it: pinch and drag to rotate, pinch with both hands to resize, swipe an open palm to spin, hold a fist to reset. It is off until switched on, and the button is hidden when there is no camera or access is blocked. Tracking runs entirely in the browser using the files in `static/mediapipe/`; no camera frames are sent to the server. Browsers allow camera use only on `localhost` or HTTPS. Gesture logic check: `node test/voice-gestures.mjs`.

Pinch with both hands and pull them apart to open the sphere up: the outer shells spread past the screen and reveal the core inside. Push them together to close it, or hold a fist to reset.

With hand control on, hold one hand in a shape until its ring fills: open palm held still stops the assistant talking, two fingers (V) mutes or unmutes, thumbs up sends what you have said without waiting for silence, and thumbs down discards it. Only the shapes that apply at that moment are listed on screen. Send and discard are not available in realtime calls, which detect the end of a turn themselves.

## Appearance and performance

Command Mode → **Appearance** (or the Operator Console's "Appearance…" button) opens one panel for the theme (Zea macOS is the default; Zea Kali Linux is the other choice), Light/Dark/System mode, a macOS accent colour, glass strength (Solid, Subtle, Standard, Vivid), motion, and **Performance mode** (Off, Auto or On). Performance mode turns off blur and animation, and Auto does that on devices with 4 or fewer processor cores or 4 GB of memory or less. Choices are stored in the browser, per device. Reset to defaults returns to macOS, blue, Standard, Off.

The glass, macOS and Kali styles live in `src/zea-glass.css`, `src/zea-macos.css` and `src/zea-kali.css`, and performance mode in `src/zea-perf.css`. They apply in Command Mode only. Standard Mode and the Minimal theme stay flat, and a system "reduce transparency" setting gives solid panels.

Run the checks with `node test/zea-help.mjs` and `node test/voice-gestures.mjs`.

## 6. Verification and troubleshooting

For the active Docker deployment:

```powershell
docker compose ps
curl.exe -s http://127.0.0.1:3000/api/config
docker compose exec -T ollama ollama list
```

For the separate native Windows development deployment:

```powershell
curl.exe -s http://127.0.0.1:8080/api/config
curl.exe -s http://127.0.0.1:11434/api/tags
```

The first command should return healthy application configuration with the Zea Cowork name. The second should list installed Ollama models. From the frontend, test Cowork Home, task persistence, EOD drafts/submission, generating and downloading all five supported file types, and team permissions.

Run the productivity tests (with the development backend dependencies and secret configured):

```powershell
$env:PYTHONPATH = "$PWD\backend"
.\.venv-official\Scripts\python.exe -m unittest discover -s test/cowork -v
```

| Issue                                 | Resolution                                                                                                                                  |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Loading screen stays visible          | Confirm backend port 8080 is ready and the frontend API proxy responds                                                                      |
| Windows Application Control error     | Use company-approved signed Python and dependencies; contact IT if a native library is blocked                                              |
| Docker pipe/daemon error              | Run `docker desktop start`, wait for the Desktop status to be running and verify the Server section of `docker info` before running Compose |
| No model appears                      | Check Ollama `/api/tags` or verify the external provider connection                                                                         |
| Context window too small              | For Ollama, increase `num_ctx` in model Advanced Params within hardware/model limits                                                        |
| HTTP 429 / TPM limit                  | Reduce prompt/output size and unnecessary tool context, or use a model/account with appropriate rate limits                                 |
| Gemini audio-only error               | Select a standard text-capable Gemini model, not a Live/native-audio endpoint                                                               |
| Embedding download failure            | Configure an approved local embedding service or restore network access; test document retrieval                                            |
| Browser Python package download error | Use the direct Vite dev command for the existing workspace; complete Pyodide setup before relying on browser code execution                 |

`CHANGELOG.md` is consumed by the backend and packaging/release pipeline. Retain it and the license/security notices even though there are only two maintained user-facing documents: `README.md` and this running guide.

## Intelligence OS — neural map, workbench and cinematic themes

- Open the floating companion's network button, or Ctrl+K → Neural intelligence map. Inspect the selected model, active conversation tasks and artifacts, and up to 12 recorded tool/status events. Select nodes to inspect status or open the related workspace; zoom/rotation controls work without WebGL. The map is a visualization of recorded activity, not model internals.
- In Artifacts, use Files to select a code block, Source editor for an in-memory draft (download it before leaving the workbench), Preview draft for supported client React, Compare versions for matching filenames, and Table preview for CSV/TSV text. Float panel makes the workbench movable and resizable where the host layout supports it; Expand / dock uses browser full screen. Existing source exports and isolated previews remain available. Server-side Next.js APIs and arbitrary language execution are not implemented. Draft editing never changes the saved chat.
- Select Zea macOS or Zea Kali Linux in the sidebar, the command palette or Appearance. Choose Full/Subtle effects, Motion off, and Auto/High quality/CPU graphics independently. Minimal suppresses core motion. Preferences are browser-local; graphics settings do not affect inference.

## Source delivery and importing generated projects

Website implementation requests now receive explicit source-delivery instructions: complete named fenced code blocks, not just a claimed interpreter directory. The model may still truncate or omit content; a preview is not proof of a real build.

If an assistant reports a folder such as /mnt/uploads/bakery-nextjs, open Artifacts → Import project → enter that folder → Import interpreter folder. This reads supported text source files from the current permitted interpreter session, with a size and file-count limit. If the folder was never created or the session is gone, the UI reports that instead of inventing files. Alternatively choose a local project directory. Imports are temporary workbench views; export the source ZIP before closing. No server npm install or arbitrary project execution occurs.

Select Files to inspect code; select Run website for an isolated client-side preview, or Run HTML preview for a standalone HTML file. Missing local imports and likely placeholders are flagged. Full Next.js server/API routes, package installation and production build validation remain pending.

## Source mode versus Python interpreter

For software generation, select **Source** in the composer (the previous ambiguous Code button is now **Run Python**). Explicit coding requests such as "generate a code for building a POS" automatically use source delivery: the backend disables the built-in interpreter for that request and instructs the model to return named fenced files. Python calculations and ordinary execution requests continue to use the interpreter when enabled. If the model returns only prose, unfenced text, or shell commands without a complete code fence, Zea marks source delivery incomplete instead of claiming a project was produced. This is a source-format check, not a successful compilation or production validation. Prefer a new chat and a small complete first version if a model reaches its context/output quota.

## Artifact preview compatibility

The browser-only project preview now initializes static imports before module bodies (including imports written after declarations), reports the failing module/import chain, and includes local pinned Lucide React, Framer Motion and Canvas Confetti dependencies. It supports basic React App entry files and Next.js App/Pages Router client previews. Third-party licenses are served under /licenses/artifact-runtime/. Unsupported packages, Next.js API/server routes and arbitrary native executables are not run in the company server; export the source to a suitable development environment.

Source artifacts and folder import support a wider range of textual source files, including Python, Java, C/C++, C#, Go, Rust, Kotlin, Swift, PHP, Ruby, SQL, shell, Vue, Svelte and others. Language source editing/export is independent of browser preview support. Binary or secret/configuration paths excluded by the import safety filters are not imported. No npm scripts from generated projects are executed.

## Preview dependency registry and project validation

Zea builds a local, pinned browser-package registry during npm run build/dev (and Docker builds). The current allowlist includes clsx, tailwind-merge, class-variance-authority, Radix UI primitives, react-hook-form, Zod, Zustand including common subpaths, date-fns, Recharts, React JSX runtime, and the existing Lucide/Framer Motion/Confetti libraries. Bundles are only loaded when referenced by generated source. Add approved browser dependencies to package.json/package-lock.json and scripts/prepare-artifact-packages.mjs, rebuild, and test before expanding the registry. No model-generated npm install or package lifecycle execution occurs. License notices accompany the bundles.

The workbench now accepts named web source files from arbitrary safe project subdirectories (including stores), recognizes simple dynamic App Router routes, supports basic client-compatible async page rendering, and uses ephemeral preview storage without exposing the platform's storage. Literal Tailwind theme settings and CSS are compiled within the isolated browser preview. Before rendering, the local syntax validator reports file/line errors; choose a diagnostic to open the source editor or copy repair instructions. Run website and Download website ZIP use local drafts without altering the saved chat. Routes with errors do not remove the route selector.

This is a compatibility preview, not a general-purpose Next.js server or native-language compiler. Unknown packages are reported explicitly; server APIs, real payments, external networking, arbitrary package installation, and native language execution remain outside this runner. All language source artifacts can still be viewed, edited and exported.

## Live artifact repair from chat

Run a website once with Auto-update from chat enabled. If the assistant returns completed named source files in the same conversation, Zea merges the new revisions into the existing project, retains unrelated files, revalidates the project and refreshes the open preview at the current route where possible. Incomplete streaming responses do not trigger rebuilds. Imported projects retain their imported baseline and include new named source revisions from the conversation, rather than being replaced by old chat artifacts.

Use **Ask AI to fix** beside a syntax or dependency diagnostic to insert a repair request into the originating chat composer for review and sending. Short repair requests such as "fix this error" also include the current diagnostics when available. The repair prompt requests complete corrected files using their existing filename, rather than a new project. The original chat records and previous source revisions remain available. No model request is sent until the user sends the composer message, and no arbitrary project dependencies are installed automatically.

## Zea animated robot companion

The floating Command Mode companion now uses an original lightweight SVG robot instead of the small particle sphere. Its face and signal lights reflect actual chat state; realtime voice levels drive its speaking mouth and listening ring when available. Click the robot to unfold the existing holographic intelligence display. Drag by its handle, minimize to a small robot icon, and restore with a tap. Motion off, Subtle effects and reduced-motion preferences are respected. The robot requires no GPU; the expanded hologram retains its existing graphics settings.
