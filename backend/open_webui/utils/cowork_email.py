"""Turn a generated file into email-ready HTML (inline styles, real tables) for pasting into Outlook / Gmail."""

from __future__ import annotations

import csv
import datetime
import html
import io
import re

MAX_CELLS = 20_000
EMAIL_FORMATS = ('xlsx', 'csv', 'docx')

_TABLE = (
    'border-collapse:collapse;font-family:Calibri,Arial,sans-serif;font-size:11pt;border:1px solid #bfbfbf;margin:6px 0'
)
_REF = re.compile(r'^\$?([A-Z]{1,3})\$?(\d+)$')


def _esc(value) -> str:
    return html.escape(str(value), quote=True).replace('\n', '<br>')


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f'{value:.2f}'.rstrip('0').rstrip('.')


def _is_time_format(fmt: str) -> bool:
    low = (fmt or '').lower()
    return ('h' in low and ':' in low) or 'am/pm' in low


def _format_value(value, number_format: str) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime.datetime):
        if value.time() == datetime.time(0, 0):
            return value.strftime('%d-%m-%Y')
        return value.strftime('%d-%m-%Y %I:%M %p')
    if isinstance(value, datetime.date):
        return value.strftime('%d-%m-%Y')
    if isinstance(value, datetime.time):
        return value.strftime('%I:%M %p') if 'am/pm' in (number_format or '').lower() else value.strftime('%H:%M')
    if isinstance(value, datetime.timedelta):
        minutes = round(value.total_seconds() / 60)
        return f'{minutes // 60}:{minutes % 60:02d}'
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, (int, float)):
        return _number(value)
    return str(value)


def _as_minutes(value):
    if isinstance(value, datetime.time):
        return value.hour * 60 + value.minute + value.second / 60
    if isinstance(value, datetime.datetime):
        return value.hour * 60 + value.minute + value.second / 60
    if isinstance(value, datetime.timedelta):
        return value.total_seconds() / 60
    return None


def _evaluate(ws, formula: str, depth: int = 0):
    """Small, safe evaluator for the formulas reports use: =A1-B1, =A1+B1 and =SUM(A1:A5). Else None."""
    body = formula.lstrip('=').strip()
    if depth > 3:
        return None
    sum_match = re.fullmatch(r'SUM\(\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)\)', body, re.I)
    if sum_match:
        c1, r1, c2, r2 = sum_match.groups()
        total = 0.0
        for row in ws[f'{c1.upper()}{r1}:{c2.upper()}{r2}']:
            for cell in row:
                value = cell.value
                if isinstance(value, str) and value.startswith('='):
                    value = _evaluate(ws, value, depth + 1)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    total += value
        return total
    op = re.fullmatch(r'(\$?[A-Z]{1,3}\$?\d+)\s*([-+])\s*(\$?[A-Z]{1,3}\$?\d+)', body, re.I)
    if not op:
        return None
    values = []
    for ref in (op.group(1), op.group(3)):
        match = _REF.match(ref.upper())
        if not match:
            return None
        value = ws[f'{match.group(1)}{match.group(2)}'].value
        if isinstance(value, str) and value.startswith('='):
            value = _evaluate(ws, value, depth + 1)
        values.append(value)
    a, b = values
    ma, mb = _as_minutes(a), _as_minutes(b)
    if ma is not None and mb is not None:
        return datetime.timedelta(minutes=(ma - mb) if op.group(2) == '-' else (ma + mb))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a - b if op.group(2) == '-' else a + b
    return None


def _color(color) -> str | None:
    rgb = getattr(color, 'rgb', None)
    if isinstance(rgb, str) and len(rgb) in (6, 8) and re.fullmatch(r'[0-9A-Fa-f]+', rgb):
        return f'#{rgb[-6:]}'
    return None


def _is_dark(hex_color: str) -> bool:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


