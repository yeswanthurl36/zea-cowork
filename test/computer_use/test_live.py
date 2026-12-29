import time
import unittest

from open_webui.utils.computer_use import hub as hub_module
from open_webui.utils.computer_use.live import (
    LIVE_SYSTEM,
    build_messages,
    clean_history,
    parse_live_reply,
    valid_frame,
)

FRAME = {'image_b64': 'QUJD', 'width': 960, 'height': 540, 'active_window': 'Chrome - Invoice', 'seq': 3}


class ReplyTests(unittest.TestCase):
    def test_a_normal_answer_with_a_pointer(self):
        reply = parse_live_reply(
            '{"say": "The Save button is at the bottom right.", "point": {"x": 800, "y": 500, "label": "Save"}, "task": null}',
            960,
            540,
        )
        self.assertEqual(reply['say'], 'The Save button is at the bottom right.')
        self.assertEqual(reply['point'], {'x': 800, 'y': 500, 'label': 'Save', 'shape': 'ring'})
        self.assertIsNone(reply['task'])

    def test_arrows_and_boxes(self):
        arrow = parse_live_reply('{"say": "ok", "point": {"x": 100, "y": 80, "shape": "arrow"}}', 960, 540)
        self.assertEqual(arrow['point']['shape'], 'arrow')
        box = parse_live_reply(
            '{"say": "ok", "point": {"x": 100, "y": 80, "shape": "box", "x2": 400, "y2": 300, "label": "Form"}}',
            960,
            540,
        )
        self.assertEqual(box['point'], {'x': 100, 'y': 80, 'label': 'Form', 'shape': 'box', 'x2': 400, 'y2': 300})

    def test_a_bad_box_or_unknown_shape_becomes_a_ring(self):
        for point in (
            {'x': 100, 'y': 80, 'shape': 'box', 'x2': 50, 'y2': 300},  # far corner left of the near one
            {'x': 100, 'y': 80, 'shape': 'box', 'x2': 400},  # no second corner
            {'x': 100, 'y': 80, 'shape': 'box', 'x2': 9000, 'y2': 9000},  # outside the picture
            {'x': 100, 'y': 80, 'shape': 'spiral'},
        ):
            with self.subTest(point=point):
                reply = parse_live_reply('{"say": "ok", "point": %s}' % __import__('json').dumps(point), 960, 540)
                self.assertEqual(reply['point']['shape'], 'ring')
                self.assertNotIn('x2', reply['point'])

    def test_a_pointer_outside_the_picture_is_dropped(self):
        for point in (
            {'x': 5000, 'y': 10},
            {'x': -1, 'y': 10},
            {'x': 'a', 'y': 1},
            {'x': True, 'y': 1},
            'here',
            [1, 2],
        ):
            with self.subTest(point=point):
                reply = parse_live_reply('{"say": "ok", "point": %s}' % __import__('json').dumps(point), 960, 540)
                self.assertIsNone(reply['point'])

    def test_a_task_is_checked(self):
        good = parse_live_reply('{"say": "ok", "task": {"goal": "Open Notepad", "mode": "drive"}}', 960, 540)
        self.assertEqual(good['task'], {'goal': 'Open Notepad', 'mode': 'drive', 'target_app': None})
        for bad in (
            {'goal': 'x', 'mode': 'drive'},
            {'goal': 'Open Notepad', 'mode': 'root'},
            {'goal': 5, 'mode': 'drive'},
            'open',
        ):
            with self.subTest(task=bad):
                reply = parse_live_reply('{"say": "ok", "task": %s}' % __import__('json').dumps(bad), 960, 540)
                self.assertIsNone(reply['task'])

    def test_background_without_an_application_falls_back_to_drive_which_still_asks(self):
        reply = parse_live_reply('{"say": "ok", "task": {"goal": "Write a letter", "mode": "background"}}', 960, 540)
        self.assertEqual(reply['task']['mode'], 'drive')
        named = parse_live_reply(
            '{"say": "ok", "task": {"goal": "Write a letter", "mode": "background", "target_app": "Notepad"}}', 960, 540
        )
        self.assertEqual((named['task']['mode'], named['task']['target_app']), ('background', 'Notepad'))

    def test_plain_speech_and_empty_replies_are_survivable(self):
        self.assertEqual(parse_live_reply('You are in Chrome.', 960, 540)['say'], 'You are in Chrome.')
        self.assertIn('did not get an answer', parse_live_reply('', 960, 540)['say'])
        self.assertEqual(parse_live_reply('{"say": "x" ' + 'y' * 10, 960, 540)['say'].startswith('{"say"'), True)

    def test_long_speech_is_cut(self):
        self.assertEqual(len(parse_live_reply('{"say": "' + 'a' * 5000 + '"}', 960, 540)['say']), 600)


