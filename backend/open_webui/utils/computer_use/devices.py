"""Device tokens: how an installed desktop agent reconnects by itself after it has been paired once.

A pairing code is shown once in the page and used once. Pairing gives the PC a long random token. Only a hash of it is
stored on the server, so a copy of the database does not let anyone connect. The user can forget a computer at any
time, which makes its token stop working at once.
"""

from __future__ import annotations

import hashlib
import secrets

MAX_DEVICES = 5
PREFIX = 'zad_'


def new_token() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def valid_token_shape(token) -> bool:
    """Cheap check before touching the database: wrong-looking values are rejected without a lookup."""
    return isinstance(token, str) and token.startswith(PREFIX) and 30 <= len(token) <= 80 and token.isascii()


def devices_to_drop(existing: list[tuple[str, int]], limit: int = MAX_DEVICES) -> list[str]:
    """Which device ids to remove so that one more fits: the least recently created ones. existing = [(id, created_at)]."""
    ordered = sorted(existing, key=lambda item: item[1])
    excess = len(ordered) - (limit - 1)
    return [device_id for device_id, _ in ordered[: max(0, excess)]]
