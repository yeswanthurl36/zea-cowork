# Zea Computer Use: security and privacy

## What is enforced, and where

| Requirement                    | How                                                                                                                                                                                    | Verified by                             |
| ------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| Model output is untrusted      | `validate_action` allow-list with range checks. The agent validates again and refuses unknown kinds.                                                                                   | unit tests                              |
| Sensitive steps need consent   | `assess_risk` (model's own `risk` flag, dangerous keys, sensitive words in the target, reason or window title) pauses for a click. "Ask before every step" is available for certainty. | unit tests                              |
| Voice cannot approve           | Spoken commands can stop, pause, resume and decline; only a click on **Allow** approves.                                                                                               | code review (browser logic)             |
| No passwords typed             | A focused password field (UI Automation) blocks typing; the model's `is_password` is refused; password element names are never read.                                                   | unit tests                              |
| Kill switch                    | Stop button, "Stop everything", `POST /stop-all`, spoken "stop", the mouse in the top-left corner, Ctrl+C in the agent, moving the mouse during Drive.                                 | unit tests (takeover, stop)             |
| Lost connection ends the task  | `hub.detach` stops the running task when the agent drops.                                                                                                                              | unit tests                              |
| Per-user isolation             | Agents, tasks, settings and MCP calls are all keyed by the authenticated user; another user's task id returns 404.                                                                     | unit tests (hub); API not yet run live  |
| Pairing                        | Single use, 10-minute expiry, 5 unused per user, 31-character unambiguous alphabet, 1 s delay on a bad code.                                                                           | unit tests                              |
| Cross-site WebSocket hijacking | `/agent/connect` rejects any request with an `Origin` header.                                                                                                                          | code review; live test not yet run      |
| Excluded applications          | A window whose title matches stops the task before OCR, preview, storage or any model call.                                                                                            | unit test                               |
| Screenshots not kept           | Held in memory for the live preview only. History stores action descriptions; typed text only as a length; metrics are numbers.                                                        | unit tests (redaction, metrics)         |
| Retention                      | `retention_days` (default 30, 0 = keep) deletes finished tasks when the user starts a new one. Users can delete one task or all.                                                       | code review; not yet run against the DB |
| Rate limits                    | MCP: 120 calls a minute per user. One running task per user.                                                                                                                           | code review                             |
| Beta switch                    | `enabled` is checked by the server for tasks and by MCP, not only by the page.                                                                                                         | unit test (setting); live not yet run   |
| No surprise paid models        | The fallback chain contains only models the user listed; with "free models only" any model whose id does not end in `:free` is refused when settings are saved and when a task starts. | unit tests                              |
| Secrets                        | Model keys stay in Zea's existing configuration and are never sent to the agent or to MCP callers.                                                                                     | design                                  |

## Known gaps

- **Sensitive-step detection is heuristic.** It reads the step description and window title, not the whole screen.
- **Stored API keys are not encrypted at rest** in this fork's database (found in the Phase 0 audit). Not changed in this work, by decision.
- **Screens are sent to the model provider the user chose** (their own connection). The page says so. Use a local Ollama vision model to keep them on the machine.
- **Browser speech recognition** may send audio to the browser vendor's speech service.
- **No live end-to-end run of the API yet.** The HTTP and WebSocket layers have been compiled and linted, the migrations ran, and the logic behind them has unit tests, but the endpoints themselves have not been exercised with a login.
- Pairing state is in memory, so one Zea worker is assumed.
