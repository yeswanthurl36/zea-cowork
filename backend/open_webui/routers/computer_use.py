"""Zea Computer Use (Beta): pair a desktop agent, run tasks against it, keep the history.

Rules enforced here, not in the UI:
  * a user can only reach their own desktop agent and their own tasks
  * one running task per user, and losing the agent stops it
  * models are called through Zea's existing gateway with the user's own access
  * screenshots stay in memory; history stores action descriptions only, typed text only as a length
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import Annotated

from open_webui.env import DATA_DIR, STATIC_DIR
from open_webui.internal.db import get_async_db, get_async_session
from open_webui.models.computer_use import ComputerUseAction, ComputerUseDevice, ComputerUseTask
from open_webui.utils.auth import get_verified_user
from open_webui.utils.computer_use import devices, live, mcp
from open_webui.utils.computer_use.actions import ActionError, assess_risk, redact_action, validate_action
from open_webui.utils.computer_use.engine import (
    MODES,
    ImageNotSupported,
    TaskRunner,
    element_line,
    resolve_element,
)
from open_webui.utils.computer_use.fallback import (
    FallbackCaller,
    ModelUnavailable,
    build_chain,
    classify_failure,
    error_detail,
)
from open_webui.utils.computer_use.mcp import ToolError
from open_webui.utils.computer_use.hub import (
    MAX_REPLY_BYTES,
    ActiveRun,
    AgentConnection,
    RemoteAgent,
    hub,
)
from open_webui.utils.computer_use.settings import (
    Metrics,
    SettingsError,
    clean_settings,
    merge_saved,
    summarize,
)
from starlette.concurrency import run_in_threadpool

log = logging.getLogger(__name__)
router = APIRouter()

TERMINAL = ('completed', 'failed', 'stopped', 'needs_input')
Goal = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]


class TaskForm(BaseModel):
    goal: Goal
    mode: Literal['dry_run', 'guide', 'drive', 'background'] = 'dry_run'
    # One application to work inside: required for background, and in the other modes it limits capture and input to
    # that single window (private mode). A part of the window title.
    target_app: str | None = Field(default=None, max_length=120)
    model_id: str = Field(min_length=1, max_length=200)
    decision_model_id: str | None = Field(default=None, max_length=200)
    confirm_every: bool = False


class HealthForm(BaseModel):
    model_id: str = Field(min_length=1, max_length=200)


class ConfirmForm(BaseModel):
    action_id: str = Field(min_length=1, max_length=64)
    approve: bool


# ------------------------------------------------------------------ status and pairing


# Where the page sends people to get the Windows app. A copy served by this Zea server wins; otherwise the public
# release. Set ZEA_AGENT_DOWNLOAD_URL to point somewhere else (for example an internal file share).
DEFAULT_AGENT_DOWNLOAD = 'https://github.com/yeswanthurl36/zea-cowork/releases/download/zea-agent-latest/ZeaAgent.exe'


def _local_agent_app():
    """The Windows app if this server has a copy: shipped with it, or placed in the data folder by the owner."""
    for folder in (STATIC_DIR / 'zea-agent', DATA_DIR / 'zea-agent'):
        if (folder / 'ZeaAgent.exe').is_file():
            return folder / 'ZeaAgent.exe'
    return None


def agent_download_url() -> str:
    if _local_agent_app() is not None:
        return '/api/v1/computer-use/agent/download'
    return os.environ.get('ZEA_AGENT_DOWNLOAD_URL') or DEFAULT_AGENT_DOWNLOAD


@router.get('/agent/download')
async def download_agent_app(code: str | None = None):
    """The Windows app. Public on purpose: it is the same program for everyone and contains no secrets.

    The page adds ?code=... (a one-time pairing code). The server ignores it: the browser records the download address
    with the file, and the app reads the code from there so a first install connects without any typing."""
    from fastapi.responses import FileResponse

    path = _local_agent_app()
    if path is None:
        raise HTTPException(404, 'This server does not have a copy of the app.')
    return FileResponse(
        path,
        filename='ZeaAgent.exe',
        media_type='application/vnd.microsoft.portable-executable',
        headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'},
    )


@router.get('/status')
async def status(user=Depends(get_verified_user)):
    agent = hub.agent_for(user.id)
    run = hub.runs.get(user.id)
    return {
        'modes': list(MODES),
        'unsupported_modes': {},
        'background_note': (
            'Background mode works inside one chosen app by operating its controls, without your mouse or keyboard. '
            'It only works with apps that expose those controls to Windows (most standard apps do; games, canvases '
            'and some custom-drawn apps do not).'
        ),
        'agent': (
            {
                'connected': True,
                'name': agent.info.get('name'),
                'os': agent.info.get('os'),
                'screen': agent.info.get('screen'),
                'since': int(agent.connected_at),
            }
            if agent
            else {'connected': False}
        ),
        'active_task_id': run.task_id if run and not run.finished else None,
        'agent_download_url': agent_download_url(),
    }


@router.post('/pair')
async def pair(user=Depends(get_verified_user)):
    try:
        code = hub.new_pairing(user.id)
    except ValueError as exc:
        raise HTTPException(429, str(exc)) from exc
    return {'code': code, 'expires_in': 600}


@router.post('/agent/disconnect')
async def disconnect_agent(user=Depends(get_verified_user)):
    agent = hub.connections.get(user.id)
    if agent:
        hub.detach(agent)
        try:
            await agent.ws.close(code=1000)
        except Exception:
            pass
    return {'ok': True}


# ------------------------------------------------------------------ paired computers


async def _issue_device(user_id: str, name: str):
    """Remember a newly paired computer. Returns (device_id, token); only a hash of the token is stored."""
    now = int(time.time())
    token = devices.new_token()
    device_id = str(uuid4())
    async with get_async_db() as db:
        existing = (
            await db.execute(
                select(ComputerUseDevice.id, ComputerUseDevice.created_at).where(ComputerUseDevice.owner_id == user_id)
            )
        ).all()
        drop = devices.devices_to_drop([(row[0], row[1]) for row in existing])
        if drop:
            await db.execute(delete(ComputerUseDevice).where(ComputerUseDevice.id.in_(drop)))
        db.add(
            ComputerUseDevice(
                id=device_id,
                owner_id=user_id,
                name=name,
                token_hash=devices.hash_token(token),
                created_at=now,
                last_seen=now,
            )
        )
        await db.commit()
    return device_id, token


async def _device_owner(token: str):
    """(user_id, device_id) for a device token that is still valid, else (None, None)."""
    async with get_async_db() as db:
        device = (
            await db.scalars(select(ComputerUseDevice).where(ComputerUseDevice.token_hash == devices.hash_token(token)))
        ).first()
        if device is None:
            return None, None
        device.last_seen = int(time.time())
        await db.commit()
        return device.owner_id, device.id


@router.get('/devices')
async def list_devices(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    rows = (
        await db.scalars(
            select(ComputerUseDevice)
            .where(ComputerUseDevice.owner_id == user.id)
            .order_by(ComputerUseDevice.created_at.desc())
        )
    ).all()
    online = hub.agent_for(user.id)
    online_id = online.info.get('device_id') if online else None
    return [
        {
            'id': d.id,
            'name': d.name,
            'created_at': d.created_at,
            'last_seen': d.last_seen,
            'connected': d.id == online_id,
        }
        for d in rows
    ]


@router.delete('/devices/{device_id}', status_code=204)
async def forget_device(device_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    """Forget a computer: its token stops working immediately and it is disconnected if it is online."""
    device = (
        await db.scalars(
            select(ComputerUseDevice).where(ComputerUseDevice.id == device_id, ComputerUseDevice.owner_id == user.id)
        )
    ).first()
    if device is None:
        raise HTTPException(404, 'Computer not found.')
    await db.delete(device)
    await db.commit()
    agent = hub.connections.get(user.id)
    if agent and agent.info.get('device_id') == device_id:
        hub.detach(agent)
        try:
            await agent.ws.close(code=4401)
        except Exception:
            pass


# ------------------------------------------------------------------ the desktop agent's websocket


@router.websocket('/agent/connect')
async def agent_connect(ws: WebSocket):
    # A browser always sends an Origin header. The desktop agent is not a browser and sends none, so this
    # refuses any web page that tries to drive the endpoint from the user's browser.
    if ws.headers.get('origin'):
        await ws.close(code=4403)
        return
    await ws.accept()
    connection = None
    try:
        hello = json.loads(await asyncio.wait_for(ws.receive_text(), 10))
        if hello.get('type') != 'hello' or hello.get('version') != 1:
            raise ValueError('Unsupported agent handshake')
        user_id, device_id, new_token = None, None, None
        if hello.get('code'):
            user_id = hub.claim(hello.get('code'))
            if user_id:
                device_id, new_token = await _issue_device(user_id, str(hello.get('name') or 'Desktop')[:100])
        elif devices.valid_token_shape(hello.get('device_token')):
            user_id, device_id = await _device_owner(hello['device_token'])
        if not user_id:
            await asyncio.sleep(1)  # slows guessing
            await ws.send_json(
                {'type': 'error', 'error': 'Invalid or expired pairing code, or this computer was removed in Zea'}
            )
            await ws.close(code=4401)
            return
        from open_webui.models.users import Users

        user = await Users.get_user_by_id(user_id)
        if not user:
            await ws.close(code=4401)
            return
        info = {
            'name': str(hello.get('name') or 'Desktop')[:100],
            'os': str(hello.get('os') or '')[:60],
            'screen': hello.get('screen') if isinstance(hello.get('screen'), dict) else None,
            'device_id': device_id,
        }
        connection = AgentConnection(ws, user_id, info)
        hub.attach(connection)
        # A new device token is sent once, only on the connection that was just paired.
        await ws.send_json({'type': 'ready', **({'device_token': new_token} if new_token else {})})
        while True:
            # The agent sends a heartbeat every 15 seconds; silence means it is gone.
            text = await asyncio.wait_for(ws.receive_text(), 60)
            if len(text) > MAX_REPLY_BYTES:
                raise ValueError('Message too large')
            message = json.loads(text)
            if message.get('type') == 'reply':
                connection.reply(message)
            elif message.get('type') == 'frame':
                hub.store_frame(user_id, message)
                connection.last_seen = time.time()
            elif message.get('type') == 'emergency_stop':
                hub.clear_live(user_id)  # Esc twice also ends Live view
                run = hub.runs.get(user_id)
                if run and not run.finished:
                    run.runner.stop()
            else:
                connection.last_seen = time.time()
    except Exception as exc:
        log.info('Computer Use agent connection ended: %s', type(exc).__name__)
    finally:
        if connection:
            hub.detach(connection)
        try:
            await ws.close()
        except Exception:
            pass


# ------------------------------------------------------------------ persistence of events


async def _record(task_id: str, owner_id: str, run: ActiveRun, event: dict):
    kind = event.get('type')
    now = int(time.time())
    if run.metrics is not None:
        run.metrics.event(event)
    if kind == 'observation':
        obs = event['observation']
        run.preview = {
            'image_b64': obs.get('image_b64'),
            'width': obs.get('width'),
            'height': obs.get('height'),
            'active_window': obs.get('active_window'),
        }
        return
    if kind == 'note' or kind == 'thought':
        run.notes.append(event['text'])
        del run.notes[:-50]
        return
    if kind == 'guide':
        run.guide.append({k: event[k] for k in ('seq', 'instruction', 'target', 'point', 'image_size')})
        return
    if kind == 'confirmation':
        run.confirmation = {k: event[k] for k in ('id', 'description', 'reason')}
        return
    async with get_async_db() as db:
        if kind == 'status':
            run.confirmation = run.confirmation if event['state'] == 'waiting_confirmation' else None
            task = await db.get(ComputerUseTask, task_id)
            if task:
                task.status = event['state']
                task.updated_at = now
                if event.get('summary'):
                    task.summary = event['summary'][:2000]
                if event['state'] in TERMINAL:
                    task.finished_at = now
                    if run.metrics is not None:
                        task.metrics = run.metrics.dumps()
                    run.finished = True
                await db.commit()
        elif kind == 'action':
            db.add(
                ComputerUseAction(
                    id=event['id'],
                    task_id=task_id,
                    owner_id=owner_id,
                    seq=event['seq'],
                    kind=event['action']['kind'],
                    description=event['description'][:500],
                    status=event['status'],
                    risk=event.get('risk'),
                    detail=json.dumps(
                        {k: v for k, v in event.items() if k in ('action', 'model_ms', 'act_ms')}, default=str
                    ),
                    error=(event.get('error') or None),
                    created_at=now,
                )
            )
            await db.commit()


# ------------------------------------------------------------------ tasks


def _model_call_for(request: Request, user, model_id: str, metrics: Metrics | None = None):
    from open_webui.utils.chat import generate_chat_completion

    async def call(messages):
        form = {
            'model': model_id,
            'messages': messages,
            'stream': False,
            'temperature': 0.1,
            'metadata': {'task': 'computer_use'},
        }
        started = time.monotonic()

        def fail(status_code, detail):
            kind = classify_failure(status_code, detail)
            if kind == 'unavailable':
                raise ModelUnavailable(f'{model_id}: {status_code} {detail[:160]}')
            if kind == 'image':
                raise ImageNotSupported('This model cannot read images.')
            raise RuntimeError(f'The model request failed ({status_code}): {detail[:200]}')

        try:
            response = await generate_chat_completion(request, form_data=form, user=user)
        except HTTPException as exc:
            fail(exc.status_code, str(exc.detail))
        if not isinstance(response, dict):
            # Zea's gateway returns provider errors as a response object, not an exception: read the real reason.
            status_code = getattr(response, 'status_code', None)
            detail = error_detail(getattr(response, 'body', b''))
            if isinstance(status_code, int) and status_code >= 400:
                fail(status_code, detail)
            raise RuntimeError(f'The model returned an unexpected response ({type(response).__name__})')
        if metrics is not None:
            metrics.model_call(int((time.monotonic() - started) * 1000), response.get('usage'))
        try:
            return response['choices'][0]['message']['content'] or ''
        except (KeyError, IndexError, TypeError) as exc:
            error = error_detail(response)
            if error:
                fail(response.get('status_code') or response.get('code'), error)
            raise RuntimeError('The model returned an empty response') from exc

    return call


# ------------------------------------------------------------------ settings, models, health, diagnostics


def _user_settings(user) -> dict:
    settings = user.settings.model_dump() if getattr(user, 'settings', None) else {}
    return merge_saved(settings.get('computer_use'))


async def _apply_retention(db, owner_id: str, days: int):
    """Delete this user's finished tasks older than their retention setting (0 keeps everything)."""
    if not days:
        return
    cutoff = int(time.time()) - days * 86400
    old = (
        await db.scalars(
            select(ComputerUseTask.id).where(
                ComputerUseTask.owner_id == owner_id,
                ComputerUseTask.finished_at.is_not(None),
                ComputerUseTask.finished_at < cutoff,
            )
        )
    ).all()
    if old:
        await db.execute(delete(ComputerUseAction).where(ComputerUseAction.task_id.in_(old)))
        await db.execute(delete(ComputerUseTask).where(ComputerUseTask.id.in_(old)))
        await db.commit()


