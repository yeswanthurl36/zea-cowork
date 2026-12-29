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
import threading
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


def texts_match(actual: str, wanted: str, typed: str) -> bool:
    """Did the control keep the text? Apps return text with different line endings and trailing blanks than were
    set (Windows 11 Notepad does), so compare the way a person would: same words, ignoring line-ending style."""

    def norm(value: str) -> str:
        return (value or '').replace('\r\n', '\n').replace('\r', '\n').rstrip()

    actual, wanted, typed = norm(actual), norm(wanted), norm(typed)
    return actual == wanted or (bool(typed) and actual.endswith(typed))


STREAM_WIDTH = 960
STREAM_QUALITY = 55
STREAM_CHANGE = 0.004  # fraction of the picture that must change before a new frame is sent
STREAM_HEARTBEAT = 2.0  # but a frame is sent at least this often so the viewer knows it is still live


def should_send_frame(change: float, seconds_since_last: float) -> bool:
    """Live view sends only what changed (plus a slow heartbeat), so an idle screen costs almost nothing."""
    return change > STREAM_CHANGE or seconds_since_last >= STREAM_HEARTBEAT


def overlay_items_for_screen(desktop, items, space) -> list[dict]:
    """Overlay items arrive in screenshot pixels. Turn them into positions on the primary monitor, using the chosen
    window's rectangle when one application is in use. Anything malformed is skipped."""
    placed = []
    for item in (items or [])[:12]:
        try:
            x, y = desktop._real(int(item['x']), int(item['y']), space)
        except (KeyError, TypeError, ValueError):
            continue
        entry = {
            'x': x - desktop.left,
            'y': y - desktop.top,
            'n': item.get('n') if isinstance(item.get('n'), int) else None,
            'text': str(item.get('text') or '')[:80],
            'shape': 'ring',
        }
        if item.get('shape') == 'arrow':
            entry['shape'] = 'arrow'
        elif item.get('shape') == 'box':
            try:
                x2, y2 = desktop._real(int(item['x2']), int(item['y2']), space)
                entry.update({'shape': 'box', 'x2': x2 - desktop.left, 'y2': y2 - desktop.top})
            except (KeyError, TypeError, ValueError):
                pass  # a box without a usable far corner is drawn as a ring
        placed.append(entry)
    return placed


class DoublePress:
    """Detects a key pressed twice within a window of time. Fed the key state every few milliseconds."""

    def __init__(self, window: float = 1.0):
        self.window, self.was_down, self.last_press = window, False, None

    def feed(self, down: bool, now: float) -> bool:
        pressed = down and not self.was_down  # only the moment the key goes down counts, not holding it
        self.was_down = down
        if not pressed:
            return False
        if self.last_press is not None and now - self.last_press <= self.window:
            self.last_press = None
            return True
        self.last_press = now
        return False


def watch_escape(on_double, stop_event):
    """Calls on_double() when Esc is pressed twice within a second, from any application. Windows only; it reads
    the key state and never blocks or changes anyone's input."""
    if sys.platform != 'win32':
        return
    import ctypes

    detector = DoublePress(1.0)
    while not stop_event.is_set():
        down = bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
        if detector.feed(down, time.monotonic()):
            on_double()
        time.sleep(0.02)


CONSENT_TEXT = """
Zea desktop agent: what leaves this computer

  * While a task runs, screenshots of your screen (or of the one app you choose) are sent to your Zea server and
    from there to the AI model you picked, over the connection you configured there.
  * The list of open window titles and the names of on-screen controls are sent with them.
  * Nothing is captured when no task is running. Passwords typed into password fields are never read or typed.
  * You can stop at any time: press Esc twice, press Ctrl+C here, press Stop in Zea, or move the mouse to the
    top-left corner.

Type YES to accept, or anything else to quit.
"""


def _consent_path():
    import pathlib

    return pathlib.Path.home() / '.zea-agent' / 'consent.json'


def consent_given(server: str) -> bool:
    try:
        return server in json.loads(_consent_path().read_text()).get('servers', [])
    except Exception:
        return False


