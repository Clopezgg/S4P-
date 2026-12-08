"""Owner-private operational tasks. Never create a financial posting."""

import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class PersonalTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "personal_tasks"
    __table_args__ = (
        CheckConstraint("scope IN ('PERSONAL','BUSINESS','THIRD_PARTY')", name="ck_personal_tasks_scope"),
        CheckConstraint("priority IN ('LOW','NORMAL','HIGH')", name="ck_personal_tasks_priority"),
        CheckConstraint("status IN ('OPEN','DONE','ARCHIVED')", name="ck_personal_tasks_status"),
        CheckConstraint(
            "recurrence IN ('NONE','DAILY','WEEKLY','MONTHLY','YEARLY')",
            name="ck_personal_tasks_recurrence",
        ),
        UniqueConstraint("generated_from_task_id", name="uq_personal_tasks_generated_from"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    context: Mapped[str | None] = mapped_column(String(200), nullable=True)
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    linked_entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    linked_entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    scope: Mapped[str] = mapped_column(String(24), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    recurrence: Mapped[str] = mapped_column(String(16), nullable=False, default="NONE")
    generated_from_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("personal_tasks.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    completed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
