import asyncio
import unittest

from open_webui.utils.computer_use.chat_flow import approval_message, run_task_in_chat


class Harness:
    """A pretend app: scripted task states, a pretend user who answers questions, and a record of everything."""

    def __init__(self, states, answers=(True,), can_ask=True):
        self.states, self.answers = list(states), list(answers)
        self.questions, self.said, self.confirmed = [], [], []
        self.started = self.stopped = 0
        self.can_ask = can_ask
        self.now = 0.0

    async def ask(self, title, message):
        self.questions.append((title, message))
        return self.answers.pop(0) if self.answers else False

    async def start(self):
        self.started += 1
        return 'task-1'

    async def read(self, task_id):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]

    def confirm(self, action_id, approve):
        self.confirmed.append((action_id, approve))

    def stop(self):
        self.stopped += 1

    async def say(self, text, done):
        self.said.append((text, done))

    def clock(self):
        return self.now

    async def sleep(self, seconds):
        self.now += seconds

    async def run(self, mode='drive', target_app=None, timeout=300.0):
        return await run_task_in_chat(
            goal='open notepad',
            mode=mode,
            target_app=target_app,
            ask=self.ask if self.can_ask else None,
            start=self.start,
            read=self.read,
            confirm=self.confirm,
            stop=self.stop,
            say=self.say,
            timeout=timeout,
            clock=self.clock,
            sleep=self.sleep,
        )


def state(status, **extra):
    return {'status': status, 'summary': '', 'latest': None, 'pending': None, **extra}


class ChatFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_acting_modes_always_ask_first_and_nothing_starts_if_declined(self):
        for mode in ('drive', 'background'):
            h = Harness([state('completed')], answers=(False,))
            result = await h.run(mode, 'Notepad')
            self.assertEqual(result['status'], 'declined')
            self.assertEqual(h.started, 0, 'a declined task must never start')
            self.assertEqual(h.questions[0][0], 'Allow Zea to use your computer?')

    async def test_the_approval_message_says_what_will_happen(self):
        self.assertIn('mouse and keyboard', approval_message('x', 'drive', None))
        self.assertIn('"Notepad"', approval_message('x', 'background', 'Notepad'))
        self.assertIn('not used', approval_message('x', 'background', 'Notepad'))
        self.assertLessEqual(len(approval_message('y' * 5000, 'drive', None)), 600)

    async def test_looking_only_modes_do_not_need_approval(self):
        for mode in ('dry_run', 'guide'):
            h = Harness([state('completed', summary='plan')])
            result = await h.run(mode)
            self.assertEqual((result['status'], h.questions, h.started), ('completed', [], 1))

    async def test_acting_without_a_way_to_ask_is_refused(self):
        h = Harness([state('completed')], can_ask=False)
        result = await h.run('drive')
        self.assertIn('error', result)
        self.assertEqual(h.started, 0)

    async def test_progress_is_reported_and_the_result_returned(self):
        h = Harness(
            [
                state('running', latest='click Search box (done)'),
                state('running', latest='type 4 characters (done)'),
                state('completed', summary='Typed the text.', latest='type 4 characters (done)'),
            ]
        )
        result = await h.run('drive')
        self.assertEqual((result['status'], result['summary']), ('completed', 'Typed the text.'))
        texts = [t for t, _ in h.said]
        self.assertIn('click Search box (done)', texts)
        self.assertEqual(h.said[-1], ('Done', True))
        self.assertEqual(h.stopped, 0)

    async def test_a_sensitive_step_is_put_to_the_user_and_the_answer_is_relayed(self):
        pending = {'id': 'a1', 'description': 'click at (5,5) [Send email]', 'reason': 'This step looks sensitive'}
        h = Harness([state('waiting_confirmation', pending=pending), state('completed')], answers=(True, False))
        await h.run('drive')
        self.assertEqual(h.confirmed, [('a1', False)])
        self.assertEqual(h.questions[1][0], 'Zea needs your approval')
        self.assertIn('Send email', h.questions[1][1])

    async def test_the_same_approval_is_asked_once_not_every_second(self):
        pending = {'id': 'a1', 'description': 'delete', 'reason': 'r'}
        h = Harness([state('waiting_confirmation', pending=pending)] * 4 + [state('completed')], answers=(True, True))
        await h.run('drive')
        self.assertEqual(len(h.confirmed), 1)

    async def test_no_way_to_ask_means_the_safe_answer_no(self):
        pending = {'id': 'a1', 'description': 'send', 'reason': 'r'}
        h = Harness([state('waiting_confirmation', pending=pending), state('stopped')], can_ask=False)
        await h.run('dry_run')
        self.assertEqual(h.confirmed, [('a1', False)])

    async def test_a_cancelled_chat_stops_the_computer_task(self):
        h = Harness([state('running')])

        async def cancelling_read(task_id):
            raise asyncio.CancelledError()

        h.read = cancelling_read
        with self.assertRaises(asyncio.CancelledError):
            await h.run('drive')
        self.assertEqual(h.stopped, 1, 'nobody is watching any more, so the task must stop')

    async def test_a_crash_while_following_also_stops_the_task(self):
        h = Harness([state('running')])

        async def broken_read(task_id):
            raise RuntimeError('database went away')

        h.read = broken_read
        with self.assertRaises(RuntimeError):
            await h.run('drive')
        self.assertEqual(h.stopped, 1)

    async def test_a_long_task_returns_while_it_keeps_running_and_is_not_stopped(self):
        h = Harness([state('running', latest='working')])
        result = await h.run('drive', timeout=5)
        self.assertEqual(result['status'], 'running')
        self.assertIn('still running', result['note'])
        self.assertEqual(h.stopped, 0)
        self.assertEqual(h.said[-1], ('Still running', True))

    async def test_a_vanished_task_ends_cleanly(self):
        h = Harness([{}])
        result = await h.run('dry_run')
        self.assertEqual(result['status'], 'unknown')


if __name__ == '__main__':
    unittest.main()
