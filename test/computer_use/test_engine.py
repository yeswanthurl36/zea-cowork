import asyncio
import json
import unittest

from open_webui.utils.computer_use.actions import (
    ActionError,
    assess_risk,
    parse_model_reply,
    redact_action,
    validate_action,
)
from open_webui.utils.computer_use.engine import TaskRunner


async def _noop(event):
    return None


class FakeAgent:
    """A desktop that records what it is asked to do. `changes` says whether the screen changes after each action."""

    def __init__(self, changes=True, window='Notepad', takeover_on=None, elements=None, focused_password=False):
        self.executed, self.observed = [], 0
        self.changes, self.window, self.takeover_on = changes, window, takeover_on
        self.elements, self.focused_password = elements or [], focused_password

    async def observe(self):
        self.observed += 1
        return {
            'image_b64': 'AAAA',
            'width': 1280,
            'height': 720,
            'active_window': self.window,
            'windows': [self.window],
            'change': 0.5 if self.changes else 0.0,
            'elements': self.elements,
            'focused_password': self.focused_password,
        }

    async def execute(self, action, space):
        self.executed.append(action)
        if self.takeover_on is not None and len(self.executed) == self.takeover_on:
            return {'ok': False, 'error': 'user moved the mouse', 'takeover': True}
        return {'ok': True}