def _vision_flag(model: dict):
    capabilities = ((model.get('info') or {}).get('meta') or {}).get('capabilities') or {}
    return bool(capabilities['vision']) if 'vision' in capabilities else None


@router.get('/settings')
async def get_settings(user=Depends(get_verified_user)):
    return _user_settings(user)


@router.put('/settings')
async def put_settings(form: dict, request: Request, user=Depends(get_verified_user)):
    from open_webui.models.users import Users

    known = set((getattr(request.app.state, 'MODELS', None) or {}).keys()) or None
    try:
        cleaned = clean_settings(form, known)
    except SettingsError as exc:
        raise HTTPException(400, str(exc)) from exc
    await Users.update_user_settings_by_id(user.id, {'computer_use': cleaned})
    return cleaned


@router.get('/models')
async def list_models(request: Request, user=Depends(get_verified_user)):
    """The models this user can use through Zea, with whether each is known to read images."""
    from open_webui.utils.models import get_filtered_models

    models = list((getattr(request.app.state, 'MODELS', None) or {}).values())
    # Only models this user has access to: the same filter Zea applies to its own model list.
    models = await get_filtered_models(models, user)
    return [
        {'id': m['id'], 'name': m.get('name') or m['id'], 'vision': _vision_flag(m)}
        for m in models
        if not ((m.get('info') or {}).get('meta') or {}).get('hidden')
    ]


