"""Computer Use: the only actions a model may ask for, strict validation, and the risk policy.

Every model-generated action passes through `validate_action` before it can reach a desktop. Anything that is not
on this allow-list, or has out-of-range arguments, is rejected. The UI, the voice path and the MCP server must all
go through the same functions.
"""

from __future__ import annotations

import json
import re

MAX_TEXT = 2000
MAX_WAIT_SECONDS = 10
MAX_SCROLL = 50
KEY_NAME = re.compile(r'^[a-z0-9_+\-]{1,40}$')
APP_NAME = re.compile(r'^[\w .\-()&]{1,60}$')

# Actions that change something on the screen. 'finish' and 'ask_user' only talk to the user.
DESKTOP_ACTIONS = ('click', 'move', 'type', 'key', 'scroll', 'drag', 'open_app', 'focus_window', 'wait')
CONTROL_ACTIONS = ('finish', 'ask_user')
ALL_ACTIONS = DESKTOP_ACTIONS + CONTROL_ACTIONS

# Windows or on-screen targets that make an action sensitive. This is a heuristic, not a guarantee, so the
# confirmation setting "ask before every action" exists for users who want certainty.
SENSITIVE_WORDS = re.compile(
    r'\b(password|passcode|credential|login|log in|sign in|otp|2fa|verification code|card number|cvv|'
    r'payment|pay now|checkout|purchase|buy now|place order|confirm order|transfer|wire|'
    r'delete|remove|uninstall|install|format|erase|empty (the )?(recycle|trash)|'
    r'send|submit|publish|post|share|invite|'
    r'security|privacy|permissions?|admin|regedit|registry|firewall)\b',
    re.IGNORECASE,
)
DANGEROUS_KEYS = {'delete', 'shift+delete', 'ctrl+shift+delete', 'alt+f4', 'ctrl+alt+delete', 'win+r', 'win+x'}


class ActionError(ValueError):
    """The model asked for something that is not allowed."""


