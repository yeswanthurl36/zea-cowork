# Zea Cowork architecture audit (Phase 0)

Status: IMPLEMENTED (read-only audit, no product code changed). Date: 2026-12-28.
Everything below was checked in the repository unless marked **UNVERIFIED**.

## 1. Stack

| Area              | Finding                                                                                                                                                                                                                                                               |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Frontend          | SvelteKit, Svelte 5 in legacy syntax, TypeScript. Routes under `src/routes/(app)/` (home, workspace, notes, calendar, automations, admin, playground). Cowork UI is `src/lib/components/home/Home.svelte`, API client `src/lib/apis/cowork/index.ts`.                 |
| Backend           | FastAPI (`backend/open_webui/main.py`), routers under `backend/open_webui/routers/`, Python 3.12.                                                                                                                                                                     |
| Database          | SQLAlchemy async + Alembic migrations (`backend/open_webui/migrations/versions`). SQLite in the local deployment, Postgres supported. Cowork tables: `cowork_task`, `cowork_report`, `cowork_artifact`.                                                               |
| Auth              | Existing token auth (`get_verified_user`, roles `admin`/`user`), per-user `settings` JSON (extra keys allowed).                                                                                                                                                       |
| Realtime          | `python-socketio` (`backend/open_webui/socket/main.py`), optional Redis manager (`zea-redis`). Separate **Tether** websocket (`routers/tether.py`, `utils/tether.py`).                                                                                                |
| Desktop framework | **None.** No Electron/Tauri/native app exists in the repo.                                                                                                                                                                                                            |
| Docker            | `Dockerfile`, `docker-compose.yaml` (project `open-webui-main`, data volume `zea-cowork-data`, optional Caddy `lan-https` profile). Python deps are installed from hash-pinned `backend/requirements.lock` (regenerate with `backend/update-locks.sh`; CI checks it). |
| Tests             | `test/cowork/test_artifacts.py` (unittest, 34 tests), Playwright dependency exists for the backend (web loaders), CI: Ruff, Frontend build, Docker build, lock check.                                                                                                 |

## 2. Reusable components

- **Tether** (`utils/tether.py`, `routers/tether.py`): an authenticated reverse connection where a program on the _user's own machine_ connects out to the server, declares services (`openai`, `openapi`, `terminal`, `mcp`) and the server relays requests to it. This is the natural bridge for a desktop agent, because the host desktop cannot be reached from a Docker container. Connections are per user (`hub.presences(user_id)`).
- **MCP client** (`utils/mcp/client.py`, `utils/mcp/tether.py`, `utils/mcp/apps.py`): the app can already act as an MCP client, including over Tether.
- **Model gateway**: `routers/openai.py` (any OpenAI-compatible connection: OpenRouter, AnyRouter, Google Gemini) and `routers/ollama.py`. Connection URLs/keys in the `config` table (`openai.api_base_urls`, `openai.api_keys`). Models carry a `capabilities` dict (`models/models.py`). Chat completion entry: `generate_chat_completion` in `routers/openai.py`.
- **Builtin tools** (`tools/builtin.py`, registered in `utils/tools.py`): the path by which the chat model calls server-side functions (Cowork artifacts, reports).
- **Cowork module** (`routers/cowork.py`, `utils/cowork_*.py`): a clean pattern for adding a feature (router + models + tests) without touching core chat.

## 3. Gaps (must be built)

1. A native desktop agent (screen capture, mouse/keyboard, windows, accessibility). Does not exist.
2. Any speech-to-text / text-to-speech. A search of `config.py`, `main.py` and the routers found **no** Whisper/TTS/STT code in this fork, so voice is a new build, not a reuse.
3. Screen understanding (OCR, element detection). Only the chat models' own vision is available.
4. Task/action persistence tables for computer-use runs.
5. Safety layer: action allow-list, confirmation gate, kill switch, audit log.
6. Provider-level vision-capability detection is only a free-form `capabilities` dict. It is **UNVERIFIED** how reliably it is filled in for OpenRouter/AnyRouter/Gemini models.

## 4. Security findings (existing)

- **API keys appear to be stored unencrypted** in the `config` table (`openai.api_keys`): a direct read returned usable bearer keys, and a search of `config.py`, `models/config.py`, `utils/auth.py`, `routers/openai.py` and `env.py` found no encryption code. Requirement 15 says to reuse "existing secure credential management"; for this fork that means there is none to reuse. Decision needed: leave as is (keys never leave the server and are never sent to the desktop agent) or add encryption at rest as a separate piece of work.
- `CORS_ALLOW_ORIGIN='*'` is logged as a warning at startup. A remote-control feature must not be reachable from arbitrary origins; its websocket must validate the session and origin itself.
- The app container was found killed (exit 137) twice by the host; an agent that holds a desktop session must treat a lost backend connection as "stop acting".

## 5. Platform limits that shape the design

- The agent must run on the host OS (a Linux container cannot drive a Windows/macOS desktop). It connects out to the backend (Tether pattern), so no inbound ports are needed on the user's machine.
- Windows: screen capture and input are available without special permission prompts; UI Automation gives an accessibility tree. macOS: needs Screen Recording and Accessibility permissions. Linux: X11 is workable; Wayland blocks synthetic input and capture by design.
- **Background mode** (acting without moving the user's mouse/keyboard) is only possible per application, through UI Automation patterns or browser DevTools automation. It cannot be done in general. It must be reported as app-specific, never claimed as general.

## 5b. Dependency map (new)

| Need               | Candidate                                                          | License / note             |
| ------------------ | ------------------------------------------------------------------ | -------------------------- |
| Screen capture     | `mss` (Windows/Linux/macOS)                                        | MIT                        |
| Mouse / keyboard   | `pyautogui` or `pynput`, plus `pywinauto` / UIA on Windows         | BSD / LGPL: review per use |
| Accessibility tree | Windows UIA via `pywinauto`; macOS AX via `pyobjc`; Linux AT-SPI   | per platform               |
| OCR                | `rapidocr` (already in `requirements.lock`)                        | Apache-2.0                 |
| Window management  | `pygetwindow` / `pywinauto`                                        | BSD                        |
| Realtime link      | Tether-style authenticated websocket (existing)                    | -                          |
| STT / TTS (new)    | `faster-whisper` / `whisper.cpp`, `piper`                          | MIT, review model licenses |
| MCP server         | official `mcp` Python package (check whether already a dependency) | MIT                        |

## 6. Reference project

Freefall (https://github.com/walidboulanouar/freefall): **MIT license** (copyright "2026 Freefall contributors"), so code may be reused if its copyright and license notice are kept. It is a native macOS Swift app plus a Python "brain" behind a local websocket; Windows and Linux are previews. Its own architecture is planner + fast decision model + safety gate + executor, change-gated screen frames, four modes (Dry-run, Background, Drive, Guide), push-to-talk and Live voice, and an MCP server sharing the same safety gate. **Not yet verified from source:** the contents of `src/freefall/`, `protocol/` and `clients/` (only the top-level layout and README were read). Reuse decisions must wait for reading those directories.