@router.post('/health')
async def provider_health(form: HealthForm, request: Request, user=Depends(get_verified_user)):
    """Test one model through the user's own connection: does it answer, and does it accept an image?"""
    import base64
    import io

    from PIL import Image

    call = _model_call_for(request, user, form.model_id)
    result = {'model_id': form.model_id, 'text_ok': False, 'vision_ok': None, 'error': None}
    started = time.monotonic()
    try:
        await asyncio.wait_for(call([{'role': 'user', 'content': 'Reply with the single word OK.'}]), 60)
        result.update(text_ok=True, text_ms=int((time.monotonic() - started) * 1000))
    except Exception as exc:
        result['error'] = str(exc)[:300]
        return result
    out = io.BytesIO()
    Image.new('RGB', (64, 64), (220, 20, 20)).save(out, 'PNG')
    image = 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()
    started = time.monotonic()
    try:
        reply = await asyncio.wait_for(
            call(
                [
                    {
                        'role': 'user',
                        'content': [
                            {'type': 'text', 'text': 'What single colour fills this image? One word.'},
                            {'type': 'image_url', 'image_url': {'url': image}},
                        ],
                    }
                ]
            ),
            60,
        )
        result.update(vision_ok='red' in reply.lower(), vision_ms=int((time.monotonic() - started) * 1000))
    except Exception as exc:
        result.update(vision_ok=False, error=str(exc)[:300])
    return result


