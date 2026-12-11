"""Test companion reminders against an independent in-memory database."""

import asyncio
import time
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from open_webui.internal.db import get_async_session
from open_webui.models.companion import CompanionEvent, CompanionPreference, CompanionReminder
from open_webui.models.cowork import CoworkReport, CoworkTask
from open_webui.models.notes import Note
from open_webui.routers import companion
from open_webui.utils.auth import get_verified_user
from open_webui.utils.companion import is_quiet, next_occurrence

ZONE = ZoneInfo('Asia/Kolkata')
# Monday 7 December 2026, 11:05 local.
NOW = datetime(2026, 12, 7, 11, 5, tzinfo=ZONE)


class Clock(datetime):
    current = NOW

    @classmethod
    def now(cls, tz=None):
        return cls.current.astimezone(tz)


class CompanionAPITests(unittest.TestCase):
    def setUp(self):
        self.engine = create_async_engine('sqlite+aiosqlite:///:memory:', poolclass=StaticPool)
        self.factory = async_sessionmaker(self.engine, expire_on_commit=False)
        self.login_as('employee-1')
        Clock.current = NOW

        async def initialize():
            async with self.engine.begin() as conn:
                for model in (CompanionPreference, CompanionReminder, CompanionEvent, CoworkTask, CoworkReport, Note):
                    await conn.run_sync(model.__table__.create)

        asyncio.run(initialize())

        async def session():
            async with self.factory() as db:
                yield db

        app = FastAPI()
        app.include_router(companion.router)
        app.dependency_overrides[get_async_session] = session
        app.dependency_overrides[get_verified_user] = lambda: self.identity
        self.client = TestClient(app)

        stamp = lambda: Clock.current.timestamp()
        self.meetings = AsyncMock(return_value=[])
        self.allowed = AsyncMock(return_value=True)
        for patcher in (
            patch.object(companion, 'datetime', Clock),
            patch.object(companion.time, 'time', stamp),
            patch('open_webui.utils.companion.meetings_between', self.meetings),
            patch('open_webui.utils.companion.feature_allowed', self.allowed),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.client.close()
        asyncio.run(self.engine.dispose())

    def login_as(self, identity, role='user'):
        self.identity = SimpleNamespace(id=identity, name=identity, role=role, timezone='Asia/Kolkata')

    def add(self, *rows):
        async def save():
            async with self.factory() as db:
                db.add_all(rows)
                await db.commit()

        asyncio.run(save())

    def task(self, task_id, due, assignee='employee-1'):
        return CoworkTask(
            id=task_id,
            owner_id=assignee,
            assignee_id=assignee,
            title=task_id,
            description='',
            status='todo',
            priority='normal',
            due_date=due,
            created_at=1,
            updated_at=1,
        )

    def enable(self, **values):
        response = self.client.put('/preferences', json=values)
        self.assertEqual(response.status_code, 200, response.text)

    def due(self):
        response = self.client.get('/due', params={'tz': 'Asia/Kolkata'})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def act(self, event, action):
        return self.client.post(f'/events/{event["id"]}/action', json={'action': action})

    def test_nothing_is_read_or_shown_until_enabled(self):
        self.add(self.task('Mine', '2026-12-07'))
        self.assertEqual(self.due(), [])
        # Turning the reminder on without granting access still reads nothing.
        self.enable(tasks_enabled=True, meetings_enabled=True)
        self.assertEqual(self.due(), [])
        self.meetings.assert_not_called()
        self.enable(tasks_enabled=True, access_tasks=True)
        self.assertEqual([e['title'] for e in self.due()], ['Due today: Mine'])

    def test_only_real_assigned_tasks_and_done_completes_them(self):
        self.add(
            self.task('Late', '2026-12-04'),
            self.task('Later', '2026-12-20'),
            self.task('Undated', None),
            self.task('Theirs', '2026-12-07', 'employee-2'),
        )
        self.enable(tasks_enabled=True, access_tasks=True)
        events = self.due()
        self.assertEqual([e['title'] for e in events], ['Overdue: Late'])
        self.assertEqual([e['id'] for e in self.due()], [events[0]['id']], 'polling must not duplicate')
        self.assertEqual(self.act(events[0], 'done').json()['status'], 'done')
        self.assertEqual(self.due(), [])

        async def status():
            async with self.factory() as db:
                return (await db.get(CoworkTask, 'Late')).status

        self.assertEqual(asyncio.run(status()), 'done')

    def test_snooze_dismiss_and_privacy(self):
        self.enable(hydration_enabled=True, hydration_minutes=60, snooze_minutes=10)
        water = self.due()[0]
        self.assertEqual(water['kind'], 'hydration')
        self.login_as('admin', 'admin')
        self.assertEqual(self.act(water, 'dismiss').status_code, 404)
        self.assertEqual(self.client.get('/history').json(), [])
        self.login_as('employee-1')
        self.assertEqual(self.act(water, 'snooze').json()['status'], 'snoozed')
        self.assertEqual(self.due(), [])
        # The next slot begins at 12:00 and the snoozed reminder must not be doubled by it.
        Clock.current = NOW.replace(hour=12, minute=1)
        self.assertEqual([e['id'] for e in self.due()], [water['id']])
        self.assertEqual([e['id'] for e in self.due()], [water['id']])
        self.act(water, 'dismiss')
        self.assertEqual([e['kind'] for e in self.due()], ['hydration'])
        self.assertEqual(len(self.client.get('/history').json()), 2)

    def test_working_hours_quiet_hours_and_dnd(self):
        self.enable(hydration_enabled=True)
        Clock.current = NOW.replace(day=6)  # Sunday
        self.assertEqual(self.due(), [])
        Clock.current = NOW
        self.enable(hydration_enabled=True, quiet_enabled=True, quiet_start='11:00', quiet_end='11:30')
        self.assertEqual(self.due(), [])
        self.enable(hydration_enabled=True, dnd_until=int(NOW.timestamp()) + 60)
        self.assertEqual(self.due(), [])
        self.enable(hydration_enabled=True)
        self.assertEqual(len(self.due()), 1)

    def test_custom_reminders_once_and_recurring(self):
        now = int(NOW.timestamp())
        self.assertEqual(self.client.post('/reminders', json={'title': 'Past', 'due_at': now - 5}).status_code, 400)
        for title, repeat in (('Once', 'none'), ('Daily', 'daily')):
            body = {'title': title, 'due_at': now + 60, 'repeat': repeat, 'timezone': 'Asia/Kolkata'}
            self.assertEqual(self.client.post('/reminders', json=body).status_code, 201)
        self.assertEqual(self.due(), [])
        Clock.current = datetime.fromtimestamp(now + 120, ZONE)
        events = self.due()
        self.assertEqual(sorted(e['title'] for e in events), ['Daily', 'Once'])
        for event in events:
            self.act(event, 'done')
        self.assertEqual(self.due(), [])
        remaining = self.client.get('/reminders').json()
        self.assertEqual([(r['title'], r['next_at']) for r in remaining], [('Daily', now + 60 + 86400)])
        self.login_as('employee-2')
        self.assertEqual(self.client.delete(f'/reminders/{remaining[0]["id"]}').status_code, 404)

    def test_notes_meetings_briefing_and_eod(self):
        content = {'md': '- [ ] Send the quote\n- [x] Already sent\nPlain text', 'html': '', 'json': None}
        self.add(
            Note(id='n1', user_id='employee-1', title='Standup', data={'content': content}, created_at=1, updated_at=1),
            Note(id='n2', user_id='employee-2', title='Private', data={'content': content}, created_at=1, updated_at=1),
        )
        begins = int(NOW.timestamp()) + 600
        self.meetings.return_value = [('m1', 'Design review', 'Room 2', begins)]
        self.enable(
            access_notes=True,
            notes_enabled=True,
            access_calendar=True,
            meetings_enabled=True,
            briefing_enabled=True,
            eod_enabled=True,
        )
        events = {e['kind']: e for e in self.due()}
        self.assertEqual(set(events), {'note', 'meeting', 'briefing'})
        self.assertEqual(events['note']['title'], '1 open action item in “Standup”')
        self.assertEqual(events['note']['detail'], 'Send the quote')
        self.assertEqual(events['meeting']['title'], '“Design review” starts in 10 minutes')
        self.assertIn('1 meeting today', events['briefing']['detail'])
        self.assertNotIn('task', events['briefing']['detail'])
        # A snooze never runs past the meeting itself.
        self.enable(access_calendar=True, meetings_enabled=True, snooze_minutes=60)
        self.assertEqual(self.act(events['meeting'], 'snooze').json()['snoozed_until'], begins)

        # Withdrawing administrator permission stops note and calendar reminders.
        self.allowed.return_value = False
        self.enable(access_notes=True, notes_enabled=True)
        self.assertEqual(self.due(), [])

        Clock.current = NOW.replace(hour=17, minute=45)
        self.enable(eod_enabled=True)
        self.assertEqual([e['kind'] for e in self.due()], ['eod'])
        self.add(
            CoworkReport(
                id='r1',
                owner_id='employee-1',
                report_date='2026-12-07',
                completed='',
                in_progress='',
                blockers='',
                tomorrow='',
                status='submitted',
                created_at=1,
                updated_at=1,
            )
        )
        self.assertEqual(self.due(), [])

    def test_invalid_preferences_are_rejected(self):
        for body in ({'work_start': '18:00', 'work_end': '09:00'}, {'eod_time': '25:00'}, {'hydration_minutes': 1}):
            self.assertEqual(self.client.put('/preferences', json=body).status_code, 422, body)


class ScheduleTests(unittest.TestCase):
    def test_recurrence_skips_weekends_and_missed_days(self):
        friday = int(datetime(2026, 12, 4, 9, 0, tzinfo=ZONE).timestamp())
        monday = int(datetime(2026, 12, 7, 9, 0, tzinfo=ZONE).timestamp())
        self.assertEqual(next_occurrence(friday, 'weekdays', ZONE, friday + 60), monday)
        self.assertEqual(next_occurrence(friday, 'daily', ZONE, monday - 60), monday)

    def test_overnight_quiet_hours(self):
        prefs = {'dnd_until': 0, 'quiet_enabled': True, 'quiet_start': '22:00', 'quiet_end': '07:00'}
        self.assertTrue(is_quiet(prefs, NOW.replace(hour=23)))
        self.assertTrue(is_quiet(prefs, NOW.replace(hour=6)))
        self.assertFalse(is_quiet(prefs, NOW))


if __name__ == '__main__':
    unittest.main()
