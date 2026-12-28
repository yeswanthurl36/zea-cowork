"""Authenticated productivity APIs for the internal Zea Cowork workspace."""

import time
from datetime import date, datetime, timezone
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from typing_extensions import Annotated

from open_webui.internal.db import get_async_session
from open_webui.models.cowork import CoworkArtifact, CoworkReport, CoworkTask
from open_webui.models.users import User
from open_webui.utils.auth import get_verified_user
from open_webui.utils.cowork_artifacts import MIME_TYPES, filename_for, generate_artifact
from open_webui.utils.cowork_email import artifact_to_email

router = APIRouter()
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
TaskStatus = Literal['todo', 'in_progress', 'blocked', 'done']
Priority = Literal['low', 'normal', 'high', 'urgent']
FileFormat = Literal['xlsx', 'docx', 'pptx', 'pdf', 'csv']


class TaskForm(BaseModel):
    title: Title
    description: str = Field(default='', max_length=10000)
    status: TaskStatus = 'todo'
    priority: Priority = 'normal'
    due_date: date | None = None
    assignee_id: str | None = Field(default=None, max_length=100)


class TaskView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    owner_id: str
    assignee_id: str
    title: str
    description: str
    status: TaskStatus
    priority: Priority
    due_date: str | None
    completed_at: int | None
    created_at: int
    updated_at: int


class ReportForm(BaseModel):
    report_date: date
    completed: str = Field(default='', max_length=20000)
    in_progress: str = Field(default='', max_length=20000)
    blockers: str = Field(default='', max_length=20000)
    tomorrow: str = Field(default='', max_length=20000)
    status: Literal['draft', 'submitted'] = 'draft'


class ReportView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    owner_id: str
    report_date: str
    completed: str
    in_progress: str
    blockers: str
    tomorrow: str
    status: str
    created_at: int
    updated_at: int


class ArtifactForm(BaseModel):
    title: Title
    format: FileFormat
    content: str = Field(min_length=1, max_length=160000)


class ArtifactView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    filename: str
    format: FileFormat
    size: int
    created_at: int


class ExportForm(BaseModel):
    format: FileFormat = 'xlsx'


def task_scope(user):
    # Administrators can review/assign team tasks; regular users only see tasks they own or are assigned.
    return True if user.role == 'admin' else or_(CoworkTask.owner_id == user.id, CoworkTask.assignee_id == user.id)


def report_scope(user):
    # Administrators see submitted team reports only, never another employee's drafts.
    return (
        or_(CoworkReport.owner_id == user.id, CoworkReport.status == 'submitted')
        if user.role == 'admin'
        else CoworkReport.owner_id == user.id
    )


async def accessible_task(db, user, task_id):
    item = (await db.scalars(select(CoworkTask).where(CoworkTask.id == task_id, task_scope(user)))).first()
    if item is None:
        raise HTTPException(404, 'Task not found.')
    return item


async def assignee(db, user, requested, default):
    target = requested or default
    if target != default and target != user.id and user.role != 'admin':
        raise HTTPException(403, 'Only administrators can assign tasks to other employees.')
    if target != default:
        valid = (await db.scalars(select(User.id).where(User.id == target, User.role.in_(['user', 'admin'])))).first()
        if not valid:
            raise HTTPException(400, 'Select an active employee.')
    return target


