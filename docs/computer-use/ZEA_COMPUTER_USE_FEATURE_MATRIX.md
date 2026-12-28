# Zea Computer Use: feature and platform matrix

Legend: Reuse = exists in Zea; New = must be built; Limit = platform limitation. Status is NOT STARTED for every New item.

| Capability | Windows | macOS | Linux | Source |
|---|---|---|---|---|
| Screen capture (full, window, region, multi-monitor, high-DPI) | New, no OS prompt | New, needs Screen Recording permission | New, X11 ok; Wayland restricted | New (`mss`) |
| Mouse / keyboard / scroll / drag | New | New, needs Accessibility permission | X11 ok; Wayland blocked | New |
| Window list / focus / app launch | New | New | New (X11) | New |
| Accessibility tree | UI Automation | AX API | AT-SPI | New, per platform |
| OCR | New | New | New | `rapidocr` already in the lock file |
| Vision model | Reuse | Reuse | Reuse | Zea model gateway (OpenRouter, AnyRouter, Gemini, Ollama) |
| Planner / decision / executor / verifier | New | New | New | New, platform independent |
| Dry-run | New | New | New | New |
| Drive | New | New | New | New |
| Guide (overlay, never acts) | New | New | New | New |
| Background (acts without taking the user's mouse) | Limit: per app only (UIA patterns, browser automation) | Limit: per app only | Limit: per app only | New; must never be claimed as general |
| Live voice, push-to-talk, TTS | New | New | New | No STT/TTS in this fork; new engines |
| MCP server | New | New | New | MCP **client** exists (`utils/mcp`); server is new |
| Realtime link to the desktop agent | Reuse pattern | Reuse pattern | Reuse pattern | Tether |
| Auth, user settings, history storage | Reuse | Reuse | Reuse | Existing auth, `user.settings`, new tables |
| Kill switch, confirmation gate, audit log | New | New | New | New |
| Docker (server side only) | Reuse compose | Reuse | Reuse | Agent runs on the host, not in Docker |
