import unittest

from open_webui.utils.computer_use import mcp
from open_webui.utils.computer_use.mcp import TOOL_NAMES, TOOLS, ToolError


class FakeBackend:
    def __init__(self):
        self.calls = []

    async def screen(self):
        return {'text': 'Screenshot 1280x720', 'image_b64': 'AAAA'}

    async def active_window(self):
        return {'active_window': 'Notepad'}

    async def elements(self):
        return {'elements': []}

    async def act(self, tool, action):
        self.calls.append((tool, action))
        if action.get('text') == 'refuse':
            raise ToolError('Refused: sensitive')
        if action.get('text') == 'crash':
            raise RuntimeError('secret internal detail /etc/passwd')
        return {'ok': True}

    async def execute_task(self, goal, mode, model_id, target_app=None):
        self.calls.append(('execute_task', goal, mode, model_id, target_app))
        return {'id': 't1'}

    async def task_status(self, task_id):
        return {'id': task_id, 'status': 'running'}

    async def cancel_task(self, task_id):
        return {'ok': True}


def rpc(method, params=None, id=1):
    message = {'jsonrpc': '2.0', 'method': method}
    if id is not None:
        message['id'] = id
    if params is not None:
        message['params'] = params
    return message


class McpTests(unittest.IsolatedAsyncioTestCase):
    async def test_initialize_and_tool_list(self):
        backend = FakeBackend()
        init = await mcp.handle(rpc('initialize', {'protocolVersion': '2025-03-26'}), backend)
        self.assertEqual(init['result']['serverInfo']['name'], 'zea-computer-use')
        self.assertIn('tools', init['result']['capabilities'])
        listed = (await mcp.handle(rpc('tools/list'), backend))['result']['tools']
        self.assertEqual({t['name'] for t in listed}, TOOL_NAMES)
        for name in (
            'computer_get_screen',
            'computer_get_active_window',
            'computer_click',
            'computer_type',
            'computer_press_key',
            'computer_scroll',
            'computer_move_mouse',
            'computer_get_accessibility_tree',
            'computer_execute_task',
            'computer_get_task_status',
            'computer_cancel_task',
        ):
            self.assertIn(name, TOOL_NAMES)
        for tool in TOOLS:
            self.assertEqual(tool['inputSchema']['type'], 'object')
            self.assertTrue(tool['description'])

    async def test_notifications_get_no_reply_and_ping_works(self):
        self.assertIsNone(await mcp.handle(rpc('notifications/initialized', id=None), FakeBackend()))
        self.assertEqual((await mcp.handle(rpc('ping'), FakeBackend()))['result'], {})

    async def test_screen_returns_text_and_an_image(self):
        reply = await mcp.handle(rpc('tools/call', {'name': 'computer_get_screen', 'arguments': {}}), FakeBackend())
        content = reply['result']['content']
        self.assertFalse(reply['result']['isError'])
        self.assertEqual([c['type'] for c in content], ['text', 'image'])
        self.assertEqual(content[1]['mimeType'], 'image/jpeg')

    async def test_actions_reach_the_backend_with_the_right_shape(self):
        backend = FakeBackend()
        await mcp.handle(rpc('tools/call', {'name': 'computer_click', 'arguments': {'element': 3}}), backend)
        await mcp.handle(rpc('tools/call', {'name': 'computer_type', 'arguments': {'text': 'hi'}}), backend)
        await mcp.handle(rpc('tools/call', {'name': 'computer_press_key', 'arguments': {'keys': ['ctrl+l']}}), backend)
        await mcp.handle(rpc('tools/call', {'name': 'computer_scroll', 'arguments': {'dy': 5}}), backend)
        await mcp.handle(rpc('tools/call', {'name': 'computer_move_mouse', 'arguments': {'x': 1, 'y': 2}}), backend)
        self.assertEqual(
            backend.calls,
            [
                ('computer_click', {'kind': 'click', 'element': 3}),
                ('computer_type', {'kind': 'type', 'text': 'hi'}),
                ('computer_press_key', {'kind': 'key', 'keys': ['ctrl+l']}),
                ('computer_scroll', {'kind': 'scroll', 'dy': 5, 'dx': 0}),
                ('computer_move_mouse', {'kind': 'move', 'x': 1, 'y': 2}),
            ],
        )

    async def test_a_refusal_is_a_tool_error_not_a_protocol_error(self):
        reply = await mcp.handle(
            rpc('tools/call', {'name': 'computer_type', 'arguments': {'text': 'refuse'}}), FakeBackend()
        )
        self.assertTrue(reply['result']['isError'])
        self.assertIn('Refused', reply['result']['content'][0]['text'])
        self.assertNotIn('error', reply)

    async def test_internal_errors_do_not_leak_details(self):
        reply = await mcp.handle(
            rpc('tools/call', {'name': 'computer_type', 'arguments': {'text': 'crash'}}), FakeBackend()
        )
        self.assertTrue(reply['result']['isError'])
        self.assertNotIn('passwd', str(reply))
        self.assertIn('RuntimeError', reply['result']['content'][0]['text'])

    async def test_bad_requests(self):
        backend = FakeBackend()
        self.assertEqual((await mcp.handle(rpc('tools/call', {'name': 'rm_rf'}), backend))['error']['code'], -32602)
        self.assertEqual(
            (await mcp.handle(rpc('tools/call', {'name': 'computer_click', 'arguments': 'x'}), backend))['error'][
                'code'
            ],
            -32602,
        )
        self.assertEqual((await mcp.handle(rpc('nope'), backend))['error']['code'], -32601)
        self.assertEqual((await mcp.handle({'method': 'ping'}, backend))['error']['code'], -32600)
        self.assertEqual((await mcp.handle('text', backend))['error']['code'], -32600)
        self.assertEqual(mcp.handle_error()['error']['code'], -32700)

    async def test_task_tools(self):
        backend = FakeBackend()
        started = await mcp.handle(
            rpc(
                'tools/call', {'name': 'computer_execute_task', 'arguments': {'goal': 'open notepad', 'mode': 'drive'}}
            ),
            backend,
        )
        self.assertIn('t1', started['result']['content'][0]['text'])
        self.assertEqual(backend.calls[-1], ('execute_task', 'open notepad', 'drive', None, None))
        for name in ('computer_get_task_status', 'computer_cancel_task'):
            reply = await mcp.handle(rpc('tools/call', {'name': name, 'arguments': {'task_id': 't1'}}), backend)
            self.assertFalse(reply['result']['isError'])


if __name__ == '__main__':
    unittest.main()
