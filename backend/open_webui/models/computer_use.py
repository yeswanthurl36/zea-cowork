"""Persistent Zea Computer Use task history. Screenshots are never stored; typed text is stored only as a length."""

from sqlalchemy import BigInteger, Column, Index, Integer, String, Text

from open_webui.internal.db import Base


class ComputerUseTask(Base):
    __tablename__ = 'computer_use_task'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String, nullable=False)
    goal = Column(Text, nullable=False)
    mode = Column(String(20), nullable=False)
    model_id = Column(String(200), nullable=False)
    status = Column(String(30), nullable=False)
    summary = Column(Text, nullable=False, default='')
    confirm_every = Column(Integer, nullable=False, default=0)
    # JSON: model calls, latencies and token counts for this task (no screenshots, no typed text).
    metrics = Column(Text, nullable=False, default='{}', server_default='{}')
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)
    finished_at = Column(BigInteger, nullable=True)
    __table_args__ = (Index('ix_computer_use_task_owner', 'owner_id'),)


class ComputerUseAction(Base):
    __tablename__ = 'computer_use_action'
    id = Column(String(36), primary_key=True)
    task_id = Column(String(36), nullable=False)
    owner_id = Column(String, nullable=False)
    seq = Column(Integer, nullable=False)
    kind = Column(String(20), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(20), nullable=False)
    risk = Column(Text, nullable=True)
    detail = Column(Text, nullable=False, default='{}')
    error = Column(Text, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    __table_args__ = (Index('ix_computer_use_action_task', 'task_id'),)


class ComputerUseDevice(Base):
    """A computer the user has paired. Only a hash of its token is kept."""

    __tablename__ = 'computer_use_device'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String, nullable=False)
    name = Column(String(100), nullable=False)
    token_hash = Column(String(64), nullable=False)
    created_at = Column(BigInteger, nullable=False)
    last_seen = Column(BigInteger, nullable=False)
    __table_args__ = (
        Index('ix_computer_use_device_owner', 'owner_id'),
        Index('uq_computer_use_device_token', 'token_hash', unique=True),
    )
