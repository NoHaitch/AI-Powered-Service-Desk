"""Authorized incident intake, tracking, triage, and L1 fulfillment."""

from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import and_, exists, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from app.attachments.service import AttachmentService
from app.attachments.storage import AttachmentError
from app.audit.models import IncidentAuditEvent
from app.core.database import database_session
from app.identity.models import Role, User, UserRole
from app.identity.session import require_browser
from app.tickets.domain import IncidentStatus, triage_priority
from app.tickets.models import IncidentDetail, QueueMembership, SupportQueue, Ticket
from app.tickets.schemas import IncidentClaim, IncidentCreate, IncidentResolution, IncidentTriage

router = APIRouter(prefix="/api/v1", tags=["Incidents"])
Session = Annotated[AsyncSession, Depends(database_session)]


class IncidentSummary(BaseModel):
    id: UUID
    reference: str
    summary: str
    status: str
    priority: int | None
    created_at: datetime
    updated_at: datetime


class IncidentView(IncidentSummary):
    description: str
    assignee_name: str | None
    assigned_at: datetime | None
    resolution_summary: str | None
    resolved_at: datetime | None


class StaffIncident(IncidentView):
    queue: str
    revision: int
    assigned_to: UUID | None
    prompt_review: bool
    impact: str | None
    urgency: str | None


def summary(ticket: Ticket, detail: IncidentDetail) -> IncidentSummary:
    return IncidentSummary(
        id=ticket.id,
        reference=ticket.reference,
        summary=ticket.summary,
        status=detail.status,
        priority=detail.priority,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


def view(ticket: Ticket, detail: IncidentDetail, assignee_name: str | None = None) -> IncidentView:
    return IncidentView(
        **summary(ticket, detail).model_dump(),
        description=ticket.description,
        assignee_name=assignee_name,
        assigned_at=detail.assigned_at,
        resolution_summary=detail.resolution_summary,
        resolved_at=detail.resolved_at,
    )


def staff_view(
    ticket: Ticket, detail: IncidentDetail, queue: str, assignee_name: str | None = None
) -> StaffIncident:
    return StaffIncident(
        **view(ticket, detail, assignee_name).model_dump(),
        queue=queue,
        revision=ticket.revision,
        assigned_to=detail.assigned_to,
        prompt_review=detail.prompt_review,
        impact=detail.impact,
        urgency=detail.urgency,
    )


def has_role(user: UUID, role: str) -> ColumnElement[bool]:
    return exists(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, UserRole.role_id == Role.id)
        .where(User.id == user, User.disabled_at.is_(None), Role.code == role)
    )


def has_l1_membership(user: UUID, queue_id: ColumnElement[UUID]) -> ColumnElement[bool]:
    return and_(
        has_role(user, "agent"),
        exists(
            select(QueueMembership.user_id).where(
                QueueMembership.user_id == user,
                QueueMembership.queue_id == queue_id,
            )
        ),
    )


def incident_read_allowed(user: UUID, staff: ColumnElement[bool]) -> ColumnElement[bool]:
    return or_(staff, and_(Ticket.requester_id == user, has_role(user, "employee")))


async def l1_queue(db: AsyncSession, user: UUID) -> UUID:
    queue = await db.scalar(
        select(SupportQueue.id).where(
            SupportQueue.code == "l1",
            has_l1_membership(user, SupportQueue.id.expression),
        )
    )
    if queue is None:
        raise HTTPException(403)
    return queue


async def claim_ticket_revision(
    db: AsyncSession, actor: UUID, ticket_id: UUID, queue_id: UUID, revision: int
) -> Ticket:
    ticket = await db.scalar(
        update(Ticket)
        .where(
            Ticket.id == ticket_id,
            Ticket.queue_id == queue_id,
            Ticket.revision == revision,
            has_l1_membership(actor, Ticket.queue_id.expression),
        )
        .values(revision=Ticket.revision + 1, updated_at=func.clock_timestamp())
        .returning(Ticket)
    )
    if ticket is None:
        raise HTTPException(409)
    return ticket


