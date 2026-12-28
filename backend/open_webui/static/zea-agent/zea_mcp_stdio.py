#!/usr/bin/env python3
"""MCP over stdio for Zea Computer Use: a small bridge to your Zea server's /api/v1/computer-use/mcp endpoint.

For AI tools that start MCP servers as programs (Claude Code, Cursor, Codex). It reads one JSON-RPC message per
line on stdin, sends it to your Zea server, and writes the reply on stdout. It uses only the Python standard library.

The API key is read from the ZEA_API_KEY environment variable (create one in Zea > Settings > Account > API keys).
It is never taken from the command line, so it does not show up in process lists or shell history.

    ZEA_API_KEY=sk-... python zea_mcp_stdio.py --server http://localhost:3000

    claude mcp add zea-computer-use -e ZEA_API_KEY=sk-... -- python zea_mcp_stdio.py --server http://localhost:3000
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

ENDPOINT = '/api/v1/computer-use/mcp'
MAX_LINE = 8 * 1024 * 1024
TIMEOUT = 120


def error_reply(request_id, code, message):
    return {'jsonrpc': '2.0', 'id': request_id, 'error': {'code': code, 'message': message}}


def forward(line: str, url: str, key: str):
    """Send one line to the server. Returns the reply text to print, or None when there is nothing to say."""
    try:
        message = json.loads(line)
    except ValueError:
        return json.dumps(error_reply(None, -32700, 'Parse error'))
    request_id = message.get('id') if isinstance(message, dict) else None
    request = urllib.request.Request(
        url,
        data=line.encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            if response.status == 202:
                return None
            body = response.read(MAX_LINE).decode('utf-8')
            return json.dumps(json.loads(body)) if body.strip() else None
    except urllib.error.HTTPError as exc:
        detail = ''
        try:
            detail = json.loads(exc.read(2000).decode('utf-8')).get('detail', '')
        except Exception:
            pass
        reason = {401: 'The API key was not accepted.', 403: 'Access was refused.', 429: 'Too many requests.'}.get(
            exc.code, f'The server answered {exc.code}.'
        )
        if message.get('id') is None if isinstance(message, dict) else True:
            return None
        return json.dumps(error_reply(request_id, -32000, f'{reason} {str(detail)[:200]}'.strip()))
    except Exception as exc:
        if isinstance(message, dict) and 'id' in message:
            return json.dumps(error_reply(request_id, -32000, f'Could not reach Zea: {type(exc).__name__}'))
        return None


def main():
    parser = argparse.ArgumentParser(description='Zea Computer Use MCP bridge (stdio)')
    parser.add_argument('--server', required=True, help='Your Zea address, e.g. http://localhost:3000')
    args = parser.parse_args()
    key = os.environ.get('ZEA_API_KEY', '').strip()
    if not key:
        raise SystemExit('Set the ZEA_API_KEY environment variable (Zea > Settings > Account > API keys).')
    url = args.server.rstrip('/') + ENDPOINT
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        reply = forward(line, url, key)
        if reply is not None:
            sys.stdout.write(reply + '\n')
            sys.stdout.flush()


if __name__ == '__main__':
    main()
