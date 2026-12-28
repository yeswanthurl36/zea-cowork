import json
import unittest

from open_webui.utils.computer_use.settings import (
    DEFAULTS,
    Metrics,
    SettingsError,
    clean_settings,
    merge_saved,
    summarize,
)


class SettingsTests(unittest.TestCase):
    def test_defaults_and_valid_values(self):
        self.assertEqual(clean_settings({}), DEFAULTS)
        out = clean_settings(
            {
                'planner_model': 'gemini',
                'confirm_every': True,
                'retention_days': 7,
                'excluded_apps': [' Bank ', 'Bank'],
            },
            known_models={'gemini'},
        )
        self.assertEqual((out['planner_model'], out['confirm_every'], out['retention_days']), ('gemini', True, 7))
        self.assertEqual(out['excluded_apps'], ['Bank'])

    def test_beta_switch(self):
        self.assertTrue(DEFAULTS['enabled'])
        self.assertFalse(clean_settings({'enabled': False})['enabled'])
        with self.assertRaises(SettingsError):
            clean_settings({'enabled': 'no'})

    def test_rejects_bad_input(self):
        for bad in (
            {'planner_model': 5},
            {'planner_model': 'nope'},
            {'confirm_every': 'yes'},
            {'retention_days': -1},
            {'retention_days': 1000},
            {'retention_days': True},
            {'excluded_apps': 'bank'},
            {'excluded_apps': ['']},
            {'excluded_apps': ['x'] * 31},
            'text',
        ):
            with self.subTest(bad=bad), self.assertRaises(SettingsError):
                clean_settings(bad, known_models={'gemini'})

    def test_damaged_saved_settings_fall_back_to_defaults(self):
        self.assertEqual(merge_saved(None), DEFAULTS)
        self.assertEqual(merge_saved({'retention_days': 'lots'}), DEFAULTS)
        self.assertEqual(merge_saved({'retention_days': 3})['retention_days'], 3)


class MetricsTests(unittest.TestCase):
    def test_collects_numbers_only(self):
        metrics = Metrics()
        metrics.model_call(1200, {'prompt_tokens': 500, 'completion_tokens': 40})
        metrics.model_call(800, None)
        metrics.event({'type': 'observation', 'observation': {'observe_ms': 200, 'ocr_ms': 50, 'image_b64': 'SECRET'}})
        metrics.event({'type': 'action', 'status': 'done', 'act_ms': 30})
        metrics.event({'type': 'action', 'status': 'failed', 'act_ms': 10})
        metrics.event({'type': 'action', 'status': 'planned'})
        data = json.loads(metrics.dumps())
        self.assertEqual(
            (data['model_calls'], data['model_ms'], data['tokens_in'], data['tokens_out']), (2, 2000, 500, 40)
        )
        self.assertEqual((data['actions'], data['failed_actions'], data['act_ms']), (2, 1, 40))
        self.assertNotIn('SECRET', metrics.dumps())

    def test_summary(self):
        rows = [
            (
                'completed',
                'drive',
                json.dumps({'model_calls': 2, 'model_ms': 2000, 'actions': 4, 'failed_actions': 1, 'tokens_in': 10}),
            ),
            ('failed', 'drive', json.dumps({'model_calls': 2, 'model_ms': 1000})),
            ('running', 'drive', 'not json'),
        ]
        out = summarize(rows)
        self.assertEqual((out['tasks'], out['success_rate']), (3, 0.5))
        self.assertEqual((out['avg_model_ms'], out['retry_rate'], out['tokens_in']), (750, 0.25, 10))
        self.assertIsNone(out['estimated_cost'])
        self.assertIsNone(summarize([])['success_rate'])


if __name__ == '__main__':
    unittest.main()
