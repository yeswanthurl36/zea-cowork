"""Try the user's models in order: when one is out of free usage, rate limited or down, use the next one.

Only models the user listed are ever tried. With "free models only" on, a model that is not free is refused outright,
so a paid model can never be used by accident. OpenRouter marks free models with the ":free" suffix.
"""

from __future__ import annotations

import json

FREE_SUFFIX = ':free'
MAX_CHAIN = 6


class ModelUnavailable(RuntimeError):
    """A model that may work again later or on another model: rate limit, free quota used up, outage, timeout."""


def is_free_model(model_id: str) -> bool:
    return str(model_id).lower().endswith(FREE_SUFFIX)


# Words in a provider's error text that mean "this model cannot serve you right now".
UNAVAILABLE_HINTS = (
    'rate limit',
    'rate-limit',
    'too many requests',
    'quota',
    'credit',
    'insufficient',
    'exceeded',
    'capacity',
    'overloaded',
    'temporarily',
    'unavailable',
    'timed out',
    'timeout',
    'no endpoints found',
    'provider returned error',
)


def is_unavailable_error(status_code, detail) -> bool:
    """Classify an upstream failure. Image refusals are NOT unavailable: the engine handles those by itself."""
    text = str(detail or '').lower()
    if 'image' in text and 'support' in text:
        return False
    if isinstance(status_code, int) and status_code in (402, 408, 425, 429, 500, 502, 503, 504):
        return True
    return any(hint in text for hint in UNAVAILABLE_HINTS)


def error_detail(payload) -> str:
    """Readable text from an upstream error body, in the shapes providers use: OpenAI style {"error": {"message"}},
    {"detail": ...}, Google's list of errors, or plain text. Never raises."""
    try:
        if isinstance(payload, (bytes, bytearray)):
            payload = payload.decode('utf-8', 'replace')
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                return payload[:300]
        if isinstance(payload, list):
            return ' | '.join(filter(None, (error_detail(item) for item in payload[:3])))[:300]
        if isinstance(payload, dict):
            error = payload.get('error', payload)
            if isinstance(error, dict):
                text = str(error.get('message') or error.get('detail') or '')
                raw = (error.get('metadata') or {}).get('raw') if isinstance(error.get('metadata'), dict) else None
                return (text + (f' ({str(raw)[:120]})' if raw else '')).strip()[:300] or json.dumps(error)[:300]
            return str(error or payload.get('detail') or payload.get('message') or '')[:300]
        return str(payload)[:300]
    except Exception:
        return ''


def classify_failure(status_code, detail) -> str:
    """'unavailable' (try another model), 'image' (this model cannot read images) or 'other'."""
    if is_unavailable_error(status_code, detail):
        return 'unavailable'
    text = str(detail or '').lower()
    mentions_images = any(word in text for word in ('image', 'vision', 'multimodal', 'modalit'))
    if mentions_images and any(word in text for word in ('support', 'input', 'accept', 'vision', 'modalit')):
        return 'image'
    return 'other'


def build_chain(primary: str, fallbacks, free_only: bool, known: set | None = None) -> list[str]:
    """The ordered models to try. Raises ValueError with a plain-language reason when the setup is not allowed."""
    chain: list[str] = []
    for model_id in [primary, *(fallbacks or [])]:
        if not isinstance(model_id, str) or not model_id.strip() or model_id in chain:
            continue
        chain.append(model_id)
    if len(chain) > MAX_CHAIN:
        raise ValueError(f'Use at most {MAX_CHAIN} models in the chain.')
    if known is not None:
        missing = [m for m in chain if m not in known]
        if missing:
            raise ValueError(f'Unknown model "{missing[0][:60]}".')
    if free_only:
        paid = [m for m in chain if not is_free_model(m)]
        if paid:
            raise ValueError(
                f'"{paid[0][:60]}" is not a free model, and "free models only" is on. '
                'Pick a model whose id ends in :free, or turn that setting off.'
            )
    return chain


class FallbackCaller:
    """Behaves like one model: `await caller(messages)`. Remembers which model last worked."""

    def __init__(self, calls: list[tuple[str, object]], on_switch=None):
        if not calls:
            raise ValueError('At least one model is required')
        self.calls = calls
        self.on_switch = on_switch
        self.index = 0
        self.skipped: dict[str, str] = {}

    @property
    def current(self) -> str:
        return self.calls[self.index][0]

    async def __call__(self, messages):
        last = None
        start = self.index
        for step in range(len(self.calls)):
            position = (start + step) % len(self.calls)
            model_id, call = self.calls[position]
            try:
                result = await call(messages)
            except ModelUnavailable as exc:
                last = exc
                self.skipped[model_id] = str(exc)[:160]
                continue
            if position != self.index:
                previous = self.calls[self.index][0]
                self.index = position
                if self.on_switch:
                    await self.on_switch(previous, model_id, self.skipped.get(previous, ''))
            self.skipped.pop(model_id, None)
            return result
        raise ModelUnavailable(
            'Every model in your chain is unavailable right now (rate limit or free usage used up). '
            f'Last error: {str(last)[:160]}'
        )
