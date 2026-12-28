"""Bounded, deterministic workplace file generation; no model-authored code is executed."""

import csv
import datetime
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


def _as_number(raw: str):
    """Return an int/float for ordinary numbers, else None (identifiers with leading zeroes, formulas, text)."""
    if not re.fullmatch(r'-?(?:0|[1-9]\d*)(?:\.\d+)?', raw):
        return None
    try:
        number = float(raw) if '.' in raw else int(raw)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) and abs(number) <= 10**15 else None


def _as_date(raw: str):
    match = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', raw.strip())
    if not match:
        return None
    try:
        return datetime.date(*(int(part) for part in match.groups()))
    except ValueError:
        return None


def _write_value(cell, raw) -> None:
    """Store a value as a real, editable one: numbers, dates and times are typed, everything else is inert text
    (never a formula, so untrusted content cannot run)."""
    was_general = cell.number_format == 'General'
    if isinstance(raw, (datetime.date, datetime.time)):
        value = raw
    else:
        raw = str(raw)
        number = _as_number(raw)
        value = number if number is not None else _as_date(raw)
        if value is None:
            if raw != '':
                cell.value = raw
                cell.data_type = 's'
            return
    cell.value = value
    if was_general and isinstance(value, datetime.time):
        cell.number_format = 'hh:mm'
    elif was_general and isinstance(value, datetime.date):
        cell.number_format = 'dd-mm-yyyy'


# Template column names that are filled in for the user instead of being asked for.
_AUTO_COLUMNS = {
    'date': {'date'},
    'day': {'day'},
    'name': {'emp name', 'employee name', 'name', 'employee'},
    'id': {'emp id', 'employee id', 'emp no', 'employee no', 'employee code', 'emp code'},
    'team': {'team name', 'team', 'department'},
}
_PROFILE_KEY = {'name': 'emp_name', 'id': 'emp_id', 'team': 'team_name'}
_START_COLUMNS = {'start time', 'start', 'start at'}
_END_COLUMNS = {'end time', 'end', 'end at'}
_HOURS_COLUMNS = {'working hours', 'working hrs', 'hours', 'hrs', 'duration', 'time spent'}


def _auto_kind(name_norm: str):
    return next((kind for kind, names in _AUTO_COLUMNS.items() if name_norm in names), None)


def parse_duration_minutes(value) -> int | None:
    """'1.5', '1.5h', '1h 30m', '90m', '1:30' -> minutes. None when blank or unreadable."""
    text = str(value if value is not None else '').strip().casefold()
    if not text:
        return None
    if isinstance(value, datetime.time):
        return value.hour * 60 + value.minute
    clock = re.fullmatch(r'(\d{1,2}):(\d{2})(?::\d{2})?', text)
    if clock:
        return int(clock.group(1)) * 60 + int(clock.group(2))
    parts = re.fullmatch(
        r'(?:(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hour|hours))?\s*(?:(\d+)\s*(?:m|min|mins|minute|minutes))?', text
    )
    if parts and (parts.group(1) or parts.group(2)):
        return round(float(parts.group(1) or 0) * 60) + int(parts.group(2) or 0)
    number = _as_number(text)
    if number is not None and 0 < number <= 24:
        return round(number * 60)  # a bare number means hours
    return None


