"""Word and PDF reports built from Markdown: title, headings, lists, tables, clickable links, page numbers."""

from __future__ import annotations

import datetime
import io
import os

from open_webui.utils.cowork_markdown import parse_blocks, parse_inline, plain_text

BRAND = '173E33'
BRAND_RGB = (23, 62, 51)
MAX_TABLE_CELLS = 5000


# ---------------------------------------------------------------- Word


def _add_hyperlink(paragraph, text: str, url: str, bold=False, italic=False):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    rel = paragraph.part.relate_to(
        url, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', is_external=True
    )
    link = OxmlElement('w:hyperlink')
    link.set(qn('r:id'), rel)
    run = OxmlElement('w:r')
    props = OxmlElement('w:rPr')
    color = OxmlElement('w:color')
    color.set(qn('w:val'), '0563C1')
    underline = OxmlElement('w:u')
    underline.set(qn('w:val'), 'single')
    props.append(color)
    props.append(underline)
    if bold:
        props.append(OxmlElement('w:b'))
    if italic:
        props.append(OxmlElement('w:i'))
    run.append(props)
    node = OxmlElement('w:t')
    node.text = text
    node.set(qn('xml:space'), 'preserve')
    run.append(node)
    link.append(run)
    paragraph._p.append(link)


def _add_runs(paragraph, text: str, force_bold=False) -> None:
    from docx.shared import Pt

    for run_text, style in parse_inline(text):
        if style.get('link'):
            _add_hyperlink(paragraph, run_text, style['link'], bold=force_bold)
            continue
        run = paragraph.add_run(run_text)
        run.bold = True if (force_bold or style.get('bold')) else None
        run.italic = True if style.get('italic') else None
        if style.get('code'):
            run.font.name = 'Consolas'
            run.font.size = Pt(10)


