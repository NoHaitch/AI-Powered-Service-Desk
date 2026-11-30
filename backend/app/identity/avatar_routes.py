"""Authenticated profile photos and ticket-scoped people."""

from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from anyio import CapacityLimiter, WouldBlock, fail_after, to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import Select, and_, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import ClientDisconnect

from app.core.database import database_session
from app.identity.avatar_image import FORMATS, MAX_AVATAR_UPLOAD, normalize_avatar
from app.identity.models import User, UserAvatar
from app.identity.session import require_browser
from app.tickets.access import visible_ticket
from app.tickets.models import IncidentDetail, Ticket

router = APIRouter(prefix="/api/v1", tags=["Profile photos"])
Session = Annotated[AsyncSession, Depends(database_session)]
TicketCollection = Literal["incidents", "service-requests"]
Relation = Literal["requester", "assignee"]


class Person(BaseModel):
    relation: Relation
    display_name: str
    photo_url: str | None


def avatar_response(request: Request, image: bytes | None) -> Response:
    if image is None:
        raise HTTPException(404)
    tag = f'"{sha256(image).hexdigest()}"'
    headers = {"ETag": tag, "Cache-Control": "private, no-cache", "Vary": "Cookie"}
    validators = request.headers.get("if-none-match", "").split(",")
    if any(value.strip().removeprefix("W/") in (tag, "*") for value in validators):
        return Response(status_code=304, headers=headers)
    headers["Content-Disposition"] = "inline"
    return Response(image, media_type="image/jpeg", headers=headers)


@router.get("/profile/avatar", response_class=Response)
async def own_avatar(request: Request, db: Session) -> Response:
    actor = (await require_browser(request, db)).identity.id
    return avatar_response(
        request, await db.scalar(select(UserAvatar.image).where(UserAvatar.user_id == actor))
    )


@router.put("/profile/avatar", status_code=204)
async def put_avatar(request: Request, db: Session) -> None:
    media_type = request.headers.get("content-type", "")
    async with db.begin():
        actor = (await require_browser(request, db, mutation=True)).identity.id
    if media_type not in FORMATS:
        raise HTTPException(415)
    slots: CapacityLimiter = request.app.state.avatar_upload_slots
    try:
        slots.acquire_nowait()
    except WouldBlock:
        raise HTTPException(503) from None
    try:
        data = bytearray()
        with fail_after(20):
            async for chunk in request.stream():
                if len(data) + len(chunk) > MAX_AVATAR_UPLOAD:
                    raise HTTPException(413)
                data.extend(chunk)
        try:
            image = await to_thread.run_sync(normalize_avatar, bytes(data), media_type)
        except ValueError:
            raise HTTPException(422) from None
        async with db.begin():
            current = (await require_browser(request, db, mutation=True)).identity
            if current.id != actor:
                raise HTTPException(403)
            await db.execute(
                insert(UserAvatar)
                .values(user_id=actor, image=image)
                .on_conflict_do_update(index_elements=[UserAvatar.user_id], set_={"image": image})
            )
    except TimeoutError, ClientDisconnect:
        raise HTTPException(408) from None
    finally:
        slots.release()


@router.delete("/profile/avatar", status_code=204)
async def remove_avatar(request: Request, db: Session) -> None:
    async with db.begin():
        actor = (await require_browser(request, db, mutation=True)).identity.id
        await db.execute(delete(UserAvatar).where(UserAvatar.user_id == actor))


def ticket_person(
    allowed: Select[tuple[UUID]], relation: Relation
) -> Select[tuple[UUID | None]] | Select[tuple[UUID]]:
    if relation == "requester":
        return select(Ticket.requester_id).where(Ticket.id.in_(allowed))
    return select(IncidentDetail.assigned_to).where(
        IncidentDetail.ticket_id.in_(allowed), IncidentDetail.assigned_to.is_not(None)
    )


@router.get("/{collection}/{ticket_id}/people", response_model=list[Person])
async def people(
    collection: TicketCollection, ticket_id: UUID, request: Request, db: Session
) -> list[Person]:
    actor = (await require_browser(request, db)).identity.id
    allowed = visible_ticket(ticket_id, actor, service_request=collection == "service-requests")
    result = []
    for relation in ("requester", "assignee"):
        row = (
            await db.execute(
                select(User.display_name, UserAvatar.user_id)
                .outerjoin(
                    UserAvatar, and_(UserAvatar.user_id == User.id, User.disabled_at.is_(None))
                )
                .where(User.id.in_(ticket_person(allowed, relation)))
            )
        ).one_or_none()
        if row is None:
            if relation == "requester":
                raise HTTPException(404)
            continue
        result.append(
            Person(
                relation=relation,
                display_name=row.display_name,
                photo_url=f"/api/v1/{collection}/{ticket_id}/people/{relation}/avatar"
                if row.user_id
                else None,
            )
        )
    return result


@router.get("/{collection}/{ticket_id}/people/{relation}/avatar", response_class=Response)
async def related_avatar(
    collection: TicketCollection, ticket_id: UUID, relation: Relation, request: Request, db: Session
) -> Response:
    actor = (await require_browser(request, db)).identity.id
    allowed = visible_ticket(ticket_id, actor, service_request=collection == "service-requests")
    image = await db.scalar(
        select(UserAvatar.image)
        .join(User, User.id == UserAvatar.user_id)
        .where(UserAvatar.user_id.in_(ticket_person(allowed, relation)), User.disabled_at.is_(None))
    )
    return avatar_response(request, image)
