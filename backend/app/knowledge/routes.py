"""Employee access to the current published knowledge revisions."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, load_only
from sqlalchemy.sql import Select

from app.core.database import database_session
from app.identity.session import require_employee
from app.knowledge.models import Article, Revision

router = APIRouter(prefix="/api/v1/knowledge", tags=["Knowledge"])
Session = Annotated[AsyncSession, Depends(database_session)]
PAGE_SIZE = 10


class ArticleSummary(BaseModel):
    id: str
    title: str
    summary: str
    category: str
    updated: date


class ArticleDetail(ArticleSummary):
    body: str
    service: str | None
    revision: int


class SearchResults(BaseModel):
    articles: list[ArticleSummary]
    categories: list[str]
    total: int


def published_articles() -> Select[tuple[str, Revision]]:
    latest = aliased(Revision)
    newest = (
        select(func.max(latest.number))
        .where(latest.article_id == Article.id)
        .correlate(Article)
        .scalar_subquery()
    )
    return (
        select(Article.slug, Revision)
        .join(Revision, (Revision.article_id == Article.id) & (Revision.number == newest))
        .where(Article.published.is_(True))
    )


def summary(slug: str, revision: Revision) -> ArticleSummary:
    return ArticleSummary(
        id=slug,
        title=revision.title,
        summary=revision.summary,
        category=revision.category,
        updated=revision.updated,
    )


@router.get("", response_model=SearchResults)
async def search(
    request: Request,
    db: Session,
    q: Annotated[str, Query(max_length=200)] = "",
    category: Annotated[str, Query(max_length=80)] = "",
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
) -> SearchResults:
    await require_employee(request, db)
    if "\x00" in q or "\x00" in category:
        raise HTTPException(422)
    query = published_articles()
    published = query.subquery()
    categories = list(
        await db.scalars(select(published.c.category).distinct().order_by(published.c.category))
    )
    if category:
        query = query.where(Revision.category == category)
    if needle := q.strip():
        query = query.where(
            or_(
                *(
                    column.icontains(needle, autoescape=True)
                    for column in (
                        Revision.title,
                        Revision.summary,
                        Revision.category,
                        Revision.body,
                    )
                )
            )
        )
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.execute(
        query.options(
            load_only(Revision.title, Revision.summary, Revision.category, Revision.updated)
        )
        .order_by(func.lower(Revision.title), Article.slug)
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    )
    return SearchResults(
        articles=[summary(slug, revision) for slug, revision in rows],
        categories=categories,
        total=total or 0,
    )


@router.get("/{slug}", response_model=ArticleDetail)
async def detail(slug: str, request: Request, db: Session) -> ArticleDetail:
    await require_employee(request, db)
    if "\x00" in slug:
        raise HTTPException(404)
    row = (await db.execute(published_articles().where(Article.slug == slug))).one_or_none()
    if row is None:
        raise HTTPException(404)
    slug, revision = row
    return ArticleDetail(
        **summary(slug, revision).model_dump(),
        body=revision.body,
        service=revision.service,
        revision=revision.number,
    )
