"""Connections from desktop agents, one-time pairing codes and the active task of each user.

Everything here is in memory and per process: a desktop agent connects to the same Zea process that runs its task.
Run Zea with a single worker (the default) or route a user's agent and browser to the same worker.
"""

from __future__ import annotations

import asyncio
import secrets
import time

from open_webui.utils.computer_use.live import valid_frame
from uuid import uuid4

PAIR_TTL = 600
MAX_PAIRINGS_PER_USER = 5
# No ambiguous characters (0/O, 1/I/L), so a code can be read out and typed without mistakes.
CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
CALL_TIMEOUT = 45
MAX_REPLY_BYTES = 6 * 1024 * 1024


class AgentGone(ConnectionError):
    pass


class AgentConnection:
    def __init__(self, ws, user_id: str, info: dict):
        self.ws, self.user_id, self.info = ws, user_id, info
        self.pending: dict[str, asyncio.Future] = {}
        self.connected_at = self.last_seen = time.time()
        self.closed = False

    async def call(self, command: dict, timeout: float = CALL_TIMEOUT) -> dict:
        if self.closed:
            raise AgentGone('The desktop agent is not connected')
        call_id = uuid4().hex
        future = asyncio.get_running_loop().create_future()
        self.pending[call_id] = future
        try:
            await self.ws.send_json({'type': 'cmd', 'id': call_id, **command})
            return await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError as exc:
            raise AgentGone('The desktop agent did not answer in time') from exc
        finally:
            self.pending.pop(call_id, None)

    def reply(self, message: dict):
        self.last_seen = time.time()
        future = self.pending.get(message.get('id'))
        if future and not future.done():
            future.set_result(message)

    def close(self):
        self.closed = True
        for future in self.pending.values():
            if not future.done():
                future.set_exception(AgentGone('The desktop agent disconnected'))


class RemoteAgent:
    """What the engine drives: the user's desktop, over the agent connection."""

    def __init__(self, connection: AgentConnection, mode: str = 'drive', target: str | None = None):
        self.connection = connection
        self.mode, self.target = mode, (target or None)

    async def observe(self) -> dict:
        command = {'cmd': 'observe', 'mode': self.mode}
        if self.target:
            command['target'] = self.target  # look at one window only (Background and Private)
        reply = await self.connection.call(command)
        if not reply.get('ok'):
            raise AgentGone(reply.get('error') or 'The desktop agent could not capture the screen')
        return reply['observation']

    async def overlay(self, items: list, space, ttl: float = 5.0) -> bool:
        """Draw rings and labels on the user's real screen. Best effort: a failure never affects the task."""
        command = {'cmd': 'overlay', 'items': items, 'space': list(space), 'ttl': ttl, 'mode': self.mode}
        if self.target:
            command['target'] = self.target
        try:
            reply = await self.connection.call(command, timeout=5)
        except Exception:
            return False
        return bool(reply.get('ok'))

    async def execute(self, action: dict, space) -> dict:
        command = {'cmd': 'act', 'action': action, 'space': list(space), 'mode': self.mode}
        if self.target:
            command['target'] = self.target
        reply = await self.connection.call(command, timeout=60)
        return {k: reply.get(k) for k in ('ok', 'error', 'takeover')}


class ActiveRun:
    def __init__(self, task_id: str, runner):
        self.task_id, self.runner = task_id, runner
        self.job: asyncio.Task | None = None
        self.metrics = None
        self.preview: dict | None = None
        self.confirmation: dict | None = None
        self.guide: list[dict] = []
        self.notes: list[str] = []
        self.finished = False


class Hub:
    def __init__(self):
        self.connections: dict[str, AgentConnection] = {}
        self.pairings: dict[str, tuple[str, float]] = {}
        self.runs: dict[str, ActiveRun] = {}
        self.live: dict[str, dict] = {}  # user id -> {'since', 'excluded', 'blocked'} while Live view is on
        self.frames: dict[str, dict] = {}  # user id -> the latest live frame, in memory only

    # ----------------------------------------------------------- pairing

    def new_pairing(self, user_id: str) -> str:
        now = time.time()
        self.pairings = {c: v for c, v in self.pairings.items() if v[1] > now}
        if sum(1 for owner, _ in self.pairings.values() if owner == user_id) >= MAX_PAIRINGS_PER_USER:
            raise ValueError('Too many unused pairing codes. Wait a few minutes and try again.')
        raw = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        code = f'{raw[:4]}-{raw[4:]}'
        self.pairings[code] = (user_id, now + PAIR_TTL)
        return code

    def claim(self, code: str) -> str | None:
        """Single use: the code stops working the moment it is claimed."""
        entry = self.pairings.pop(str(code or '').strip().upper(), None)
        return entry[0] if entry and entry[1] > time.time() else None

    # ----------------------------------------------------------- live view

    def set_live(self, user_id: str, excluded) -> None:
        self.live[user_id] = {
            'since': time.time(),
            'excluded': [str(e).lower() for e in (excluded or []) if str(e).strip()],
            'blocked': None,
        }
        self.frames.pop(user_id, None)

    def clear_live(self, user_id: str) -> None:
        self.live.pop(user_id, None)
        self.frames.pop(user_id, None)

    def store_frame(self, user_id: str, message) -> bool:
        """Keep the latest live frame. Only while Live view is on, and never a window on the never-capture list: that
        frame is dropped, the previous one is wiped, and the viewer is told why."""
        state = self.live.get(user_id)
        frame = valid_frame(message) if state else None
        if frame is None:
            return False
        title = frame['active_window'].lower()
        hit = next((term for term in state['excluded'] if term in title), None)
        if hit:
            self.frames.pop(user_id, None)
            state['blocked'] = frame['active_window']
            return False
        state['blocked'] = None
        self.frames[user_id] = {**frame, 'ts': time.time()}
        return True

    def latest_frame(self, user_id: str):
        frame = self.frames.get(user_id)
        return {**frame, 'age': time.time() - frame['ts']} if frame else None

    # ----------------------------------------------------------- connections

    def attach(self, connection: AgentConnection):
        previous = self.connections.get(connection.user_id)
        if previous:
            previous.close()
        self.connections[connection.user_id] = connection

    def detach(self, connection: AgentConnection):
        connection.close()
        if self.connections.get(connection.user_id) is connection:
            del self.connections[connection.user_id]
            self.clear_live(connection.user_id)  # no agent, no live view: the picture is erased
        # Losing the desktop mid-task must stop the task: nothing may act without the user's agent.
        run = self.runs.get(connection.user_id)
        if run and not run.finished:
            run.runner.stop()

    def agent_for(self, user_id: str) -> AgentConnection | None:
        connection = self.connections.get(user_id)
        return connection if connection and not connection.closed else None


hub = Hub()
