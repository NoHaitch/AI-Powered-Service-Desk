"""Service definitions and versioned form schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CatalogService(Base):
    __tablename__ = "catalog_services"

    slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    details: Mapped[str] = mapped_column(Text)
    criteria: Mapped[str] = mapped_column(Text)
    preparation: Mapped[list[str]] = mapped_column(ARRAY(Text))
    processing_estimate: Mapped[str] = mapped_column(Text)
    published: Mapped[bool] = mapped_column(server_default=true())


class CatalogForm(Base):
    __tablename__ = "catalog_forms"
    __table_args__ = (CheckConstraint("version > 0", name="ck_catalog_form_version"),)

    service_slug: Mapped[str] = mapped_column(
        ForeignKey("desk.catalog_services.slug"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["service_slug", "form_version"],
            ["desk.catalog_forms.service_slug", "desk.catalog_forms.version"],
            name="fk_service_requests_form",
        ),
        CheckConstraint("status = 'submitted'", name="ck_service_requests_status"),
        CheckConstraint("jsonb_typeof(answers) = 'object'", name="ck_service_requests_answers"),
    )

    ticket_id: Mapped[UUID] = mapped_column(
        ForeignKey("desk.tickets.service_request_id"), primary_key=True
    )
    service_slug: Mapped[str] = mapped_column(String(100))
    form_version: Mapped[int]
    answers: Mapped[dict[str, str]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, server_default=text("'submitted'"))


class ServiceRequestAudit(Base):
    __tablename__ = "service_request_submissions"
    __mapper_args__ = {"eager_defaults": False}

    ticket_id: Mapped[UUID] = mapped_column(
        ForeignKey("desk.service_requests.ticket_id"), primary_key=True
    )
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("desk.users.id"))
    request_id: Mapped[UUID]
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