def record_consent(server: str) -> None:
    path = _consent_path()
    try:
        accepted = json.loads(path.read_text()).get('servers', [])
    except Exception:
        accepted = []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'servers': accepted + [server], 'accepted_at': int(time.time())}))


def ensure_consent(server: str, accept: bool) -> None:
    """The user must accept the disclosure once per server before any frame is sent (terminal version)."""
    if consent_given(server):
        return
    if not accept:
        if not sys.stdin or not sys.stdin.isatty():
            raise SystemExit('Consent is required. Run once in a terminal, or pass --yes to accept the notice.')
        print(CONSENT_TEXT)
        if input('> ').strip().upper() != 'YES':
            raise SystemExit('Not accepted. Nothing was captured or sent.')
    record_consent(server)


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
        self.region = None  # (left, top, width, height) of the target window when one app is chosen
        self.controls = {}  # element id -> UI Automation control, from the latest observation
        self.abort = False  # set by the Esc-twice kill switch
        with (getattr(mss, 'MSS', None) or mss.mss)() as sct:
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

    def find_window(self, title: str):
        """The visible top-level window whose title contains `title` (case-insensitive), or None."""
        needle = (title or '').strip().lower()
        if not needle:
            return None
        for hwnd, text in self._windows():
            if needle in text.lower():
                return hwnd
        return None

    def _open_for_background(self, target: str, wait: float = 8.0):
        """Background mode works inside an app that is already open. For a common app from the built-in list
        (Notepad, Calculator, Edge...) that is not open yet, open it, then give the user's own window back its focus.
        Anything else is never launched: the user must open it."""
        name = (target or '').strip().lower()
        executable = APPS.get(name)
        if not executable or sys.platform != 'win32':
            return None
        import ctypes

        user32 = ctypes.windll.user32
        previous = user32.GetForegroundWindow()
        subprocess.Popen(['cmd', '/c', 'start', '', executable], shell=False)
        deadline = time.monotonic() + wait
        hwnd = None
        while time.monotonic() < deadline and hwnd is None:
            time.sleep(0.25)
            hwnd = self.find_window(target)
        if previous and user32.GetForegroundWindow() != previous:
            user32.SetForegroundWindow(previous)  # best effort: Windows may refuse, then the new window stays in front
        return hwnd

    def _capture_window(self, hwnd):
        """A picture of one window even when other windows cover it, using PrintWindow. Returns (image, rect)."""
        import ctypes
        from ctypes import wintypes

        from PIL import Image

        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        for fn, res, args in (
            (user32.GetWindowDC, ctypes.c_void_p, [ctypes.c_void_p]),
            (user32.ReleaseDC, ctypes.c_int, [ctypes.c_void_p, ctypes.c_void_p]),
            (user32.PrintWindow, wintypes.BOOL, [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]),
            (gdi32.CreateCompatibleDC, ctypes.c_void_p, [ctypes.c_void_p]),
            (gdi32.CreateCompatibleBitmap, ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]),
            (gdi32.SelectObject, ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_void_p]),
            (gdi32.DeleteObject, wintypes.BOOL, [ctypes.c_void_p]),
            (gdi32.DeleteDC, wintypes.BOOL, [ctypes.c_void_p]),
            (
                gdi32.GetDIBits,
                ctypes.c_int,
                [
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    wintypes.UINT,
                    wintypes.UINT,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    wintypes.UINT,
                ],
            ),
        ):
            fn.restype, fn.argtypes = res, args

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ('biSize', wintypes.DWORD),
                ('biWidth', ctypes.c_long),
                ('biHeight', ctypes.c_long),
                ('biPlanes', wintypes.WORD),
                ('biBitCount', wintypes.WORD),
                ('biCompression', wintypes.DWORD),
                ('biSizeImage', wintypes.DWORD),
                ('biXPelsPerMeter', ctypes.c_long),
                ('biYPelsPerMeter', ctypes.c_long),
                ('biClrUsed', wintypes.DWORD),
                ('biClrImportant', wintypes.DWORD),
            ]

        rect = wintypes.RECT()
        user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rect))
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if user32.IsIconic(ctypes.c_void_p(hwnd)) or width < 8 or height < 8:
            raise RuntimeError('The window is minimized or too small to capture. Restore it first.')
        handle = ctypes.c_void_p(hwnd)
        hdc = user32.GetWindowDC(handle)
        memory = gdi32.CreateCompatibleDC(hdc)
        bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
        previous = gdi32.SelectObject(memory, bitmap)
        try:
            user32.PrintWindow(handle, memory, 2)  # PW_RENDERFULLCONTENT
            header = BITMAPINFOHEADER(40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
            buffer = ctypes.create_string_buffer(width * height * 4)
            gdi32.GetDIBits(memory, bitmap, 0, height, buffer, ctypes.byref(header), 0)
        finally:
            gdi32.SelectObject(memory, previous)
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(memory)
            user32.ReleaseDC(handle, hdc)
        image = Image.frombuffer('RGBA', (width, height), buffer, 'raw', 'BGRA', 0, 1).convert('RGB')
        return image, (rect.left, rect.top, width, height)

    def elements(self, scale: float, hwnd=None, budget: float = 1.5, limit: int = 70):
        """Clickable controls of one window (the foreground one, or `hwnd`) as numbered elements in screenshot
        coordinates. Returns (elements, focused_password). Empty when UI Automation is unavailable."""
        self.controls = {}
        if sys.platform != 'win32':
            return [], False
        try:
            import uiautomation as auto
        except Exception:
            return [], False
        left, top, width, height = self.region or (self.left, self.top, self.width, self.height)
        found, started = [], time.monotonic()
        focused_password = False
        try:
            focused = auto.GetFocusedControl()
            focused_password = bool(focused is not None and getattr(focused, 'IsPassword', False))
            if hwnd is not None:
                top_control = auto.ControlFromHandle(hwnd)
            else:
                top_control = auto.GetForegroundControl()
                top_control = (top_control.GetTopLevelControl() if top_control else None) or top_control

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
                            if left <= cx < left + width and top <= cy < top + height:
                                is_password = bool(getattr(child, 'IsPassword', False))
                                element_id = len(found) + 1
                                self.controls[element_id] = child
                                found.append(
                                    {
                                        'id': element_id,
                                        'role': child.ControlTypeName.replace('Control', ''),
                                        # Never read what is typed into a password box.
                                        'name': '' if is_password else (child.Name or '')[:60],
                                        'x': round((cx - left) * scale),
                                        'y': round((cy - top) * scale),
                                        'password': is_password,
                                    }
                                )
                    walk(child, depth + 1)

            if top_control is not None:
                walk(top_control, 0)
        except Exception:
            pass
        return found, focused_password

    # ------------------------------------------------------------- live view

    def snapshot(self) -> dict:
        """One cheap frame for the live view: a smaller picture and no control list."""
        from PIL import Image

        with (getattr(self.mss, 'MSS', None) or self.mss.mss)() as sct:
            shot = sct.grab({'left': self.left, 'top': self.top, 'width': self.width, 'height': self.height})
        image = Image.frombytes('RGB', shot.size, shot.rgb)
        scale = min(1.0, STREAM_WIDTH / image.width)
        if scale < 1.0:
            image = image.resize((round(image.width * scale), round(image.height * scale)), Image.BILINEAR)
        thumb = list(image.convert('L').resize((64, 36)).tobytes())
        change = 1.0
        previous = getattr(self, 'stream_thumb', None)
        if previous is not None:
            change = sum(abs(a - b) for a, b in zip(thumb, previous)) / (255 * len(thumb))
        self.stream_thumb = thumb
        out = io.BytesIO()
        image.save(out, format='JPEG', quality=STREAM_QUALITY)
        return {
            'image_b64': base64.b64encode(out.getvalue()).decode(),
            'width': image.width,
            'height': image.height,
            'active_window': self.active_window(),
            'change': change,
        }

    # ------------------------------------------------------------- observe

    def observe(self, mode: str = 'drive', target: str | None = None) -> dict:
        from PIL import Image

        hwnd = None
        self.region = None
        if target:
            hwnd = self.find_window(target)
            if hwnd is None and mode == 'background':
                hwnd = self._open_for_background(target)
            if hwnd is None:
                raise RuntimeError(f'No open window has "{target}" in its title')
            image, self.region = self._capture_window(hwnd)
        else:
            with (getattr(self.mss, 'MSS', None) or self.mss.mss)() as sct:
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
        elements, focused_password = self.elements(scale, hwnd)
        title = ''
        if hwnd is not None:
            title = next((text for h, text in self._windows() if h == hwnd), target or '')
        return {
            'elements': elements,
            'focused_password': focused_password,
            'image_b64': base64.b64encode(out.getvalue()).decode(),
            'width': image.width,
            'height': image.height,
            'active_window': title or self.active_window(),
            'windows': windows,
            'change': round(change, 4),
        }

    # ------------------------------------------------------------- act

    def _real(self, x, y, space):
        sw, sh = space
        left, top, width, height = self.region or (self.left, self.top, self.width, self.height)
        return left + round(x * width / sw), top + round(y * height / sh)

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

    BLOCKED_IN_PRIVATE = ('win', 'meta', 'cmd', 'super')

    def _act_background(self, action: dict) -> dict:
        """Operate a control of the chosen app through UI Automation. The mouse and keyboard are never used and the
        app does not need to be in front."""
        kind = action.get('kind')
        if kind == 'wait':
            time.sleep(min(float(action['seconds']), 10))
            return {'ok': True}
        if kind not in ('click', 'type'):
            return {'ok': False, 'error': f'background_refused: "{kind}" needs the mouse or keyboard'}
        control = self.controls.get(action.get('element'))
        if control is None:
            return {'ok': False, 'error': 'stale_target: that element is not on the latest screen'}
        try:
            if kind == 'click':
                for getter, method in (
                    ('GetInvokePattern', 'Invoke'),
                    ('GetTogglePattern', 'Toggle'),
                    ('GetSelectionItemPattern', 'Select'),
                    ('GetExpandCollapsePattern', 'Expand'),
                ):
                    pattern = getattr(control, getter)()
                    if pattern:
                        getattr(pattern, method)()
                        time.sleep(0.3)
                        return {'ok': True}
                return {
                    'ok': False,
                    'error': 'background_unsupported: this control cannot be operated without the mouse',
                }
            if getattr(control, 'IsPassword', False):
                return {'ok': False, 'error': 'secure_field: passwords are never typed'}
            pattern = control.GetValuePattern()
            if not pattern or pattern.IsReadOnly:
                return {
                    'ok': False,
                    'error': 'background_unsupported: this control does not accept text without a keyboard',
                }
            text = action['text']
            if not isinstance(text, str) or len(text) > 2000:
                return {'ok': False, 'error': 'Invalid text'}
            wanted = (pattern.Value or '') + text
            pattern.SetValue(wanted)
            time.sleep(0.2)
            if not texts_match(pattern.Value or '', wanted, text):
                return {'ok': False, 'error': 'background_unsupported: the control ignored the text'}
            return {'ok': True}
        except Exception as exc:
            return {'ok': False, 'error': f'{type(exc).__name__}: {str(exc)[:160]}'}

    def _private_refusal(self, action: dict, target: str):
        """Single-app (private) Drive: nothing may leave the chosen window."""
        kind = action.get('kind')
        if kind in ('open_app', 'focus_window'):
            return f'private_refused: "{kind}" would leave the chosen app'
        if kind == 'key':
            for combo in action.get('keys', []):
                parts = set(combo.split('+'))
                if parts & set(self.BLOCKED_IN_PRIVATE) or combo in ('alt+tab', 'ctrl+alt+delete', 'ctrl+shift+escape'):
                    return f'private_refused: {combo} is a system-wide shortcut'
        hwnd = self.find_window(target)
        if hwnd is None:
            return f'off_target_window: no window with "{target}" in its title'
        if sys.platform == 'win32':
            import ctypes

            user32 = ctypes.windll.user32
            if user32.GetForegroundWindow() != hwnd:
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
                time.sleep(0.2)
                if user32.GetForegroundWindow() != hwnd:
                    return 'off_target_window: the chosen app is not in front, so input would go elsewhere'
        return None

    def act(self, action: dict, space, mode: str = 'drive', target: str | None = None) -> dict:
        kind = action.get('kind')
        if self.abort:
            return {'ok': False, 'takeover': True, 'error': 'Stopped with Esc twice'}
        if kind not in ALLOWED:
            return {'ok': False, 'error': f'The agent refuses the action "{kind}"'}
        if mode == 'background':
            return self._act_background(action)
        if target:
            refusal = self._private_refusal(action, target)
            if refusal:
                return {'ok': False, 'error': refusal}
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


class AgentRefused(Exception):
    """The server answered but would not accept this computer (bad code, expired, or removed in Zea)."""


async def stream_frames(ws, desktop, loop, fps: float):
    """Send live frames while Live view is on. Stops when Esc is pressed twice (desktop.abort) or when cancelled."""
    last_sent, sequence = 0.0, 0
    while not desktop.abort:
        started = time.monotonic()
        try:
            frame = await loop.run_in_executor(None, desktop.snapshot)
        except Exception:
            await asyncio.sleep(1)
            continue
        if should_send_frame(frame.pop('change'), started - last_sent):
            sequence += 1
            last_sent = started
            await ws.send(json.dumps({'type': 'frame', 'seq': sequence, **frame}))
        await asyncio.sleep(max(0.0, 1.0 / fps - (time.monotonic() - started)))
    await ws.send(json.dumps({'type': 'emergency_stop'}))


async def run(
    server: str,
    code: str | None,
    name: str,
    insecure: bool,
    ca_file: str | None,
    device_token: str | None = None,
    on_status=None,
    on_token=None,
    stop: threading.Event | None = None,
    on_overlay=None,
):
    """Connect once and serve commands until the connection ends or `stop` is set.

    Pair with a one-time `code`, or reconnect with the `device_token` the server handed out when pairing."""
    import websockets

    say = on_status or log

    base = server.rstrip('/')
    if base.startswith('http://localhost'):
        base = base.replace(
            'http://localhost', 'http://127.0.0.1', 1
        )  # avoids a ~2 second IPv6 lookup delay on Windows
    url = re.sub(r'^http', 'ws', base) + '/api/v1/computer-use/agent/connect'
    context = None
    if url.startswith('wss://'):
        context = ssl.create_default_context(cafile=ca_file)
        if insecure:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
    desktop = Desktop()
    loop = asyncio.get_running_loop()
    stop_watch = threading.Event()
    emergency = {'ws': None}
    streamer = {'task': None}

    def esc_twice():
        desktop.abort = True
        log('Esc twice: stopping everything.')
        if emergency['ws'] is not None:
            asyncio.run_coroutine_threadsafe(emergency['ws'].send(json.dumps({'type': 'emergency_stop'})), loop)

    threading.Thread(target=watch_escape, args=(esc_twice, stop_watch), daemon=True).start()
    say(f'Connecting to {base} ...')
    async with websockets.connect(url, ssl=context, max_size=8 * 1024 * 1024, ping_interval=20) as ws:
        await ws.send(
            json.dumps(
                {
                    'type': 'hello',
                    'version': VERSION,
                    **({'code': code} if code else {'device_token': device_token}),
                    'name': name,
                    'os': platform.platform(),
                    'screen': {'width': desktop.width, 'height': desktop.height},
                }
            )
        )
        first = json.loads(await ws.recv())
        if first.get('type') != 'ready':
            raise AgentRefused(first.get('error', 'unknown error'))
        if first.get('device_token') and on_token:
            on_token(first['device_token'])
        emergency['ws'] = ws
        say('Connected. Zea can use this computer while a task runs. Press Esc twice to stop everything.')

        async def watch_stop():
            while stop is not None and not stop.is_set():
                await asyncio.sleep(0.3)
            if stop is not None:
                await ws.close()

        async def heartbeat():
            while True:
                await asyncio.sleep(15)
                await ws.send(json.dumps({'type': 'heartbeat'}))

        beat = asyncio.create_task(heartbeat())
        stopper = asyncio.create_task(watch_stop()) if stop is not None else None
        try:
            async for raw in ws:
                message = json.loads(raw)
                if message.get('type') != 'cmd':
                    continue
                if message.get('cmd') == 'observe':
                    desktop.abort = False if message.get('mode') else desktop.abort
                    try:
                        observation = await loop.run_in_executor(
                            None, desktop.observe, message.get('mode', 'drive'), message.get('target')
                        )
                        reply = {'ok': True, 'observation': observation}
                    except Exception as exc:
                        reply = {'ok': False, 'error': f'{type(exc).__name__}: {str(exc)[:160]}'}
                elif message.get('cmd') == 'act':
                    action = message.get('action') or {}
                    log(f'action: {action.get("kind")} {action.get("target") or action.get("name") or ""}')
                    reply = await loop.run_in_executor(
                        None,
                        desktop.act,
                        action,
                        message.get('space') or (1, 1),
                        message.get('mode', 'drive'),
                        message.get('target'),
                    )
                    if reply.get('takeover'):
                        await ws.send(json.dumps({'type': 'emergency_stop'}))
                        log('Stopped: ' + str(reply.get('error')))
                elif message.get('cmd') == 'stream':
                    if message.get('on'):
                        if streamer['task'] is None or streamer['task'].done():
                            desktop.abort = False
                            desktop.stream_thumb = None
                            streamer['task'] = asyncio.create_task(
                                stream_frames(ws, desktop, loop, min(max(float(message.get('fps') or 2), 0.5), 4.0))
                            )
                            say('Live view is ON: Zea can see your screen. Press Esc twice to stop.')
                    elif streamer['task'] is not None:
                        streamer['task'].cancel()
                        streamer['task'] = None
                        say('Live view is off.')
                    reply = {'ok': True}
                elif message.get('cmd') == 'overlay':
                    if on_overlay is None:
                        reply = {'ok': False, 'error': 'overlay_unsupported'}
                    else:
                        placed = overlay_items_for_screen(desktop, message.get('items'), message.get('space') or (1, 1))
                        on_overlay(
                            placed,
                            min(max(float(message.get('ttl') or 5), 0.5), 300.0),
                            (desktop.left, desktop.top, desktop.width, desktop.height),
                        )
                        reply = {'ok': True}
                else:
                    reply = {'ok': False, 'error': 'Unknown command'}
                await ws.send(json.dumps({'type': 'reply', 'id': message.get('id'), **reply}))
        finally:
            beat.cancel()
            if streamer['task'] is not None:
                streamer['task'].cancel()
            if stopper:
                stopper.cancel()
            stop_watch.set()
    say('Disconnected.')


def main():
    parser = argparse.ArgumentParser(description='Zea desktop agent (Beta, Windows)')
    parser.add_argument('--server', required=True, help='Your Zea address, e.g. http://localhost:3000')
    parser.add_argument('--code', required=True, help='The pairing code shown in Zea > Computer Use')
    parser.add_argument('--name', default=socket.gethostname(), help='A name for this computer')
    parser.add_argument('--ca-file', help='A certificate file to trust (for a self-signed LAN server)')
    parser.add_argument('--yes', action='store_true', help='Accept the privacy notice without asking')
    parser.add_argument('--insecure', action='store_true', help='Skip HTTPS certificate checks (not recommended)')
    args = parser.parse_args()
    if sys.platform != 'win32':
        print('Note: this beta is built and tested on Windows. Window listing is unavailable on other systems.')
    ensure_consent(args.server.rstrip('/'), args.yes)
    try:
        asyncio.run(run(args.server, args.code.strip().upper(), args.name, args.insecure, args.ca_file))
    except KeyboardInterrupt:
        log('Stopped.')
    except AgentRefused as exc:
        raise SystemExit(f'The server refused this computer: {exc}')
    except Exception as exc:
        raise SystemExit(f'Could not connect: {type(exc).__name__}: {exc}')


if __name__ == '__main__':
    main()
