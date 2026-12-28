#!/usr/bin/env python3
"""Zea desktop agent (Beta, Windows).

Runs on YOUR computer. It connects OUT to your Zea server with a one-time pairing code, so no port is opened on
this machine. It can take screenshots and, when a task is running in Drive mode, click, type and scroll.

Stop it any time: close this window, press Ctrl+C, press Stop in Zea, or slam the mouse into the top-left corner
of the screen. Moving the mouse yourself while a task is running also stops the task.

    pip install -r requirements.txt
    python zea_agent.py --server http://localhost:3000 --code ABCD-EFGH
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import platform
import re
import socket
import ssl
import subprocess
import sys
import time

VERSION = 1
MAX_WIDTH = 1280
JPEG_QUALITY = 70
TAKEOVER_PIXELS = 40
ALLOWED = {'click', 'move', 'type', 'key', 'scroll', 'drag', 'open_app', 'focus_window', 'wait'}
KEY_NAME = re.compile(r'^[a-z0-9_+\-]{1,40}$')
# Applications the agent opens directly. Anything else is opened through the Start menu search, as a person would.
APPS = {
    'chrome': 'chrome.exe',
    'google chrome': 'chrome.exe',
    'edge': 'msedge.exe',
    'microsoft edge': 'msedge.exe',
    'firefox': 'firefox.exe',
    'notepad': 'notepad.exe',
    'calculator': 'calc.exe',
    'calc': 'calc.exe',
    'paint': 'mspaint.exe',
    'explorer': 'explorer.exe',
    'file explorer': 'explorer.exe',
    'excel': 'excel.exe',
    'word': 'winword.exe',
    'outlook': 'outlook.exe',
    'powerpoint': 'powerpnt.exe',
    'vs code': 'code',
    'code': 'code',
}


def log(message: str) -> None:
    print(time.strftime('%H:%M:%S'), message, flush=True)


class Desktop:
    def __init__(self):
        import mss
        import pyautogui

        pyautogui.FAILSAFE = True  # mouse in the top-left corner aborts
        pyautogui.PAUSE = 0.05
        self.pg, self.mss = pyautogui, mss
        self.sct = None
        self.expected = None
        self.last_thumb = None
        with mss.mss() as sct:
            monitor = sct.monitors[1]
        self.left, self.top, self.width, self.height = (
            monitor['left'],
            monitor['top'],
            monitor['width'],
            monitor['height'],
        )

    # ------------------------------------------------------------- windows (Windows only)

    def _windows(self):
        if sys.platform != 'win32':
            return []
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def callback(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length:
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buffer, length + 1)
                    found.append((hwnd, buffer.value))
            return True

        user32.EnumWindows(callback, 0)
        return found

    def active_window(self):
        if sys.platform != 'win32':
            return ''
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value

    def focus(self, title: str) -> bool:
        if sys.platform != 'win32':
            return False
        import ctypes

        user32 = ctypes.windll.user32
        for hwnd, text in self._windows():
            if title.lower() in text.lower():
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return True
        return False

    # ------------------------------------------------------------- UI elements (Windows UI Automation)

    INTERACTIVE = {
        'ButtonControl',
        'EditControl',
        'ComboBoxControl',
        'CheckBoxControl',
        'RadioButtonControl',
        'HyperlinkControl',
        'MenuItemControl',
        'TabItemControl',
        'ListItemControl',
        'TreeItemControl',
        'SplitButtonControl',
        'DocumentControl',
    }

    def elements(self, scale: float, budget: float = 1.5, limit: int = 70):
        """Clickable controls of the foreground window as numbered elements, in screenshot coordinates.
        Returns (elements, focused_password). Empty when UI Automation is unavailable."""
        if sys.platform != 'win32':
            return [], False
        try:
            import uiautomation as auto
        except Exception:
            return [], False
        found, started = [], time.monotonic()
        focused_password = False
        try:
            focused = auto.GetFocusedControl()
            focused_password = bool(focused is not None and getattr(focused, 'IsPassword', False))
            top = auto.GetForegroundControl()
            top = (top.GetTopLevelControl() if top else None) or top

            def walk(control, depth):
                if depth > 14 or len(found) >= limit or time.monotonic() - started > budget:
                    return
                for child in control.GetChildren():
                    if len(found) >= limit or time.monotonic() - started > budget:
                        return
                    if child.ControlTypeName in self.INTERACTIVE and not child.IsOffscreen:
                        rect = child.BoundingRectangle
                        if rect.width() > 2 and rect.height() > 2:
                            cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
                            if self.left <= cx < self.left + self.width and self.top <= cy < self.top + self.height:
                                is_password = bool(getattr(child, 'IsPassword', False))
                                found.append(
                                    {
                                        'id': len(found) + 1,
                                        'role': child.ControlTypeName.replace('Control', ''),
                                        # Never read what is typed into a password box.
                                        'name': '' if is_password else (child.Name or '')[:60],
                                        'x': round((cx - self.left) * scale),
                                        'y': round((cy - self.top) * scale),
                                        'password': is_password,
                                    }
                                )
                    walk(child, depth + 1)

            if top is not None:
                walk(top, 0)
        except Exception:
            pass
        return found, focused_password

    # ------------------------------------------------------------- observe

    def observe(self) -> dict:
        from PIL import Image

        with self.mss.mss() as sct:
            shot = sct.grab({'left': self.left, 'top': self.top, 'width': self.width, 'height': self.height})
        image = Image.frombytes('RGB', shot.size, shot.rgb)
        scale = min(1.0, MAX_WIDTH / image.width)
        if scale < 1.0:
            image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
        thumb = list(image.convert('L').resize((64, 36)).tobytes())
        change = 1.0
        if self.last_thumb is not None:
            change = sum(abs(a - b) for a, b in zip(thumb, self.last_thumb)) / (255 * len(thumb))
        self.last_thumb = thumb
        out = io.BytesIO()
        image.save(out, format='JPEG', quality=JPEG_QUALITY)
        windows = [text for _, text in self._windows()][:15]
        elements, focused_password = self.elements(scale)
        return {
            'elements': elements,
            'focused_password': focused_password,
            'image_b64': base64.b64encode(out.getvalue()).decode(),
            'width': image.width,
            'height': image.height,
            'active_window': self.active_window(),
            'windows': windows,
            'change': round(change, 4),
        }

    # ------------------------------------------------------------- act

    def _real(self, x, y, space):
        sw, sh = space
        return self.left + round(x * self.width / sw), self.top + round(y * self.height / sh)

    def _taken_over(self) -> bool:
        if self.expected is None:
            return False
        px, py = self.pg.position()
        return abs(px - self.expected[0]) > TAKEOVER_PIXELS or abs(py - self.expected[1]) > TAKEOVER_PIXELS

    def _type_unicode(self, text: str):
        """Types any character, not just ASCII, by sending it as a Unicode key event."""
        if sys.platform != 'win32' or text.isascii():
            self.pg.write(text, interval=0.01)
            return
        import ctypes
        from ctypes import wintypes

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ('wVk', wintypes.WORD),
                ('wScan', wintypes.WORD),
                ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD),
                ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong)),
            ]

        class INPUT(ctypes.Structure):
            class _I(ctypes.Union):
                _fields_ = [('ki', KEYBDINPUT)]

            _anonymous_ = ('i',)
            _fields_ = [('type', wintypes.DWORD), ('i', _I)]

        for char in text:
            for flags in (0x0004, 0x0004 | 0x0002):  # KEYEVENTF_UNICODE, then key up
                event = INPUT(type=1, ki=KEYBDINPUT(0, ord(char), flags, 0, None))
                ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))
            time.sleep(0.01)

    def act(self, action: dict, space) -> dict:
        kind = action.get('kind')
        if kind not in ALLOWED:
            return {'ok': False, 'error': f'The agent refuses the action "{kind}"'}
        if self._taken_over():
            return {'ok': False, 'takeover': True, 'error': 'You moved the mouse, so the task was stopped'}
        try:
            if kind in ('click', 'move'):
                x, y = self._real(action['x'], action['y'], space)
                if kind == 'move':
                    self.pg.moveTo(x, y, duration=0.15)
                else:
                    self.pg.click(
                        x,
                        y,
                        clicks=2 if action.get('double') else 1,
                        button=action.get('button', 'left'),
                        duration=0.15,
                    )
                self.expected = (x, y)
            elif kind == 'type':
                text = action['text']
                if not isinstance(text, str) or len(text) > 2000:
                    return {'ok': False, 'error': 'Invalid text'}
                self._type_unicode(text)
            elif kind == 'key':
                for combo in action['keys'][:4]:
                    if not KEY_NAME.match(combo):
                        return {'ok': False, 'error': f'Invalid key "{combo}"'}
                    self.pg.hotkey(*combo.split('+'))
                    time.sleep(0.1)
            elif kind == 'scroll':
                if action.get('x') is not None:
                    x, y = self._real(action['x'], action['y'], space)
                    self.pg.moveTo(x, y, duration=0.1)
                    self.expected = (x, y)
                if action.get('dy'):
                    self.pg.scroll(-int(action['dy']) * 100)
                if action.get('dx'):
                    self.pg.hscroll(int(action['dx']) * 100)
            elif kind == 'drag':
                x1, y1 = self._real(action['x1'], action['y1'], space)
                x2, y2 = self._real(action['x2'], action['y2'], space)
                self.pg.moveTo(x1, y1, duration=0.15)
                self.pg.dragTo(x2, y2, duration=0.4, button='left')
                self.expected = (x2, y2)
            elif kind == 'open_app':
                self._open_app(str(action['name']))
            elif kind == 'focus_window':
                if not self.focus(str(action['title'])):
                    return {'ok': False, 'error': f'No window titled "{action["title"]}"'}
            elif kind == 'wait':
                time.sleep(min(float(action['seconds']), 10))
            time.sleep(0.4)
            return {'ok': True}
        except self.pg.FailSafeException:
            return {'ok': False, 'takeover': True, 'error': 'Mouse in the corner: emergency stop'}
        except Exception as exc:
            return {'ok': False, 'error': f'{type(exc).__name__}: {str(exc)[:160]}'}

    def _open_app(self, name: str):
        executable = APPS.get(name.strip().lower())
        if executable and sys.platform == 'win32':
            subprocess.Popen(['cmd', '/c', 'start', '', executable], shell=False)
            time.sleep(1.5)
            return
        # Unknown name: use the Start menu search like a person would.
        self.pg.press('win')
        time.sleep(0.6)
        self._type_unicode(name)
        time.sleep(0.8)
        self.pg.press('enter')
        time.sleep(1.5)


async def run(server: str, code: str, name: str, insecure: bool, ca_file: str | None):
    import websockets

    base = server.rstrip('/')
    url = re.sub(r'^http', 'ws', base) + '/api/v1/computer-use/agent/connect'
    context = None
    if url.startswith('wss://'):
        context = ssl.create_default_context(cafile=ca_file)
        if insecure:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
    desktop = Desktop()
    loop = asyncio.get_running_loop()
    log(f'Connecting to {base} ...')
    async with websockets.connect(url, ssl=context, max_size=8 * 1024 * 1024, ping_interval=20) as ws:
        await ws.send(
            json.dumps(
                {
                    'type': 'hello',
                    'version': VERSION,
                    'code': code,
                    'name': name,
                    'os': platform.platform(),
                    'screen': {'width': desktop.width, 'height': desktop.height},
                }
            )
        )
        first = json.loads(await ws.recv())
        if first.get('type') != 'ready':
            raise SystemExit(f'The server refused the connection: {first.get("error", "unknown error")}')
        log('Connected. Zea can now see this screen when you start a task. Press Ctrl+C to disconnect.')

        async def heartbeat():
            while True:
                await asyncio.sleep(15)
                await ws.send(json.dumps({'type': 'heartbeat'}))

        beat = asyncio.create_task(heartbeat())
        try:
            async for raw in ws:
                message = json.loads(raw)
                if message.get('type') != 'cmd':
                    continue
                if message.get('cmd') == 'observe':
                    try:
                        observation = await loop.run_in_executor(None, desktop.observe)
                        reply = {'ok': True, 'observation': observation}
                    except Exception as exc:
                        reply = {'ok': False, 'error': f'{type(exc).__name__}: {str(exc)[:160]}'}
                elif message.get('cmd') == 'act':
                    action = message.get('action') or {}
                    log(f'action: {action.get("kind")} {action.get("target") or action.get("name") or ""}')
                    reply = await loop.run_in_executor(None, desktop.act, action, message.get('space') or (1, 1))
                    if reply.get('takeover'):
                        await ws.send(json.dumps({'type': 'emergency_stop'}))
                        log('Stopped: ' + str(reply.get('error')))
                else:
                    reply = {'ok': False, 'error': 'Unknown command'}
                await ws.send(json.dumps({'type': 'reply', 'id': message.get('id'), **reply}))
        finally:
            beat.cancel()
    log('Disconnected.')


def main():
    parser = argparse.ArgumentParser(description='Zea desktop agent (Beta, Windows)')
    parser.add_argument('--server', required=True, help='Your Zea address, e.g. http://localhost:3000')
    parser.add_argument('--code', required=True, help='The pairing code shown in Zea > Computer Use')
    parser.add_argument('--name', default=socket.gethostname(), help='A name for this computer')
    parser.add_argument('--ca-file', help='A certificate file to trust (for a self-signed LAN server)')
    parser.add_argument('--insecure', action='store_true', help='Skip HTTPS certificate checks (not recommended)')
    args = parser.parse_args()
    if sys.platform != 'win32':
        print('Note: this beta is built and tested on Windows. Window listing is unavailable on other systems.')
    try:
        asyncio.run(run(args.server, args.code.strip().upper(), args.name, args.insecure, args.ca_file))
    except KeyboardInterrupt:
        log('Stopped.')
    except Exception as exc:
        raise SystemExit(f'Could not connect: {type(exc).__name__}: {exc}')


if __name__ == '__main__':
    main()
