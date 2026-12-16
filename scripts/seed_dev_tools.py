"""Add developer tools to the Workspace. Usage:

docker cp scripts/seed_dev_tools.py open-webui:/tmp/seed_dev_tools.py
docker exec -e OWUI_API_KEY=sk-... open-webui python /tmp/seed_dev_tools.py
"""

import json
import os
import urllib.error
import urllib.request

BASE = 'http://127.0.0.1:8080/api/v1'

TOOLS = [
    (
        'encoders',
        'Encoders & Decoders',
        'Base64, URL, hex and HTML encode/decode.',
        '''"""
title: Encoders & Decoders
description: Base64, URL, hex and HTML encoding and decoding.
version: 1.0.0
"""

import base64
import html
import urllib.parse


class Tools:
    def base64_encode(self, text: str) -> str:
        """
        Encode text as Base64.
        :param text: Text to encode.
        :return: Base64 string.
        """
        return base64.b64encode(text.encode()).decode()

    def base64_decode(self, data: str) -> str:
        """
        Decode a Base64 string to text.
        :param data: Base64 string.
        :return: Decoded text.
        """
        try:
            return base64.b64decode(data + "=" * (-len(data) % 4)).decode()
        except Exception as e:
            return f"Invalid Base64: {e}"

    def url_encode(self, text: str) -> str:
        """
        Percent-encode text for use in a URL.
        :param text: Text to encode.
        :return: Encoded text.
        """
        return urllib.parse.quote(text, safe="")

    def url_decode(self, text: str) -> str:
        """
        Decode percent-encoded text.
        :param text: Encoded text.
        :return: Decoded text.
        """
        return urllib.parse.unquote(text)

    def hex_encode(self, text: str) -> str:
        """
        Encode text as hexadecimal.
        :param text: Text to encode.
        :return: Hex string.
        """
        return text.encode().hex()

    def html_escape(self, text: str) -> str:
        """
        Escape HTML special characters.
        :param text: Text to escape.
        :return: Escaped text.
        """
        return html.escape(text)
''',
    ),
    (
        'jwt_decoder',
        'JWT Decoder',
        'Decode a JWT header and payload (no verification).',
        '''"""
title: JWT Decoder
description: Decode the header and payload of a JSON Web Token and show expiry. Does not verify the signature.
version: 1.0.0
"""

import base64
import json
from datetime import datetime, timezone


def _part(p: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))


class Tools:
    def decode_jwt(self, token: str) -> str:
        """
        Decode a JWT without verifying its signature.
        :param token: The JWT string (header.payload.signature).
        :return: Header, payload and expiry information.
        """
        try:
            h, p, *_ = token.strip().split(".")
            header, payload = _part(h), _part(p)
        except Exception as e:
            return f"Not a valid JWT: {e}"
        out = {"header": header, "payload": payload}
        for k in ("iat", "nbf", "exp"):
            if isinstance(payload.get(k), (int, float)):
                out[k + "_utc"] = datetime.fromtimestamp(payload[k], timezone.utc).isoformat()
        if isinstance(payload.get("exp"), (int, float)):
            out["expired"] = payload["exp"] < datetime.now(timezone.utc).timestamp()
        return json.dumps(out, indent=2)
''',
    ),
    (
        'regex_tester',
        'Regex Tester',
        'Test a regex against text and show matches and groups.',
        '''"""
title: Regex Tester
description: Run a Python regular expression against text and list matches and capture groups.
version: 1.0.0
"""

import json
import re


class Tools:
    def test_regex(self, pattern: str, text: str, ignore_case: bool = False, multiline: bool = False) -> str:
        """
        Test a regular expression.
        :param pattern: The Python regex pattern.
        :param text: The text to search.
        :param ignore_case: Case-insensitive matching.
        :param multiline: Make ^ and $ match at line boundaries.
        :return: All matches with positions and groups.
        """
        flags = (re.I if ignore_case else 0) | (re.M if multiline else 0)
        try:
            rx = re.compile(pattern, flags)
        except re.error as e:
            return f"Invalid pattern: {e}"
        res = [
            {"match": m.group(0), "start": m.start(), "end": m.end(), "groups": m.groups(), "named": m.groupdict()}
            for m in rx.finditer(text)
        ]
        return json.dumps({"count": len(res), "matches": res[:50]}, indent=2)
''',
    ),
    (
        'timestamp_tools',
        'Timestamp Converter',
        'Convert between Unix timestamps and ISO dates.',
        '''"""
title: Timestamp Converter
description: Convert Unix timestamps to readable dates and back.
version: 1.0.0
"""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


class Tools:
    def unix_to_date(self, timestamp: float, timezone_name: str = "UTC") -> str:
        """
        Convert a Unix timestamp (seconds or milliseconds) to a date.
        :param timestamp: The Unix timestamp.
        :param timezone_name: IANA timezone, e.g. "Asia/Kolkata".
        :return: ISO 8601 date-time.
        """
        if timestamp > 1e11:
            timestamp /= 1000
        try:
            return datetime.fromtimestamp(timestamp, ZoneInfo(timezone_name)).isoformat()
        except Exception as e:
            return f"Error: {e}"

    def date_to_unix(self, iso_datetime: str) -> str:
        """
        Convert an ISO 8601 date-time to a Unix timestamp (naive values are treated as UTC).
        :param iso_datetime: e.g. "2026-01-31T10:30:00".
        :return: Unix timestamp in seconds.
        """
        try:
            d = datetime.fromisoformat(iso_datetime)
        except ValueError:
            return "Use ISO 8601, e.g. 2026-01-31T10:30:00"
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return str(int(d.timestamp()))
''',
    ),
    (
        'diff_tool',
        'Text Diff',
        'Show a unified diff between two texts.',
        '''"""
title: Text Diff
description: Produce a unified diff between two pieces of text or code.
version: 1.0.0
"""

import difflib


class Tools:
    def diff_text(self, original: str, modified: str) -> str:
        """
        Show a unified diff.
        :param original: The original text.
        :param modified: The changed text.
        :return: A unified diff, or a note if identical.
        """
        d = list(
            difflib.unified_diff(
                original.splitlines(), modified.splitlines(), "original", "modified", lineterm=""
            )
        )
        return "\\n".join(d) if d else "No differences."
''',
    ),
    (
        'yaml_json',
        'YAML / JSON Converter',
        'Convert between YAML and JSON.',
        '''"""
title: YAML / JSON Converter
description: Convert YAML to JSON and JSON to YAML.
requirements: pyyaml
version: 1.0.0
"""

import json

import yaml


class Tools:
    def yaml_to_json(self, yaml_text: str) -> str:
        """
        Convert YAML to JSON.
        :param yaml_text: YAML document.
        :return: Pretty-printed JSON.
        """
        try:
            return json.dumps(yaml.safe_load(yaml_text), indent=2, default=str)
        except Exception as e:
            return f"Invalid YAML: {e}"

    def json_to_yaml(self, json_text: str) -> str:
        """
        Convert JSON to YAML.
        :param json_text: JSON document.
        :return: YAML.
        """
        try:
            return yaml.safe_dump(json.loads(json_text), sort_keys=False, allow_unicode=True)
        except Exception as e:
            return f"Invalid JSON: {e}"
''',
    ),
    (
        'http_client',
        'HTTP Client',
        'Make HTTP requests to test APIs.',
        '''"""
title: HTTP Client
description: Send HTTP requests (GET/POST/PUT/PATCH/DELETE) and inspect the response, like a mini curl.
requirements: requests
version: 1.0.0
"""

import json

import requests


class Tools:
    def http_request(self, method: str, url: str, headers_json: str = "{}", body: str = "") -> str:
        """
        Send an HTTP request.
        :param method: GET, POST, PUT, PATCH or DELETE.
        :param url: Full http(s) URL.
        :param headers_json: Request headers as a JSON object string.
        :param body: Request body (sent as JSON if it parses as JSON, otherwise as text).
        :return: Status, key headers and the first 4000 characters of the response body.
        """
        method = method.upper()
        if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            return "Unsupported method."
        if not url.startswith(("http://", "https://")):
            return "URL must start with http:// or https://"
        try:
            headers = json.loads(headers_json or "{}")
            kwargs = {}
            if body:
                try:
                    kwargs["json"] = json.loads(body)
                except ValueError:
                    kwargs["data"] = body
            r = requests.request(method, url, headers=headers, timeout=20, **kwargs)
        except Exception as e:
            return f"Request failed: {e}"
        keep = {k: v for k, v in r.headers.items() if k.lower() in ("content-type", "content-length", "location", "server")}
        return f"{r.status_code} {r.reason} ({r.elapsed.total_seconds():.2f}s)\\n{json.dumps(keep)}\\n\\n{r.text[:4000]}"
''',
    ),
    (
        'password_generator',
        'Secret Generator',
        'Generate secure passwords and random tokens.',
        '''"""
title: Secret Generator
description: Generate cryptographically secure passwords and hex/URL-safe tokens.
version: 1.0.0
"""

import secrets
import string


class Tools:
    def generate_password(self, length: int = 20, symbols: bool = True) -> str:
        """
        Generate a secure random password.
        :param length: Length, 8 to 128.
        :param symbols: Include punctuation characters.
        :return: The password.
        """
        length = max(8, min(128, length))
        chars = string.ascii_letters + string.digits + ("!@#$%^&*()-_=+" if symbols else "")
        return "".join(secrets.choice(chars) for _ in range(length))

    def generate_token(self, bytes_len: int = 32) -> str:
        """
        Generate a random hex token (e.g. for API keys or secrets).
        :param bytes_len: Number of random bytes, 8 to 128.
        :return: Hex token.
        """
        return secrets.token_hex(max(8, min(128, bytes_len)))
''',
    ),
]


def call(method, path, token, body=None):
    req = urllib.request.Request(
        BASE + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, ''
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


token = os.environ['OWUI_API_KEY']
for tid, name, desc, content in TOOLS:
    s, r = call(
        'POST',
        '/tools/create',
        token,
        {'id': tid, 'name': name, 'content': content, 'meta': {'description': desc}, 'access_grants': []},
    )
    print('tool', tid, s, r)
