"""Private incident attachments and employee-owned staging."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from tempfile import TemporaryFile
from typing import Annotated, BinaryIO
from urllib.parse import quote
from uuid import UUID

from anyio import CancelScope, CapacityLimiter, WouldBlock, fail_after, to_thread
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import ClientDisconnect
from starlette.responses import StreamingResponse

from app.core.database import database_session
from app.identity.session import require_browser
from app.tickets.access import visible_ticket

from .models import AttachmentObject, TicketAttachment
from .service import AttachmentService
from .storage import CHUNK_SIZE, AttachmentError, StoredObject
from .validation import TYPES

router = APIRouter(prefix="/api/v1", tags=["Incident attachments"])
Session = Annotated[AsyncSession, Depends(database_session)]


class Reservation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    filename: Annotated[str, Field(min_length=1, max_length=180)]
    media_type: Annotated[str, Field(max_length=30)]
    size: Annotated[int, Field(gt=0)]


class Reserved(BaseModel):
    id: UUID


class Limits(BaseModel):
    max_file_bytes: int
    max_ticket_count: int
    max_ticket_bytes: int
    extensions: dict[str, str]


class Attachment(BaseModel):
    id: UUID
    filename: str
    size: int
    media_type: str


async def employee(request: Request, db: Session, *, mutation: bool = False) -> UUID:
    actor = (await require_browser(request, db, mutation=mutation)).identity
    if "employee" not in actor.roles:
        raise HTTPException(403)
    return actor.id


@router.get("/attachments/limits", response_model=Limits)
async def limits(request: Request, db: Session) -> Limits:
    await employee(request, db)
    service: AttachmentService = request.app.state.attachments
    return Limits(
        max_file_bytes=service.settings.max_file_bytes,
        max_ticket_count=min(service.settings.max_ticket_count, service.settings.max_pending_count),
        max_ticket_bytes=min(service.settings.max_ticket_bytes, service.settings.max_pending_bytes),
        extensions=TYPES,
    )


@router.post("/attachments/staged", status_code=201, response_model=Reserved)
async def reserve(form: Reservation, request: Request, db: Session) -> Reserved:
    service: AttachmentService = request.app.state.attachments
    async with db.begin():
        actor = await employee(request, db, mutation=True)
        try:
            key = await db.run_sync(
                service.reserve,
                actor,
                UUID(request.state.request_id),
                form.filename,
                form.media_type,
                form.size,
            )
        except AttachmentError:
            raise HTTPException(422) from None
        return Reserved(id=key)


@router.put("/attachments/staged/{object_id}/content", status_code=204)
async def upload(object_id: UUID, request: Request, db: Session) -> None:
    service: AttachmentService = request.app.state.attachments
    async with db.begin():
        actor = await employee(request, db, mutation=True)
        size = await db.scalar(
            select(AttachmentObject.byte_count).where(
                AttachmentObject.id == object_id,
                AttachmentObject.uploader_id == actor,
                AttachmentObject.provider == service.storage.name,
                AttachmentObject.state.in_(("reserved", "staged")),
                AttachmentObject.expires_at > func.clock_timestamp(),
            )
        )
    if size is None:
        raise HTTPException(404)
    if size > service.settings.max_file_bytes:
        raise HTTPException(413)
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415)
    if request.headers.get("content-length") != str(size):
        raise HTTPException(422)

    slots: CapacityLimiter = request.app.state.attachment_upload_slots
    try:
        slots.acquire_nowait()
    except WouldBlock:
        raise HTTPException(503) from None
    try:
        with TemporaryFile() as source:
            received = 0
            with fail_after(60):
                async for chunk in request.stream():
                    received += len(chunk)
                    if received > size:
                        raise HTTPException(413)
                    if chunk:
                        await to_thread.run_sync(source.write, chunk)
            if received != size:
                raise HTTPException(422)
            await to_thread.run_sync(source.seek, 0)
            async with db.begin():
                if await employee(request, db, mutation=True) != actor:
                    raise HTTPException(403)
                try:
                    row = await db.run_sync(service.stage_target, object_id, actor)
                except AttachmentError:
                    raise HTTPException(404) from None
                if row.state != "staged":
                    try:
                        stored = await to_thread.run_sync(service.store, row, source)
                    except AttachmentError:
                        raise HTTPException(422) from None
                    await db.run_sync(
                        service.record_stage,
                        row,
                        actor,
                        UUID(request.state.request_id),
                        stored,
                    )
    except TimeoutError, ClientDisconnect:
        raise HTTPException(408) from None
    except OSError:
        raise HTTPException(503) from None
    finally:
        slots.release()


@router.delete("/attachments/staged/{object_id}", status_code=204)
async def cancel(object_id: UUID, request: Request, db: Session) -> None:
    service: AttachmentService = request.app.state.attachments
    async with db.begin():
        actor = await employee(request, db, mutation=True)
        try:
            await db.run_sync(service.cancel, object_id, actor, UUID(request.state.request_id))
        except AttachmentError:
            raise HTTPException(404) from None
        except OSError:
            raise HTTPException(503) from None


@router.get("/incidents/{ticket_id}/attachments", response_model=list[Attachment])
async def list_attachments(ticket_id: UUID, request: Request, db: Session) -> list[Attachment]:
    return await attachment_list(ticket_id, request, db, service_request=False)


@router.get("/service-requests/{ticket_id}/attachments", response_model=list[Attachment])
async def list_request_attachments(
    ticket_id: UUID, request: Request, db: Session
) -> list[Attachment]:
    return await attachment_list(ticket_id, request, db, service_request=True)


async def attachment_list(
    ticket_id: UUID, request: Request, db: AsyncSession, *, service_request: bool
) -> list[Attachment]:
    actor = (await require_browser(request, db)).identity.id
    allowed = visible_ticket(ticket_id, actor, service_request=service_request).subquery()
    rows = (
        await db.execute(
            select(allowed.c.id, AttachmentObject)
            .outerjoin(TicketAttachment, TicketAttachment.ticket_id == allowed.c.id)
            .outerjoin(
                AttachmentObject,
                and_(
                    AttachmentObject.id == TicketAttachment.object_id,
                    AttachmentObject.state == "linked",
                ),
            )
            .order_by(TicketAttachment.linked_at, TicketAttachment.object_id)
        )
    ).all()
    if not rows:
        raise HTTPException(404)
    return [
        Attachment(
            id=row.id, filename=row.display_name, size=row.byte_count, media_type=row.media_type
        )
        for _, row in rows
        if row is not None
    ]


async def file_resources() -> AsyncIterator[AsyncExitStack]:
    stack = AsyncExitStack()
    try:
        yield stack
    finally:
        with CancelScope(shield=True):
            await stack.aclose()


async def file_chunks(file: BinaryIO, size: int) -> AsyncIterator[bytes]:
    remaining = size
    while remaining and (chunk := await to_thread.run_sync(file.read, min(CHUNK_SIZE, remaining))):
        remaining -= len(chunk)
        yield chunk


@router.get("/incidents/{ticket_id}/attachments/{object_id}", response_class=StreamingResponse)
async def download(
    ticket_id: UUID,
    object_id: UUID,
    request: Request,
    db: Session,
    resources: Annotated[AsyncExitStack, Depends(file_resources, scope="request")],
) -> StreamingResponse:
    return await download_file(ticket_id, object_id, request, db, resources, service_request=False)


@router.get(
    "/service-requests/{ticket_id}/attachments/{object_id}", response_class=StreamingResponse
)
async def download_request_attachment(
    ticket_id: UUID,
    object_id: UUID,
    request: Request,
    db: Session,
    resources: Annotated[AsyncExitStack, Depends(file_resources, scope="request")],
) -> StreamingResponse:
    return await download_file(ticket_id, object_id, request, db, resources, service_request=True)


async def download_file(
    ticket_id: UUID,
    object_id: UUID,
    request: Request,
    db: AsyncSession,
    resources: AsyncExitStack,
    *,
    service_request: bool,
) -> StreamingResponse:
    service: AttachmentService = request.app.state.attachments
    async with db.begin():
        actor = (await require_browser(request, db)).identity.id
        row = await db.scalar(
            select(AttachmentObject)
            .join(TicketAttachment, TicketAttachment.object_id == AttachmentObject.id)
            .where(
                TicketAttachment.ticket_id.in_(
                    visible_ticket(ticket_id, actor, service_request=service_request)
                ),
                AttachmentObject.id == object_id,
                AttachmentObject.provider == service.storage.name,
                AttachmentObject.state == "linked",
            )
        )
        if row is None or row.sha256 is None:
            raise HTTPException(404)
        key, size, digest, filename = row.storage_key, row.byte_count, row.sha256, row.display_name
    if size > service.settings.max_file_bytes:
        raise HTTPException(503)
    slots: CapacityLimiter = request.app.state.attachment_download_slots
    borrower = object()
    try:
        slots.acquire_on_behalf_of_nowait(borrower)
    except WouldBlock:
        raise HTTPException(503) from None
    resources.callback(slots.release_on_behalf_of, borrower)
    handle = service.storage.open_verified(key, StoredObject(size, digest))
    try:
        file = await to_thread.run_sync(handle.__enter__)
    except AttachmentError, OSError:
        raise HTTPException(503) from None
    resources.push_async_callback(to_thread.run_sync, handle.__exit__, None, None, None)
    return StreamingResponse(
        file_chunks(file, size),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename=\"attachment\"; filename*=UTF-8''"
            + quote(filename, safe=""),
            "Content-Length": str(size),
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )
