import csv
import datetime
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


def _mom_template():
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = 'MOM'
    ws['A1'], ws['A2'], ws['A3'] = 'Meeting title:', 'Date', 'Attendees'
    ws.merge_cells('B1:D1')
    ws['A5'], ws['B5'] = 'Notes', 'Owner'  # right of "Notes" is another label, so its value goes below
    for col, name in enumerate(['Action', 'Owner', 'Due'], start=1):
        ws.cell(8, col, name).fill = PatternFill('solid', fgColor='0000FF')
    ws['A9'], ws['B9'], ws['C9'] = 'Sample action', 'Nobody', 'Never'
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


EOD_HEADERS = [
    'Date',
    'Day',
    'Task Name',
    'Task Description',
    'Status',
    'Project Type',
    'Assigned By',
    'Emp Name',
    'Emp ID',
    'Team Name',
    'Start Time',
    'End Time',
    'Working Hours',
    'Next Step',
]


def _eod_template():
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill

    wb = Workbook()
    ws = wb.active
    for col, name in enumerate(EOD_HEADERS, start=1):
        ws.cell(1, col, name).fill = PatternFill('solid', fgColor='002060')
    sample = ['23-09-2026', 'Wednesday', 'Mention the task', 'Task Description', 'In Progress', 'Client Project']
    sample += ['Sathyamoorthy', 'Suriya M', 'URL 013', 'ZEA CRM Team', '05:01', '06:30', '01:29', '']
    for col, value in enumerate(sample, start=1):
        ws.cell(2, col, value)
    for col in (11, 12, 13):
        ws.cell(2, col).number_format = 'hh:mm'
    ws.cell(2, 1).number_format = 'dd-mm-yyyy'
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


EOD_CONTENT = (
    'Task Name,Task Description,Status,Project Type,Assigned By,Working Hours,Next Step\n'
    'Login bug,Fixed the login redirect,Completed,Client Project,Sathyamoorthy,2,Deploy\n'
    'PR reviews,Reviewed 3 pull requests,Completed,Internal,Sathyamoorthy,1.5,\n'
    'API sync,Started the CRM API sync,In Progress,Client Project,Sathyamoorthy,,Finish tomorrow\n'
    'Docs,Updated the setup guide,Completed,Internal,Sathyamoorthy,,'
)


class EodTemplateTests(unittest.TestCase):
    def setUp(self):
        self.context = {
            'date': datetime.date(2026, 9, 23),
            'name': 'Suriya M',
            'id': 'URL 013',
            'team': 'ZEA CRM Team',
        }
        self.schedule = {'start': datetime.time(9, 0), 'total_minutes': 480}

    def build(self, **overrides):
        args = {'template': _eod_template(), 'context': self.context, 'schedule': self.schedule, **overrides}
        return load_workbook(io.BytesIO(generate_artifact('EOD', EOD_CONTENT, 'xlsx', **args))).active

    def test_date_day_and_employee_are_filled_automatically(self):
        ws = self.build()
        for row in range(2, 6):
            self.assertEqual(ws.cell(row, 1).value, datetime.datetime(2026, 9, 23))
            self.assertEqual(ws.cell(row, 1).number_format, 'dd-mm-yyyy')
            self.assertEqual(
                [ws.cell(row, c).value for c in (2, 8, 9, 10)], ['Wednesday', 'Suriya M', 'URL 013', 'ZEA CRM Team']
            )
        self.assertEqual([ws.cell(2, c).value for c in (3, 5)], ['Login bug', 'Completed'])
        self.assertEqual(ws.cell(3, 14).value, None)

    def test_day_is_split_across_tasks(self):
        ws = self.build()
        spans = [(ws.cell(r, 11).value, ws.cell(r, 12).value, ws.cell(r, 13).value) for r in range(2, 6)]
        t = datetime.time
        # 2h + 1.5h are given; the other 4.5h is shared by the two tasks without a duration (2h15 each).
        self.assertEqual(
            spans,
            [
                (t(9, 0), t(11, 0), t(2, 0)),
                (t(11, 0), t(12, 30), t(1, 30)),
                (t(12, 30), t(14, 45), t(2, 15)),
                (t(14, 45), t(17, 0), t(2, 15)),
            ],
        )
        self.assertEqual(ws.cell(2, 11).number_format, 'hh:mm AM/PM')  # 12-hour clock
        self.assertEqual(ws.cell(2, 13).number_format, 'hh:mm')  # a duration is not a clock time

    def test_default_day_is_ten_to_seven_with_lunch(self):
        lunch = (datetime.time(13, 0), datetime.time(14, 0))
        ws = self.build(schedule={'start': datetime.time(10, 0), 'total_minutes': 480, 'break': lunch})
        spans = [(ws.cell(r, 11).value, ws.cell(r, 12).value) for r in range(2, 6)]
        t = datetime.time
        self.assertEqual(
            spans, [(t(10, 0), t(12, 0)), (t(12, 0), t(13, 30)), (t(14, 30), t(16, 45)), (t(16, 45), t(19, 0))]
        )
        # Working Hours stays the real effort, not the span that includes lunch.
        self.assertEqual(ws.cell(3, 13).value, t(1, 30))

    def test_eight_hours_are_compulsory(self):
        t = datetime.time
        for content, spans in [
            ('Task Name,Working Hours\nA,1\nB,1', [(t(9, 0), t(13, 0)), (t(13, 0), t(17, 0))]),  # scaled up
            ('Task Name,Working Hours\nA,6\nB,6', [(t(9, 0), t(13, 0)), (t(13, 0), t(17, 0))]),  # scaled down
            ('Task Name\nA\nB\nC', [(t(9, 0), t(11, 40)), (t(11, 40), t(14, 20)), (t(14, 20), t(17, 0))]),
        ]:
            ws = load_workbook(
                io.BytesIO(
                    generate_artifact(
                        'EOD', content, 'xlsx', template=_eod_template(), context=self.context, schedule=self.schedule
                    )
                )
            ).active
            rows = range(2, 2 + len(spans))
            self.assertEqual([(ws.cell(r, 11).value, ws.cell(r, 12).value) for r in rows], spans, content)

    def test_model_mistakes_are_corrected(self):
        # A weak model writes the wrong weekday, a different employee and its own date: the server wins on
        # the weekday and the saved profile, and keeps a valid per-row date.
        content = (
            'Date,Day,Task Name,Emp Name,Working Hours\n'
            '2026-12-23,Tuesday,A,Somebody Else,4\n'
            '22-12-2026,Friday,B,Somebody Else,4'
        )
        ws = self.build_with(content)
        self.assertEqual(ws['A2'].value, datetime.datetime(2026, 12, 23))
        self.assertEqual((ws['B2'].value, ws['B3'].value), ('Wednesday', 'Tuesday'))
        self.assertEqual(ws['A3'].value, datetime.datetime(2026, 12, 22))
        self.assertEqual((ws['H2'].value, ws['H3'].value), ('Suriya M', 'Suriya M'))

    def test_sideways_content_is_rejected_with_guidance(self):
        content = 'Column,Value (filled)\nDate,2026-12-23\nTask Name,Building things'
        with self.assertRaises(ValueError) as caught:
            self.build_with(content)
        self.assertIn('one row per task', str(caught.exception))
        self.assertIn('Task Name', str(caught.exception))

    def build_with(self, content):
        return load_workbook(
            io.BytesIO(
                generate_artifact(
                    'EOD', content, 'xlsx', template=_eod_template(), context=self.context, schedule=self.schedule
                )
            )
        ).active

    def test_clock_parsing(self):
        from open_webui.utils.cowork_artifacts import _as_clock

        self.assertEqual(_as_clock('9:30 am'), datetime.time(9, 30))
        self.assertEqual(_as_clock('01:15 PM'), datetime.time(13, 15))
        self.assertEqual(_as_clock('12 am'), datetime.time(0, 0))
        self.assertEqual(_as_clock('14:05'), datetime.time(14, 5))
        self.assertIsNone(_as_clock('25:00'))
        self.assertIsNone(_as_clock('soon'))

    def test_shorter_day_and_late_start(self):
        ws = self.build(schedule={'start': datetime.time(10, 30), 'total_minutes': 360})
        self.assertEqual(ws.cell(2, 11).value, datetime.time(10, 30))
        # 6h - 3.5h = 2.5h shared by the two open tasks.
        self.assertEqual(ws.cell(5, 12).value, datetime.time(16, 30))

    def test_missing_employee_details_ask_for_them(self):
        with self.assertRaises(ValueError) as caught:
            generate_artifact(
                'EOD',
                EOD_CONTENT,
                'xlsx',
                template=_eod_template(),
                context={**self.context, 'id': '', 'team': ''},
                schedule=self.schedule,
            )
        self.assertIn('Emp ID', str(caught.exception))
        self.assertIn('Team Name', str(caught.exception))
        self.assertIn('save_cowork_profile', str(caught.exception))

    def test_explicit_times_are_kept(self):
        content = 'Task Name,Start Time,End Time\nA,08:00,09:00'
        ws = load_workbook(
            io.BytesIO(
                generate_artifact(
                    'EOD', content, 'xlsx', template=_eod_template(), context=self.context, schedule=self.schedule
                )
            )
        ).active
        self.assertEqual((ws.cell(2, 11).value, ws.cell(2, 12).value), (datetime.time(8, 0), datetime.time(9, 0)))
        self.assertEqual(ws.cell(2, 12).number_format, 'hh:mm AM/PM')

    def test_duration_parsing(self):
        from open_webui.utils.cowork_artifacts import parse_duration_minutes

        for text, minutes in [('1.5', 90), ('2h', 120), ('1h 30m', 90), ('45m', 45), ('01:29', 89), ('30 min', 30)]:
            self.assertEqual(parse_duration_minutes(text), minutes, text)
        for text in ['', 'a lot', '0', '99']:
            self.assertIsNone(parse_duration_minutes(text), text)


REPORT_MD = (
    '# Summary\n**Bold claim** and *italic* with [Gartner](https://www.gartner.com/en).\n\n'
    '## Findings\n- First point\n  - Nested point\n1. Step one\n2. Step two\n\n'
    '| Vendor | Share |\n|---|---|\n| Alpha | 40% |\n| Beta | 25% |\n\n'
    '## Sources\n1. https://example.com/report\n'
)


class ReportDocumentTests(unittest.TestCase):
    def test_word_report_has_structure_and_links(self):
        doc = Document(io.BytesIO(generate_artifact('Research', REPORT_MD, 'docx')))
        styles = [(p.style.name, p.text) for p in doc.paragraphs]
        self.assertEqual(styles[0], ('Title', 'Research'))
        self.assertIn(('Heading 1', 'Summary'), styles)
        self.assertIn(('Heading 2', 'Findings'), styles)
        self.assertIn(('List Bullet 2', 'Nested point'), styles)
        self.assertIn(('List Number', 'Step one'), styles)
        self.assertEqual([c.text for c in doc.tables[0].rows[0].cells], ['Vendor', 'Share'])
        self.assertEqual(len(doc.tables[0].rows), 3)
        # Markdown markers must not leak into the text, and links stay clickable.
        self.assertNotIn('**', ' '.join(p.text for p in doc.paragraphs))
        self.assertIn('https://www.gartner.com/en', str([r.target_ref for r in doc.part.rels.values()]))
        bold_run = next(r for r in doc.paragraphs[2].runs if r.text == 'Bold claim')
        self.assertTrue(bold_run.bold)

    def test_pdf_report_text_and_links(self):
        reader = PdfReader(io.BytesIO(generate_artifact('Research', REPORT_MD, 'pdf')))
        text = '\n'.join(page.extract_text() for page in reader.pages)
        for expected in ('Research', 'Summary', 'Findings', 'Vendor', 'Alpha', 'Sources'):
            self.assertIn(expected, text)
        self.assertNotIn('**', text)
        uris = [a.get_object().get('/A', {}).get('/URI') for a in (reader.pages[0].get('/Annots') or [])]
        self.assertIn('https://www.gartner.com/en', uris)

    def test_long_pdf_paginates_and_unicode_is_safe(self):
        body = '\n'.join(f'Line {i}: a longer sentence with a dash — and quotes “here” ' * 2 for i in range(220))
        reader = PdfReader(io.BytesIO(generate_artifact('Long', body, 'pdf')))
        self.assertGreater(len(reader.pages), 2)

    def test_plain_lines_still_work_as_before(self):
        doc = Document(io.BytesIO(generate_artifact('Notes', '# Head\n- one\nplain text', 'docx')))
        self.assertEqual([p.text for p in doc.paragraphs], ['Notes', 'Head', 'one', 'plain text'])


class EmailCopyTests(unittest.TestCase):
    def setUp(self):
        from open_webui.utils.cowork_email import artifact_to_email

        self.to_email = artifact_to_email
        self.context = {'date': datetime.date(2026, 9, 23), 'name': 'Suriya M', 'id': 'URL 013', 'team': 'ZEA'}
        self.schedule = {'start': datetime.time(10, 0), 'total_minutes': 480}

    def eod(self):
        return generate_artifact(
            'EOD', EOD_CONTENT, 'xlsx', template=_eod_template(), context=self.context, schedule=self.schedule
        )

    def test_keeps_template_colours_and_values(self):
        result = self.to_email(self.eod(), 'xlsx')
        self.assertIn('background-color:#002060', result['html'])
        self.assertIn('color:#ffffff', result['html'])
        self.assertIn('23-09-2026', result['text'])
        self.assertIn('Wednesday', result['text'])
        self.assertIn('Login bug', result['html'])

    def test_formula_columns_show_a_value(self):
        # Working Hours is =End-Start in the template; a pasted email has no formulas.
        lines = self.to_email(self.eod(), 'xlsx')['text'].splitlines()
        header, first = lines[0].split('\t'), lines[1].split('\t')
        hours = first[header.index('Working Hours')]
        self.assertRegex(hours, r'^\d+:\d{2}$')
        self.assertNotIn('=', hours)

    def test_untrusted_text_is_escaped(self):
        data = generate_artifact('x', 'Name\n<script>alert(1)</script>', 'xlsx')
        html = self.to_email(data, 'xlsx')['html']
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)

    def test_csv_and_word(self):
        csv_html = self.to_email(generate_artifact('x', 'A,B\n1,2', 'csv'), 'csv')['html']
        self.assertIn('<table', csv_html)
        doc = self.to_email(generate_artifact('Report', '# Findings\nSome text\n\nA | B\n1 | 2', 'docx'), 'docx')
        self.assertIn('Some text', doc['text'])

    def test_unsupported_format_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            self.to_email(generate_artifact('x', 'A,B\n1,2', 'pdf'), 'pdf')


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

    def test_form_style_template_mom(self):
        from open_webui.utils.cowork_artifacts import describe_template

        template = _mom_template()
        info = describe_template(template)
        self.assertIn('Meeting title:', info['fields'])
        self.assertIn('Attendees', info['fields'])
        self.assertEqual(info['table']['columns'], ['Action', 'Owner', 'Due'])

        fields = {
            'meeting title:': 'Sprint review',  # case and trailing colon do not matter
            'Date': '2026-12-23',
            'Attendees': 'Asha, Ravi\nPriya',
            'Notes': '=HYPERLINK("http://x")',
        }
        content = 'Action,Owner,Due\nShip build,Asha,2026-12-24\nFix bug,Ravi,2026-12-25'
        ws = load_workbook(
            io.BytesIO(generate_artifact('MOM', content, 'xlsx', template=template, fields=fields))
        ).active
        self.assertEqual(ws['B1'].value, 'Sprint review')  # written into the merged range's top-left cell
        self.assertEqual(ws['B2'].value, datetime.datetime(2026, 12, 23))  # a real, editable date
        self.assertEqual(ws['B3'].value, 'Asha, Ravi\nPriya')
        self.assertTrue(ws['B3'].alignment.wrap_text)
        self.assertEqual(ws['A6'].value, '=HYPERLINK("http://x")')  # label's right side was taken: value goes below
        self.assertEqual(ws['A6'].data_type, 's')
        self.assertEqual(
            [ws.cell(9, c).value for c in (1, 2, 3)], ['Ship build', 'Asha', datetime.datetime(2026, 12, 24)]
        )
        self.assertEqual([ws.cell(10, c).value for c in (1, 2)], ['Fix bug', 'Ravi'])
        self.assertEqual(ws['A8'].fill.fgColor.rgb, '000000FF')  # header styling kept

    def test_fields_only_and_unknown_field(self):
        template = _mom_template()
        ws = load_workbook(
            io.BytesIO(generate_artifact('MOM', '\n', 'xlsx', template=template, fields={'Date': '1 Jan'}))
        ).active
        self.assertEqual(ws['B2'].value, '1 Jan')
        self.assertEqual(ws['A9'].value, 'Sample action')  # no table rows given: the sample is left alone
        with self.assertRaises(ValueError) as caught:
            generate_artifact('MOM', '\n', 'xlsx', template=template, fields={'Venue': 'Room 1'})
        self.assertIn('Venue', str(caught.exception))
        self.assertIn('Attendees', str(caught.exception))

    def test_generated_copy_is_editable(self):
        from openpyxl import Workbook

        wb = Workbook()
        wb.active['A1'], wb.active['B1'] = 'Task', 'Status'
        wb.active['A2'] = 'x'
        wb.active.protection.sheet = True
        wb.active.protection.password = 'secret'
        buf = io.BytesIO()
        wb.save(buf)
        out = load_workbook(
            io.BytesIO(generate_artifact('t', 'Task,Status\nWrite tests,Done', 'xlsx', template=buf.getvalue()))
        )
        self.assertFalse(out.active.protection.sheet)
        self.assertEqual(out.active['B2'].value, 'Done')

    def test_fields_need_template(self):
        with self.assertRaises(ValueError):
            generate_artifact('x', 'a,b\n1,2', 'xlsx', fields={'Date': 'x'})

    def test_rejects_bad_template_and_formats(self):
        with self.assertRaises(ValueError):
            generate_artifact('x', 'a,b\n1,2', 'xlsx', template=b'not an excel file')
        with self.assertRaises(ValueError):
            generate_artifact('x', 'a,b\n1,2', 'docx', template=_invoice_template())


if __name__ == '__main__':
    unittest.main()
