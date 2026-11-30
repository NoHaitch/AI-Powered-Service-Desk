"""Published service catalog and form delivery."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.models import CatalogForm, CatalogService
from app.core.database import database_session
from app.identity.session import require_employee

router = APIRouter(prefix="/api/v1/catalog", tags=["Service catalog"])
Session = Annotated[AsyncSession, Depends(database_session)]


class ServiceSummary(BaseModel):
    id: str
    title: str
    category: str
    description: str
    processingEstimate: str


class ServiceDetail(ServiceSummary):
    details: str
    criteria: str
    preparation: list[str]
    form_version: int
    form_schema: dict[str, Any]


def summary(service: CatalogService) -> ServiceSummary:
    return ServiceSummary(
        id=service.slug,
        title=service.title,
        category=service.category,
        description=service.description,
        processingEstimate=service.processing_estimate,
    )


@router.get("", response_model=list[ServiceSummary])
async def list_services(request: Request, db: Session) -> list[ServiceSummary]:
    await require_employee(request, db)
    services = await db.scalars(
        select(CatalogService)
        .where(CatalogService.published.is_(True))
        .order_by(CatalogService.title, CatalogService.slug)
    )
    return [summary(service) for service in services]


@router.get("/{slug}", response_model=ServiceDetail)
async def service_details(slug: str, request: Request, db: Session) -> ServiceDetail:
    await require_employee(request, db)
    if "\x00" in slug:
        raise HTTPException(404)
    row = (
        await db.execute(
            select(CatalogService, CatalogForm)
            .join(CatalogForm, CatalogForm.service_slug == CatalogService.slug)
            .where(CatalogService.published.is_(True), CatalogService.slug == slug)
            .order_by(CatalogForm.version.desc())
            .limit(1)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404)
    service, form = row
    return ServiceDetail(
        **summary(service).model_dump(),
        details=service.details,
        criteria=service.criteria,
        preparation=service.preparation,
        form_version=form.version,
        form_schema=form.definition,
    )
