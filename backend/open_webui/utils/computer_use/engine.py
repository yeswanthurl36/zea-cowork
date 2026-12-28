"""Computer Use engine: observe -> plan -> safety gate -> execute -> verify.

The engine knows nothing about databases, websockets or models. It is given:
  agent       an object with `await observe()` and `await execute(action, space)`
  model_call  `await model_call(messages) -> str` (the reply text, from the user's own configured model)
  emit        `await emit(event: dict)` for persistence and the live UI

Modes
  dry_run  plans only; nothing is executed
  guide    explains the next steps and where to click; never executes
  drive    executes with verification, pausing for confirmation on sensitive steps
  background is not supported by this engine (see the platform matrix): it is rejected, not faked
"""

from __future__ import annotations

import asyncio
import time
from uuid import uuid4

from open_webui.utils.computer_use.actions import (
    ActionError,
    assess_risk,
    is_desktop_action,
    parse_model_reply,
    redact_action,
    validate_action,
)

MODES = ('dry_run', 'guide', 'drive')
MAX_STEPS = 25
MAX_INVALID_IN_A_ROW = 3
MAX_VERIFY_FAILURES = 2
MAX_DECLINES = 2
STUCK_REPEATS = 3
MODEL_TIMEOUT = 90
CONFIRM_TIMEOUT = 300
CHANGE_THRESHOLD = 0.004

ACTION_HELP = """Allowed actions (one per reply), coordinates are pixels in the screenshot you are shown:
  {"kind":"click","x":int,"y":int,"button":"left|right|middle","double":bool,"target":"what you are clicking"}
  {"kind":"move","x":int,"y":int}
  {"kind":"type","text":"text to type into the focused field"}
  {"kind":"key","keys":["ctrl+l"]}            (one to four key combinations, in order)
  {"kind":"scroll","dy":int,"dx":int}          (positive dy scrolls down; at most 50)
  {"kind":"drag","x1":int,"y1":int,"x2":int,"y2":int}
  {"kind":"open_app","name":"chrome"}
  {"kind":"focus_window","title":"part of a window title"}
  {"kind":"wait","seconds":number}             (at most 10)
  {"kind":"ask_user","question":"..."}         (when information is missing)
  {"kind":"finish","success":bool,"summary":"..."}  (only when the screen proves the goal is achieved)
Add "reason" (short) to every action. Add "risk":"high" to anything that sends, submits, pays, deletes, installs,
publishes or changes security settings. Never type passwords: ask the user to type them."""

DRIVE_SYSTEM = (
    'You operate a Windows computer for the user, one step at a time, by looking at a screenshot. '
    'Reply with ONE JSON object only: {"thought":"short","action":{...}}.\n' + ACTION_HELP + '\n'
    'Prefer keyboard shortcuts over hunting for small targets. If a step had no effect, try something different.'
)
DRY_RUN_SYSTEM = (
    'You are planning actions on a Windows computer WITHOUT performing them. Look at the screenshot and reply with '
    'ONE JSON object only: {"summary":"what you would do","plan":[{action}, ...]} with at most 12 actions. '
    'You cannot see the result of earlier steps, so only plan what is reasonable from this screen.\n' + ACTION_HELP
)
GUIDE_SYSTEM = (
    'You are teaching the user how to do a task on their own computer. You never act yourself. Look at the '
    'screenshot and reply with ONE JSON object only: {"summary":"...","steps":[{"instruction":"plain words",'
    '"x":int|null,"y":int|null,"target":"element name"}, ...]} with at most 8 steps. x and y are pixels in the '
    'screenshot and point at what to click or null when no single place applies.'
)
VERIFY_SYSTEM = (
    'You verify whether a goal has been achieved on a computer, from a screenshot only. Be strict: if the screen '
    'does not show clear evidence, answer false. Reply with ONE JSON object only: '
    '{"achieved":bool,"evidence":"what on the screen proves it or why not"}.'
)


