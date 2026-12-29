#!/usr/bin/env python3
"""Zea Desktop Agent (Windows app). Double-click to run: no terminal, no Python needed when installed from the .exe.

In Zea, open Computer Use and press "Connect this computer": the page opens this app through a zea-agent:// link and
it connects by itself. After the first time it remembers the computer (a revocable device token, stored only on this
PC) and reconnects whenever Zea is reachable. Remove the computer in Zea to cut it off at any time.

Command line (for scripts and tests):
    ZeaAgent.exe                         open the window; reconnect with the saved token
    ZeaAgent.exe "zea-agent://pair?..."  what the page's button runs
    ZeaAgent.exe --background            start minimized (used by "Start with Windows")
    ZeaAgent.exe --selftest              check capture, controls and the window libraries, then exit
    ZeaAgent.exe --register / --unregister   add or remove the zea-agent:// link handler
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import pathlib
import re
import socket
import sys
import threading
import time
import urllib.parse

import zea_agent as core

HOME = pathlib.Path.home() / '.zea-agent'
STORE = HOME / 'device.json'
PENDING = HOME / 'pending-uri'
LOG_FILE = HOME / 'agent.log'
SCHEME = 'zea-agent'
CODE_RE = re.compile(r'^[A-Z2-9]{4}-[A-Z2-9]{4}$')
APP_NAME = 'Zea Desktop Agent'


# ----------------------------------------------------------------------------------------------- pure helpers


def server_allowed(server: str) -> bool:
    """Where this app may connect. https anywhere; plain http only to this PC or a private network."""
    try:
        parsed = urllib.parse.urlparse(server)
        host = parsed.hostname
    except ValueError:
        return False
    if parsed.scheme not in ('http', 'https') or not host or parsed.username or parsed.password:
        return False
    if parsed.scheme == 'https':
        return True
    if host == 'localhost':
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


def normalize_server(server: str) -> str:
    parsed = urllib.parse.urlparse(server)
    return f'{parsed.scheme}://{parsed.netloc}'.rstrip('/')


def parse_pair_uri(uri: str):
    """{'server','code','name'} from zea-agent://pair?server=...&code=..., or None if it is not a valid link."""
    try:
        parsed = urllib.parse.urlparse(uri)
        if parsed.scheme != SCHEME or (parsed.netloc or parsed.path.strip('/')) != 'pair':
            return None
        query = urllib.parse.parse_qs(parsed.query)
        server = (query.get('server') or [''])[0]
        code = (query.get('code') or [''])[0].strip().upper()
        name = ((query.get('name') or [''])[0] or socket.gethostname())[:100]
    except ValueError:
        return None
    if not server_allowed(server) or not CODE_RE.match(code):
        return None
    return {'server': normalize_server(server), 'code': code, 'name': name}


def pairing_from_download_urls(urls):
    """Pair using the address this program was downloaded from. The Zea page downloads the app from
    <server>/api/v1/computer-use/agent/download?code=XXXX-XXXX, and Windows remembers that address with the file."""
    for url in urls:
        try:
            parsed = urllib.parse.urlparse(url.strip())
            code = ((urllib.parse.parse_qs(parsed.query).get('code') or [''])[0]).strip().upper()
        except ValueError:
            continue
        server = f'{parsed.scheme}://{parsed.netloc}'
        if (
            parsed.path.rstrip('/').endswith('/api/v1/computer-use/agent/download')
            and CODE_RE.match(code)
            and server_allowed(server)
        ):
            return {'server': normalize_server(server), 'code': code, 'name': socket.gethostname()[:100]}
    return None


def download_origin_urls(exe_path: str):
    """The addresses Windows recorded for a downloaded file (its Zone.Identifier stream). Empty if there are none."""
    try:
        with open(f'{exe_path}:Zone.Identifier', encoding='utf-8', errors='replace') as stream:
            text = stream.read(4000)
    except OSError:
        return []
    return [
        line.split('=', 1)[1].strip()
        for line in text.splitlines()
        if line.startswith(('HostUrl=', 'ReferrerUrl=')) and '=' in line
    ]


def load_store() -> dict:
    try:
        data = json.loads(STORE.read_text())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_device(server: str, name: str, token: str) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    data = load_store()
    data.setdefault('devices', {})[server] = {'name': name, 'token': token, 'saved_at': int(time.time())}
    data['last_server'] = server
    STORE.write_text(json.dumps(data))
    try:
        STORE.chmod(0o600)
    except OSError:
        pass