async def load_for_transition(
    db: AsyncSession, ticket_id: UUID, queue_id: UUID
) -> tuple[int, IncidentDetail]:
    row = (
        await db.execute(
            select(Ticket.revision, IncidentDetail)
            .join(IncidentDetail, IncidentDetail.ticket_id == Ticket.id)
            .where(Ticket.id == ticket_id, Ticket.queue_id == queue_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404)
    return row[0], row[1]


@router.post("/incidents", status_code=201, response_model=IncidentView)
async def create_incident(form: IncidentCreate, request: Request, db: Session) -> IncidentView:
    async with db.begin():
        actor = (await require_browser(request, db, mutation=True)).identity
        if "employee" not in actor.roles:
            raise HTTPException(403)
        queue_id = await db.scalar(select(SupportQueue.id).where(SupportQueue.code == "l1"))
        if queue_id is None:
            raise HTTPException(503)
        ticket = await db.scalar(
            insert(Ticket)
            .values(
                id=uuid4(),
                requester_id=actor.id,
                queue_id=queue_id,
                summary=form.summary,
                description=form.description,
            )
            .returning(Ticket)
        )
        assert ticket is not None
        detail = await db.scalar(
            insert(IncidentDetail)
            .values(
                ticket_id=ticket.id,
                prompt_review=form.prompt_review,
            )
            .returning(IncidentDetail)
        )
        assert detail is not None
        if form.attachment_ids:
            attachments: AttachmentService = request.app.state.attachments
            try:
                await db.run_sync(
                    attachments.link,
                    ticket.id,
                    actor.id,
                    UUID(request.state.request_id),
                    form.attachment_ids,
                )
            except AttachmentError:
                raise HTTPException(422) from None
        db.add(
            IncidentAuditEvent(
                ticket_id=ticket.id,
                actor_id=actor.id,
                request_id=UUID(request.state.request_id),
                action="submitted",
                resulting_status="new",
            )
        )
        return view(ticket, detail)


@router.get("/incidents", response_model=list[IncidentSummary])
async def list_incidents(
    request: Request,
    db: Session,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> list[IncidentSummary]:
    actor = (await require_browser(request, db)).identity
    if "employee" not in actor.roles:
        raise HTTPException(403)
    rows = (
        await db.execute(
            select(Ticket, IncidentDetail)
            .join(IncidentDetail, IncidentDetail.ticket_id == Ticket.id)
            .where(Ticket.requester_id == actor.id, has_role(actor.id, "employee"))
            .order_by(Ticket.created_at.desc(), Ticket.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [summary(ticket, detail) for ticket, detail in rows]


@router.get("/incidents/{ticket_id}", response_model=StaffIncident | IncidentView)
async def read_incident(ticket_id: UUID, request: Request, db: Session) -> IncidentView:
    user = (await require_browser(request, db)).identity.id
    staff = and_(SupportQueue.code == "l1", has_l1_membership(user, SupportQueue.id.expression))
    assignee_user = aliased(User)
    row = (
        await db.execute(
            select(
                Ticket,
                IncidentDetail,
                SupportQueue.code,
                staff.label("staff"),
                assignee_user.display_name,
            )
            .join(IncidentDetail, IncidentDetail.ticket_id == Ticket.id)
            .join(SupportQueue, SupportQueue.id == Ticket.queue_id)
            .outerjoin(assignee_user, assignee_user.id == IncidentDetail.assigned_to)
            .where(
                Ticket.id == ticket_id,
                incident_read_allowed(user, staff),
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404)
    ticket, detail, code, allowed_staff, assignee = row
    return (
        staff_view(ticket, detail, code, assignee)
        if allowed_staff
        else view(ticket, detail, assignee)
    )


@router.get("/queues/l1/incidents", response_model=list[StaffIncident])
async def list_intake(
    request: Request,
    db: Session,
    flagged_only: bool = False,
    status: IncidentStatus = "new",
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> list[StaffIncident]:
    actor = (await require_browser(request, db)).identity
    queue_id = await l1_queue(db, actor.id)
    assignee = aliased(User)
    query = (
        select(Ticket, IncidentDetail, assignee.display_name)
        .join(IncidentDetail, IncidentDetail.ticket_id == Ticket.id)
        .outerjoin(assignee, assignee.id == IncidentDetail.assigned_to)
        .where(
            Ticket.queue_id == queue_id,
            IncidentDetail.status == status,
            has_l1_membership(actor.id, Ticket.queue_id.expression),
        )
    )
    if flagged_only:
        query = query.where(IncidentDetail.prompt_review.is_(True))
    rows = (
        await db.execute(query.order_by(Ticket.created_at, Ticket.id).limit(limit).offset(offset))
    ).all()
    return [staff_view(ticket, detail, "l1", assignee) for ticket, detail, assignee in rows]


@router.post("/incidents/{ticket_id}/triage", response_model=StaffIncident)
async def triage(
    ticket_id: UUID,
    form: IncidentTriage,
    request: Request,
    db: Session,
) -> StaffIncident:
    async with db.begin():
        actor = (await require_browser(request, db, mutation=True)).identity
        queue_id = await l1_queue(db, actor.id)
        revision, detail = await load_for_transition(db, ticket_id, queue_id)
        if detail.status != "new" or (
            form.expected_revision is not None and form.expected_revision != revision
        ):
            raise HTTPException(409)
        updated = await claim_ticket_revision(db, actor.id, ticket_id, queue_id, revision)
        priority = triage_priority(form.impact, form.urgency)
        detail.status = "triaged"
        detail.impact = form.impact
        detail.urgency = form.urgency
        detail.priority = priority
        detail.triaged_at = updated.updated_at
        db.add(
            IncidentAuditEvent(
                ticket_id=ticket_id,
                actor_id=actor.id,
                request_id=UUID(request.state.request_id),
                action="triaged",
                prior_status="new",
                resulting_status="triaged",
                impact=form.impact,
                urgency=form.urgency,
                priority=priority,
            )
        )
        return staff_view(updated, detail, "l1")


@router.post("/incidents/{ticket_id}/claim", response_model=StaffIncident)
async def claim(
    ticket_id: UUID, form: IncidentClaim, request: Request, db: Session
) -> StaffIncident:
    async with db.begin():
        actor = (await require_browser(request, db, mutation=True)).identity
        queue_id = await l1_queue(db, actor.id)
        revision, detail = await load_for_transition(db, ticket_id, queue_id)
        if detail.status != "triaged" or revision != form.expected_revision:
            raise HTTPException(409)
        ticket = await claim_ticket_revision(db, actor.id, ticket_id, queue_id, revision)
        detail.status = "assigned"
        detail.assigned_to = actor.id
        detail.assigned_at = ticket.updated_at
        db.add(
            IncidentAuditEvent(
                ticket_id=ticket_id,
                actor_id=actor.id,
                request_id=UUID(request.state.request_id),
                action="claimed",
                prior_status="triaged",
                resulting_status="assigned",
            )
        )
        return staff_view(ticket, detail, "l1", actor.display_name)


@router.post("/incidents/{ticket_id}/resolve", response_model=StaffIncident)
async def resolve(
    ticket_id: UUID, form: IncidentResolution, request: Request, db: Session
) -> StaffIncident:
    async with db.begin():
        actor = (await require_browser(request, db, mutation=True)).identity
        queue_id = await l1_queue(db, actor.id)
        revision, detail = await load_for_transition(db, ticket_id, queue_id)
        if detail.status != "assigned":
            raise HTTPException(409)
        if detail.assigned_to != actor.id:
            raise HTTPException(403)
        if revision != form.expected_revision:
            raise HTTPException(409)
        ticket = await claim_ticket_revision(db, actor.id, ticket_id, queue_id, revision)
        detail.status = "resolved"
        detail.resolution_summary = form.summary
        detail.resolved_at = ticket.updated_at
        db.add(
            IncidentAuditEvent(
                ticket_id=ticket_id,
                actor_id=actor.id,
                request_id=UUID(request.state.request_id),
                action="resolved",
                prior_status="assigned",
                resulting_status="resolved",
            )
        )
        return staff_view(ticket, detail, "l1", actor.display_name)
