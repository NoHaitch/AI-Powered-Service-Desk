"""Shared ticket visibility for related resources."""

from uuid import UUID

from sqlalchemy import Select, and_, select

from app.catalog.models import ServiceRequest
from app.tickets.models import IncidentDetail, SupportQueue, Ticket
from app.tickets.routes import has_l1_membership, has_role, incident_read_allowed


def visible_ticket(ticket_id: UUID, actor: UUID, *, service_request: bool) -> Select[tuple[UUID]]:
    if service_request:
        return (
            select(Ticket.id)
            .join(ServiceRequest, ServiceRequest.ticket_id == Ticket.id)
            .where(
                Ticket.id == ticket_id, Ticket.requester_id == actor, has_role(actor, "employee")
            )
        )
    staff = and_(SupportQueue.code == "l1", has_l1_membership(actor, Ticket.queue_id.expression))
    return (
        select(Ticket.id)
        .join(IncidentDetail, IncidentDetail.ticket_id == Ticket.id)
        .join(SupportQueue, SupportQueue.id == Ticket.queue_id)
        .where(Ticket.id == ticket_id, incident_read_allowed(actor, staff))
    )
