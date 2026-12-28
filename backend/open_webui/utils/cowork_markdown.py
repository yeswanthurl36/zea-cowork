"""A small Markdown reader for generated documents (Word, PDF): headings, lists, tables, links, bold, italic."""

from __future__ import annotations

import re

MAX_BLOCKS = 5000

_HEADING = re.compile(r'^(#{1,6})\s+(.*\S)\s*$')
_BULLET = re.compile(r'^(\s*)[-*+•]\s+(.*\S)\s*$')
_NUMBERED = re.compile(r'^(\s*)(\d{1,3})[.)]\s+(.*\S)\s*$')
_RULE = re.compile(r'^\s*([-*_])(\s*\1){2,}\s*$')
_TABLE_SEPARATOR = re.compile(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$')

_INLINE = re.compile(
    r'(?P<link>\[(?P<ltext>[^\]\n]+)\]\((?P<url>https?://[^)\s]+)\))'
    r'|(?P<bold>\*\*(?P<btext>.+?)\*\*|__(?P<btext2>.+?)__)'
    r'|(?P<code>`(?P<ctext>[^`\n]+)`)'
    r'|(?P<italic>(?<![\w*])\*(?P<itext>[^*\n]+?)\*(?![\w*])|(?<![\w_])_(?P<itext2>[^_\n]+?)_(?![\w_]))'
    r'|(?P<bare>https?://[^\s<>)\]]+[^\s<>)\].,;:!?])'
)


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith('|'):
        line = line[1:]
    if line.endswith('|'):
        line = line[:-1]
    return [cell.strip() for cell in line.split('|')]


def parse_inline(text: str) -> list[tuple[str, dict]]:
    """Split text into (text, style) runs; style may hold bold, italic, code and link."""
    runs: list[tuple[str, dict]] = []
    position = 0
    for match in _INLINE.finditer(text):
        if match.start() > position:
            runs.append((text[position : match.start()], {}))
        if match.group('link'):
            runs.append((match.group('ltext'), {'link': match.group('url')}))
        elif match.group('bold'):
            inner = match.group('btext') or match.group('btext2')
            runs.append((inner, {'bold': True}))
        elif match.group('code'):
            runs.append((match.group('ctext'), {'code': True}))
        elif match.group('italic'):
            runs.append((match.group('itext') or match.group('itext2'), {'italic': True}))
        else:
            runs.append((match.group('bare'), {'link': match.group('bare')}))
        position = match.end()
    if position < len(text):
        runs.append((text[position:], {}))
    return runs or [('', {})]


def plain_text(text: str) -> str:
    return ''.join(run for run, _ in parse_inline(text))


def parse_blocks(content: str) -> list[dict]:
    """Blocks: heading, paragraph, bullet, number, table, quote, rule, code. Every plain line is its own paragraph."""
    lines = (content or '').replace('\r\n', '\n').replace('\r', '\n').split('\n')
    blocks: list[dict] = []
    index = 0
    while index < len(lines) and len(blocks) < MAX_BLOCKS:
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        if line.strip().startswith('```'):
            index += 1
            code = []
            while index < len(lines) and not lines[index].strip().startswith('```'):
                code.append(lines[index])
                index += 1
            index += 1
            blocks.append({'type': 'code', 'text': '\n'.join(code)})
            continue
        if '|' in line and index + 1 < len(lines) and _TABLE_SEPARATOR.match(lines[index + 1]):
            header = _split_row(line)
            rows = [header]
            index += 2
            while index < len(lines) and '|' in lines[index] and lines[index].strip():
                row = _split_row(lines[index])
                rows.append((row + [''] * len(header))[: len(header)])
                index += 1
            blocks.append({'type': 'table', 'rows': rows})
            continue
        if _RULE.match(line):
            blocks.append({'type': 'rule'})
        elif match := _HEADING.match(line):
            blocks.append({'type': 'heading', 'level': min(len(match.group(1)), 4), 'text': match.group(2)})
        elif match := _BULLET.match(line):
            blocks.append(
                {'type': 'bullet', 'level': min(len(match.group(1).expandtabs(4)) // 2, 3), 'text': match.group(2)}
            )
        elif match := _NUMBERED.match(line):
            blocks.append(
                {
                    'type': 'number',
                    'level': min(len(match.group(1).expandtabs(4)) // 2, 3),
                    'n': match.group(2),
                    'text': match.group(3),
                }
            )
        elif line.lstrip().startswith('>'):
            blocks.append({'type': 'quote', 'text': line.lstrip()[1:].strip()})
        else:
            blocks.append({'type': 'paragraph', 'text': line.strip()})
        index += 1
    return blocks
