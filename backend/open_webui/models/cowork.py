"""Persistent Zea Cowork productivity records."""

from sqlalchemy import BigInteger, Column, Index, LargeBinary, String, Text, UniqueConstraint

from open_webui.internal.db import Base


class CoworkTask(Base):
    __tablename__ = 'cowork_task'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String, nullable=False)
    assignee_id = Column(String, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(20), nullable=False)
    priority = Column(String(20), nullable=False)
    due_date = Column(String(10), nullable=True)
    completed_at = Column(BigInteger, nullable=True)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)
    __table_args__ = (Index('ix_cowork_task_owner', 'owner_id'), Index('ix_cowork_task_assignee', 'assignee_id'))


class CoworkReport(Base):
    __tablename__ = 'cowork_report'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String, nullable=False)
    report_date = Column(String(10), nullable=False)
    completed = Column(Text, nullable=False)
    in_progress = Column(Text, nullable=False)
    blockers = Column(Text, nullable=False)
    tomorrow = Column(Text, nullable=False)
    status = Column(String(20), nullable=False)
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)
    __table_args__ = (UniqueConstraint('owner_id', 'report_date', name='uq_cowork_report_owner_date'),)


class CoworkArtifact(Base):
    __tablename__ = 'cowork_artifact'
    id = Column(String(36), primary_key=True)
    owner_id = Column(String, nullable=False, index=True)
    title = Column(String(200), nullable=False)
    filename = Column(String(250), nullable=False)
    format = Column(String(10), nullable=False)
    mime_type = Column(String(120), nullable=False)
    size = Column(BigInteger, nullable=False)
    content = Column(LargeBinary, nullable=False)
    created_at = Column(BigInteger, nullable=False)
