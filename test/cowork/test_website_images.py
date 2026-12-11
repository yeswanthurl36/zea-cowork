"""Image asset routing tests. No provider, storage or production DB is used."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from open_webui.routers import images

SLOT = 'a' * 64
USER = SimpleNamespace(id='test-user', role='user')
FILE = SimpleNamespace(
    id='test-image',
    meta={
        'content_type': 'image/png',
        'size': 10,
        'data': {'website_asset_chat_id': 'test-chat', 'website_asset_slot': SLOT},
    },
)


def test_missing_chat_rejected():
    async def check():
        with patch.object(images.Chats, 'get_chat_by_id_and_user_id', AsyncMock(return_value=None)):
            try:
                await images._website_assets('test-chat', USER)
            except HTTPException as exc:
                assert exc.status_code == 404
            else:
                raise AssertionError('Chat ownership not checked')

    asyncio.run(check())


def test_existing_asset_reused_without_provider_call():
    async def check():
        with (
            patch.object(images.Chats, 'get_chat_by_id_and_user_id', AsyncMock(return_value=True)),
            patch.object(images.Files, 'get_website_assets', AsyncMock(return_value=[FILE])),
            patch.object(images, 'image_generations', AsyncMock()) as generate,
        ):
            result = await images.generate_website_asset(
                'test-chat', images.WebsiteImageForm(slot=SLOT, prompt='Earbuds'), None, USER
            )
            assert result['id'] == 'test-image'
            generate.assert_not_called()

    asyncio.run(check())


def test_new_asset_generation_has_scoped_metadata():
    async def check():
        with (
            patch.object(images.Chats, 'get_chat_by_id_and_user_id', AsyncMock(return_value=True)),
            patch.object(images.Files, 'get_website_assets', AsyncMock(side_effect=[[], [FILE]])),
            patch.object(
                images,
                'get_image_config',
                AsyncMock(return_value=SimpleNamespace(ENABLE_IMAGE_GENERATION=True, USER_PERMISSIONS={})),
            ),
            patch.object(images, 'has_permission', AsyncMock(return_value=True)),
            patch.object(images, 'image_generations', AsyncMock(return_value=[{'id': 'test-image'}])) as generate,
            patch.object(images, 'publish_event', AsyncMock()),
        ):
            result = await images.generate_website_asset(
                'test-chat', images.WebsiteImageForm(slot=SLOT, prompt='Earbuds'), None, USER
            )
            assert result['id'] == 'test-image'
            assert generate.await_args.kwargs['metadata'] == {
                'website_asset_chat_id': 'test-chat',
                'website_asset_slot': SLOT,
            }
            assert generate.await_args.args[1].n == 1

    asyncio.run(check())