class TaskStopped(Exception):
    pass


def _describe(action: dict) -> str:
    kind = action['kind']
    if kind in ('click', 'move'):
        return f'{kind} at ({action["x"]},{action["y"]})' + (f' [{action["target"]}]' if action.get('target') else '')
    if kind == 'type':
        return f'type {len(action["text"])} characters'
    if kind == 'key':
        return 'press ' + ', '.join(action['keys'])
    if kind == 'scroll':
        return f'scroll dy={action["dy"]} dx={action["dx"]}'
    if kind == 'drag':
        return f'drag ({action["x1"]},{action["y1"]}) to ({action["x2"]},{action["y2"]})'
    if kind == 'open_app':
        return f'open {action["name"]}'
    if kind == 'focus_window':
        return f'focus window "{action["title"]}"'
    if kind == 'wait':
        return f'wait {action["seconds"]}s'
    return kind


class TaskRunner:
    def __init__(self, goal, mode, agent, model_call, emit, *, confirm_every=False, max_steps=MAX_STEPS):
        if mode not in MODES:
            raise ValueError(f'Mode "{mode}" is not supported. Choose one of: {", ".join(MODES)}.')
        self.goal, self.mode, self.agent = goal, mode, agent
        self.model_call, self.emit = model_call, emit
        self.confirm_every, self.max_steps = confirm_every, max_steps
        self.state = 'queued'
        self.summary = ''
        self._stop = False
        self._resume = asyncio.Event()
        self._resume.set()
        self._confirmations: dict[str, asyncio.Future] = {}

    # ------------------------------------------------------------------ control

    async def _set(self, state, **extra):
        self.state = state
        await self.emit({'type': 'status', 'state': state, **extra})

    def stop(self):
        self._stop = True
        self._resume.set()
        for future in self._confirmations.values():
            if not future.done():
                future.set_result(False)

    def pause(self):
        if self.state == 'running':
            self._resume.clear()

    def resume(self):
        self._resume.set()

    def confirm(self, action_id: str, approve: bool) -> bool:
        future = self._confirmations.get(action_id)
        if future is None or future.done():
            return False
        future.set_result(bool(approve))
        return True

    async def _checkpoint(self):
        if self._stop:
            raise TaskStopped()
        if not self._resume.is_set():
            await self._set('paused')
            await self._resume.wait()
            if self._stop:
                raise TaskStopped()
            await self._set('running')

    # ------------------------------------------------------------------ model

    async def _ask(self, system, text, obs):
        content = [{'type': 'text', 'text': text}]
        if obs.get('image_b64'):
            content.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + obs['image_b64']}})
        started = time.monotonic()
        reply = await asyncio.wait_for(
            self.model_call([{'role': 'system', 'content': system}, {'role': 'user', 'content': content}]),
            MODEL_TIMEOUT,
        )
        return parse_model_reply(reply), int((time.monotonic() - started) * 1000)

    def _screen_text(self, obs, history):
        lines = [
            f'Goal: {self.goal}',
            f'Screenshot size: {obs["width"]}x{obs["height"]} pixels.',
            f'Active window: {obs.get("active_window") or "unknown"}.',
        ]
        if obs.get('windows'):
            lines.append('Open windows: ' + '; '.join(str(w) for w in obs['windows'][:12]))
        if history:
            lines.append('What you did so far (latest last):\n' + '\n'.join(history[-8:]))
        return '\n'.join(lines)

    async def _observe(self):
        started = time.monotonic()
        obs = await self.agent.observe()
        obs['observe_ms'] = int((time.monotonic() - started) * 1000)
        await self.emit({'type': 'observation', 'observation': obs})
        return obs

    # ------------------------------------------------------------------ modes

    async def run(self) -> dict:
        try:
            await self._set('running')
            obs = await self._observe()
            if self.mode == 'dry_run':
                await self._dry_run(obs)
            elif self.mode == 'guide':
                await self._guide(obs)
            else:
                await self._drive(obs)
        except TaskStopped:
            self.summary = self.summary or 'Stopped by the user.'
            await self._set('stopped', summary=self.summary)
        except asyncio.TimeoutError:
            self.summary = 'The model took too long to answer.'
            await self._set('failed', summary=self.summary)
        except ActionError as exc:
            self.summary = f'The model gave an unusable answer: {exc}'
            await self._set('failed', summary=self.summary)
        except Exception as exc:  # the loop must always end in a terminal state
            self.summary = f'{type(exc).__name__}: {str(exc)[:300]}'
            await self._set('failed', summary=self.summary)
        return {'status': self.state, 'summary': self.summary}

    async def _dry_run(self, obs):
        data, ms = await self._ask(DRY_RUN_SYSTEM, self._screen_text(obs, []), obs)
        plan = data.get('plan')
        if not isinstance(plan, list):
            raise ActionError('the plan must be a list')
        planned = 0
        for raw in plan[:12]:
            await self._checkpoint()
            try:
                action = validate_action(raw, obs['width'], obs['height'])
            except ActionError as exc:
                await self.emit({'type': 'note', 'text': f'Skipped an invalid planned step: {exc}'})
                continue
            risk = assess_risk(action, obs.get('active_window', ''))
            planned += 1
            await self.emit(
                {
                    'type': 'action',
                    'id': str(uuid4()),
                    'seq': planned,
                    'action': redact_action(action),
                    'description': _describe(action) if is_desktop_action(action) else action['kind'],
                    'status': 'planned',
                    'risk': risk,
                    'model_ms': ms,
                }
            )
        self.summary = (str(data.get('summary', ''))[:500] or 'Plan ready.') + ' Nothing was executed (dry run).'
        await self._set('completed', summary=self.summary)

    async def _guide(self, obs):
        data, ms = await self._ask(GUIDE_SYSTEM, self._screen_text(obs, []), obs)
        steps = data.get('steps')
        if not isinstance(steps, list):
            raise ActionError('the guide must contain a list of steps')
        count = 0
        for step in steps[:8]:
            if not isinstance(step, dict) or not isinstance(step.get('instruction'), str):
                continue
            point = None
            x, y = step.get('x'), step.get('y')
            if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (x, y)):
                if 0 <= x < obs['width'] and 0 <= y < obs['height']:
                    point = {'x': int(x), 'y': int(y)}
            count += 1
            await self.emit(
                {
                    'type': 'guide',
                    'seq': count,
                    'instruction': step['instruction'][:300],
                    'target': str(step.get('target') or '')[:120],
                    'point': point,
                    'image_size': {'width': obs['width'], 'height': obs['height']},
                }
            )
        self.summary = (
            str(data.get('summary', ''))[:500] or 'Follow the steps above.'
        ) + ' (Guide mode: nothing was done for you.)'
        await self._set('completed', summary=self.summary)

    async def _confirm(self, action_id, action, reason) -> bool:
        future = asyncio.get_running_loop().create_future()
        self._confirmations[action_id] = future
        await self._set('waiting_confirmation', action_id=action_id, reason=reason)
        await self.emit(
            {
                'type': 'confirmation',
                'id': action_id,
                'action': redact_action(action),
                'description': _describe(action),
                'reason': reason,
            }
        )
        try:
            approved = await asyncio.wait_for(future, CONFIRM_TIMEOUT)
        except asyncio.TimeoutError:
            approved = False
        finally:
            self._confirmations.pop(action_id, None)
        if self._stop:
            raise TaskStopped()
        await self._set('running')
        return approved

    async def _verify(self, obs, claimed):
        data, _ = await self._ask(
            VERIFY_SYSTEM,
            f'Goal: {self.goal}\nThe assistant claims it is done: {claimed or "(no summary)"}\n'
            f'Active window: {obs.get("active_window") or "unknown"}.',
            obs,
        )
        return bool(data.get('achieved') is True), str(data.get('evidence', ''))[:300]

    async def _drive(self, obs):
        history: list[str] = []
        invalid = declined = verify_failures = 0
        last_signature, repeats = None, 0
        seq = 0
        for _ in range(self.max_steps):
            await self._checkpoint()
            try:
                data, model_ms = await self._ask(DRIVE_SYSTEM, self._screen_text(obs, history), obs)
                action = validate_action(data.get('action'), obs['width'], obs['height'])
            except ActionError as exc:
                invalid += 1
                history.append(f'(your last reply was rejected: {exc})')
                await self.emit({'type': 'note', 'text': f'Rejected a model step: {exc}'})
                if invalid >= MAX_INVALID_IN_A_ROW:
                    raise ActionError(f'{invalid} unusable replies in a row')
                continue
            invalid = 0
            if isinstance(data.get('thought'), str):
                await self.emit({'type': 'thought', 'text': data['thought'][:400]})

            if action['kind'] == 'ask_user':
                self.summary = f'Needs your input: {action["question"]}'
                await self._set('needs_input', summary=self.summary)
                return
            if action['kind'] == 'finish':
                verified, evidence = await self._verify(await self._observe(), action.get('summary'))
                await self.emit(
                    {'type': 'note', 'text': f'Verification: {"passed" if verified else "failed"}. {evidence}'}
                )
                if verified:
                    self.summary = action.get('summary') or 'Done.'
                    await self._set('completed', summary=self.summary, verified=True)
                    return
                verify_failures += 1
                history.append(f'(you said it was done but the screen does not prove it: {evidence})')
                if verify_failures >= MAX_VERIFY_FAILURES:
                    self.summary = f'Could not verify the goal was achieved: {evidence}'
                    await self._set('failed', summary=self.summary)
                    return
                obs = await self._observe()
                continue

            seq += 1
            action_id = str(uuid4())
            risk = assess_risk(action, obs.get('active_window', ''))
            if self.confirm_every and not risk:
                risk = 'Confirmation is required for every step (your setting).'
            if risk:
                if not await self._confirm(action_id, action, risk):
                    declined += 1
                    history.append(f'(the user declined: {_describe(action)}. Find another way or stop.)')
                    await self.emit({'type': 'note', 'text': f'You declined: {_describe(action)}'})
                    if declined >= MAX_DECLINES:
                        self.summary = 'Stopped after you declined a step.'
                        await self._set('stopped', summary=self.summary)
                        return
                    continue
            await self._checkpoint()

            started = time.monotonic()
            result = await self.agent.execute(action, (obs['width'], obs['height']))
            act_ms = int((time.monotonic() - started) * 1000)
            await self.emit(
                {
                    'type': 'action',
                    'id': action_id,
                    'seq': seq,
                    'action': redact_action(action),
                    'description': _describe(action),
                    'status': 'done' if result.get('ok') else 'failed',
                    'error': result.get('error'),
                    'risk': risk,
                    'model_ms': model_ms,
                    'act_ms': act_ms,
                }
            )
            if result.get('takeover'):
                self.summary = 'Stopped because you used the mouse or keyboard.'
                await self._set('stopped', summary=self.summary)
                return
            obs = await self._observe()
            changed = obs.get('change', 1.0) > CHANGE_THRESHOLD
            outcome = 'ok' if result.get('ok') else f'FAILED ({result.get("error")})'
            history.append(f'{seq}. {_describe(action)} -> {outcome}; screen changed: {"yes" if changed else "NO"}')
            signature = _describe(action)
            repeats = repeats + 1 if (signature == last_signature and not changed) else 0
            last_signature = signature
            if repeats >= STUCK_REPEATS - 1:
                self.summary = f'Stuck: "{signature}" had no effect {STUCK_REPEATS} times.'
                await self._set('failed', summary=self.summary)
                return
        self.summary = f'Stopped after {self.max_steps} steps without finishing.'
        await self._set('failed', summary=self.summary)
