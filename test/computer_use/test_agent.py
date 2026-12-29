import importlib.util
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
AGENT = ROOT / 'backend' / 'open_webui' / 'static' / 'zea-agent' / 'zea_agent.py'


def load_agent():
    spec = importlib.util.spec_from_file_location('zea_agent_under_test', AGENT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


agent = load_agent()


class DoublePressTests(unittest.TestCase):
    def feed_sequence(self, events):
        detector = agent.DoublePress(1.0)
        return [detector.feed(down, now) for down, now in events]

    def test_two_presses_within_a_second_trigger(self):
        result = self.feed_sequence([(True, 0.0), (False, 0.05), (True, 0.4), (False, 0.45)])
        self.assertEqual(result, [False, False, True, False])

    def test_slow_second_press_does_not_trigger(self):
        self.assertNotIn(True, self.feed_sequence([(True, 0.0), (False, 0.1), (True, 1.6), (False, 1.7)]))

    def test_holding_the_key_is_one_press(self):
        self.assertNotIn(True, self.feed_sequence([(True, 0.0), (True, 0.1), (True, 0.2), (True, 0.5)]))

    def test_three_quick_presses_trigger_once_then_start_over(self):
        events = [(True, 0.0), (False, 0.05), (True, 0.2), (False, 0.25), (True, 0.4), (False, 0.45)]
        self.assertEqual(self.feed_sequence(events), [False, False, True, False, False, False])


class LiveViewTests(unittest.TestCase):
    def test_a_still_screen_sends_only_a_slow_heartbeat(self):
        self.assertFalse(agent.should_send_frame(0.0, 0.5))
        self.assertFalse(agent.should_send_frame(0.001, 1.9))
        self.assertTrue(agent.should_send_frame(0.0, 2.0), 'a heartbeat shows the viewer it is still live')

    def test_a_changed_screen_is_sent_at_once(self):
        self.assertTrue(agent.should_send_frame(0.2, 0.1))
        self.assertTrue(agent.should_send_frame(1.0, 0.0), 'the first frame is always a full change')

    def test_the_stream_is_small_and_light(self):
        self.assertLessEqual(agent.STREAM_WIDTH, 1280)
        self.assertLessEqual(agent.STREAM_QUALITY, 70)


class OverlayMappingTests(unittest.TestCase):
    class Screen:
        left, top, width, height = 0, 0, 1920, 1080
        region = None

        def _real(self, x, y, space):
            sw, sh = space
            left, top, width, height = self.region or (self.left, self.top, self.width, self.height)
            return left + round(x * width / sw), top + round(y * height / sh)

    def test_screenshot_pixels_become_screen_pixels(self):
        placed = agent.overlay_items_for_screen(
            self.Screen(), [{'x': 640, 'y': 360, 'n': 2, 'text': 'Here'}], (1280, 720)
        )
        self.assertEqual(placed, [{'x': 960, 'y': 540, 'n': 2, 'text': 'Here', 'shape': 'ring'}])

    def test_a_box_maps_both_corners_and_an_arrow_keeps_its_shape(self):
        placed = agent.overlay_items_for_screen(
            self.Screen(),
            [
                {'x': 100, 'y': 100, 'x2': 640, 'y2': 360, 'shape': 'box'},
                {'x': 10, 'y': 10, 'shape': 'arrow'},
                {'x': 10, 'y': 10, 'shape': 'box'},  # no far corner: drawn as a ring
            ],
            (1280, 720),
        )
        self.assertEqual((placed[0]['shape'], placed[0]['x2'], placed[0]['y2']), ('box', 960, 540))
        self.assertEqual(placed[1]['shape'], 'arrow')
        self.assertEqual(placed[2]['shape'], 'ring')

    def test_a_chosen_window_maps_into_its_own_rectangle(self):
        screen = self.Screen()
        screen.region = (400, 200, 800, 400)  # the window sits at (400,200), 800x400
        placed = agent.overlay_items_for_screen(screen, [{'x': 400, 'y': 200}], (800, 400))
        self.assertEqual((placed[0]['x'], placed[0]['y']), (800, 400))

    def test_a_second_monitor_offset_is_subtracted(self):
        screen = self.Screen()
        screen.left, screen.top = 100, 50
        placed = agent.overlay_items_for_screen(screen, [{'x': 0, 'y': 0}], (1920, 1080))
        self.assertEqual((placed[0]['x'], placed[0]['y']), (0, 0))

    def test_junk_is_skipped_and_long_text_is_cut(self):
        items = [{'x': 'a', 'y': 1}, {'y': 5}, None, {'x': 1, 'y': 1, 'text': 'z' * 500, 'n': 'seven'}]
        placed = agent.overlay_items_for_screen(self.Screen(), [i for i in items if isinstance(i, dict)], (1920, 1080))
        self.assertEqual(len(placed), 1)
        self.assertEqual(len(placed[0]['text']), 80)
        self.assertIsNone(placed[0]['n'])

    def test_no_more_than_twelve_marks_at_once(self):
        placed = agent.overlay_items_for_screen(self.Screen(), [{'x': i, 'y': i} for i in range(40)], (1920, 1080))
        self.assertEqual(len(placed), 12)


class ReadBackTests(unittest.TestCase):
    def test_line_ending_differences_are_not_a_failure(self):
        self.assertTrue(agent.texts_match('a\r\nb', 'a\nb', 'b'))
        self.assertTrue(agent.texts_match('Dear Sir,\r\n\r\nThanks\r\n', 'Dear Sir,\n\nThanks', 'Thanks'))
        self.assertTrue(agent.texts_match('old notes\rnew text  ', 'old notes\nnew text', 'new text'))

    def test_the_typed_text_at_the_end_is_enough_when_the_app_reformats_the_rest(self):
        self.assertTrue(agent.texts_match('Notes (reformatted)\nHello', 'Notes\nHello', 'Hello'))

    def test_text_that_did_not_arrive_is_still_a_failure(self):
        self.assertFalse(agent.texts_match('old notes', 'old notes\nHello', 'Hello'))
        self.assertFalse(agent.texts_match('', 'Hello', 'Hello'))
        self.assertFalse(agent.texts_match('Hello wor', 'Hello world', 'Hello world'))
        self.assertFalse(agent.texts_match('something else entirely', 'a\nb', 'b'))
        self.assertFalse(agent.texts_match('x', 'y', ''))


class ConsentTests(unittest.TestCase):
    def test_consent_is_needed_once_per_server_and_remembered(self):
        with (
            tempfile.TemporaryDirectory() as home,
            mock.patch.object(pathlib.Path, 'home', return_value=pathlib.Path(home)),
        ):
            with self.assertRaises(SystemExit):
                with mock.patch('sys.stdin', None):
                    agent.ensure_consent('http://localhost:3000', False)
            agent.ensure_consent('http://localhost:3000', True)
            saved = json.loads((pathlib.Path(home) / '.zea-agent' / 'consent.json').read_text())
            self.assertEqual(saved['servers'], ['http://localhost:3000'])
            agent.ensure_consent('http://localhost:3000', False)  # remembered: no prompt, no error
            with self.assertRaises(SystemExit):
                with mock.patch('sys.stdin', None):
                    agent.ensure_consent('http://other.example', False)

    def test_typing_anything_but_yes_declines(self):
        with (
            tempfile.TemporaryDirectory() as home,
            mock.patch.object(pathlib.Path, 'home', return_value=pathlib.Path(home)),
        ):
            tty = mock.Mock()
            tty.isatty.return_value = True
            with mock.patch('sys.stdin', tty), mock.patch('builtins.input', return_value='no'):
                with self.assertRaises(SystemExit):
                    agent.ensure_consent('http://localhost:3000', False)
            self.assertFalse((pathlib.Path(home) / '.zea-agent' / 'consent.json').exists())
            with mock.patch('sys.stdin', tty), mock.patch('builtins.input', return_value=' yes '):
                agent.ensure_consent('http://localhost:3000', False)
            self.assertTrue((pathlib.Path(home) / '.zea-agent' / 'consent.json').exists())


@unittest.skipUnless(
    importlib.util.find_spec('mss') and importlib.util.find_spec('pyautogui'), 'needs mss and pyautogui'
)
class DesktopRuleTests(unittest.TestCase):
    """Rules that must hold without touching a real screen: the mouse and windows are replaced by fakes."""

    def setUp(self):
        class FakeMouse:
            FailSafeException = type('FailSafe', (Exception,), {})

            def __init__(self):
                self.calls, self.pos = [], (500, 500)

            def position(self):
                return self.pos

            def click(self, x, y, **kwargs):
                self.calls.append(('click', x, y))
                self.pos = (x, y)

            def moveTo(self, x, y, **kwargs):
                self.pos = (x, y)

            def hotkey(self, *keys):
                self.calls.append(('hotkey', keys))

            def press(self, key):
                self.calls.append(('press', key))

            def write(self, text, **kwargs):
                self.calls.append(('write', text))

        self.desktop = agent.Desktop()
        self.desktop.pg = FakeMouse()

    def test_escape_twice_stops_every_further_action(self):
        self.desktop.abort = True
        result = self.desktop.act({'kind': 'click', 'x': 1, 'y': 1}, (1280, 720))
        self.assertEqual((result['ok'], result.get('takeover')), (False, True))
        self.assertEqual(self.desktop.pg.calls, [])

    def test_unknown_actions_are_refused(self):
        self.assertFalse(self.desktop.act({'kind': 'shell'}, (1, 1))['ok'])

    def test_background_mode_never_touches_the_mouse_or_keyboard(self):
        for action in (
            {'kind': 'key', 'keys': ['ctrl+l']},
            {'kind': 'scroll', 'dy': 3},
            {'kind': 'click', 'x': 5, 'y': 5},
            {'kind': 'open_app', 'name': 'notepad'},
        ):
            with self.subTest(kind=action['kind']):
                result = self.desktop.act(action, (1280, 720), 'background', 'Notepad')
                self.assertFalse(result['ok'])
        self.assertEqual(self.desktop.pg.calls, [])

    def test_background_actions_need_a_known_element(self):
        result = self.desktop.act({'kind': 'click', 'element': 9}, (1, 1), 'background', 'Notepad')
        self.assertIn('stale_target', result['error'])

    def test_background_ignores_user_mouse_movement(self):
        # In Background mode the user keeps working: moving the mouse must not stop the agent.
        self.desktop.expected = (10, 10)
        self.desktop.pg.pos = (900, 900)
        result = self.desktop.act({'kind': 'wait', 'seconds': 0.01}, (1, 1), 'background', 'Notepad')
        self.assertTrue(result['ok'])

    def test_private_mode_refuses_leaving_the_chosen_app(self):
        with mock.patch.object(self.desktop, 'find_window', return_value=1234):
            for action in (
                {'kind': 'open_app', 'name': 'calc'},
                {'kind': 'focus_window', 'title': 'Other'},
                {'kind': 'key', 'keys': ['win+r']},
                {'kind': 'key', 'keys': ['alt+tab']},
                {'kind': 'key', 'keys': ['ctrl+alt+delete']},
            ):
                with self.subTest(kind=action['kind'], keys=action.get('keys')):
                    result = self.desktop.act(action, (1280, 720), 'drive', 'Notepad')
                    self.assertFalse(result['ok'])
                    self.assertIn('private_refused', result['error'])
        self.assertEqual(self.desktop.pg.calls, [])

    def test_private_mode_refuses_when_the_window_is_gone(self):
        with mock.patch.object(self.desktop, 'find_window', return_value=None):
            result = self.desktop.act({'kind': 'click', 'x': 1, 'y': 1}, (1280, 720), 'drive', 'Notepad')
        self.assertIn('off_target_window', result['error'])
        self.assertEqual(self.desktop.pg.calls, [])

    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_background_opens_a_common_app_that_is_not_open_and_nothing_else(self):
        launched = []
        sequence = iter([None, None, 777])  # not found twice, then the new window appears
        with (
            mock.patch.object(agent.subprocess, 'Popen', side_effect=lambda cmd, **kw: launched.append(cmd)),
            mock.patch.object(self.desktop, 'find_window', side_effect=lambda title: next(sequence, 777)),
            mock.patch.object(agent.time, 'sleep'),
        ):
            hwnd = self.desktop._open_for_background('notepad')
        self.assertEqual(hwnd, 777)
        self.assertEqual(launched, [['cmd', '/c', 'start', '', 'notepad.exe']])

    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_background_never_launches_anything_outside_the_built_in_list(self):
        with (
            mock.patch.object(agent.subprocess, 'Popen') as popen,
            mock.patch.object(self.desktop, 'find_window', return_value=None),
        ):
            for name in (
                'Spotify',
                'powershell',
                'cmd /c calc',
                'notepad && calc',
                '',
                'C:\\Windows\\System32\\cmd.exe',
            ):
                self.assertIsNone(self.desktop._open_for_background(name), name)
        popen.assert_not_called()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_only_background_mode_opens_apps(self):
        with (
            mock.patch.object(agent.subprocess, 'Popen') as popen,
            mock.patch.object(self.desktop, 'find_window', return_value=None),
        ):
            for mode in ('drive', 'dry_run', 'guide'):
                with self.assertRaises(RuntimeError):
                    self.desktop.observe(mode, 'notepad')
        popen.assert_not_called()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_a_window_that_never_appears_gives_up_and_says_so(self):
        with (
            mock.patch.object(agent.subprocess, 'Popen') as popen,
            mock.patch.object(self.desktop, 'find_window', return_value=None),
        ):
            self.assertIsNone(self.desktop._open_for_background('notepad', wait=0))
            with mock.patch.object(self.desktop, '_open_for_background', return_value=None):
                with self.assertRaises(RuntimeError) as ctx:
                    self.desktop.observe('background', 'notepad')
        popen.assert_called_once()  # it did try to open it once
        self.assertIn('No open window has "notepad"', str(ctx.exception))

    def test_coordinates_map_into_the_chosen_window_not_the_whole_screen(self):
        self.desktop.region = (200, 100, 800, 400)
        self.assertEqual(self.desktop._real(0, 0, (800, 400)), (200, 100))
        self.assertEqual(self.desktop._real(400, 200, (800, 400)), (600, 300))
        self.desktop.region = None
        self.assertEqual(
            self.desktop._real(0, 0, (self.desktop.width, self.desktop.height)), (self.desktop.left, self.desktop.top)
        )


if __name__ == '__main__':
    unittest.main()
