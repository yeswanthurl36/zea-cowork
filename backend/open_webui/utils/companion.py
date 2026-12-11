"""Work out which Zea Companion reminders are due, using only the employee's real workspace records."""

import re
from datetime import datetime, time, timedelta, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo

from sqlalchemy import select

from open_webui.models.calendar import CalendarEvents
from open_webui.models.config import Config
from open_webui.models.cowork import CoworkReport, CoworkTask
from open_webui.models.notes import Note, normalize_pages
from open_webui.utils.access_control import has_permission
from open_webui.utils.calendar import expand_recurring_event

NS = 1_000_000_000
# Meetings stay on screen this long after they start.
MEETING_GRACE = 5 * 60
UNCHECKED_ITEM = re.compile(r'^\s*(?:[-*+]|\d+\.)\s+\[ \]\s+(.+?)\s*$', re.MULTILINE)


def resolve_zone(*names):
    for name in names:
        if name:
            try:
                return ZoneInfo(name)
            except (ValueError, KeyError, OSError):
                continue
    return timezone.utc


def at_time(day, clock, zone):
    return datetime.combine(day, time.fromisoformat(clock), zone)


def is_quiet(prefs, now):
    """`now` is an aware datetime in the employee's zone. Quiet hours may cross midnight."""
    if prefs['dnd_until'] > now.timestamp():
        return True
    if not prefs['quiet_enabled']:
        return False
    clock, start, end = now.strftime('%H:%M'), prefs['quiet_start'], prefs['quiet_end']
    return start <= clock < end if start <= end else clock >= start or clock < end


def next_occurrence(next_at, repeat, zone, now_ts):
    """The first occurrence after now, so a long absence produces one reminder rather than a backlog."""
    current = datetime.fromtimestamp(next_at, zone)
    step = timedelta(days=7 if repeat == 'weekly' else 1)
    day = current.date()
    while True:
        day += step
        candidate = datetime.combine(day, current.time(), zone)
        if candidate.timestamp() > now_ts and (repeat != 'weekdays' or day.weekday() < 5):
            return int(candidate.timestamp())


async def feature_allowed(db, user, feature):
    """The employee's opt-in never overrides what the administrator allows."""
    config = await Config.get_many(f'{feature}.enable', 'user.permissions')
    if not config.get(f'{feature}.enable'):
        return False
    return user.role == 'admin' or await has_permission(
        user.id, f'features.{feature}', config.get('user.permissions'), db=db
    )


async def open_tasks(db, user):
    return (
        await db.scalars(
            select(CoworkTask)
            .where(CoworkTask.assignee_id == user.id, CoworkTask.status != 'done')
            .order_by(CoworkTask.due_date, CoworkTask.created_at)
            .limit(500)
        )
    ).all()


async def note_action_items(db, user):
    """Unchecked checklist items in the employee's own notes: (note_id, title, items)."""
    rows = (
        await db.execute(
            select(Note.id, Note.title, Note.data)
            .where(Note.user_id == user.id)
            .order_by(Note.updated_at.desc())
            .limit(50)
        )
    ).all()
    found = []
    for note_id, title, data in rows:
        try:
            pages = normalize_pages(data, title)['pages']
            items = [item for page in pages for item in UNCHECKED_ITEM.findall(page['content'].get('md') or '')]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # One malformed note must not stop every other reminder.
        if items:
            found.append((note_id, title or 'Untitled', items))
    return found


async def meetings_between(user, start_ts, end_ts, zone):
    """Timed events visible to the employee that start inside the window: (id, title, location, start)."""
    start_ns, end_ns = int(start_ts * NS), int(end_ts * NS)
    events = await CalendarEvents.get_events_by_range(user_id=user.id, start=start_ns, end=end_ns)
    meetings = []
    for event in events:
        if event.all_day or any(a.user_id == user.id and a.status == 'declined' for a in event.attendees):
            continue
        data = event.model_dump()
        instances = expand_recurring_event(data, start_ns, end_ns, tz=str(zone)) if event.rrule else [data]
        for instance in instances:
            begins = instance['start_at'] // NS
            if start_ts <= begins <= end_ts:
                meetings.append((event.id, event.title, event.location or '', begins))
    return sorted(meetings, key=lambda m: m[3])


def plural(count, word):
    return f'{count} {word}{"" if count == 1 else "s"}'


def occurrence(key, kind, title, detail='', source_id=None, starts_at=None):
    return {
        'event_key': key,
        'kind': kind,
        'title': title[:300],
        'detail': detail[:1000],
        'source_id': source_id,
        'starts_at': starts_at,
    }


