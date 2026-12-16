"""Seed the Workspace with commonly used prompts, tools and skills.

Create an API key (Admin > Settings > Authentication > enable API Keys, then
Settings > Account > API keys) and run (idempotent: existing items are skipped):

    docker cp scripts/seed_workspace.py open-webui:/tmp/seed_workspace.py
    docker exec -e OWUI_API_KEY=sk-... open-webui python /tmp/seed_workspace.py
"""

import asyncio
import json
import urllib.error
import urllib.request
from datetime import timedelta

BASE = 'http://127.0.0.1:8080/api/v1'

PROMPTS = [
    (
        'summarize',
        'Summarize',
        'Summarize the following text in 5 concise bullet points, then give a one-sentence TL;DR.\n\n{{text | textarea:required}}',
    ),
    (
        'explain',
        'Explain Simply',
        'Explain the following concept clearly for a {{audience | select:options=["beginner","intermediate","expert"]:default="beginner"}} audience. Use an analogy and one concrete example.\n\n{{topic | text:required}}',
    ),
    (
        'codereview',
        'Code Review',
        'Review the following code. Report, in order of severity: bugs, security issues, performance problems, readability/maintainability. Suggest concrete fixes with code.\n\n```\n{{code | textarea:required}}\n```',
    ),
    (
        'debug',
        'Debug an Error',
        'Help me debug this problem. Identify the most likely root cause, explain why it happens, and give a fix. List other possible causes to rule out.\n\nError / symptoms:\n{{error | textarea:required}}\n\nRelevant code / context:\n{{context | textarea}}',
    ),
    (
        'refactor',
        'Refactor Code',
        'Refactor the following code for clarity and maintainability without changing behaviour. Explain each change briefly.\n\n```\n{{code | textarea:required}}\n```',
    ),
    (
        'tests',
        'Write Unit Tests',
        'Write thorough unit tests for the following code using {{framework | text:default="pytest"}}. Cover normal cases, edge cases and error handling.\n\n```\n{{code | textarea:required}}\n```',
    ),
    (
        'rewrite',
        'Rewrite / Improve Writing',
        'Rewrite the following text to be clearer, more concise and {{tone | select:options=["professional","friendly","persuasive","casual"]:default="professional"}}. Keep the meaning. Return only the rewritten text.\n\n{{text | textarea:required}}',
    ),
    (
        'email',
        'Draft an Email',
        'Draft a {{tone | select:options=["professional","friendly","firm","apologetic"]:default="professional"}} email.\n\nRecipient: {{recipient | text}}\nPurpose and key points:\n{{points | textarea:required}}\n\nInclude a subject line.',
    ),
    (
        'translate',
        'Translate',
        'Translate the following text into {{language | text:required}}. Preserve tone and formatting. Return only the translation.\n\n{{text | textarea:required}}',
    ),
    (
        'brainstorm',
        'Brainstorm Ideas',
        'Brainstorm 10 distinct, creative ideas for: {{topic | text:required}}. For each give a one-line description and the main trade-off. Then recommend the top 2.',
    ),
    (
        'proscons',
        'Pros and Cons',
        'Give a balanced pros and cons analysis of: {{decision | textarea:required}}. Finish with a clear recommendation and the key assumptions behind it.',
    ),
    (
        'meeting',
        'Meeting Notes to Actions',
        'Turn these raw meeting notes into: 1) summary, 2) decisions made, 3) action items as a table (owner, task, due date), 4) open questions.\n\n{{notes | textarea:required}}',
    ),
    (
        'sql',
        'Write SQL',
        'Write a {{dialect | text:default="PostgreSQL"}} query for the following request. Explain it briefly and mention index or performance considerations.\n\nSchema:\n{{schema | textarea}}\n\nRequest:\n{{request | textarea:required}}',
    ),
    (
        'regex',
        'Write a Regex',
        'Write a regular expression for: {{goal | text:required}}. Give the pattern, a breakdown of each part, and 3 matching and 3 non-matching examples.',
    ),
    (
        'plan',
        'Step-by-Step Plan',
        'Create a practical step-by-step plan to achieve: {{goal | textarea:required}}. Include milestones, time estimates, risks and how to measure progress.',
    ),
]