@router.get('/diagnostics')
async def diagnostics(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    rows = (
        await db.execute(
            select(ComputerUseTask.status, ComputerUseTask.mode, ComputerUseTask.metrics)
            .where(ComputerUseTask.owner_id == user.id)
            .order_by(ComputerUseTask.created_at.desc())
            .limit(200)
        )
    ).all()
    agent = hub.agent_for(user.id)
    try:
        import rapidocr  # noqa: F401

        ocr = 'available'
    except ImportError:
        ocr = 'not installed on the server'
    return {
        'summary': summarize([(r[0], r[1], r[2]) for r in rows]),
        'agent': {
            'connected': bool(agent),
            'seconds_since_heartbeat': int(time.time() - agent.last_seen) if agent else None,
            'name': agent.info.get('name') if agent else None,
        },
        'engines': {
            'ocr': ocr,
            'ui_automation': 'provided by the Windows desktop agent',
            'voice': 'speech recognition and speech output run in the browser (see the page), not on the server',
        },
        'note': 'Latencies are averages over your last 200 tasks. Cost is not estimated because Zea has no price data.',
    }


# ------------------------------------------------------------------ live view and live questions

LIVE_ASKS_PER_MINUTE = 30
_live_asks: dict[str, list[float]] = {}


class AskForm(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    model_id: str = Field(min_length=1, max_length=200)
    history: list[dict] = Field(default_factory=list, max_length=20)


@router.post('/live/start')
async def live_start(user=Depends(get_verified_user)):
    """Turn Live view on: the desktop app starts sending small frames of the screen. Only this user can see them."""
    settings = _user_settings(user)
    if not settings['enabled']:
        raise HTTPException(403, 'Computer Use is switched off in your settings.')
    agent = hub.agent_for(user.id)
    if not agent:
        raise HTTPException(409, 'Your desktop agent is not connected. Pair it first.')
    try:
        reply = await agent.call({'cmd': 'stream', 'on': True, 'fps': 2})
    except Exception as exc:
        raise HTTPException(
            502, 'Your computer did not answer. Check that the Zea Desktop Agent app is running.'
        ) from exc
    if not reply.get('ok'):
        if 'unknown command' in str(reply.get('error', '')).lower():
            # An older app that does not know Live view yet.
            raise HTTPException(
                409,
                'Your Zea Desktop Agent app is out of date and has no Live view. '
                'Quit it, download the new one from this page (Connect your computer), and open it.',
            )
        raise HTTPException(502, 'Your computer could not start Live view.')
    hub.set_live(user.id, settings['excluded_apps'])
    return {'ok': True}


@router.post('/live/stop')
async def live_stop(user=Depends(get_verified_user)):
    hub.clear_live(user.id)
    agent = hub.agent_for(user.id)
    if agent:
        try:
            await agent.call({'cmd': 'stream', 'on': False}, timeout=5)
        except Exception:
            pass
    return {'ok': True}


@router.get('/live/frame')
async def live_frame(after: int = 0, user=Depends(get_verified_user)):
    """The latest frame, or just {unchanged: true} when nothing newer exists (saves bandwidth)."""
    state = hub.live.get(user.id)
    if state is None:
        return {'live': False}
    frame = hub.latest_frame(user.id)
    if frame is None:
        return {'live': True, 'waiting': True, 'blocked': state.get('blocked')}
    if frame['seq'] == after:
        return {'live': True, 'unchanged': True, 'age': round(frame['age'], 1), 'blocked': None}
    return {
        'live': True,
        'seq': frame['seq'],
        'image_b64': frame['image_b64'],
        'width': frame['width'],
        'height': frame['height'],
        'active_window': frame['active_window'],
        'age': round(frame['age'], 1),
        'blocked': None,
    }


@router.post('/live/ask')
async def live_ask(form: AskForm, request: Request, user=Depends(get_verified_user)):
    """A spoken question about the screen right now. Never starts a task: a proposed task is returned for the page
    to confirm with the user."""
    now = time.time()
    recent = [t for t in _live_asks.get(user.id, []) if now - t < 60]
    if len(recent) >= LIVE_ASKS_PER_MINUTE:
        raise HTTPException(429, 'Too many questions. Slow down a little.')
    _live_asks[user.id] = recent + [now]
    if user.id not in hub.live:
        raise HTTPException(409, 'Live view is off. Turn it on first.')
    frame = hub.latest_frame(user.id)
    if frame is None:
        blocked = hub.live[user.id].get('blocked')
        raise HTTPException(
            409,
            f'Zea is not looking at "{blocked[:60]}" because it is on your never-capture list.'
            if blocked
            else 'No picture of your screen has arrived yet. Wait a moment and ask again.',
        )
    if frame['age'] > live.MAX_FRAME_AGE:
        raise HTTPException(409, 'The picture of your screen is out of date. Check that the desktop app is running.')

    settings = _user_settings(user)
    known = set((getattr(request.app.state, 'MODELS', None) or {}).keys()) or None
    try:
        chain = build_chain(form.model_id, settings['fallback_models'], settings['free_models_only'], known)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    caller = FallbackCaller([(m, _model_call_for(request, user, m)) for m in chain])
    try:
        text = await asyncio.wait_for(caller(live.build_messages(form.question, form.history, frame)), 60)
    except ImageNotSupported as exc:
        raise HTTPException(
            400,
            'This model cannot read images, so it cannot answer questions about your screen. Choose a vision model.',
        ) from exc
    except Exception as exc:
        raise HTTPException(502, str(exc)[:200] or 'The model did not answer.') from exc

    reply = live.parse_live_reply(text, frame['width'], frame['height'])
    agent = hub.agent_for(user.id)
    if reply['point'] and agent:
        point = reply['point']
        await RemoteAgent(agent).overlay(
            [
                {
                    **{k: point[k] for k in ('x', 'y', 'shape', 'x2', 'y2') if k in point},
                    'text': point['label'] or reply['say'][:60],
                }
            ],
            (frame['width'], frame['height']),
            8.0,
        )
    return reply


@router.post('/tasks', status_code=201)
async def create_task(form: TaskForm, request: Request, user=Depends(get_verified_user)):
    agent = hub.agent_for(user.id)
    if not agent:
        raise HTTPException(409, 'Your desktop agent is not connected. Pair it first.')
    current = hub.runs.get(user.id)
    if current and not current.finished:
        raise HTTPException(409, 'A task is already running. Stop it first.')

    target_app = (form.target_app or '').strip() or None
    if form.mode == 'background' and not target_app:
        raise HTTPException(400, 'Background mode needs the application to work in: give part of its window title.')
    settings = _user_settings(user)
    if not settings['enabled']:
        raise HTTPException(403, 'Computer Use is switched off in your settings.')
    decision_id = form.decision_model_id or settings['decision_model'] or None
    confirm_every = form.confirm_every or settings['confirm_every']
    # The models this task may use, in order. A paid model is refused here when "free models only" is on.
    known = set((getattr(request.app.state, 'MODELS', None) or {}).keys()) or None
    try:
        chain = build_chain(form.model_id, settings['fallback_models'], settings['free_models_only'], known)
        decision_chain = (
            build_chain(decision_id, settings['fallback_models'], settings['free_models_only'], known)
            if decision_id
            else None
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    task_id = str(uuid4())
    now = int(time.time())
    async with get_async_db() as db:
        await _apply_retention(db, user.id, settings['retention_days'])
        db.add(
            ComputerUseTask(
                id=task_id,
                owner_id=user.id,
                goal=form.goal,
                mode=form.mode,
                model_id=form.model_id,
                status='queued',
                summary='',
                confirm_every=int(confirm_every),
                created_at=now,
                updated_at=now,
            )
        )
        await db.commit()

    holder: dict = {}
    metrics = Metrics()

    async def emit(event):
        await _record(task_id, user.id, holder['run'], event)

    async def ocr(image_b64):
        from open_webui.utils.computer_use.vision import ocr_regions

        return await run_in_threadpool(ocr_regions, image_b64)

    async def switched(old, new, why):
        await emit({'type': 'note', 'text': f'{old} is not available ({why[:120]}). Continuing with {new}.'})

    def caller_for(models):
        return FallbackCaller([(m, _model_call_for(request, user, m, metrics)) for m in models], switched)

    runner = TaskRunner(
        form.goal,
        form.mode,
        RemoteAgent(agent, form.mode, target_app),
        caller_for(chain),
        emit,
        confirm_every=confirm_every,
        verify_call=caller_for(decision_chain) if decision_chain else None,
        ocr=ocr if settings['use_ocr'] else None,
        excluded_apps=settings['excluded_apps'],
        confirm_window=bool(target_app),
        risk_check=bool(settings.get('risk_check')),
    )
    run = holder['run'] = ActiveRun(task_id, runner)
    run.metrics = metrics
    hub.runs[user.id] = run

    async def go():
        try:
            await runner.run()
        finally:
            run.finished = True

    run.job = asyncio.create_task(go())
    return {'id': task_id, 'status': 'queued'}


def _task_view(task: ComputerUseTask) -> dict:
    return {
        'id': task.id,
        'goal': task.goal,
        'mode': task.mode,
        'model_id': task.model_id,
        'status': task.status,
        'summary': task.summary,
        'created_at': task.created_at,
        'finished_at': task.finished_at,
    }


@router.get('/tasks')
async def list_tasks(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    rows = (
        await db.scalars(
            select(ComputerUseTask)
            .where(ComputerUseTask.owner_id == user.id)
            .order_by(ComputerUseTask.created_at.desc())
            .limit(50)
        )
    ).all()
    return [_task_view(row) for row in rows]


async def _own_task(db, user, task_id):
    task = (
        await db.scalars(
            select(ComputerUseTask).where(ComputerUseTask.id == task_id, ComputerUseTask.owner_id == user.id)
        )
    ).first()
    if task is None:
        raise HTTPException(404, 'Task not found.')
    return task


@router.get('/tasks/{task_id}')
async def get_task(task_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    task = await _own_task(db, user, task_id)
    actions = (
        await db.scalars(
            select(ComputerUseAction).where(ComputerUseAction.task_id == task_id).order_by(ComputerUseAction.seq)
        )
    ).all()
    view = _task_view(task)
    view['actions'] = [
        {
            'id': a.id,
            'seq': a.seq,
            'kind': a.kind,
            'description': a.description,
            'status': a.status,
            'risk': a.risk,
            'error': a.error,
        }
        for a in actions
    ]
    run = hub.runs.get(user.id)
    if run and run.task_id == task_id:
        view['live'] = {
            'preview': run.preview,
            'confirmation': run.confirmation,
            'guide': run.guide,
            'notes': run.notes[-12:],
            'paused': not run.runner._resume.is_set(),
        }
    return view


def _live_run(user, task_id) -> ActiveRun:
    run = hub.runs.get(user.id)
    if not run or run.task_id != task_id or run.finished:
        raise HTTPException(409, 'This task is not running.')
    return run


@router.post('/tasks/{task_id}/pause')
async def pause_task(task_id: str, user=Depends(get_verified_user)):
    _live_run(user, task_id).runner.pause()
    return {'ok': True}


@router.post('/tasks/{task_id}/resume')
async def resume_task(task_id: str, user=Depends(get_verified_user)):
    _live_run(user, task_id).runner.resume()
    return {'ok': True}


@router.post('/tasks/{task_id}/stop')
async def stop_task(task_id: str, user=Depends(get_verified_user)):
    _live_run(user, task_id).runner.stop()
    return {'ok': True}


@router.post('/stop-all')
async def stop_all(user=Depends(get_verified_user)):
    """The user's emergency stop: ends whatever is running for them."""
    run = hub.runs.get(user.id)
    if run and not run.finished:
        run.runner.stop()
    return {'ok': True}


@router.post('/tasks/{task_id}/confirm')
async def confirm_action(task_id: str, form: ConfirmForm, user=Depends(get_verified_user)):
    run = _live_run(user, task_id)
    if not run.runner.confirm(form.action_id, form.approve):
        raise HTTPException(409, 'There is nothing to confirm.')
    return {'ok': True}


@router.delete('/tasks/{task_id}', status_code=204)
async def delete_task(task_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    task = await _own_task(db, user, task_id)
    run = hub.runs.get(user.id)
    if run and run.task_id == task_id and not run.finished:
        raise HTTPException(409, 'Stop the task before deleting it.')
    await db.execute(delete(ComputerUseAction).where(ComputerUseAction.task_id == task_id))
    await db.delete(task)
    await db.commit()


@router.delete('/tasks', status_code=204)
async def clear_history(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    run = hub.runs.get(user.id)
    if run and not run.finished:
        raise HTTPException(409, 'Stop the running task first.')
    await db.execute(delete(ComputerUseAction).where(ComputerUseAction.owner_id == user.id))
    await db.execute(delete(ComputerUseTask).where(ComputerUseTask.owner_id == user.id))
    await db.commit()


# ------------------------------------------------------------------ MCP server for external agents

MCP_CALLS_PER_MINUTE = 120
_mcp_calls: dict[str, list[float]] = {}


def _mcp_rate_ok(user_id: str) -> bool:
    now = time.time()
    recent = [t for t in _mcp_calls.get(user_id, []) if now - t < 60]
    if len(recent) >= MCP_CALLS_PER_MINUTE:
        _mcp_calls[user_id] = recent
        return False
    recent.append(now)
    _mcp_calls[user_id] = recent
    return True


class McpBackend:
    """What the MCP tools do. Every direct action passes the same checks as the Zea page."""

    def __init__(self, request: Request, user):
        self.request, self.user = request, user
        self.settings = _user_settings(user)

    def _agent(self) -> RemoteAgent:
        if not self.settings['enabled']:
            raise ToolError("Computer Use is switched off in the user's Zea settings.")
        connection = hub.agent_for(self.user.id)
        if not connection:
            raise ToolError("The user's desktop agent is not connected. They must pair it in Zea first.")
        return RemoteAgent(connection)

    def _idle(self):
        run = hub.runs.get(self.user.id)
        if run and not run.finished:
            raise ToolError('A Zea task is running on this computer. Wait for it or cancel it first.')

    async def _look(self) -> dict:
        obs = await self._agent().observe()
        title = str(obs.get('active_window') or '')
        if any(term.lower() in title.lower() for term in self.settings['excluded_apps']):
            raise ToolError("The active window is on the user's excluded list, so it is not available.")
        return obs

    async def screen(self):
        obs = await self._look()
        return {
            'text': _describe_screen(obs),
            'image_b64': obs.get('image_b64'),
        }

    async def active_window(self):
        obs = await self._look()
        return {'active_window': obs.get('active_window'), 'windows': obs.get('windows', [])}

    async def elements(self):
        obs = await self._look()
        return {
            'active_window': obs.get('active_window'),
            'elements': [e for e in obs.get('elements', []) if not e.get('password')],
        }

    async def act(self, tool: str, raw: dict):
        self._idle()
        obs = await self._look()
        try:
            action = validate_action(resolve_element(raw, obs), obs['width'], obs['height'])
        except ActionError as exc:
            raise ToolError(str(exc)) from exc
        if action['kind'] == 'type' and obs.get('focused_password'):
            raise ToolError('A password field has focus. The user must type it themselves.')
        risk = assess_risk(action, obs.get('active_window', ''))
        if risk:
            raise ToolError(f'Refused: {risk}. Ask the user to do this in Zea, where they can approve it.')
        started = time.monotonic()
        result = await self._agent().execute(action, (obs['width'], obs['height']))
        await _log_external(self.user.id, tool, action, result, int((time.monotonic() - started) * 1000))
        if result.get('takeover'):
            raise ToolError('Stopped: the user moved the mouse or keyboard.')
        if not result.get('ok'):
            raise ToolError(f'The action failed: {result.get("error")}')
        return {'ok': True, 'did': redact_action(action)}

    async def execute_task(self, goal, mode, model_id, target_app=None):
        model = model_id or self.settings['planner_model']
        if not model:
            raise ToolError('model_id is required (or set a planner model in Zea settings).')
        try:
            form = TaskForm(goal=goal or '', mode=mode, model_id=model, target_app=target_app)
        except Exception as exc:
            raise ToolError('Invalid task: a goal of 3 to 2000 characters and a valid mode are required.') from exc
        try:
            return await create_task(form, self.request, self.user)
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

    async def task_status(self, task_id):
        async with get_async_db() as db:
            task = (
                await db.scalars(
                    select(ComputerUseTask).where(
                        ComputerUseTask.id == str(task_id), ComputerUseTask.owner_id == self.user.id
                    )
                )
            ).first()
            if task is None:
                raise ToolError('Task not found.')
            actions = (
                await db.scalars(
                    select(ComputerUseAction)
                    .where(ComputerUseAction.task_id == task.id)
                    .order_by(ComputerUseAction.seq)
                )
            ).all()
        view = _task_view(task)
        view['steps'] = [{'description': a.description, 'status': a.status, 'error': a.error} for a in actions]
        run = hub.runs.get(self.user.id)
        if run and run.task_id == task.id and run.confirmation:
            view['waiting_for_user_approval'] = run.confirmation['description']
        return view

    async def cancel_task(self, task_id):
        run = hub.runs.get(self.user.id)
        if not run or run.task_id != str(task_id) or run.finished:
            raise ToolError('That task is not running.')
        run.runner.stop()
        return {'ok': True}


def _describe_screen(obs: dict) -> str:
    lines = [
        f'Screenshot {obs.get("width")}x{obs.get("height")} pixels. Active window: {obs.get("active_window") or "unknown"}.'
    ]
    elements = [e for e in obs.get('elements', [])][:70]
    if elements:
        lines.append('Numbered elements (use the id with computer_click):')
        lines.extend(element_line(e) for e in elements)
    if obs.get('focused_password'):
        lines.append('A password field has focus: do not type.')
    return '\n'.join(lines)


async def _log_external(user_id: str, tool: str, action: dict, result: dict, act_ms: int):
    """Direct actions from external agents are recorded in the user's history like any other task."""
    now = int(time.time())
    task_id = str(uuid4())
    async with get_async_db() as db:
        db.add(
            ComputerUseTask(
                id=task_id,
                owner_id=user_id,
                goal=f'External agent (MCP): {tool}',
                mode='drive',
                model_id='mcp',
                status='completed' if result.get('ok') else 'failed',
                summary=str(result.get('error') or '')[:500],
                confirm_every=0,
                created_at=now,
                updated_at=now,
                finished_at=now,
                metrics=json.dumps({'actions': 1, 'act_ms': act_ms, 'failed_actions': 0 if result.get('ok') else 1}),
            )
        )
        db.add(
            ComputerUseAction(
                id=str(uuid4()),
                task_id=task_id,
                owner_id=user_id,
                seq=1,
                kind=action['kind'],
                description=f'{tool}: {action["kind"]}',
                status='done' if result.get('ok') else 'failed',
                risk=None,
                detail=json.dumps({'action': redact_action(action), 'act_ms': act_ms}, default=str),
                error=result.get('error'),
                created_at=now,
            )
        )
        await db.commit()


@router.post('/mcp')
async def mcp_endpoint(request: Request, user=Depends(get_verified_user)):
    """MCP over streamable HTTP. Authenticate with the same bearer token or API key as the Zea API."""
    from fastapi.responses import JSONResponse, Response

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(mcp.handle_error(), status_code=400)
    if not _mcp_rate_ok(user.id):
        raise HTTPException(429, 'Too many requests. Slow down.')
    backend = McpBackend(request, user)
    if isinstance(body, list):
        if len(body) > 20:
            raise HTTPException(400, 'Too many batched messages.')
        replies = [r for r in [await mcp.handle(m, backend) for m in body] if r is not None]
        return JSONResponse(replies) if replies else Response(status_code=202)
    reply = await mcp.handle(body, backend)
    return JSONResponse(reply) if reply is not None else Response(status_code=202)
