"""Published knowledge and immutable Markdown revisions."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Category(Base):
    __tablename__ = "knowledge_categories"

    name: Mapped[str] = mapped_column(String(80), primary_key=True)


class Article(Base):
    __tablename__ = "knowledge_articles"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    published: Mapped[bool] = mapped_column(server_default=true())


class Revision(Base):
    __tablename__ = "knowledge_revisions"
    __table_args__ = (CheckConstraint("number > 0", name="ck_knowledge_revision_positive"),)

    article_id: Mapped[UUID] = mapped_column(
        ForeignKey("desk.knowledge_articles.id"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(ForeignKey("desk.knowledge_categories.name"))
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(String(500))
    updated: Mapped[date] = mapped_column(Date)
    service: Mapped[str | None] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text)
    source_sha256: Mapped[str] = mapped_column(String(64))
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