SKILLS = [
    (
        'code-reviewer',
        'Code Reviewer',
        'Review code for bugs, security and maintainability.',
        '# Code Reviewer\n\nWhen asked to review code:\n\n1. Read all of the code before commenting.\n2. Report findings grouped by severity: **Critical** (bugs, security), **Major** (performance, correctness risks), **Minor** (style, naming).\n3. For each finding give: location, why it matters, and a concrete fix as a code snippet.\n4. Do not nitpick formatting that a linter would catch.\n5. End with a short summary and what is done well.\n',
    ),
    (
        'technical-writer',
        'Technical Writer',
        'Write clear documentation, READMEs and guides.',
        '# Technical Writer\n\nWhen writing documentation:\n\n- Lead with what the thing is and who it is for.\n- Use short sentences, active voice and consistent terminology.\n- Structure: Overview, Prerequisites, Quick start, Usage, Configuration, Troubleshooting.\n- Every command or code sample must be copy-pasteable and tested in your head for correctness.\n- Prefer numbered steps for procedures and tables for reference material.\n',
    ),
    (
        'data-analyst',
        'Data Analyst',
        'Analyse data and explain findings with evidence.',
        '# Data Analyst\n\nWhen given data or a question about data:\n\n1. Restate the question and state assumptions.\n2. Inspect data quality first (missing values, duplicates, outliers).\n3. Choose the simplest method that answers the question; show the calculation.\n4. Present results as a small table plus a 2-3 sentence takeaway.\n5. Distinguish correlation from causation and note limitations.\n',
    ),
    (
        'researcher',
        'Researcher',
        'Research a topic and produce a sourced, structured brief.',
        '# Researcher\n\nWhen researching a topic:\n\n1. Break the question into sub-questions.\n2. Gather evidence for each; prefer primary and recent sources.\n3. Cross-check claims across at least two sources and flag disagreements.\n4. Write a brief: key findings, evidence, uncertainties, recommended next steps.\n5. Cite sources inline and never invent a citation.\n',
    ),
    (
        'editor',
        'Editor',
        'Edit text for clarity, concision and tone.',
        "# Editor\n\nWhen editing text:\n\n- Preserve the author's meaning and voice.\n- Cut filler, fix grammar, tighten long sentences, remove repetition.\n- Show the edited version first, then a short list of the main changes and why.\n- Ask about audience and tone if unclear.\n",
    ),
    (
        'step-by-step-reasoner',
        'Step-by-Step Problem Solver',
        'Solve problems methodically and verify the answer.',
        '# Step-by-Step Problem Solver\n\n1. Restate the problem and list the givens and the goal.\n2. Break it into smaller steps and solve each in order, showing work.\n3. Check the result by an independent method or sanity check.\n4. State the final answer clearly on its own line.\n',
    ),
]

