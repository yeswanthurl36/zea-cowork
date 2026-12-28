# Zea Computer Use: progress

Statuses: NOT STARTED, IN PROGRESS, IMPLEMENTED, TESTING, VERIFIED, BLOCKED.
Nothing is VERIFIED without a passing automated test and, for desktop behaviour, a real run on the target OS.

| Item | Status | Notes |
|---|---|---|
| Phase 0 architecture audit | IMPLEMENTED | `ZEA_ARCHITECTURE_AUDIT.md`. Freefall `src/`, `protocol/`, `clients/` not yet read; no Freefall code has been copied. |
| Implementation plan, feature matrix | IMPLEMENTED | this folder |
| Slice 1: action validation + risk policy (`utils/computer_use/actions.py`) | VERIFIED | 6 unit tests |
| Slice 1: engine, observe/plan/gate/act/verify, Dry-run/Guide/Drive, pause/resume/stop, takeover, stuck detection (`engine.py`) | VERIFIED | 16 unit tests with a fake desktop and a scripted model |
| Slice 1: agent hub, one-time pairing, per-user isolation, stop-on-disconnect (`hub.py`) | VERIFIED | 12 unit tests |
| Slice 1: desktop agent for Windows (`static/zea-agent/zea_agent.py`) | TESTING | Real screen capture measured (190 ms, 87 KB at 1280x720); click scaling, unknown-action refusal and mouse-takeover detection tested with a fake mouse. **Real mouse/keyboard input has not been exercised.** |
| Slice 1: backend router, DB tables, migration | TESTING | Migration ran on the real database and the app started healthy. **The HTTP/WebSocket endpoints have not been exercised end to end**: that needs a login for a test account (see below). |
| Slice 1: Computer Use page + sidebar entry | IMPLEMENTED | Formatted, translation keys generated. Not yet opened in a browser. |
| Slice 1: real model call through the Zea gateway with a screenshot | NOT VERIFIED | |
| Slice 2: screen understanding (UI Automation tree, OCR, diff) | NOT STARTED | |
| Slice 3: settings, model roles, onboarding, retention | NOT STARTED | |
| Slice 4: voice | NOT STARTED | no STT/TTS exists in this fork |
| Slice 5: MCP server | NOT STARTED | |
| Slice 6: diagnostics, Docker docs | NOT STARTED | only token usage is logged today (tasks are tagged `computer_use`) |
| Slice 7: macOS + Linux | NOT STARTED | cannot be tested on this machine |
| Slice 8: background mode | NOT STARTED | the API rejects `background` instead of pretending |

## What blocks full verification of slice 1

An end-to-end test needs an authenticated API call. The test script exists
(`scratchpad/e2e_cu.py` in the working session) and uses a synthetic desktop, so no real screen is sent to a model provider.
It needs a login token for a test account. Minting one from the server secret was refused as impersonation, so it
needs either a throw-away account's API key or the account owner running the test themselves.

## Unrelated work in the same repo

Copy for email, research-report Word/PDF and the Docker lock/fonts fixes are deployed to the local app (commit `e5a790f`). Image to Excel is not started.
