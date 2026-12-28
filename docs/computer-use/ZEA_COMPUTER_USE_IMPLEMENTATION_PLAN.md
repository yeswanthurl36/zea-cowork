# Zea Computer Use (Beta): implementation plan

Written 2026-12-28 after the Phase 0 audit (`ZEA_ARCHITECTURE_AUDIT.md`). Status of each slice is tracked in `ZEA_COMPUTER_USE_PROGRESS.md`.

## Honest scope

The full brief (three operating systems, live voice, MCP server, background mode, diagnostics, Docker, 12 end-to-end scenarios) is a multi-month product. It cannot be delivered or _verified_ in one working session, and nothing will be marked VERIFIED without a passing test. The work is therefore cut into vertical slices, each shippable, tested and deployed before the next starts. Windows comes first because that is the user's machine and the only OS that can be tested here; macOS and Linux adapters follow behind the same interface.

## Architecture decision

```
Browser (Zea UI, new "Computer Use" page)
        |  HTTPS / websocket (existing auth)
Zea backend (new router /api/v1/computer-use, new tables)  -- uses the existing model gateway
        |  outbound authenticated websocket (Tether pattern: no inbound port on the user's PC)
Desktop agent (Python, runs on the host OS)  -- capture, input, windows, accessibility, OCR
```

- **Desktop agent language: Python.** The repo is Python-first, `rapidocr` and `mss` are available, and the agent can reuse Tether's framing. A native Swift/Tauri shell can wrap it later. Electron/Tauri are not needed for slice 1.
- **No new model gateway.** The planner, decision and vision roles call `routers/openai.py` / `routers/ollama.py` through a thin adapter, using the user's existing provider connections. Keys stay on the server and are never sent to the desktop agent.
- **One execution engine.** The UI, the voice path and the MCP server all call the same `submit_action` function, which applies the same validation and confirmation gate.
- **Agent loop:** observe (screenshot + accessibility tree) -> plan next action(s) -> safety gate -> execute -> observe again -> verify by comparing before/after -> continue or stop. "Done" requires a verified screen state, not just a model message.

## Slices

| #   | Slice                                            | Delivers                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | Needs                                         |
| --- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------- |
| 1   | **Foundation + Windows Drive/Dry-run/Guide MVP** | New "Computer Use (Beta)" page; desktop agent (Windows) connecting to the backend; screenshot, click, double/right click, type, key combos, scroll, window list/focus, app launch; model-driven plan->act->verify loop with a vision model from the user's existing providers; Dry-run (plan only), Drive (acts), Guide (overlay text only, never acts); Pause/Resume/Stop and a global kill hotkey; confirmation gate for sensitive actions; task + action history tables; unit tests with a fake desktop, plus a real Windows smoke test | decision: where the agent is installed from   |
| 2   | Screen understanding                             | UI Automation tree first, OCR second, vision third, coordinates last; before/after diff verification                                                                                                                                                                                                                                                                                                                                                                                                                                       | rapidocr, pywinauto                           |
| 3   | Settings, model roles, onboarding, retention     | per-role model choice, provider health check, capability check, privacy settings, first-run permission test, screenshot retention policy                                                                                                                                                                                                                                                                                                                                                                                                   | -                                             |
| 4   | Voice                                            | push-to-talk, streaming STT, TTS, Live mode with interruption                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | new STT/TTS engines (none exist in this fork) |
| 5   | MCP server                                       | expose the same tools, bearer-token auth, same safety gate                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | `mcp` package                                 |
| 6   | Diagnostics + Docker docs                        | latency timings, token/cost counters, health; compose additions for server side only                                                                                                                                                                                                                                                                                                                                                                                                                                                       | -                                             |
| 7   | macOS + Linux adapters                           | per-platform capture/input/permissions, capability matrix                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | those machines to test on                     |
| 8   | Background mode                                  | per-app only (UIA patterns / browser automation), reported as limited                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | -                                             |

## Safety rules enforced in slice 1 (not deferred)

- The server validates every model-generated action against an allow-list of types and argument ranges before it reaches the agent; anything else is rejected.
- Sensitive actions require an explicit user confirmation in the UI: send/submit, payment, delete, install, credentials, security settings, irreversible operations. Password fields are never typed into.
- Kill switch: a Stop button, a global hotkey on the agent, and automatic stop if the agent or backend connection drops or the user moves the mouse during Drive (takeover detection).
- One active task per user; rate limits; authenticated websocket bound to the user session with origin checks.
- Audit log of every action with sensitive text redacted. Screenshots are kept in memory only and not stored by default.

## Open decisions for the product owner

1. Slice 1 target: Windows only first (recommended). OK?
2. Which vision-capable model should be the default for testing? (Gemini is already connected.)
3. API keys are stored unencrypted in the config table today. Add encryption at rest as separate work, or leave as is?
4. Freefall source reuse is allowed (MIT). Reading its `src/freefall`, `protocol` and `clients` directories is still pending, so no code has been copied.