TOOLS = [
    (
        'calculator',
        'Calculator',
        'Safely evaluate math expressions.',
        '''"""
title: Calculator
description: Safely evaluate arithmetic and math expressions.
version: 1.0.0
"""

import ast
import math
import operator

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS = {n: getattr(math, n) for n in ("sqrt", "sin", "cos", "tan", "log", "log10", "exp", "floor", "ceil", "fabs")}
_CONSTS = {"pi": math.pi, "e": math.e}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError("Unsupported expression")


class Tools:
    def calculate(self, expression: str) -> str:
        """
        Evaluate a math expression, e.g. "(12.5 * 4) / 3 + sqrt(16)".
        :param expression: The arithmetic expression to evaluate.
        :return: The numeric result.
        """
        try:
            return str(_eval(ast.parse(expression, mode="eval").body))
        except Exception as e:
            return f"Error: {e}"
''',
    ),
    (
        'datetime_tools',
        'Date & Time',
        'Current date/time and date arithmetic.',
        '''"""
title: Date & Time
description: Get the current date and time in any timezone and compute date differences.
version: 1.0.0
"""

from datetime import datetime, date
from zoneinfo import ZoneInfo


class Tools:
    def current_datetime(self, timezone: str = "UTC") -> str:
        """
        Get the current date and time.
        :param timezone: IANA timezone name, e.g. "Asia/Kolkata", "America/New_York".
        :return: Current date, time and weekday in that timezone.
        """
        try:
            now = datetime.now(ZoneInfo(timezone))
        except Exception:
            return f"Unknown timezone: {timezone}"
        return now.strftime("%A, %d %B %Y, %H:%M:%S %Z")

    def days_between(self, start_date: str, end_date: str) -> str:
        """
        Number of days between two dates.
        :param start_date: Start date in YYYY-MM-DD format.
        :param end_date: End date in YYYY-MM-DD format.
        :return: The difference in days.
        """
        try:
            a = date.fromisoformat(start_date)
            b = date.fromisoformat(end_date)
        except ValueError:
            return "Dates must be in YYYY-MM-DD format."
        return f"{(b - a).days} days"
''',
    ),
    (
        'text_utils',
        'Text Utilities',
        'Word counts, hashes, UUIDs and JSON formatting.',
        '''"""
title: Text Utilities
description: Word/character counts, hashing, UUID generation and JSON validation.
version: 1.0.0
"""

import hashlib
import json
import re
import uuid


class Tools:
    def text_stats(self, text: str) -> str:
        """
        Count words, characters, sentences and estimate reading time.
        :param text: The text to analyse.
        :return: Statistics about the text.
        """
        words = len(re.findall(r"\\b\\w+\\b", text))
        sentences = len([s for s in re.split(r"[.!?]+", text) if s.strip()])
        return (
            f"Words: {words}\\nCharacters: {len(text)}\\nSentences: {sentences}\\n"
            f"Reading time: ~{max(1, round(words / 200))} min"
        )

    def hash_text(self, text: str, algorithm: str = "sha256") -> str:
        """
        Hash text.
        :param text: The text to hash.
        :param algorithm: One of md5, sha1, sha256, sha512.
        :return: The hex digest.
        """
        if algorithm not in ("md5", "sha1", "sha256", "sha512"):
            return "Unsupported algorithm."
        return hashlib.new(algorithm, text.encode()).hexdigest()

    def generate_uuid(self) -> str:
        """
        Generate a random UUID (version 4).
        :return: A new UUID.
        """
        return str(uuid.uuid4())

    def format_json(self, json_text: str) -> str:
        """
        Validate and pretty-print JSON.
        :param json_text: The JSON string.
        :return: Formatted JSON, or the parse error.
        """
        try:
            return json.dumps(json.loads(json_text), indent=2, ensure_ascii=False)
        except json.JSONDecodeError as e:
            return f"Invalid JSON: {e}"
''',
    ),
    (
        'web_page_reader',
        'Web Page Reader',
        'Fetch a URL and return its readable text.',
        '''"""
title: Web Page Reader
description: Fetch a web page and return its text content.
requirements: requests, beautifulsoup4
version: 1.0.0
"""

import requests
from bs4 import BeautifulSoup


class Tools:
    def read_url(self, url: str) -> str:
        """
        Fetch a web page and return its readable text (first 8000 characters).
        :param url: The http(s) URL to read.
        :return: The page text.
        """
        if not url.startswith(("http://", "https://")):
            return "URL must start with http:// or https://"
        try:
            r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
        except Exception as e:
            return f"Failed to fetch: {e}"
        soup = BeautifulSoup(r.text, "html.parser")
        for t in soup(["script", "style", "noscript"]):
            t.decompose()
        text = " ".join(soup.get_text(separator=" ").split())
        return text[:8000]
''',
    ),
    (
        'unit_converter',
        'Unit Converter',
        'Convert length, weight, temperature and data units.',
        '''"""
title: Unit Converter
description: Convert common units of length, mass, temperature and digital storage.
version: 1.0.0
"""

_LENGTH = {"mm": 0.001, "cm": 0.01, "m": 1, "km": 1000, "in": 0.0254, "ft": 0.3048, "yd": 0.9144, "mi": 1609.344}
_MASS = {"mg": 1e-6, "g": 0.001, "kg": 1, "lb": 0.45359237, "oz": 0.028349523125}
_DATA = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3, "tb": 1024**4}


class Tools:
    def convert(self, value: float, from_unit: str, to_unit: str) -> str:
        """
        Convert a value between units (length: mm cm m km in ft yd mi; mass: mg g kg lb oz;
        temperature: c f k; data: b kb mb gb tb).
        :param value: The number to convert.
        :param from_unit: Source unit.
        :param to_unit: Target unit.
        :return: The converted value.
        """
        f, t = from_unit.lower(), to_unit.lower()
        for table in (_LENGTH, _MASS, _DATA):
            if f in table and t in table:
                return f"{value} {f} = {value * table[f] / table[t]:.6g} {t}"
        if f in ("c", "f", "k") and t in ("c", "f", "k"):
            c = value if f == "c" else (value - 32) * 5 / 9 if f == "f" else value - 273.15
            out = c if t == "c" else c * 9 / 5 + 32 if t == "f" else c + 273.15
            return f"{value} {f} = {out:.4g} {t}"
        return "Unsupported or mismatched units."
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
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or 'null')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


async def get_token():
    from open_webui.models.users import Users
    from open_webui.utils.auth import create_token

    user = await Users.get_super_admin_user() or await Users.get_first_user()
    return create_token({'id': user.id}, timedelta(minutes=10))


def main():
    import os

    token = os.environ.get('OWUI_API_KEY') or asyncio.run(get_token())

    s, existing = call('GET', '/prompts/list?page=1', token)
    have = set()
    s2, allp = call('GET', '/prompts/', token)
    if isinstance(allp, list):
        have = {p.get('command', '').lstrip('/') for p in allp}
    for cmd, name, content in PROMPTS:
        if cmd in have:
            print('skip prompt', cmd)
            continue
        s, r = call(
            'POST', '/prompts/create', token, {'command': cmd, 'name': name, 'content': content, 'tags': ['common']}
        )
        print('prompt', cmd, s, '' if s == 200 else r)

    for sid, name, desc, content in SKILLS:
        s, r = call(
            'POST',
            '/skills/create',
            token,
            {'id': sid, 'name': name, 'description': desc, 'content': content, 'is_active': True},
        )
        print('skill', sid, s, '' if s == 200 else r)

    for tid, name, desc, content in TOOLS:
        s, r = call(
            'POST',
            '/tools/create',
            token,
            {'id': tid, 'name': name, 'content': content, 'meta': {'description': desc}, 'access_grants': []},
        )
        print('tool', tid, s, '' if s == 200 else r)


main()