@router.get('/team')
async def list_team(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    if user.role != 'admin':
        return [{'id': user.id, 'name': user.name}]
    rows = (
        await db.execute(select(User.id, User.name).where(User.role.in_(['admin', 'user'])).order_by(User.name))
    ).all()
    return [{'id': row.id, 'name': row.name} for row in rows]


@router.get('/tasks', response_model=list[TaskView])
async def list_tasks(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    return (
        await db.scalars(select(CoworkTask).where(task_scope(user)).order_by(CoworkTask.updated_at.desc()).limit(1000))
    ).all()


@router.post('/tasks', response_model=TaskView, status_code=201)
async def create_task(form: TaskForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    target = await assignee(db, user, form.assignee_id, user.id)
    now = int(time.time())
    item = CoworkTask(
        id=str(uuid4()),
        owner_id=user.id,
        assignee_id=target,
        title=form.title,
        description=form.description,
        status=form.status,
        priority=form.priority,
        due_date=form.due_date.isoformat() if form.due_date else None,
        completed_at=now if form.status == 'done' else None,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    await db.commit()
    return item


@router.put('/tasks/{task_id}', response_model=TaskView)
async def update_task(
    task_id: str, form: TaskForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    item = await accessible_task(db, user, task_id)
    if form.assignee_id and form.assignee_id != item.assignee_id and user.role != 'admin':
        raise HTTPException(403, 'Only administrators can reassign tasks.')
    item.assignee_id = await assignee(db, user, form.assignee_id, item.assignee_id)
    item.title, item.description, item.priority = form.title, form.description, form.priority
    item.due_date = form.due_date.isoformat() if form.due_date else None
    if form.status == 'done' and item.status != 'done':
        item.completed_at = int(time.time())
    elif form.status != 'done':
        item.completed_at = None
    item.status = form.status
    item.updated_at = int(time.time())
    await db.commit()
    return item


@router.delete('/tasks/{task_id}', status_code=204)
async def remove_task(task_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    item = await accessible_task(db, user, task_id)
    if item.owner_id != user.id and user.role != 'admin':
        raise HTTPException(403, 'Only the task owner or an administrator can delete this task.')
    await db.delete(item)
    await db.commit()
    return Response(status_code=204)


@router.get('/reports', response_model=list[ReportView])
async def list_reports(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    return (
        await db.scalars(
            select(CoworkReport)
            .where(report_scope(user))
            .order_by(CoworkReport.report_date.desc(), CoworkReport.updated_at.desc())
            .limit(366)
        )
    ).all()


@router.get('/reports/suggest')
async def suggest_report(
    report_date: date, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    try:
        tz = ZoneInfo(user.timezone or 'UTC')
    except (AttributeError, ValueError, KeyError):
        tz = timezone.utc
    tasks = (await db.scalars(select(CoworkTask).where(CoworkTask.assignee_id == user.id).limit(1000))).all()

    def completed_today(task):
        return task.completed_at and datetime.fromtimestamp(task.completed_at, tz).date() == report_date

    def lines(items):
        return '\n'.join(f'- {t.title}' for t in items)

    return {
        'completed': lines(t for t in tasks if t.status == 'done' and completed_today(t)),
        'in_progress': lines(t for t in tasks if t.status == 'in_progress'),
        'blockers': lines(t for t in tasks if t.status == 'blocked'),
        'tomorrow': lines(t for t in tasks if t.status == 'todo'),
    }


@router.put('/reports', response_model=ReportView)
async def save_report(form: ReportForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    day = form.report_date.isoformat()
    item = (
        await db.scalars(select(CoworkReport).where(CoworkReport.owner_id == user.id, CoworkReport.report_date == day))
    ).first()
    now = int(time.time())
    if item is None:
        item = CoworkReport(id=str(uuid4()), owner_id=user.id, report_date=day, created_at=now)
        db.add(item)
    for key in ('completed', 'in_progress', 'blockers', 'tomorrow', 'status'):
        setattr(item, key, getattr(form, key))
    item.updated_at = now
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, 'A report for this date was saved concurrently. Refresh and try again.')
    return item


@router.get('/artifacts', response_model=list[ArtifactView])
async def list_artifacts(user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)):
    rows = (
        (
            await db.execute(
                select(
                    CoworkArtifact.id,
                    CoworkArtifact.title,
                    CoworkArtifact.filename,
                    CoworkArtifact.format,
                    CoworkArtifact.size,
                    CoworkArtifact.created_at,
                )
                .where(CoworkArtifact.owner_id == user.id)
                .order_by(CoworkArtifact.created_at.desc())
                .limit(100)
            )
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


async def store_artifact(
    db, user, title, fmt, content, rows=None, template=None, fields=None, context=None, schedule=None
):
    owned = await db.scalar(select(func.count()).select_from(CoworkArtifact).where(CoworkArtifact.owner_id == user.id))
    if owned >= 100:
        raise HTTPException(400, 'Your generated-file library is full (100 files). Delete older files first.')
    try:
        blob = await run_in_threadpool(
            generate_artifact, title, content, fmt, rows, template, fields, context, schedule
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    item = CoworkArtifact(
        id=str(uuid4()),
        owner_id=user.id,
        title=title,
        filename=filename_for(title, fmt),
        format=fmt,
        mime_type=MIME_TYPES[fmt],
        size=len(blob),
        content=blob,
        created_at=int(time.time()),
    )
    db.add(item)
    await db.commit()
    return item


@router.post('/artifacts', response_model=ArtifactView, status_code=201)
async def make_artifact(
    form: ArtifactForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    return await store_artifact(db, user, form.title, form.format, form.content)


@router.post('/tasks/export', response_model=ArtifactView)
async def export_tasks(
    form: ExportForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    tasks = (
        await db.scalars(select(CoworkTask).where(task_scope(user)).order_by(CoworkTask.created_at).limit(999))
    ).all()
    rows = [['Task', 'Status', 'Priority', 'Due date', 'Description']]
    rows.extend([[t.title, t.status, t.priority, t.due_date or '', t.description] for t in tasks])
    text = '\n'.join(' | '.join(row) for row in rows)
    return await store_artifact(db, user, 'Zea Task Tracker', form.format, text, rows)


@router.post('/reports/{report_id}/export', response_model=ArtifactView)
async def export_report(
    report_id: str, form: ExportForm, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    item = (await db.scalars(select(CoworkReport).where(CoworkReport.id == report_id, report_scope(user)))).first()
    if item is None:
        raise HTTPException(404, 'Report not found.')
    sections = [
        ('Completed', item.completed),
        ('In progress', item.in_progress),
        ('Blockers', item.blockers),
        ('Tomorrow', item.tomorrow),
    ]
    text = '\n\n'.join(f'# {label}\n{value or "None reported"}' for label, value in sections)
    rows = [['Section', 'Details']] + [[label, value] for label, value in sections]
    return await store_artifact(db, user, f'EOD Report {item.report_date}', form.format, text, rows)


async def owned_artifact(db, user, artifact_id):
    item = (
        await db.scalars(
            select(CoworkArtifact).where(CoworkArtifact.id == artifact_id, CoworkArtifact.owner_id == user.id)
        )
    ).first()
    if item is None:
        raise HTTPException(404, 'File not found.')
    return item


@router.get('/artifacts/{artifact_id}/download')
async def download_artifact(
    artifact_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    item = await owned_artifact(db, user, artifact_id)
    return Response(
        content=item.content,
        media_type=item.mime_type,
        headers={
            'Content-Disposition': f'attachment; filename="{item.filename}"',
            'Cache-Control': 'private, no-store',
            'X-Content-Type-Options': 'nosniff',
        },
    )


@router.get('/artifacts/{artifact_id}/email')
async def email_artifact(
    artifact_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    """The file as email-ready HTML, so it can be pasted into Outlook or Gmail as a formatted table."""
    item = await owned_artifact(db, user, artifact_id)
    try:
        return await run_in_threadpool(artifact_to_email, item.content, item.format)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(400, 'This file could not be prepared for email. Download it instead.') from exc


@router.delete('/artifacts/{artifact_id}', status_code=204)
async def delete_artifact(
    artifact_id: str, user=Depends(get_verified_user), db: AsyncSession = Depends(get_async_session)
):
    item = await owned_artifact(db, user, artifact_id)
    await db.delete(item)
    await db.commit()
    return Response(status_code=204)
