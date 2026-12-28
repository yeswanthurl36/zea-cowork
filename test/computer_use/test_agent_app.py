import importlib.util
import pathlib
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import quote

AGENT_DIR = pathlib.Path(__file__).resolve().parents[2] / 'backend' / 'open_webui' / 'static' / 'zea-agent'
sys.path.insert(0, str(AGENT_DIR))
spec = importlib.util.spec_from_file_location('zea_agent_app_under_test', AGENT_DIR / 'zea_agent_app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def link(server, code='ABCD-EFGH', extra=''):
    return f'zea-agent://pair?server={quote(server, safe="")}&code={code}{extra}'


class ServerRuleTests(unittest.TestCase):
    def test_allowed_places(self):
        for server in (
            'https://zea.example.com',
            'https://zea.example.com:8443',
            'http://localhost:3000',
            'http://127.0.0.1:3000',
            'http://192.168.1.20:3000',
            'http://10.0.0.5',
        ):
            with self.subTest(server=server):
                self.assertTrue(app.server_allowed(server))

    def test_refused_places(self):
        for server in (
            'http://zea.example.com',  # plain http to the internet
            'http://8.8.8.8:3000',
            'ftp://zea.example.com',
            'javascript:alert(1)',
            'https://user:pass@zea.example.com',
            'http://localhost@evil.example.com',  # the real host is evil.example.com
            'http://127.0.0.1.evil.example.com',
            'https://',
            '',
            'zea.example.com',
        ):
            with self.subTest(server=server):
                self.assertFalse(app.server_allowed(server))


class LinkTests(unittest.TestCase):
    def test_a_good_link(self):
        parsed = app.parse_pair_uri(link('http://127.0.0.1:3000', extra='&name=My%20PC'))
        self.assertEqual(parsed, {'server': 'http://127.0.0.1:3000', 'code': 'ABCD-EFGH', 'name': 'My PC'})

    def test_code_is_normalised_and_the_server_is_reduced_to_its_origin(self):
        parsed = app.parse_pair_uri(link('https://zea.example.com/some/path?x=1', code='abcd-efgh'))
        self.assertEqual((parsed['server'], parsed['code']), ('https://zea.example.com', 'ABCD-EFGH'))

    def test_bad_links_are_ignored(self):
        for uri in (
            'http://127.0.0.1:3000/?code=ABCD-EFGH',  # not our scheme
            'zea-agent://other?server=http%3A%2F%2F127.0.0.1&code=ABCD-EFGH',
            link('http://evil.example.com'),
            link('http://127.0.0.1:3000', code='ABCDEFGH'),
            link('http://127.0.0.1:3000', code='ABCD-EFG0'),  # 0 and O/1/I/L never appear in real codes
            link('http://127.0.0.1:3000', code=''),
            'zea-agent://pair',
            'zea-agent://pair?server=',
            'not a link',
            '',
        ):
            with self.subTest(uri=uri):
                self.assertIsNone(app.parse_pair_uri(uri))

    def test_a_very_long_name_is_cut(self):
        parsed = app.parse_pair_uri(link('http://127.0.0.1:3000', extra='&name=' + 'x' * 500))
        self.assertEqual(len(parsed['name']), 100)


class DownloadPairingTests(unittest.TestCase):
    def test_the_code_is_read_from_the_address_the_app_was_downloaded_from(self):
        urls = [
            'http://127.0.0.1:3000/computer-use',
            'http://127.0.0.1:3000/api/v1/computer-use/agent/download?code=abcd-efgh',
        ]
        parsed = app.pairing_from_download_urls(urls)
        self.assertEqual((parsed['server'], parsed['code']), ('http://127.0.0.1:3000', 'ABCD-EFGH'))

    def test_downloads_from_elsewhere_do_not_start_a_connection(self):
        for urls in (
            [],
            ['https://github.com/org/repo/releases/download/zea-agent-latest/ZeaAgent.exe'],
            ['https://zea.example.com/api/v1/computer-use/agent/download'],  # no code
            ['https://zea.example.com/api/v1/computer-use/agent/download?code=ABCDEFGH'],  # malformed
            ['https://zea.example.com/other/path?code=ABCD-EFGH'],
            ['http://evil.example.com/api/v1/computer-use/agent/download?code=ABCD-EFGH'],  # plain http to the internet
            ['not a url'],
        ):
            with self.subTest(urls=urls):
                self.assertIsNone(app.pairing_from_download_urls(urls))

    def test_reading_a_files_download_record(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = pathlib.Path(folder) / 'ZeaAgent.exe'
            exe.write_bytes(b'MZ')
            self.assertEqual(app.download_origin_urls(str(exe)), [], 'a file with no record has no addresses')
            if sys.platform == 'win32':
                record = '[ZoneTransfer]\r\nZoneId=3\r\nReferrerUrl=http://127.0.0.1:3000/computer-use\r\nHostUrl=http://127.0.0.1:3000/api/v1/computer-use/agent/download?code=ABCD-EFGH\r\n'
                with open(f'{exe}:Zone.Identifier', 'w') as stream:
                    stream.write(record)
                urls = app.download_origin_urls(str(exe))
                self.assertEqual(len(urls), 2)
                self.assertEqual(app.pairing_from_download_urls(urls)['code'], 'ABCD-EFGH')


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        base = pathlib.Path(self.folder.name)
        self.patches = [
            mock.patch.object(app, 'HOME', base),
            mock.patch.object(app, 'STORE', base / 'device.json'),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.folder.cleanup()

    def test_a_paired_computer_is_remembered_and_can_be_forgotten(self):
        self.assertIsNone(app.saved_target())
        app.save_device('http://127.0.0.1:3000', 'My PC', 'zad_token')
        self.assertEqual(app.saved_target(), {'server': 'http://127.0.0.1:3000', 'name': 'My PC', 'token': 'zad_token'})
        app.forget_device()
        self.assertIsNone(app.saved_target())

    def test_a_stored_server_that_is_no_longer_allowed_is_not_used(self):
        app.save_device('http://evil.example.com', 'My PC', 'zad_token')
        self.assertIsNone(app.saved_target(), 'a tampered store must not make the app connect to an unsafe place')

    def test_damaged_files_are_survivable(self):
        app.STORE.write_text('{not json')
        self.assertIsNone(app.saved_target())
        app.save_device('https://zea.example.com', 'PC', 'zad_x')
        self.assertIsNotNone(app.saved_target())

    def test_forgetting_one_server_keeps_the_others(self):
        app.save_device('https://a.example.com', 'A', 'zad_a')
        app.save_device('https://b.example.com', 'B', 'zad_b')
        app.forget_device('https://b.example.com')
        self.assertEqual(app.saved_target()['server'], 'https://a.example.com') if app.load_store().get(
            'last_server'
        ) == 'https://a.example.com' else self.assertIsNone(app.saved_target())
        self.assertNotIn('https://b.example.com', app.load_store()['devices'])


class WindowsGlueTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_the_launch_command_quotes_paths(self):
        command = app.launch_command()
        self.assertTrue(command.startswith('"'))
        self.assertIn('zea_agent_app.py', command)


if __name__ == '__main__':
    unittest.main()