def _parse_day(value) -> datetime.date | None:
    """A calendar date from a date object, 2026-12-23, 23-12-2026 or 23/12/2026; None if it is not one."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    iso = _as_date(text)
    if iso:
        return iso
    match = re.fullmatch(r'(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})', text)
    if match:
        try:
            return datetime.date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        except ValueError:
            return None
    return None


def _scale(values: list[int], target: int) -> list[int]:
    """Proportionally scale whole-minute values so they add up to exactly `target` (largest remainder)."""
    total = sum(values)
    exact = [v * target / total for v in values]
    scaled = [int(x) for x in exact]
    order = sorted(range(len(values)), key=lambda i: exact[i] - scaled[i], reverse=True)
    for i in order[: target - sum(scaled)]:
        scaled[i] += 1
    return scaled


def _as_clock(text) -> datetime.time | None:
    """'9:30', '09:30 PM', '9 am', '14:05' -> a time of day; None if it is not one."""
    if isinstance(text, datetime.time):
        return text
    match = re.fullmatch(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', str(text).strip().casefold())
    if not match:
        return None
    hour, minute, meridiem = int(match.group(1)), int(match.group(2) or 0), match.group(3)
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem == 'pm' else 0)
    if hour > 23 or minute > 59:
        return None
    return datetime.time(hour, minute)


def _apply_context(rows, template_names: dict, context: dict, schedule: dict | None, formula_norms=None):
    """Add the columns the user should never have to type: date, day, employee name/id/team, and a start/end time
    schedule that splits the working day across the tasks."""
    header = [str(h) for h in rows[0]]
    body = [list(r) + [''] * (len(header) - len(r)) for r in rows[1:]]
    if not body:
        return rows
    index = {_norm(h): i for i, h in enumerate(header)}

    def column(name_norm, original):
        if name_norm not in index:
            index[name_norm] = len(header)
            header.append(original)
            for row in body:
                row.append('')
        return index[name_norm]

    # Date and Day are computed here, never trusted from the model (small models get weekdays wrong): each row
    # keeps its own valid date if one was given, else the report date, and Day is that date's real weekday.
    date_norm = next((n for n in template_names if _auto_kind(n) == 'date'), None)
    day_norm = next((n for n in template_names if _auto_kind(n) == 'day'), None)
    if date_norm or day_norm:
        d_idx = column(date_norm, template_names[date_norm]) if date_norm else None
        w_idx = column(day_norm, template_names[day_norm]) if day_norm else None
        for row in body:
            day = (_parse_day(row[d_idx]) if d_idx is not None else None) or context.get('date')
            if d_idx is not None:
                row[d_idx] = day or ''
            if w_idx is not None:
                row[w_idx] = day.strftime('%A') if day else ''

    # Employee details come from the saved profile; a value typed into the content is used only when there is
    # no saved one.
    missing = []
    for name_norm, original in template_names.items():
        kind = _auto_kind(name_norm)
        if kind not in _PROFILE_KEY:
            continue
        idx = column(name_norm, original)
        value = str(context.get(kind) or '').strip()
        for row in body:
            if value:
                row[idx] = value
            elif not str(row[idx]).strip() and original not in missing:
                missing.append(original)
    if missing:
        raise ValueError(
            'Missing employee details: '
            + ', '.join(missing)
            + '. Ask the user for them, save them with save_cowork_profile, then create the file again.'
        )

    start_norm = next((n for n in template_names if n in _START_COLUMNS), None)
    end_norm = next((n for n in template_names if n in _END_COLUMNS), None)
    hours_norm = next((n for n in template_names if n in _HOURS_COLUMNS), None)
    if schedule and start_norm and end_norm:
        s_idx = column(start_norm, template_names[start_norm])
        e_idx = column(end_norm, template_names[end_norm])
        h_idx = column(hours_norm, template_names[hours_norm]) if hours_norm else None
        if not any(str(row[s_idx]).strip() or str(row[e_idx]).strip() for row in body):
            given = [parse_duration_minutes(row[h_idx]) if h_idx is not None else None for row in body]
            # The day's work always adds up to the full working day (8 hours by default), whatever durations
            # were estimated: tasks without a duration share what is left, and if every task has one they are
            # scaled to fill the day.
            total = schedule['total_minutes']
            open_slots = [i for i, minutes in enumerate(given) if not minutes]
            known = [i for i, minutes in enumerate(given) if minutes]
            if open_slots:
                room = total - 15 * len(open_slots)
                if known and sum(given[i] for i in known) > room:
                    for i, minutes in zip(known, _scale([given[i] for i in known], max(room, len(known)))):
                        given[i] = minutes
                remaining = total - sum(given[i] for i in known)
                share, extra = divmod(max(remaining, 15 * len(open_slots)), len(open_slots))
                for n, i in enumerate(open_slots):
                    given[i] = share + (1 if n < extra else 0)
            else:
                given = _scale(given, total)
            clock = schedule['start'].hour * 60 + schedule['start'].minute
            # An optional lunch break. It goes between two tasks, at the boundary closest to its usual time, so no
            # task straddles it and End minus Start is always the real working time (a template's own
            # "Working Hours = End - Start" formula then adds up to exactly the working day).
            lunch = schedule.get('break')
            lunch_from, lunch_to = (
                (lunch[0].hour * 60 + lunch[0].minute, lunch[1].hour * 60 + lunch[1].minute) if lunch else (0, 0)
            )
            lunch_len = lunch_to - lunch_from
            day_end = clock + sum(given)
            overlaps = lunch_len > 0 and clock < lunch_to and day_end > lunch_from
            if day_end + (lunch_len if overlaps else 0) >= 24 * 60:
                raise ValueError('The tasks do not fit in a single day from that start time. Use fewer hours.')
            lunch_after = None
            if overlaps and len(given) > 1:
                ends = [clock + sum(given[: k + 1]) for k in range(len(given))]
                lunch_after = min(range(len(given) - 1), key=lambda k: abs(ends[k] - lunch_from))
            for i, (row, minutes) in enumerate(zip(body, given)):
                row[s_idx] = datetime.time(clock // 60, clock % 60)
                clock += minutes
                if overlaps and len(given) == 1:
                    clock += lunch_len  # one task spanning the whole day cannot avoid lunch
                row[e_idx] = datetime.time(clock // 60, clock % 60)
                if h_idx is not None:
                    row[h_idx] = datetime.time(minutes // 60, minutes % 60)
                if lunch_after == i:
                    clock += lunch_len
    # Columns the template computes itself (for example Working Hours = End - Start) keep their formula.
    for name_norm in sorted(formula_norms or (), key=lambda n: -index.get(n, -1)):
        if name_norm in index:
            drop = index[name_norm]
            del header[drop]
            for row in body:
                del row[drop]
    return [header] + body


MAX_TEMPLATE_BYTES = 10 * 1024 * 1024


def _norm(value) -> str:
    return re.sub(r'\s+', ' ', str(value if value is not None else '')).strip().casefold()


def _open_template(template: bytes):
    import zipfile

    from openpyxl import load_workbook

    if len(template) > MAX_TEMPLATE_BYTES:
        raise ValueError('The Excel template must be smaller than 10 MB.')
    try:
        with zipfile.ZipFile(io.BytesIO(template)) as archive:
            expanded = sum(item.file_size for item in archive.infolist())
    except zipfile.BadZipFile as exc:
        raise ValueError('The attached template is not a valid .xlsx Excel file.') from exc
    if expanded > 100 * 1024 * 1024:
        raise ValueError('The Excel template is too large once unpacked.')
    try:
        return load_workbook(io.BytesIO(template))
    except Exception as exc:
        raise ValueError('The attached template is not a valid .xlsx Excel file.') from exc


def _label_key(value) -> str:
    return _norm(str(value).strip().rstrip(':Ã¯Â¼Å¡').strip())


def _merge_of(ws, cell):
    return next((rng for rng in ws.merged_cells.ranges if cell.coordinate in rng), None)


def _anchor(ws, cell):
    """The cell that actually holds a value: the top-left cell of a merged range."""
    from openpyxl.cell.cell import MergedCell

    if isinstance(cell, MergedCell):
        rng = _merge_of(ws, cell)
        if rng is not None:
            return ws.cell(rng.min_row, rng.min_col)
    return cell


def _form_slot(ws, cell):
    """Where the value for a label cell goes: the empty cell to its right, else the empty cell below it."""
    rng = _merge_of(ws, cell)
    right = (cell.row, (rng.max_col if rng else cell.column) + 1)
    below = ((rng.max_row if rng else cell.row) + 1, cell.column)
    for row, col in (right, below):
        target = _anchor(ws, ws.cell(row, col))
        if target.value in (None, ''):
            return target
    return None


def _table_block(ws):
    """(header_row, last_row, header_texts) of the template's table, or None: the row with the most text cells
    (at least three) in the first 40 rows, plus the filled rows directly below it."""
    best_row, best = None, []
    for r in range(1, min(ws.max_row, 40) + 1):
        cells = [str(c.value).strip() for c in ws[r] if isinstance(c.value, str) and c.value.strip()]
        if len(cells) >= 3 and len(cells) > len(best):
            best_row, best = r, cells
    if best_row is None:
        return None
    last = best_row
    while last + 1 <= ws.max_row and any(c.value not in (None, '') for c in ws[last + 1]):
        last += 1
    return best_row, last, best


def _form_labels(ws, include_table=False, limit_rows=300, limit_cols=60):
    """Text cells that have an empty cell next to or under them: the template's fill-in fields. The table's
    header and sample rows are skipped unless include_table is set."""
    from openpyxl.cell.cell import MergedCell

    block = None if include_table else _table_block(ws)
    found = []
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, limit_rows), max_col=min(ws.max_column, limit_cols)):
        for cell in row:
            if isinstance(cell, MergedCell) or not isinstance(cell.value, str) or not cell.value.strip():
                continue
            if block and block[0] <= cell.row <= block[1]:
                continue
            if _form_slot(ws, cell) is not None:
                found.append(cell)
    return found


def _fill_fields(ws, fields: dict) -> None:
    """Write values next to matching labels (for example 'Date:', 'Attendees', 'Prepared by')."""
    from copy import copy

    from openpyxl.styles import Alignment

    wanted = {_label_key(name): (name, value) for name, value in fields.items() if str(name).strip()}
    done = set()
    # Labels outside the table come first; a label inside the "table" is used only if nothing else matched
    # (for example a form whose top row happens to hold three labels).
    for pool in (_form_labels(ws), _form_labels(ws, include_table=True)):
        for cell in pool:
            key = _label_key(cell.value)
            if key not in wanted or key in done:
                continue
            slot = _form_slot(ws, cell)
            if slot is None or slot.value not in (None, ''):
                continue
            raw = str(wanted[key][1])
            _write_value(slot, raw)
            if '\n' in raw:
                alignment = copy(slot.alignment)
                slot.alignment = Alignment(
                    horizontal=alignment.horizontal, vertical='top', wrap_text=True, indent=alignment.indent
                )
            done.add(key)
    missing = [name for key, (name, _) in wanted.items() if key not in done]
    if missing:
        available = sorted({str(c.value).strip() for c in _form_labels(ws)})[:40]
        raise ValueError(
            'These fields were not found in the template: '
            + ', '.join(missing)
            + '. Fields the template has: '
            + (', '.join(available) or 'none')
            + '.'
        )


def describe_template(template: bytes, profile: dict | None = None) -> dict:
    """A short, model-readable description of an Excel template: its fill-in fields and its table columns, which
    columns are filled automatically, and which saved employee details are still missing."""
    wb = _open_template(template)
    ws = wb.active
    block = _table_block(ws)
    names = (
        {_norm(c.value): str(c.value).strip() for c in ws[block[0]] if isinstance(c.value, str) and c.value.strip()}
        if block
        else {}
    )
    profile = profile or {}
    automatic = [original for name, original in names.items() if _auto_kind(name)]
    missing = [
        original
        for name, original in names.items()
        if _auto_kind(name) in _PROFILE_KEY and not profile.get(_PROFILE_KEY[_auto_kind(name)])
    ]
    timed = [original for name, original in names.items() if name in _START_COLUMNS | _END_COLUMNS | _HOURS_COLUMNS]
    result = {
        'sheet': ws.title,
        'other_sheets': [name for name in wb.sheetnames if name != ws.title][:10],
        'fields': sorted({str(c.value).strip() for c in _form_labels(ws)})[:60],
        'table': {'header_row': block[0], 'columns': block[2][:40]} if block else None,
        'note': 'Only the first sheet shown above is filled. Pass `fields` for the labelled cells and the content '
        'rows for the table, one row per task.',
    }
    if automatic:
        result['filled_automatically'] = automatic
        result['automatic_note'] = (
            'Do NOT put these columns in the content: the date and day come from today (or report_date) and the '
            'employee columns from the saved profile.'
        )
        result['employee_profile'] = profile
        if missing:
            result['missing_employee_details'] = missing
            result['missing_note'] = (
                'Ask the user for these once, then call save_cowork_profile so they are remembered.'
            )
    if timed:
        result['scheduled_columns'] = timed
        result['schedule_note'] = (
            'Start/End times are assigned automatically, task after task, across an 8 hour working day starting 10:00 with a 1 hour lunch break (13:00-14:00), so it ends at 19:00. The day always adds up to exactly 8 working hours (or total_hours): durations are scaled to fit, so just estimate roughly. '
            "Put each task's duration in the Working Hours column (hours, e.g. 1.5) based on how big it sounds; "
            'use total_hours / start_time only if the user says their day differs (e.g. "I worked 6 hours").'
        )
    return result


def _template_spreadsheet(
    rows: list[list[str]],
    template: bytes,
    fields: dict | None = None,
    context: dict | None = None,
    schedule: dict | None = None,
) -> bytes:
    """Fill the user's own Excel template, keeping its look.

    `fields` maps labels in the template (for example 'Date', 'Attendees') to the values written beside them.
    `rows` fills the template's table; the first row of `rows` is the header. Its names are matched to the
    template's header cells (case-insensitive); with no match the columns are filled left to right starting at the
    template's first header column. A header-only blank `rows` skips the table. The template's sheet name, fonts,
    fills, borders, number formats, column widths, row heights, merged cells, freeze panes, Excel tables and per-row
    formulas are preserved, sample rows are replaced, and values are always written as inert text or plain numbers,
    never as formulas.
    """
    from copy import copy

    from openpyxl.cell.cell import MergedCell
    from openpyxl.formula.translate import Translator
    from openpyxl.utils import get_column_letter, range_boundaries

    wb = _open_template(template)
    ws = wb.active
    # The generated copy must be editable. Sheet protection in the template would lock every cell, so the copy
    # (never the original template) drops it.
    if ws.protection.sheet:
        ws.protection.disable()
    if fields:
        _fill_fields(ws, fields)
    if len(rows) == 1 and not any(str(name).strip() for name in rows[0]):
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()

    block = _table_block(ws)
    if block and len(rows) > 1:
        # The content must be one row per task under the template's own column names. A model that writes one
        # row per column ("Column, Value") would otherwise produce a sideways, unusable sheet.
        template_columns = {_norm(name) for name in block[2]}
        if not any(_norm(name) in template_columns for name in rows[0]):
            raise ValueError(
                "The first content row must be a header made of the template's column names, with one row per "
                'task underneath (not one row per column). Template columns: '
                + ', '.join(block[2][:20])
                + '. Example: "Task Name,Task Description,Status,Working Hours" then one line per task.'
            )
    if context is not None and block:
        names = {
            _norm(c.value): str(c.value).strip() for c in ws[block[0]] if isinstance(c.value, str) and c.value.strip()
        }
        formula_norms = {
            _norm(c.value)
            for c in ws[block[0]]
            if isinstance(c.value, str) and isinstance(ws.cell(block[0] + 1, c.column).value, str)
            if ws.cell(block[0] + 1, c.column).value.startswith('=')
        }
        rows = _apply_context(rows, names, context, schedule, formula_norms)

    header, body = rows[0], rows[1:]
    wanted = [_norm(name) for name in header]
    scan_to = min(ws.max_row, 30)

    # 1. Find the template's header row: the row that names the most requested columns.
    header_row, hits = None, 0
    for r in range(1, scan_to + 1):
        names = {_norm(c.value) for c in ws[r] if c.value not in (None, '')}
        found = sum(1 for name in wanted if name and name in names)
        if found > hits:
            header_row, hits = r, found
    if header_row is None:
        header_row = next(
            (r for r in range(1, scan_to + 1) if sum(1 for c in ws[r] if c.value not in (None, '')) >= 2), 1
        )
    header_cells = {c.column: _norm(c.value) for c in ws[header_row] if c.value not in (None, '')}
    first_col = min(header_cells) if header_cells else 1
    last_col = max(header_cells) if header_cells else 1

    # 2. Map each requested column to a template column.
    by_name = {}
    for col, name in header_cells.items():
        by_name.setdefault(name, col)
    mapping = [by_name.get(name) for name in wanted] if hits else [first_col + i for i in range(len(wanted))]

    style_row = header_row + 1

    def style_of(col):
        source = ws.cell(style_row, col)
        return copy(source._style)

    row_height = ws.row_dimensions[style_row].height
    next_col = max(ws.max_column, last_col) + 1
    for i, col in enumerate(mapping):
        if col is None:  # a requested column the template does not have: add it after the last one
            mapping[i] = next_col
            head = ws.cell(header_row, next_col, str(header[i]))
            head.data_type = 's'
            head._style = copy(ws.cell(header_row, last_col)._style)
            width = ws.column_dimensions[get_column_letter(last_col)].width
            if width:
                ws.column_dimensions[get_column_letter(next_col)].width = width
            next_col += 1
    # Columns beyond the template's last header borrow the last column's data style.
    styles = {col: style_of(min(col, last_col)) for col in set(mapping)}

    # 3. Work out the sample rows to replace and how many rows fit before any footer (e.g. a totals row).
    def filled(r):
        return any(c.value not in (None, '') for c in ws[r])

    block_end = header_row
    while block_end + 1 <= ws.max_row and filled(block_end + 1):
        block_end += 1
    footer_start = next((r for r in range(block_end + 1, ws.max_row + 1) if filled(r)), None)
    if footer_start is not None and header_row + len(body) >= footer_start:
        raise ValueError(
            'The template has content (such as a totals row) right below its data area, and the data does not '
            f'fit in the {footer_start - header_row - 1} rows reserved for it. Use fewer rows or a template with '
            'more empty rows above the totals.'
        )

    # Remember per-row formulas the template defines in columns we are not filling, then clear the samples.
    row_formulas = {}
    for col in range(1, ws.max_column + 1):
        cell = ws.cell(style_row, col)
        if col not in mapping and isinstance(cell.value, str) and cell.value.startswith('='):
            row_formulas[col] = cell.value
    formula_origin = style_row
    clear_to = max(block_end, header_row + len(body))
    for r in range(header_row + 1, clear_to + 1):
        for col in range(1, ws.max_column + 1):
            cell = ws.cell(r, col)
            if not isinstance(cell, MergedCell):
                cell.value = None

    # 4. Write the data.
    for index, row in enumerate(body, start=1):
        r = header_row + index
        if row_height:
            ws.row_dimensions[r].height = row_height
        for ci, col in enumerate(mapping):
            raw = row[ci] if ci < len(row) else ''
            cell = ws.cell(r, col)
            if isinstance(cell, MergedCell):
                continue
            cell._style = copy(styles[col])
            clock_column = ci < len(header) and _norm(header[ci]) in _START_COLUMNS | _END_COLUMNS
            if clock_column and _as_clock(raw) is not None:
                cell.value = _as_clock(raw)
                cell.number_format = 'hh:mm AM/PM'  # start and end times read as 10:00 AM, not 10:00
            else:
                _write_value(cell, raw)
        for col, formula in row_formulas.items():
            cell = ws.cell(r, col)
            cell.value = Translator(formula, origin=ws.cell(formula_origin, col).coordinate).translate_formula(
                cell.coordinate
            )
            cell._style = copy(ws.cell(style_row, col)._style)

    # 5. Grow any Excel table that covers the header so filters and banding include the new rows.
    new_end = max(header_row + 1, header_row + len(body))
    for table in ws.tables.values():
        min_col, min_row, max_col, max_row = range_boundaries(table.ref)
        if min_row <= header_row <= max_row:
            table.ref = f'{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{new_end}'
            if table.autoFilter is not None:
                table.autoFilter.ref = table.ref

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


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
            number = _as_number(raw) if ri > 3 else None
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


def generate_artifact(
    title: str,
    content: str,
    fmt: str,
    rows: list[list[str]] | None = None,
    template: bytes | None = None,
    fields: dict | None = None,
    context: dict | None = None,
    schedule: dict | None = None,
) -> bytes:
    if (template is not None or fields) and fmt != 'xlsx':
        raise ValueError('An Excel template can only be used to create an xlsx file.')
    if fields and template is None:
        raise ValueError('Fields can only be filled into an Excel template. Attach the template first.')
    if fmt == 'xlsx':
        table = rows if rows is not None else table_rows(content)
        result = (
            _template_spreadsheet(table, template, fields, context, schedule)
            if template is not None
            else _spreadsheet(title, table)
        )
    elif fmt == 'csv':
        out = io.StringIO(newline='')
        csv.writer(out).writerows(
            [_csv_cell(str(item)) for item in row] for row in (rows if rows is not None else table_rows(content))
        )
        result = out.getvalue().encode('utf-8-sig')
    elif fmt == 'docx':
        from open_webui.utils.cowork_documents import build_docx

        result = build_docx(title, content)
    elif fmt == 'pptx':
        result = _slides(title, content)
    elif fmt == 'pdf':
        try:
            from open_webui.utils.cowork_documents import build_pdf

            result = build_pdf(title, content)
        except ImportError:
            # fpdf2 is not installed in this environment: use the plain-text writer.
            result = _pdf(title, content)
    else:
        raise ValueError('Unsupported file format.')
    if len(result) > 10 * 1024 * 1024:
        raise ValueError('Generated file exceeds the 10 MB limit.')
    return result