def _int(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ActionError(f'{name} must be a number')
    value = int(round(value))
    if not low <= value <= high:
        raise ActionError(f'{name} is outside the screen ({low}..{high})')
    return value


def _text(value, name, limit=MAX_TEXT):
    if not isinstance(value, str) or not value or len(value) > limit:
        raise ActionError(f'{name} must be a non-empty string of at most {limit} characters')
    if any(ord(c) < 32 and c not in '\n\t' for c in value):
        raise ActionError(f'{name} contains control characters')
    return value


def validate_action(raw, width: int, height: int) -> dict:
    """Return a clean copy of the action or raise ActionError. Coordinates are in the screenshot's own space."""
    if not isinstance(raw, dict):
        raise ActionError('The action must be an object')
    kind = raw.get('kind')
    if kind not in ALL_ACTIONS:
        raise ActionError(f'Unknown action "{kind}". Allowed: {", ".join(ALL_ACTIONS)}')
    out = {'kind': kind}
    if isinstance(raw.get('reason'), str):
        out['reason'] = raw['reason'][:300]
    if isinstance(raw.get('target'), str):
        out['target'] = raw['target'][:200]
    if raw.get('risk') in ('low', 'high'):
        out['risk'] = raw['risk']
    if kind in ('click', 'move'):
        out['x'] = _int(raw.get('x'), 'x', 0, max(0, width - 1))
        out['y'] = _int(raw.get('y'), 'y', 0, max(0, height - 1))
        if kind == 'click':
            button = raw.get('button', 'left')
            if button not in ('left', 'right', 'middle'):
                raise ActionError('button must be left, right or middle')
            out['button'] = button
            out['double'] = bool(raw.get('double', False))
    elif kind == 'type':
        if raw.get('is_password') is True:
            raise ActionError('Passwords are never typed by the agent. Ask the user to type it themselves.')
        out['text'] = _text(raw.get('text'), 'text')
    elif kind == 'key':
        keys = raw.get('keys')
        if isinstance(keys, str):
            keys = [keys]
        if not isinstance(keys, list) or not 1 <= len(keys) <= 4:
            raise ActionError('keys must be one to four key names, e.g. ["ctrl+l"]')
        cleaned = []
        for key in keys:
            key = str(key).strip().lower()
            if not KEY_NAME.match(key):
                raise ActionError(f'Invalid key name "{key}"')
            cleaned.append(key)
        out['keys'] = cleaned
    elif kind == 'scroll':
        out['dy'] = _int(raw.get('dy', 0), 'dy', -MAX_SCROLL, MAX_SCROLL)
        out['dx'] = _int(raw.get('dx', 0), 'dx', -MAX_SCROLL, MAX_SCROLL)
        if raw.get('x') is not None and raw.get('y') is not None:
            out['x'] = _int(raw['x'], 'x', 0, max(0, width - 1))
            out['y'] = _int(raw['y'], 'y', 0, max(0, height - 1))
    elif kind == 'drag':
        for name in ('x1', 'y1', 'x2', 'y2'):
            limit = (width if name[0] == 'x' else height) - 1
            out[name] = _int(raw.get(name), name, 0, max(0, limit))
    elif kind == 'open_app':
        name = _text(raw.get('name'), 'name', 60)
        if not APP_NAME.match(name):
            raise ActionError('Application names may only contain letters, digits, spaces and . - ( ) &')
        out['name'] = name
    elif kind == 'focus_window':
        out['title'] = _text(raw.get('title'), 'title', 120)
    elif kind == 'wait':
        seconds = raw.get('seconds', 1)
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 < seconds <= MAX_WAIT_SECONDS:
            raise ActionError(f'seconds must be between 0 and {MAX_WAIT_SECONDS}')
        out['seconds'] = float(seconds)
    elif kind == 'finish':
        out['success'] = bool(raw.get('success', True))
        out['summary'] = str(raw.get('summary', ''))[:1000]
    elif kind == 'ask_user':
        out['question'] = _text(raw.get('question'), 'question', 500)
    return out


def redact_action(action: dict) -> dict:
    """The action as it may be stored or logged: typed text can contain secrets, so only its length is kept."""
    safe = dict(action)
    if 'text' in safe:
        safe['text'] = f'<{len(safe["text"])} characters>'
    return safe


def is_desktop_action(action: dict) -> bool:
    return action.get('kind') in DESKTOP_ACTIONS


def assess_risk(action: dict, window_title: str = '') -> str | None:
    """Why this action needs the user's confirmation, or None when it can run on its own."""
    if not is_desktop_action(action):
        return None
    if action.get('risk') == 'high':
        return action.get('reason') or 'The assistant marked this step as high risk'
    if action['kind'] == 'key':
        for combo in action['keys']:
            if combo in DANGEROUS_KEYS:
                return f'The key combination {combo} can delete data or change the system'
    if action['kind'] == 'open_app' and SENSITIVE_WORDS.search(action['name']):
        return f'Opening "{action["name"]}" can change system settings'
    context = ' '.join(str(part) for part in (action.get('target'), action.get('reason'), window_title) if part)
    if action['kind'] in ('click', 'type', 'key', 'drag') and (match := SENSITIVE_WORDS.search(context)):
        return f'This step looks sensitive ("{match.group(0)}")'
    return None


def parse_model_reply(text: str) -> dict:
    """Pull the JSON object out of a model reply that may be wrapped in prose or a code fence."""
    if not isinstance(text, str) or not text.strip():
        raise ActionError('The model returned an empty reply')
    fenced = re.search(r'```(?:json)?\s*(\{.*\})\s*```', text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text[text.find('{') : text.rfind('}') + 1]
    try:
        value = json.loads(candidate)
    except (ValueError, TypeError) as exc:
        raise ActionError('The model reply was not valid JSON') from exc
    if not isinstance(value, dict):
        raise ActionError('The model reply must be a JSON object')
    return value