def forget_device(server: str | None = None) -> None:
    data = load_store()
    devices = data.get('devices', {})
    for key in [server] if server else list(devices):
        devices.pop(key, None)
    if not devices:
        data.pop('last_server', None)
    HOME.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data))


def saved_target():
    """The computer this PC was last paired with, to reconnect on start: {'server','name','token'} or None."""
    data = load_store()
    server = data.get('last_server')
    device = (data.get('devices') or {}).get(server) if server else None
    if device and device.get('token') and server_allowed(server):
        return {'server': server, 'name': device.get('name') or socket.gethostname(), 'token': device['token']}
    return None


# ----------------------------------------------------------------------------------------------- Windows glue


def launch_command() -> str:
    """The command that starts this app: the .exe when packaged, else python and this script."""
    if getattr(sys, 'frozen', False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{pathlib.Path(__file__).resolve()}"'


def register_protocol() -> bool:
    """Let the browser open this app from a zea-agent:// link. Per user, so no administrator rights are needed."""
    if sys.platform != 'win32':
        return False
    import winreg

    root = rf'Software\Classes\{SCHEME}'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, root) as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:Zea Desktop Agent')
        winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, root + r'\shell\open\command') as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, f'{launch_command()} "%1"')
    return True


def unregister_protocol() -> None:
    if sys.platform != 'win32':
        return
    import winreg

    base = rf'Software\Classes\{SCHEME}'
    for sub in (r'\shell\open\command', r'\shell\open', r'\shell', ''):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + sub)
        except OSError:
            pass


def protocol_registered() -> bool:
    if sys.platform != 'win32':
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf'Software\Classes\{SCHEME}\shell\open\command') as key:
            return bool(winreg.QueryValueEx(key, '')[0])
    except OSError:
        return False


RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'


def startup_enabled() -> bool:
    if sys.platform != 'win32':
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, 'ZeaDesktopAgent')
            return True
    except OSError:
        return False


def set_startup(enabled: bool) -> None:
    if sys.platform != 'win32':
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, 'ZeaDesktopAgent', 0, winreg.REG_SZ, f'{launch_command()} --background')
        else:
            try:
                winreg.DeleteValue(key, 'ZeaDesktopAgent')
            except OSError:
                pass


def acquire_single_instance():
    """True if this is the only running copy. A second copy hands its link to the first through a file."""
    if sys.platform != 'win32':
        return True
    import ctypes

    handle = ctypes.windll.kernel32.CreateMutexW(None, False, 'Local\\ZeaDesktopAgentApp')
    acquire_single_instance.handle = handle  # keep it alive for the life of the process
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


# ----------------------------------------------------------------------------------------------- on-screen guidance

TRANSPARENT = '#010101'  # this colour is see-through
MARK = '#FF3B30'


def make_click_through(window) -> None:
    """Let mouse clicks pass through the window to whatever is underneath, and keep it from taking focus."""
    if sys.platform != 'win32':
        return
    import ctypes

    user32 = ctypes.windll.user32
    hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
    style = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
    # LAYERED | TRANSPARENT (clicks pass through) | TOOLWINDOW (no taskbar button) | NOACTIVATE
    user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80 | 0x08000000)


