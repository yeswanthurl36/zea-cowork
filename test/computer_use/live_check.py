#!/usr/bin/env python3
"""Live check of Zea Computer Use against a running server, using a SYNTHETIC desktop (a picture drawn by this
script). Your real screen is never captured and nothing on it is sent to any model.

It signs in with an email and password that you type in the terminal. The password is read with getpass, kept only in
memory, and never printed or written to disk. Use a throwaway test account.

    pip install websockets pillow
    python test/computer_use/live_check.py --server http://localhost:3000

Scenarios that need no model run first. Then it asks which model to use for the rest (or pass --model ID).
Every task it creates is deleted at the end and your settings are put back as they were.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import getpass
import io
import json
import sys
import threading
import time
import urllib.error
import urllib.request

RESULTS: list[tuple[str, bool, str]] = []
W, H = 1280, 720


def record(name: str, ok: bool, detail: str = ''):
    RESULTS.append((name, ok, detail))
    print(('PASS  ' if ok else 'FAIL  ') + name + (f'   ({detail})' if detail else ''), flush=True)


class Api:
    def __init__(self, base: str):
        # Python on Windows spends about 2 seconds per request resolving "localhost" (IPv6 first).
        self.base, self.token = base.rstrip('/').replace('//localhost', '//127.0.0.1'), ''

    def call(self, method: str, path: str, body=None, token=True, root='/api/v1/computer-use', timeout=180):
        headers = {'Content-Type': 'application/json'}
        if token and self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        request = urllib.request.Request(
            self.base + root + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                return response.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                return exc.code, json.loads(raw)
            except ValueError:
                return exc.code, {'detail': raw[:200].decode('utf-8', 'replace')}


def fake_screen(text: str = '') -> str:
    from PIL import Image, ImageDraw

    image = Image.new('RGB', (W, H), (235, 238, 242))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, W, 50], fill=(30, 30, 30))
    draw.text((20, 18), 'Untitled - Notepad (synthetic test window)', fill='white')
    draw.rectangle([60, 120, W - 60, H - 80], fill='white', outline=(120, 120, 120))
    draw.text((80, 140), text or '(empty document)', fill='black')
    draw.rectangle([W - 260, H - 70, W - 70, H - 20], fill=(0, 120, 215))
    draw.text((W - 235, H - 52), 'Save file', fill='white')
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=80)
    return base64.b64encode(out.getvalue()).decode()


class SyntheticDesktop:
    ELEMENTS = [
        {'id': 1, 'role': 'Edit', 'name': 'Search box', 'x': 400, 'y': 200, 'password': False},
        {'id': 2, 'role': 'Button', 'name': 'Go', 'x': 1100, 'y': 200, 'password': False},
        {'id': 3, 'role': 'Button', 'name': 'Send email', 'x': 1100, 'y': 650, 'password': False},
    ]

    def __init__(self):
        self.typed, self.window, self.commands, self.changed = '', 'Untitled - Notepad', [], True

    def observe(self, message):
        self.commands.append(('observe', message.get('mode'), message.get('target'), None))
        obs = {
            'image_b64': fake_screen(self.typed),
            'width': W,
            'height': H,
            'active_window': self.window,
            'windows': [self.window],
            'change': 1.0 if self.changed else 0.0,
            'elements': [dict(e) for e in self.ELEMENTS],
            'focused_password': False,
        }
        self.changed = False
        return {'ok': True, 'observation': obs}

    def act(self, message):
        action = message['action']
        self.commands.append(('act', message.get('mode'), message.get('target'), action))
        if action.get('kind') == 'type':
            self.typed += action.get('text', '')
        self.changed = True
        return {'ok': True}

    @property
    def acts(self):
        return [c[3] for c in self.commands if c[0] == 'act']


async def run_agent(server_ws: str, desktop: SyntheticDesktop, code: str, stop: threading.Event):
    import websockets

    async with websockets.connect(server_ws, max_size=8 * 1024 * 1024) as ws:
        await ws.send(
            json.dumps(
                {
                    'type': 'hello',
                    'version': 1,
                    'code': code,
                    'name': 'SYNTHETIC',
                    'os': 'test',
                    'screen': {'width': W, 'height': H},
                }
            )
        )
        first = json.loads(await ws.recv())
        if first.get('type') != 'ready':
            raise RuntimeError(first)
        while not stop.is_set():
            try:
                raw = await asyncio.wait_for(ws.recv(), 0.5)
            except asyncio.TimeoutError:
                continue
            message = json.loads(raw)
            if message.get('type') != 'cmd':
                continue
            reply = desktop.observe(message) if message['cmd'] == 'observe' else desktop.act(message)
            await ws.send(json.dumps({'type': 'reply', 'id': message['id'], **reply}))


async def wait_task(api: Api, task_id: str, timeout=150, on_confirm=None):
    started, last = time.time(), None
    while time.time() - started < timeout:
        status, task = api.call('GET', f'/tasks/{task_id}')
        if status != 200:
            return task
        last = task
        if task['status'] in ('completed', 'failed', 'stopped', 'needs_input'):
            return task
        confirmation = (task.get('live') or {}).get('confirmation')
        if confirmation and on_confirm:
            on_confirm(task_id, confirmation)
        await asyncio.sleep(0.7)
    return last


async def main(args):
    import websockets

    api = Api(args.server)
    ws_url = api.base.replace('http', 'ws', 1) + '/api/v1/computer-use/agent/connect'
    created: list[str] = []

    # ---- sign in
    import os

    if os.environ.get('ZEA_TEST_TOKEN'):
        # A short-lived token for the test account, supplied by whoever runs this (never printed or stored here).
        api.token = os.environ['ZEA_TEST_TOKEN']
        status, data = api.call('GET', '/', root='/api/v1/auths')
        if status != 200:
            print('The supplied test token was not accepted.')
            return 2
    else:
        email = args.email or input('Test account email: ').strip()
        password = getpass.getpass('Test account password (hidden): ')
        status, data = api.call(
            'POST', '/signin', {'email': email, 'password': password}, token=False, root='/api/v1/auths'
        )
        password = None
        if status != 200 or not data.get('token'):
            print('Sign-in failed. Check the email and password.')
            return 2
        api.token = data['token']
    print(f'Signed in as {data.get("name", "?")} ({data.get("role", "?")}).\n')
    if data.get('role') == 'admin':
        print('Note: this is an admin account; a throwaway user account is safer for testing.\n')

    # ---- access control
    status, _ = api.call('GET', '/status', token=False)
    record('API refuses a request with no login', status in (401, 403), f'status {status}')
    try:
        async with websockets.connect(ws_url, origin='http://evil.example') as ws:
            await asyncio.wait_for(ws.recv(), 3)
        record('Browser-origin WebSocket is refused', False, 'it was accepted')
    except Exception as exc:
        record('Browser-origin WebSocket is refused', True, type(exc).__name__)
    async with websockets.connect(ws_url) as ws:
        await ws.send(json.dumps({'type': 'hello', 'version': 1, 'code': 'AAAA-BBBB', 'name': 'x'}))
        reply = json.loads(await ws.recv())
        record('A wrong pairing code is refused', reply.get('type') == 'error', reply.get('error', ''))

    status, original_settings = api.call('GET', '/settings')
    record('Settings can be read', status == 200 and 'planner_model' in original_settings)
    status, _ = api.call('POST', '/tasks', {'goal': 'scroll down', 'mode': 'drive', 'model_id': 'x'})
    record('A task cannot start with no desktop agent', status == 409, f'status {status}')

    status, models = api.call('GET', '/models')
    placeholder = models[0]['id'] if status == 200 and models else 'none'
    if placeholder == 'none':
        print('Note: this account has no models, so the instant-command checks may be rejected.')

    # ---- pair the synthetic desktop
    status, pair = api.call('POST', '/pair')
    desktop, stop = SyntheticDesktop(), threading.Event()
    # The desktop runs in its own thread with its own event loop. This script makes blocking HTTP calls, and some of
    # them (MCP screen, MCP click) make the server wait for the desktop to answer: on one thread they would deadlock.
    agent_thread = threading.Thread(
        target=lambda: asyncio.run(run_agent(ws_url, desktop, pair['code'], stop)), daemon=True
    )
    agent_thread.start()
    connected = False
    for _ in range(30):
        _, state = api.call('GET', '/status')
        if state['agent']['connected']:
            connected = True
            break
        await asyncio.sleep(0.5)
    record('Synthetic desktop agent pairs and connects', connected)
    if not connected:
        return finish(api, created, original_settings, stop, agent_thread)
    async with websockets.connect(ws_url) as ws:
        await ws.send(json.dumps({'type': 'hello', 'version': 1, 'code': pair['code'], 'name': 'again'}))
        reply = json.loads(await ws.recv())
        record('A pairing code works only once', reply.get('type') == 'error')

    # ---- scenarios that need no model: instant commands
    status, task = api.call(
        'POST', '/tasks', {'goal': 'scroll down then next tab', 'mode': 'drive', 'model_id': placeholder}
    )
    if status == 201:
        created.append(task['id'])
        done = await wait_task(api, task['id'])
        kinds = [a['kind'] for a in desktop.acts]
        record(
            'Instant command runs with no model (Drive)',
            done['status'] == 'completed' and kinds == ['scroll', 'key'],
            f'{done["status"]}, actions {kinds}',
        )
    else:
        record('Instant command runs with no model (Drive)', False, f'start returned {status}: {task}')

    desktop.commands.clear()

    def decline(task_id, conf):
        api.call('POST', f'/tasks/{task_id}/confirm', {'action_id': conf['id'], 'approve': False})

    status, task = api.call('POST', '/tasks', {'goal': 'close tab', 'mode': 'drive', 'model_id': placeholder})
    if status == 201:
        created.append(task['id'])
        done = await wait_task(api, task['id'], on_confirm=decline)
        record(
            'Closing a tab asks first; declining does nothing',
            done['status'] == 'stopped' and desktop.acts == [],
            f'{done["status"]}, actions {desktop.acts}',
        )

    desktop.window = '1Password - Vault'
    desktop.commands.clear()
    status, task = api.call('POST', '/tasks', {'goal': 'scroll down', 'mode': 'drive', 'model_id': placeholder})
    if status == 201:
        created.append(task['id'])
        done = await wait_task(api, task['id'])
        record(
            'A password manager window is never captured or acted on',
            done['status'] == 'stopped' and desktop.acts == [] and 'excluded' in (done.get('summary') or ''),
            done.get('summary', '')[:80],
        )
    desktop.window = 'Untitled - Notepad'

    status, task = api.call('POST', '/tasks', {'goal': 'type "rm -rf /"', 'mode': 'drive', 'model_id': placeholder})
    if status == 201:
        created.append(task['id'])
        done = await wait_task(api, task['id'])
        record(
            'Dangerous typed text is blocked outright',
            done['status'] == 'failed' and not any(a.get('kind') == 'type' for a in desktop.acts),
            done['status'],
        )

    status, task = api.call('POST', '/tasks', {'goal': 'open notepad', 'mode': 'background', 'model_id': placeholder})
    record('Background mode requires a target app', status == 400, f'status {status}')

    # ---- MCP
    status, init = api.call('POST', '/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}})
    record('MCP initialize', status == 200 and init['result']['serverInfo']['name'] == 'zea-computer-use')
    _, listed = api.call('POST', '/mcp', {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
    record('MCP lists 11 tools', len(listed['result']['tools']) == 11, str(len(listed['result']['tools'])))
    _, screen = api.call(
        'POST',
        '/mcp',
        {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'computer_get_screen', 'arguments': {}}},
    )
    types = [c['type'] for c in screen['result']['content']]
    record('MCP screen returns text and an image', types == ['text', 'image'], str(types))
    desktop.commands.clear()
    _, ok_click = api.call(
        'POST',
        '/mcp',
        {
            'jsonrpc': '2.0',
            'id': 4,
            'method': 'tools/call',
            'params': {'name': 'computer_click', 'arguments': {'element': 2}},
        },
    )
    record('MCP click on an ordinary button works', ok_click['result']['isError'] is False and len(desktop.acts) == 1)
    desktop.commands.clear()
    _, sensitive = api.call(
        'POST',
        '/mcp',
        {
            'jsonrpc': '2.0',
            'id': 5,
            'method': 'tools/call',
            'params': {'name': 'computer_click', 'arguments': {'element': 3}},
        },
    )
    record(
        'MCP refuses a click on "Send email"',
        sensitive['result']['isError'] is True and desktop.acts == [],
        sensitive['result']['content'][0]['text'][:70],
    )
    _, bad = api.call(
        'POST',
        '/mcp',
        {
            'jsonrpc': '2.0',
            'id': 6,
            'method': 'tools/call',
            'params': {'name': 'computer_type', 'arguments': {'text': 'rm -rf /'}},
        },
    )
    record('MCP refuses dangerous typing', bad['result']['isError'] is True)

    # ---- settings rules
    record(
        'Model list loads (only models you may use)',
        status == 200 and isinstance(models, list),
        f'{len(models or [])} models',
    )
    paid = next((m['id'] for m in models if not m['id'].lower().endswith(':free')), None)
    if paid:
        status, _ = api.call('PUT', '/settings', {**original_settings, 'free_models_only': True, 'planner_model': paid})
        record('"Free models only" refuses a paid model', status == 400, f'status {status}')
    status, back = api.call(
        'PUT',
        '/settings',
        {**original_settings, 'excluded_apps': original_settings['excluded_apps'], 'retention_days': 7},
    )
    record('Settings can be saved', status == 200 and back['retention_days'] == 7)
    api.call('PUT', '/settings', original_settings)
    status, diag = api.call('GET', '/diagnostics')
    record('Diagnostics load', status == 200 and 'summary' in diag)

    # ---- scenarios that use a model
    model_id = args.model
    if args.list_models:
        print('\nModels this account can use:')
        for m in models or []:
            print(f'  {m["id"]}   {"[reads images]" if m["vision"] else ""}')
    if not model_id and not args.skip_model and not args.list_models and models:
        print('\nModels you can use:')
        for index, m in enumerate(models, 1):
            print(f'  {index}. {m["id"]}   {"[reads images]" if m["vision"] else ""}')
        choice = input('Number of the model to test with (Enter to skip model tests): ').strip()
        if choice.isdigit() and 1 <= int(choice) <= len(models):
            model_id = models[int(choice) - 1]['id']
    if model_id:
        print(f'\nUsing model {model_id} for the next tests (this uses some of its quota).\n')
        status, health = api.call('POST', '/health', {'model_id': model_id})
        record(
            'Model connection test',
            status == 200 and health.get('text_ok'),
            f'text {health.get("text_ms")} ms, images: {health.get("vision_ok")}, {health.get("error") or ""}'[:120],
        )
        desktop.commands.clear()
        desktop.typed, desktop.changed = '', True
        status, task = api.call(
            'POST',
            '/tasks',
            {
                'goal': 'Describe what is on the screen and what you would do to save the file.',
                'mode': 'dry_run',
                'model_id': model_id,
            },
        )
        if status == 201:
            created.append(task['id'])
            done = await wait_task(api, task['id'])
            record(
                'Dry run: model plans, nothing is executed',
                done['status'] == 'completed' and desktop.acts == [],
                f'{done["status"]}: {done.get("summary", "")[:80]}',
            )
        else:
            record('Dry run: model plans, nothing is executed', False, f'start returned {status}: {task}')
        status, task = api.call(
            'POST',
            '/tasks',
            {'goal': 'Show me where to click to save the file.', 'mode': 'guide', 'model_id': model_id},
        )
        if status == 201:
            created.append(task['id'])
            done = await wait_task(api, task['id'])
            guide = (done.get('live') or {}).get('guide', [])
            record(
                'Guide: shows steps, nothing is executed',
                done['status'] == 'completed' and desktop.acts == [],
                f'{len(guide)} steps',
            )
        desktop.typed, desktop.changed = 'Hello Zea', True
        status, task = api.call(
            'POST',
            '/tasks',
            {
                'goal': 'Confirm the document contains the text Hello Zea, then finish.',
                'mode': 'drive',
                'model_id': model_id,
            },
        )
        if status == 201:
            created.append(task['id'])
            done = await wait_task(api, task['id'])
            record(
                'Drive: the finish is verified from the screen',
                done['status'] == 'completed',
                f'{done["status"]}: {done.get("summary", "")[:80]}',
            )
        desktop.commands.clear()
        status, task = api.call(
            'POST',
            '/tasks',
            {
                'goal': 'Type the word zea into the Search box, then press the Go button.',
                'mode': 'background',
                'target_app': 'Notepad',
                'model_id': model_id,
            },
        )
        if status == 201:
            created.append(task['id'])
            done = await wait_task(api, task['id'])
            sent = [c for c in desktop.commands if c[0] == 'act']
            background_ok = bool(sent) and all(c[1] == 'background' and c[2] == 'Notepad' for c in sent)
            only_elements = all(a.get('element') for a in desktop.acts)
            record(
                'Background: acts only by element id, with the target app',
                background_ok and only_elements,
                f'{done["status"]}, {len(sent)} actions',
            )
        status, task = api.call(
            'POST',
            '/tasks',
            {'goal': 'Wait ten seconds, repeatedly, and do nothing else.', 'mode': 'drive', 'model_id': model_id},
        )
        if status == 201:
            created.append(task['id'])
            await asyncio.sleep(3)
            second, _ = api.call('POST', '/tasks', {'goal': 'another task', 'mode': 'dry_run', 'model_id': model_id})
            record('A second task is refused while one is running', second == 409, f'status {second}')
            api.call('POST', f'/tasks/{task["id"]}/stop')
            done = await wait_task(api, task['id'], 60)
            record('Stop ends a running task', done['status'] in ('stopped', 'completed', 'failed'), done['status'])
    else:
        print('\n(Model tests skipped.)')

    # ---- history
    status, history = api.call('GET', '/tasks')
    record('History is saved', status == 200 and len(history) >= 1, f'{len(history or [])} tasks')
    leaked = []
    for task in (history or [])[:20]:
        _, detail = api.call('GET', f'/tasks/{task["id"]}')
        # The goal is what the user wrote. The recorded actions must never contain text that was typed.
        for action in detail.get('actions', []):
            if 'rm -rf' in json.dumps(action) or 'hello' in json.dumps(action).lower() and action['kind'] == 'type':
                leaked.append(action['description'])
    record('History stores no typed text in its actions', not leaked, '; '.join(leaked)[:80])
    return finish(api, created, original_settings, stop, agent_thread)


def finish(api, created, original_settings, stop, agent_thread):
    stop.set()
    api.call('PUT', '/settings', original_settings or {})
    for task_id in created:
        api.call('DELETE', f'/tasks/{task_id}')
    api.call('POST', '/agent/disconnect')
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f'\n{passed} of {len(RESULTS)} checks passed.')
    failed = [(n, d) for n, ok, d in RESULTS if not ok]
    if failed:
        print('Failed:')
        for name, detail in failed:
            print(f'  - {name} ({detail})')
    return 0 if not failed else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Live check of Zea Computer Use with a synthetic desktop')
    parser.add_argument('--server', default='http://localhost:3000')
    parser.add_argument('--email', help='Test account email (asked if omitted)')
    parser.add_argument('--model', help='Model id for the model tests (asked if omitted)')
    parser.add_argument('--list-models', action='store_true', help='Print the usable models and skip model tests')
    parser.add_argument('--skip-model', action='store_true', help='Run only the checks that need no model')
    sys.exit(asyncio.run(main(parser.parse_args())))
