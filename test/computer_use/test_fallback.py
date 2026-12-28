import unittest

from open_webui.utils.computer_use.fallback import (
    classify_failure,
    error_detail,
    FallbackCaller,
    ModelUnavailable,
    build_chain,
    is_free_model,
    is_unavailable_error,
)


class Model:
    """A scripted model: raises ModelUnavailable while `down`, else answers its own name."""

    def __init__(self, name, down=False):
        self.name, self.down, self.calls = name, down, 0

    async def __call__(self, messages):
        self.calls += 1
        if self.down:
            raise ModelUnavailable(f'{self.name}: 429 free usage exceeded')
        return self.name


class ClassifyTests(unittest.TestCase):
    def test_free_models(self):
        self.assertTrue(is_free_model('nvidia/nemotron-3.5-lightning:free'))
        self.assertTrue(is_free_model('Meta/Llama:FREE'))
        self.assertFalse(is_free_model('openai/gpt-5'))
        self.assertFalse(is_free_model('free/model'))

    def test_unavailable_errors(self):
        for status, detail in (
            (429, 'Too Many Requests'),
            (402, 'payment required'),
            (503, ''),
            (None, 'Rate limit exceeded: free-models-per-day'),
            (None, 'Insufficient credits'),
            (None, 'No endpoints found for this model'),
        ):
            with self.subTest(status=status, detail=detail):
                self.assertTrue(is_unavailable_error(status, detail))
        for status, detail in ((400, 'bad request'), (401, 'invalid key'), (404, 'not found')):
            with self.subTest(status=status):
                self.assertFalse(is_unavailable_error(status, detail))

    def test_image_refusals_are_not_treated_as_unavailable(self):
        # "No endpoints found that support image input" must reach the engine's text-only fallback.
        self.assertFalse(is_unavailable_error(404, 'No endpoints found that support image input'))


class ChainTests(unittest.TestCase):
    def test_dedupes_and_keeps_order(self):
        self.assertEqual(
            build_chain('a:free', ['b:free', 'a:free', '', 'c:free'], True), ['a:free', 'b:free', 'c:free']
        )

    def test_free_only_refuses_a_paid_model_anywhere_in_the_chain(self):
        with self.assertRaises(ValueError) as ctx:
            build_chain('a:free', ['openai/gpt-5'], True)
        self.assertIn('not a free model', str(ctx.exception))
        self.assertEqual(build_chain('openai/gpt-5', ['b:free'], False), ['openai/gpt-5', 'b:free'])

    def test_unknown_and_too_long(self):
        with self.assertRaises(ValueError):
            build_chain('a', ['zzz'], False, known={'a'})
        with self.assertRaises(ValueError):
            build_chain('m0', [f'm{i}' for i in range(1, 9)], False)


class ErrorReadingTests(unittest.TestCase):
    def test_reads_the_common_error_shapes(self):
        self.assertEqual(
            error_detail(b'{"error": {"message": "Rate limit exceeded: free-models-per-day"}}'),
            'Rate limit exceeded: free-models-per-day',
        )
        self.assertIn(
            'upstream said no',
            error_detail({'error': {'message': 'Provider returned error', 'metadata': {'raw': 'upstream said no'}}}),
        )
        self.assertEqual(error_detail({'detail': 'Not allowed'}), 'Not allowed')
        self.assertEqual(error_detail('plain text failure'), 'plain text failure')
        self.assertIn(
            'thought_signature', error_detail([{'error': {'code': 400, 'message': 'missing a thought_signature'}}])
        )
        self.assertEqual(error_detail(None), 'None')
        self.assertEqual(error_detail(b'\xff\xfe not json'), '\ufffd\ufffd not json')

    def test_classifies_what_to_do_about_a_failure(self):
        cases = [
            (429, 'Rate limit exceeded: free-models-per-day', 'unavailable'),
            (402, 'Insufficient credits', 'unavailable'),
            (404, 'No endpoints found that support image input', 'image'),
            (400, 'This model does not support image input', 'image'),
            (400, 'The model does not accept vision content', 'image'),
            (400, 'invalid api key', 'other'),
            (401, 'Not authenticated', 'other'),
            (None, 'Provider returned error', 'unavailable'),
        ]
        for status, detail, expected in cases:
            with self.subTest(detail=detail):
                self.assertEqual(classify_failure(status, detail), expected)


class FallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_uses_the_first_model_when_it_works(self):
        first, second = Model('first'), Model('second')
        caller = FallbackCaller([('first', first), ('second', second)])
        self.assertEqual(await caller([]), 'first')
        self.assertEqual(second.calls, 0)

    async def test_moves_to_the_next_model_when_one_is_exhausted_and_says_so(self):
        first, second = Model('first', down=True), Model('second')
        switches = []

        async def on_switch(old, new, why):
            switches.append((old, new, why))

        caller = FallbackCaller([('first', first), ('second', second)], on_switch)
        self.assertEqual(await caller([]), 'second')
        self.assertEqual(caller.current, 'second')
        self.assertEqual(len(switches), 1)
        self.assertEqual(switches[0][:2], ('first', 'second'))
        self.assertIn('429', switches[0][2])

    async def test_sticks_with_the_working_model_instead_of_retrying_the_broken_one(self):
        first, second = Model('first', down=True), Model('second')
        caller = FallbackCaller([('first', first), ('second', second)])
        await caller([])
        await caller([])
        await caller([])
        self.assertEqual(first.calls, 1, 'the exhausted model is not hammered on every step')
        self.assertEqual(second.calls, 3)

    async def test_recovers_by_trying_the_others_when_the_current_one_fails_later(self):
        first, second = Model('first'), Model('second')
        caller = FallbackCaller([('first', first), ('second', second)])
        self.assertEqual(await caller([]), 'first')
        first.down = True
        self.assertEqual(await caller([]), 'second')
        first.down = False
        second.down = True
        self.assertEqual(await caller([]), 'first')

    async def test_all_models_down_gives_a_clear_error(self):
        caller = FallbackCaller([('a', Model('a', down=True)), ('b', Model('b', down=True))])
        with self.assertRaises(ModelUnavailable) as ctx:
            await caller([])
        self.assertIn('Every model in your chain', str(ctx.exception))

    async def test_other_errors_are_not_swallowed_or_retried(self):
        class Broken:
            calls = 0

            async def __call__(self, messages):
                Broken.calls += 1
                raise ValueError('bad request: invalid key')

        second = Model('second')
        caller = FallbackCaller([('a', Broken()), ('b', second)])
        with self.assertRaises(ValueError):
            await caller([])
        self.assertEqual(second.calls, 0, 'only unavailability moves to the next model')

    async def test_needs_at_least_one_model(self):
        with self.assertRaises(ValueError):
            FallbackCaller([])


if __name__ == '__main__':
    unittest.main()
