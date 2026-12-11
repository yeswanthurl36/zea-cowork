"""Cloudflare FLUX integration tests without external calls."""

import asyncio
import base64
import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image
from open_webui.utils.images.cloudflare import (
    DEFAULT_CLOUDFLARE_IMAGE_MODEL,
    cloudflare_base_url,
    cloudflare_error,
    cloudflare_payload,
    decode_cloudflare_image,
)
from open_webui.utils.images.connections import normalize_image_connection, get_image_connection_capabilities
from open_webui.routers import images


def fixture():
    buffer = io.BytesIO()
    Image.new('RGB', (16, 16), 'blue').save(buffer, format='JPEG')
    return buffer.getvalue()


def connection():
    return normalize_image_connection(
        {
            'type': 'cloudflare',
            'key': 'test-only-token',
            'url': 'https://ignored.invalid',
            'config': {'account_id': 'a' * 32, 'steps': 4},
        }
    )


def test_cloudflare_configuration():
    configured = connection()
    assert configured['url'] == cloudflare_base_url('a' * 32)
    assert configured['config']['model_ids'] == [DEFAULT_CLOUDFLARE_IMAGE_MODEL]
    assert get_image_connection_capabilities(configured) == {'image_generation': True, 'image_edit': False}
    configured['config']['capabilities'] = {'image_generation': False, 'image_edit': False}
    assert get_image_connection_capabilities(configured) == {'image_generation': True, 'image_edit': False}
    assert normalize_image_connection(configured)['config']['capabilities'] == {
        'image_generation': True,
        'image_edit': False,
    }
    for invalid in ['bad', '../escape', 'https://other.example']:
        try:
            cloudflare_base_url(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('Unexpected account ID accepted')


def test_cloudflare_payload_and_image():
    assert cloudflare_payload('Blue square', 4) == {'prompt': 'Blue square', 'steps': 4}
    raw = fixture()
    assert decode_cloudflare_image({'success': True, 'result': {'image': base64.b64encode(raw).decode()}}) == (
        raw,
        'image/jpeg',
    )
    assert 'quota exhausted' in cloudflare_error(429, {'errors': [{'code': 3036}]})


def test_cloudflare_dispatch_and_storage():
    async def check():
        raw = fixture()
        configured = connection()
        response = SimpleNamespace(
            ok=True,
            status=200,
            json=AsyncMock(
                return_value={
                    'success': True,
                    'result': {'image': base64.b64encode(raw).decode()},
                }
            ),
        )

        class Context:
            async def __aenter__(self):
                return response

            async def __aexit__(self, *_):
                pass

        calls = []

        def post(url, **kwargs):
            calls.append((url, kwargs))
            return Context()

        with (
            patch.object(
                images, 'resolve_image_model', AsyncMock(return_value=(configured, DEFAULT_CLOUDFLARE_IMAGE_MODEL))
            ),
            patch.object(images, 'set_audit_model'),
            patch.object(images, 'get_session', AsyncMock(return_value=SimpleNamespace(post=post))),
            patch.object(images, 'upload_image', AsyncMock(return_value=(None, {'id': 'test-image'}))) as save,
        ):
            result = await images.image_generations(
                None, images.CreateImageForm(prompt='Blue square'), metadata={'website_asset_slot': 'test'}, user=None
            )
            assert result == [{'id': 'test-image'}]
            assert calls[0][0] == configured['url'] + '/run/' + DEFAULT_CLOUDFLARE_IMAGE_MODEL
            assert calls[0][1]['allow_redirects'] is False
            assert calls[0][1]['json'] == {'prompt': 'Blue square', 'steps': 4}
            assert save.await_args.args[1:3] == (raw, 'image/jpeg')
            assert save.await_args.args[3]['website_asset_slot'] == 'test'

    asyncio.run(check())