def _shade(cell, hex_fill: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    props = cell._tc.get_or_add_tcPr()
    shading = OxmlElement('w:shd')
    shading.set(qn('w:val'), 'clear')
    shading.set(qn('w:color'), 'auto')
    shading.set(qn('w:fill'), hex_fill)
    props.append(shading)


def _page_number_footer(doc) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    paragraph = doc.sections[0].footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    for kind, text in (('begin', None), (None, 'PAGE'), ('end', None)):
        if kind:
            element = OxmlElement('w:fldChar')
            element.set(qn('w:fldCharType'), kind)
        else:
            element = OxmlElement('w:instrText')
            element.set(qn('xml:space'), 'preserve')
            element.text = text
        run._r.append(element)


def build_docx(title: str, content: str) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    doc.styles['Normal'].font.name = 'Calibri'
    doc.styles['Normal'].font.size = Pt(11)
    doc.add_heading(title, 0)
    cells_used = 0
    for block in parse_blocks(content):
        kind = block['type']
        if kind == 'heading':
            doc.add_heading(plain_text(block['text']), level=min(block['level'], 3))
        elif kind == 'bullet':
            paragraph = doc.add_paragraph(
                style='List Bullet' if block['level'] == 0 else f'List Bullet {min(block["level"] + 1, 3)}'
            )
            _add_runs(paragraph, block['text'])
        elif kind == 'number':
            paragraph = doc.add_paragraph(
                style='List Number' if block['level'] == 0 else f'List Number {min(block["level"] + 1, 3)}'
            )
            _add_runs(paragraph, block['text'])
        elif kind == 'quote':
            paragraph = doc.add_paragraph(style='Intense Quote' if 'Intense Quote' in doc.styles else 'Normal')
            _add_runs(paragraph, block['text'])
        elif kind == 'code':
            paragraph = doc.add_paragraph()
            run = paragraph.add_run(block['text'])
            run.font.name = 'Consolas'
            run.font.size = Pt(9.5)
        elif kind == 'rule':
            doc.add_paragraph('_' * 60)
        elif kind == 'table':
            rows = block['rows']
            cells_used += len(rows) * len(rows[0])
            if cells_used > MAX_TABLE_CELLS:
                raise ValueError('The document has too many table cells.')
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = 'Table Grid'
            for r_index, row in enumerate(rows):
                for c_index, value in enumerate(row):
                    cell = table.cell(r_index, c_index)
                    cell.text = ''
                    paragraph = cell.paragraphs[0]
                    _add_runs(paragraph, value, force_bold=r_index == 0)
                    if r_index == 0:
                        _shade(cell, BRAND)
                        for run in paragraph.runs:
                            run.font.color.rgb = RGBColor(255, 255, 255)
            doc.add_paragraph()
        else:
            _add_runs(doc.add_paragraph(), block['text'])
    _page_number_footer(doc)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- PDF

_FONT_SETS = [
    # (regular, bold, italic, bold italic)
    (
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf',
    ),
    (
        '/usr/share/fonts/dejavu/DejaVuSans.ttf',
        '/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf',
        '/usr/share/fonts/dejavu/DejaVuSans-Oblique.ttf',
        '/usr/share/fonts/dejavu/DejaVuSans-BoldOblique.ttf',
    ),
    (
        r'C:\Windows\Fonts\arial.ttf',
        r'C:\Windows\Fonts\arialbd.ttf',
        r'C:\Windows\Fonts\ariali.ttf',
        r'C:\Windows\Fonts\arialbi.ttf',
    ),
    (
        '/Library/Fonts/Arial.ttf',
        '/Library/Fonts/Arial Bold.ttf',
        '/Library/Fonts/Arial Italic.ttf',
        '/Library/Fonts/Arial Bold Italic.ttf',
    ),
]

_ASCII = str.maketrans(
    {
        '\u2018': "'",
        '\u2019': "'",
        '\u201c': '"',
        '\u201d': '"',
        '\u2013': '-',
        '\u2014': '-',
        '\u2026': '...',
        '\u2022': '*',
        '\u00a0': ' ',
        '\u2192': '->',
        '\u2713': 'v',
        '\u2714': 'v',
        '\u2717': 'x',
    }
)


def _find_fonts():
    """(regular, bold, italic, bold italic). Regular and bold are required; a missing italic reuses upright text."""
    for regular, bold, italic, bold_italic in _FONT_SETS:
        if os.path.isfile(regular) and os.path.isfile(bold):
            return (
                regular,
                bold,
                italic if os.path.isfile(italic) else regular,
                bold_italic if os.path.isfile(bold_italic) else bold,
            )
    return None


def build_pdf(title: str, content: str) -> bytes:
    """Raises ImportError when fpdf2 is not installed, so the caller can fall back to the plain writer."""
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    fonts = _find_fonts()

    class Report(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font(family, '', 8)
            self.set_text_color(120, 120, 120)
            self.cell(0, 8, f'Page {self.page_no()}', align='C')

    pdf = Report(format='A4')
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, margin=18)
    pdf.set_title(title[:200])
    if fonts:
        family = 'ReportSans'
        for style, path in zip(('', 'B', 'I', 'BI'), fonts):
            pdf.add_font(family, style, path)
    else:
        family = 'Helvetica'

    def clean(value: str) -> str:
        return value if fonts else value.translate(_ASCII).encode('latin-1', errors='replace').decode('latin-1')

    def runs(text: str, size: float, base_style='', color=(30, 30, 30)):
        for run_text, style in parse_inline(text):
            emphasis = base_style + ('B' if style.get('bold') else '') + ('I' if style.get('italic') else '')
            emphasis = ''.join(sorted(set(emphasis)))
            if style.get('link'):
                pdf.set_text_color(5, 99, 193)
                pdf.set_font(family, emphasis, size)
                pdf.write(size * 0.5, clean(run_text), link=style['link'])
            else:
                pdf.set_text_color(*color)
                pdf.set_font(family, emphasis, size)
                pdf.write(size * 0.5, clean(run_text))
        pdf.ln(size * 0.5)

    pdf.add_page()
    pdf.set_font(family, 'B', 22)
    pdf.set_text_color(*BRAND_RGB)
    pdf.multi_cell(0, 10, clean(title), new_x='LMARGIN', new_y='NEXT')
    pdf.set_draw_color(*BRAND_RGB)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.w - pdf.r_margin, pdf.get_y() + 1)
    pdf.set_font(family, '', 9)
    pdf.set_text_color(120, 120, 120)
    pdf.ln(4)
    pdf.cell(
        0, 6, f'Prepared {datetime.date.today().strftime("%d %b %Y")}  |  Zea Cowork', new_x='LMARGIN', new_y='NEXT'
    )
    pdf.ln(3)

    cells_used = 0
    for block in parse_blocks(content):
        kind = block['type']
        if kind == 'heading':
            size = {1: 16, 2: 13.5, 3: 12, 4: 11}[block['level']]
            pdf.ln(3)
            pdf.set_text_color(*BRAND_RGB)
            pdf.set_font(family, 'B', size)
            pdf.multi_cell(0, size * 0.55, clean(plain_text(block['text'])), new_x='LMARGIN', new_y='NEXT')
            pdf.ln(1)
        elif kind in ('bullet', 'number'):
            indent = 5 + block['level'] * 6
            marker = (
                '-' if kind == 'bullet' and block['level'] else ('\u2022' if kind == 'bullet' else f'{block["n"]}.')
            )
            pdf.set_x(pdf.l_margin + indent)
            pdf.set_font(family, '', 11)
            pdf.set_text_color(30, 30, 30)
            pdf.write(5.5, clean(marker + ' '))
            runs(block['text'], 11)
        elif kind == 'quote':
            pdf.set_x(pdf.l_margin + 6)
            runs(block['text'], 11, 'I', (90, 90, 90))
        elif kind == 'code':
            pdf.set_font('Courier', '', 9)
            pdf.set_text_color(40, 40, 40)
            pdf.multi_cell(
                0, 4.6, block['text'].translate(_ASCII).encode('latin-1', 'replace').decode('latin-1'), fill=False
            )
            pdf.ln(1)
        elif kind == 'rule':
            pdf.set_draw_color(190, 190, 190)
            pdf.line(pdf.l_margin, pdf.get_y() + 2, pdf.w - pdf.r_margin, pdf.get_y() + 2)
            pdf.ln(5)
        elif kind == 'table':
            rows = block['rows']
            cells_used += len(rows) * len(rows[0])
            if cells_used > MAX_TABLE_CELLS:
                raise ValueError('The document has too many table cells.')
            pdf.set_font(family, '', 9.5)
            pdf.set_text_color(30, 30, 30)
            pdf.ln(1)
            with pdf.table(
                headings_style=FontFace(emphasis='BOLD', color=(255, 255, 255), fill_color=BRAND_RGB),
                line_height=5.2,
                padding=1.5,
                text_align='LEFT',
                borders_layout='ALL',
            ) as table:
                for row in rows:
                    line = table.row()
                    for value in row:
                        line.cell(clean(plain_text(value)))
            pdf.ln(3)
        else:
            runs(block['text'], 11)
            pdf.ln(1.5)
    return bytes(pdf.output())
