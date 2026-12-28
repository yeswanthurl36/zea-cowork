"""MCP (Model Context Protocol) server for Computer Use, over streamable HTTP with plain JSON responses.

This module is only the protocol: tool schemas, JSON-RPC handling and result shaping. What a tool actually does is
supplied by a `backend` object, which applies the same validation, risk policy and privacy rules as the Zea page.
An external agent therefore gets no power the signed-in user does not have in the UI.
"""

from __future__ import annotations

PROTOCOL_VERSION = '2025-03-26'
SERVER_INFO = {'name': 'zea-computer-use', 'version': '0.1.0'}

_int = {'type': 'integer'}


def _schema(properties=None, required=None):
    return {'type': 'object', 'properties': properties or {}, 'required': required or [], 'additionalProperties': False}


TOOLS = [
    {
        'name': 'computer_get_screen',
        'description': "Take a screenshot of the user's screen (an image) with the active window and numbered, clickable elements.",
        'inputSchema': _schema(),
    },
    {
        'name': 'computer_get_active_window',
        'description': 'The title of the window that has focus and the titles of other open windows.',
        'inputSchema': _schema(),
    },
    {
        'name': 'computer_get_accessibility_tree',
        'description': 'Numbered clickable elements of the active window (role, name, position). Use the ids with computer_click.',
        'inputSchema': _schema(),
    },
    {
        'name': 'computer_click',
        'description': "Click an element id from the screen listing, or x/y pixels in the screenshot. Sensitive targets are refused here: they need the user's approval in Zea.",
        'inputSchema': _schema(
            {
                'element': _int,
                'x': _int,
                'y': _int,
                'button': {'type': 'string', 'enum': ['left', 'right', 'middle']},
                'double': {'type': 'boolean'},
            }
        ),
    },
    {
        'name': 'computer_move_mouse',
        'description': 'Move the mouse to an element id or to x/y pixels in the screenshot.',
        'inputSchema': _schema({'element': _int, 'x': _int, 'y': _int}),
    },
    {
        'name': 'computer_type',
        'description': 'Type text into the focused field. Never used for passwords: those are refused.',
        'inputSchema': _schema({'text': {'type': 'string', 'maxLength': 2000}}, ['text']),
    },
    {
        'name': 'computer_press_key',
        'description': 'Press a key or combination such as "enter" or "ctrl+l".',
        'inputSchema': _schema({'keys': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 4}}, ['keys']),
    },
    {
        'name': 'computer_scroll',
        'description': 'Scroll the active window. Positive dy scrolls down.',
        'inputSchema': _schema({'dy': _int, 'dx': _int}),
    },
    {
        'name': 'computer_execute_task',
        'description': 'Start a Zea task in plain language. mode is dry_run (plan only), guide (explain), drive (act with the mouse and keyboard) or background (work inside target_app without using the mouse or keyboard). Returns a task id.',
        'inputSchema': _schema(
            {
                'goal': {'type': 'string', 'maxLength': 2000},
                'mode': {'type': 'string', 'enum': ['dry_run', 'guide', 'drive', 'background']},
                'model_id': {'type': 'string'},
                'target_app': {'type': 'string', 'maxLength': 120},
            },
            ['goal'],
        ),
    },
    {
        'name': 'computer_get_task_status',
        'description': 'Status, summary and steps of a task.',
        'inputSchema': _schema({'task_id': {'type': 'string'}}, ['task_id']),
    },
    {
        'name': 'computer_cancel_task',
        'description': 'Stop a running task.',
        'inputSchema': _schema({'task_id': {'type': 'string'}}, ['task_id']),
    },
]
TOOL_NAMES = {tool['name'] for tool in TOOLS}


class ToolError(Exception):
    """A refusal or failure to report to the caller as a tool error (not a protocol error)."""


def handle_error():
    """The reply for a body that is not JSON at all."""
    return _rpc_error(None, -32700, 'Parse error')


