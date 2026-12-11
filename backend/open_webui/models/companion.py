"""Per-employee Zea Companion preferences, custom reminders and reminder history."""

from sqlalchemy import JSON, BigInteger, Boolean, Column, Index, String, Text, UniqueConstraint

from open_webui.internal.db import Base


class CompanionPreference(Base):
    __tablename__ = 'companion_preference'
    user_id = Column(String, primary_key=True)
    data = Column(JSON, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class CompanionReminder(Base):
    __tablename__ = 'companion_reminder'
    id = Column(String(36), primary_key=True)
    user_id = Column(String, nullable=False)
    title = Column(String(200), nullable=False)
    repeat = Column(String(10), nullable=False)
    # IANA zone, so recurring reminders keep their wall-clock time across DST changes.
    timezone = Column(String(64), nullable=False)
    next_at = Column(BigInteger, nullable=False)
    active = Column(Boolean, nullable=False)
    created_at = Column(BigInteger, nullable=False)
    __table_args__ = (Index('ix_companion_reminder_user', 'user_id'),)


class CompanionEvent(Base):
    """One delivered reminder occurrence. It is both the live bubble state and the history."""

    __tablename__ = 'companion_event'
    id = Column(String(36), primary_key=True)
    user_id = Column(String, nullable=False)
    event_key = Column(String(200), nullable=False)
    kind = Column(String(20), nullable=False)
    title = Column(String(300), nullable=False)
    detail = Column(Text, nullable=False)
    source_id = Column(String, nullable=True)
    status = Column(String(10), nullable=False)
    snoozed_until = Column(BigInteger, nullable=True)
    starts_at = Column(BigInteger, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)
    __table_args__ = (
        UniqueConstraint('user_id', 'event_key', name='uq_companion_event_occurrence'),
        Index('ix_companion_event_user_updated', 'user_id', 'updated_at'),
    )
