# Zea Computer Use: API

All routes are under `/api/v1/computer-use` and need the user's normal Zea bearer token (or API key), except the agent WebSocket, which uses a one-time pairing code.

| Method and path                              | Purpose                                                                                                                                                                           |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /status`                                | Supported modes, agent connection, active task id.                                                                                                                                |
| `POST /pair`                                 | A single-use pairing code (valid 10 minutes, at most 5 unused per user).                                                                                                          |
| `WS /agent/connect`                          | The desktop agent. Refuses any connection that sends an `Origin` header (browsers do), then needs a valid code.                                                                   |
| `POST /agent/disconnect`                     | Drop the user's agent.                                                                                                                                                            |
| `POST /tasks`                                | Start a task: `goal`, `mode` (`dry_run`, `guide`, `drive`), `model_id`, optional `decision_model_id`, `confirm_every`. 409 if no agent or a task is running; 403 if switched off. |
| `GET /tasks`, `GET /tasks/{id}`              | History; one task with its actions and, while running, a live preview, pending confirmation and guide steps.                                                                      |
| `POST /tasks/{id}/pause`, `/resume`, `/stop` | Control a running task.                                                                                                                                                           |
| `POST /tasks/{id}/confirm`                   | `{action_id, approve}` for a sensitive step.                                                                                                                                      |
| `POST /stop-all`                             | Emergency stop for the user's running task.                                                                                                                                       |
| `DELETE /tasks/{id}`, `DELETE /tasks`        | Delete one task or all history.                                                                                                                                                   |
| `GET/PUT /settings`                          | `enabled`, `planner_model`, `decision_model`, `fallback_models`, `free_models_only`, `confirm_every`, `use_ocr`, `retention_days`, `excluded_apps`.                               |
| `GET /models`                                | The user's existing models and whether each is known to read images.                                                                                                              |
| `POST /health`                               | `{model_id}`: tests a model's connection and whether it accepts an image.                                                                                                         |
| `GET /diagnostics`                           | Success rate, retry rate, average latencies, calls and tokens for the last 200 tasks, agent and engine health.                                                                    |
| `POST /mcp`                                  | MCP server (JSON-RPC 2.0 over streamable HTTP, JSON responses). Rate limited to 120 calls per minute per user.                                                                    |

## Task states

`queued`, `running`, `paused`, `waiting_confirmation`, `completed`, `failed`, `stopped`, `needs_input`. `completed` means the result was verified from a screenshot.

## MCP tools

`computer_get_screen`, `computer_get_active_window`, `computer_get_accessibility_tree`, `computer_click`, `computer_move_mouse`, `computer_type`, `computer_press_key`, `computer_scroll`, `computer_execute_task`, `computer_get_task_status`, `computer_cancel_task`.

Direct actions use the same validation, password guard, excluded-app rule and sensitive-step policy as the page. A sensitive action is refused with a message telling the caller to ask the user to approve it in Zea. They are refused while a task is running, and each one is recorded in the user's history.

```
claude mcp add --transport http zea-computer-use https://YOUR-ZEA/api/v1/computer-use/mcp --header "Authorization: Bearer YOUR_API_KEY"
```

## Agent protocol (version 1)

Agent to server: `{"type":"hello","version":1,"code":"ABCD-EFGH","name":..,"os":..,"screen":{..}}`, then `heartbeat` every 15 s, `reply` messages and `emergency_stop`. Server to agent: `{"type":"cmd","id":..,"cmd":"observe"}` and `{"type":"cmd","id":..,"cmd":"act","action":{..},"space":[w,h]}`. Silence for 60 s ends the connection.
