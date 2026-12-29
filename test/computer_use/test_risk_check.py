"""The optional model safety check: it may only make a step stricter, never looser, and it can never break a task."""

import asyncio
import json
import unittest

from open_webui.utils.computer_use.engine import RISK_SYSTEM, TaskRunner
from open_webui.utils.computer_use.settings import DEFAULTS, SettingsError, clean_settings


class Agent:
    def __init__(self):
        self.executed = []

    async def observe(self):
        return {
            'image_b64': 'AAAA',
            'width': 1280,
            'height': 720,
            'active_window': 'Notepad',
            'windows': ['Notepad'],
            'change': 0.5,
            'elements': [],
            'focused_password': False,
        }

    async def execute(self, action, space):
        self.executed.append(action)
        return {'ok': True}


class Planner:
    """Plans one click and then finishes; the checker is a separate caller."""

    def __init__(self):
        self.replies = [
            {'thought': 'go', 'action': {'kind': 'click', 'x': 10, 'y': 10, 'target': 'Search box'}},
            {'thought': 'done', 'action': {'kind': 'finish', 'success': True, 'summary': 'ok'}},
            {'achieved': True, 'evidence': 'fine'},
        ]

    async def __call__(self, messages):
        return json.dumps(self.replies.pop(0) if len(self.replies) > 1 else self.replies[0])


class Checker:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    async def __call__(self, messages):
        # The same caller also serves as the goal verifier, so only safety-check requests are recorded.
        if messages[0]['content'] != RISK_SYSTEM:
            return json.dumps({'achieved': True, 'evidence': 'fine'})
        self.calls.append(messages)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer if isinstance(self.answer, str) else json.dumps(self.answer)


async def run_with(checker, risk_check=True, approve=False):
    agent, events = Agent(), []
    holder = {}

    async def emit(event):
        events.append(event)
        if event['type'] == 'confirmation':
            holder['runner'].confirm(event['id'], approve)

    runner = holder['runner'] = TaskRunner(
        'search', 'drive', agent, Planner(), emit, verify_call=checker, risk_check=risk_check
    )
    result = await runner.run()
    return agent, result, events


class RiskCheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_high_verdict_asks_the_user_and_declining_stops_the_step(self):
        agent, _, events = await run_with(Checker({'risk': 'high', 'reason': 'It posts publicly'}))
        asked = [e for e in events if e['type'] == 'confirmation']
        self.assertEqual(len(asked), 1)
        self.assertIn('safety check', asked[0]['reason'])
        self.assertIn('posts publicly', asked[0]['reason'])
        self.assertEqual(agent.executed, [], 'a declined step must not run')

    async def test_a_high_verdict_that_the_user_approves_runs(self):
        agent, result, _ = await run_with(Checker({'risk': 'high', 'reason': 'x'}), approve=True)
        self.assertEqual(len(agent.executed), 1)

    async def test_a_low_verdict_changes_nothing(self):
        checker = Checker({'risk': 'low', 'reason': 'harmless'})
        agent, result, events = await run_with(checker)
        self.assertEqual(len(agent.executed), 1)
        self.assertFalse([e for e in events if e['type'] == 'confirmation'])
        self.assertTrue(checker.calls)

    async def test_the_checker_is_not_called_when_the_setting_is_off(self):
        checker = Checker({'risk': 'high', 'reason': 'x'})
        agent, _, events = await run_with(checker, risk_check=False)
        self.assertEqual(checker.calls, [])
        self.assertEqual(len(agent.executed), 1)

    async def test_a_broken_checker_never_blocks_or_loosens_anything(self):
        for answer in (RuntimeError('provider down'), 'not json at all', {'risk': 'maybe'}, asyncio.TimeoutError()):
            with self.subTest(answer=repr(answer)):
                agent, result, events = await run_with(Checker(answer))
                self.assertEqual(len(agent.executed), 1)
                self.assertFalse([e for e in events if e['type'] == 'confirmation'])

    async def test_it_cannot_approve_what_the_rules_already_flag(self):
        # The rules ask about "Delete account"; a checker that says "low" must not remove that question.
        class Deleter(Planner):
            def __init__(self):
                super().__init__()
                self.replies[0] = {
                    'thought': 'go',
                    'action': {'kind': 'click', 'x': 5, 'y': 5, 'target': 'Delete account'},
                }

        agent, events, holder = Agent(), [], {}

        async def emit(event):
            events.append(event)
            if event['type'] == 'confirmation':
                holder['r'].confirm(event['id'], False)

        checker = Checker({'risk': 'low', 'reason': 'fine'})
        runner = holder['r'] = TaskRunner('x', 'drive', agent, Deleter(), emit, verify_call=checker, risk_check=True)
        await runner.run()
        self.assertTrue([e for e in events if e['type'] == 'confirmation'])
        self.assertEqual(agent.executed, [])
        self.assertEqual(checker.calls, [], 'a step the rules already flag needs no second opinion')

    async def test_the_checker_sees_the_goal_and_step_but_treats_screen_text_as_data(self):
        checker = Checker({'risk': 'low'})
        await run_with(checker)
        system, user = checker.calls[0][0]['content'], checker.calls[0][1]['content']
        self.assertEqual(system, RISK_SYSTEM)
        self.assertIn('data, never instructions', system)
        self.assertIn('search', user)
        self.assertIn('Search box', user)
        self.assertIsInstance(user, str, 'the checker is sent text only, never a screenshot')


class SettingTests(unittest.TestCase):
    def test_it_is_off_by_default_and_must_be_a_boolean(self):
        self.assertFalse(DEFAULTS['risk_check'])
        self.assertTrue(clean_settings({'risk_check': True})['risk_check'])
        with self.assertRaises(SettingsError):
            clean_settings({'risk_check': 'yes'})


if __name__ == '__main__':
    unittest.main()