class Overlay:
    """Rings, numbers and labels drawn over the real screen to show where to click. It cannot be clicked: it only draws."""

    def __init__(self, root):
        self.root, self.window, self.canvas, self.job, self.geometry = root, None, None, None, None

    def _ensure(self, geometry):
        import tkinter as tk

        if self.window is not None and self.geometry == geometry:
            return
        if self.window is not None:
            self.window.destroy()
        left, top, width, height = geometry
        window = tk.Toplevel(self.root)
        window.overrideredirect(True)
        window.attributes('-topmost', True)
        window.configure(bg=TRANSPARENT)
        window.attributes('-transparentcolor', TRANSPARENT)
        window.geometry(f'{width}x{height}+{left}+{top}')
        canvas = tk.Canvas(window, width=width, height=height, bg=TRANSPARENT, highlightthickness=0)
        canvas.pack()
        window.update_idletasks()
        make_click_through(window)
        self.window, self.canvas, self.geometry = window, canvas, geometry

    def clear(self):
        if self.job is not None:
            self.root.after_cancel(self.job)
            self.job = None
        if self.canvas is not None:
            self.canvas.delete('all')

    def show(self, items, ttl, geometry, replace=True):
        self._ensure(geometry)
        if replace:
            self.clear()
        elif self.job is not None:
            self.root.after_cancel(self.job)
        canvas, width = self.canvas, geometry[2]
        radius = 30
        for item in items:
            x, y = item['x'], item['y']
            shape = item.get('shape', 'ring')
            if shape == 'box' and 'x2' in item:
                # A rectangle around a whole area. The label sits beside its top-right corner.
                canvas.create_rectangle(x, y, item['x2'], item['y2'], outline=MARK, width=5)
                x, y, radius = item['x2'], y, 0
            elif shape == 'arrow':
                # An arrow whose tip is at the target, coming in from the upper left.
                tail = (x - 110, y - 110)
                canvas.create_line(*tail, x, y, fill=MARK, width=7, arrow='last', arrowshape=(22, 26, 10))
                x, y, radius = tail[0], tail[1], 0
            else:
                canvas.create_oval(x - radius, y - radius, x + radius, y + radius, outline=MARK, width=5)
                canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=MARK, outline=MARK)
            if item.get('n'):
                bx, by = x - radius, y - radius
                canvas.create_oval(bx - 13, by - 13, bx + 13, by + 13, fill=MARK, outline='white', width=2)
                canvas.create_text(bx, by, text=str(item['n']), fill='white', font=('Segoe UI', 11, 'bold'))
            if item.get('text'):
                right = x + radius + 14
                anchor, tx = ('w', right) if right + 260 < width else ('e', x - radius - 14)
                text = canvas.create_text(
                    tx, y, text=item['text'], anchor=anchor, fill='#111111', font=('Segoe UI', 11, 'bold'), width=240
                )
                x1, y1, x2, y2 = canvas.bbox(text)
                box = canvas.create_rectangle(x1 - 8, y1 - 5, x2 + 8, y2 + 5, fill='white', outline=MARK, width=2)
                canvas.tag_lower(box, text)
        self.job = self.root.after(int(ttl * 1000), self.clear)


