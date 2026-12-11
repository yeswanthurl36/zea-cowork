"""Zea Companion reminder APIs. Every record is private to the signed-in employee, administrators included."""

import time
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from typing_extensions import Annotated

from open_webui.internal.db import get_async_session
from open_webui.models.companion import CompanionEvent, CompanionPreference, CompanionReminder
from open_webui.models.cowork import CoworkTask
from open_webui.utils.auth import get_verified_user
from open_webui.utils.companion import due_occurrences, is_quiet, next_occurrence, resolve_zone

router = APIRouter()
Clock = Annotated[str, StringConstraints(pattern=r'^([01]\d|2[0-3]):[0-5]\d$')]
Repeat = Literal['none', 'daily', 'weekdays', 'weekly']
HISTORY_SECONDS = 30 * 86400
MAX_REMINDERS = 100


class Preferences(BaseModel):
    """Everything is opt-in: no reminder fires and no workspace data is read until the employee enables it."""

    model_config = ConfigDict(extra='ignore')

    work_start: Clock = '09:00'
    work_end: Clock = '18:00'
    working_days: list[Annotated[int, Field(ge=0, le=6)]] = Field(default=[0, 1, 2, 3, 4], max_length=7)
    quiet_enabled: bool = False
    quiet_start: Clock = '13:00'
    quiet_end: Clock = '14:00'
    dnd_until: int = Field(default=0, ge=0)
    voice_enabled: bool = False
    snooze_minutes: int = Field(default=10, ge=5, le=120)

    access_tasks: bool = False
    access_notes: bool = False
    access_calendar: bool = False

    hydration_enabled: bool = False
    hydration_minutes: int = Field(default=60, ge=15, le=480)
    break_enabled: bool = False
    break_minutes: int = Field(default=90, ge=15, le=480)
    tasks_enabled: bool = False
    notes_enabled: bool = False
    meetings_enabled: bool = False
    meeting_lead_minutes: int = Field(default=10, ge=1, le=60)
    eod_enabled: bool = False
    eod_time: Clock = '17:30'
    briefing_enabled: bool = False
    briefing_time: Clock = '09:00'
    summary_enabled: bool = False
    summary_time: Clock = '18:00'

    @model_validator(mode='after')
    def check_working_hours(self):
        if self.work_start >= self.work_end:
            raise ValueError('Working hours must end after they start')
        return self


