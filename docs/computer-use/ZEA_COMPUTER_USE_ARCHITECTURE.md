# Zea Computer Use: architecture

```
Browser: Computer Use page            External AI tools (Claude Code, Cursor, Codex)
   |  HTTPS + the user's Zea token        |  MCP over HTTP, bearer token / API key
   v                                      v
Zea backend  /api/v1/computer-use  (routers/computer_use.py)
   |  validate + risk policy + privacy rules + metrics (utils/computer_use/*)
   |  models: Zea's existing gateway (generate_chat_completion): OpenRouter, AnyRouter, Gemini, Ollama...
   |  server-side OCR (rapidocr, already in the image)
   |  tables: computer_use_task, computer_use_action
   v  outbound, authenticated WebSocket, opened by the agent with a one-time pairing code
Desktop agent (Python, host OS)  static/zea-agent/zea_agent.py
   screen capture (mss), mouse/keyboard (pyautogui), windows (Win32), accessibility tree (UI Automation)
```

## Modules

| Module                              | Responsibility                                                                                                                                                 |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `utils/computer_use/actions.py`     | The only allowed actions, strict validation, risk policy, redaction. Nothing a model returns reaches a desktop without passing here.                           |
| `utils/computer_use/engine.py`      | Planner, executor and verifier loop. Modes: dry run, guide, drive. Pause, resume, stop, takeover, stuck detection, confirmation gate, OCR hook, excluded apps. |
| `utils/computer_use/hub.py`         | Agent connections, one-time pairing codes, one active task per user, stop-on-disconnect.                                                                       |
| `utils/computer_use/settings.py`    | Per-user settings (model roles, privacy, retention, Beta switch) and task metrics.                                                                             |
| `utils/computer_use/vision.py`      | OCR of the screenshot on the server.                                                                                                                           |
| `utils/computer_use/mcp.py`         | MCP protocol only (initialize, tools/list, tools/call). Tool behaviour is supplied by the router.                                                              |
| `routers/computer_use.py`           | REST, the agent WebSocket, the MCP endpoint, persistence, history retention, diagnostics.                                                                      |
| `static/zea-agent/zea_agent.py`     | The desktop side. Re-validates every action and refuses anything unknown.                                                                                      |
| `src/lib/components/computer-use/*` | Page, settings and diagnostics panel, voice and Live mode (browser speech).                                                                                    |

## The agent loop (Drive)

1. **Observe:** the agent returns a downscaled JPEG, the active window, open windows, numbered UI Automation elements, whether a password field has focus, and a before/after change score. If fewer than 8 elements are found and OCR is on, the server adds OCR text as elements.
2. **Plan:** the planner/vision model gets the goal, the last 8 steps with their outcome, the element list and the screenshot, and returns one JSON action.
3. **Gate:** the action is validated; password typing is refused; `risk` is assessed; sensitive steps wait for the user's click.
4. **Act:** the agent executes it (and checks that the user has not moved the mouse).
5. **Verify:** observe again; "finish" only completes the task after a separate verification call (the decision model, if one is set) agrees from a fresh screenshot.

## Design decisions

- **Python agent, outbound connection.** Docker cannot drive a host desktop. The agent connects out like Tether does, so the user's PC opens no port.
- **No new model gateway.** Models are called through `generate_chat_completion` with the user's own access. Keys never leave the server.
- **Elements before pixels.** UI Automation ids first, then OCR text, then coordinates from the screenshot.
- **State in memory, history in the database.** A run lives in one process; only descriptions and numbers are persisted.
