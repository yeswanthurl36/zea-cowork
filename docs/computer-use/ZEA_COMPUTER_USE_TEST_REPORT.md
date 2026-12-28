# Zea Computer Use: test report

Date: 2026-12-28. Results are from this session's runs; nothing here is assumed.

## Automated tests: 73 passing (Computer Use) plus 34 (documents and templates)

| Suite                                | Tests | Covers                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------ | ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test/computer_use/test_engine.py`   | 32    | Action validation, risk policy, redaction; dry run and guide never execute; drive verifies before completing; model "done" not trusted; confirmation gate; decline; stop; pause and resume; takeover; stuck detection; element ids; password guard; OCR fallback and failure; separate decision model; excluded windows never reach a model or preview; background mode refused; model timeout; a model without vision works from controls and text, each model role falls back on its own. |
| `test/computer_use/test_hub.py`      | 12    | Pairing format, single use, expiry, per-user limit; call round trip, timeout, disconnect; losing the agent stops the task; reconnect and user isolation.                                                                                                                                                                                                                                                                                                                                    |
| `test/computer_use/test_mcp.py`      | 8     | initialize, tool list (all 11 tools), notifications, screen returns image, action shaping, refusals as tool errors, no internal detail leaked, bad requests, task tools.                                                                                                                                                                                                                                                                                                                    |
| `test/computer_use/test_settings.py` | 7     | Defaults, validation, damaged data, Beta switch, metrics contain numbers only, summaries.                                                                                                                                                                                                                                                                                                                                                                                                   |
| `test/computer_use/test_fallback.py` | 13    | Free-model detection, error classification (rate limit, quota, outage vs a real error), chain building, free-only refusal of paid models, moving to the next model, sticking with the working one, all models down, other errors not swallowed.                                                                                                                                                                                                                                             |

Run with the repo's own stubs: the tests import `open_webui.utils.*` and need `python-docx`, `openpyxl`, `pypdf`, `python-pptx` and `fpdf2` for the document suites.

## Checks on real systems

| Check                                                                      | Result                                                                                                                                              |
| -------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| Screen capture on this Windows PC                                          | 1920x1080 downscaled to 1280x720, about 190 ms, about 87 KB JPEG, idle-screen change score 0.0                                                      |
| UI Automation on the foreground window                                     | 55 elements with roles and names in about 1.2 s; focused-field and password flags read                                                              |
| Click coordinate scaling, unknown action refusal, mouse-takeover detection | correct with a fake mouse                                                                                                                           |
| Server OCR (rapidocr in the container)                                     | found both test texts at the right positions, about 2 s on first run                                                                                |
| Database migrations on the real database                                   | ran; app healthy                                                                                                                                    |
| CI on the Computer Use commit                                              | Python CI, Release, Frontend Build passing; Docker `main` builds passed (a `slim` manifest-merge step failed once on a docs-only commit, transient) |
| Svelte type check                                                          | no errors in the new files (the project has about 5,000 existing ones)                                                                              |

## Not yet verified

- The REST, WebSocket and MCP endpoints with a real login (needs a test account; minting a token from the server secret was refused as impersonation).
- Real mouse and keyboard input, window focus and app launch.
- The page in a browser, including voice and Live mode.
- A real model call with a screenshot through the Zea gateway, and the provider health check.
- The 12 end-to-end scenarios in the brief. Scenario 1 to 7 need a real desktop; 8 (switching providers), 9 (vision model), 10 (MCP client), 11 (sensitive action) and 12 (history after restart) need the live API.
- macOS and Linux, and real background control.
