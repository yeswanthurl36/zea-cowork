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


if __name__ == '__main__':
    unittest.main()