def enable_dpi_awareness() -> None:
    """Screen positions must be in real pixels, or rings land in the wrong place on scaled displays."""
    if sys.platform != 'win32':
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def overlay_demo(seconds: float = 6.0) -> int:
    """Shows a test pointer in the middle of the screen, so you can see what on-screen guidance looks like."""
    import tkinter as tk

    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    width, height = root.winfo_screenwidth(), root.winfo_screenheight()
    Overlay(root).show(
        [{'x': width // 2, 'y': height // 2, 'n': 1, 'text': 'This is where Zea will point (test pointer)'}],
        seconds,
        (0, 0, width, height),
    )
    root.after(int(seconds * 1000) + 500, root.destroy)
    root.mainloop()
    return 0


# ----------------------------------------------------------------------------------------------- the window


class App:
    def __init__(self, background: bool = False, headless: bool = False):
        import tkinter as tk
        from tkinter import messagebox, ttk

        self.tk, self.messagebox = tk, messagebox
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.geometry('460x300')
        self.root.resizable(False, False)
        self.quitting = threading.Event()
        self.target = None
        self.stop = None
        self.lock = threading.Lock()
        self.status_var = tk.StringVar(value='Starting...')
        self.server_var = tk.StringVar(value='')
        self.startup_var = tk.BooleanVar(value=startup_enabled())

        frame = ttk.Frame(self.root, padding=18)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text=APP_NAME, font=('Segoe UI', 14, 'bold')).pack(anchor='w')
        ttk.Label(frame, textvariable=self.status_var, wraplength=420, font=('Segoe UI', 10)).pack(
            anchor='w', pady=(10, 0)
        )
        ttk.Label(frame, textvariable=self.server_var, foreground='#666666').pack(anchor='w')
        ttk.Label(
            frame,
            text=(
                'Zea can see and use this computer only while a task is running.\n'
                'To stop everything at once, press Esc twice. You can also press Stop in Zea,\n'
                'or move the mouse into the top-left corner of the screen.'
            ),
            justify='left',
            font=('Segoe UI', 9),
        ).pack(anchor='w', pady=14)
        ttk.Checkbutton(frame, text='Start with Windows', variable=self.startup_var, command=self.toggle_startup).pack(
            anchor='w'
        )
        buttons = ttk.Frame(frame)
        buttons.pack(anchor='w', pady=14)
        ttk.Button(buttons, text='Show a test pointer', command=self.test_pointer).pack(side='left', padx=(0, 8))
        ttk.Button(buttons, text='Quit', command=self.quit).pack(side='left')
        ttk.Button(buttons, text='Forget this computer here', command=self.forget).pack(side='left', padx=8)
        self.root.protocol('WM_DELETE_WINDOW', self.quit)
        if headless:
            self.root.withdraw()
        elif background:
            self.root.iconify()
        self.overlay = Overlay(self.root)
        self.worker = threading.Thread(target=self.work, daemon=True)

    # ---- UI helpers (called from any thread)
    def status(self, text: str):
        core.log(text)
        try:
            self.root.after(0, lambda: self.status_var.set(text))
        except Exception:
            pass

    def toggle_startup(self):
        try:
            set_startup(self.startup_var.get())
        except OSError as exc:
            self.messagebox.showerror(APP_NAME, f'Could not change the setting: {exc}')
            self.startup_var.set(startup_enabled())

    def test_pointer(self):
        width, height = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.overlay.show(
            [{'x': width // 2, 'y': height // 2, 'n': 1, 'text': 'This is where Zea will point (test pointer)'}],
            5,
            (0, 0, width, height),
        )

    def show_overlay(self, items, ttl, geometry):
        """Called from the connection thread: drawing must happen on the window's own thread."""
        self.root.after(0, lambda: self.overlay.show(items, ttl, geometry))

    def forget(self):
        if not self.messagebox.askyesno(
            APP_NAME,
            'Forget this computer on this PC?\n\nIt will disconnect. To connect again, press "Connect this computer" '
            'in Zea. Also remove it in Zea (Computer Use > Your computers) so the old link stops working.',
        ):
            return
        forget_device()
        self.disconnect_current()
        self.set_target(None)
        self.status('Forgotten. Press "Connect this computer" in Zea to connect again.')
        self.server_var.set('')

    def quit(self):
        self.quitting.set()
        self.disconnect_current()
        self.root.after(200, self.root.destroy)

    # ---- connection control
    def disconnect_current(self):
        with self.lock:
            if self.stop is not None:
                self.stop.set()

    def set_target(self, target):
        with self.lock:
            self.target = target

    def take_target(self):
        with self.lock:
            return self.target

    def consent(self, server: str) -> bool:
        if core.consent_given(server):
            return True
        text = (
            f'Connect this computer to\n\n    {server}\n\n'
            'While a task runs, screenshots of your screen (or of one app you choose) go to that Zea server and to the '
            'AI model you pick there. Window titles and the names of on-screen controls go with them. Nothing is '
            'captured when no task is running, and passwords are never read or typed.\n\n'
            'Only continue if this is YOUR Zea server.'
        )
        if self.messagebox.askyesno(APP_NAME, text, icon='question'):
            core.record_consent(server)
            return True
        return False

    def handle_uri(self, uri: str):
        pair = parse_pair_uri(uri)
        if pair is None:
            self.status('That link is not a valid Zea pairing link.')
            return
        if not self.consent(pair['server']):
            self.status('Not connected: you did not accept the privacy notice.')
            return
        self.disconnect_current()
        self.set_target({'server': pair['server'], 'name': pair['name'], 'code': pair['code'], 'token': None})
        self.server_var.set(pair['server'])
        self.root.deiconify()

    def poll_pending(self):
        """A second launch (the page's button clicked again) leaves its link in a file for this copy to handle."""
        try:
            if PENDING.exists():
                uri = PENDING.read_text().strip()
                PENDING.unlink()
                if uri:
                    self.handle_uri(uri)
        except Exception:
            pass
        if not self.quitting.is_set():
            self.root.after(1000, self.poll_pending)

    def work(self):
        """Keeps the connection up: pairs once with a code, then reconnects with the saved token."""
        import asyncio

        while not self.quitting.is_set():
            target = self.take_target()
            if target is None:
                time.sleep(0.5)
                continue
            stop = threading.Event()
            with self.lock:
                self.stop = stop

            def remember(token, target=target):
                target['token'], target['code'] = token, None
                save_device(target['server'], target['name'], token)

            try:
                asyncio.run(
                    core.run(
                        target['server'],
                        target.get('code'),
                        target['name'],
                        False,
                        None,
                        device_token=target.get('token'),
                        on_status=self.status,
                        on_token=remember,
                        stop=stop,
                        on_overlay=self.show_overlay,
                    )
                )
            except core.AgentRefused as exc:
                if target.get('token'):
                    forget_device(target['server'])
                    self.set_target(None)
                    self.status('This computer was removed in Zea. Press "Connect this computer" in Zea again.')
                else:
                    self.set_target(None)
                    self.status(f'Zea did not accept the pairing code: {exc}. Press "Connect this computer" again.')
                continue
            except Exception as exc:
                self.status(f'Could not reach Zea ({type(exc).__name__}). Trying again in a few seconds...')
            if self.quitting.is_set():
                break
            if target.get('token') is None:
                # Never paired successfully: do not loop on a one-time code.
                if self.take_target() is target:
                    self.set_target(None)
                continue
            if self.take_target() is target:
                for _ in range(10):
                    if self.quitting.is_set() or self.take_target() is not target:
                        break
                    time.sleep(0.5)

    def run(self, uri: str | None):
        saved = saved_target()
        downloaded = None
        if not uri and not saved and getattr(sys, 'frozen', False) and sys.platform == 'win32':
            downloaded = pairing_from_download_urls(download_origin_urls(sys.executable))
        if uri:
            self.handle_uri(uri)
        elif downloaded:
            # The page downloaded this app with a one-time code: connect with it, after the usual confirmation.
            self.handle_uri(
                f'{SCHEME}://pair?server={urllib.parse.quote(downloaded["server"], safe="")}&code={downloaded["code"]}'
            )
        elif saved:
            self.server_var.set(saved['server'])
            self.status('Reconnecting to Zea...')
            self.set_target({**saved, 'code': None})
        else:
            self.status('Not connected. In Zea open Computer Use and press "Connect this computer".')
        self.worker.start()
        self.root.after(1000, self.poll_pending)
        self.root.mainloop()


# ----------------------------------------------------------------------------------------------- entry points


def selftest() -> int:
    """Checks that everything the app needs works on this computer, without opening a visible window."""
    report: dict = {'app': APP_NAME, 'frozen': bool(getattr(sys, 'frozen', False))}
    try:
        app = App(headless=True)
        app.root.update()
        report['window'] = 'ok'
        app.root.destroy()
    except Exception as exc:
        report['window'] = f'FAILED {type(exc).__name__}: {exc}'
    try:
        desktop = core.Desktop()
        observation = desktop.observe('drive', None)
        report['screen'] = f'{observation["width"]}x{observation["height"]}, {len(observation["image_b64"]) // 1024} KB'
        report['controls_found'] = len(observation['elements'])
    except Exception as exc:
        report['screen'] = f'FAILED {type(exc).__name__}: {exc}'
    for module in ('websockets', 'pyautogui', 'mss', 'PIL', 'uiautomation'):
        try:
            __import__(module)
            report[module] = 'ok'
        except Exception as exc:
            report[module] = f'FAILED {type(exc).__name__}'
    report['link_handler_registered'] = protocol_registered()
    text = json.dumps(report, indent=1)
    print(text)
    try:  # a windowed app has no console, so the report is also saved
        HOME.mkdir(parents=True, exist_ok=True)
        (HOME / 'selftest.json').write_text(text)
    except OSError:
        pass
    return 0 if all('FAILED' not in str(v) for v in report.values()) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument('uri', nargs='?', help='A zea-agent://pair link (what the page opens)')
    parser.add_argument('--background', action='store_true', help='Start minimized')
    parser.add_argument('--selftest', action='store_true')
    parser.add_argument(
        '--overlay-demo', action='store_true', help='Show a test pointer on the screen for a few seconds'
    )
    parser.add_argument('--register', action='store_true')
    parser.add_argument('--unregister', action='store_true')
    args = parser.parse_args()
    if args.overlay_demo:
        return overlay_demo()
    enable_dpi_awareness()
    if args.selftest:
        return selftest()
    if args.register:
        print('registered' if register_protocol() else 'not supported on this system')
        return 0
    if args.unregister:
        unregister_protocol()
        print('removed')
        return 0
    if not acquire_single_instance():
        if args.uri:
            HOME.mkdir(parents=True, exist_ok=True)
            PENDING.write_text(args.uri)
        return 0  # the running copy handles the link
    try:
        register_protocol()
    except OSError:
        pass
    HOME.mkdir(parents=True, exist_ok=True)
    app = App(background=args.background)
    app.run(args.uri)
    return 0


if __name__ == '__main__':
    sys.exit(main())
