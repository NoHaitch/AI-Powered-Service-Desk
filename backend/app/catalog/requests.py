"""Employee submission and owner-scoped service request reads."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Select, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.attachments.service import AttachmentService
from app.attachments.storage import AttachmentError
from app.core.database import database_session
from app.identity.session import require_browser
from app.tickets.models import SupportQueue, Ticket
from app.tickets.routes import has_role

from .answers import validate_answers
from .models import CatalogForm, CatalogService, ServiceRequest, ServiceRequestAudit

router = APIRouter(prefix="/api/v1/service-requests", tags=["Service requests"])
Session = Annotated[AsyncSession, Depends(database_session)]
Answer = Annotated[str, Field(max_length=4000)]


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    service_slug: Annotated[str, Field(max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
    form_version: Annotated[int, Field(gt=0, le=2_147_483_647)]
    answers: Annotated[dict[str, Answer], Field(max_length=32)]
    attachment_ids: list[Annotated[UUID, Field(strict=False)]] = Field(
        default_factory=list, max_length=100
    )


class Summary(BaseModel):
    id: UUID
    reference: str
    summary: str
    service_title: str
    status: str
    created_at: datetime


class AnswerView(BaseModel):
    key: str
    label: str
    value: str


class Detail(Summary):
    form_version: int
    answers: list[AnswerView]


def summary(ticket: Ticket, detail: ServiceRequest, service: CatalogService) -> Summary:
    return Summary(
        id=ticket.id,
        reference=ticket.reference,
        summary=ticket.summary,
        service_title=service.title,
        status=detail.status,
        created_at=ticket.created_at,
    )


def request_detail(
    ticket: Ticket,
    detail: ServiceRequest,
    service: CatalogService,
    form: CatalogForm,
) -> Detail:
    return Detail(
        **summary(ticket, detail, service).model_dump(),
        form_version=detail.form_version,
        answers=[
            AnswerView(
                key=key,
                label=form.definition["properties"][key]["title"],
                value=detail.answers[key],
            )
            for key in form.definition["x-field-order"]
            if key in detail.answers
        ],
    )


async def employee(request: Request, db: AsyncSession, *, mutation: bool = False) -> UUID:
    actor = (await require_browser(request, db, mutation=mutation)).identity
    if "employee" not in actor.roles:
        raise HTTPException(403)
    return actor.id


def owned_requests(actor: UUID) -> Select[tuple[Ticket, ServiceRequest, CatalogService]]:
    return (
        select(Ticket, ServiceRequest, CatalogService)
        .join(ServiceRequest, ServiceRequest.ticket_id == Ticket.id)
        .join(CatalogService, CatalogService.slug == ServiceRequest.service_slug)
        .where(Ticket.requester_id == actor, has_role(actor, "employee"))
    )


@router.post("", status_code=201, response_model=Detail)
async def submit(form: Submission, request: Request, db: Session) -> Detail:
    async with db.begin():
        actor = await employee(request, db, mutation=True)
        # Synchronize form selection with the catalog importer.
        await db.execute(text("SELECT pg_advisory_xact_lock_shared(8230715)"))
        row = (
            await db.execute(
                select(CatalogService, CatalogForm)
                .join(CatalogForm, CatalogForm.service_slug == CatalogService.slug)
                .where(CatalogService.slug == form.service_slug, CatalogService.published.is_(True))
                .order_by(CatalogForm.version.desc())
                .limit(1)
            )
        ).one_or_none()
        if row is None:
            raise HTTPException(404)
        service, current = row
        if current.version != form.form_version:
            raise HTTPException(409)
        try:
            answers = validate_answers(current.definition, form.answers)
        except ValueError:
            raise HTTPException(422) from None
        queue = await db.scalar(select(SupportQueue.id).where(SupportQueue.code == "fulfillment"))
        if queue is None:
            raise HTTPException(503)
        ticket = await db.scalar(
            insert(Ticket)
            .values(
                kind="service_request",
                requester_id=actor,
                queue_id=queue,
                summary=answers["item"],
                description=answers["justification"],
            )
            .returning(Ticket)
        )
        assert ticket is not None
        detail = await db.scalar(
            insert(ServiceRequest)
            .values(
                ticket_id=ticket.id,
                service_slug=service.slug,
                form_version=current.version,
                answers=answers,
            )
            .returning(ServiceRequest)
        )
        assert detail is not None
        if form.attachment_ids:
            attachments: AttachmentService = request.app.state.attachments
            try:
                await db.run_sync(
                    attachments.link,
                    ticket.id,
                    actor,
                    UUID(request.state.request_id),
                    form.attachment_ids,
                )
            except AttachmentError:
                raise HTTPException(422) from None
        db.add(
            ServiceRequestAudit(
                ticket_id=ticket.id, actor_id=actor, request_id=UUID(request.state.request_id)
            )
        )
        return request_detail(ticket, detail, service, current)


@router.get("", response_model=list[Summary])
async def list_requests(
    request: Request,
    db: Session,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> list[Summary]:
    actor = await employee(request, db)
    rows = await db.execute(
        owned_requests(actor)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [summary(ticket, detail, service) for ticket, detail, service in rows]


@router.get("/{ticket_id}", response_model=Detail)
async def read_request(ticket_id: UUID, request: Request, db: Session) -> Detail:
    actor = await employee(request, db)
    row = (
        await db.execute(
            owned_requests(actor)
            .add_columns(CatalogForm)
            .join(
                CatalogForm,
                (CatalogForm.service_slug == ServiceRequest.service_slug)
                & (CatalogForm.version == ServiceRequest.form_version),
            )
            .where(Ticket.id == ticket_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404)
    return request_detail(*row)
