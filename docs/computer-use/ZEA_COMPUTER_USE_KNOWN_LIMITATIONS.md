# Zea Computer Use: known limitations (slice 1)

- **Windows only.** The agent is written for Windows; other systems get capture and clicks through the same library but no window listing, and are untested.
- **Drive mode moves your real mouse and uses your keyboard.** Use Background mode to work inside one app without that.
- **Background mode only works with apps that expose their controls to Windows** (UI Automation Invoke, Toggle, Selection, Expand and Value patterns). Games, canvases, some Electron and custom-drawn apps do not. It cannot press keys or scroll. The window must be open and not minimized, and elevated (administrator) windows cannot be operated by a normal agent.
- **Sensitive-step detection is a heuristic.** It looks at the step's own description, the model's `risk` flag and the active window title for words like send, pay, delete, password. It can miss things. Turn on "Ask me before every step" for certainty.
- **The agent cannot see inside fields.** It cannot tell that a text box is a password field unless the model says so, in which case typing is refused. It never types a password the model flags.
- **One computer and one task per user**, held in memory by one Zea process. Running several Zea workers needs the agent and the browser to reach the same worker (planned: Redis).
- **If the Zea server or the agent connection drops, the running task is stopped.** It is not resumed.
- **Pairing codes** are single use and last 10 minutes; the agent must be started again after a disconnect.
- **A model that cannot read images cannot be used**; the page warns when a model is not marked as vision-capable, and a rejected request reports that instead of failing silently.
- **Screenshots** are held in memory only and not stored. History keeps action descriptions; typed text is kept only as a character count.
- **Emergency stops:** Stop button, "Stop everything", the mouse in the top-left corner, Ctrl+C in the agent window, or moving the mouse yourself during a task. There is no global hotkey yet.
- **Not built yet:** voice and Live mode, MCP server, OCR and UI Automation element finding (the model currently works from the screenshot and window titles), diagnostics dashboard, macOS and Linux.
