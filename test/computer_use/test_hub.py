import asyncio
import time
import unittest

from open_webui.utils.computer_use import hub as hub_module
from open_webui.utils.computer_use.hub import ActiveRun, AgentConnection, AgentGone, Hub, RemoteAgent


class FakeSocket:
    def __init__(self):
        self.sent = []

    async def send_json(self, message):
        self.sent.append(message)


class FakeRunner:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


class PairingTests(unittest.TestCase):
    def test_code_format_and_single_use(self):
        hub = Hub()
        code = hub.new_pairing('u1')
        self.assertRegex(code, r'^[A-Z2-9]{4}-[A-Z2-9]{4}$')
        self.assertNotRegex(code, r'[01OIL]')
        self.assertEqual(hub.claim(code), 'u1')
        self.assertIsNone(hub.claim(code), 'a code must work only once')

    def test_claim_is_case_and_space_tolerant_but_rejects_garbage(self):
        hub = Hub()
        code = hub.new_pairing('u1')
        self.assertEqual(hub.claim(' ' + code.lower() + ' '), 'u1')
        for bad in (None, '', 'AAAA-BBBB', 123):
            self.assertIsNone(hub.claim(bad))

    def test_codes_expire(self):
        hub = Hub()
        code = hub.new_pairing('u1')
        hub.pairings[code] = ('u1', time.time() - 1)
        self.assertIsNone(hub.claim(code))

    def test_limit_per_user_and_codes_are_unique(self):
        hub = Hub()
        codes = {hub.new_pairing('u1') for _ in range(hub_module.MAX_PAIRINGS_PER_USER)}
        self.assertEqual(len(codes), hub_module.MAX_PAIRINGS_PER_USER)
        with self.assertRaises(ValueError):
            hub.new_pairing('u1')
        self.assertTrue(hub.new_pairing('u2'))


class ConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_call_round_trip_and_error_paths(self):
        ws = FakeSocket()
        connection = AgentConnection(ws, 'u1', {})
        task = asyncio.create_task(connection.call({'cmd': 'observe'}))
        await asyncio.sleep(0.01)
        message = ws.sent[0]
        self.assertEqual((message['type'], message['cmd']), ('cmd', 'observe'))
        connection.reply({'id': message['id'], 'ok': True, 'observation': {'width': 1}})
        self.assertEqual((await task)['observation'], {'width': 1})
        self.assertEqual(connection.pending, {})

    async def test_unanswered_call_times_out_and_closed_connection_refuses(self):
        connection = AgentConnection(FakeSocket(), 'u1', {})
        with self.assertRaises(AgentGone):
            await connection.call({'cmd': 'observe'}, timeout=0.05)
        connection.close()
        with self.assertRaises(AgentGone):
            await connection.call({'cmd': 'observe'})

    async def test_disconnect_fails_a_call_in_flight(self):
        connection = AgentConnection(FakeSocket(), 'u1', {})
        task = asyncio.create_task(connection.call({'cmd': 'observe'}))
        await asyncio.sleep(0.01)
        connection.close()
        with self.assertRaises(AgentGone):
            await task

    async def test_a_reply_for_another_call_is_ignored(self):
        connection = AgentConnection(FakeSocket(), 'u1', {})
        connection.reply({'id': 'nope', 'ok': True})
        self.assertEqual(connection.pending, {})

    async def test_losing_the_agent_stops_the_running_task(self):
        hub = Hub()
        connection = AgentConnection(FakeSocket(), 'u1', {})
        hub.attach(connection)
        runner = FakeRunner()
        hub.runs['u1'] = ActiveRun('t1', runner)
        hub.detach(connection)
        self.assertTrue(runner.stopped)
        self.assertIsNone(hub.agent_for('u1'))

    async def test_a_finished_task_is_not_stopped_again(self):
        hub = Hub()
        connection = AgentConnection(FakeSocket(), 'u1', {})
        hub.attach(connection)
        runner = FakeRunner()
        run = hub.runs['u1'] = ActiveRun('t1', runner)
        run.finished = True
        hub.detach(connection)
        self.assertFalse(runner.stopped)

    async def test_reconnect_replaces_the_old_connection_and_users_are_isolated(self):
        hub = Hub()
        first, second, other = (AgentConnection(FakeSocket(), uid, {}) for uid in ('u1', 'u1', 'u2'))
        hub.attach(first)
        hub.attach(other)
        hub.attach(second)
        self.assertTrue(first.closed)
        self.assertIs(hub.agent_for('u1'), second)
        self.assertIs(hub.agent_for('u2'), other)
        self.assertIsNone(hub.agent_for('u3'))

    async def test_remote_agent_sends_the_mode_and_target_window(self):
        ws = FakeSocket()
        connection = AgentConnection(ws, 'u1', {})
        remote = RemoteAgent(connection, 'background', 'Notepad')

        async def answer():
            await asyncio.sleep(0.01)
            connection.reply({'id': ws.sent[-1]['id'], 'ok': True, 'observation': {'width': 1}})

        asyncio.create_task(answer())
        await remote.observe()
        self.assertEqual((ws.sent[-1]['mode'], ws.sent[-1]['target']), ('background', 'Notepad'))

        async def act_reply():
            await asyncio.sleep(0.01)
            connection.reply({'id': ws.sent[-1]['id'], 'ok': True})

        asyncio.create_task(act_reply())
        await remote.execute({'kind': 'click', 'element': 2}, (100, 100))
        self.assertEqual((ws.sent[-1]['mode'], ws.sent[-1]['target']), ('background', 'Notepad'))
        # with no target the field is simply absent
        plain = RemoteAgent(connection)
        asyncio.create_task(answer())
        await plain.observe()
        self.assertNotIn('target', ws.sent[-1])

    async def test_remote_agent_maps_replies(self):
        ws = FakeSocket()
        connection = AgentConnection(ws, 'u1', {})
        remote = RemoteAgent(connection)

        async def answer():
            await asyncio.sleep(0.01)
            connection.reply({'id': ws.sent[-1]['id'], 'ok': False, 'error': 'no display'})

        asyncio.create_task(answer())
        with self.assertRaises(AgentGone):
            await remote.observe()

        async def act_reply():
            await asyncio.sleep(0.01)
            connection.reply({'id': ws.sent[-1]['id'], 'ok': True, 'takeover': None, 'junk': 1})

        asyncio.create_task(act_reply())
        result = await remote.execute({'kind': 'click', 'x': 1, 'y': 2}, (1280, 720))
        self.assertEqual(result, {'ok': True, 'error': None, 'takeover': None})
        self.assertEqual(ws.sent[-1]['space'], [1280, 720])


if __name__ == '__main__':
    unittest.main()
