# Running Zea Cowork

Current source version: **0.13.5**. Last updated: **4 December 2026**. Run commands from the repository root unless a step says otherwise.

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

| Data | Default source installation location |
|---|---|
| SQLite application database | `backend/data/webui.db` |
| Uploads | `backend/data/uploads/` |
| Chroma vector store | `backend/data/vector_db/` |
| Cache | `backend/data/cache/` |
| Local session secret | `backend/.webui_secret_key` |

Use a dedicated PostgreSQL database and restricted application account for production. Set `DATABASE_URL` securely through your deployment's secret manager; example structure only:

```text
DATABASE_URL=postgresql://APP_USER:PASSWORD@DB_HOST:5432/zea_cowork
```

Switching the connection string does not migrate existing SQLite data. Back up and migrate data explicitly if required. PostgreSQL can also host vectors with pgvector if the extension and compatible vector configuration are available. Uploaded files still need persistent storage and independent backups.

For company deployment, configure HTTPS, internal network access, company SSO if available, permission groups, secrets management, backups, monitoring, approved LLM endpoints and isolated execution environments. Validate database migrations and multi-user access in staging before production. Configure a production secret instead of relying on a generated development key.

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

| Issue | Resolution |
|---|---|
| Loading screen stays visible | Confirm backend port 8080 is ready and the frontend API proxy responds |
| Windows Application Control error | Use company-approved signed Python and dependencies; contact IT if a native library is blocked |
| Docker pipe/daemon error | Run `docker desktop start`, wait for the Desktop status to be running and verify the Server section of `docker info` before running Compose |
| No model appears | Check Ollama `/api/tags` or verify the external provider connection |
| Context window too small | For Ollama, increase `num_ctx` in model Advanced Params within hardware/model limits |
| HTTP 429 / TPM limit | Reduce prompt/output size and unnecessary tool context, or use a model/account with appropriate rate limits |
| Gemini audio-only error | Select a standard text-capable Gemini model, not a Live/native-audio endpoint |
| Embedding download failure | Configure an approved local embedding service or restore network access; test document retrieval |
| Browser Python package download error | Use the direct Vite dev command for the existing workspace; complete Pyodide setup before relying on browser code execution |

`CHANGELOG.md` is consumed by the backend and packaging/release pipeline. Retain it and the license/security notices even though there are only two maintained user-facing documents: `README.md` and this running guide.