async def due_occurrences(db, user, prefs, reminders, now):
    """Everything that should be on screen at `now` (aware, in the employee's zone)."""
    zone, now_ts, day = now.tzinfo, int(now.timestamp()), now.date()
    today = day.isoformat()
    work_start = at_time(day, prefs['work_start'], zone)
    work_end = at_time(day, prefs['work_end'], zone)
    working_day = day.weekday() in prefs['working_days']
    working = working_day and work_start <= now <= work_end
    found = []

    for reminder in reminders:
        if reminder.active and reminder.next_at <= now_ts:
            found.append(
                occurrence(f'custom:{reminder.id}:{reminder.next_at}', 'custom', reminder.title, source_id=reminder.id)
            )

    for kind, title in (('hydration', 'Time to drink some water!'), ('break', 'Take a short break and stretch.')):
        if working and prefs[f'{kind}_enabled']:
            slot = int((now - work_start).total_seconds() // (prefs[f'{kind}_minutes'] * 60))
            if slot >= 1:
                found.append(occurrence(f'{kind}:{today}:{slot}', kind, title))

    use_tasks = prefs['access_tasks']
    use_notes = prefs['access_notes'] and await feature_allowed(db, user, 'notes')
    use_calendar = prefs['access_calendar'] and await feature_allowed(db, user, 'calendar')
    tasks = await open_tasks(db, user) if use_tasks else []
    notes = await note_action_items(db, user) if use_notes else []

    if working and prefs['tasks_enabled']:
        tomorrow = (day + timedelta(days=1)).isoformat()
        for task in [t for t in tasks if t.due_date and t.due_date <= tomorrow][:10]:
            when = 'Overdue' if task.due_date < today else 'Due today' if task.due_date == today else 'Due tomorrow'
            found.append(
                occurrence(
                    f'task:{task.id}:{today}',
                    'task',
                    f'{when}: {task.title}',
                    f'Due date {task.due_date}',
                    source_id=task.id,
                )
            )

    if working and prefs['notes_enabled']:
        for note_id, title, items in notes[:5]:
            # The digest changes when the items do, so an edited checklist is announced again.
            digest = sha256('\n'.join(items).encode()).hexdigest()[:12]
            found.append(
                occurrence(
                    f'note:{note_id}:{today}:{digest}',
                    'note',
                    f'{plural(len(items), "open action item")} in “{title}”',
                    '\n'.join(items[:3]),
                    source_id=note_id,
                )
            )

    if use_calendar and prefs['meetings_enabled']:
        lead = prefs['meeting_lead_minutes'] * 60
        for event_id, title, location, begins in await meetings_between(
            user, now_ts - MEETING_GRACE, now_ts + lead, zone
        ):
            minutes = -(-(begins - now_ts) // 60)
            when = f'starts in {plural(minutes, "minute")}' if minutes > 0 else 'has started'
            clock = datetime.fromtimestamp(begins, zone).strftime('%H:%M')
            found.append(
                occurrence(
                    f'meeting:{event_id}:{begins}',
                    'meeting',
                    f'“{title}” {when}',
                    ' · '.join(filter(None, [clock, location])),
                    source_id=event_id,
                    starts_at=begins,
                )
            )

    if working and prefs['briefing_enabled'] and now >= at_time(day, prefs['briefing_time'], zone):
        lines = []
        if use_tasks:
            due = sum(1 for t in tasks if t.due_date == today)
            late = sum(1 for t in tasks if t.due_date and t.due_date < today)
            lines.append(f'{plural(len(tasks), "open task")} · {due} due today · {late} overdue')
        if use_calendar:
            midnight = datetime.combine(day, time(), zone).timestamp()
            meetings = await meetings_between(user, midnight, midnight + 86399, zone)
            lines.append(plural(len(meetings), 'meeting') + ' today')
            lines.extend(f'{datetime.fromtimestamp(m[3], zone):%H:%M} {m[1]}' for m in meetings[:3])
        if use_notes:
            lines.append(plural(sum(len(n[2]) for n in notes), 'open action item') + ' in your notes')
        found.append(
            occurrence(
                f'briefing:{today}',
                'briefing',
                'Your morning briefing',
                '\n'.join(lines) or 'Connect tasks, notes or calendar to fill this briefing.',
            )
        )

    if working_day and prefs['eod_enabled'] and now >= at_time(day, prefs['eod_time'], zone):
        submitted = await db.scalar(
            select(CoworkReport.id).where(
                CoworkReport.owner_id == user.id,
                CoworkReport.report_date == today,
                CoworkReport.status == 'submitted',
            )
        )
        if not submitted:
            found.append(occurrence(f'eod:{today}', 'eod', 'Time to submit your end-of-day report.'))

    if working_day and prefs['summary_enabled'] and now >= at_time(day, prefs['summary_time'], zone):
        lines = []
        if use_tasks:
            midnight = int(datetime.combine(day, time(), zone).timestamp())
            done = (
                await db.scalars(
                    select(CoworkTask.title).where(
                        CoworkTask.assignee_id == user.id,
                        CoworkTask.status == 'done',
                        CoworkTask.completed_at >= midnight,
                    )
                )
            ).all()
            lines.append(f'{plural(len(done), "task")} completed today · {len(tasks)} still open')
            lines.extend(f'✓ {title}' for title in done[:3])
        if use_notes:
            lines.append(plural(sum(len(n[2]) for n in notes), 'open action item') + ' in your notes')
        found.append(
            occurrence(
                f'summary:{today}',
                'summary',
                'Your end-of-day summary',
                '\n'.join(lines) or 'Connect tasks or notes to fill this summary.',
            )
        )

    return found