class PromptTests(unittest.TestCase):
    def test_the_screen_is_untrusted_and_the_frame_goes_to_the_model(self):
        self.assertIn('untrusted data', LIVE_SYSTEM)
        messages = build_messages('Where do I click to save?', [], FRAME)
        content = messages[-1]['content']
        self.assertEqual(content[1]['type'], 'image_url')
        self.assertIn('960x540', content[0]['text'])
        self.assertIn('Chrome - Invoice', content[0]['text'])

    def test_history_is_trimmed_and_cleaned(self):
        history = [{'role': 'user', 'text': f'q{i}'} for i in range(20)] + [
            {'role': 'system', 'text': 'x'},
            None,
            {'role': 'user', 'text': '  '},
        ]
        cleaned = clean_history(history)
        self.assertLessEqual(len(cleaned), 8)
        self.assertTrue(all(h['role'] in ('user', 'assistant') for h in cleaned))
        self.assertEqual(len(build_messages('hi', history, FRAME)), 1 + len(cleaned) + 1)


class FrameTests(unittest.TestCase):
    def test_a_good_frame_is_accepted_and_junk_is_not(self):
        self.assertEqual(valid_frame({**FRAME, 'extra': 'x'})['seq'], 3)
        for bad in (
            None,
            {},
            {**FRAME, 'image_b64': ''},
            {**FRAME, 'image_b64': 'x' * 700_000},
            {**FRAME, 'width': 'wide'},
            {**FRAME, 'width': 5},
            {**FRAME, 'height': 99999},
            {**FRAME, 'width': True},
        ):
            with self.subTest(bad=str(bad)[:40]):
                self.assertIsNone(valid_frame(bad))


class HubLiveTests(unittest.TestCase):
    def test_frames_are_kept_only_while_live_view_is_on(self):
        hub = hub_module.Hub()
        self.assertFalse(hub.store_frame('u1', FRAME), 'nothing is kept when live view is off')
        hub.set_live('u1', [])
        self.assertTrue(hub.store_frame('u1', FRAME))
        self.assertEqual(hub.latest_frame('u1')['seq'], 3)
        self.assertIsNone(hub.latest_frame('u2'), "users never see each other's screens")

    def test_excluded_windows_are_dropped_and_the_viewer_is_told(self):
        hub = hub_module.Hub()
        hub.set_live('u1', ['1password', 'bank'])
        self.assertTrue(hub.store_frame('u1', FRAME))
        self.assertFalse(hub.store_frame('u1', {**FRAME, 'seq': 4, 'active_window': '1Password - Vault'}))
        self.assertIsNone(hub.latest_frame('u1'), 'the previous frame is wiped too, so a stale picture is never shown')
        self.assertIn('1Password', hub.live['u1']['blocked'])
        self.assertTrue(hub.store_frame('u1', {**FRAME, 'seq': 5}))
        self.assertIsNone(hub.live['u1'].get('blocked'))

    def test_stopping_live_view_and_losing_the_agent_erase_the_picture(self):
        hub = hub_module.Hub()
        hub.set_live('u1', [])
        hub.store_frame('u1', FRAME)
        hub.clear_live('u1')
        self.assertIsNone(hub.latest_frame('u1'))
        self.assertFalse(hub.store_frame('u1', FRAME))

    def test_old_pictures_are_not_right_now(self):
        hub = hub_module.Hub()
        hub.set_live('u1', [])
        hub.store_frame('u1', FRAME)
        hub.frames['u1']['ts'] = time.time() - 60
        self.assertGreater(hub.latest_frame('u1')['age'], 50)


if __name__ == '__main__':
    unittest.main()
