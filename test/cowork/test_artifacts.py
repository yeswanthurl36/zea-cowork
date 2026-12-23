import csv
import io
import unittest

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

from open_webui.utils.cowork_artifacts import generate_artifact


class ArtifactTests(unittest.TestCase):
    def test_all_formats(self):
        content = 'Name,Status\nExample,Done'
        excel = load_workbook(io.BytesIO(generate_artifact('Report', content, 'xlsx')))
        self.assertEqual(excel.active['B4'].value, 'Done')
        self.assertEqual(
            Document(io.BytesIO(generate_artifact('Report', content, 'docx'))).paragraphs[0].text, 'Report'
        )
        self.assertEqual(len(Presentation(io.BytesIO(generate_artifact('Report', content, 'pptx'))).slides), 2)
        self.assertIn(
            'Report', PdfReader(io.BytesIO(generate_artifact('Report', content, 'pdf'))).pages[0].extract_text()
        )
        self.assertEqual(
            list(csv.reader(io.StringIO(generate_artifact('Report', content, 'csv').decode('utf-8-sig'))))[1],
            ['Example', 'Done'],
        )

    def test_untrusted_text_is_not_a_formula(self):
        book = load_workbook(io.BytesIO(generate_artifact('=1+1', '=1+1\n=2+2', 'xlsx')))
        for cell in ['A1', 'A3', 'A4']:
            self.assertEqual(book.active[cell].data_type, 's')
        self.assertIn("'=1+1", generate_artifact('Report', '=1+1', 'csv').decode('utf-8-sig'))

    def test_numeric_sheet_and_chart(self):
        book = load_workbook(io.BytesIO(generate_artifact('Metrics', 'Month,Value\nJan,10\nFeb,20', 'xlsx')))
        self.assertEqual(book.active['B4'].value, 10)
        self.assertEqual(len(book.active._charts), 1)

    def test_task_summary(self):
        rows = [['Task', 'Status', 'Priority', 'Due date', 'Description'], ['Demo', 'done', 'normal', '', '']]
        book = load_workbook(io.BytesIO(generate_artifact('Tasks', '', 'xlsx', rows)))
        self.assertEqual(book['Summary']['B5'].data_type, 'f')
        self.assertEqual(len(book['Summary']._charts), 1)


def _invoice_template(footer=False):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = 'Invoice'
    ws['A1'] = 'ACME Ltd - Invoice'
    ws['A1'].font = Font(bold=True, size=18)
    for col, name in enumerate(['Item', 'Qty', 'Price', 'Total'], start=1):
        cell = ws.cell(3, col, name)
        cell.fill = PatternFill('solid', fgColor='FF0000')
        cell.font = Font(bold=True, color='FFFFFF')
    ws['A4'], ws['B4'], ws['C4'], ws['D4'] = 'Sample', 1, 9.5, '=B4*C4'
    ws['C4'].number_format = '0.00'
    ws['A4'].font = Font(italic=True)
    ws.column_dimensions['A'].width = 40
    ws.freeze_panes = 'A4'
    if footer:
        ws['A6'], ws['D6'] = 'Grand total', '=SUM(D4:D5)'
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


class TemplateTests(unittest.TestCase):
    def build(self, content, template):
        return load_workbook(io.BytesIO(generate_artifact('Invoice', content, 'xlsx', template=template)))

    def test_follows_template_layout_and_style(self):
        # Columns arrive in a different order than the template's; they are matched by name.
        book = self.build('Price,Item,Qty\n2.5,Pen,4\n10,Book,2', _invoice_template())
        ws = book.active
        self.assertEqual(ws.title, 'Invoice')
        self.assertEqual(ws['A1'].value, 'ACME Ltd - Invoice')
        self.assertEqual(ws['A3'].fill.fgColor.rgb, '00FF0000')
        self.assertEqual([ws.cell(3, c).value for c in range(1, 5)], ['Item', 'Qty', 'Price', 'Total'])
        self.assertEqual((ws['A4'].value, ws['B4'].value, ws['C4'].value), ('Pen', 4, 2.5))
        self.assertEqual((ws['A5'].value, ws['B5'].value, ws['C5'].value), ('Book', 2, 10))
        self.assertEqual(ws['C5'].number_format, '0.00')
        self.assertTrue(ws['A5'].font.italic)
        self.assertEqual(ws.column_dimensions['A'].width, 40)
        self.assertEqual(ws.freeze_panes, 'A4')
        # The template's per-row formula continues down the new rows.
        self.assertEqual((ws['D4'].value, ws['D5'].value), ('=B4*C4', '=B5*C5'))

    def test_extra_sample_rows_are_cleared(self):
        book = self.build('Item,Qty,Price\nOnly,1,3', _invoice_template())
        self.assertEqual(book.active['A4'].value, 'Only')
        self.assertIsNone(book.active['A5'].value)

    def test_unknown_column_is_added_with_header_style(self):
        book = self.build('Item,Qty,Notes\nPen,1,fragile', _invoice_template())
        ws = book.active
        self.assertEqual(ws['E3'].value, 'Notes')
        self.assertEqual(ws['E3'].fill.fgColor.rgb, '00FF0000')
        self.assertEqual(ws['E4'].value, 'fragile')

    def test_untrusted_text_stays_text(self):
        ws = self.build('Item,Qty\n=1+1,2', _invoice_template()).active
        self.assertEqual(ws['A4'].data_type, 's')
        self.assertEqual(ws['A4'].value, '=1+1')

    def test_footer_is_protected(self):
        template = _invoice_template(footer=True)
        ok = self.build('Item,Qty\nPen,1', template).active
        self.assertEqual(ok['A6'].value, 'Grand total')
        with self.assertRaises(ValueError):
            generate_artifact('Invoice', 'Item,Qty\na,1\nb,2\nc,3', 'xlsx', template=template)

    def test_rejects_bad_template_and_formats(self):
        with self.assertRaises(ValueError):
            generate_artifact('x', 'a,b\n1,2', 'xlsx', template=b'not an excel file')
        with self.assertRaises(ValueError):
            generate_artifact('x', 'a,b\n1,2', 'docx', template=_invoice_template())


if __name__ == '__main__':
    unittest.main()
