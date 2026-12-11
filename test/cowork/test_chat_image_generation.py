"""Verify direct generation emits image attachments even with prior images."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from open_webui.utils import middleware


def test_explicit_cloudflare_generation():
    async def check():
        emit = AsyncMock()
        generate = AsyncMock(return_value=[{'id': 'test-image', 'url': '/api/v1/files/test-image/content'}])
        history = [
            {'role': 'assistant', 'content': '', 'files': [{'type': 'image', 'url': '/previous'}]},
            {'role': 'user', 'content': 'Generate a blue product illustration'},
        ]
        with (
            patch.object(
                middleware.Config,
                'get',
                AsyncMock(side_effect=lambda key: key in ('image_generation.enable', 'images.edit.enable')),
            ),
            patch.object(middleware, 'image_generations', generate),
            patch.object(middleware, 'image_edits', AsyncMock()) as edit,
            patch.object(middleware, 'upload_files_to_machine', AsyncMock()),
        ):
            await middleware.chat_image_generation_handler(
                None,
                {'model': 'test', 'messages': history},
                {'__metadata__': {'chat_id': 'temporary:test', 'message_id': 'reply'}, '__event_emitter__': emit},
                SimpleNamespace(id='test'),
                force_generate=True,
            )
            assert generate.await_count == 1
            edit.assert_not_called()
            assert generate.await_args.kwargs['form_data'].prompt == 'Generate a blue product illustration'
            assert any(
                call.args[0].get('type') == 'files' and call.args[0]['data']['files'][0]['id'] == 'test-image'
                for call in emit.await_args_list
            )

    asyncio.run(check())