class ScriptedModel:
    """Replies from a list, in order; the last reply repeats. Records the messages it was given."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    async def __call__(self, messages):
        self.calls.append(messages)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return reply if isinstance(reply, str) else json.dumps(reply)


def act(**action):
    return {'thought': 'next', 'action': action}


VERIFIED = {'achieved': True, 'evidence': 'the page shows the result'}
FINISH = act(kind='finish', success=True, summary='All done')


async def run(goal, mode, agent, model, confirm_every=False, events=None, **kw):
    events = events if events is not None else []

    async def emit(event):
        events.append(event)

    runner = TaskRunner(goal, mode, agent, model, emit, confirm_every=confirm_every, **kw)
    return runner, await runner.run(), events


class ValidationTests(unittest.TestCase):
    def test_accepts_known_actions_and_clamps_nothing(self):
        self.assertEqual(validate_action({'kind': 'click', 'x': 10, 'y': 20}, 100, 100)['button'], 'left')
        self.assertEqual(validate_action({'kind': 'key', 'keys': 'CTRL+L'}, 100, 100)['keys'], ['ctrl+l'])

    def test_rejects_unknown_and_out_of_range(self):
        for bad in (
            {'kind': 'shell', 'cmd': 'del *'},
            {'kind': 'click', 'x': 500, 'y': 5},
            {'kind': 'click', 'x': 'a', 'y': 5},
            {'kind': 'key', 'keys': ['ctrl+l;rm']},
            {'kind': 'open_app', 'name': 'cmd /c del *|calc'},
            {'kind': 'wait', 'seconds': 999},
            {'kind': 'type', 'text': ''},
            'click',
        ):
            with self.subTest(bad=bad), self.assertRaises(ActionError):
                validate_action(bad, 100, 100)

    def test_passwords_are_never_typed(self):
        with self.assertRaises(ActionError):
            validate_action({'kind': 'type', 'text': 'hunter2', 'is_password': True}, 100, 100)

    def test_typed_text_is_redacted_for_storage(self):
        action = validate_action({'kind': 'type', 'text': 'secret words'}, 100, 100)
        self.assertEqual(redact_action(action)['text'], '<12 characters>')
        self.assertEqual(action['text'], 'secret words')

    def test_risk_policy(self):
        click = validate_action({'kind': 'click', 'x': 1, 'y': 1, 'target': 'Pay now button'}, 100, 100)
        self.assertIn('sensitive', assess_risk(click))
        plain = validate_action({'kind': 'click', 'x': 1, 'y': 1, 'target': 'Search box'}, 100, 100)
        self.assertIsNone(assess_risk(plain))
        self.assertIsNotNone(assess_risk(validate_action({'kind': 'key', 'keys': ['alt+f4']}, 100, 100)))
        self.assertIsNotNone(assess_risk(plain, 'Sign in to your bank'))
        marked = validate_action({'kind': 'click', 'x': 1, 'y': 1, 'risk': 'high', 'reason': 'sends it'}, 100, 100)
        self.assertEqual(assess_risk(marked), 'sends it')

    def test_reply_parsing(self):
        self.assertEqual(parse_model_reply('sure:\n```json\n{"a": 1}\n```')['a'], 1)
        self.assertEqual(parse_model_reply('text {"a": 2} more')['a'], 2)
        for bad in ('', 'no json', '[1]'):
            with self.assertRaises(ActionError):
                parse_model_reply(bad)


class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def test_dry_run_plans_and_never_executes(self):
        agent = FakeAgent()
        model = ScriptedModel(
            {'summary': 'open the browser', 'plan': [{'kind': 'open_app', 'name': 'chrome'}, {'kind': 'bogus'}]}
        )
        _, result, events = await run('open chrome and look for the pricing page', 'dry_run', agent, model)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(agent.executed, [])
        planned = [e for e in events if e['type'] == 'action']
        self.assertEqual([e['status'] for e in planned], ['planned'])
        self.assertTrue(any(e['type'] == 'note' and 'invalid' in e['text'] for e in events))

    async def test_guide_never_executes_and_reports_points(self):
        agent = FakeAgent()
        model = ScriptedModel(
            {'summary': 'x', 'steps': [{'instruction': 'Click Search', 'x': 100, 'y': 50, 'target': 'Search'}]}
        )
        _, result, events = await run('search', 'guide', agent, model)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(agent.executed, [])
        self.assertEqual([e['point'] for e in events if e['type'] == 'guide'], [{'x': 100, 'y': 50}])

    async def test_drive_executes_then_verifies_before_completing(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='click', x=100, y=100, target='Search box'), FINISH, VERIFIED)
        _, result, events = await run('search', 'drive', agent, model)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(agent.executed), 1)
        self.assertTrue(any(e.get('verified') for e in events if e['type'] == 'status'))

    async def test_model_saying_done_is_not_enough(self):
        not_done = {'achieved': False, 'evidence': 'the page is blank'}
        model = ScriptedModel(FINISH, not_done, FINISH, not_done)
        _, result, _ = await run('x', 'drive', FakeAgent(), model)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('blank', result['summary'])

    async def test_invalid_actions_are_rejected_not_executed(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='shell', cmd='format c:'))
        _, result, _ = await run('x', 'drive', agent, model)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(agent.executed, [])

    async def test_sensitive_action_waits_for_confirmation(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='click', x=5, y=5, target='Send email button'), FINISH, VERIFIED)
        events = []

        async def emit(event):
            events.append(event)

        runner = TaskRunner('send it', 'drive', agent, model, emit)
        task = asyncio.create_task(runner.run())
        for _ in range(100):
            await asyncio.sleep(0.01)
            if runner.state == 'waiting_confirmation':
                break
        self.assertEqual(runner.state, 'waiting_confirmation')
        self.assertEqual(agent.executed, [], 'nothing may run before approval')
        confirmation = next(e for e in events if e['type'] == 'confirmation')
        self.assertTrue(runner.confirm(confirmation['id'], True))
        result = await task
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(agent.executed), 1)

    async def test_declined_sensitive_action_is_never_executed(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='click', x=5, y=5, target='Delete account'))
        runner_holder = {}

        async def emit(event):
            if event['type'] == 'confirmation':
                runner_holder['r'].confirm(event['id'], False)

        runner = runner_holder['r'] = TaskRunner('x', 'drive', agent, model, emit)
        result = await runner.run()
        self.assertEqual(result['status'], 'stopped')
        self.assertEqual(agent.executed, [])

    async def test_confirm_every_step_setting(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='click', x=5, y=5, target='Search box'))
        holder = {}

        async def emit(event):
            if event['type'] == 'confirmation':
                holder['r'].confirm(event['id'], False)

        runner = holder['r'] = TaskRunner('x', 'drive', agent, model, emit, confirm_every=True)
        await runner.run()
        self.assertEqual(agent.executed, [])

    async def test_stop_interrupts_a_running_task(self):
        agent = FakeAgent()

        class Slow(ScriptedModel):
            async def __call__(self, messages):
                await asyncio.sleep(0.05)
                return await super().__call__(messages)

        model = Slow(act(kind='wait', seconds=1))
        runner = TaskRunner('x', 'drive', agent, model, lambda e: asyncio.sleep(0))
        task = asyncio.create_task(runner.run())
        await asyncio.sleep(0.2)
        runner.stop()
        result = await asyncio.wait_for(task, 2)
        self.assertEqual(result['status'], 'stopped')

    async def test_pause_and_resume(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='click', x=1, y=1, target='Search'), FINISH, VERIFIED)
        states = []

        async def emit(event):
            if event['type'] == 'status':
                states.append(event['state'])

        runner = TaskRunner('x', 'drive', agent, model, emit)
        await runner._set('running')
        runner.pause()
        task = asyncio.create_task(runner.run())
        await asyncio.sleep(0.1)
        self.assertEqual(runner.state, 'paused')
        self.assertEqual(agent.executed, [])
        runner.resume()
        self.assertEqual((await task)['status'], 'completed')
        self.assertIn('paused', states)

    async def test_user_takeover_stops_the_task(self):
        agent = FakeAgent(takeover_on=1)
        model = ScriptedModel(act(kind='click', x=1, y=1, target='Search'))
        _, result, _ = await run('x', 'drive', agent, model)
        self.assertEqual(result['status'], 'stopped')
        self.assertIn('mouse', result['summary'])

    async def test_a_repeated_action_with_no_effect_is_reported_as_stuck(self):
        agent = FakeAgent(changes=False)
        model = ScriptedModel(act(kind='click', x=1, y=1, target='Search'))
        _, result, _ = await run('x', 'drive', agent, model)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('Stuck', result['summary'])
        self.assertEqual(len(agent.executed), 3)

    async def test_ask_user_ends_in_needs_input(self):
        model = ScriptedModel(act(kind='ask_user', question='Which customer?'))
        _, result, _ = await run('x', 'drive', FakeAgent(), model)
        self.assertEqual(result['status'], 'needs_input')
        self.assertIn('Which customer?', result['summary'])

    async def test_screenshot_is_sent_to_the_model_as_an_image(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='finish', success=True, summary='ok'), VERIFIED)
        await run('x', 'drive', agent, model)
        content = model.calls[0][1]['content']
        self.assertEqual(content[1]['type'], 'image_url')
        self.assertTrue(content[1]['image_url']['url'].startswith('data:image/jpeg;base64,'))

    async def test_elements_are_listed_and_can_be_clicked_by_id(self):
        elements = [
            {'id': 1, 'role': 'Button', 'name': 'Save', 'x': 300, 'y': 400, 'password': False},
            {'id': 2, 'role': 'Edit', 'name': '', 'x': 50, 'y': 60, 'password': False},
        ]
        agent = FakeAgent(elements=elements)
        model = ScriptedModel(act(kind='click', element=1), FINISH, VERIFIED)
        _, result, events = await run('save the document under its current name', 'drive', agent, model)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual((agent.executed[0]['x'], agent.executed[0]['y']), (300, 400))
        self.assertEqual(agent.executed[0]['target'], 'Button "Save"')
        self.assertNotIn('element', agent.executed[0])
        prompt = model.calls[0][1]['content'][0]['text']
        self.assertIn('[1] Button "Save" at (300,400)', prompt)

    async def test_unknown_element_is_rejected(self):
        agent = FakeAgent(elements=[{'id': 1, 'role': 'Button', 'name': 'Ok', 'x': 1, 'y': 1, 'password': False}])
        _, result, _ = await run('x', 'drive', agent, ScriptedModel(act(kind='click', element=99)))
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(agent.executed, [])

    async def test_typing_is_refused_while_a_password_field_has_focus(self):
        agent = FakeAgent(focused_password=True)
        model = ScriptedModel(act(kind='type', text='hunter2'))
        _, result, events = await run('x', 'drive', agent, model)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(agent.executed, [])
        self.assertIn('PASSWORD', model.calls[0][1]['content'][0]['text'])
        self.assertTrue(any('password' in e.get('text', '').lower() for e in events if e['type'] == 'note'))

    async def test_password_element_names_are_not_requested_but_flagged(self):
        agent = FakeAgent(elements=[{'id': 3, 'role': 'Edit', 'name': '', 'x': 5, 'y': 5, 'password': True}])
        model = ScriptedModel(act(kind='finish', success=True, summary='ok'), VERIFIED)
        await run('x', 'drive', agent, model)
        self.assertIn('(password field)', model.calls[0][1]['content'][0]['text'])

    async def test_guide_points_at_an_element(self):
        agent = FakeAgent(
            elements=[{'id': 4, 'role': 'Button', 'name': 'Search', 'x': 640, 'y': 360, 'password': False}]
        )
        model = ScriptedModel({'summary': 's', 'steps': [{'instruction': 'Click Search', 'element': 4}]})
        _, _, events = await run('x', 'guide', agent, model)
        self.assertEqual([e['point'] for e in events if e['type'] == 'guide'], [{'x': 640, 'y': 360}])

    async def test_ocr_fills_in_when_ui_automation_finds_little(self):
        calls = []

        async def ocr(image_b64):
            calls.append(image_b64)
            return [{'text': 'Save file', 'x': 184, 'y': 122}]

        agent = FakeAgent(elements=[])
        model = ScriptedModel(act(kind='click', element=1), FINISH, VERIFIED)
        runner_events = []

        async def emit(event):
            runner_events.append(event)

        runner = TaskRunner('x', 'drive', agent, model, emit, ocr=ocr)
        result = await runner.run()
        self.assertEqual(result['status'], 'completed')
        self.assertEqual((agent.executed[0]['x'], agent.executed[0]['y']), (184, 122))
        self.assertIn('Text (OCR) "Save file"', model.calls[0][1]['content'][0]['text'])

    async def test_ocr_is_skipped_when_there_are_enough_elements_and_failures_are_harmless(self):
        calls = []

        async def ocr(image_b64):
            calls.append(1)
            raise RuntimeError('boom')

        many = [{'id': i, 'role': 'Button', 'name': f'b{i}', 'x': i, 'y': i, 'password': False} for i in range(1, 12)]
        runner = TaskRunner('x', 'dry_run', FakeAgent(elements=many), ScriptedModel({'plan': []}), _noop, ocr=ocr)
        await runner.run()
        self.assertEqual(calls, [], 'no OCR when UI Automation already found the controls')
        runner = TaskRunner('x', 'dry_run', FakeAgent(elements=[]), ScriptedModel({'plan': []}), _noop, ocr=ocr)
        self.assertEqual((await runner.run())['status'], 'completed')
        self.assertEqual(calls, [1])

    async def test_a_separate_decision_model_does_the_verification(self):
        planner = ScriptedModel(act(kind='finish', success=True, summary='done'))
        decider = ScriptedModel(VERIFIED)
        runner = TaskRunner('x', 'drive', FakeAgent(), planner, _noop, verify_call=decider)
        self.assertEqual((await runner.run())['status'], 'completed')
        self.assertEqual(len(planner.calls), 1, 'the planner is only asked for the step')
        self.assertEqual(len(decider.calls), 1, 'the decision model checks the result')

    async def test_excluded_window_is_never_sent_to_a_model_or_previewed(self):
        agent = FakeAgent(window='1Password - Vault')
        model = ScriptedModel(act(kind='click', x=1, y=1, target='x'))
        events = []

        async def emit(event):
            events.append(event)

        runner = TaskRunner('x', 'drive', agent, model, emit, excluded_apps=['1password', 'bank'])
        result = await runner.run()
        self.assertEqual(result['status'], 'stopped')
        self.assertIn('excluded', result['summary'])
        self.assertEqual(model.calls, [], 'the screenshot must not reach any model')
        self.assertEqual([e for e in events if e['type'] == 'observation'], [], 'and must not be previewed')
        self.assertEqual(agent.executed, [])

    async def test_a_model_without_vision_still_works_from_elements_and_text(self):
        from open_webui.utils.computer_use.engine import ImageNotSupported

        class TextOnly(ScriptedModel):
            async def __call__(self, messages):
                if isinstance(messages[-1]['content'], list):
                    self.calls.append(messages)
                    raise ImageNotSupported('no images')
                return await super().__call__(messages)

        elements = [{'id': 1, 'role': 'Button', 'name': 'Save', 'x': 300, 'y': 400, 'password': False}]
        agent = FakeAgent(elements=elements)
        model = TextOnly(act(kind='click', element=1), FINISH, VERIFIED)
        events = []

        async def emit(event):
            events.append(event)

        runner = TaskRunner('save the document under its current name', 'drive', agent, model, emit)
        result = await runner.run()
        self.assertEqual(result['status'], 'completed')
        self.assertEqual((agent.executed[0]['x'], agent.executed[0]['y']), (300, 400))
        notes = [e['text'] for e in events if e['type'] == 'note' and 'cannot read images' in e['text']]
        self.assertEqual(len(notes), 1, 'the user is told once, not on every step')
        image_attempts = [c for c in model.calls if isinstance(c[-1]['content'], list)]
        self.assertEqual(len(image_attempts), 1, 'after the first refusal no more images are sent')
        text_calls = [c for c in model.calls if isinstance(c[-1]['content'], str)]
        self.assertIn('Button "Save"', text_calls[0][-1]['content'])
        self.assertIn('cannot see the screen', text_calls[0][-1]['content'])

    async def test_each_model_role_falls_back_on_its_own(self):
        from open_webui.utils.computer_use.engine import ImageNotSupported

        class NoVision(ScriptedModel):
            async def __call__(self, messages):
                if isinstance(messages[-1]['content'], list):
                    raise ImageNotSupported('no images')
                return await super().__call__(messages)

        planner = NoVision(act(kind='finish', success=True, summary='done'))
        decider = ScriptedModel(VERIFIED)
        runner = TaskRunner('x', 'drive', FakeAgent(), planner, _noop, verify_call=decider)
        self.assertEqual((await runner.run())['status'], 'completed')
        self.assertIsInstance(decider.calls[0][-1]['content'], list, 'a vision decision model still gets the image')

    async def test_a_task_that_runs_too_long_is_stopped(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='wait', seconds=0.01))
        _, result, _ = await run('keep waiting', 'drive', agent, model, max_seconds=0.15)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('without finishing', result['summary'])

    async def test_failures_are_explained_in_plain_words(self):
        from open_webui.utils.computer_use.engine import describe_failure

        class AgentGone(ConnectionError):
            pass

        window = AgentGone('RuntimeError: No open window has "notepad" in its title')
        text = describe_failure(window)
        self.assertIn('"notepad" is not open', text)
        self.assertIn('Drive mode can open any app', text)
        self.assertNotIn('RuntimeError', text)
        self.assertNotIn('AgentGone', text)
        self.assertIn('minimized', describe_failure(RuntimeError('The window is minimized or too small to capture')))
        self.assertIn('still running', describe_failure(AgentGone('The desktop agent did not answer in time')))
        self.assertIn('disconnected', describe_failure(AgentGone('The desktop agent disconnected')))
        # anything unrecognised keeps its technical name so it can be reported
        self.assertEqual(describe_failure(ValueError('odd')), 'ValueError: odd')

    async def test_a_missing_app_ends_the_task_with_a_message_a_person_can_act_on(self):
        class NoWindow(FakeAgent):
            async def observe(self):
                raise RuntimeError('RuntimeError: No open window has "Notepad" in its title')

        _, result, _ = await run('write hello', 'background', NoWindow(), ScriptedModel('{}'))
        self.assertEqual(result['status'], 'failed')
        self.assertIn('"Notepad" is not open', result['summary'])
        self.assertNotIn('RuntimeError', result['summary'])

    async def test_a_chosen_window_is_shown_and_approved_before_any_model_sees_it(self):
        agent = FakeAgent(window='*Demo access key - Notepad')
        model = ScriptedModel(act(kind='finish', success=True, summary='done'), VERIFIED)
        events, seen = [], {}

        async def emit(event):
            events.append(event)
            if event['type'] == 'confirmation':
                seen['calls_when_asked'] = len(model.calls)
                seen['description'] = event['description']
                holder['r'].confirm(event['id'], True)

        holder = {}
        runner = holder['r'] = TaskRunner('x', 'background', agent, model, emit, confirm_window=True)
        self.assertEqual((await runner.run())['status'], 'completed')
        self.assertEqual(seen['calls_when_asked'], 0, 'the picture must not reach a model before the user approves')
        self.assertIn('Demo access key', seen['description'])
        self.assertTrue(
            any('already contain your own content' in e['reason'] for e in events if e['type'] == 'confirmation')
        )

    async def test_declining_the_window_sends_nothing_anywhere(self):
        agent = FakeAgent(window='*Notes - Notepad')
        model = ScriptedModel(act(kind='finish', success=True, summary='done'))
        holder = {}

        async def emit(event):
            if event['type'] == 'confirmation':
                holder['r'].confirm(event['id'], False)

        runner = holder['r'] = TaskRunner('x', 'drive', agent, model, emit, confirm_window=True)
        result = await runner.run()
        self.assertEqual(result['status'], 'stopped')
        self.assertIn('nothing was sent to any model', result['summary'])
        self.assertEqual((model.calls, agent.executed), ([], []))

    async def test_no_window_question_when_no_application_was_chosen(self):
        agent = FakeAgent()
        model = ScriptedModel(act(kind='finish', success=True, summary='done'), VERIFIED)
        events = []

        async def emit(event):
            events.append(event)

        await TaskRunner('x', 'drive', agent, model, emit).run()
        self.assertFalse(any(e['type'] == 'confirmation' for e in events))

    async def test_several_steps_in_one_turn_run_in_order_with_one_look_at_the_screen(self):
        agent = FakeAgent()
        model = ScriptedModel(
            {
                'actions': [
                    {'kind': 'click', 'x': 100, 'y': 100, 'target': 'Name field'},
                    {'kind': 'type', 'text': 'Asha'},
                    {'kind': 'key', 'keys': ['tab']},
                    {'kind': 'type', 'text': 'Rao'},
                ]
            },
            FINISH,
            VERIFIED,
        )
        _, result, events = await run('fill the form', 'drive', agent, model)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual([a['kind'] for a in agent.executed], ['click', 'type', 'key', 'type'])
        self.assertEqual(agent.observed, 3, 'once at the start, once after the whole chain, once to check the finish')
        done = [e for e in events if e['type'] == 'action']
        self.assertEqual([e['seq'] for e in done], [1, 2, 3, 4])
        self.assertTrue(all(e['status'] == 'done' for e in done))

    async def test_only_keyboard_style_steps_may_follow_the_first(self):
        agent = FakeAgent()
        model = ScriptedModel(
            {
                'actions': [
                    {'kind': 'type', 'text': 'a'},
                    {'kind': 'click', 'x': 5, 'y': 5},  # stale after the first step: ends the chain
                    {'kind': 'type', 'text': 'never reached'},
                ]
            },
            FINISH,
            VERIFIED,
        )
        await run('x', 'drive', agent, model)
        self.assertEqual([a['kind'] for a in agent.executed], ['type'])

    async def test_a_sensitive_follow_on_step_asks_and_declining_ends_the_chain(self):
        agent = FakeAgent()
        model = ScriptedModel(
            {
                'actions': [
                    {'kind': 'type', 'text': 'hello'},
                    {'kind': 'key', 'keys': ['ctrl+w']},
                    {'kind': 'type', 'text': 'x'},
                ]
            },
            FINISH,
            VERIFIED,
        )
        holder, asked = {}, []

        async def emit(event):
            if event['type'] == 'confirmation':
                asked.append(event['description'])
                holder['r'].confirm(event['id'], False)

        runner = holder['r'] = TaskRunner('x', 'drive', agent, model, emit)
        await runner.run()
        self.assertEqual(
            [a['kind'] for a in agent.executed], ['type'], 'the close shortcut and everything after it did not run'
        )
        self.assertEqual(len(asked), 1)
        self.assertIn('ctrl+w', asked[0])

    async def test_a_failing_step_ends_the_chain(self):
        class FailSecond(FakeAgent):
            async def execute(self, action, space):
                self.executed.append(action)
                return {
                    'ok': len(self.executed) != 2,
                    'error': None if len(self.executed) != 2 else 'boom',
                    'takeover': False,
                }

        agent = FailSecond()
        model = ScriptedModel(
            {'actions': [{'kind': 'type', 'text': 'a'}, {'kind': 'type', 'text': 'b'}, {'kind': 'type', 'text': 'c'}]},
            FINISH,
            VERIFIED,
        )
        events = []

        async def emit(event):
            events.append(event)

        await TaskRunner('x', 'drive', agent, model, emit).run()
        self.assertEqual(len(agent.executed), 2, 'the third step must not run after the second failed')
        self.assertEqual([e['status'] for e in events if e['type'] == 'action'], ['done', 'failed'])

    async def test_using_the_mouse_mid_chain_stops_everything(self):
        class TakeoverSecond(FakeAgent):
            async def execute(self, action, space):
                self.executed.append(action)
                return {'ok': False, 'error': 'mouse moved', 'takeover': len(self.executed) == 2}

        agent = TakeoverSecond()
        model = ScriptedModel(
            {'actions': [{'kind': 'type', 'text': 'a'}, {'kind': 'type', 'text': 'b'}, {'kind': 'type', 'text': 'c'}]}
        )
        _, result, _ = await run('x', 'drive', agent, model)
        self.assertEqual((result['status'], len(agent.executed)), ('stopped', 2))

    async def test_a_chain_is_capped_and_background_mode_never_chains(self):
        agent = FakeAgent()
        many = [{'kind': 'key', 'keys': ['down']} for _ in range(20)]
        await run('x', 'drive', agent, ScriptedModel({'actions': many}, FINISH, VERIFIED))
        self.assertEqual(len(agent.executed), 6)
        elements = [{'id': 1, 'role': 'Edit', 'name': 'Box', 'x': 5, 'y': 5, 'password': False}]
        agent = FakeAgent(elements=elements)
        chain = {'actions': [{'kind': 'type', 'element': 1, 'text': 'a'}, {'kind': 'type', 'element': 1, 'text': 'b'}]}
        await run('x', 'background', agent, ScriptedModel(chain, FINISH, VERIFIED))
        self.assertEqual(len(agent.executed), 1, 'background works one control at a time')

    async def test_typing_is_not_chained_while_a_password_field_has_focus(self):
        agent = FakeAgent(focused_password=True)
        model = ScriptedModel(
            {'actions': [{'kind': 'key', 'keys': ['tab']}, {'kind': 'type', 'text': 'hunter2'}]}, FINISH, VERIFIED
        )
        await run('x', 'drive', agent, model)
        self.assertEqual([a['kind'] for a in agent.executed], ['key'])

    async def test_the_history_the_model_sees_describes_the_whole_chain(self):
        agent = FakeAgent()
        model = ScriptedModel(
            {'actions': [{'kind': 'key', 'keys': ['tab']}, {'kind': 'type', 'text': 'ab'}]}, FINISH, VERIFIED
        )
        await run('x', 'drive', agent, model)
        prompt = model.calls[1][1]['content'][0]['text']
        self.assertIn('1-2. press tab; type 2 characters -> ok', prompt)

    async def test_the_old_single_action_reply_still_works(self):
        agent = FakeAgent()
        await run('x', 'drive', agent, ScriptedModel(act(kind='key', keys=['tab']), FINISH, VERIFIED))
        self.assertEqual([a['kind'] for a in agent.executed], ['key'])

    async def test_guide_draws_numbered_pointers_on_the_real_screen(self):
        class Drawing(FakeAgent):
            def __init__(self):
                super().__init__()
                self.drawn = []

            async def overlay(self, items, space, ttl=5.0):
                self.drawn.append((items, space, ttl))
                return True

        agent = Drawing()
        model = ScriptedModel(
            {
                'summary': 's',
                'steps': [
                    {'instruction': 'Click Search', 'x': 100, 'y': 50},
                    {'instruction': 'Then type', 'x': None, 'y': None},
                    {'instruction': 'Press Go', 'x': 300, 'y': 60},
                ],
            }
        )
        _, result, _ = await run('x', 'guide', agent, model)
        self.assertEqual(result['status'], 'completed')
        items, space, ttl = agent.drawn[0]
        self.assertEqual([(i['n'], i['x'], i['y']) for i in items], [(1, 100, 50), (3, 300, 60)])
        self.assertEqual(space, (1280, 720))
        self.assertGreater(ttl, 30, 'guidance stays up long enough to follow')
        self.assertEqual(agent.executed, [], 'guide mode still never acts')

    async def test_drive_shows_where_it_is_about_to_click_and_never_waits_for_it(self):
        class Drawing(FakeAgent):
            def __init__(self):
                super().__init__()
                self.drawn = []

            async def overlay(self, items, space, ttl=5.0):
                await asyncio.sleep(30)  # a stuck overlay must not hold the task up
                self.drawn.append(items)

        agent = Drawing()
        model = ScriptedModel(act(kind='click', x=100, y=100, target='Save button'), FINISH, VERIFIED)
        _, result, _ = await run('click it', 'drive', agent, model)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(agent.executed), 1)

    async def test_highlight_only_for_pointer_steps_and_failures_never_matter(self):
        calls = []

        class Flaky(FakeAgent):
            async def overlay(self, items, space, ttl=5.0):
                calls.append(items)
                raise RuntimeError('the app has no overlay')

        agent = Flaky()
        model = ScriptedModel(
            {'actions': [{'kind': 'click', 'x': 10, 'y': 20, 'target': 'Box'}, {'kind': 'type', 'text': 'hi'}]},
            FINISH,
            VERIFIED,
        )
        _, result, _ = await run('x', 'drive', agent, model)
        await asyncio.sleep(0.05)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(len(calls), 1, 'one ring for the click, none for typing')
        self.assertEqual((calls[0][0]['x'], calls[0][0]['y'], calls[0][0]['text']), (10, 20, 'Box'))

    async def test_an_agent_with_no_overlay_support_is_fine(self):
        _, result, _ = await run(
            'x', 'guide', FakeAgent(), ScriptedModel({'summary': 's', 'steps': [{'instruction': 'a', 'x': 5, 'y': 5}]})
        )
        self.assertEqual(result['status'], 'completed')

    async def test_unknown_modes_are_still_refused(self):
        with self.assertRaises(ValueError):
            TaskRunner('x', 'telepathy', FakeAgent(), ScriptedModel('{}'), lambda e: asyncio.sleep(0))

    async def test_background_mode_operates_controls_by_element_id(self):
        elements = [
            {'id': 1, 'role': 'Edit', 'name': 'Search', 'x': 100, 'y': 50, 'password': False},
            {'id': 2, 'role': 'Button', 'name': 'Go', 'x': 300, 'y': 50, 'password': False},
        ]
        agent = FakeAgent(elements=elements)
        model = ScriptedModel(act(kind='type', element=1, text='zea'), act(kind='click', element=2), FINISH, VERIFIED)
        _, result, _ = await run('search for zea', 'background', agent, model)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual([(a['kind'], a['element']) for a in agent.executed], [('type', 1), ('click', 2)])
        system = model.calls[0][0]['content']
        self.assertIn('ONE application', system)
        self.assertIn('never', system.lower())

    async def test_background_mode_refuses_anything_that_needs_the_mouse_or_keyboard(self):
        for bad in (
            act(kind='key', keys=['ctrl+l']),
            act(kind='scroll', dy=5),
            act(kind='click', x=10, y=10),
            act(kind='type', text='no element given'),
            act(kind='open_app', name='notepad'),
            act(kind='move', x=1, y=1),
        ):
            with self.subTest(action=bad['action']['kind']):
                agent = FakeAgent(
                    elements=[{'id': 1, 'role': 'Button', 'name': 'Ok', 'x': 5, 'y': 5, 'password': False}]
                )
                _, result, events = await run('x', 'background', agent, ScriptedModel(bad))
                self.assertEqual(result['status'], 'failed')
                self.assertEqual(agent.executed, [], 'nothing may reach the desktop')
                self.assertTrue(any(e['type'] == 'note' and 'Background' in e['text'] for e in events))

    async def test_background_sensitive_steps_still_need_approval_and_instant_commands_are_not_used(self):
        agent = FakeAgent(elements=[{'id': 1, 'role': 'Button', 'name': 'Send', 'x': 5, 'y': 5, 'password': False}])
        model = ScriptedModel(act(kind='click', element=1))
        holder = {}

        async def emit(event):
            if event['type'] == 'confirmation':
                holder['r'].confirm(event['id'], False)

        runner = holder['r'] = TaskRunner('send it', 'background', agent, model, emit)
        self.assertEqual((await runner.run())['status'], 'stopped')
        self.assertEqual(agent.executed, [])
        # "scroll down" is an instant command in drive mode, but background must never use the keyboard or mouse
        agent2 = FakeAgent()
        model2 = ScriptedModel(act(kind='ask_user', question='which control?'))
        _, result, _ = await run('scroll down', 'background', agent2, model2)
        self.assertEqual((result['status'], agent2.executed), ('needs_input', []))
        self.assertEqual(len(model2.calls), 1, 'the model was asked: instant commands are not used here')

    async def test_model_timeout_ends_the_task_cleanly(self):
        import open_webui.utils.computer_use.engine as engine

        class Hang(ScriptedModel):
            async def __call__(self, messages):
                await asyncio.sleep(5)

        old, engine.MODEL_TIMEOUT = engine.MODEL_TIMEOUT, 0.05
        try:
            _, result, _ = await run('x', 'drive', FakeAgent(), Hang('{}'))
        finally:
            engine.MODEL_TIMEOUT = old
        self.assertEqual(result['status'], 'failed')
        self.assertIn('too long', result['summary'])


if __name__ == '__main__':
    unittest.main()