def _xlsx_html(data: bytes) -> tuple[str, str]:
    from openpyxl import load_workbook

    ws = load_workbook(io.BytesIO(data)).active
    if ws is None or ws.max_row < 1:
        raise ValueError('This workbook is empty.')
    if ws.max_row * max(ws.max_column, 1) > MAX_CELLS:
        raise ValueError('This sheet is too large to copy for email. Download it instead.')
    rows = [row for row in ws.iter_rows() if any(c.value not in (None, '') for c in row)]
    first = min(c.column for row in rows for c in row if c.value not in (None, ''))
    last = max(c.column for row in rows for c in row if c.value not in (None, ''))
    out, text = [f'<table border="1" cellspacing="0" cellpadding="5" style="{_TABLE}">'], []
    for row in rows:
        cells, plain = [], []
        for cell in row[first - 1 : last]:
            value = cell.value
            if isinstance(value, str) and value.startswith('='):
                evaluated = _evaluate(ws, value)
                value = evaluated if evaluated is not None else ''
            shown = _format_value(value, cell.number_format)
            style = ['border:1px solid #bfbfbf', 'vertical-align:top']
            fill, bg = cell.fill, None
            if fill is not None and fill.fill_type == 'solid':
                bg = _color(fill.fgColor)
                if bg:
                    style.append(f'background-color:{bg}')
            font = cell.font
            fg = _color(font.color) if font is not None and font.color is not None else None
            if font is not None and font.bold:
                style.append('font-weight:bold')
            if fg:
                style.append(f'color:{fg}')
            elif bg and _is_dark(bg):
                # The text colour is a theme colour (usually white on a dark header), so state it explicitly.
                style.append('color:#ffffff')
            horizontal = cell.alignment.horizontal if cell.alignment else None
            if horizontal in ('left', 'center', 'right'):
                style.append(f'text-align:{horizontal}')
            cells.append(f'<td style="{";".join(style)}">{_esc(shown)}</td>')
            plain.append(shown.replace('\t', ' ').replace('\n', ' '))
        out.append('<tr>' + ''.join(cells) + '</tr>')
        text.append('\t'.join(plain))
    out.append('</table>')
    return ''.join(out), '\n'.join(text)


def _csv_html(data: bytes) -> tuple[str, str]:
    rows = list(csv.reader(io.StringIO(data.decode('utf-8-sig', errors='replace'))))
    if not rows:
        raise ValueError('This file is empty.')
    if sum(len(r) for r in rows) > MAX_CELLS:
        raise ValueError('This file is too large to copy for email. Download it instead.')
    out = [f'<table border="1" cellspacing="0" cellpadding="5" style="{_TABLE}">']
    for index, row in enumerate(rows):
        tag_style = 'border:1px solid #bfbfbf;vertical-align:top' + (
            ';font-weight:bold;background-color:#f2f2f2' if index == 0 else ''
        )
        out.append('<tr>' + ''.join(f'<td style="{tag_style}">{_esc(c)}</td>' for c in row) + '</tr>')
    out.append('</table>')
    return ''.join(out), '\n'.join('\t'.join(c.replace('\t', ' ') for c in r) for r in rows)


def _docx_html(data: bytes) -> tuple[str, str]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(io.BytesIO(data))
    out, text = [], []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit('}', 1)[-1]
        if tag == 'p':
            para = Paragraph(child, doc)
            content = para.text.strip()
            if not content:
                continue
            style = (para.style.name or '').lower() if para.style is not None else ''
            if style.startswith('heading') or style == 'title':
                level = 1 if style == 'title' else min(max(int(style[-1]) if style[-1:].isdigit() else 2, 1), 4)
                out.append(
                    f'<h{level} style="font-family:Calibri,Arial,sans-serif;margin:12px 0 4px">{_esc(content)}</h{level}>'
                )
            elif 'list' in style:
                out.append(f'<p style="margin:2px 0 2px 18px">&bull; {_esc(content)}</p>')
            else:
                out.append(f'<p style="font-family:Calibri,Arial,sans-serif;margin:4px 0">{_esc(content)}</p>')
            text.append(content)
        elif tag == 'tbl':
            table = Table(child, doc)
            out.append(f'<table border="1" cellspacing="0" cellpadding="5" style="{_TABLE}">')
            for r_index, row in enumerate(table.rows):
                cell_style = 'border:1px solid #bfbfbf;vertical-align:top' + (
                    ';font-weight:bold;background-color:#f2f2f2' if r_index == 0 else ''
                )
                values = [c.text.strip() for c in row.cells]
                out.append('<tr>' + ''.join(f'<td style="{cell_style}">{_esc(v)}</td>' for v in values) + '</tr>')
                text.append('\t'.join(v.replace('\t', ' ').replace('\n', ' ') for v in values))
            out.append('</table>')
    if not out:
        raise ValueError('This document is empty.')
    return ''.join(out), '\n'.join(text)


def artifact_to_email(data: bytes, fmt: str) -> dict:
    """Return {'html': ..., 'text': ...} for pasting into an email."""
    if fmt == 'xlsx':
        body, text = _xlsx_html(data)
    elif fmt == 'csv':
        body, text = _csv_html(data)
    elif fmt == 'docx':
        body, text = _docx_html(data)
    else:
        raise ValueError('Copy for email works for Excel, CSV and Word files. Download this one instead.')
    return {'html': f'<div style="font-family:Calibri,Arial,sans-serif">{body}</div>', 'text': text}
