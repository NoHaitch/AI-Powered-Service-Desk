"""Employee ticket totals and latest updates across both ticket types."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import and_, exists, false, func, null, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import ServiceRequest
from app.core.database import database_session
from app.identity.session import require_browser, require_employee
from app.tickets.models import IncidentDetail, SupportQueue, Ticket
from app.tickets.routes import has_l1_membership, has_role

router = APIRouter(prefix="/api/v1/portal", tags=["Employee portal"])


class TicketUpdate(BaseModel):
    id: UUID
    kind: str
    reference: str
    summary: str
    status: str
    updated_at: datetime


class Dashboard(BaseModel):
    total: int
    reviewed: int
    resolved: int
    recent: list[TicketUpdate]


@router.get("/ticket-summary", response_model=Dashboard)
async def ticket_summary(
    request: Request, db: Annotated[AsyncSession, Depends(database_session)]
) -> Dashboard:
    actor = await require_employee(request, db)
    owned = Ticket.requester_id == actor
    columns = (Ticket.id, Ticket.kind, Ticket.reference, Ticket.summary, Ticket.updated_at)
    tickets = union_all(
        select(*columns, IncidentDetail.status)
        .join(IncidentDetail, IncidentDetail.ticket_id == Ticket.id)
        .where(owned),
        select(*columns, ServiceRequest.status)
        .join(ServiceRequest, ServiceRequest.ticket_id == Ticket.id)
        .where(owned),
    ).subquery()
    rows = (
        (
            await db.execute(
                select(
                    tickets,
                    func.count().over().label("total"),
                    func.count()
                    .filter(tickets.c.status.in_(("triaged", "assigned", "resolved")))
                    .over()
                    .label("reviewed"),
                    func.count().filter(tickets.c.status == "resolved").over().label("resolved"),
                )
                .where(has_role(actor, "employee"))
                .order_by(tickets.c.updated_at.desc(), tickets.c.id.desc())
                .limit(5)
            )
        )
        .mappings()
        .all()
    )
    first = rows[0] if rows else {}
    return Dashboard(
        total=first.get("total", 0),
        reviewed=first.get("reviewed", 0),
        resolved=first.get("resolved", 0),
        recent=[TicketUpdate.model_validate(dict(row)) for row in rows],
    )


class TicketCount(BaseModel):
    kind: str
    status: str
    count: int


class WorkspaceSummary(BaseModel):
    scope: Literal["organization", "queue"]
    can_review: bool
    total: int
    assigned_to_me: int
    counts: list[TicketCount]


workspace_router = APIRouter(prefix="/api/v1/workspace", tags=["Workspace statistics"])


@workspace_router.get("/ticket-summary", response_model=WorkspaceSummary)
async def workspace_summary(
    request: Request, db: Annotated[AsyncSession, Depends(database_session)]
) -> WorkspaceSummary:
    identity = (await require_browser(request, db)).identity
    admin = "administrator" in identity.roles
    if not admin and "agent" not in identity.roles:
        raise HTTPException(403)
    actor = identity.id
    queue = SupportQueue.code == "l1"
    member = has_l1_membership(actor, SupportQueue.id.expression)
    can_review = bool(await db.scalar(select(exists(select(SupportQueue.id).where(queue, member)))))
    organization = has_role(actor, "administrator") if admin else false()
    incident_scope = or_(organization, and_(queue, member))
    incidents = (
        select(
            Ticket.kind,
            IncidentDetail.status,
            IncidentDetail.assigned_to,
            (queue & member).label("reviewable"),
        )
        .join(IncidentDetail, IncidentDetail.ticket_id == Ticket.id)
        .join(SupportQueue, SupportQueue.id == Ticket.queue_id)
        .where(incident_scope)
    )
    requests = (
        select(
            Ticket.kind,
            ServiceRequest.status,
            null().label("assigned_to"),
            false().label("reviewable"),
        )
        .join(ServiceRequest, ServiceRequest.ticket_id == Ticket.id)
        .where(organization)
    )
    scoped = union_all(incidents, requests).subquery()
    rows = (
        await db.execute(
            select(
                scoped.c.kind,
                scoped.c.status,
                func.count().label("ticket_count"),
                func.count()
                .filter(
                    scoped.c.reviewable,
                    scoped.c.status == "assigned",
                    scoped.c.assigned_to == actor,
                )
                .label("mine"),
            )
            .group_by(scoped.c.kind, scoped.c.status)
            .order_by(scoped.c.kind, scoped.c.status)
        )
    ).all()
    return WorkspaceSummary(
        scope="organization" if admin else "queue",
        can_review=can_review,
        total=sum(row.ticket_count for row in rows),
        assigned_to_me=sum(row.mine for row in rows),
        counts=[
            TicketCount(kind=row.kind, status=row.status, count=row.ticket_count) for row in rows
        ],
    )
