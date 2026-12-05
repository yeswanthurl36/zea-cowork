"""Cloudflare Workers AI adapter for FLUX.1 Schnell."""

import base64
import binascii
import io
import re

from PIL import Image

DEFAULT_CLOUDFLARE_IMAGE_MODEL = '@cf/black-forest-labs/flux-1-schnell'


def cloudflare_base_url(account_id: str) -> str:
    if not re.fullmatch(r'[a-fA-F0-9]{32}', account_id):
        raise ValueError('Enter a valid 32-character Cloudflare Account ID.')
    return f'https://api.cloudflare.com/client/v4/accounts/{account_id}/ai'


def cloudflare_payload(prompt: str, steps: int | None = None) -> dict:
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 2048:
        raise ValueError('Cloudflare FLUX requires a prompt of 1–2048 characters.')
    if steps is not None and not 1 <= steps <= 8:
        raise ValueError('Cloudflare FLUX supports 1–8 steps.')
    return {'prompt': prompt, **({'steps': steps} if steps is not None else {})}


def decode_cloudflare_image(response: dict) -> tuple[bytes, str]:
    if not isinstance(response, dict) or response.get('success') is False:
        raise ValueError('Cloudflare did not return a successful image result.')
    result = response.get('result') or response
    encoded = result.get('image') if isinstance(result, dict) else None
    if not isinstance(encoded, str) or len(encoded) > 14_000_000:
        raise ValueError('Cloudflare did not return a supported image, or the image is too large.')
    try:
        content = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(content)) as image:
            mime = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}.get(image.format)
            if not mime or image.width * image.height > 16_000_000:
                raise ValueError('Unsupported or oversized Cloudflare image.')
            image.verify()
    except (binascii.Error, OSError) as exc:
        raise ValueError('Cloudflare returned invalid image data.') from exc
    return content, mime


def cloudflare_error(status: int, payload: dict) -> str:
    errors = payload.get('errors') or [] if isinstance(payload, dict) else []
    codes = {str(error.get('code')) for error in errors if isinstance(error, dict)}
    if '3036' in codes:
        return 'Cloudflare Workers AI daily free quota exhausted. Try again after the quota resets.'
    if status == 429 or '3040' in codes:
        return 'Cloudflare Workers AI is rate limited or busy. Please try again later.'
    if status in (401, 403):
        return 'Cloudflare rejected the account or API token. Check Account ID and Workers AI permissions.'
    return f'Cloudflare Workers AI request failed (HTTP {status}).'
