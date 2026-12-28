import unittest

from open_webui.utils.computer_use import devices


class DeviceTokenTests(unittest.TestCase):
    def test_tokens_are_long_random_and_prefixed(self):
        tokens = {devices.new_token() for _ in range(200)}
        self.assertEqual(len(tokens), 200)
        for token in tokens:
            self.assertTrue(devices.valid_token_shape(token))
            self.assertGreaterEqual(len(token), 40)

    def test_only_a_hash_is_stored_and_it_is_stable(self):
        token = devices.new_token()
        digest = devices.hash_token(token)
        self.assertEqual(digest, devices.hash_token(token))
        self.assertEqual(len(digest), 64)
        self.assertNotIn(token, digest)
        self.assertNotEqual(digest, devices.hash_token(token + 'x'))

    def test_odd_values_are_rejected_before_any_lookup(self):
        for bad in (
            None,
            '',
            123,
            'abc',
            'zad_',
            'zad_short',
            'xyz_' + 'a' * 40,
            'zad_' + 'a' * 100,
            'zad_é' + 'a' * 40,
        ):
            with self.subTest(bad=bad):
                self.assertFalse(devices.valid_token_shape(bad))

    def test_the_oldest_computers_are_dropped_to_make_room(self):
        existing = [(f'd{i}', 100 + i) for i in range(5)]
        self.assertEqual(devices.devices_to_drop(existing), ['d0'])
        self.assertEqual(devices.devices_to_drop(existing[:4]), [])
        self.assertEqual(devices.devices_to_drop([]), [])
        six = [(f'd{i}', 100 + i) for i in range(6)]
        self.assertEqual(devices.devices_to_drop(six), ['d0', 'd1'])
        self.assertEqual(devices.devices_to_drop(list(reversed(existing))), ['d0'], 'order of input does not matter')


if __name__ == '__main__':
    unittest.main()
