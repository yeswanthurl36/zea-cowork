"""Running a Computer Use task from inside a normal chat: ask first, follow progress, relay approvals, never leave it
running unattended.

Everything that touches the app (database, the running task, the chat window) is passed in as a function, so the
rules here can be tested without any of it.
"""

from __future__ import annotations

import asyncio
import time

TERMINAL = ('completed', 'failed', 'stopped', 'needs_input')
ACTING_MODES = ('drive', 'background')
DEFAULT_TIMEOUT = 300.0


def approval_message(goal: str, mode: str, target_app: str | None) -> str:
    if mode == 'background':
        how = f'Mode: Background, only inside "{target_app}". Your mouse and keyboard are not used.'
    else:
        how = 'Mode: Drive. Zea will use your mouse and keyboard. Press Esc twice to stop it.'
    return f'Task: {goal[:400]}\n\n{how}\n\nSensitive steps (sending, deleting, paying) ask again.'


async def run_task_in_chat(
    *,
    goal: str,
    mode: str,
    target_app: str | None,
    ask,
    start,
    read,
    confirm,
    stop,
    say,
    timeout: float = DEFAULT_TIMEOUT,
    poll: float = 1.0,
    clock=time.monotonic,
    sleep=asyncio.sleep,
) -> dict:
    """ask(title, message) -> bool, or None when the chat cannot ask; start() -> task id; read(task_id) -> state dict
    {'status','summary','latest','pending'}; confirm(action_id, approve); stop(); say(text, done)."""
    if mode in ACTING_MODES:
        if ask is None:
            return {
                'error': 'Acting on the computer needs the chat window to ask for approval, which is not available here.'
            }
        # Asked every single time. This is the protection against instructions hidden in pages and documents.
        if not await ask('Allow Zea to use your computer?', approval_message(goal, mode, target_app)):
            return {'status': 'declined', 'note': 'The user did not approve, so nothing was done.'}

    task_id = await start()
    await say('Starting on your computer...', False)
    deadline = clock() + timeout
    asked: set[str] = set()
    last_text = ''
    state: dict = {}
    finished = False
    try:
        while clock() < deadline:
            await sleep(poll)
            state = await read(task_id) or {}
            if not state:
                break
            pending = state.get('pending')
            if pending and pending['id'] not in asked:
                asked.add(pending['id'])
                if ask is None:
                    confirm(pending['id'], False)  # nobody to ask: the safe answer is no
                else:
                    approved = await ask(
                        'Zea needs your approval', f'{pending["description"]}\n\n{pending.get("reason", "")}'.strip()
                    )
                    confirm(pending['id'], bool(approved))
            text = state.get('latest') or state.get('summary') or 'Working...'
            if text != last_text:
                last_text = text
                await say(text[:120], False)
            if state.get('status') in TERMINAL:
                finished = True
                break
    except BaseException:
        # The chat was stopped or something failed: never leave the computer being driven with nobody watching.
        stop()
        raise

    await say('Done' if finished else 'Still running', True)
    result = {
        'status': state.get('status', 'unknown'),
        'summary': str(state.get('summary', ''))[:600],
        'task_id': task_id,
    }
    if not finished:
        result['note'] = 'It is still running. The user can follow it, pause it or stop it on the Computer Use page.'
    return result
