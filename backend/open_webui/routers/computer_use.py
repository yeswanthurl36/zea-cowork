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
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import Annotated

from open_webui.internal.db import get_async_db, get_async_session
from open_webui.models.computer_use import ComputerUseAction, ComputerUseTask
from open_webui.utils.auth import get_verified_user
from open_webui.utils.computer_use.engine import MODES, TaskRunner
from open_webui.utils.computer_use.hub import (
    MAX_REPLY_BYTES,
    ActiveRun,
    AgentConnection,
    RemoteAgent,
    hub,
)

log = logging.getLogger(__name__)
router = APIRouter()

TERMINAL = ('completed', 'failed', 'stopped', 'needs_input')
Goal = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]


class TaskForm(BaseModel):
    goal: Goal
    mode: Literal['dry_run', 'guide', 'drive'] = 'dry_run'
    model_id: str = Field(min_length=1, max_length=200)
    confirm_every: bool = False


class ConfirmForm(BaseModel):
    action_id: str = Field(min_length=1, max_length=64)
    approve: bool


# ------------------------------------------------------------------ status and pairing


@router.get('/status')
async def status(user=Depends(get_verified_user)):
    agent = hub.agent_for(user.id)
    run = hub.runs.get(user.id)
    return {
        'modes': list(MODES),
        'unsupported_modes': {'background': 'Background control is only possible per application; not available yet.'},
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
        user_id = hub.claim(hello.get('code'))
        if not user_id:
            await asyncio.sleep(1)  # slows guessing
            await ws.send_json({'type': 'error', 'error': 'Invalid or expired pairing code'})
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
        }
        connection = AgentConnection(ws, user_id, info)
        hub.attach(connection)
        await ws.send_json({'type': 'ready'})
        while True:
            # The agent sends a heartbeat every 15 seconds; silence means it is gone.
            text = await asyncio.wait_for(ws.receive_text(), 60)
            if len(text) > MAX_REPLY_BYTES:
                raise ValueError('Message too large')
            message = json.loads(text)
            if message.get('type') == 'reply':
                connection.reply(message)
            elif message.get('type') == 'emergency_stop':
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


def _model_call_for(request: Request, user, model_id: str):
    from open_webui.utils.chat import generate_chat_completion

    async def call(messages):
        form = {
            'model': model_id,
            'messages': messages,
            'stream': False,
            'temperature': 0.1,
            'metadata': {'task': 'computer_use'},
        }
        try:
            response = await generate_chat_completion(request, form_data=form, user=user)
        except HTTPException as exc:
            detail = str(exc.detail)
            if 'image' in detail.lower():
                raise RuntimeError(
                    'This model cannot read images. Choose a vision-capable model, for example a Gemini model.'
                ) from exc
            raise RuntimeError(f'The model request failed: {detail[:200]}') from exc
        if not isinstance(response, dict):
            raise RuntimeError('The model returned an unexpected response')
        try:
            return response['choices'][0]['message']['content'] or ''
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError('The model returned an empty response') from exc

    return call


@router.post('/tasks', status_code=201)
async def create_task(form: TaskForm, request: Request, user=Depends(get_verified_user)):
    agent = hub.agent_for(user.id)
    if not agent:
        raise HTTPException(409, 'Your desktop agent is not connected. Pair it first.')
    current = hub.runs.get(user.id)
    if current and not current.finished:
        raise HTTPException(409, 'A task is already running. Stop it first.')

    task_id = str(uuid4())
    now = int(time.time())
    async with get_async_db() as db:
        db.add(
            ComputerUseTask(
                id=task_id,
                owner_id=user.id,
                goal=form.goal,
                mode=form.mode,
                model_id=form.model_id,
                status='queued',
                summary='',
                confirm_every=int(form.confirm_every),
                created_at=now,
                updated_at=now,
            )
        )
        await db.commit()

    holder: dict = {}

    async def emit(event):
        await _record(task_id, user.id, holder['run'], event)

    runner = TaskRunner(
        form.goal,
        form.mode,
        RemoteAgent(agent),
        _model_call_for(request, user, form.model_id),
        emit,
        confirm_every=form.confirm_every,
    )
    run = holder['run'] = ActiveRun(task_id, runner)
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
