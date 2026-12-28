import importlib.util
import json
import pathlib
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'backend' / 'open_webui' / 'static' / 'zea-agent' / 'zea_mcp_stdio.py'
spec = importlib.util.spec_from_file_location('zea_mcp_stdio_under_test', BRIDGE)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class Handler(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode()
        Handler.seen.append((self.path, self.headers.get('Authorization'), body))
        if self.headers.get('Authorization') != 'Bearer good-key':
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"detail": "Not authenticated"}')
            return
        message = json.loads(body)
        if 'id' not in message:
            self.send_response(202)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(
            json.dumps({'jsonrpc': '2.0', 'id': message['id'], 'result': {'echo': message['method']}}).encode()
        )


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), Handler)
        cls.url = f'http://127.0.0.1:{cls.server.server_port}' + bridge.ENDPOINT
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        Handler.seen.clear()

    def test_a_request_is_forwarded_with_the_bearer_key_and_the_reply_comes_back(self):
        reply = bridge.forward('{"jsonrpc":"2.0","id":7,"method":"tools/list"}', self.url, 'good-key')
        self.assertEqual(json.loads(reply)['result'], {'echo': 'tools/list'})
        self.assertEqual(Handler.seen[0][0], '/api/v1/computer-use/mcp')
        self.assertEqual(Handler.seen[0][1], 'Bearer good-key')

    def test_notifications_get_no_reply(self):
        self.assertIsNone(
            bridge.forward('{"jsonrpc":"2.0","method":"notifications/initialized"}', self.url, 'good-key')
        )

    def test_a_wrong_key_is_reported_as_a_protocol_error_not_a_crash(self):
        reply = json.loads(bridge.forward('{"jsonrpc":"2.0","id":3,"method":"ping"}', self.url, 'bad-key'))
        self.assertEqual(reply['id'], 3)
        self.assertIn('API key was not accepted', reply['error']['message'])

    def test_garbage_input_gets_a_parse_error(self):
        self.assertEqual(json.loads(bridge.forward('not json', self.url, 'good-key'))['error']['code'], -32700)

    def test_an_unreachable_server_is_reported_for_requests_and_silent_for_notifications(self):
        dead = 'http://127.0.0.1:1' + bridge.ENDPOINT
        reply = json.loads(bridge.forward('{"jsonrpc":"2.0","id":1,"method":"ping"}', dead, 'k'))
        self.assertIn('Could not reach Zea', reply['error']['message'])
        self.assertIsNone(bridge.forward('{"jsonrpc":"2.0","method":"notifications/x"}', dead, 'k'))

    def test_the_key_is_never_a_command_line_option(self):
        source = BRIDGE.read_text()
        self.assertIn("os.environ.get('ZEA_API_KEY'", source)
        self.assertNotIn("add_argument('--key'", source)
        self.assertNotIn("add_argument('--api-key'", source)


if __name__ == '__main__':
    unittest.main()