def _rpc_error(request_id, code, message):
    return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': code, 'message': message}}


def _text(value) -> dict:
    return {'type': 'text', 'text': value if isinstance(value, str) else __import__('json').dumps(value, indent=1)}


async def _call_tool(name: str, args: dict, backend) -> list[dict]:
    if name == 'computer_get_screen':
        screen = await backend.screen()
        content = [_text(screen['text'])]
        if screen.get('image_b64'):
            content.append({'type': 'image', 'data': screen['image_b64'], 'mimeType': 'image/jpeg'})
        return content
    if name == 'computer_get_active_window':
        return [_text(await backend.active_window())]
    if name == 'computer_get_accessibility_tree':
        return [_text(await backend.elements())]
    if name in ('computer_click', 'computer_move_mouse', 'computer_type', 'computer_press_key', 'computer_scroll'):
        action = {
            'computer_click': lambda a: {'kind': 'click', **a},
            'computer_move_mouse': lambda a: {'kind': 'move', **a},
            'computer_type': lambda a: {'kind': 'type', 'text': a.get('text')},
            'computer_press_key': lambda a: {'kind': 'key', 'keys': a.get('keys')},
            'computer_scroll': lambda a: {'kind': 'scroll', 'dy': a.get('dy', 0), 'dx': a.get('dx', 0)},
        }[name](args)
        return [_text(await backend.act(name, action))]
    if name == 'computer_execute_task':
        return [
            _text(
                await backend.execute_task(
                    args.get('goal'), args.get('mode') or 'dry_run', args.get('model_id'), args.get('target_app')
                )
            )
        ]
    if name == 'computer_get_task_status':
        return [_text(await backend.task_status(args.get('task_id')))]
    if name == 'computer_cancel_task':
        return [_text(await backend.cancel_task(args.get('task_id')))]
    raise ToolError(f'Unknown tool {name}')


async def handle(message, backend):
    """One JSON-RPC message in, the response out (None for notifications)."""
    if not isinstance(message, dict) or message.get('jsonrpc') != '2.0' or 'method' not in message:
        return _rpc_error(message.get('id') if isinstance(message, dict) else None, -32600, 'Invalid request')
    request_id, method = message.get('id'), message['method']
    if 'id' not in message:
        return None  # a notification such as notifications/initialized
    params = message.get('params') or {}
    if method == 'initialize':
        return {
            'jsonrpc': '2.0',
            'id': request_id,
            'result': {
                'protocolVersion': PROTOCOL_VERSION,
                'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': SERVER_INFO,
                'instructions': (
                    "Controls the signed-in user's own computer through their Zea desktop agent. "
                    "Sensitive actions are refused here and need the user's approval in Zea."
                ),
            },
        }
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': request_id, 'result': {}}
    if method == 'tools/list':
        return {'jsonrpc': '2.0', 'id': request_id, 'result': {'tools': TOOLS}}
    if method == 'tools/call':
        name, args = params.get('name'), params.get('arguments') or {}
        if name not in TOOL_NAMES:
            return _rpc_error(request_id, -32602, f'Unknown tool "{str(name)[:60]}"')
        if not isinstance(args, dict):
            return _rpc_error(request_id, -32602, 'arguments must be an object')
        try:
            content = await _call_tool(name, args, backend)
            return {'jsonrpc': '2.0', 'id': request_id, 'result': {'content': content, 'isError': False}}
        except ToolError as exc:
            return {'jsonrpc': '2.0', 'id': request_id, 'result': {'content': [_text(str(exc))], 'isError': True}}
        except Exception as exc:  # never leak internals to the caller
            return {
                'jsonrpc': '2.0',
                'id': request_id,
                'result': {'content': [_text(f'The tool failed: {type(exc).__name__}')], 'isError': True},
            }
    return _rpc_error(request_id, -32601, f'Method not found: {str(method)[:60]}')
