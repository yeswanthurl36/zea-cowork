"""Bounded, deterministic workplace file generation; no model-authored code is executed."""

import csv
import io
import math
import re
import textwrap

MIME_TYPES = {
    'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'pdf': 'application/pdf',
    'csv': 'text/csv',
}


def filename_for(title: str, fmt: str) -> str:
    return (re.sub(r'[^a-zA-Z0-9_-]+', '-', title).strip('-')[:100] or 'zea-document') + '.' + fmt


def table_rows(content: str) -> list[list[str]]:
    lines = content.splitlines()
    if len(lines) > 1000:
        raise ValueError('A file may contain at most 1,000 rows.')
    rows = list(csv.reader(io.StringIO(content))) if any(',' in line for line in lines) else [[line] for line in lines]
    if any(len(row) > 40 for row in rows):
        raise ValueError('A spreadsheet may contain at most 40 columns.')
    return rows or [['']]


def _csv_cell(value: str) -> str:
    # Prevent spreadsheet programs from interpreting untrusted text as formulas.
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value


def _spreadsheet(title: str, rows: list[list[str]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = 'Zea Cowork'
    ws.append([title])
    ws['A1'].data_type = 's'
    ws['A1'].font = Font(bold=True, color='173E33', size=16)
    for ri, row in enumerate(rows, start=3):
        for ci, value in enumerate(row, start=1):
            raw = str(value)
            # Infer ordinary numbers, not identifiers with leading zeroes or arbitrary formulas.
            number = None
            if ri > 3 and re.fullmatch(r'-?(?:0|[1-9]\d*)(?:\.\d+)?', raw):
                try:
                    number = float(raw) if '.' in raw else int(raw)
                    if not math.isfinite(number) or abs(number) > 10**15:
                        number = None
                except (OverflowError, ValueError):
                    number = None
            cell = ws.cell(ri, ci, number if number is not None else raw)
            if number is None:
                cell.data_type = 's'
            cell.alignment = Alignment(vertical='top', wrap_text=True)
            if ri == 3:
                cell.fill = PatternFill('solid', fgColor='173E33')
                cell.font = Font(bold=True, color='FFFFFF')
    width = max(len(row) for row in rows)
    for ci in range(1, width + 1):
        max_chars = max((len(row[ci - 1]) for row in rows if len(row) >= ci), default=12)
        ws.column_dimensions[get_column_letter(ci)].width = min(55, max(16, max_chars + 3))
    ws.freeze_panes = 'A4'
    if len(rows) > 1:
        ws.auto_filter.ref = f'A3:{get_column_letter(width)}{len(rows) + 2}'
    if rows[0] == ['Task', 'Status', 'Priority', 'Due date', 'Description']:
        summary = wb.create_sheet('Summary')
        summary.append(['Status', 'Count'])
        for index, (label, status) in enumerate(
            [('To do', 'todo'), ('In progress', 'in_progress'), ('Blocked', 'blocked'), ('Completed', 'done')], start=2
        ):
            summary.cell(index, 1, label)
            summary.cell(index, 2, f'=COUNTIF(\'Zea Cowork\'!B4:B{max(4, len(rows) + 2)},"{status}")')
        summary.column_dimensions['A'].width = 22
        summary.column_dimensions['B'].width = 15
        chart = BarChart()
        chart.title = 'Task status'
        chart.add_data(Reference(summary, min_col=2, min_row=1, max_row=5), titles_from_data=True)
        chart.set_categories(Reference(summary, min_col=1, min_row=2, max_row=5))
        summary.add_chart(chart, 'D2')
    elif width >= 2 and 3 <= len(rows) <= 50 and all(ws.cell(ri, 2).data_type == 'n' for ri in range(4, len(rows) + 3)):
        chart = BarChart()
        chart.title = str(rows[0][1] if len(rows[0]) > 1 else 'Values')
        chart.add_data(Reference(ws, min_col=2, min_row=3, max_row=len(rows) + 2), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=4, max_row=len(rows) + 2))
        ws.add_chart(chart, f'{get_column_letter(width + 2)}3')
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _document(title: str, content: str) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(title, 0)
    for line in content.splitlines():
        if line.startswith('# '):
            doc.add_heading(line[2:], level=1)
        elif line.startswith('- '):
            doc.add_paragraph(line[2:], style='List Bullet')
        else:
            doc.add_paragraph(line)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _slides(title: str, content: str) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = title
    slide.placeholders[1].text = 'Zea Cowork | Internal workspace'
    # Blank-line-separated paragraphs become slides, with long blocks split into pages.
    blocks = [block.strip() for block in content.split('\n\n') if block.strip()]
    for bi, block in enumerate(blocks or [''], start=1):
        lines = block.splitlines()
        heading = lines[0].lstrip('# ').strip()[:100] if len(lines) > 1 else f'Section {bi}'
        body = lines[1:] if len(lines) > 1 else lines
        wrapped = [part for line in body for part in (textwrap.wrap(line, 90) or [''])]
        for offset in range(0, max(1, len(wrapped)), 8):
            if len(prs.slides) >= 100:
                raise ValueError('Presentations may contain at most 100 slides.')
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = heading + (' (continued)' if offset else '')
            slide.shapes.title.text_frame.paragraphs[0].font.color.rgb = RGBColor.from_string('173E33')
            tf = slide.placeholders[1].text_frame
            for i, item in enumerate(wrapped[offset : offset + 8]):
                paragraph = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                paragraph.text = item.lstrip('- ')
                paragraph.font.size = Pt(18)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def _pdf(title: str, content: str) -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    lines = [title, ''] + [part for line in content.splitlines() for part in (textwrap.wrap(line, 90) or [''])]

    # Standard Helvetica PDF text uses Windows-1252; unavailable glyphs are replaced.
    def pdf_text(value):
        return (
            value.encode('cp1252', errors='replace').replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')
        )

    for offset in range(0, len(lines), 45):
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject('/Resources')] = DictionaryObject(
            {
                NameObject('/Font'): DictionaryObject(
                    {
                        NameObject('/F1'): DictionaryObject(
                            {
                                NameObject('/Type'): NameObject('/Font'),
                                NameObject('/Subtype'): NameObject('/Type1'),
                                NameObject('/BaseFont'): NameObject('/Helvetica'),
                                NameObject('/Encoding'): NameObject('/WinAnsiEncoding'),
                            }
                        )
                    }
                )
            }
        )
        text = (
            b'BT /F1 11 Tf 16 TL 46 746 Td\n'
            + b'\n'.join(b'(' + pdf_text(line) + b') Tj T*' for line in lines[offset : offset + 45])
            + b'\nET'
        )
        stream = DecodedStreamObject()
        stream.set_data(text)
        page.replace_contents(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def generate_artifact(title: str, content: str, fmt: str, rows: list[list[str]] | None = None) -> bytes:
    if fmt == 'xlsx':
        result = _spreadsheet(title, rows if rows is not None else table_rows(content))
    elif fmt == 'csv':
        out = io.StringIO(newline='')
        csv.writer(out).writerows(
            [_csv_cell(str(item)) for item in row] for row in (rows if rows is not None else table_rows(content))
        )
        result = out.getvalue().encode('utf-8-sig')
    elif fmt == 'docx':
        result = _document(title, content)
    elif fmt == 'pptx':
        result = _slides(title, content)
    elif fmt == 'pdf':
        result = _pdf(title, content)
    else:
        raise ValueError('Unsupported file format.')
    if len(result) > 10 * 1024 * 1024:
        raise ValueError('Generated file exceeds the 10 MB limit.')
    return result