class ReminderForm(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    due_at: int = Field(ge=0, le=4102444800)
    repeat: Repeat = 'none'
    timezone: str = Field(default='UTC', max_length=64)


class ReminderView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    repeat: Repeat
    timezone: str
    next_at: int
    active: bool


class EventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    kind: str
    title: str
    detail: str
    source_id: str | None
    status: str
    snoozed_until: int | None
    created_at: int
    updated_at: int


class ActionForm(BaseModel):
    action: Literal['done', 'snooze', 'dismiss']


async def load_preferences(db, user):
    row = await db.get(CompanionPreference, user.id)
    return Preferences.model_validate(row.data if row else {})


@router.get('/preferences', response_model=Preferences)
async def get_preferences(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    return await load_preferences(db, user)


@router.put('/preferences', response_model=Preferences)
async def save_preferences(
    form: Preferences, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    row = await db.get(CompanionPreference, user.id)
    if row is None:
        row = CompanionPreference(user_id=user.id)
        db.add(row)
    row.data, row.updated_at = form.model_dump(), int(time.time())
    await db.commit()
    return form


@router.get('/reminders', response_model=list[ReminderView])
async def list_reminders(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    return (
        await db.scalars(
            select(CompanionReminder)
            .where(CompanionReminder.user_id == user.id, CompanionReminder.active.is_(True))
            .order_by(CompanionReminder.next_at)
        )
    ).all()


@router.post('/reminders', response_model=ReminderView, status_code=201)
async def create_reminder(
    form: ReminderForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    count = await db.scalar(
        select(func.count())
        .select_from(CompanionReminder)
        .where(CompanionReminder.user_id == user.id, CompanionReminder.active.is_(True))
    )
    if count >= MAX_REMINDERS:
        raise HTTPException(400, f'You can keep up to {MAX_REMINDERS} active reminders.')
    now = int(time.time())
    zone = resolve_zone(form.timezone)
    due = form.due_at
    if form.repeat == 'none' and due <= now:
        raise HTTPException(400, 'Choose a time in the future.')
    # A weekday series that begins on a weekend, or any series that begins in the past, moves forward.
    if form.repeat != 'none' and (
        due <= now or (form.repeat == 'weekdays' and datetime.fromtimestamp(due, zone).weekday() >= 5)
    ):
        due = next_occurrence(due, form.repeat, zone, now)
    item = CompanionReminder(
        id=str(uuid4()),
        user_id=user.id,
        title=form.title,
        repeat=form.repeat,
        timezone=str(zone),
        next_at=due,
        active=True,
        created_at=now,
    )
    db.add(item)
    await db.commit()
    return item


@router.delete('/reminders/{reminder_id}', status_code=204)
async def delete_reminder(
    reminder_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    item = await db.get(CompanionReminder, reminder_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(404, 'Reminder not found.')
    await db.delete(item)
    await db.commit()
    return Response(status_code=204)


async def refresh_events(db, user, prefs, now):
    now_ts = int(now.timestamp())
    await db.execute(
        delete(CompanionEvent).where(
            CompanionEvent.user_id == user.id, CompanionEvent.updated_at < now_ts - HISTORY_SECONDS
        )
    )
    reminders = (await db.scalars(select(CompanionReminder).where(CompanionReminder.user_id == user.id))).all()
    live = {item['event_key']: item for item in await due_occurrences(db, user, prefs.model_dump(), reminders, now)}
    existing = (
        await db.scalars(
            select(CompanionEvent).where(
                CompanionEvent.user_id == user.id,
                CompanionEvent.status.in_(['pending', 'snoozed']) | CompanionEvent.event_key.in_(list(live)),
            )
        )
    ).all()
    keys = {event.event_key for event in existing}
    visible, snoozed_wellbeing = [], set()

    for event in existing:
        item = live.get(event.event_key)
        if event.status in ('done', 'dismissed'):
            continue
        if event.status == 'snoozed':
            wellbeing = event.kind in ('hydration', 'break')
            if wellbeing:
                snoozed_wellbeing.add(event.kind)
            if event.snoozed_until > now_ts:
                continue
            # Water and break slots roll over, so a snoozed one stays relevant for the rest of its working day.
            same_day = event.event_key.split(':')[1] == now.date().isoformat() if wellbeing else False
            in_hours = prefs.work_start <= now.strftime('%H:%M') <= prefs.work_end
            if not item and not (same_day and in_hours and getattr(prefs, f'{event.kind}_enabled')):
                event.status, event.updated_at = 'expired', now_ts
                snoozed_wellbeing.discard(event.kind)
                continue
        elif not item:
            # Completed at source, switched off, or its time has passed.
            if event.status == 'pending':
                event.status, event.updated_at = 'expired', now_ts
            continue
        elif event.status == 'expired':
            event.status, event.updated_at = 'pending', now_ts
        if item:
            event.title, event.detail = item['title'], item['detail']
        visible.append(event)

    for key, item in live.items():
        if key in keys or item['kind'] in snoozed_wellbeing:
            continue
        event = CompanionEvent(
            id=str(uuid4()), user_id=user.id, status='pending', created_at=now_ts, updated_at=now_ts, **item
        )
        db.add(event)
        visible.append(event)

    await db.commit()
    order = {'meeting': 0, 'custom': 1, 'task': 2, 'briefing': 3, 'eod': 4, 'summary': 5, 'note': 6}
    return sorted(visible, key=lambda e: (order.get(e.kind, 7), e.created_at))


@router.get('/due', response_model=list[EventView])
async def due_events(tz: str = '', user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    prefs = await load_preferences(db, user)
    now = datetime.now(resolve_zone(tz, getattr(user, 'timezone', None)))
    # Quiet hours and Do Not Disturb hold reminders back without discarding them.
    if is_quiet(prefs.model_dump(), now):
        return []
    try:
        return await refresh_events(db, user, prefs, now)
    except IntegrityError:
        # Another open tab recorded the same occurrence first.
        await db.rollback()
        return await refresh_events(db, user, prefs, now)


@router.post('/events/{event_id}/action', response_model=EventView)
async def act_on_event(
    event_id: str, form: ActionForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    event = await db.get(CompanionEvent, event_id)
    if event is None or event.user_id != user.id:
        raise HTTPException(404, 'Reminder not found.')
    if event.status not in ('pending', 'snoozed'):
        return event
    now = int(time.time())
    event.updated_at = now
    if form.action == 'snooze':
        prefs = await load_preferences(db, user)
        until = now + prefs.snooze_minutes * 60
        # Never snooze a meeting past its start.
        if event.starts_at and event.starts_at > now:
            until = min(until, event.starts_at)
        event.status, event.snoozed_until = 'snoozed', until
    else:
        event.status = 'done' if form.action == 'done' else 'dismissed'
        if event.kind == 'custom' and event.source_id:
            reminder = await db.get(CompanionReminder, event.source_id)
            if reminder and reminder.user_id == user.id:
                if reminder.repeat == 'none':
                    reminder.active = False
                else:
                    reminder.next_at = next_occurrence(
                        reminder.next_at, reminder.repeat, resolve_zone(reminder.timezone), now
                    )
        elif event.kind == 'task' and form.action == 'done':
            task = await db.get(CoworkTask, event.source_id)
            if not task or task.assignee_id != user.id:
                raise HTTPException(404, 'This task is no longer assigned to you.')
            if task.status != 'done':
                task.status, task.completed_at, task.updated_at = 'done', now, now
    await db.commit()
    return event


@router.get('/history', response_model=list[EventView])
async def history(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    return (
        await db.scalars(
            select(CompanionEvent)
            .where(CompanionEvent.user_id == user.id)
            .order_by(CompanionEvent.updated_at.desc())
            .limit(100)
        )
    ).all()
