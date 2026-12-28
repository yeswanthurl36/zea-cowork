"""Instant commands: simple requests that run directly, with no model call (so no delay, no tokens, no free-quota use).

"scroll down", "next tab", "press ctrl+l", 'type "hello"', "open notepad", and several joined with "then" or ";".
Only an exact match counts. Anything else goes to the model. Every resulting action still goes through the normal
validation, deny list and confirmation steps: an instant command is not a way around the safety gate.
"""

from __future__ import annotations

import re

MAX_STEPS = 6

# phrase -> keys
SHORTCUTS = {
    'next tab': ['ctrl+tab'],
    'previous tab': ['ctrl+shift+tab'],
    'prev tab': ['ctrl+shift+tab'],
    'new tab': ['ctrl+t'],
    'close tab': ['ctrl+w'],
    'go back': ['alt+left'],
    'back': ['alt+left'],
    'go forward': ['alt+right'],
    'forward': ['alt+right'],
    'refresh': ['f5'],
    'reload': ['f5'],
    'zoom in': ['ctrl+='],
    'zoom out': ['ctrl+-'],
    'select all': ['ctrl+a'],
    'copy': ['ctrl+c'],
    'paste': ['ctrl+v'],
    'cut': ['ctrl+x'],
    'undo': ['ctrl+z'],
    'redo': ['ctrl+y'],
    'save': ['ctrl+s'],
    'find': ['ctrl+f'],
    'enter': ['enter'],
    'escape': ['escape'],
    'page down': ['pagedown'],
    'page up': ['pageup'],
    'go to the top': ['ctrl+home'],
    'go to the bottom': ['ctrl+end'],
}

_SCROLL = re.compile(r'^scroll\s+(up|down|left|right)(?:\s+(\d{1,2}))?$')
_PRESS = re.compile(r'^press\s+([a-z0-9_+\-]{1,40})$')
_TYPE = re.compile(r'^type\s+(?:"([^"]{1,500})"|\'([^\']{1,500})\')$', re.IGNORECASE)
# An app name is at most three short words and contains no sentence words: "open chrome and search for ..." is a
# real task for the model, not an app called "chrome and search for ...".
_OPEN = re.compile(r'^open\s+([\w.\-()&]{1,30}(?:\s+[\w.\-()&]{1,30}){0,2})$')
_NOT_AN_APP = {
    'and',
    'then',
    'for',
    'to',
    'the',
    'with',
    'in',
    'on',
    'at',
    'search',
    'find',
    'go',
    'click',
    'type',
    'my',
}
_SPLIT = re.compile(r'\s*(?:;|\bthen\b)\s*', re.IGNORECASE)


def _one(part: str, original: str):
    lowered = part.strip().lower().rstrip('.')
    if lowered in SHORTCUTS:
        return {'kind': 'key', 'keys': list(SHORTCUTS[lowered]), 'reason': lowered}
    if match := _SCROLL.match(lowered):
        steps = int(match.group(2) or 1) * 5
        direction = match.group(1)
        return {
            'kind': 'scroll',
            'dy': steps if direction == 'down' else -steps if direction == 'up' else 0,
            'dx': steps if direction == 'right' else -steps if direction == 'left' else 0,
            'reason': lowered,
        }
    if match := _PRESS.match(lowered):
        return {'kind': 'key', 'keys': [match.group(1)], 'reason': lowered}
    if match := _TYPE.match(part.strip()):
        return {'kind': 'type', 'text': match.group(1) or match.group(2), 'reason': 'type text'}
    if (match := _OPEN.match(lowered)) and not (set(match.group(1).split()) & _NOT_AN_APP):
        return {'kind': 'open_app', 'name': match.group(1).strip(), 'reason': f'open {match.group(1).strip()}'}
    return None


def parse_instant(goal: str):
    """The actions for an instant command, or None when the goal needs the model."""
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 600:
        return None
    # Quoted text may contain "then" or ";": hide it while splitting into steps.
    quoted: list[str] = []

    def hide(match):
        quoted.append(match.group(0))
        return f'\x00{len(quoted) - 1}\x00'

    hidden = re.sub(r'"[^"]*"|\'[^\']*\'', hide, goal.strip())
    parts = [re.sub(r'\x00(\d+)\x00', lambda m: quoted[int(m.group(1))], p) for p in _SPLIT.split(hidden) if p.strip()]
    if not 1 <= len(parts) <= MAX_STEPS:
        return None
    actions = []
    for part in parts:
        action = _one(part, goal)
        if action is None:
            return None
        actions.append(action)
    return actions
